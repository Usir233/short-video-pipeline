#!/usr/bin/env python3
"""User-supplied portrait cutout manager with BiRefNet-portrait GPU matting for v2_human_first studio covers.

Workflow:
- Primary intake (`ingest`): accepts portrait photos attached by the user directly in chat — either raw photos
  with background (`.jpg` / `.jpeg` / `.png` / `.webp`, or `.zip` archives) OR pre-cut transparent RGBA `.png`.
  - If an image already has a genuine alpha transparency channel, preserves the user's alpha 100% untouched.
  - If an image is a regular photo with background, automatically runs SOTA `BiRefNet-portrait` (1024x1024 FP16
    ONNX on RTX CUDA GPU, with 2-pass tight-ROI refinement for wide shots + multi-scale foreground color
    decontamination to eliminate hair/glasses halo) to generate a studio-grade transparent RGBA PNG.
  - Copies/saves validated RGBA cutouts strictly inside the workspace (`assets/portraits/` cache and/or
    `<job>/materials/covers/portraits/`), writes a dark-studio `cutout-preview.jpg` contact sheet for visual
    verification, and optionally assigns 3 distinct platform poses immediately.
- Secondary lookup (`pick` / `list`): reuses previously ingested RGBA cutouts from `assets/portraits/`
  (or `--portraits-dir`), rotating poses across Douyin / Xiaohongshu / Shipinhao and across batch jobs.
- Never pulls blurry talking frames from videos (`auto_video_frame_cutout_enabled: false`): if no portraits are
  attached and the workspace cache is empty, exits with code 4 (`PORTRAIT_POOL_EMPTY`) so agents pause and ask
  the user to attach portrait photos in chat.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import sys
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import cv2
import numpy as np


BIREFNET_MODEL_NAME = "birefnet-portrait-fp16.onnx"
BIREFNET_URLS = [
    "https://huggingface.co/onnx-community/BiRefNet-portrait-ONNX/resolve/main/onnx/model_fp16.onnx",
    "https://hf-mirror.com/onnx-community/BiRefNet-portrait-ONNX/resolve/main/onnx/model_fp16.onnx",
]

POOL_EMPTY_HINT = (
    "当前工作区还没有可用的人像封面素材。按约定已关闭从视频帧自动抓取粗抠，"
    "请暂停并请用户在对话中直接附带人像照片（建议 >= 3 张不同表情/手势的清晰半身照，带背景 JPG/PNG 或透明底 PNG 均可，也支持 `.zip`），"
    "收到后执行 `portrait_pool.py ingest --files <附件路径> --job-key <job_id> --out-dir <job>/materials/covers/portraits` "
    "由本地 BiRefNet-portrait GPU 自动高精度抠图并导入工作区。"
)

_OR_SESSION_CACHE: dict[str, tuple[Any, str]] = {}


def svp_root() -> Path:
    env_r = os.environ.get("SVP_ROOT", "").strip()
    if env_r and Path(env_r).is_dir():
        return Path(env_r).resolve()
    return Path(__file__).resolve().parents[4]


def default_portraits_dir() -> Path:
    return svp_root() / "assets" / "portraits"


def default_model_path() -> Path:
    return svp_root() / ".local" / "models" / BIREFNET_MODEL_NAME


def rel_path(p: Path) -> str:
    try:
        return p.resolve().relative_to(svp_root()).as_posix()
    except Exception:
        return p.as_posix()


def _safe_stem(stem: str) -> str:
    cleaned = re.sub(r"[^0-9A-Za-z_-]+", "-", stem).strip("-_")
    if not cleaned:
        cleaned = "portrait"
    return cleaned[:32]


def inspect_transparent_bytes(raw_bytes: bytes, label: str) -> dict[str, Any]:
    if not raw_bytes:
        return {"file": label, "valid": False, "reason": "empty_file"}
    arr = np.frombuffer(raw_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_UNCHANGED)
    if img is None:
        return {"file": label, "valid": False, "reason": "unreadable_image"}
    h, w = img.shape[:2]
    channels = img.shape[2] if img.ndim == 3 else 1
    if channels != 4:
        return {
            "file": label,
            "valid": False,
            "size": [w, h],
            "channels": channels,
            "reason": "no_alpha_channel_must_be_transparent_rgba_png",
        }
    alpha = img[:, :, 3]
    transparent_ratio = float(np.count_nonzero(alpha < 250)) / float(h * w)
    fg_ratio = float(np.count_nonzero(alpha > 128)) / float(h * w)
    if transparent_ratio < 0.05:
        return {
            "file": label,
            "valid": False,
            "size": [w, h],
            "transparent_ratio": round(transparent_ratio, 4),
            "reason": "opaque_alpha_channel_not_a_cutout",
        }
    if fg_ratio < 0.04:
        return {
            "file": label,
            "valid": False,
            "size": [w, h],
            "fg_ratio": round(fg_ratio, 4),
            "reason": "mostly_empty_transparent_png",
        }
    sha = hashlib.sha256(raw_bytes).hexdigest()
    return {
        "file": label,
        "valid": True,
        "size": [w, h],
        "transparent_ratio": round(transparent_ratio, 4),
        "fg_ratio": round(fg_ratio, 4),
        "sha256_12": sha[:12],
    }


def inspect_transparent_png(png_path: Path) -> dict[str, Any]:
    try:
        raw_bytes = png_path.read_bytes()
    except Exception:
        return {"file": rel_path(png_path), "valid": False, "reason": "unreadable_image"}
    info = inspect_transparent_bytes(raw_bytes, rel_path(png_path))
    if info["valid"]:
        info["abs_path"] = str(png_path.resolve())
        info["name"] = png_path.name
    return info


def scan_portraits(portraits_dir: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    if not portraits_dir.is_dir():
        return [], []
    valid: list[dict[str, Any]] = []
    invalid: list[dict[str, Any]] = []
    for p in sorted(portraits_dir.rglob("*.png")):
        info = inspect_transparent_png(p)
        if info["valid"]:
            valid.append(info)
        else:
            invalid.append(info)
    return valid, invalid


def ensure_birefnet_model(model_path: Path) -> Path:
    """Ensure BiRefNet-portrait FP16 ONNX weights exist inside workspace `.local/models/`."""
    if model_path.is_file() and model_path.stat().st_size > 400_000_000:
        return model_path
    model_path.parent.mkdir(parents=True, exist_ok=True)
    part = model_path.with_suffix(".onnx.part")
    last_err: Exception | None = None
    for url in BIREFNET_URLS:
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as r:
                total = int(r.headers.get("Content-Length", "0") or "0")
            if total < 400_000_000:
                raise RuntimeError(f"Unexpected model Content-Length: {total}")
            n_workers = 8
            chunk_size = (total + n_workers - 1) // n_workers
            ranges = [(i, i * chunk_size, min(total - 1, (i + 1) * chunk_size - 1)) for i in range(n_workers)]
            with open(part, "wb") as fh:
                fh.truncate(total)

            def _fetch(spec: tuple[int, int, int]) -> None:
                idx, start, end = spec
                expected = end - start + 1
                for attempt in range(4):
                    try:
                        got = 0
                        r_req = urllib.request.Request(
                            url,
                            headers={"User-Agent": "Mozilla/5.0", "Range": f"bytes={start}-{end}"},
                        )
                        with urllib.request.urlopen(r_req, timeout=60) as resp:
                            with open(part, "r+b") as wf:
                                wf.seek(start)
                                while True:
                                    blk = resp.read(256 * 1024)
                                    if not blk:
                                        break
                                    wf.write(blk)
                                    got += len(blk)
                        if got == expected:
                            return
                        raise RuntimeError(f"chunk {idx} short read {got}/{expected}")
                    except Exception:
                        if attempt == 3:
                            raise
                        time.sleep(2 * (attempt + 1))

            with concurrent.futures.ThreadPoolExecutor(max_workers=n_workers) as ex:
                list(ex.map(_fetch, ranges))
            if part.stat().st_size != total:
                raise RuntimeError("Downloaded model size mismatch")
            part.replace(model_path)
            return model_path
        except Exception as exc:
            last_err = exc
            if part.exists():
                try:
                    part.unlink()
                except Exception:
                    pass
    raise RuntimeError(f"Failed to download {BIREFNET_MODEL_NAME}: {last_err}")


def _get_birefnet_session(model_path: Path) -> tuple[Any, str]:
    key = str(model_path.resolve())
    if key in _OR_SESSION_CACHE:
        return _OR_SESSION_CACHE[key]
    import onnxruntime as ort  # type: ignore

    ensure_birefnet_model(model_path)
    so = ort.SessionOptions()
    so.log_severity_level = 3
    avail = ort.get_available_providers()
    providers = ["CUDAExecutionProvider", "CPUExecutionProvider"] if "CUDAExecutionProvider" in avail else ["CPUExecutionProvider"]
    sess = ort.InferenceSession(str(model_path), sess_options=so, providers=providers)
    active = sess.get_providers()[0] if sess.get_providers() else "CPUExecutionProvider"
    _OR_SESSION_CACHE[key] = (sess, active)
    return sess, active


def _infer_birefnet_alpha(bgr_img: np.ndarray, sess: Any) -> np.ndarray:
    h, w = bgr_img.shape[:2]
    rgb = cv2.cvtColor(bgr_img, cv2.COLOR_BGR2RGB)
    inp = cv2.resize(rgb, (1024, 1024), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255.0
    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    inp = (inp - mean) / std
    inp = np.transpose(inp, (2, 0, 1))[None, ...]
    out = sess.run(["output_image"], {"input_image": inp})[0][0, 0]
    alpha_1024 = 1.0 / (1.0 + np.exp(-np.clip(out.astype(np.float32), -40.0, 40.0)))
    alpha = cv2.resize(alpha_1024, (w, h), interpolation=cv2.INTER_CUBIC)
    return np.clip(alpha, 0.0, 1.0)


def _decontaminate_foreground(bgr_img: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    """Fast multi-scale normalized convolution foreground color decontamination (eliminates background fringe halo)."""
    img_f = bgr_img.astype(np.float32)
    sure_w = np.clip((alpha - 0.85) / 0.15, 0.0, 1.0)
    num = img_f * sure_w[:, :, None]
    den = sure_w.copy()
    fg_est = img_f.copy()
    filled = sure_w > 0.5
    for ksize in (9, 25, 65, 129):
        blur_num = cv2.GaussianBlur(num, (0, 0), sigmaX=ksize / 4.0)
        blur_den = cv2.GaussianBlur(den, (0, 0), sigmaX=ksize / 4.0)
        valid = (blur_den > 1e-4) & (~filled)
        if np.any(valid):
            fg_est[valid] = blur_num[valid] / blur_den[valid, None]
            filled[valid] = True
            num = fg_est * filled.astype(np.float32)[:, :, None]
            den = filled.astype(np.float32)
    blend = np.clip((0.96 - alpha) / 0.96, 0.0, 1.0) ** 0.75
    out_bgr = img_f * (1.0 - blend[:, :, None]) + fg_est * blend[:, :, None]
    return np.clip(out_bgr, 0, 255).astype(np.uint8)


def matte_portrait_bytes(raw_bytes: bytes, model_path: Path, two_pass_roi: bool = True) -> tuple[bytes, dict[str, Any]]:
    """Run BiRefNet-portrait GPU matting + 2-pass tight-ROI refinement + foreground decontamination."""
    arr = np.frombuffer(raw_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError("unreadable_image")
    h, w = img.shape[:2]

    sess, provider = _get_birefnet_session(model_path)
    t0 = time.time()
    alpha = _infer_birefnet_alpha(img, sess)
    used_two_pass = False

    # Pass 2 tight-ROI refinement when subject occupies < 58% of frame area (e.g. wide 16:9 or full-body photo)
    if two_pass_roi:
        ys, xs = np.where(alpha > 0.15)
        if len(xs) > 0 and len(ys) > 0:
            bx0, bx1 = int(xs.min()), int(xs.max()) + 1
            by0, by1 = int(ys.min()), int(ys.max()) + 1
            bw, bh = bx1 - bx0, by1 - by0
            area_ratio = float(bw * bh) / float(w * h)
            if area_ratio < 0.58 and bw >= 120 and bh >= 120:
                pad_x = max(24, int(bw * 0.12))
                pad_y = max(24, int(bh * 0.12))
                rx0, rx1 = max(0, bx0 - pad_x), min(w, bx1 + pad_x)
                ry0, ry1 = max(0, by0 - pad_y), min(h, by1 + pad_y)
                roi_alpha = _infer_birefnet_alpha(img[ry0:ry1, rx0:rx1], sess)
                # Blend ROI alpha cleanly inside bbox while zeroing exterior noise
                refined = np.zeros_like(alpha)
                refined[ry0:ry1, rx0:rx1] = roi_alpha
                # Keep soft feather at ROI border only if ROI didn't hit image border
                alpha = refined
                used_two_pass = True

    clean_bgr = _decontaminate_foreground(img, alpha)
    alpha_u8 = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
    # Zero RGB on completely transparent pixels for crisp lossless PNG compression
    clean_bgr[alpha_u8 == 0] = 0
    rgba = np.dstack([clean_bgr, alpha_u8])
    ok, enc = cv2.imencode(".png", rgba)
    if not ok:
        raise RuntimeError("failed_to_encode_matted_png")
    out_bytes = enc.tobytes()
    elapsed = round(time.time() - t0, 2)
    meta = {
        "matting_engine": "birefnet-portrait-fp16",
        "execution_provider": provider,
        "two_pass_roi": used_two_pass,
        "elapsed_sec": elapsed,
        "orig_size": [w, h],
    }
    return out_bytes, meta


def write_cutout_preview_sheet(png_paths: list[Path], out_jpg: Path) -> str | None:
    """Render a dark-studio + 2x head-zoom preview contact sheet so the agent can visually verify every cutout."""
    panels: list[np.ndarray] = []
    panel_w = 420
    panel_h = 520
    for p in png_paths[:6]:
        raw = np.fromfile(str(p), dtype=np.uint8)
        rgba = cv2.imdecode(raw, cv2.IMREAD_UNCHANGED)
        if rgba is None or rgba.ndim != 3 or rgba.shape[2] != 4:
            continue
        ys, xs = np.where(rgba[:, :, 3] > 20)
        if len(xs) == 0 or len(ys) == 0:
            continue
        x0, x1 = max(0, int(xs.min()) - 20), min(rgba.shape[1], int(xs.max()) + 20)
        y0, y1 = max(0, int(ys.min()) - 20), min(rgba.shape[0], int(ys.max()) + 1)
        crop = rgba[y0:y1, x0:x1]
        a = crop[:, :, 3:4].astype(np.float32) / 255.0
        # Dark obsidian studio backdrop (matches actual cover backdrop tone)
        bg = np.full((crop.shape[0], crop.shape[1], 3), (24, 18, 14), dtype=np.uint8)
        comp = np.clip(crop[:, :, :3].astype(np.float32) * a + bg.astype(np.float32) * (1.0 - a), 0, 255).astype(np.uint8)
        # Fit into panel_w x panel_h (bottom-aligned)
        scale = min(panel_w / float(comp.shape[1]), (panel_h - 36) / float(comp.shape[0]))
        nw, nh = max(1, int(comp.shape[1] * scale)), max(1, int(comp.shape[0] * scale))
        resized = cv2.resize(comp, (nw, nh), interpolation=cv2.INTER_AREA)
        canvas = np.full((panel_h, panel_w, 3), (24, 18, 14), dtype=np.uint8)
        ox = (panel_w - nw) // 2
        oy = panel_h - nh
        canvas[oy : oy + nh, ox : ox + nw] = resized
        cv2.putText(canvas, p.name[:34], (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (235, 220, 170), 1, cv2.LINE_AA)
        panels.append(canvas)
    if not panels:
        return None
    sheet = np.hstack(panels)
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    ok, enc = cv2.imencode(".jpg", sheet, [cv2.IMWRITE_JPEG_QUALITY, 92])
    if not ok:
        return None
    enc.tofile(str(out_jpg))
    return rel_path(out_jpg)


def trim_transparent_padding(src_png: Path, dst_png: Path, pad_top: int = 20, pad_side: int = 20) -> dict[str, Any]:
    """Copy an RGBA cutout PNG with clean bottom-flush trim (zero pixel alteration inside subject)."""
    raw = np.fromfile(str(src_png), dtype=np.uint8)
    img = cv2.imdecode(raw, cv2.IMREAD_UNCHANGED)
    if img is None or img.ndim != 3 or img.shape[2] != 4:
        raise RuntimeError(f"Not a valid RGBA PNG: {src_png}")
    h, w = img.shape[:2]
    ys, xs = np.where(img[:, :, 3] > 24)
    if len(xs) == 0 or len(ys) == 0:
        raise RuntimeError(f"Empty alpha mask in {src_png}")
    x0 = max(0, int(xs.min()) - pad_side)
    x1 = min(w, int(xs.max()) + 1 + pad_side)
    y0 = max(0, int(ys.min()) - pad_top)
    y1 = min(h, int(ys.max()) + 1)
    cropped = img[y0:y1, x0:x1]
    dst_png.parent.mkdir(parents=True, exist_ok=True)
    ok, enc = cv2.imencode(".png", cropped)
    if not ok:
        raise RuntimeError(f"Failed to write trimmed PNG: {dst_png}")
    enc.tofile(str(dst_png))
    return {"src": rel_path(src_png), "dst": rel_path(dst_png), "orig_size": [w, h], "trimmed_size": [int(x1 - x0), int(y1 - y0)]}


def pick_for_job(
    valid_items: list[dict[str, Any]],
    job_key: str,
    copy_to: Path | None = None,
    trim: bool = True,
) -> dict[str, Any]:
    """Assign 3 platform portrait cutouts (douyin, xhs, shipinhao), maximizing pose diversity."""
    n = len(valid_items)
    if n == 0:
        raise RuntimeError("No valid transparent RGBA cutout PNGs available")

    seed = int(hashlib.sha256(job_key.encode("utf-8")).hexdigest()[:8], 16)
    start_idx = seed % n

    picks_raw: list[tuple[str, dict[str, Any], bool]] = []
    platforms = ["douyin", "xhs", "shipinhao"]
    for offset, plat in enumerate(platforms):
        idx = (start_idx + offset) % n
        reused = offset >= n
        flip_x = reused and (offset % 2 == 1)
        picks_raw.append((plat, valid_items[idx], flip_x))

    assigned: dict[str, dict[str, Any]] = {}
    for plat, item, flip_x in picks_raw:
        src_p = Path(item["abs_path"])
        out_info: dict[str, Any] = {
            "source_file": item["file"],
            "name": item["name"],
            "flip_x": flip_x,
        }
        if copy_to is not None:
            dst_name = f"portrait-{plat}-{src_p.stem}.png"
            dst_p = copy_to / dst_name
            if trim:
                tmeta = trim_transparent_padding(src_p, dst_p)
                out_info.update(tmeta)
            else:
                dst_p.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_p, dst_p)
                out_info["dst"] = rel_path(dst_p)
            out_info["local_filename"] = dst_name
        assigned[plat] = out_info

    warnings: list[str] = []
    if n < 3:
        warnings.append(
            f"当前仅有 {n} 张有效人像素材（建议在对话中附带 >= 3 张不同表情/手势照片，确保抖音/小红书/视频号姿势互不重复）"
        )
    return {"pool_size": n, "job_key": job_key, "assigned": assigned, "warnings": warnings}


def _collect_input_payloads(file_args: list[str]) -> tuple[list[tuple[str, str, bytes]], list[dict[str, Any]]]:
    """Expand direct image files, directories, and `.zip` archives into `(label, stem, bytes)` entries."""
    payloads: list[tuple[str, str, bytes]] = []
    rejected: list[dict[str, Any]] = []
    img_exts = {".png", ".webp", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}

    for raw_arg in file_args:
        p = Path(raw_arg).expanduser()
        if not p.exists():
            rejected.append({"file": raw_arg, "valid": False, "reason": "file_not_found"})
            continue
        if p.is_dir():
            found_any = False
            for child in sorted(p.rglob("*")):
                if child.is_file() and child.suffix.lower() in img_exts:
                    found_any = True
                    payloads.append((str(child), child.stem, child.read_bytes()))
            if not found_any:
                rejected.append({"file": raw_arg, "valid": False, "reason": "no_images_in_directory"})
            continue
        if p.suffix.lower() == ".zip":
            try:
                with zipfile.ZipFile(p, "r") as zf:
                    found_any = False
                    for info in sorted(zf.infolist(), key=lambda x: x.filename):
                        if info.is_dir():
                            continue
                        norm_name = info.filename.replace("\\", "/")
                        base_name = norm_name.rsplit("/", 1)[-1]
                        if norm_name.startswith("__MACOSX/") or base_name.startswith("._"):
                            continue
                        ext = Path(base_name).suffix.lower()
                        if ext not in img_exts:
                            continue
                        found_any = True
                        payloads.append((f"{p.name}:{norm_name}", Path(base_name).stem, zf.read(info)))
                    if not found_any:
                        rejected.append({"file": raw_arg, "valid": False, "reason": "no_images_in_zip"})
            except Exception as exc:
                rejected.append({"file": raw_arg, "valid": False, "reason": f"invalid_zip:{exc}"})
            continue
        try:
            payloads.append((str(p), p.stem, p.read_bytes()))
        except Exception as exc:
            rejected.append({"file": raw_arg, "valid": False, "reason": f"read_error:{exc}"})

    return payloads, rejected


def ingest_files(
    file_args: list[str],
    portraits_dir: Path,
    model_path: Path,
    auto_matting: bool = True,
    two_pass_roi: bool = True,
    save_to_pool: bool = True,
    replace_pool: bool = False,
    out_dir: Path | None = None,
    job_key: str = "",
    trim: bool = True,
) -> tuple[int, dict[str, Any]]:
    """Ingest chat-attached portrait photos (raw JPG/PNG/WebP -> auto BiRefNet GPU cutout, or passthrough RGBA PNG)."""
    payloads, rejected = _collect_input_payloads(file_args)

    if save_to_pool:
        store_dir = portraits_dir
    elif out_dir is not None:
        store_dir = out_dir / "_raw_ingested"
    else:
        store_dir = portraits_dir

    store_dir.mkdir(parents=True, exist_ok=True)
    if save_to_pool and replace_pool:
        for old_png in list(store_dir.glob("*.png")):
            try:
                old_png.unlink()
            except Exception:
                pass

    ingested_items: list[dict[str, Any]] = []
    seen_src_hashes: set[str] = set()

    for idx, (label, stem, raw_bytes) in enumerate(payloads, start=1):
        src_h12 = hashlib.sha256(raw_bytes).hexdigest()[:12]
        src_h8 = src_h12[:8]
        if src_h12 in seen_src_hashes:
            continue
        seen_src_hashes.add(src_h12)

        # Fast path 1: identical source image was already ingested & cached as valid RGBA PNG
        cached_hits = list(store_dir.glob(f"*-{src_h8}.png"))
        if cached_hits:
            cinfo = inspect_transparent_png(cached_hits[0])
            if cinfo["valid"]:
                cinfo["source_label"] = label
                cinfo["matting_method"] = "cache_hit_rgba"
                ingested_items.append(cinfo)
                continue

        # Fast path 2: attached image is ALREADY a valid transparent RGBA PNG -> preserve user's exact alpha
        direct_info = inspect_transparent_bytes(raw_bytes, label)
        if direct_info["valid"]:
            fname = f"portrait-{idx:02d}-{_safe_stem(stem)}-{src_h8}.png"
            dst_p = store_dir / fname
            dst_p.write_bytes(raw_bytes)
            rec = {
                "file": rel_path(dst_p),
                "abs_path": str(dst_p.resolve()),
                "name": dst_p.name,
                "source_label": label,
                "size": direct_info["size"],
                "transparent_ratio": direct_info["transparent_ratio"],
                "fg_ratio": direct_info["fg_ratio"],
                "sha256_12": src_h12,
                "matting_method": "passthrough_rgba",
                "valid": True,
            }
            ingested_items.append(rec)
            continue

        # Main path: regular photo with background -> automatic BiRefNet-portrait GPU studio cutout
        if not auto_matting:
            rejected.append(direct_info)
            continue

        try:
            matted_bytes, matte_meta = matte_portrait_bytes(raw_bytes, model_path=model_path, two_pass_roi=two_pass_roi)
        except Exception as exc:
            rejected.append({"file": label, "valid": False, "reason": f"birefnet_matting_failed:{exc}"})
            continue

        matted_info = inspect_transparent_bytes(matted_bytes, label)
        if not matted_info["valid"]:
            rejected.append(
                {
                    "file": label,
                    "valid": False,
                    "reason": f"matted_alpha_invalid:{matted_info.get('reason')}",
                    "details": matted_info,
                }
            )
            continue

        fname = f"portrait-{idx:02d}-{_safe_stem(stem)}-{src_h8}.png"
        dst_p = store_dir / fname
        dst_p.write_bytes(matted_bytes)
        rec = {
            "file": rel_path(dst_p),
            "abs_path": str(dst_p.resolve()),
            "name": dst_p.name,
            "source_label": label,
            "size": matted_info["size"],
            "transparent_ratio": matted_info["transparent_ratio"],
            "fg_ratio": matted_info["fg_ratio"],
            "sha256_12": src_h12,
            "matting_method": f"birefnet_portrait_{matte_meta['execution_provider']}",
            "matting_meta": matte_meta,
            "valid": True,
        }
        ingested_items.append(rec)

    if not ingested_items:
        return 3, {
            "ok": False,
            "code": "NO_VALID_PORTRAITS_INGESTED",
            "ingested_count": 0,
            "rejected_count": len(rejected),
            "rejected": rejected,
            "message": "未能从附件中提取出有效的人像透明抠图，请确认附带的是清晰正面/半身人像照片（JPG/PNG/WebP 或 .zip）。",
        }

    preview_target = (out_dir / "cutout-preview.jpg") if out_dir is not None else (store_dir / "cutout-preview.jpg")
    preview_rel = write_cutout_preview_sheet([Path(it["abs_path"]) for it in ingested_items], preview_target)

    res: dict[str, Any] = {
        "ok": True,
        "portraits_dir": rel_path(store_dir),
        "saved_to_pool": save_to_pool,
        "ingested_count": len(ingested_items),
        "rejected_count": len(rejected),
        "preview_sheet": preview_rel,
        "ingested": [{k: v for k, v in it.items() if k != "abs_path"} for it in ingested_items],
        "rejected": rejected,
    }

    if job_key:
        pick_res = pick_for_job(ingested_items, job_key, copy_to=out_dir, trim=trim)
        res["picked"] = pick_res
    elif out_dir is not None and out_dir.resolve() != store_dir.resolve():
        copied: list[dict[str, Any]] = []
        for it in ingested_items:
            src_p = Path(it["abs_path"])
            dst_p = out_dir / src_p.name
            if trim:
                copied.append(trim_transparent_padding(src_p, dst_p))
            else:
                dst_p.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_p, dst_p)
                copied.append({"src": rel_path(src_p), "dst": rel_path(dst_p)})
        res["copied_to_out_dir"] = copied

    return 0, res


def main() -> int:
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            try:
                _s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    p = argparse.ArgumentParser(description="用户对话附带人像照片导入、BiRefNet-portrait GPU 高精度抠图与三平台选图工具")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_in = sub.add_parser("ingest", help="接收用户在对话中附带的人像照片（带背景原图自动 BiRefNet GPU 抠图；透明底 PNG 原样保留）并导入工作区")
    p_in.add_argument("--files", nargs="+", required=True, help="对话附带的图片路径（JPG/PNG/WebP）、.zip 压缩包或目录（支持多个）")
    p_in.add_argument("--portraits-dir", default="", help="工作区人像抠图缓存目录（默认 assets/portraits/）")
    p_in.add_argument("--model", default="", help="BiRefNet-portrait ONNX 权重路径（默认 .local/models/birefnet-portrait-fp16.onnx）")
    p_in.add_argument("--no-auto-matting", action="store_true", help="禁用自动 BiRefNet 抠图，仅接收已有透明通道的 RGBA PNG")
    p_in.add_argument("--single-pass", action="store_true", help="关闭宽图二阶段 ROI 精抠（默认开启）")
    p_in.add_argument("--no-save-to-pool", action="store_true", help="仅写入 --out-dir，不缓存到 assets/portraits/")
    p_in.add_argument("--replace-pool", action="store_true", help="导入前清空缓存目录中的旧 PNG（切换新一批人像时使用）")
    p_in.add_argument("--job-key", default="", help="可选：传入后直接用本次新导入的人像为该任务分配抖音/小红书/视频号三平台姿势")
    p_in.add_argument("--out-dir", default="", help="可选目标目录（例如 <job>/materials/covers/portraits/），配合 --job-key 自动拷贝并底边对齐裁切")
    p_in.add_argument("--no-trim", action="store_true", help="拷贝原文件不做多余透明边裁切")

    p_ls = sub.add_parser("list", help="扫描并校验工作区已导入的透明底 RGBA 人像 PNG（默认 assets/portraits/）")
    p_ls.add_argument("--portraits-dir", default="", help="人像目录（默认 assets/portraits/）")

    p_pk = sub.add_parser("pick", help="为单支视频按平台分配 3 张人像抠图（抖音/小红书/视频号）")
    p_pk.add_argument("--portraits-dir", default="", help="人像目录（默认 assets/portraits/）")
    p_pk.add_argument("--job-key", required=True, help="视频任务唯一标识（用于批次内稳定轮换姿势）")
    p_pk.add_argument("--out-dir", default="", help="可选目标目录（例如 <job>/materials/covers/portraits/），拷贝并做底边对齐透明裁切")
    p_pk.add_argument("--no-trim", action="store_true", help="拷贝原文件不做多余透明边裁切")

    args = p.parse_args()
    pdir = Path(args.portraits_dir).resolve() if args.portraits_dir else default_portraits_dir()

    if args.cmd == "ingest":
        out_d = Path(args.out_dir).resolve() if args.out_dir else None
        mpath = Path(args.model).resolve() if args.model else default_model_path()
        rc, res = ingest_files(
            file_args=args.files,
            portraits_dir=pdir,
            model_path=mpath,
            auto_matting=not args.no_auto_matting,
            two_pass_roi=not args.single_pass,
            save_to_pool=not args.no_save_to_pool,
            replace_pool=args.replace_pool,
            out_dir=out_d,
            job_key=args.job_key,
            trim=not args.no_trim,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return rc

    valid, invalid = scan_portraits(pdir)

    if args.cmd == "list":
        ok = len(valid) > 0
        print(
            json.dumps(
                {
                    "ok": ok,
                    "portraits_dir": rel_path(pdir),
                    "valid_count": len(valid),
                    "invalid_count": len(invalid),
                    "valid": [{k: v for k, v in it.items() if k != "abs_path"} for it in valid],
                    "invalid": invalid,
                    "hint": "" if ok else POOL_EMPTY_HINT,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0 if ok else 4

    if not valid:
        print(
            json.dumps(
                {
                    "ok": False,
                    "code": "PORTRAIT_POOL_EMPTY",
                    "portraits_dir": rel_path(pdir),
                    "invalid": invalid,
                    "message": POOL_EMPTY_HINT,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 4

    out_d = Path(args.out_dir).resolve() if args.out_dir else None
    res = pick_for_job(valid, args.job_key, copy_to=out_d, trim=not args.no_trim)
    res["ok"] = True
    res["portraits_dir"] = rel_path(pdir)
    res["invalid_ignored"] = invalid
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

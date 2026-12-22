#!/usr/bin/env python3
"""User-supplied transparent portrait cutout manager for v2_human_first studio covers.

Replaces automated video-frame matting (disabled by user decision due to edge precision):
- Primary intake (`ingest`): accepts transparent RGBA `.png` files (or `.zip` archives) attached by the user
  directly in chat, validates genuine alpha transparency, copies them into the workspace (`assets/portraits/`
  and/or `<job>/materials/covers/portraits/`), and optionally assigns 3 platform poses immediately.
- Secondary lookup (`pick` / `list`): reuses previously ingested RGBA cutouts from `assets/portraits/`
  (or `--portraits-dir`), rotating poses across Douyin / Xiaohongshu / Shipinhao and across batch jobs.
- Fails loudly with exit code 3 (attached files lack alpha channel) or exit code 4 (no cutouts available yet)
  so agents pause and ask the user to attach transparent cutout PNGs (or a `.zip`) in chat instead of ever
  falling back to imprecise auto-cutout.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Any

import cv2
import numpy as np


ALPHA_MISSING_HINT = (
    "检测到附件缺少有效透明通道（部分聊天窗口上传 PNG 时会自动转成不透明 JPG/RGB，或原图尚未去背）。"
    "请把透明底 RGBA 人像 PNG 打包成 .zip 附在对话中，或直接附带未压缩的透明底 PNG / 本地文件路径后重试。"
)

POOL_EMPTY_HINT = (
    "当前没有可用的用户精修透明底 RGBA 人像 PNG。按约定已关闭自动视频粗抠，"
    "请暂停并请用户在对话中直接附带精修透明底人像 PNG（建议 >= 3 张不同表情/手势；"
    "若担心聊天压缩丢透明通道可打包成 .zip 附带），收到后执行 "
    "`portrait_pool.py ingest --files <附件路径> --job-key <job_id> --out-dir <job>/materials/covers/portraits` 导入工作区并继续。"
)


def svp_root() -> Path:
    env_r = os.environ.get("SVP_ROOT", "").strip()
    if env_r and Path(env_r).is_dir():
        return Path(env_r).resolve()
    return Path(__file__).resolve().parents[4]


def default_portraits_dir() -> Path:
    return svp_root() / "assets" / "portraits"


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


def trim_transparent_padding(src_png: Path, dst_png: Path, pad_top: int = 20, pad_side: int = 20) -> dict[str, Any]:
    """Copy a user-provided RGBA cutout PNG with clean bottom-flush trim (zero pixel alteration inside subject)."""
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

    # Prefer distinct poses when n >= 3; if n == 1 or 2, mirror flip_x on reused pose so visual diversity stays high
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
            f"当前仅有 {n} 张有效透明人像抠图（建议在对话中附带 >= 3 张不同表情/手势 PNG，确保抖音/小红书/视频号姿势互不重复）"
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
    save_to_pool: bool = True,
    replace_pool: bool = False,
    out_dir: Path | None = None,
    job_key: str = "",
    trim: bool = True,
) -> tuple[int, dict[str, Any]]:
    """Ingest chat-attached portrait PNGs / ZIPs into workspace, validate RGBA alpha, and optionally pick."""
    payloads, rejected = _collect_input_payloads(file_args)
    valid_payloads: list[tuple[str, str, bytes, dict[str, Any]]] = []
    seen_hashes: set[str] = set()

    for label, stem, raw_bytes in payloads:
        info = inspect_transparent_bytes(raw_bytes, label)
        if not info["valid"]:
            rejected.append(info)
            continue
        h12 = info["sha256_12"]
        if h12 in seen_hashes:
            continue
        seen_hashes.add(h12)
        valid_payloads.append((label, stem, raw_bytes, info))

    if not valid_payloads:
        return 3, {
            "ok": False,
            "code": "NO_VALID_RGBA_ATTACHMENTS",
            "ingested_count": 0,
            "rejected_count": len(rejected),
            "rejected": rejected,
            "message": ALPHA_MISSING_HINT,
        }

    # Determine where canonical workspace copies live (must stay inside workspace, never reference external chat temp dir)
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
    for idx, (label, stem, raw_bytes, info) in enumerate(valid_payloads, start=1):
        h8 = info["sha256_12"][:8]
        fname = f"portrait-{idx:02d}-{_safe_stem(stem)}-{h8}.png"
        # Reuse existing file with identical content hash if already cached in store_dir
        existing_same = list(store_dir.glob(f"*-{h8}.png"))
        if existing_same:
            dst_p = existing_same[0]
        else:
            dst_p = store_dir / fname
            dst_p.write_bytes(raw_bytes)
        rec = {
            "file": rel_path(dst_p),
            "abs_path": str(dst_p.resolve()),
            "name": dst_p.name,
            "source_label": label,
            "size": info["size"],
            "transparent_ratio": info["transparent_ratio"],
            "fg_ratio": info["fg_ratio"],
            "sha256_12": info["sha256_12"],
            "valid": True,
        }
        ingested_items.append(rec)

    res: dict[str, Any] = {
        "ok": True,
        "portraits_dir": rel_path(store_dir),
        "saved_to_pool": save_to_pool,
        "ingested_count": len(ingested_items),
        "rejected_count": len(rejected),
        "ingested": [{k: v for k, v in it.items() if k != "abs_path"} for it in ingested_items],
        "rejected": rejected,
    }
    if rejected:
        res["warning"] = ALPHA_MISSING_HINT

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

    p = argparse.ArgumentParser(description="用户对话附带透明人像抠图导入、校验与三平台选图工具")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_in = sub.add_parser("ingest", help="将用户在对话中附带的透明底 RGBA 人像 PNG（或 .zip）导入工作区并校验")
    p_in.add_argument("--files", nargs="+", required=True, help="对话附带的图片路径、.zip 压缩包或目录（支持多个）")
    p_in.add_argument("--portraits-dir", default="", help="工作区人像缓存目录（默认 assets/portraits/）")
    p_in.add_argument("--no-save-to-pool", action="store_true", help="仅写入 --out-dir，不缓存到 assets/portraits/")
    p_in.add_argument("--replace-pool", action="store_true", help="导入前清空缓存目录中的旧 PNG（切换新一批人像时使用）")
    p_in.add_argument("--job-key", default="", help="可选：传入后直接用本次新导入的人像为该任务分配抖音/小红书/视频号三平台姿势")
    p_in.add_argument("--out-dir", default="", help="可选目标目录（例如 <job>/materials/covers/portraits/），配合 --job-key 自动拷贝并底边对齐裁切")
    p_in.add_argument("--no-trim", action="store_true", help="拷贝原文件不做多余透明边裁切")

    p_ls = sub.add_parser("list", help="扫描并校验工作区已导入的透明底 RGBA 人像 PNG（默认 assets/portraits/）")
    p_ls.add_argument("--portraits-dir", default="", help="人像目录（默认 assets/portraits/）")

    p_pk = sub.add_parser("pick", help="为单支视频按平台分配 3 张精修人像抠图（抖音/小红书/视频号）")
    p_pk.add_argument("--portraits-dir", default="", help="人像目录（默认 assets/portraits/）")
    p_pk.add_argument("--job-key", required=True, help="视频任务唯一标识（用于批次内稳定轮换姿势）")
    p_pk.add_argument("--out-dir", default="", help="可选目标目录（例如 <job>/materials/covers/portraits/），拷贝并做底边对齐透明裁切")
    p_pk.add_argument("--no-trim", action="store_true", help="拷贝原文件不做多余透明边裁切")

    args = p.parse_args()
    pdir = Path(args.portraits_dir).resolve() if args.portraits_dir else default_portraits_dir()

    if args.cmd == "ingest":
        out_d = Path(args.out_dir).resolve() if args.out_dir else None
        rc, res = ingest_files(
            file_args=args.files,
            portraits_dir=pdir,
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

#!/usr/bin/env python3
"""Local GPU/CPU portrait cutout utility for v2_human_first studio covers.

Uses the workspace-bundled MODNet ONNX model (`node_modules/openfilm/models/vision/portrait.onnx`)
via `rea-video/.venv` onnxruntime (auto CUDA GPU with CPU fallback) — zero external dependencies
and zero network calls.

Features:
- Automatic largest-foreground-component selection (removes stray chairs/wall lights).
- Subtle edge decontamination + gentle alpha fringe cleanup for crisp glasses & hair on dark studio backdrops.
- Tight bottom-anchored half-body crop so portraits sit naturally flush on vertical (3:4) and horizontal (4:3) covers.
- Optional override discovery from `assets/portraits/` when user supplies studio portraits.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import onnxruntime as ort


def svp_root() -> Path:
    env_r = os.environ.get("SVP_ROOT", "").strip()
    if env_r and Path(env_r).is_dir():
        return Path(env_r).resolve()
    return Path(__file__).resolve().parents[4]


def default_model_path() -> Path:
    return svp_root() / "node_modules" / "openfilm" / "models" / "vision" / "portrait.onnx"


def studio_portraits_dir() -> Path:
    return svp_root() / "assets" / "portraits"


def _round32(n: int) -> int:
    return max(32, int(round(n / 32.0)) * 32)


def _create_session(model_path: Path) -> ort.InferenceSession:
    ort.set_default_logger_severity(3)
    avail = ort.get_available_providers()
    providers = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in avail]
    if not providers:
        providers = ["CPUExecutionProvider"]
    opts = ort.SessionOptions()
    opts.log_severity_level = 3
    return ort.InferenceSession(str(model_path), sess_options=opts, providers=providers)


def infer_portrait_matte(bgr: np.ndarray, sess: ort.InferenceSession, ref_size: int = 512) -> np.ndarray:
    """Run MODNet portrait matting and return float32 alpha matte [0.0, 1.0] at original (H, W)."""
    h, w = bgr.shape[:2]
    if min(h, w) == 0:
        raise ValueError("Empty input image")
    scale = float(ref_size) / float(min(h, w))
    if max(h, w) * scale > 1024.0:
        scale = 1024.0 / float(max(h, w))
    rw = _round32(int(round(w * scale)))
    rh = _round32(int(round(h * scale)))

    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    resized = cv2.resize(rgb, (rw, rh), interpolation=cv2.INTER_AREA).astype(np.float32)
    inp = (resized / 127.5) - 1.0
    inp = np.transpose(inp, (2, 0, 1))[None, ...]

    in_name = sess.get_inputs()[0].name
    out_name = sess.get_outputs()[0].name
    pred = sess.run([out_name], {in_name: inp})[0]
    matte = np.squeeze(pred).astype(np.float32)
    matte = np.clip(matte, 0.0, 1.0)
    matte_full = cv2.resize(matte, (w, h), interpolation=cv2.INTER_CUBIC)
    return np.clip(matte_full, 0.0, 1.0)


def refine_cutout_rgba(
    bgr: np.ndarray,
    matte: np.ndarray,
    erode_px: int = 1,
    feather_sigma: float = 0.8,
    pad_top: int = 24,
    pad_side: int = 28,
    tight_crop: bool = True,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Keep primary person component, clean fringe halo, optionally crop bottom-anchored half-body RGBA."""
    h, w = bgr.shape[:2]

    # 1. Suppress background noise & retain largest connected component (main speaker)
    alpha = matte.copy()
    alpha[alpha < 0.08] = 0.0
    bin_mask = (alpha > 0.35).astype(np.uint8)
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(bin_mask, connectivity=8)
    if num_labels > 1:
        areas = stats[1:, cv2.CC_STAT_AREA]
        main_label = 1 + int(np.argmax(areas))
        keep_core = (labels == main_label).astype(np.uint8)
        # Allow soft hair/shoulder halo within 18px of main component
        k_dil = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (37, 37))
        keep_region = cv2.dilate(keep_core, k_dil, iterations=1)
        alpha = alpha * keep_region.astype(np.float32)

    # 2. Gentle 1px inward trim + smooth feather to remove bright studio wall rim
    if erode_px > 0:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (erode_px * 2 + 1, erode_px * 2 + 1))
        alpha_u8 = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
        eroded = cv2.erode(alpha_u8, k, iterations=1).astype(np.float32) / 255.0
        # Keep smooth transition where original alpha was fractional, trim outer 1px halo
        alpha = np.minimum(alpha, eroded * 1.15)
        alpha = np.clip(alpha, 0.0, 1.0)

    if feather_sigma > 0:
        alpha = cv2.GaussianBlur(alpha, (0, 0), sigmaX=feather_sigma, sigmaY=feather_sigma)

    # S-curve contrast boost on mid-alpha to prevent muddy semi-transparent background ghosts
    alpha = np.clip((alpha - 0.06) / 0.88, 0.0, 1.0)

    # 3. Color decontamination on translucent edge pixels (replace bright wall bleed with nearby solid person color)
    fringe = (alpha > 0.02) & (alpha < 0.85)
    clean_bgr = bgr.copy()
    if np.any(fringe):
        solid_mask = (alpha >= 0.85).astype(np.float32)[..., None]
        weighted = bgr.astype(np.float32) * solid_mask
        blur_w = cv2.GaussianBlur(weighted, (15, 15), 0)
        blur_m = cv2.GaussianBlur(solid_mask, (15, 15), 0)[..., None]
        est_fg = blur_w / np.maximum(blur_m, 1e-4)
        valid_est = (blur_m[..., 0] > 0.05) & fringe
        blend = np.clip((0.85 - alpha) / 0.85, 0.0, 1.0) * 0.72
        for c in range(3):
            clean_bgr[:, :, c] = np.where(
                valid_est,
                np.clip(bgr[:, :, c] * (1.0 - blend) + est_fg[:, :, c] * blend, 0, 255).astype(np.uint8),
                bgr[:, :, c],
            )

    # Slight clarity & skin-tone pop suitable for dark studio covers
    lab = cv2.cvtColor(clean_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    lab[:, :, 0] = np.clip(lab[:, :, 0] * 1.03, 0, 255)
    clean_bgr = cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)

    alpha_u8 = np.clip(alpha * 255.0, 0, 255).astype(np.uint8)
    bgra = np.dstack([clean_bgr, alpha_u8])

    ys, xs = np.where(alpha_u8 > 32)
    if len(xs) == 0 or len(ys) == 0:
        raise RuntimeError("No foreground portrait detected in image")

    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    fg_ratio = float(np.count_nonzero(alpha_u8 > 128)) / float(h * w)

    if tight_crop:
        cx0 = max(0, x0 - pad_side)
        cx1 = min(w, x1 + pad_side)
        cy0 = max(0, y0 - pad_top)
        # Keep bottom flush to image bottom if torso touches near bottom (clean bottom anchoring!)
        cy1 = h if (h - y1) <= 36 else min(h, y1 + 8)
        bgra = bgra[cy0:cy1, cx0:cx1]
        out_h, out_w = bgra.shape[:2]
        # Compute foreground horizontal centroid in cropped image
        ys_c, xs_c = np.where(bgra[:, :, 3] > 128)
        cx_ratio = float(xs_c.mean()) / float(out_w) if len(xs_c) else 0.5
    else:
        out_h, out_w = h, w
        cx_ratio = float(xs.mean()) / float(w)

    meta = {
        "orig_size": [w, h],
        "cutout_size": [out_w, out_h],
        "fg_ratio": round(fg_ratio, 4),
        "fg_center_x_ratio": round(cx_ratio, 4),
    }
    return bgra, meta


def cutout_file(
    in_path: Path,
    out_path: Path,
    sess: ort.InferenceSession,
    ref_size: int = 512,
    erode_px: int = 1,
    tight_crop: bool = True,
) -> dict[str, Any]:
    raw_bytes = np.fromfile(str(in_path), dtype=np.uint8)
    bgr = cv2.imdecode(raw_bytes, cv2.IMREAD_COLOR)
    if bgr is None:
        raise RuntimeError(f"Cannot read image: {in_path}")
    matte = infer_portrait_matte(bgr, sess, ref_size=ref_size)
    bgra, meta = refine_cutout_rgba(bgr, matte, erode_px=erode_px, tight_crop=tight_crop)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ok, enc = cv2.imencode(".png", bgra)
    if not ok:
        raise RuntimeError(f"Failed to encode PNG: {out_path}")
    enc.tofile(str(out_path))
    meta["input"] = str(in_path)
    meta["output"] = str(out_path)
    return meta


def list_studio_portraits() -> list[Path]:
    d = studio_portraits_dir()
    if not d.is_dir():
        return []
    exts = {".png", ".jpg", ".jpeg", ".webp"}
    return sorted([p for p in d.iterdir() if p.is_file() and p.suffix.lower() in exts])


def main() -> int:
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            try:
                _s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    p = argparse.ArgumentParser(description="本地 GPU 人像抠图工具（MODNet portrait.onnx，供四封面合成使用）")
    p.add_argument("--input", help="单张待抠图图片路径")
    p.add_argument("--output", help="单张透明 PNG 输出路径")
    p.add_argument("--inputs", nargs="*", help="批量待抠图图片路径列表")
    p.add_argument("--out-dir", help="批量输出目录（自动命名为 <stem>-cutout.png）")
    p.add_argument("--prefer-studio-portraits", action="store_true", help="若 assets/portraits/ 有用户预放高清棚拍照，优先对其中图片抠图/复用")
    p.add_argument("--ref-size", type=int, default=512, help="推理短边分辨率（默认 512）")
    p.add_argument("--erode", type=int, default=1, help="边缘内缩像素（默认 1，去细框眼镜/发丝灰边）")
    p.add_argument("--no-crop", action="store_true", help="保留原图尺寸不做紧致裁切")
    p.add_argument("--model", default="", help="可选自定义 portrait.onnx 路径")
    args = p.parse_args()

    model_p = Path(args.model) if args.model else default_model_path()
    if not model_p.is_file():
        print(json.dumps({"ok": False, "error": f"portrait.onnx not found: {model_p}"}, ensure_ascii=False))
        return 2

    sess = _create_session(model_p)
    provider = sess.get_providers()[0] if sess.get_providers() else "CPUExecutionProvider"

    results: list[dict[str, Any]] = []
    if args.input:
        in_p = Path(args.input)
        out_p = Path(args.output) if args.output else in_p.with_name(f"{in_p.stem}-cutout.png")
        results.append(cutout_file(in_p, out_p, sess, ref_size=args.ref_size, erode_px=args.erode, tight_crop=not args.no_crop))
    else:
        src_list: list[Path] = []
        if args.prefer_studio_portraits:
            src_list = list_studio_portraits()
        if not src_list and args.inputs:
            src_list = [Path(x) for x in args.inputs]
        if not src_list:
            print(json.dumps({"ok": False, "error": "请提供 --input 或 --inputs"}, ensure_ascii=False))
            return 2
        out_d = Path(args.out_dir) if args.out_dir else src_list[0].parent
        for sp in src_list:
            out_p = out_d / f"{sp.stem}-cutout.png"
            results.append(cutout_file(sp, out_p, sess, ref_size=args.ref_size, erode_px=args.erode, tight_crop=not args.no_crop))

    print(
        json.dumps(
            {
                "ok": True,
                "provider": provider,
                "model": str(model_p),
                "count": len(results),
                "items": results,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

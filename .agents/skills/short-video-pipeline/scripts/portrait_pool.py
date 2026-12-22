#!/usr/bin/env python3
"""User-supplied transparent portrait cutout pool manager for v2_human_first studio covers.

Replaces automated video-frame matting (disabled by user decision due to edge precision):
- Reads user-provided transparent RGBA `.png` portraits from `assets/portraits/` (or `--portraits-dir`).
- Verifies every candidate PNG has a genuine alpha transparency channel (rejects opaque screenshots/JPGs).
- Deterministically assigns distinct poses across Douyin / Xiaohongshu / Shipinhao and rotates across batch jobs.
- Fails loudly with exit code 4 when `assets/portraits/` is empty so agents pause and request user cutouts
  instead of silently falling back to imprecise auto-cutout.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np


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


def inspect_transparent_png(png_path: Path) -> dict[str, Any]:
    raw = np.fromfile(str(png_path), dtype=np.uint8)
    img = cv2.imdecode(raw, cv2.IMREAD_UNCHANGED)
    if img is None:
        return {"file": rel_path(png_path), "valid": False, "reason": "unreadable_image"}
    h, w = img.shape[:2]
    channels = img.shape[2] if img.ndim == 3 else 1
    if channels != 4:
        return {
            "file": rel_path(png_path),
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
            "file": rel_path(png_path),
            "valid": False,
            "size": [w, h],
            "transparent_ratio": round(transparent_ratio, 4),
            "reason": "opaque_alpha_channel_not_a_cutout",
        }
    if fg_ratio < 0.04:
        return {
            "file": rel_path(png_path),
            "valid": False,
            "size": [w, h],
            "fg_ratio": round(fg_ratio, 4),
            "reason": "mostly_empty_transparent_png",
        }
    return {
        "file": rel_path(png_path),
        "abs_path": str(png_path.resolve()),
        "name": png_path.name,
        "valid": True,
        "size": [w, h],
        "transparent_ratio": round(transparent_ratio, 4),
        "fg_ratio": round(fg_ratio, 4),
    }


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
        raise RuntimeError("No valid transparent RGBA cutout PNGs found in assets/portraits/")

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
            f"assets/portraits/ 当前仅有 {n} 张透明人像抠图（建议放 >= 3 张不同表情/手势 PNG，确保抖音/小红书/视频号姿势互不重复）"
        )
    return {"pool_size": n, "job_key": job_key, "assigned": assigned, "warnings": warnings}


def main() -> int:
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            try:
                _s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    p = argparse.ArgumentParser(description="用户精修透明人像抠图库（assets/portraits/）校验与三平台选图工具")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_ls = sub.add_parser("list", help="扫描并校验 assets/portraits/ 中全部透明底 RGBA 人像 PNG")
    p_ls.add_argument("--portraits-dir", default="", help="人像库目录（默认 assets/portraits/）")

    p_pk = sub.add_parser("pick", help="为单支视频按平台分配 3 张精修人像抠图（抖音/小红书/视频号）")
    p_pk.add_argument("--portraits-dir", default="", help="人像库目录（默认 assets/portraits/）")
    p_pk.add_argument("--job-key", required=True, help="视频任务唯一标识（用于批次内稳定轮换姿势）")
    p_pk.add_argument("--out-dir", default="", help="可选目标目录（例如 <job>/materials/covers/portraits/），拷贝并做底边对齐透明裁切")
    p_pk.add_argument("--no-trim", action="store_true", help="拷贝原文件不做多余透明边裁切")

    args = p.parse_args()
    pdir = Path(args.portraits_dir).resolve() if args.portraits_dir else default_portraits_dir()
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
                    "hint": ""
                    if ok
                    else "assets/portraits/ 暂无可用的透明底 RGBA 人像 PNG，请先请用户提供精修人像抠图放入该目录（严禁自动从视频粗抠）",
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
                    "message": "assets/portraits/ 中没有检测到有效透明底 RGBA 人像 PNG。按约定已关闭自动视频粗抠，请暂停并请用户把精修人像抠图（透明底 PNG，建议 >= 3 张不同姿势）放入 assets/portraits/ 后继续。",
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

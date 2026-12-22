#!/usr/bin/env python3
"""Modular v2_human_first QC gate, audio cut-point snapper, and batch auditor.

Loaded by `qc_video.py` when `--qc-profile v2_human_first` is selected (or auto-detected
from `job.json`/`run.json`), leaving `v1_legacy` untouched for instant rollback safety.
Single source of truth: `config/{accounts,platforms,compliance-lexicon}.json`.
"""

from __future__ import annotations

import array
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any


def svp_root() -> Path:
    env_r = os.environ.get("SVP_ROOT", "").strip()
    if env_r and Path(env_r).is_dir():
        return Path(env_r).resolve()
    return Path(__file__).resolve().parents[4]


def config_dir() -> Path:
    return svp_root() / ".agents" / "skills" / "short-video-pipeline" / "config"


def load_json_config(name: str) -> dict[str, Any]:
    fp = config_dir() / name
    return json.loads(fp.read_text(encoding="utf-8"))


def rel_path(p: Path) -> str:
    try:
        return p.resolve().relative_to(svp_root()).as_posix()
    except Exception:
        return p.as_posix()


def find_job_meta(path_hint: Path | None) -> dict[str, Any]:
    if not path_hint:
        return {}
    cur = path_hint.resolve()
    if cur.is_file():
        cur = cur.parent
    root = svp_root()
    for _ in range(5):
        for fname in ("job.json", "run.json"):
            cand = cur / fname
            if cand.is_file():
                try:
                    obj = json.loads(cand.read_text(encoding="utf-8"))
                    if isinstance(obj, dict):
                        return obj
                except Exception:
                    pass
        if cur == root or cur.parent == cur:
            break
        cur = cur.parent
    return {}


def resolve_qc_profile(path_hint: Path | None, explicit_profile: str = "auto") -> str:
    if explicit_profile in {"v1_legacy", "v2_human_first"}:
        return explicit_profile
    meta = find_job_meta(path_hint)
    prof = str(meta.get("qc_profile") or "").strip()
    if prof in {"v1_legacy", "v2_human_first"}:
        return prof
    if path_hint:
        norm = path_hint.resolve().as_posix()
        if "/runs/batches/" in norm:
            return "v2_human_first"
    return "v1_legacy"


def _ffmpeg_bin() -> str:
    return os.environ.get("FFMPEG_BIN", "ffmpeg")


def _probe_dom_with_playwright(
    html_files: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, str | None]:
    """Run workspace Node + playwright-core to measure real getBoundingClientRect() boxes."""
    root = svp_root()
    pw_mod = root / "node_modules" / "playwright-core"
    if not pw_mod.exists():
        return None, "playwright-core not installed in workspace node_modules"

    script = r"""
const fs = require('fs');
const path = require('path');
const { chromium } = require(process.argv[2]);
const jobs = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));

(async () => {
  const browser = await chromium.launch({ headless: true });
  const results = {};
  try {
    for (const job of jobs) {
      const ctx = await browser.newContext({ viewport: { width: job.width || 1080, height: job.height || 1920 } });
      const page = await ctx.newPage();
      const fileUrl = 'file:///' + job.file.replace(/\\/g, '/');
      await page.goto(fileUrl, { waitUntil: 'load', timeout: 15000 });
      await page.evaluate(async () => {
        if (window.film && window.film.ready) {
          try { await window.film.ready; } catch (_) {}
        }
        if (document.fonts && document.fonts.ready) {
          try { await document.fonts.ready; } catch (_) {}
        }
      });
      const samples = [];
      const times = job.times && job.times.length ? job.times : [null];
      for (const t of times) {
        if (t !== null) {
          await page.evaluate((sec) => {
            if (window.film && typeof window.film.frame === 'function') {
              window.film.frame(sec);
            }
          }, t);
        }
        const boxes = await page.evaluate(() => {
          const sels = document.querySelectorAll('[data-qc-overlay="true"], [data-qc-subtitle="true"], [data-qc-cover-title="true"]');
          const out = [];
          for (const el of sels) {
            const st = window.getComputedStyle(el);
            const op = parseFloat(st.opacity || '1');
            if (st.display === 'none' || st.visibility === 'hidden' || op <= 0.05) continue;
            const r = el.getBoundingClientRect();
            if (r.width <= 1 || r.height <= 1) continue;
            out.push({
              id: el.id || '',
              role: el.hasAttribute('data-qc-cover-title') ? 'cover_title' : (el.hasAttribute('data-qc-subtitle') ? 'subtitle' : 'overlay'),
              x: Math.round(r.left),
              y: Math.round(r.top),
              w: Math.round(r.width),
              h: Math.round(r.height),
              right: Math.round(r.right),
              bottom: Math.round(r.bottom),
              text: (el.innerText || '').trim().slice(0, 80)
            });
          }
          return out;
        });
        samples.push({ t, boxes });
      }
      results[job.id] = samples;
      await ctx.close();
    }
  } finally {
    await browser.close();
  }
  process.stdout.write(JSON.stringify(results));
})().catch((err) => {
  process.stderr.write(String(err && err.stack || err));
  process.exit(1);
});
"""
    with tempfile.TemporaryDirectory() as td:
        td_p = Path(td)
        js_p = td_p / "probe_dom.cjs"
        jobs_p = td_p / "jobs.json"
        js_p.write_text(script, encoding="utf-8")
        jobs_p.write_text(json.dumps(html_files, ensure_ascii=False), encoding="utf-8")
        env = os.environ.copy()
        pw_browsers = root / "browsers" / "ms-playwright"
        if pw_browsers.is_dir():
            env["PLAYWRIGHT_BROWSERS_PATH"] = str(pw_browsers)
        try:
            proc = subprocess.run(
                ["node", str(js_p), str(pw_mod), str(jobs_p)],
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=45,
            )
        except Exception as e:
            return None, f"playwright_exec_error: {e}"
        if proc.returncode != 0:
            return None, f"playwright_exit_{proc.returncode}: {(proc.stderr or '')[:240]}"
        try:
            return json.loads(proc.stdout), None
        except Exception as e:
            return None, f"playwright_json_error: {e}"


def _rect_intersection_area(a: dict[str, int], b: dict[str, int]) -> int:
    x0 = max(a["x"], b["x"])
    y0 = max(a["y"], b["y"])
    x1 = min(a["right"], b["right"])
    y1 = min(a["bottom"], b["bottom"])
    if x1 <= x0 or y1 <= y0:
        return 0
    return (x1 - x0) * (y1 - y0)


def _extract_scene_sample_times(txt: str) -> list[float]:
    """Extract representative active timestamps from scene JS/JSON so late overlays (>2.5s) are also DOM-probed."""
    mids: list[float] = []
    for m in re.finditer(
        r'["\']?start["\']?\s*:\s*([0-9]+(?:\.[0-9]+)?)\s*,\s*["\']?end["\']?\s*:\s*([0-9]+(?:\.[0-9]+)?)',
        txt,
    ):
        s, e = float(m.group(1)), float(m.group(2))
        if e > s:
            mids.append(round(s + (e - s) * 0.5, 2))
    if not mids:
        # Also detect compact tuple arrays like [1.2, 3.4, "text"]
        for m in re.finditer(r"\[\s*([0-9]+(?:\.[0-9]+)?)\s*,\s*([0-9]+(?:\.[0-9]+)?)\s*,", txt):
            s, e = float(m.group(1)), float(m.group(2))
            if e > s and e <= 600.0:
                mids.append(round(s + (e - s) * 0.5, 2))
    base = [0.5, 1.5, 2.5]
    if not mids:
        return base
    uniq = sorted(set(mids))
    # Pick up to 5 evenly spread midpoints across the timeline, unioned with opening probes
    if len(uniq) > 5:
        idxs = [int(round(i * (len(uniq) - 1) / 4.0)) for i in range(5)]
        picked = [uniq[i] for i in idxs]
    else:
        picked = uniq
    combined = sorted(set(base + picked))
    return combined[:8]


def preflight_film_v2(film_dir: Path, style_slot: str = "auto") -> dict[str, Any]:
    """Fast pre-render v2_human_first check: 0.00s speaker, determinism, single subtitle source, Playwright DOM UI safety."""
    platforms_cfg = load_json_config("platforms.json")
    accounts_cfg = load_json_config("accounts.json")
    airbags = platforms_cfg["v2_safety_airbags"]
    ui_zones = platforms_cfg["ui_exclusion_zones_1080x1920"]
    job_meta = find_job_meta(film_dir)

    hard_failures: list[str] = []
    warnings: list[str] = []
    skipped_gates: list[str] = []
    checks: dict[str, Any] = {
        "qc_profile": "v2_human_first",
        "account_group": job_meta.get("account_group"),
        "engine_id": job_meta.get("engine_id"),
        "speaker_videos_found": 0,
        "speaker_at_0s": False,
        "ai_visual_count": 0,
        "dom_probes": {},
    }

    film_html_p = film_dir / "film.html"
    if not film_html_p.is_file():
        hard_failures.append(f"film.html 不存在: {rel_path(film_html_p)}")
        return {
            "mode": "preflight-film",
            "qc_profile": "v2_human_first",
            "film_dir": rel_path(film_dir),
            "checks": checks,
            "hard_failures": hard_failures,
            "warnings": warnings,
            "skipped_gates": skipped_gates,
            "passed": False,
        }

    html = film_html_p.read_text(encoding="utf-8", errors="replace")

    # Parse <style> class rules & keyframes to inspect object-fit and zoom animations on speaker videos
    css_classes: dict[str, str] = {}
    zoom_keyframes: set[str] = set()
    for st_m in re.finditer(r"<style\b[^>]*>(.*?)</style>", html, flags=re.IGNORECASE | re.DOTALL):
        css_txt = st_m.group(1)
        for kf_m in re.finditer(r"@keyframes\s+([\w-]+)\s*\{(.*?)\}\s*\}", css_txt, flags=re.DOTALL):
            kf_name, kf_body = kf_m.group(1), kf_m.group(2)
            scales = [float(x) for x in re.findall(r"scale\s*[:(]\s*([0-9.]+)", kf_body, flags=re.I)]
            if any(sc > 1.005 for sc in scales):
                zoom_keyframes.add(kf_name)
        for cls_m in re.finditer(r"\.([\w-]+)\s*\{([^}]*)\}", css_txt, flags=re.DOTALL):
            cname = cls_m.group(1)
            css_classes[cname] = (css_classes.get(cname, "") + "\n" + cls_m.group(2)).strip()

    ffprobe_bin = os.environ.get("FFPROBE_BIN", "ffprobe")
    dims_cache: dict[str, tuple[int, int] | None] = {}

    def _probe_src_dims(src_rel: str) -> tuple[int, int] | None:
        clean = src_rel.split("#", 1)[0].strip()
        if not clean:
            return None
        if clean in dims_cache:
            return dims_cache[clean]
        fp = (film_dir / clean).resolve()
        if not fp.is_file():
            dims_cache[clean] = None
            return None
        try:
            out = subprocess.check_output(
                [
                    ffprobe_bin,
                    "-v",
                    "error",
                    "-select_streams",
                    "v:0",
                    "-show_entries",
                    "stream=width,height",
                    "-of",
                    "csv=p=0:s=x",
                    str(fp),
                ],
                text=True,
                timeout=10,
            ).strip()
            parts = out.splitlines()[0].split("x")
            res_d = (int(parts[0]), int(parts[1])) if len(parts) == 2 else None
        except Exception:
            res_d = None
        dims_cache[clean] = res_d
        return res_d

    # 1. Speaker detection (explicit data-role="speaker" OR legacy filename pattern, excluding data-role="broll")
    vid_tags = re.findall(r"<video\b[^>]*>", html, flags=re.IGNORECASE | re.DOTALL)
    speaker_re = re.compile(r"(?:^|[/\\])(?:clip|speaker|talking|master-clip|0[0-4]-)", re.IGNORECASE)
    speaker_vids: list[dict[str, Any]] = []
    all_vids: list[dict[str, Any]] = []
    for tag in vid_tags:
        id_m = re.search(r'\bid=["\']([^"\']+)["\']', tag, re.I)
        src_m = re.search(r'src=["\']([^"\']+)["\']', tag, re.I)
        at_m = re.search(r'\bat=["\']([0-9.]+)["\']', tag, re.I)
        role_m = re.search(r'data-role=["\']([^"\']+)["\']', tag, re.I)
        close_m = re.search(r'data-closeup=["\'](true|1)["\']', tag, re.I)
        class_m = re.search(r'\bclass=["\']([^"\']+)["\']', tag, re.I)
        style_m = re.search(r'style=["\']([^"\']+)["\']', tag, re.I)
        vid_id = id_m.group(1) if id_m else ""
        src = src_m.group(1) if src_m else ""
        at_s = float(at_m.group(1)) if at_m else 0.0
        role = (role_m.group(1) if role_m else "").lower()
        cls_list = (class_m.group(1).split() if class_m else [])
        st = style_m.group(1) if style_m else ""
        combined_css = "\n".join([css_classes.get(c, "") for c in cls_list] + [st])
        sc_m = re.search(r"scale\s*[:(]\s*([0-9.]+)", combined_css, re.I)
        scale_val = float(sc_m.group(1)) if sc_m else 1.0
        of_matches = re.findall(r"object-fit\s*:\s*([a-z-]+)", combined_css, re.I)
        obj_fit = of_matches[-1].lower() if of_matches else ""
        w_m = re.search(r"(?<![-\w])width\s*:\s*([0-9.]+)px", combined_css, re.I)
        h_m = re.search(r"(?<![-\w])height\s*:\s*([0-9.]+)px", combined_css, re.I)
        has_zoom_anim = any(
            kf in combined_css for kf in zoom_keyframes
        )
        rec = {
            "id": vid_id or src.split("#", 1)[0],
            "src": src,
            "at": at_s,
            "role": role,
            "closeup": bool(close_m),
            "scale": scale_val,
            "object_fit": obj_fit,
            "box_w": float(w_m.group(1)) if w_m else None,
            "box_h": float(h_m.group(1)) if h_m else None,
            "has_zoom_anim": has_zoom_anim,
        }
        all_vids.append(rec)
        if role == "broll":
            continue
        if role == "speaker" or speaker_re.search(src.split("#", 1)[0]):
            speaker_vids.append(rec)

    # Fix Trap 2: if a single-take full-bleed video uses a business filename, don't silently skip speaker checks!
    if not speaker_vids and all_vids:
        non_broll = [v for v in all_vids if "broll" not in v["src"].lower() and v["role"] != "broll"]
        speaker_vids = non_broll or all_vids[:1]
        warnings.append("未在 <video> 标明 data-role=\"speaker\"，已回退为主视频轨执行口播校验（建议显式写 data-role=\"speaker\"）")

    checks["speaker_videos_found"] = len(speaker_vids)
    if not speaker_vids:
        hard_failures.append("v2_human_first 要求至少存在 1 段真人口播 <video>，当前 film.html 未检出主讲人视频轨")
    else:
        earliest_spk = min(v["at"] for v in speaker_vids)
        checks["earliest_speaker_at_sec"] = earliest_spk
        checks["speaker_at_0s"] = earliest_spk <= 0.15
        if earliest_spk > 0.15:
            hard_failures.append(
                f"违反 0.00s 真人开口铁律：首个真人口播 <video> 延迟至 at={earliest_spk:.2f}s（硬上限 <= 0.15s，严禁无脸前导 PPT 片头）"
            )
        # Check speaker scale + landscape zero-crop scale-only guardrail
        enforce_zero_crop = bool(airbags.get("landscape_speaker_zero_crop", True))
        land_ar_thr = float(airbags.get("landscape_aspect_threshold", 1.25))
        for v in speaker_vids:
            max_sc = airbags["max_speaker_scale_closeup"] if v["closeup"] else airbags["max_speaker_scale_normal"]
            if v["scale"] > max_sc + 0.005:
                hard_failures.append(
                    f"口播镜头缩放超限: {v['src']} scale={v['scale']:.2f} > 上限 {max_sc:.2f}"
                )
            if enforce_zero_crop:
                dims = _probe_src_dims(v["src"])
                if dims and dims[1] > 0:
                    src_ar = dims[0] / float(dims[1])
                    if src_ar > land_ar_thr:
                        if v["object_fit"] != "contain":
                            hard_failures.append(
                                f"横屏口播严禁裁剪放大: {v['id']} 原片 {dims[0]}x{dims[1]} ({src_ar:.2f}:1)，"
                                f"当前 object-fit={v['object_fit'] or 'unset'}；必须使用 object-fit: contain 零裁剪仅等比缩放（主口播 1080x608 / 画中画 356x200）"
                            )
                        if v["box_w"] and v["box_h"] and v["box_h"] > 0:
                            box_ar = v["box_w"] / v["box_h"]
                            if abs(box_ar - src_ar) / src_ar > 0.12:
                                hard_failures.append(
                                    f"横屏口播排布框比例失真: {v['id']} 原片 {dims[0]}x{dims[1]} ({src_ar:.2f}:1)，"
                                    f"排布框 {int(v['box_w'])}x{int(v['box_h'])} ({box_ar:.2f}:1)；须与原片等比（如 1080x608 或 356x200）"
                                )
                        if v["scale"] > 1.005 or v["has_zoom_anim"]:
                            hard_failures.append(
                                f"横屏零裁剪口播禁止叠加推镜放大: {v['id']}（仅允许原比例等比缩放防大脸）"
                            )

    # 2. Check scenes/*.html for pure frame(t) determinism & single subtitle source
    scenes_dir = film_dir / "scenes"
    dom_jobs: list[dict[str, Any]] = []
    if scenes_dir.is_dir():
        for sf in sorted(scenes_dir.glob("*.html")):
            txt = sf.read_text(encoding="utf-8", errors="replace")
            for bad_name, bad_re in [
                ("setTimeout", r"\bsetTimeout\s*\("),
                ("setInterval", r"\bsetInterval\s*\("),
                ("requestAnimationFrame", r"\brequestAnimationFrame\s*\("),
                ("CSS transition", r"(?<![-\w])transition\s*:"),
            ]:
                if re.search(bad_re, txt):
                    hard_failures.append(f"非确定性语法禁用 ({bad_name}): {rel_path(sf)}")
            is_sub = "subtitle" in sf.name.lower()
            if not is_sub and re.search(r'\bid=["\']sub-line["\']|\bconst\s+CUES\s*=', txt):
                hard_failures.append(f"违反单一字幕源铁律：前景动效页 {sf.name} 严禁私自内绘口播字幕")
            if 'data-qc-overlay="true"' in txt or 'data-qc-subtitle="true"' in txt:
                dom_jobs.append(
                    {
                        "id": sf.name,
                        "file": str(sf.resolve()),
                        "width": 1080,
                        "height": 1920,
                        "times": _extract_scene_sample_times(txt),
                    }
                )

    # 3. Playwright real DOM bounding-box UI safety & area ratio gate
    if dom_jobs:
        dom_res, dom_err = _probe_dom_with_playwright(dom_jobs)
        if dom_err or dom_res is None:
            skipped_gates.append(f"playwright_dom_preflight: {dom_err}")
            warnings.append(f"Playwright 真实 DOM 几何探针未运行（已记录到 skipped_gates）: {dom_err}")
        else:
            checks["dom_probes"] = dom_res
            ui_rects = [
                ("top_status_bar", ui_zones["top_status_bar"]),
                ("right_action_rail", ui_zones["right_action_rail"]),
                ("bottom_caption_bar", ui_zones["bottom_caption_bar"]),
            ]
            for scene_name, samples in dom_res.items():
                for samp in samples:
                    boxes = samp.get("boxes") or []
                    overlay_area = 0
                    for idx_a, b in enumerate(boxes):
                        # One-sided platform UI avoidance (NO 540px left-side shrinkage!)
                        for zname, zr in ui_rects:
                            z_box = {"x": zr["x0"], "y": zr["y0"], "right": zr["x1"], "bottom": zr["y1"]}
                            if _rect_intersection_area(b, z_box) > 0:
                                hard_failures.append(
                                    f"DOM 越界侵入平台 {zname}: {scene_name} @t={samp['t']}s box={b['x']},{b['y']}..{b['right']},{b['bottom']}"
                                )
                        if b["role"] == "overlay":
                            overlay_area += b["w"] * b["h"]
                        for b2 in boxes[idx_a + 1 :]:
                            if _rect_intersection_area(b, b2) > 0:
                                hard_failures.append(
                                    f"同屏 DOM 元素重叠: {scene_name} @t={samp['t']}s ({b['id']} vs {b2['id']})"
                                )
                    area_ratio = overlay_area / float(1080 * 1920)
                    if area_ratio > airbags["video_overlay_max_area_ratio"]:
                        hard_failures.append(
                            f"浮层总面积超标({area_ratio:.1%} > {airbags['video_overlay_max_area_ratio']:.0%}): {scene_name} @t={samp['t']}s（严禁退回全屏 PPT 卡片）"
                        )

    # 4. Credits & AI visual default check
    credits_p = film_dir / "assets" / "credits.json"
    if credits_p.is_file():
        try:
            cr = json.loads(credits_p.read_text(encoding="utf-8"))
            assets = cr if isinstance(cr, list) else (cr.get("assets") or cr.get("items") or [])
            ai_vis = [
                a
                for a in assets
                if isinstance(a, dict)
                and (a.get("ai_generated") or str(a.get("type") or "").startswith(("ai_image", "ai_video", "flow_")))
                and str(a.get("type") or "") not in {"ai_bgm", "bgm", "sfx"}
            ]
            checks["ai_visual_count"] = len(ai_vis)
            if ai_vis and not job_meta.get("ai_visual_enabled", False):
                warnings.append(
                    f"检出 {len(ai_vis)} 项 AI 视觉资产，而 v2_human_first 默认关闭 Flow AI 视觉（若确需启用须在三平台勾选 AI 生成声明）"
                )
        except Exception as e:
            warnings.append(f"读取 credits.json 失败: {e}")

    return {
        "mode": "preflight-film",
        "qc_profile": "v2_human_first",
        "film_dir": rel_path(film_dir),
        "style_slot": style_slot,
        "checks": checks,
        "hard_failures": hard_failures,
        "warnings": warnings,
        "skipped_gates": skipped_gates,
        "passed": len(hard_failures) == 0,
    }


def _measure_first_voice_ms(video_path: Path) -> tuple[float | None, str | None]:
    """Measure first non-silent voice onset within opening 3.0s using FFmpeg silencedetect."""
    cmd = [
        _ffmpeg_bin(),
        "-hide_banner",
        "-i",
        str(video_path),
        "-t",
        "3.5",
        "-af",
        "silencedetect=noise=-34dB:d=0.06",
        "-f",
        "null",
        "-",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20)
    except Exception as e:
        return None, str(e)
    stderr = proc.stderr or ""
    starts = [float(x) for x in re.findall(r"silence_start:\s*([0-9.]+)", stderr)]
    ends = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", stderr)]
    # If silence begins right at t <= 0.05s, voice onset is its silence_end (or >3500ms if never ends)
    if starts and starts[0] <= 0.06:
        if ends:
            return round(ends[0] * 1000.0, 1), None
        return 3500.0, None
    return 0.0, None


def _extract_frame_bgr(video_path: Path, t_sec: float, out_png: Path) -> bool:
    cmd = [
        _ffmpeg_bin(),
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{t_sec:.3f}",
        "-i",
        str(video_path),
        "-frames:v",
        "1",
        str(out_png),
    ]
    proc = subprocess.run(cmd, capture_output=True, timeout=20)
    return proc.returncode == 0 and out_png.is_file()


def _detect_face_box_bgr(bgr: Any, qc_mod: Any) -> tuple[dict[str, Any] | None, str | None]:
    """Detect primary speaker face bbox using workspace offline YuNet model (from qc_video._get_face_models)."""
    try:
        models = qc_mod._get_face_models()
    except Exception as e:
        return None, f"face_model_load_error: {e}"
    if not models:
        return None, "offline_face_models_unavailable"
    detector = models[0]
    h, w = bgr.shape[:2]
    try:
        detector.setInputSize((w, h))
        _, faces = detector.detect(bgr)
    except Exception as e:
        return None, f"yunet_detect_error: {e}"
    if faces is None or len(faces) == 0:
        return {"has_face": False, "face_width_pct": 0.0}, None
    # Pick largest face
    best = max(faces, key=lambda f: float(f[2] * f[3]))
    fx, fy, fw, fh = float(best[0]), float(best[1]), float(best[2]), float(best[3])
    return {
        "has_face": True,
        "x": int(round(fx)),
        "y": int(round(fy)),
        "w": int(round(fw)),
        "h": int(round(fh)),
        "right": int(round(fx + fw)),
        "bottom": int(round(fy + fh)),
        "face_width_pct": round((fw / max(w, 1)) * 100.0, 2),
        "crown_top_px": max(0, int(round(fy - fh * 0.28))),
        "chin_bottom_px": min(h, int(round(fy + fh))),
    }, None


def _estimate_band_contrast(bgr: Any, box: dict[str, int]) -> float:
    """Estimate WCAG luminance contrast ratio between top-decile foreground and bottom-decile background inside text box."""
    h, w = bgr.shape[:2]
    x0 = max(0, min(w - 1, box["x"]))
    y0 = max(0, min(h - 1, box["y"]))
    x1 = max(x0 + 1, min(w, box["right"]))
    y1 = max(y0 + 1, min(h, box["bottom"]))
    roi = bgr[y0:y1, x0:x1]
    if roi.size == 0:
        return 1.0
    # Relative luminance from sRGB
    rgb = roi[:, :, ::-1].astype("float32") / 255.0
    lin = ((rgb + 0.055) / 1.055) ** 2.4
    lin[rgb <= 0.04045] = rgb[rgb <= 0.04045] / 12.92
    lum = 0.2126 * lin[:, :, 0] + 0.7152 * lin[:, :, 1] + 0.0722 * lin[:, :, 2]
    flat = lum.reshape(-1)
    flat.sort()
    n = len(flat)
    lo = float(flat[max(0, int(n * 0.08))])
    hi = float(flat[min(n - 1, int(n * 0.94))])
    return round((hi + 0.05) / (lo + 0.05), 2)


_EMOJI_RE = re.compile(
    "["
    "\U0001F300-\U0001FAFF"
    "\u2600-\u27BF"
    "\uFE0F"
    "]+",
    flags=re.UNICODE,
)

_CLICKBAIT_CUE_RE = re.compile(
    r"(?:骗|坑|傻眼|露馅|翻车|连夜|别再|千万|居然|竟然|竟|白烧|白花|血亏|亏穿|亏惨|踩坑|吓|醒醒|惊呆|震惊|彻底|真敢|小心|完蛋|真相|扒开|狠|甩锅|糊弄|演戏|买单|傻了|慌了|炸了|离谱|扎心|崩溃|看呆|后悔|白干|全废|套路|揭穿|当场|直接|死穴|致命|\d+%|\d+万|\d+倍)"
)


def _norm_cjk_chars(s: str) -> str:
    return re.sub(r"[\s,，.。!！?？、:：;；\"'“”‘’()（）\[\]【】「」『』\-—–·•|/\\]+", "", s or "").lower()


def _text_bigram_sim(a: str, b: str) -> float:
    na, nb = _norm_cjk_chars(a), _norm_cjk_chars(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    if len(na) < 2 or len(nb) < 2:
        sa, sb = set(na), set(nb)
    else:
        sa = {na[i : i + 2] for i in range(len(na) - 1)}
        sb = {nb[i : i + 2] for i in range(len(nb) - 1)}
    inter = len(sa & sb)
    union = len(sa | sb)
    return float(inter) / float(union) if union else 0.0


def _find_banned_copy_symbols(text: str, banned_list: list[str], ban_emojis: bool = True) -> list[str]:
    found: list[str] = []
    for sym in banned_list:
        if sym and sym in text and sym not in found:
            found.append(sym)
    if ban_emojis:
        em = _EMOJI_RE.findall(text)
        if em:
            found.append(f"emoji({em[0]})")
    return found


def _compute_dhash64_bgr(img: Any) -> int:
    import cv2  # type: ignore

    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (9, 8), interpolation=cv2.INTER_AREA)
    bits = 0
    for r in range(8):
        for c in range(8):
            bits = (bits << 1) | (1 if int(small[r, c]) > int(small[r, c + 1]) else 0)
    return bits


def _hamming64(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def audit_publish_v2(
    publish_json_path: Path,
    ai_visual_count: int,
    hard_failures: list[str],
    warnings: list[str],
) -> dict[str, Any]:
    """Tiered 2026 compliance, copy cleanliness, cross-platform cover distinctness & conversion check."""
    plat_cfg = load_json_config("platforms.json")
    lex_cfg = load_json_config("compliance-lexicon.json")
    data = json.loads(publish_json_path.read_text(encoding="utf-8"))
    req_tag = str(plat_cfg.get("required_fixed_tag", "CAIO")).strip().lower()
    tier1 = lex_cfg.get("tier1_hard_block", {})
    cross_map = lex_cfg.get("cross_platform_mask_map", {})
    exemptions = lex_cfg.get("platform_self_reference_exemptions", {})
    jargon_ban = lex_cfg.get("abstract_jargon_cover_ban", [])
    cover_policy = plat_cfg.get("cover_policy", {})
    copy_policy = plat_cfg.get("copy_policy", {})
    banned_syms = list(copy_policy.get("banned_copy_symbols") or [])
    ban_emojis = bool(copy_policy.get("ban_emojis_in_copy", True))

    platforms_node = data.get("platforms") if isinstance(data.get("platforms"), dict) else data
    summary: dict[str, Any] = {"required_fixed_tag": plat_cfg.get("required_fixed_tag"), "platforms": {}}

    slogan_enabled = bool(plat_cfg.get("corporate_slogan_enabled", False))
    slogan_text = str(plat_cfg.get("corporate_slogan_text") or "").strip()
    cover_titles_by_plat: dict[str, str] = {}

    for pname, pspec in plat_cfg["platforms"].items():
        pobj = platforms_node.get(pname)
        if not isinstance(pobj, dict):
            continue
        title = str(pobj.get("title") or "")
        desc = str(pobj.get("desc") or "")
        raw_ct = pobj.get("cover_title")
        if isinstance(raw_ct, list):
            cover_title = " ".join(str(x).strip() for x in raw_ct if str(x).strip())
        else:
            cover_title = str(raw_ct or "")
        if cover_title.strip():
            cover_titles_by_plat[pname] = cover_title.strip()
        pinned = str(pobj.get("pinned_comment") or "")
        native_decl = str(pobj.get("native_declaration") or "")
        raw_topics = pobj.get("topics") or []
        if isinstance(raw_topics, str):
            topics = [t.strip().lstrip("#") for t in re.split(r"[,，\s]+", raw_topics) if t.strip()]
        else:
            topics = [str(t).strip().lstrip("#") for t in raw_topics if str(t).strip()]

        # 1. Hard length & format checks
        if len(title) > pspec["title_max_chars"]:
            hard_failures.append(f"[{pname}] title 超长({len(title)} > {pspec['title_max_chars']})")
        if "title_min_chars" in pspec and len(title) < pspec["title_min_chars"]:
            hard_failures.append(f"[{pname}] title 过短({len(title)} < {pspec['title_min_chars']})")
        if pspec.get("title_no_spaces_strict") and re.search(r"[,，.。!！、—\-()（）\[\]【】/\\|\s\r\n]", title):
            hard_failures.append(f"[{pname}] 短标题含禁用标点或空格: {title}")
        desc_hard_max = pspec.get("desc_hard_max_chars") or pspec.get("desc_max_chars")
        if desc_hard_max and len(desc) > int(desc_hard_max):
            hard_failures.append(f"[{pname}] desc 超长({len(desc)} > {desc_hard_max})")
        if pspec.get("desc_max_lines"):
            non_empty_lines = [ln for ln in desc.splitlines() if ln.strip()]
            if len(non_empty_lines) > int(pspec["desc_max_lines"]):
                warnings.append(f"[{pname}] desc 行数偏多({len(non_empty_lines)} 行 > 建议 {pspec['desc_max_lines']} 行)")
        rec_range = pspec.get("desc_recommended_chars")
        if isinstance(rec_range, list) and len(rec_range) == 2 and pname == "douyin" and len(desc) > max(90, int(rec_range[1])):
            warnings.append(f"[{pname}] desc 偏长({len(desc)} 字 > 建议留白上限 90 字)")
        if len(topics) > pspec["topics_max"]:
            hard_failures.append(f"[{pname}] 话题超限({len(topics)} > {pspec['topics_max']})")
        if "topics_min" in pspec and len(topics) < pspec["topics_min"]:
            warnings.append(f"[{pname}] 话题偏少({len(topics)} < 推荐下限 {pspec['topics_min']})")
        if req_tag and req_tag not in {t.lower() for t in topics}:
            hard_failures.append(f"[{pname}] 缺少作者保留固定标签 #{plat_cfg.get('required_fixed_tag')}")
        if not slogan_enabled and slogan_text and slogan_text in desc:
            warnings.append(f"[{pname}] desc 含已停用的强塞企业口号 '{slogan_text}'（v2_human_first 默认关闭强塞口号）")

        # 1b. Copy cleanliness (no special symbols or emojis hurting copy-paste)
        for fld_name, fld_val in [("title", title), ("desc", desc), ("pinned_comment", pinned)]:
            bad_syms = _find_banned_copy_symbols(fld_val, banned_syms, ban_emojis=ban_emojis)
            if bad_syms:
                hard_failures.append(
                    f"[{pname}] {fld_name} 含禁用特殊符号或表情 {bad_syms}（只保留中文常用标点「，。？！、：」与换行，便于直接复制粘贴）"
                )

        # 1c. Shipinhao short title clickbait check
        short_title_clickbait = None
        if pname == "shipinhao" and copy_policy.get("shipinhao_short_title_clickbait_required", True):
            short_title_clickbait = bool(_CLICKBAIT_CUE_RE.search(title))
            if not short_title_clickbait:
                warnings.append(
                    f"[shipinhao] 短标题 '{title}' 偏平淡，缺少情绪冲突/悬念反转等标题党特征词（如 骗惨/傻眼/露馅/翻车/连夜/白烧/别再/千万）"
                )

        # 2. Tier 1 hard redlines + cross-platform masking (with self-reference exemption!)
        full_text = "\n".join([title, desc, cover_title, pinned])
        for cat, patterns in tier1.items():
            for pat in patterns:
                m = re.search(pat, full_text, flags=re.IGNORECASE)
                if m:
                    hard_failures.append(f"[{pname}] 命中 Tier1 合规红线({cat}): '{m.group(0)}'")

        plat_exempt = set(exemptions.get(pname, []))
        cross_check_text = full_text
        for ex_w in sorted(plat_exempt, key=len, reverse=True):
            if ex_w:
                cross_check_text = cross_check_text.replace(ex_w, "")
        for word in cross_map.keys():
            if word in plat_exempt:
                continue
            if word in cross_check_text:
                hard_failures.append(f"[{pname}] 未脱敏跨平台友商名 '{word}'（应替换为 '{cross_map[word]}'）")

        # 3. Colloquial cover check
        for jw in jargon_ban:
            if jw in cover_title:
                warnings.append(f"[{pname}] 封面标题含书面公文词 '{jw}'，建议改用口语化痛点直球")

        # 4. AI declaration alignment
        has_ai_decl = bool(re.search(r"勾选.*AI|内容由AI生成|含AI合成|AI\s*生成", native_decl, re.I)) and not bool(
            re.search(r"无需勾选|不含AI", native_decl, re.I)
        )
        if ai_visual_count > 0 and not has_ai_decl:
            hard_failures.append(f"[{pname}] 片中含 {ai_visual_count} 项 AI 视觉资产，native_declaration 必须提示勾选平台 AI 生成声明")
        if ai_visual_count == 0 and has_ai_decl:
            warnings.append(f"[{pname}] 成片零 AI 视觉资产，native_declaration 误标勾选 AI 声明（会损伤 B2B 真人信任）")

        # 5. Conversion bridge presence check
        if not pinned.strip():
            warnings.append(f"[{pname}] 缺少置顶诊断首评 pinned_comment（建议补充三选一业务痛点提问承接转化）")

        plat_rec: dict[str, Any] = {
            "title_len": len(title),
            "desc_len": len(desc),
            "topics_count": len(topics),
            "has_required_tag": req_tag in {t.lower() for t in topics},
            "has_pinned_comment": bool(pinned.strip()),
        }
        if short_title_clickbait is not None:
            plat_rec["short_title_has_clickbait"] = short_title_clickbait
        summary["platforms"][pname] = plat_rec

    # 6. Cross-platform cover_title distinctness hard gate
    if cover_policy.get("require_distinct_cover_title_per_platform", True) and len(cover_titles_by_plat) >= 2:
        max_sim = float(cover_policy.get("max_cross_platform_cover_title_similarity", 0.65))
        pnames = list(cover_titles_by_plat.keys())
        for i in range(len(pnames)):
            for j in range(i + 1, len(pnames)):
                pa, pb = pnames[i], pnames[j]
                sim = _text_bigram_sim(cover_titles_by_plat[pa], cover_titles_by_plat[pb])
                if sim >= max_sim:
                    hard_failures.append(
                        f"跨平台封面标题雷同({pa} vs {pb}, 相似度={sim:.2f} >= {max_sim:.2f}): "
                        f"'{cover_titles_by_plat[pa]}' vs '{cover_titles_by_plat[pb]}'（抖音/小红书/视频号必须各写不同标题党封面文案）"
                    )

    # 7. Clean copy.md Markdown-clutter gate (no >, **, `)
    if copy_policy.get("ban_markdown_in_copy_md", True):
        copy_md_p = publish_json_path.parent / "copy.md"
        if copy_md_p.is_file():
            cm_txt = copy_md_p.read_text(encoding="utf-8", errors="replace")
            md_hits: list[str] = []
            if re.search(r"(?m)^\s*>\s*", cm_txt):
                md_hits.append("引用符号(> )")
            if "**" in cm_txt:
                md_hits.append("加粗符号(**)")
            if "`" in cm_txt:
                md_hits.append("反引号(`)")
            if re.search(r"(?m)^\s*-\s+", cm_txt):
                md_hits.append("列表符号(- )")
            if md_hits:
                hard_failures.append(
                    f"copy.md 含 Markdown 复制干扰符号 {md_hits}（请用 batch_allocator.py render-copy 生成顶格纯文本格式）"
                )

    if not summary["platforms"]:
        warnings.append("publish.json 未包含任何已配置平台 (douyin/xhs/shipinhao)")

    return summary


def audit_render_v2(
    video: Path,
    film_dir: Path | None,
    covers_dir: Path | None,
    publish_json: Path | None,
    out_dir: Path | None,
    style_slot: str,
    qc_mod: Any,
    skip_covers: bool = False,
) -> dict[str, Any]:
    """Full v2_human_first post-render gate with 4 deterministic safety airbags & telemetry."""
    plat_cfg = load_json_config("platforms.json")
    airbags = plat_cfg["v2_safety_airbags"]
    job_meta = find_job_meta(film_dir or video)

    hard_failures: list[str] = []
    warnings: list[str] = []
    skipped_gates: list[str] = []

    probe = qc_mod.ffprobe_json(video)
    fmt = probe.get("format", {})
    streams = probe.get("streams", [])
    v_st = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_st = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = float(fmt.get("duration", 0) or 0)
    w = int(v_st.get("width", 0)) if v_st else 0
    h = int(v_st.get("height", 0)) if v_st else 0
    if (w, h) != (1080, 1920):
        hard_failures.append(f"分辨率必须为竖版 1080x1920，实测 {w}x{h}")
    audio_metrics: dict[str, Any] = {}
    if not a_st:
        hard_failures.append("成片缺少音频轨")
    else:
        sr = int(a_st.get("sample_rate", 0) or 0)
        if sr < 44100:
            hard_failures.append(f"音频采样率过低: {sr} Hz（需 48000 Hz）")
        try:
            audio_metrics = qc_mod.analyze_audio_segment(video) or {}
            tp = audio_metrics.get("true_peak_dbtp")
            ilufs = audio_metrics.get("integrated_lufs")
            if tp is not None:
                if tp > -0.5:
                    hard_failures.append(f"音频真峰值削波超限: {tp:.2f} dBTP > -0.5 dBTP")
                elif tp > -1.0:
                    warnings.append(f"音频真峰值偏高: {tp:.2f} dBTP（建议 <= -1.0 dBTP）")
            if ilufs is not None and ilufs < -32.0:
                hard_failures.append(f"成片音频整体过轻或近静音: {ilufs:.1f} LUFS < -32.0 LUFS")
        except Exception as e:
            skipped_gates.append(f"audio_loudness_probe: {e}")
            warnings.append(f"音频响度检测未运行: {e}")

    # 1. Run preflight v2 if film_dir provided
    preflight_res = None
    ai_visual_count = 0
    if film_dir and (film_dir / "film.html").is_file():
        preflight_res = preflight_film_v2(film_dir, style_slot)
        hard_failures.extend(preflight_res["hard_failures"])
        warnings.extend(preflight_res["warnings"])
        skipped_gates.extend(preflight_res["skipped_gates"])
        ai_visual_count = int(preflight_res["checks"].get("ai_visual_count", 0))

    # 2. Airbag 1: 0.00s Real-Human Dual-Channel Gate (Audio onset + 4-frame FaceMesh + safezone-first2s.png)
    first_voice_ms, fv_err = _measure_first_voice_ms(video)
    if fv_err is not None or first_voice_ms is None:
        skipped_gates.append(f"first_voice_onset: {fv_err}")
        hard_failures.append(f"首句人声起音检测失败（禁止静默跳过）: {fv_err}")
    elif first_voice_ms > airbags["first_voice_max_ms"]:
        hard_failures.append(
            f"开场静音/无人声超时: first_voice_at={first_voice_ms:.0f}ms > 硬上限 {airbags['first_voice_max_ms']}ms（全 5 槽均禁止无声前导）"
        )

    first2s_samples: list[dict[str, Any]] = []
    face_ok_frames = 0
    check_dir = out_dir or (video.parent / "check")
    check_dir.mkdir(parents=True, exist_ok=True)
    first2s_grid_path: Path | None = None

    try:
        import cv2  # type: ignore
        import numpy as np  # type: ignore

        tiles = []
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            for idx, ts in enumerate(airbags["first2s_sample_times_sec"]):
                eff_t = min(ts, max(0.05, duration - 0.1))
                fp = td_p / f"f{idx}.png"
                if not _extract_frame_bgr(video, eff_t, fp):
                    first2s_samples.append({"t": eff_t, "error": "extract_failed"})
                    continue
                bgr = cv2.imread(str(fp))
                if bgr is None:
                    first2s_samples.append({"t": eff_t, "error": "imread_failed"})
                    continue
                y_mean = float(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).mean())
                if idx == 0 and (y_mean < 12.0 or y_mean > 246.0):
                    hard_failures.append(f"首帧异常纯黑或纯白: t={eff_t}s Y_mean={y_mean:.1f}")
                finfo, ferr = _detect_face_box_bgr(bgr, qc_mod)
                ok = False
                if ferr:
                    skipped_gates.append(f"first2s_facemesh_t{eff_t}: {ferr}")
                    first2s_samples.append({"t": eff_t, "y_mean": round(y_mean, 1), "error": ferr})
                else:
                    ok = bool(finfo and finfo.get("has_face") and finfo.get("face_width_pct", 0) >= airbags["first2s_min_face_width_pct"])
                    if ok:
                        face_ok_frames += 1
                    first2s_samples.append({"t": eff_t, "y_mean": round(y_mean, 1), "face": finfo, "ok": ok})
                    if finfo and finfo.get("has_face"):
                        cv2.rectangle(bgr, (finfo["x"], finfo["y"]), (finfo["right"], finfo["bottom"]), (0, 220, 80), 4)
                # Annotate tile
                cv2.putText(
                    bgr,
                    f"t={eff_t:.2f}s face={'OK' if ok else 'NO'} Y={y_mean:.0f}",
                    (28, 72),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    1.5,
                    (0, 255, 255),
                    3,
                )
                tiles.append(cv2.resize(bgr, (360, 640)))

        if len(tiles) == 4:
            row1 = np.hstack([tiles[0], tiles[1]])
            row2 = np.hstack([tiles[2], tiles[3]])
            grid = np.vstack([row1, row2])
            first2s_grid_path = check_dir / "safezone-first2s.png"
            cv2.imwrite(str(first2s_grid_path), grid)

        if any(s.get("error") for s in first2s_samples) and face_ok_frames < airbags["first2s_min_face_frames"]:
            hard_failures.append("首 2 秒人脸模型未正常运行，无法确认 0.00s 真人出镜（禁止静默跳过）")
        elif face_ok_frames < airbags["first2s_min_face_frames"]:
            hard_failures.append(
                f"首 2 秒真人出镜不足: 仅 {face_ok_frames}/4 帧检出主讲人脸（硬门禁 >= {airbags['first2s_min_face_frames']} 帧且脸宽 >= {airbags['first2s_min_face_width_pct']}%）"
            )
        max_fw_pct = float(airbags.get("first2s_max_face_width_pct", 30.0))
        oversized_frames = [
            round(float((s.get("face") or {}).get("face_width_pct", 0.0)), 1)
            for s in first2s_samples
            if (s.get("face") or {}).get("has_face")
            and float((s.get("face") or {}).get("face_width_pct", 0.0)) > max_fw_pct
        ]
        if len(oversized_frames) >= 2:
            hard_failures.append(
                f"首 2 秒人脸占比过大（过裁大头拦截）: {len(oversized_frames)}/4 帧脸宽超上限 {max_fw_pct:.1f}%（实测 {oversized_frames}%），横屏源片必须零裁剪仅等比缩放"
            )
    except Exception as e:
        skipped_gates.append(f"first2s_cv_check: {e}")
        hard_failures.append(f"首 2 秒视觉检查异常（禁止静默放行）: {e}")

    # 3. Airbag 2: 4-Cover Cutout Studio Covers (Douyin 3:4 + 4:3, XHS 3:4, Shipinhao 3:4) + Face No-Fly Zone + Contrast + Cross-Platform Distinctness
    covers_summary: dict[str, Any] = {}
    eff_covers_dir = None if skip_covers else covers_dir
    if not skip_covers and eff_covers_dir is None and film_dir is not None:
        cand_cd = film_dir.parent / "covers"
        if cand_cd.is_dir():
            eff_covers_dir = cand_cd

    if eff_covers_dir and eff_covers_dir.is_dir():
        try:
            import cv2  # type: ignore

            cover_policy = plat_cfg.get("cover_policy", {})
            plat_primary_dhash: dict[str, int] = {}

            for pname, pspec in plat_cfg["platforms"].items():
                cov_specs = pspec.get("covers") or [
                    {
                        "variant": "default",
                        "width": pspec["cover_width"],
                        "height": pspec["cover_height"],
                        "aspect": pspec.get("cover_aspect", ""),
                        "suffix": pspec["cover_suffix"],
                    }
                ]
                found_variants: list[tuple[dict[str, Any], Path]] = []
                missing_variants: list[str] = []
                for cspec in cov_specs:
                    matches = sorted(eff_covers_dir.glob(f"*{cspec['suffix']}"))
                    if matches:
                        found_variants.append((cspec, matches[0]))
                    else:
                        missing_variants.append(str(cspec.get("variant") or cspec["suffix"]))

                # Backward-compatible fallback for older single-cover Douyin 9:16 runs
                if not found_variants and pname == "douyin":
                    leg_matches = sorted(eff_covers_dir.glob("*-douyin.png"))
                    if leg_matches:
                        found_variants.append(
                            (
                                {
                                    "variant": "legacy_9x16",
                                    "width": 1080,
                                    "height": 1920,
                                    "aspect": "9:16",
                                    "suffix": "-douyin.png",
                                },
                                leg_matches[0],
                            )
                        )
                        warnings.append(
                            "[douyin] 仍在使用旧版单张 9:16 封面；新标准要求同时输出抖音 3:4 (1080x1440) 与 4:3 (1440x1080) 两张人像抠图封面"
                        )
                elif found_variants and missing_variants:
                    hard_failures.append(
                        f"[{pname}] 封面变体不完整，缺少 {missing_variants}（抖音须同时输出 3:4 [1080x1440] 与 4:3 [1440x1080] 两张封面）"
                    )

                for cspec, cf in found_variants:
                    vkey = pname if len(cov_specs) == 1 and cspec.get("variant") != "legacy_9x16" else f"{pname}_{cspec['variant']}"
                    img = cv2.imread(str(cf))
                    if img is None:
                        hard_failures.append(f"封面无法读取: {rel_path(cf)}")
                        continue
                    ch, cw = img.shape[:2]
                    if (cw, ch) != (cspec["width"], cspec["height"]):
                        hard_failures.append(
                            f"[{vkey}] 封面尺寸错误: {cw}x{ch} != {cspec['width']}x{cspec['height']}"
                        )
                    if pname not in plat_primary_dhash:
                        plat_primary_dhash[pname] = _compute_dhash64_bgr(img)
                    finfo, ferr = _detect_face_box_bgr(img, qc_mod)
                    if ferr:
                        skipped_gates.append(f"cover_face_{vkey}: {ferr}")
                    elif not (finfo and finfo.get("has_face")):
                        warnings.append(f"[{vkey}] 封面未检出清晰人像脸部（v2_human_first 要求人像抠图真人封面）")
                    else:
                        cover_max_fw = float(airbags.get("cover_max_face_width_pct", 30.0))
                        cfw = float(finfo.get("face_width_pct", 0.0))
                        if cfw > cover_max_fw:
                            hard_failures.append(
                                f"[{vkey}] 封面人脸占比过大（过裁大头拦截）: {cfw:.1f}% > 上限 {cover_max_fw:.1f}%，请缩小抠图缩放比保持双肩舒展"
                            )
                    html_cands = [
                        cf.with_suffix(".html"),
                        eff_covers_dir / f"{vkey}.html",
                        eff_covers_dir / f"{pname}.html",
                        eff_covers_dir / f"cover-{vkey}.html",
                    ]
                    if film_dir is not None:
                        mc = film_dir.parent / "materials" / "covers"
                        html_cands.extend([mc / cf.with_suffix(".html").name, mc / f"{vkey}.html", mc / f"{pname}.html"])
                    html_cand = next((p for p in html_cands if p.is_file()), None)
                    cover_rec: dict[str, Any] = {"file": rel_path(cf), "size": [cw, ch], "face": finfo}
                    if html_cand is None:
                        skipped_gates.append(f"cover_dom_{vkey}: sibling cover html not found")
                        warnings.append(f"[{vkey}] 未找到封面源 HTML，无法执行 Face No-Fly Zone 与局部对比度核验（已记录到 skipped_gates）")
                    else:
                        # Verify user-supplied transparent RGBA portrait cutout when cover_policy requires it
                        if cover_policy.get("require_rgba_transparency", False) and cspec.get("variant") != "legacy_9x16":
                            html_src = html_cand.read_text(encoding="utf-8", errors="replace")
                            cm = re.search(r'"cutoutImage"\s*:\s*"([^"]+)"', html_src) or re.search(r'"image"\s*:\s*"([^"]+)"', html_src)
                            if cm:
                                img_ref = cm.group(1).strip()
                                ref_p = (html_cand.parent / img_ref).resolve()
                                if not ref_p.is_file():
                                    hard_failures.append(f"[{vkey}] 封面引用的人像抠图文件不存在: {img_ref}")
                                else:
                                    import numpy as np  # type: ignore

                                    raw_b = np.fromfile(str(ref_p), dtype=np.uint8)
                                    raw_img = cv2.imdecode(raw_b, cv2.IMREAD_UNCHANGED)
                                    has_alpha = (
                                        raw_img is not None
                                        and raw_img.ndim == 3
                                        and raw_img.shape[2] == 4
                                        and (float(np.count_nonzero(raw_img[:, :, 3] < 250)) / float(raw_img.shape[0] * raw_img.shape[1])) >= 0.05
                                    )
                                    if not has_alpha:
                                        hard_failures.append(
                                            f"[{vkey}] 封面未使用透明底人像抠图 RGBA PNG（实测 '{img_ref}' 无透明通道；请先将用户对话附带的人像照片经 portrait_pool.py ingest［BiRefNet-portrait GPU 抠图］处理后使用）"
                                        )
                                    else:
                                        cover_rec["portrait_cutout_rgba"] = True
                        dom_c, dom_err = _probe_dom_with_playwright(
                            [{"id": vkey, "file": str(html_cand.resolve()), "width": cw, "height": ch, "times": [None]}]
                        )
                        if dom_err or not dom_c:
                            skipped_gates.append(f"cover_dom_{vkey}: {dom_err}")
                        else:
                            tboxes = (dom_c.get(vkey) or [{}])[0].get("boxes") or []
                            total_area = sum(b["w"] * b["h"] for b in tboxes)
                            area_r = total_area / float(cw * ch)
                            cover_rec["title_area_ratio"] = round(area_r, 3)
                            if area_r > airbags["cover_text_max_area_ratio"]:
                                hard_failures.append(
                                    f"[{vkey}] 封面标题面积超标({area_r:.1%} > {airbags['cover_text_max_area_ratio']:.0%})"
                                )
                            min_cr: float | None = None
                            for b in tboxes:
                                if pname == "douyin" and (ch / float(max(1, cw))) > 1.55:
                                    crop = plat_cfg["douyin_profile_3x4_crop_1080x1920"]
                                    y_max = crop["y1"] - 20
                                    if b["y"] < crop["y0"] or b["bottom"] > y_max:
                                        hard_failures.append(
                                            f"[{vkey}] 封面标题越出主页 3:4 网格安全区 (y={b['y']}..{b['bottom']}, 需 {crop['y0']}..{y_max})"
                                        )
                                if finfo and finfo.get("has_face"):
                                    exp = airbags["face_no_fly_expand_ratio"]
                                    chin_exp = min(exp, 0.05)
                                    nf = {
                                        "x": int(finfo["x"] - finfo["w"] * exp),
                                        "y": int(finfo["y"] - finfo["h"] * exp),
                                        "right": int(finfo["right"] + finfo["w"] * exp),
                                        "bottom": int(finfo["bottom"] + finfo["h"] * chin_exp),
                                    }
                                    if _rect_intersection_area(b, nf) > 0:
                                        hard_failures.append(
                                            f"[{vkey}] 封面标题压住人脸禁飞区 (title={b['y']}..{b['bottom']}, face={nf['y']}..{nf['bottom']})"
                                        )
                                cr = _estimate_band_contrast(img, b)
                                min_cr = cr if min_cr is None else min(min_cr, cr)
                                if cr < airbags["min_local_contrast_ratio"]:
                                    hard_failures.append(
                                        f"[{vkey}] 封面文字局部对比度不足({cr:.2f}:1 < {airbags['min_local_contrast_ratio']}:1)"
                                    )
                            if min_cr is not None:
                                cover_rec["local_contrast"] = min_cr
                    covers_summary[vkey] = cover_rec

            # Cross-platform visual distinctness check (Douyin vs XHS vs Shipinhao)
            if cover_policy.get("require_distinct_cover_visual_per_platform", True) and len(plat_primary_dhash) >= 2:
                min_dist = int(cover_policy.get("min_cross_platform_cover_dhash_distance", 7))
                pkeys = list(plat_primary_dhash.keys())
                for i in range(len(pkeys)):
                    for j in range(i + 1, len(pkeys)):
                        pa, pb = pkeys[i], pkeys[j]
                        dist = _hamming64(plat_primary_dhash[pa], plat_primary_dhash[pb])
                        if dist < min_dist:
                            hard_failures.append(
                                f"跨平台封面画面高度雷同({pa} vs {pb}, dHash距离={dist} < {min_dist})，三平台须使用不同人像抠图与差异化排版"
                            )
        except Exception as e:
            skipped_gates.append(f"cover_cv_audit: {e}")

    # 4. Airbag 3: Tiered publish.json compliance
    pub_summary = None
    if publish_json and publish_json.is_file():
        pub_summary = audit_publish_v2(publish_json, ai_visual_count, hard_failures, warnings)

    # 5. Airbag 4: Structured production-telemetry.json & qc-report.json
    telemetry = {
        "schema_version": "2.0",
        "recorded_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "qc_profile": "v2_human_first",
        "batch_id": job_meta.get("batch_id"),
        "job_id": job_meta.get("job_id"),
        "account_group": job_meta.get("account_group"),
        "engine_id": job_meta.get("engine_id"),
        "source_sha256": job_meta.get("source_sha256"),
        "shoot_session_id": job_meta.get("shoot_session_id"),
        "allocation_mode": job_meta.get("allocation_mode"),
        "duration_sec": round(duration, 2),
        "audio_integrated_lufs": audio_metrics.get("integrated_lufs"),
        "audio_true_peak_dbtp": audio_metrics.get("true_peak_dbtp"),
        "first_voice_at_ms": first_voice_ms,
        "first2s_face_ok_frames": face_ok_frames,
        "ai_visual_count": ai_visual_count,
        "skipped_gates": skipped_gates,
        "passed": len(hard_failures) == 0,
    }
    (check_dir / "production-telemetry.json").write_text(
        json.dumps(telemetry, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    report = {
        "mode": "audit-render",
        "qc_profile": "v2_human_first",
        "video": rel_path(video),
        "duration_sec": round(duration, 2),
        "resolution": [w, h],
        "audio_metrics": audio_metrics,
        "first_voice_at_ms": first_voice_ms,
        "first2s_samples": first2s_samples,
        "safezone_first2s": rel_path(first2s_grid_path) if first2s_grid_path else None,
        "preflight": preflight_res,
        "covers": covers_summary,
        "publish": pub_summary,
        "telemetry_path": rel_path(check_dir / "production-telemetry.json"),
        "skipped_gates": skipped_gates,
        "hard_failures": hard_failures,
        "warnings": warnings,
        "passed": len(hard_failures) == 0,
    }
    (check_dir / "qc-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report


def snap_cut_points(media_path: Path, times: list[float], window_ms: int = 150) -> dict[str, Any]:
    """Snap EDL cut timestamps to lowest-RMS quiet valley + nearest zero-crossing within +-window_ms."""
    sr = 16000
    win_s = max(0.03, window_ms / 1000.0)
    snapped_results: list[dict[str, Any]] = []

    for orig_t in times:
        ss = max(0.0, orig_t - win_s)
        dur = (orig_t + win_s) - ss
        cmd = [
            _ffmpeg_bin(),
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            f"{ss:.4f}",
            "-t",
            f"{dur:.4f}",
            "-i",
            str(media_path),
            "-ac",
            "1",
            "-ar",
            str(sr),
            "-f",
            "s16le",
            "-",
        ]
        proc = subprocess.run(cmd, capture_output=True, timeout=20)
        if proc.returncode != 0 or len(proc.stdout) < 64:
            snapped_results.append({"original_sec": orig_t, "snapped_sec": orig_t, "delta_ms": 0.0, "note": "pcm_empty"})
            continue
        samples = array.array("h")
        samples.frombytes(proc.stdout[: len(proc.stdout) - (len(proc.stdout) % 2)])
        n = len(samples)
        frame_len = max(80, int(sr * 0.01))  # 10ms RMS window
        hop = max(40, frame_len // 2)
        best_rms = float("inf")
        best_idx = n // 2
        for i in range(0, max(1, n - frame_len), hop):
            seg = samples[i : i + frame_len]
            rms = math.sqrt(sum(s * s for s in seg) / float(len(seg)))
            if rms < best_rms:
                best_rms = rms
                best_idx = i + frame_len // 2
        # Refine to nearest zero-crossing within +-5ms of valley center
        zc_idx = best_idx
        search_r = min(80, best_idx, n - 1 - best_idx)
        for off in range(0, search_r):
            for cand in (best_idx + off, best_idx - off):
                if 0 < cand < n and ((samples[cand - 1] <= 0 <= samples[cand]) or (samples[cand - 1] >= 0 >= samples[cand])):
                    zc_idx = cand
                    break
            else:
                continue
            break
        snapped_t = round(ss + zc_idx / float(sr), 4)
        rms_db = round(20.0 * math.log10(max(best_rms / 32768.0, 1e-6)), 1)
        snapped_results.append(
            {
                "original_sec": orig_t,
                "snapped_sec": snapped_t,
                "delta_ms": round((snapped_t - orig_t) * 1000.0, 1),
                "valley_rms_db": rms_db,
            }
        )

    return {
        "media": rel_path(media_path),
        "window_ms": window_ms,
        "recommended_crossfade_ms": 25,
        "points": snapped_results,
    }


def audit_batch_v2(batch_manifest_path: Path) -> dict[str, Any]:
    """Audit v2_human_first batch manifest for zero same-day audio overlap, cooldown, reuse enrichment & delivery integrity."""
    manifest = json.loads(batch_manifest_path.read_text(encoding="utf-8"))
    jobs = manifest.get("jobs") or []
    cooldown = int(manifest.get("reuse_cooldown_days", 14))
    hard_failures: list[str] = []
    warnings: list[str] = []

    seen_date_sha: dict[tuple[str, str], str] = {}
    by_sha: dict[str, list[dict[str, Any]]] = {}
    by_job_id: dict[str, dict[str, Any]] = {j["job_id"]: j for j in jobs if "job_id" in j}

    # Load persistent ledger index for cross-batch reuse parent lookup
    ledger_by_job_id: dict[str, dict[str, Any]] = {}
    ledger_fp = svp_root() / "runs" / "allocation-ledger.jsonl"
    if ledger_fp.is_file():
        for ln in ledger_fp.read_text(encoding="utf-8", errors="replace").splitlines():
            ln = ln.strip()
            if not ln:
                continue
            try:
                obj = json.loads(ln)
                if isinstance(obj, dict) and obj.get("job_id") and obj.get("engine_id"):
                    ledger_by_job_id[str(obj["job_id"])] = obj
            except Exception:
                continue

    for j in jobs:
        jid = j.get("job_id", "?")
        sched = str(j.get("scheduled_date") or "")
        sha = str(j.get("source_sha256") or "")
        if not sched or not sha:
            hard_failures.append(f"[{jid}] 缺少 scheduled_date 或 source_sha256")
            continue
        k = (sched, sha)
        if k in seen_date_sha:
            hard_failures.append(
                f"同日同音源撞车硬阻断: {seen_date_sha[k]} 与 {jid} 在 {sched} 共用相同原片 {sha[:12]}"
            )
        seen_date_sha[k] = jid
        by_sha.setdefault(sha, []).append(j)

        if j.get("reuse_enrichment_required"):
            parent_id = str(j.get("reuse_of_job_id") or "")
            parent = by_job_id.get(parent_id) or ledger_by_job_id.get(parent_id)
            if parent and parent.get("engine_id") == j.get("engine_id"):
                hard_failures.append(f"[{jid}] 复用任务必须切换不同引擎，当前与 {parent_id} 同为 {j.get('engine_id')}")
            if not j.get("supplementary_broll_required"):
                hard_failures.append(f"[{jid}] 复用任务必须开启 supplementary_broll_required 补充真实素材")

    # Cooldown verification across same sha within batch
    for sha, jlist in by_sha.items():
        if len(jlist) <= 1:
            continue
        sorted_j = sorted(jlist, key=lambda x: x["scheduled_date"])
        for a, b in zip(sorted_j, sorted_j[1:]):
            try:
                da = date.fromisoformat(a["scheduled_date"][:10])
                db = date.fromisoformat(b["scheduled_date"][:10])
                gap = (db - da).days
                if gap < cooldown:
                    hard_failures.append(
                        f"复用冷却期不足: {a['job_id']}({a['scheduled_date']}) -> {b['job_id']}({b['scheduled_date']}) 间隔 {gap} 天 < {cooldown} 天"
                    )
            except Exception:
                warnings.append(f"日期解析失败: {a['job_id']} / {b['job_id']}")

    # Verify latest delivery snapshot integrity by relative path (fixes bare filename overwrite bug)
    batch_dir = batch_manifest_path.parent
    latest_fp = batch_dir / "LATEST.txt"
    delivery_checked = 0
    if latest_fp.is_file():
        ver_name = latest_fp.read_text(encoding="utf-8").strip()
        del_dir = batch_dir / ver_name
        if not del_dir.is_dir():
            hard_failures.append(f"LATEST.txt 指向的交付目录不存在: {ver_name}")
        else:
            checklist_fp = del_dir / "PUBLISH-CHECKLIST.md"
            if not checklist_fp.is_file():
                hard_failures.append(f"交付快照缺少 PUBLISH-CHECKLIST.md: {ver_name}")
            else:
                for cl_ln in checklist_fp.read_text(encoding="utf-8", errors="replace").splitlines():
                    if "| 就绪 |" in cl_ln:
                        m_p = re.search(r"`(delivery-v\d+/[^`]+)`", cl_ln)
                        if m_p:
                            listed_dir = batch_dir / m_p.group(1)
                            if not listed_dir.is_dir():
                                hard_failures.append(
                                    f"PUBLISH-CHECKLIST.md 路径失效（目录不存在）: {m_p.group(1)}"
                                )
            for j in jobs:
                jd = svp_root() / j["job_dir"]
                out_mp4s = sorted((jd / "output").glob("*.mp4")) if (jd / "output").is_dir() else []
                day_dir = del_dir / j["scheduled_date"]
                ip_clean = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", str(j.get("ip_name") or "").strip()).strip("-_")[:28]
                clip_stem = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", Path(str(j.get("source_clip") or j["job_id"])).stem.strip()).strip("-_")[:36]
                for src_mp4 in out_mp4s:
                    # Match legacy <job_id>.mp4, <ip_name>-<clip_stem>.mp4, OR <00..04>-<ip_name>-<clip_stem>.mp4
                    cand_glob: list[Path] = []
                    if day_dir.is_dir():
                        cand_glob = list(day_dir.rglob(src_mp4.name))
                        if not cand_glob and ip_clean and clip_stem:
                            cand_glob = list(day_dir.rglob(f"*{ip_clean}-{clip_stem}*.mp4"))
                    if not cand_glob:
                        hard_failures.append(f"交付快照缺失成片: {j['scheduled_date']}/{ip_clean or '...'}/{src_mp4.name}")
                    else:
                        if cand_glob[0].stat().st_size != src_mp4.stat().st_size:
                            hard_failures.append(f"交付快照文件大小陈旧不一致: {rel_path(cand_glob[0])}")
                        delivery_checked += 1

    return {
        "mode": "audit-batch",
        "qc_profile": "v2_human_first",
        "batch_id": manifest.get("batch_id"),
        "jobs_count": len(jobs),
        "unique_sources": len(by_sha),
        "delivery_files_verified": delivery_checked,
        "hard_failures": hard_failures,
        "warnings": warnings,
        "passed": len(hard_failures) == 0,
    }

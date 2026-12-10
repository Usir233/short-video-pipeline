#!/usr/bin/env python3
"""
素材寻源与落盘工具（纯 Python 标准库 + 复用工作区已有 playwright-core / yt-dlp / ffmpeg，零新增依赖）。

子命令（先 source env.sh）：
  1) news-page          抓官方新闻稿/博客正文事实 + 提取配图落暂存区并生成候选检视拼图（严禁未验直入 assets）
  2) stock              搜索免版权素材候选落入 materials/ 并自动生成候选检视拼图（优先本地 Pixabay 竖屏无延时实拍）
  3) video-search       用工作区 yt-dlp 搜索官方发布会 / 产品 Demo（YouTube 等）
  4) video-clip         用工作区 yt-dlp + ffmpeg 按起止秒精准截取官方视频短片段至 materials/ 并生成检视帧
  5) inspect-candidates 对候选视频/图片（含 openfilm media get 下载件）生成 4 帧检视拼图 candidate-sheet.jpg 与技术规格表
  6) register           经人工/Agent 看图试听完成「六维制作要求核验」后，签收进 film/assets/ 并写入 credits.json（必带 --shot 与 --fit-reason，支持 Flow 工作空间与 AI 标记）
  7) flow-init          初始化单支视频/槽位专属的 Google Flow / Flow Music 独立工作空间账本（1 视频 = 1 独立平台项目，原子防撞）
  8) flow-ingest        将侧边栏浏览器从 Flow / Flow Music 下载的文件立即迁入对应视频 materials/flow/ 或 flow-music/ 并生成检视拼图（外部零残留）
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from svp_concurrency import (  # noqa: E402
    acquire_lease,
    canonical_flow_workspace_id,
    claim_asset_entry,
    claim_flow_workspace,
    compute_file_sha256,
    infer_asset_type,
    infer_batch_and_slot,
    is_asset_claimed,
)

MAX_IO_WORKERS = 4

UA = "ShortVideoPipeline/1.0 (local-video-workspace; https://github.com/openfilm/openfilm)"


def rel_to_root(path: Path | str | None) -> str | None:
    if not path:
        return None
    p = Path(path)
    try:
        return p.resolve().relative_to(svp_root().resolve()).as_posix()
    except Exception:
        return p.as_posix()


def svp_root() -> Path:
    env_root = os.environ.get("SVP_ROOT")
    if env_root:
        return Path(env_root)
    cur = Path(__file__).resolve()
    for p in cur.parents:
        if (p / ".agents" / "skills" / "short-video-pipeline" / "SKILL.md").is_file():
            return p
    return Path.cwd()


def slugify(text: str, max_len: int = 40) -> str:
    s = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", text.strip()).strip("-_")
    return (s[:max_len] or "asset").lower()


def http_get(url: str, timeout: float = 15.0) -> tuple[bytes, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        ctype = resp.headers.get("Content-Type", "")
        return resp.read(), ctype


def guess_ext(url: str, ctype: str = "", default: str = ".bin") -> str:
    ct = ctype.lower().split(";")[0].strip()
    ct_map = {
        "image/jpeg": ".jpg",
        "image/jpg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "image/gif": ".gif",
        "image/svg+xml": ".svg",
        "video/mp4": ".mp4",
        "video/webm": ".webm",
        "video/ogg": ".ogv",
        "audio/mpeg": ".mp3",
        "audio/mp3": ".mp3",
        "audio/wav": ".wav",
        "audio/ogg": ".ogg",
        "audio/mp4": ".m4a",
    }
    if ct in ct_map:
        return ct_map[ct]
    path = urllib.parse.urlparse(url).path
    ext = Path(path).suffix.lower()
    if ext and len(ext) <= 5:
        return ext
    return default


def download_file(url: str, dest_dir: Path, stem: str, default_ext: str = ".bin", timeout: float = 25.0) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    data, ctype = http_get(url, timeout=timeout)
    ext = guess_ext(url, ctype, default_ext)
    out = dest_dir / f"{stem}{ext}"
    out.write_bytes(data)
    return out


def append_credit(assets_dir: Path, entry: dict[str, Any]) -> Path:
    assets_dir.mkdir(parents=True, exist_ok=True)
    credits_path = assets_dir / "credits.json"
    items: list[dict[str, Any]] = []
    if credits_path.is_file():
        try:
            loaded = json.loads(credits_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                items = loaded
            elif isinstance(loaded, dict) and isinstance(loaded.get("items"), list):
                items = loaded["items"]
        except Exception:
            items = []

    entry = {
        "recorded_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        **entry,
    }
    # 按 file 字段去重更新
    items = [it for it in items if it.get("file") != entry.get("file")]
    items.append(entry)
    credits_path.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")
    return credits_path


LAZY_FIT_REASON_RE = re.compile(
    r"^(?:ok|pass|yes|good|fit|matched|verified|符合|符合要求|合格|通过|没问题|可以|合适|匹配|测试|默认|自动下载)[\s!！.。]*$",
    flags=re.IGNORECASE,
)

VIDEO_EXTS = {".mp4", ".webm", ".mov", ".mkv", ".ogv"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac"}
FLOW_SOURCE_RE = re.compile(r"(?:google\s*flow|flow\s*music|flow\.google\.com|flowmusic\.app)", flags=re.IGNORECASE)
AI_ASSET_TYPES = {"ai_video", "ai_image", "ai_bgm", "flow_video", "flow_image", "flow_music"}


def _read_flow_workspace_manifest(materials_dir: Path) -> dict[str, Any]:
    mf = materials_dir / "flow-workspace.json"
    if not mf.is_file():
        return {}
    try:
        data = json.loads(mf.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_flow_workspace_manifest(materials_dir: Path, data: dict[str, Any]) -> Path:
    materials_dir.mkdir(parents=True, exist_ok=True)
    mf = materials_dir / "flow-workspace.json"
    mf.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return mf


def _infer_sibling_materials_dir(assets_dir: Path) -> Path | None:
    """For `<slot>/film/assets`, return `<slot>/materials` if resolvable."""
    try:
        cand = assets_dir.resolve().parent.parent / "materials"
        return cand
    except Exception:
        return None


def probe_visual_candidate(path: Path) -> dict[str, Any]:
    info: dict[str, Any] = {
        "file": rel_to_root(path),
        "name": path.name,
        "kind": "video" if path.suffix.lower() in VIDEO_EXTS else "image",
        "width": 0,
        "height": 0,
        "aspect_ratio": None,
        "orientation": "unknown",
        "duration_sec": None,
        "yavg_min": None,
    }
    if not path.is_file():
        return info
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,width,height",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode == 0:
        try:
            pj = json.loads(proc.stdout)
            vs = next((s for s in (pj.get("streams") or []) if s.get("codec_type") == "video"), None)
            if vs:
                w = int(vs.get("width") or 0)
                h = int(vs.get("height") or 0)
                info["width"] = w
                info["height"] = h
                if w > 0 and h > 0:
                    info["aspect_ratio"] = round(w / h, 3)
                    info["orientation"] = "portrait" if h > w else ("square" if h == w else "landscape")
            if info["kind"] == "video":
                dur = float((pj.get("format") or {}).get("duration") or 0.0)
                info["duration_sec"] = round(dur, 2)
        except Exception:
            pass

    if info["kind"] == "video" and (info["duration_sec"] or 0) > 0.2:
        eval_d = min(float(info["duration_sec"]), 5.0)
        py = subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-t",
                f"{eval_d:.2f}",
                "-i",
                str(path),
                "-vf",
                "fps=2,scale=160:-2,signalstats,metadata=mode=print:file=-",
                "-an",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        yavgs = [float(x) for x in re.findall(r"lavfi\.signalstats\.YAVG=(\d+(?:\.\d+)?)", py.stdout + "\n" + py.stderr)]
        if yavgs:
            info["yavg_min"] = round(min(yavgs), 2)
    return info


def build_candidate_sheet(files: list[Path], out_sheet: Path) -> tuple[str | None, list[dict[str, Any]]]:
    """Render up to 8 visual candidates into a 1080px-wide contact sheet (4 timepoints per video, aspect-padded)."""
    valid = [
        f
        for f in files
        if f.is_file() and (f.suffix.lower() in VIDEO_EXTS or f.suffix.lower() in IMAGE_EXTS)
    ][:8]
    if not valid:
        return None, []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(MAX_IO_WORKERS, len(valid))) as pool:
        probes = list(pool.map(probe_visual_candidate, valid))

    out_sheet.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    fc_parts: list[str] = []
    row_labels: list[str] = []
    inp_idx = 0

    for r_idx, (f, pr) in enumerate(zip(valid, probes)):
        pr["sheet_row"] = r_idx + 1
        if pr["kind"] == "video":
            dur = max(0.4, min(float(pr.get("duration_sec") or 4.0), 8.0))
            t_pts = [round(dur * r, 2) for r in (0.12, 0.38, 0.62, 0.88)]
            cell_lbls: list[str] = []
            for t_val in t_pts:
                cmd += ["-ss", f"{t_val:.2f}", "-i", str(f)]
                cl = f"c{inp_idx}"
                fc_parts.append(
                    f"[{inp_idx}:v]scale=270:420:force_original_aspect_ratio=decrease,"
                    f"pad=270:420:(ow-iw)/2:(oh-ih)/2:color=#141414,setsar=1[{cl}]"
                )
                cell_lbls.append(f"[{cl}]")
                inp_idx += 1
            rl = f"row{r_idx}"
            fc_parts.append(f"{''.join(cell_lbls)}hstack=inputs=4[{rl}]")
            row_labels.append(f"[{rl}]")
        else:
            cmd += ["-i", str(f)]
            rl = f"row{r_idx}"
            fc_parts.append(
                f"[{inp_idx}:v]scale=1080:420:force_original_aspect_ratio=decrease,"
                f"pad=1080:420:(ow-iw)/2:(oh-ih)/2:color=#141414,setsar=1[{rl}]"
            )
            row_labels.append(f"[{rl}]")
            inp_idx += 1

    if len(row_labels) == 1:
        final_map = row_labels[0]
    else:
        fc_parts.append(f"{''.join(row_labels)}vstack=inputs={len(row_labels)}[sheet_out]")
        final_map = "[sheet_out]"

    cmd += ["-filter_complex", ";".join(fc_parts), "-map", final_map, "-frames:v", "1", str(out_sheet)]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0 or not out_sheet.is_file():
        return None, probes
    return rel_to_root(out_sheet), probes


def copy_to_openfilm_areas(
    src_file: Path,
    assets_dir: Path | None,
    target_name: str | None,
    save_reusable: bool,
    credit_meta: dict[str, Any],
) -> dict[str, str | None]:
    result: dict[str, str | None] = {"asset_path": None, "saved_path": None}
    fname = target_name or src_file.name
    if assets_dir:
        assets_dir.mkdir(parents=True, exist_ok=True)
        dst = assets_dir / fname
        if src_file.resolve() != dst.resolve():
            shutil.copy2(src_file, dst)
        result["asset_path"] = str(dst)

    if save_reusable:
        saved_root = Path(os.environ.get("OPENFILM_SAVED") or (svp_root() / ".local" / "openfilm-user" / "saved"))
        saved_root.mkdir(parents=True, exist_ok=True)
        sdst = saved_root / fname
        if src_file.resolve() != sdst.resolve():
            shutil.copy2(src_file, sdst)
        result["saved_path"] = str(sdst)

    if assets_dir:
        append_credit(
            assets_dir,
            {
                "file": fname,
                "material_origin": rel_to_root(src_file),
                "reusable_saved": rel_to_root(result["saved_path"]),
                **credit_meta,
            },
        )
    return {
        "asset_path": rel_to_root(result["asset_path"]),
        "saved_path": rel_to_root(result["saved_path"]),
    }


# -------------------- 1. news-page --------------------

def cmd_news_page(args: argparse.Namespace) -> int:
    if args.assets:
        print(
            "错误：禁止在 news-page 抓页时使用 --assets 将未核验网页配图盲目直入 film/assets/！"
            "请先抓入 --out runs/<目录>/materials，打开自动生成的 candidate-sheet-*.jpg 核验无媒体水印、构图与叙事吻合后，"
            "仅对选定图片执行 fetch_asset.py register --shot <镜号> --fit-reason '<具体核验说明>'。",
            file=sys.stderr,
        )
        return 2
    root = svp_root()
    pw_mod = root / "node_modules" / "playwright-core"
    if not pw_mod.exists():
        print("错误：未找到工作区 node_modules/playwright-core，请先安装 OpenFilm。", file=sys.stderr)
        return 1

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = args.slug or slugify(urllib.parse.urlparse(args.url).netloc + "-" + hashlib.sha1(args.url.encode()).hexdigest()[:6])
    screenshot_path = str((out_dir / f"{slug}-page.png").resolve()) if args.screenshot else ""

    node_script = r"""
const { chromium } = require(process.env.SVP_PW_MOD);
(async () => {
  const url = process.env.TARGET_URL;
  const shot = process.env.SHOT_PATH;
  const maxImgs = parseInt(process.env.MAX_IMGS || '6', 10);
  const browser = await chromium.launch({ headless: true });
  const ctx = await browser.newContext({
    viewport: { width: 1080, height: 1440 },
    deviceScaleFactor: 2,
    userAgent: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36',
  });
  const page = await ctx.newPage();
  await page.goto(url, { waitUntil: 'domcontentloaded', timeout: 25000 });
  await page.waitForTimeout(2000);

  // 尝试关闭常见 cookie/订阅遮罩（不影响正文）
  await page.evaluate(() => {
    const selectors = ['[class*="cookie"]', '[id*="cookie"]', '[class*="consent"]', '[class*="modal-backdrop"]'];
    for (const sel of selectors) {
      document.querySelectorAll(sel).forEach(el => {
        const st = getComputedStyle(el);
        if (st.position === 'fixed' || st.position === 'sticky') el.style.display = 'none';
      });
    }
  });

  if (shot) {
    await page.screenshot({ path: shot, fullPage: false });
  }

  const info = await page.evaluate((maxN) => {
    const title = document.title || '';
    const ogImage = document.querySelector('meta[property="og:image"]')?.content || '';
    const ogDesc = document.querySelector('meta[property="og:description"]')?.content
      || document.querySelector('meta[name="description"]')?.content || '';
    const pubTime = document.querySelector('meta[property="article:published_time"]')?.content
      || document.querySelector('time')?.getAttribute('datetime')
      || document.querySelector('time')?.textContent?.trim() || '';

    const container = document.querySelector('article, main, .post_content, .article-content, #paragraph');
    const cText = (container?.innerText || '').trim();
    const rawText = cText.length >= 200 ? cText : (document.body?.innerText || '');
    const text = rawText.replace(/\s+\n/g, '\n').replace(/\n{3,}/g, '\n\n').trim().slice(0, 4000);

    const seen = new Set();
    const imgs = [];
    if (ogImage && ogImage.startsWith('http')) {
      seen.add(ogImage);
      imgs.push({ src: ogImage, width: 0, height: 0, alt: 'og:image', is_og: true });
    }
    const candidates = [...document.querySelectorAll('article img, main img, .post_content img, .article-content img, figure img, img')];
    for (const img of candidates) {
      const src = img.currentSrc || img.src || img.dataset?.original || img.dataset?.src || '';
      if (!src || !src.startsWith('http') || seen.has(src)) continue;
      if (/avatar|icon|logo|badge|emoji|tracking|pixel|1x1|alicdn\.com|360buyimg\.com|doubleclick|googlesyndication/i.test(src)) continue;
      const w = img.naturalWidth || img.width || 0;
      const h = img.naturalHeight || img.height || 0;
      if (w > 0 && w < 420) continue;
      if (h > 0 && h < 220) continue;
      seen.add(src);
      imgs.push({ src, width: w, height: h, alt: (img.alt || '').trim(), is_og: false });
      if (imgs.length >= maxN) break;
    }
    return { title, ogDesc, pubTime, text, imgs };
  }, maxImgs);

  await browser.close();
  console.log(JSON.stringify(info));
})().catch(e => { console.error(e.message || e); process.exit(1); });
"""

    env = os.environ.copy()
    env.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(root / "browsers" / "ms-playwright"))
    env["SVP_PW_MOD"] = str(pw_mod)
    env["TARGET_URL"] = args.url
    env["SHOT_PATH"] = screenshot_path
    env["MAX_IMGS"] = str(args.max_images)

    with acquire_lease("preview", owner=f"news-page:{slug}", cmd_desc=f"news-page {args.url[:80]}"):
        proc = subprocess.run(
            ["node", "-e", node_script],
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    if proc.returncode != 0:
        print(f"抓页失败：{proc.stderr.strip()}", file=sys.stderr)
        return 1

    info = json.loads(proc.stdout.strip().splitlines()[-1])
    raw_imgs = list(info.get("imgs") or [])

    def _dl_news_img(pair: tuple[int, dict[str, Any]]) -> tuple[int, dict[str, Any], Path, bytes] | None:
        idx_i, im_item = pair
        try:
            saved_p = download_file(im_item["src"], out_dir, f"{slug}-tmp-{idx_i}", default_ext=".jpg")
            data_b = saved_p.read_bytes()
            return (idx_i, im_item, saved_p, data_b)
        except Exception:
            return None

    downloaded: list[dict[str, Any]] = []
    seen_hashes: set[str] = set()
    img_idx = 0
    if raw_imgs:
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(MAX_IO_WORKERS, len(raw_imgs))) as pool:
            dl_results = list(pool.map(_dl_news_img, enumerate(raw_imgs, 1)))
        for item_res in dl_results:
            if item_res is None:
                continue
            _, im, saved, data_bytes = item_res
            digest = hashlib.sha1(data_bytes).hexdigest()
            if len(data_bytes) < 8192 or digest in seen_hashes:
                saved.unlink(missing_ok=True)
                continue
            seen_hashes.add(digest)
            img_idx += 1
            final_path = out_dir / f"{slug}-img{img_idx}{saved.suffix}"
            saved.replace(final_path)
            downloaded.append(
                {
                    "path": str(final_path),
                    "url": im["src"],
                    "width": im.get("width", 0),
                    "height": im.get("height", 0),
                    "alt": im.get("alt", ""),
                    "size_bytes": len(data_bytes),
                }
            )

    manifest = {
        "url": args.url,
        "title": info.get("title", ""),
        "published": info.get("pubTime", ""),
        "description": info.get("ogDesc", ""),
        "screenshot": rel_to_root(screenshot_path) if screenshot_path else None,
        "images": [{**d, "path": rel_to_root(d["path"])} for d in downloaded],
        "text_excerpt": (info.get("text") or "")[:2000],
    }
    article_json = out_dir / f"{slug}-article.json"
    article_json.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    cand_paths: list[Path] = []
    if screenshot_path and Path(screenshot_path).is_file():
        cand_paths.append(Path(screenshot_path))
    cand_paths.extend(Path(d["path"]) for d in downloaded if Path(d["path"]).is_file())
    sheet_rel, probes = build_candidate_sheet(cand_paths, out_dir / f"candidate-sheet-{slug}.jpg")

    print(json.dumps({
        "article_json": str(article_json),
        "title": manifest["title"],
        "screenshot": manifest["screenshot"],
        "downloaded_images": [d["path"] for d in downloaded],
        "candidate_sheet": sheet_rel,
        "candidates_probe": probes,
        "verification_required": "必须先看图打开 candidate_sheet 核验无水印且契合分镜，再用 register --shot <镜号> --fit-reason <说明> 入库",
    }, ensure_ascii=False, indent=2))
    return 0


# -------------------- 2. stock (Pixabay local key priority + zero-key public APIs) --------------------

def _load_pixabay_key() -> str:
    """Read Pixabay API key silently from env or local gitignored OpenFilm providers.json (never log or persist it)."""
    env_k = os.environ.get("PIXABAY_API_KEY", "").strip()
    if env_k:
        return env_k
    of_home = Path(os.environ.get("OPENFILM_HOME") or (svp_root() / ".local" / "openfilm"))
    prov_file = of_home / "providers.json"
    if prov_file.is_file():
        try:
            data = json.loads(prov_file.read_text(encoding="utf-8"))
            return str(((data.get("keys") or {}).get("pixabay")) or "").strip()
        except Exception:
            return ""
    return ""


def search_pixabay(query: str, kind: str, limit: int) -> list[dict[str, Any]]:
    if kind == "audio":
        return []
    api_key = _load_pixabay_key()
    if not api_key:
        return []
    per_page = min(100, max(50, limit * 12))
    allow_timelapse = bool(re.search(r"timelapse|hyperlapse|time-lapse|time\s+lapse", query, flags=re.IGNORECASE))
    timelapse_tag_re = re.compile(r"\b(?:timelapse|hyperlapse|time-lapse|time\s+lapse)\b", flags=re.IGNORECASE)
    junk_tag_re = re.compile(
        r"\b(?:cartoon|3d\s*render|illustration|anime|animation|green\s*screen|chroma\s*key|subscribe|template|background\s*loop|vj\s*loop|emoji)\b",
        flags=re.IGNORECASE,
    )

    if kind == "video":
        params = urllib.parse.urlencode({
            "key": api_key,
            "q": query,
            "video_type": "film",
            "safesearch": "true",
            "per_page": per_page,
        })
        raw, _ = http_get(f"https://pixabay.com/api/videos/?{params}", timeout=15.0)
        j = json.loads(raw.decode("utf-8", "replace"))
        ranked: list[dict[str, Any]] = []
        for it in (j.get("hits") or []):
            tags = str(it.get("tags") or "")
            dur_s = float(it.get("duration") or 0.0)
            if dur_s > 0 and dur_s < 2.0:
                continue
            if not allow_timelapse and timelapse_tag_re.search(tags):
                continue
            if junk_tag_re.search(tags) and not junk_tag_re.search(query):
                continue
            vids = it.get("videos") or {}
            chosen_v = None
            for tier in ("large", "medium", "small"):
                cand = vids.get(tier) or {}
                cw = int(cand.get("width") or 0)
                ch = int(cand.get("height") or 0)
                if cand.get("url") and max(cw, ch) <= 2560 and max(cw, ch) >= 1080:
                    chosen_v = cand
                    break
            if not chosen_v:
                for tier in ("medium", "large", "small"):
                    cand = vids.get(tier) or {}
                    if cand.get("url") and max(int(cand.get("width") or 0), int(cand.get("height") or 0)) >= 720:
                        chosen_v = cand
                        break
            if not chosen_v:
                continue
            vw = int(chosen_v.get("width") or 0)
            vh = int(chosen_v.get("height") or 0)
            ranked.append({
                "source": "pixabay",
                "title": f"pixabay-{it.get('id', '')}-{slugify(tags, 32)}",
                "url": chosen_v["url"],
                "page_url": it.get("pageURL") or "",
                "width": vw,
                "height": vh,
                "orientation": "portrait" if vh > vw else "landscape",
                "duration_sec": it.get("duration") or 0,
                "tags": tags,
                "mime": "video/mp4",
                "license": "Pixabay Content License (Free commercial use)",
                "author": str(it.get("user") or "Pixabay")[:80],
                "_pop": int(it.get("downloads") or 0) + int(it.get("likes") or 0) * 10,
            })
        # Prioritize native 9:16 portrait clips first, then >=1080p clean film clips
        ranked.sort(
            key=lambda x: (
                1 if x["height"] > x["width"] else 0,
                1 if min(x["width"], x["height"]) >= 1080 else 0,
                x["_pop"],
            ),
            reverse=True,
        )
        out_hits: list[dict[str, Any]] = []
        for item in ranked[:limit]:
            item.pop("_pop", None)
            out_hits.append(item)
        return out_hits

    params = urllib.parse.urlencode({
        "key": api_key,
        "q": query,
        "image_type": "photo",
        "safesearch": "true",
        "per_page": per_page,
    })
    raw, _ = http_get(f"https://pixabay.com/api/?{params}", timeout=15.0)
    j = json.loads(raw.decode("utf-8", "replace"))
    img_ranked: list[dict[str, Any]] = []
    for it in (j.get("hits") or []):
        img_url = it.get("largeImageURL") or it.get("webformatURL")
        if not img_url:
            continue
        iw = int(it.get("imageWidth") or 0)
        ih = int(it.get("imageHeight") or 0)
        tags = str(it.get("tags") or "")
        img_ranked.append({
            "source": "pixabay",
            "title": f"pixabay-{it.get('id', '')}-{slugify(tags, 32)}",
            "url": img_url,
            "page_url": it.get("pageURL") or "",
            "width": iw,
            "height": ih,
            "orientation": "portrait" if ih > iw else "landscape",
            "mime": "image/jpeg",
            "license": "Pixabay Content License (Free commercial use)",
            "author": str(it.get("user") or "Pixabay")[:80],
            "_pop": int(it.get("downloads") or 0) + int(it.get("likes") or 0) * 10,
        })
    img_ranked.sort(
        key=lambda x: (1 if x["height"] > x["width"] else 0, x["_pop"]),
        reverse=True,
    )
    out_imgs: list[dict[str, Any]] = []
    for item in img_ranked[:limit]:
        item.pop("_pop", None)
        out_imgs.append(item)
    return out_imgs


def search_wikimedia(query: str, kind: str, limit: int) -> list[dict[str, Any]]:
    ftype = "video" if kind == "video" else ("audio" if kind == "audio" else "bitmap")
    params_dict: dict[str, Any] = {
        "action": "query",
        "generator": "search",
        "gsrsearch": f"filetype:{ftype} {query}",
        "gsrnamespace": 6,
        "gsrlimit": limit,
        "prop": "imageinfo",
        "iiprop": "url|size|mime|extmetadata",
        "format": "json",
    }
    if kind == "image":
        params_dict["iiurlwidth"] = 1920
    params = urllib.parse.urlencode(params_dict)
    raw, _ = http_get(f"https://commons.wikimedia.org/w/api.php?{params}", timeout=12.0)
    j = json.loads(raw.decode("utf-8", "replace"))
    pages = (j.get("query") or {}).get("pages") or {}
    hits = []
    for p in pages.values():
        ii = (p.get("imageinfo") or [{}])[0]
        url = (ii.get("thumburl") if kind == "image" and ii.get("thumburl") else ii.get("url"))
        if not url:
            continue
        meta = ii.get("extmetadata") or {}
        lic = (meta.get("LicenseShortName") or {}).get("value") or "Wikimedia Commons"
        author = re.sub(r"<[^>]+>", "", (meta.get("Artist") or {}).get("value") or "").strip()
        hits.append({
            "source": "wikimedia",
            "title": p.get("title", "").replace("File:", ""),
            "url": url,
            "page_url": ii.get("descriptionurl") or "",
            "width": ii.get("width", 0),
            "height": ii.get("height", 0),
            "mime": ii.get("mime", ""),
            "license": lic,
            "author": author[:80],
        })
    return hits


def search_nasa(query: str, kind: str, limit: int) -> list[dict[str, Any]]:
    mtype = "video" if kind == "video" else ("audio" if kind == "audio" else "image")
    params = urllib.parse.urlencode({"q": query, "media_type": mtype, "page_size": limit})
    raw, _ = http_get(f"https://images-api.nasa.gov/search?{params}", timeout=12.0)
    j = json.loads(raw.decode("utf-8", "replace"))
    hits = []
    for it in ((j.get("collection") or {}).get("items") or [])[:limit]:
        data = (it.get("data") or [{}])[0]
        href = it.get("href")
        media_url = ""
        if href:
            try:
                mraw, _ = http_get(href, timeout=10.0)
                urls = json.loads(mraw.decode("utf-8", "replace"))
                if kind == "video":
                    media_url = next((u for u in urls if u.endswith("~medium.mp4") or u.endswith("~orig.mp4") or u.endswith(".mp4")), "")
                elif kind == "image":
                    media_url = next((u for u in urls if u.endswith("~large.jpg") or u.endswith("~orig.jpg") or u.endswith(".jpg")), "")
                else:
                    media_url = next((u for u in urls if u.endswith(".mp3") or u.endswith(".wav")), "")
            except Exception:
                pass
        if not media_url:
            continue
        hits.append({
            "source": "nasa",
            "title": data.get("title", ""),
            "url": media_url,
            "page_url": f"https://images.nasa.gov/details/{data.get('nasa_id', '')}",
            "width": 0,
            "height": 0,
            "mime": "",
            "license": "Public Domain (NASA)",
            "author": data.get("center") or "NASA",
        })
    return hits


def search_archive(query: str, kind: str, limit: int) -> list[dict[str, Any]]:
    mtype = "movies" if kind == "video" else ("audio" if kind == "audio" else "image")
    params = urllib.parse.urlencode({
        "q": f"mediatype:{mtype} AND ({query})",
        "fl[]": ["identifier", "title", "licenseurl"],
        "rows": limit,
        "output": "json",
    }, doseq=True)
    raw, _ = http_get(f"https://archive.org/advancedsearch.php?{params}", timeout=12.0)
    j = json.loads(raw.decode("utf-8", "replace"))
    hits = []
    for doc in ((j.get("response") or {}).get("docs") or [])[:limit]:
        ident = doc.get("identifier")
        if not ident:
            continue
        try:
            mraw, _ = http_get(f"https://archive.org/metadata/{ident}/files", timeout=10.0)
            files = json.loads(mraw.decode("utf-8", "replace")).get("result") or []
            exts = (".mp4",) if kind == "video" else ((".mp3", ".ogg") if kind == "audio" else (".jpg", ".png"))
            chosen = next((f["name"] for f in files if str(f.get("name", "")).lower().endswith(exts)), None)
            if not chosen:
                continue
            hits.append({
                "source": "archive",
                "title": doc.get("title") or ident,
                "url": f"https://archive.org/download/{ident}/{urllib.parse.quote(chosen)}",
                "page_url": f"https://archive.org/details/{ident}",
                "width": 0,
                "height": 0,
                "mime": "",
                "license": doc.get("licenseurl") or "Internet Archive (check page)",
                "author": "Internet Archive",
            })
        except Exception:
            continue
    return hits


def search_openverse(query: str, kind: str, limit: int) -> list[dict[str, Any]]:
    if kind == "video":
        return []
    ep = "audio" if kind == "audio" else "images"
    params = urllib.parse.urlencode({"q": query, "page_size": limit})
    raw, _ = http_get(f"https://api.openverse.org/v1/{ep}/?{params}", timeout=16.0)
    j = json.loads(raw.decode("utf-8", "replace"))
    hits = []
    for it in (j.get("results") or [])[:limit]:
        url = it.get("url")
        if not url:
            continue
        hits.append({
            "source": "openverse",
            "title": it.get("title") or "",
            "url": url,
            "page_url": it.get("foreign_landing_url") or "",
            "width": it.get("width") or 0,
            "height": it.get("height") or 0,
            "mime": "",
            "license": f"{it.get('license', '')} {it.get('license_version', '')}".strip(),
            "author": it.get("creator") or it.get("provider") or "",
        })
    return hits


def cmd_stock(args: argparse.Namespace) -> int:
    if args.assets:
        print(
            "错误：严禁在 stock 搜索时使用 --assets 将未经核验的 API 素材直接塞入 film/assets/！\n"
            "正确流程：1) 用 --download 3 --out runs/<目录>/materials 下载多个候选；"
            "2) 亲自看图打开自动生成的 candidate-sheet-*.jpg（音频跑 qc_video.py probe-audio）逐项核对六维制作要求；"
            "3) 仅对核验达标的那 1 条执行 fetch_asset.py register --shot <镜号> --fit-reason '<具体实看核验结论>' 入库。",
            file=sys.stderr,
        )
        return 2
    has_pixabay = bool(_load_pixabay_key())
    if args.source != "auto":
        sources = [args.source]
    elif args.kind == "video":
        sources = (["pixabay"] if has_pixabay else []) + ["wikimedia", "nasa", "archive"]
    elif args.kind == "image":
        sources = (["pixabay"] if has_pixabay else []) + ["wikimedia", "openverse", "nasa"]
    else:
        sources = ["wikimedia", "openverse", "nasa"]
    hits: list[dict[str, Any]] = []
    for src in sources:
        try:
            if src == "pixabay":
                hits.extend(search_pixabay(args.query, args.kind, args.limit))
            elif src == "wikimedia":
                hits.extend(search_wikimedia(args.query, args.kind, args.limit))
            elif src == "nasa":
                hits.extend(search_nasa(args.query, args.kind, args.limit))
            elif src == "archive":
                hits.extend(search_archive(args.query, args.kind, args.limit))
            elif src == "openverse":
                hits.extend(search_openverse(args.query, args.kind, args.limit))
        except Exception as exc:
            safe_err = re.sub(r"key=[^&\s]+", "key=***", str(exc))
            print(f"[warn] {src} 查询失败：{safe_err}", file=sys.stderr)
        if args.source == "auto" and len(hits) >= args.limit:
            break

    batch_id, slot_id = infer_batch_and_slot(args.out or None, explicit_batch=getattr(args, "batch_id", ""))
    skipped_claimed = 0
    if not getattr(args, "no_skip_claimed", False) and batch_id:
        filtered_hits: list[dict[str, Any]] = []
        for h in hits:
            if is_asset_claimed(
                batch_id=batch_id,
                slot_id=slot_id,
                url=str(h.get("url") or ""),
                title=str(h.get("title") or ""),
            ):
                skipped_claimed += 1
                continue
            filtered_hits.append(h)
        hits = filtered_hits

    hits = hits[: max(args.limit, args.download)]
    downloaded: list[dict[str, Any]] = []
    saved_paths: list[Path] = []
    sheet_rel: str | None = None
    probes: list[dict[str, Any]] = []
    if args.download > 0 and args.out:
        out_dir = Path(args.out)
        slug = slugify(args.query)
        def_ext = ".mp4" if args.kind == "video" else (".mp3" if args.kind == "audio" else ".jpg")
        targets_dl = list(enumerate(hits[: args.download], 1))

        def _dl_stock_one(pair: tuple[int, dict[str, Any]]) -> tuple[int, Path | None, dict[str, Any], str]:
            idx_i, h_item = pair
            try:
                sp = download_file(
                    h_item["url"], out_dir, f"{h_item['source']}-{slug}-{idx_i}", default_ext=def_ext, timeout=35.0
                )
                return (idx_i, sp, h_item, "")
            except Exception as exc:
                safe_dl_err = re.sub(r"key=[^&\s]+", "key=***", str(exc))
                return (idx_i, None, h_item, safe_dl_err)

        if targets_dl:
            with concurrent.futures.ThreadPoolExecutor(max_workers=min(MAX_IO_WORKERS, len(targets_dl))) as pool:
                for _, sp, h_item, err_msg in pool.map(_dl_stock_one, targets_dl):
                    if sp is not None:
                        saved_paths.append(sp)
                        downloaded.append({"file": rel_to_root(sp), "meta": h_item})
                    elif err_msg:
                        print(f"[warn] 下载失败 {h_item['url']}: {err_msg}", file=sys.stderr)
        if args.kind in {"video", "image"} and saved_paths:
            sheet_rel, probes = build_candidate_sheet(saved_paths, out_dir / f"candidate-sheet-{slug}.jpg")
    hits = hits[: args.limit]

    print(
        json.dumps(
            {
                "query": args.query,
                "kind": args.kind,
                "batch_id": batch_id,
                "skipped_already_claimed": skipped_claimed,
                "hits": hits,
                "downloaded_candidates": downloaded,
                "candidate_sheet": sheet_rel,
                "candidates_probe": probes,
                "verification_required": (
                    "严禁盲选第1条！必须先看图打开 candidate_sheet（音频跑 probe-audio）逐项核对六维制作要求，"
                    "再对唯一入选件执行 fetch_asset.py register --shot <镜号> --fit-reason '<具体实看核验说明>'"
                    if downloaded
                    else "候选列表仅作初筛，请挑选 2-4 条下载至 materials/ 抽帧验货后再 register 入库"
                ),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


# -------------------- 3 & 4. video-search / video-clip (reuse workspace yt-dlp) --------------------

def ytdlp_cmd() -> list[str]:
    """Return command prefix to invoke workspace yt-dlp.

    On Windows 11 with Smart App Control / Application Control, freshly generated
    unsigned pip `.exe` launcher stubs (`Scripts/yt-dlp.exe`) can be blocked even
    though `python.exe -m yt_dlp` runs cleanly. Prefer module invocation via the
    workspace venv interpreter whenever the `yt_dlp` package is installed there.
    """
    root = svp_root()
    for venv_name in ("rea-video", "creatorhub"):
        venv = root / venv_name / ".venv"
        py_win = venv / "Scripts" / "python.exe"
        if py_win.is_file() and (venv / "Lib" / "site-packages" / "yt_dlp").is_dir():
            return [str(py_win), "-m", "yt_dlp"]
        py_posix = venv / "bin" / "python"
        if py_posix.is_file() and any((venv / "lib").glob("python*/site-packages/yt_dlp")):
            return [str(py_posix), "-m", "yt_dlp"]

    candidates = [
        root / "rea-video" / ".venv" / "Scripts" / "yt-dlp.exe",
        root / "rea-video" / ".venv" / "bin" / "yt-dlp",
        root / "creatorhub" / ".venv" / "Scripts" / "yt-dlp.exe",
        root / "creatorhub" / ".venv" / "bin" / "yt-dlp",
    ]
    for cand in candidates:
        if cand.is_file():
            return [str(cand)]
    found = shutil.which("yt-dlp")
    if found:
        return [found]
    raise FileNotFoundError(
        "未找到工作区 yt-dlp（rea-video/.venv 或 creatorhub/.venv），请在工作区虚拟环境执行 pip install yt-dlp yt-dlp-ejs"
    )


def cmd_video_search(args: argparse.Namespace) -> int:
    cmd_prefix = ytdlp_cmd()
    proc = subprocess.run(
        [*cmd_prefix, "--flat-playlist", "--dump-json", f"ytsearch{args.limit}:{args.query}"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        print(proc.stderr.strip(), file=sys.stderr)
        return 1
    hits = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            j = json.loads(line)
            hits.append({
                "title": j.get("title"),
                "channel": j.get("channel") or j.get("uploader"),
                "duration_sec": j.get("duration"),
                "url": j.get("webpage_url") or j.get("url"),
                "view_count": j.get("view_count"),
            })
        except Exception:
            continue
    print(json.dumps({"query": args.query, "hits": hits}, ensure_ascii=False, indent=2))
    return 0


def cmd_video_clip(args: argparse.Namespace) -> int:
    cmd_prefix = ytdlp_cmd()
    out_file = Path(args.out)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = out_file.parent / ".ytdlp-tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        *cmd_prefix,
        "--no-playlist",
        "--paths", f"temp:{tmp_dir}",
        "--download-sections", f"*{args.start}-{args.end}",
        "--force-keyframes-at-cuts",
        "-f", "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080][ext=mp4]/b",
        "--merge-output-format", "mp4",
        "-o", str(out_file),
        args.url,
    ]
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    shutil.rmtree(tmp_dir, ignore_errors=True)
    if proc.returncode != 0 or not out_file.is_file():
        print(f"切片下载失败：{proc.stderr.strip()}", file=sys.stderr)
        return 1

    if args.mute:
        muted_tmp = out_file.with_suffix(".muted.mp4")
        subprocess.run(
            ["ffmpeg", "-nostdin", "-y", "-i", str(out_file), "-c:v", "copy", "-an", str(muted_tmp)],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        muted_tmp.replace(out_file)

    if args.assets:
        print(
            "错误：video-clip 切片须先落盘至 materials/ 并查看自动生成的 candidate-sheet 核验画面无硬切/无硬字幕后，"
            "再用 fetch_asset.py register --shot <镜号> --fit-reason '<具体核验说明>' 签收入 film/assets/。",
            file=sys.stderr,
        )
        return 2

    sheet_rel, probes = build_candidate_sheet([out_file], out_file.parent / f"candidate-sheet-{out_file.stem}.jpg")
    print(
        json.dumps(
            {
                "file": rel_to_root(out_file),
                "candidate_sheet": sheet_rel,
                "candidates_probe": probes,
                "verification_required": "请先打开 candidate_sheet 核验切片起止帧干净且契合台词，再用 register --shot <镜号> --fit-reason <说明> 入库",
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


# -------------------- 5. inspect-candidates & 6. register --------------------

def cmd_inspect_candidates(args: argparse.Namespace) -> int:
    targets: list[Path] = []
    for f_raw in (args.files or []):
        p = Path(f_raw)
        if p.is_file():
            targets.append(p)
        elif p.is_dir():
            targets.extend(
                sorted(
                    x
                    for x in p.iterdir()
                    if x.is_file() and (x.suffix.lower() in VIDEO_EXTS or x.suffix.lower() in IMAGE_EXTS)
                )
            )
    if args.dir:
        d = Path(args.dir)
        if d.is_dir():
            targets.extend(
                sorted(
                    x
                    for x in d.iterdir()
                    if x.is_file()
                    and not x.name.startswith("candidate-sheet")
                    and x.name.lower() != "logo.png"
                    and (x.suffix.lower() in VIDEO_EXTS or x.suffix.lower() in IMAGE_EXTS)
                )
            )
    dedup: list[Path] = []
    seen_r: set[Path] = set()
    for t in targets:
        rp = t.resolve()
        if rp not in seen_r:
            seen_r.add(rp)
            dedup.append(t)
    if not dedup:
        print("错误：未找到待检视的候选视频或图片文件", file=sys.stderr)
        return 1

    out_sheet = Path(args.out)
    sheet_rel, probes = build_candidate_sheet(dedup, out_sheet)
    print(
        json.dumps(
            {
                "candidate_count": len(dedup),
                "candidate_sheet": sheet_rel,
                "candidates": probes,
                "next_step": "请亲自看图打开 candidate_sheet 逐行核对六维制作要求；剔除不符项后，对入选素材执行 register --shot <镜号> --fit-reason '<具体实看核验说明>'",
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_register(args: argparse.Namespace) -> int:
    src = Path(args.file)
    if not src.is_file():
        print(f"错误：文件不存在 {src}", file=sys.stderr)
        return 1
    shot_id = (args.shot or "").strip()
    fit_reason = re.sub(r"\s+", " ", (args.fit_reason or "").strip())
    net_reason_len = len(re.sub(r"\s+", "", fit_reason))
    if not shot_id:
        print("错误：register 必须指定 --shot <对应分镜号或音轨槽位，如 s03 / ms-br-02 / bgm>！", file=sys.stderr)
        return 2
    if net_reason_len < 12 or LAZY_FIT_REASON_RE.match(fit_reason):
        print(
            "错误：register 必须提供真实具体的 --fit-reason（>=12字，严禁填“符合要求/OK”等敷衍套话）！\n"
            "必须写明实看/实听核验结论：具体画面/声音内容 + 对应哪句台词需求 + 构图/地域/影调/稳像为何达标。",
            file=sys.stderr,
        )
        return 2
    assets_dir = Path(args.assets)
    batch_id, slot_id = infer_batch_and_slot(
        assets_dir,
        explicit_batch=getattr(args, "batch_id", ""),
        explicit_slot=getattr(args, "slot", ""),
    )

    flow_ws = (getattr(args, "flow_workspace", "") or "").strip()
    flow_url = (getattr(args, "flow_url", "") or "").strip()
    is_flow_source = bool(
        FLOW_SOURCE_RE.search(args.source or "")
        or FLOW_SOURCE_RE.search(args.url or "")
        or FLOW_SOURCE_RE.search(flow_url)
        or flow_ws
        or args.type in {"flow_video", "flow_image", "flow_music"}
    )
    ai_generated = bool(
        getattr(args, "ai_generated", False)
        or is_flow_source
        or (args.type or "").lower() in AI_ASSET_TYPES
    )

    # Auto-inherit Flow workspace metadata from sibling materials/flow-workspace.json when omitted
    sib_mat = _infer_sibling_materials_dir(assets_dir)
    sib_mf = _read_flow_workspace_manifest(sib_mat) if sib_mat else {}
    if is_flow_source:
        if not flow_ws:
            flow_ws = str(sib_mf.get("workspace_id") or "").strip() or canonical_flow_workspace_id(batch_id, slot_id)
        if not flow_url:
            if (args.type or "").lower() in {"bgm", "ai_bgm", "flow_music", "audio"} or src.suffix.lower() in AUDIO_EXTS:
                flow_url = str(sib_mf.get("flow_music_project_url") or args.url or "").strip()
            else:
                flow_url = str(sib_mf.get("flow_project_url") or args.url or "").strip()
        is_music_reg = (
            (args.type or "").lower() in {"bgm", "ai_bgm", "flow_music", "audio"}
            or src.suffix.lower() in AUDIO_EXTS
        )
        ws_claim = claim_flow_workspace(
            batch_id=batch_id,
            slot_id=slot_id,
            workspace_id=flow_ws,
            flow_project_url="" if is_music_reg else flow_url,
            flow_music_project_url=flow_url if is_music_reg else "",
            materials_dir=sib_mat,
        )
        if not ws_claim.get("claimed"):
            conflict = ws_claim.get("conflict_with") or {}
            print(
                f"错误：Google Flow / Flow Music 工作空间跨槽串台拦截({ws_claim.get('reason')})！\n"
                f"工作空间 `{flow_ws}` / 项目链接 `{flow_url}` 已被 ({conflict.get('batch_id')} / {conflict.get('slot')}) 占用。\n"
                "严格遵守「一支成片 = 一个独立平台工作空间」，请为当前视频切换专属工作空间后重新生成！",
                file=sys.stderr,
            )
            return 3

    norm_claim_type = infer_asset_type(media_file=src, explicit_type=args.type)
    is_shared_raw_input = (
        src.name.lower() == "logo.png"
        or (args.type or "").lower() in {"voice", "speaker_video", "input_source", "supplied_source"}
    )
    is_non_input_media = (
        (src.suffix.lower() in VIDEO_EXTS or src.suffix.lower() in IMAGE_EXTS or src.suffix.lower() in AUDIO_EXTS)
        and not is_shared_raw_input
    )
    src_sha256 = compute_file_sha256(src)
    claim_info: dict[str, Any] | None = None
    if is_non_input_media and not getattr(args, "allow_duplicate", False):
        # For Flow / Flow Music assets generated in this slot's dedicated project, avoid key collision on the
        # shared project URL across distinct shots while still enforcing SHA-256 + 64-bit dHash uniqueness!
        bn_low = src.name.lower()
        has_lib_id = bool(re.search(r"(?:-[0-9a-f]{6}\.[a-z0-9]{2,5}$|pixabay-\d+)", bn_low, re.I))
        if is_flow_source:
            claim_asset_id = f"flow:{norm_claim_type}:{flow_ws}:{slot_id}:{shot_id}:{src.stem}"
        elif has_lib_id and norm_claim_type in {"sfx", "bgm"}:
            claim_asset_id = f"{norm_claim_type}:{bn_low}"
        elif not args.url and not has_lib_id and src_sha256:
            # Generic local filenames (e.g., prop.png / bgm.m4a) with distinct contents across slots must not
            # false-collide on basename; identity is enforced by SHA-256 + 64-bit visual dHash.
            claim_asset_id = f"{norm_claim_type}:sha:{src_sha256[:16]}"
        else:
            claim_asset_id = ""
        claim_url = "" if is_flow_source else args.url
        claim_info = claim_asset_entry(
            batch_id=batch_id,
            slot_id=slot_id,
            shot_id=shot_id,
            asset_id=claim_asset_id,
            url=claim_url,
            title=src.stem if (has_lib_id or claim_url) else "",
            media_file=src,
            asset_type=norm_claim_type,
            sha256=src_sha256 or "",
        )
        if not claim_info.get("claimed"):
            conflict = claim_info.get("conflict_with") or {}
            print(
                f"错误：跨槽/同批非输入资产({norm_claim_type})撞车拦截({claim_info.get('reason')})！"
                f"`{src.name}` 与批次 `{batch_id}` 已认领资产冲突(占用槽位={conflict.get('slot')}, 文件={conflict.get('file')})。\n"
                "严格执行「非输入源全资产(图片/B-roll/BGM/SFX)跨 5 片零复用」，请换选本槽专属资产！",
                file=sys.stderr,
            )
            return 3

    credit_meta: dict[str, Any] = {
        "type": args.type,
        "asset_category": norm_claim_type,
        "source": args.source,
        "url": args.url or flow_url,
        "license": args.license,
        "prompt": args.prompt,
        "shot_id": shot_id,
        "fit_verified": True,
        "fit_reason": fit_reason,
        "batch_id": batch_id,
        "ai_generated": ai_generated,
        "sha256": src_sha256,
        "dhash": (claim_info.get("entry") or {}).get("dhash") if claim_info else None,
    }
    if flow_ws:
        credit_meta["flow_workspace"] = flow_ws
    if flow_url:
        credit_meta["flow_project_url"] = flow_url

    copied = copy_to_openfilm_areas(
        src,
        assets_dir,
        args.name,
        args.save_reusable,
        credit_meta,
    )
    print(
        json.dumps(
            {
                "shot_id": shot_id,
                "batch_id": batch_id,
                "slot": slot_id,
                "fit_verified": True,
                "ai_generated": ai_generated,
                "flow_workspace": flow_ws or None,
                "flow_project_url": flow_url or None,
                **copied,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


# -------------------- 7 & 8. Google Flow / Flow Music workspace init & ingest --------------------

def cmd_flow_init(args: argparse.Namespace) -> int:
    mat_dir = Path(args.materials)
    (mat_dir / "flow").mkdir(parents=True, exist_ok=True)
    (mat_dir / "flow-music").mkdir(parents=True, exist_ok=True)

    batch_id, slot_id = infer_batch_and_slot(
        mat_dir,
        explicit_batch=args.batch_id,
        explicit_slot=args.slot,
    )
    existing = _read_flow_workspace_manifest(mat_dir)
    ws_id = (args.workspace_id or existing.get("workspace_id") or canonical_flow_workspace_id(batch_id, slot_id)).strip()
    flow_url = (args.flow_project_url or existing.get("flow_project_url") or "").strip()
    music_url = (args.flow_music_project_url or existing.get("flow_music_project_url") or "").strip()

    ws_claim = claim_flow_workspace(
        batch_id=batch_id,
        slot_id=slot_id,
        workspace_id=ws_id,
        flow_project_url=flow_url,
        flow_music_project_url=music_url,
        materials_dir=mat_dir,
    )
    if not ws_claim.get("claimed"):
        conflict = ws_claim.get("conflict_with") or {}
        print(
            f"错误：Flow 工作空间命名/项目链接冲突({ws_claim.get('reason')})！"
            f"与 ({conflict.get('batch_id')} / {conflict.get('slot')} -> {conflict.get('workspace_id')}) 重复。\n"
            "每支视频必须使用独立平台工作空间（单片 `<run_id>`，入口 E `<run_id>-00-master`..`-04-v4`）！",
            file=sys.stderr,
        )
        return 3

    manifest = {
        "schema_version": 1,
        "updated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "batch_id": batch_id,
        "slot": slot_id,
        "workspace_id": ws_id,
        "account_ip_name": args.account_ip or existing.get("account_ip_name") or "",
        "editing_style": args.style or existing.get("editing_style") or "",
        "flow_platform_url": "https://flow.google.com/",
        "flow_project_name": ws_id,
        "flow_project_url": flow_url,
        "flow_music_platform_url": "https://www.flowmusic.app/",
        "flow_music_project_name": ws_id,
        "flow_music_project_url": music_url,
        "local_dirs": {
            "flow": rel_to_root(mat_dir / "flow"),
            "flow_music": rel_to_root(mat_dir / "flow-music"),
        },
        "notes": args.notes or existing.get("notes") or "",
        "assets": existing.get("assets") if isinstance(existing.get("assets"), list) else [],
    }
    mf_path = _write_flow_workspace_manifest(mat_dir, manifest)
    print(
        json.dumps(
            {
                "manifest": rel_to_root(mf_path),
                "workspace_id": ws_id,
                "batch_id": batch_id,
                "slot": slot_id,
                "flow_dir": manifest["local_dirs"]["flow"],
                "flow_music_dir": manifest["local_dirs"]["flow_music"],
                "flow_project_url": flow_url,
                "flow_music_project_url": music_url,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_flow_ingest(args: argparse.Namespace) -> int:
    mat_dir = Path(args.materials)
    song_url = (getattr(args, "flow_music_song_url", "") or "").strip()
    temp_fetched: Path | None = None
    if song_url and not args.file:
        m_uid = re.search(r"/song/([0-9a-fA-F-]{8,64})", song_url)
        if not m_uid:
            print(f"错误：无法从 --flow-music-song-url 解析歌曲 UUID: {song_url}", file=sys.stderr)
            return 2
        clip_uid = m_uid.group(1)
        direct_audio_url = f"https://storage.googleapis.com/producer-app-public/clips/{clip_uid}.m4a"
        tmp_dir = mat_dir / "flow-music"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        temp_fetched = tmp_dir / f".tmp-{clip_uid}.m4a"
        try:
            data, _ = http_get(direct_audio_url, timeout=30.0)
            if len(data) < 4096:
                raise ValueError(f"音频体积异常过小({len(data)}B)")
            temp_fetched.write_bytes(data)
        except Exception as exc:
            if temp_fetched.exists():
                temp_fetched.unlink(missing_ok=True)
            print(f"错误：拉取 Flow Music 曲目音频失败({direct_audio_url}): {exc}", file=sys.stderr)
            return 1
        src = temp_fetched
    else:
        src = Path(args.file)
        if not src.is_file():
            print(f"错误：待迁入的 Flow/Flow Music 下载文件不存在: {src}", file=sys.stderr)
            return 1
    batch_id, slot_id = infer_batch_and_slot(
        mat_dir,
        explicit_batch=args.batch_id,
        explicit_slot=args.slot,
    )
    existing = _read_flow_workspace_manifest(mat_dir)
    ws_id = (args.workspace_id or existing.get("workspace_id") or canonical_flow_workspace_id(batch_id, slot_id)).strip()

    ext = src.suffix.lower()
    kind = args.kind
    if kind == "auto":
        if ext in AUDIO_EXTS:
            kind = "music"
        elif ext in VIDEO_EXTS:
            kind = "video"
        elif ext in IMAGE_EXTS:
            kind = "image"
        else:
            print(f"错误：无法从扩展名 `{ext}` 推断素材类型，请显式传 `--kind video|image|music`", file=sys.stderr)
            return 2

    is_music = kind == "music"
    sub_dir = mat_dir / ("flow-music" if is_music else "flow")
    sub_dir.mkdir(parents=True, exist_ok=True)

    flow_url = (args.project_url or existing.get("flow_music_project_url" if is_music else "flow_project_url") or "").strip()
    ws_claim = claim_flow_workspace(
        batch_id=batch_id,
        slot_id=slot_id,
        workspace_id=ws_id,
        flow_project_url="" if is_music else flow_url,
        flow_music_project_url=flow_url if is_music else "",
        materials_dir=mat_dir,
    )
    if not ws_claim.get("claimed"):
        conflict = ws_claim.get("conflict_with") or {}
        print(
            f"错误：Flow 工作空间冲突({ws_claim.get('reason')})！与 ({conflict.get('batch_id')} / {conflict.get('slot')}) 串台，已阻止入库。",
            file=sys.stderr,
        )
        return 3

    slot_tag = slugify(slot_id if not slot_id.startswith("pid-") else "single", 16)
    shot_tag = slugify(args.shot or ("bgm" if is_music else "clip"), 20)
    slug_tag = slugify(args.slug or src.stem, 28)
    prefix = "flowmusic" if is_music else "flow"
    if args.name:
        dst_name = args.name
    else:
        dst_name = f"{prefix}-{slot_tag}-{shot_tag}-{slug_tag}{ext}"
    dst = sub_dir / dst_name
    if dst.exists() and dst.resolve() != src.resolve():
        idx = 2
        while (sub_dir / f"{dst.stem}-{idx}{ext}").exists():
            idx += 1
        dst = sub_dir / f"{dst.stem}-{idx}{ext}"

    if src.resolve() != dst.resolve():
        if args.copy:
            shutil.copy2(src, dst)
        else:
            shutil.move(str(src), str(dst))

    file_sha256 = hashlib.sha256(dst.read_bytes()).hexdigest()

    # Update flow-workspace.json
    manifest = existing if existing else {
        "schema_version": 1,
        "batch_id": batch_id,
        "slot": slot_id,
        "workspace_id": ws_id,
        "flow_platform_url": "https://flow.google.com/",
        "flow_project_name": ws_id,
        "flow_project_url": "",
        "flow_music_platform_url": "https://www.flowmusic.app/",
        "flow_music_project_name": ws_id,
        "flow_music_project_url": "",
        "local_dirs": {
            "flow": rel_to_root(mat_dir / "flow"),
            "flow_music": rel_to_root(mat_dir / "flow-music"),
        },
        "assets": [],
    }
    manifest["updated_at"] = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    manifest["workspace_id"] = ws_id
    if is_music and flow_url:
        manifest["flow_music_project_url"] = flow_url
    elif not is_music and flow_url:
        manifest["flow_project_url"] = flow_url

    rel_dst = rel_to_root(dst)
    asset_rec = {
        "ingested_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "platform": "Google Flow Music" if is_music else "Google Flow",
        "kind": kind,
        "shot_id": args.shot or ("bgm" if is_music else ""),
        "workspace_id": ws_id,
        "project_url": flow_url,
        "prompt": args.prompt or "",
        "file": rel_dst,
        "sha256": file_sha256,
        "ai_generated": True,
    }
    assets_list = manifest.setdefault("assets", [])
    assets_list[:] = [it for it in assets_list if it.get("file") != rel_dst]
    assets_list.append(asset_rec)
    mf_path = _write_flow_workspace_manifest(mat_dir, manifest)

    sheet_rel: str | None = None
    probes: list[dict[str, Any]] = []
    if not is_music:
        sheet_rel, probes = build_candidate_sheet(
            [dst], sub_dir / f"candidate-sheet-{dst.stem}.jpg"
        )

    out_payload = {
        "manifest": rel_to_root(mf_path),
        "workspace_id": ws_id,
        "platform": asset_rec["platform"],
        "kind": kind,
        "file": rel_dst,
        "sha256": file_sha256,
        "moved_from_outside": not args.copy,
        "candidate_sheet": sheet_rel,
        "candidates_probe": probes,
        "next_step": (
            "请先跑 `qc_video.py probe-audio` 核验前6秒响度与情绪，再执行 "
            f"`fetch_asset.py register --file {rel_dst} --assets <film/assets> --shot {args.shot or 'bgm'} "
            f"--type ai_bgm --source 'Google Flow Music' --flow-workspace '{ws_id}' --ai-generated --fit-reason '<>=12字实听说明>'`，"
            "随后执行 `qc_video.py build-bgm-bed` 生成自动闪避床。"
            if is_music
            else "请亲自看图打开 candidate_sheet 核验六维要求（无AI畸变/乱码中文字/水印、竖屏构图、影调稳像），再执行 "
            f"`fetch_asset.py register --file {rel_dst} --assets <film/assets> --shot {args.shot or '<镜号>'} "
            f"--type {'ai_video' if kind == 'video' else 'ai_image'} --source 'Google Flow' --flow-workspace '{ws_id}' --ai-generated --fit-reason '<>=12字实看说明>'`。"
        ),
    }
    print(json.dumps(out_payload, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    p = argparse.ArgumentParser(description="工作区素材搜索、抓取与 OpenFilm 归档登记工具")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_news = sub.add_parser("news-page", help="抓取官方新闻稿/博客正文摘要、高清配图与可选网页截图")
    p_news.add_argument("--url", required=True)
    p_news.add_argument("--out", required=True, help="原件保存目录（如 runs/<目录>/materials）")
    p_news.add_argument("--assets", default="", help="已禁用直塞：请先落盘 --out materials 检视后再用 register 签收")
    p_news.add_argument("--slug", default="")
    p_news.add_argument("--screenshot", action="store_true", help="保存 1080px 宽干净首屏截图")
    p_news.add_argument("--max-images", type=int, default=6)
    p_news.set_defaults(func=cmd_news_page)

    p_stock = sub.add_parser("stock", help="搜索免版权高清素材候选落入 materials/ 并生成检视拼图（本地已配 Pixabay 时优先竖屏稳像实拍）")
    p_stock.add_argument("--query", required=True, help="建议用英文具象视觉动作关键词，勿搜宽泛概念词")
    p_stock.add_argument("--kind", choices=["image", "video", "audio"], default="image")
    p_stock.add_argument("--source", choices=["auto", "pixabay", "wikimedia", "nasa", "archive", "openverse"], default="auto")
    p_stock.add_argument("--limit", type=int, default=5)
    p_stock.add_argument("--download", type=int, default=0, help="下载前 N 条候选到 --out 并自动生成检视拼图（默认 0 仅列出候选）")
    p_stock.add_argument("--out", default="", help="候选暂存目录（如 runs/<目录>/materials）")
    p_stock.add_argument("--assets", default="", help="已禁用直塞：必须先看 candidate-sheet 核验后用 register --shot --fit-reason 签收")
    p_stock.add_argument("--batch-id", default="", help="可选批次号（默认从 runs/<目录> 自动推断），用于并发过滤已被其它槽位认领的素材")
    p_stock.add_argument("--no-skip-claimed", action="store_true", help="关闭已认领素材自动预过滤")
    p_stock.add_argument("--save-reusable", action="store_true", help="仅在 register 阶段生效")
    p_stock.set_defaults(func=cmd_stock)

    p_vs = sub.add_parser("video-search", help="用工作区 yt-dlp 搜索官方发布会 / 产品 Demo")
    p_vs.add_argument("--query", required=True)
    p_vs.add_argument("--limit", type=int, default=5)
    p_vs.set_defaults(func=cmd_video_search)

    p_vc = sub.add_parser("video-clip", help="用工作区 yt-dlp 精准截取指定时间段视频至 materials/ 并生成检视拼图")
    p_vc.add_argument("--url", required=True)
    p_vc.add_argument("--start", required=True, help="如 00:10")
    p_vc.add_argument("--end", required=True, help="如 00:16")
    p_vc.add_argument("--out", required=True, help="候选输出 MP4 路径（如 runs/<目录>/materials/demo.mp4）")
    p_vc.add_argument("--assets", default="", help="已禁用直塞：请先看 candidate-sheet 核验后用 register 签收")
    p_vc.add_argument("--asset-name", default=None)
    p_vc.add_argument("--mute", action="store_true", help="去掉原声（用于纯 B-roll 画面）")
    p_vc.add_argument("--source", default="")
    p_vc.set_defaults(func=cmd_video_clip)

    p_insp = sub.add_parser("inspect-candidates", help="为候选视频/图片生成 4 帧检视拼图 candidate-sheet.jpg 与技术规格表")
    p_insp.add_argument("--files", nargs="*", default=[], help="待检视的候选文件路径列表")
    p_insp.add_argument("--dir", default="", help="可选：扫描指定目录（如 materials/ 或 film/assets/）内的候选媒体")
    p_insp.add_argument("--out", required=True, help="输出的检视拼图路径（如 runs/<目录>/materials/candidate-sheet.jpg）")
    p_insp.set_defaults(func=cmd_inspect_candidates)

    p_reg = sub.add_parser("register", help="经六维制作要求核验通过后，签收素材入 film/assets/ 并写入 credits.json")
    p_reg.add_argument("--file", required=True, help="已核验通过的素材路径（materials/ 原件或 openfilm media get 已拉取的 film/assets/ 文件）")
    p_reg.add_argument("--assets", required=True, help="目标 film/assets 目录")
    p_reg.add_argument("--shot", required=True, help="绑定的分镜 ID 或音轨槽位（如 s03 / ms-br-02 / bgm / sfx-hit）")
    p_reg.add_argument("--fit-reason", required=True, help="具体核验通过说明（>=12字：实看内容 + 台词语义对应 + 地域/构图/影调/稳像核验结论）")
    p_reg.add_argument("--name", default=None)
    p_reg.add_argument("--save-reusable", action="store_true")
    p_reg.add_argument("--type", default="media", help="如 stock_video / stock_image / ai_video / ai_image / ai_bgm / sfx / news_image")
    p_reg.add_argument("--source", required=True)
    p_reg.add_argument("--url", default="")
    p_reg.add_argument("--license", default="")
    p_reg.add_argument("--prompt", default="")
    p_reg.add_argument("--flow-workspace", default="", help="Google Flow / Flow Music 独立工作空间名（1视频=1空间，默认自动从 sibling materials/flow-workspace.json 继承）")
    p_reg.add_argument("--flow-url", default="", help="Google Flow / Flow Music 对应项目的具体 URL")
    p_reg.add_argument("--ai-generated", action="store_true", help="显式标记为 AI 生成素材（Flow / Flow Music 来源会自动置为 true，联动发布页原生 AI 声明核验）")
    p_reg.add_argument("--batch-id", default="", help="可选批次号（默认从 runs/<目录> 自动推断），跨槽/跨期原子判重")
    p_reg.add_argument("--slot", default="", help="可选槽位标识（如 master / v1 / v2 / v3 / v4，默认从路径自动推断）")
    p_reg.add_argument("--allow-duplicate", action="store_true", help="豁免跨槽视觉素材唯一性认领校验")
    p_reg.set_defaults(func=cmd_register)

    p_fi = sub.add_parser("flow-init", help="初始化单支视频专属的 Google Flow / Flow Music 工作空间账本并原子锁位防串台")
    p_fi.add_argument("--materials", required=True, help="目标视频的 materials 目录（如 runs/<run>/materials 或 runs/<run>/variants/v1-*/materials）")
    p_fi.add_argument("--workspace-id", default="", help="可选显式工作空间名（默认自动生成 `<run_id>` 或 `<run_id>-00-master`..`-04-v4`）")
    p_fi.add_argument("--flow-project-url", default="", help="Google Flow 新建项目后的具体项目 URL")
    p_fi.add_argument("--flow-music-project-url", default="", help="Google Flow Music 对应项目/工作空间 URL")
    p_fi.add_argument("--account-ip", default="", help="绑定账号 IP 名（如 跨境AI十亿增长局 / 时奕聊AI经营）")
    p_fi.add_argument("--style", default="", help="剪辑风格代号（如 S01 / S02 / S04）")
    p_fi.add_argument("--notes", default="")
    p_fi.add_argument("--batch-id", default="")
    p_fi.add_argument("--slot", default="")
    p_fi.set_defaults(func=cmd_flow_init)

    p_fing = sub.add_parser("flow-ingest", help="将浏览器从 Flow / Flow Music 下载的文件立即迁入对应视频 materials/ 并生成检视拼图")
    p_fing.add_argument("--file", default="", help="浏览器下载的原始文件路径（默认 move 迁入，保证工作区外零残留；Flow Music 也可直接改传 --flow-music-song-url）")
    p_fing.add_argument("--flow-music-song-url", default="", help="Google Flow Music 歌曲详情页链接（https://www.flowmusic.app/song/<uuid>），自动拉取对应 .m4a 并迁入 flow-music/")
    p_fing.add_argument("--materials", required=True, help="目标视频的 materials 目录")
    p_fing.add_argument("--kind", choices=["auto", "video", "image", "music"], default="auto")
    p_fing.add_argument("--shot", default="", help="目标分镜 ID 或 bgm")
    p_fing.add_argument("--slug", default="", help="文件短名（仅中英文数字与连字符）")
    p_fing.add_argument("--name", default="", help="可选覆盖完整文件名")
    p_fing.add_argument("--prompt", default="", help="生成时使用的提示词")
    p_fing.add_argument("--project-url", default="", help="该素材所在的 Flow / Flow Music 项目 URL")
    p_fing.add_argument("--workspace-id", default="", help="可选显式工作空间名（默认读 flow-workspace.json 或自动推断）")
    p_fing.add_argument("--batch-id", default="")
    p_fing.add_argument("--slot", default="")
    p_fing.add_argument("--copy", action="store_true", help="复制而非移动源文件（仅源文件本就在工作区内时按需使用）")
    p_fing.set_defaults(func=cmd_flow_ingest)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

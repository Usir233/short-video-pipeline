#!/usr/bin/env python3
"""Batch staggered allocator, persistent cross-run ledger, and date-grouped delivery builder (v2_human_first).

Replaces the legacy "1 short clip blasted to 5 accounts on the same day" pattern with:
1. `plan`: Allocate a batch of N raw/rough-cut clips across G0-G4 staggered by publish date,
   respecting `source_sha256` zero same-day overlap, `shoot_session_id` staggering, and
   controlled reuse rules (cooldown + different engine + opening recut + real supplementary B-roll).
2. `deliver`: Build immutable versioned date-grouped delivery snapshots
   (`delivery-vN/YYYY-MM-DD/<G0-IPName>/<job_id>/` + `LATEST.txt` + `PUBLISH-CHECKLIST.md`)
   so manual uploaders open today's folder directly and Windows file locks never crash rebuilds.
3. `confirm-publish`: Record real publish dates and 24h/72h platform metrics into
   `runs/allocation-ledger.jsonl` and `runs/experiments/ledger.jsonl`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any


def svp_root() -> Path:
    env_r = os.environ.get("SVP_ROOT", "").strip()
    if env_r and Path(env_r).is_dir():
        return Path(env_r).resolve()
    return Path(__file__).resolve().parents[4]


def config_dir() -> Path:
    return svp_root() / ".agents" / "skills" / "short-video-pipeline" / "config"


def load_accounts_config() -> dict[str, Any]:
    fp = config_dir() / "accounts.json"
    return json.loads(fp.read_text(encoding="utf-8"))


def load_platforms_config() -> dict[str, Any]:
    fp = config_dir() / "platforms.json"
    return json.loads(fp.read_text(encoding="utf-8"))


def ledger_path() -> Path:
    p = svp_root() / "runs" / "allocation-ledger.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def experiment_ledger_path() -> Path:
    p = svp_root() / "runs" / "experiments" / "ledger.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def rel_path(p: Path) -> str:
    try:
        return p.resolve().relative_to(svp_root()).as_posix()
    except Exception:
        return p.as_posix()


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def safe_slug(text: str, max_len: int = 36) -> str:
    s = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", text.strip()).strip("-_")
    s = re.sub(r"-{2,}", "-", s)
    return (s[:max_len].strip("-_")) or "clip"


def infer_shoot_session(clip_path: Path) -> str:
    """Group clips shot in the same interview/wardrobe session to avoid same-day visual matrix collision."""
    parent = clip_path.parent.name
    m_date = re.search(r"(202\d[-_]?\d{2}[-_]?\d{2})", f"{parent}/{clip_path.name}")
    if m_date:
        return safe_slug(f"{m_date.group(1)}-{parent}", 48)
    return safe_slug(parent or "session", 48)


ACCOUNT_KEYWORDS: dict[str, list[str]] = {
    "G0": ["增长", "十亿", "战略", "大盘", "格局", "周期", "方向", "组织", "架构", "行业"],
    "G1": ["催", "痛点", "卡住", "坑", "形容词", "放心", "花到哪", "掉了", "焦虑", "阻力", "裁员"],
    "G2": ["算账", "回报", "ROI", "奖金", "库存", "广告费", "周报", "数据", "卖得多", "赚得少", "实测", "清单"],
    "G3": ["误区", "别买", "别先", "错", "放大", "业绩", "负责", "破局", "破冰", "制度", "信任"],
    "G4": ["价值", "替代", "人性", "老板", "认知", "长期", "本质", "进化", "周期", "独白"],
}


def score_account_affinity(clip_name: str, group_id: str) -> int:
    kws = ACCOUNT_KEYWORDS.get(group_id, [])
    return sum(1 for kw in kws if kw in clip_name)


def load_ledger_records() -> list[dict[str, Any]]:
    lp = ledger_path()
    if not lp.is_file():
        return []
    recs: list[dict[str, Any]] = []
    for ln in lp.read_text(encoding="utf-8", errors="replace").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            obj = json.loads(ln)
            if isinstance(obj, dict):
                recs.append(obj)
        except Exception:
            continue
    return recs


def append_jsonl(path: Path, rec: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def _parse_iso_date(s: str) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except Exception:
        return None


def cmd_plan(args: argparse.Namespace) -> int:
    acc_cfg = load_accounts_config()
    accounts: dict[str, dict[str, Any]] = acc_cfg["accounts"]
    defaults = acc_cfg.get("allocation_defaults", {})
    group_order = [g for g in ("G0", "G1", "G2", "G3", "G4") if g in accounts]
    if args.accounts:
        req_g = [x.strip().upper() for x in args.accounts.split(",") if x.strip()]
        group_order = [g for g in req_g if g in accounts]
    if not group_order:
        print("[batch_allocator] 未匹配到有效账号组 G0-G4", file=sys.stderr)
        return 2

    clip_paths: list[Path] = []
    if args.input_dir:
        in_dir = Path(args.input_dir)
        if not in_dir.is_absolute():
            in_dir = (svp_root() / in_dir).resolve()
        if not in_dir.is_dir():
            print(f"[batch_allocator] 输入目录不存在: {in_dir}", file=sys.stderr)
            return 2
        clip_paths.extend(
            sorted(
                p for p in in_dir.iterdir() if p.is_file() and p.suffix.lower() in {".mp4", ".mov", ".mkv"}
            )
        )
    for c in args.clips or []:
        p = Path(c)
        if not p.is_absolute():
            p = (svp_root() / p).resolve()
        if p.is_file():
            clip_paths.append(p)

    # Deduplicate clip paths while preserving order
    uniq_clips: list[Path] = []
    seen_p: set[str] = set()
    for p in clip_paths:
        rp = str(p.resolve())
        if rp not in seen_p:
            seen_p.add(rp)
            uniq_clips.append(p)
    if not uniq_clips:
        print("[batch_allocator] 未找到任何视频文件 (.mp4/.mov/.mkv)", file=sys.stderr)
        return 2

    start_d = _parse_iso_date(args.start_date) if args.start_date else date.today()
    if start_d is None:
        print(f"[batch_allocator] 无效日期格式: {args.start_date} (需 YYYY-MM-DD)", file=sys.stderr)
        return 2

    cooldown_days = int(
        args.reuse_cooldown_days if args.reuse_cooldown_days is not None else defaults.get("reuse_cooldown_days", 14)
    )
    session_stagger = int(
        args.session_stagger_days
        if args.session_stagger_days is not None
        else defaults.get("shoot_session_stagger_days", 2)
    )
    daily_cap = max(1, int(args.daily_per_account))

    # Historical ledger state: coalesce by (batch_id, job_id) so `published_confirmed`
    # overrides the planned `scheduled_date` with the real `published_at` date.
    coalesced: dict[tuple[str, str], dict[str, Any]] = {}
    anonymous_recs: list[dict[str, Any]] = []
    for rec in load_ledger_records():
        sha = str(rec.get("source_sha256") or "").strip()
        bid = str(rec.get("batch_id") or "").strip()
        jid = str(rec.get("job_id") or "").strip()
        eff_date = _parse_iso_date(str(rec.get("published_at") or rec.get("scheduled_date") or ""))
        if bid and jid:
            prev = coalesced.get((bid, jid))
            if prev is None:
                coalesced[(bid, jid)] = {
                    "source_sha256": sha,
                    "account_group": rec.get("account_group"),
                    "date": eff_date,
                    "engine_id": rec.get("engine_id"),
                    "job_id": jid,
                }
            else:
                if sha:
                    prev["source_sha256"] = sha
                if rec.get("account_group"):
                    prev["account_group"] = rec.get("account_group")
                if rec.get("engine_id"):
                    prev["engine_id"] = rec.get("engine_id")
                if rec.get("event") == "published_confirmed" and eff_date is not None:
                    prev["date"] = eff_date
                elif prev["date"] is None and eff_date is not None:
                    prev["date"] = eff_date
        elif sha:
            anonymous_recs.append(
                {
                    "source_sha256": sha,
                    "account_group": rec.get("account_group"),
                    "date": eff_date,
                    "engine_id": rec.get("engine_id"),
                    "job_id": jid,
                }
            )

    hist_by_sha: dict[str, list[dict[str, Any]]] = {}
    for entry in list(coalesced.values()) + anonymous_recs:
        sha = str(entry.get("source_sha256") or "")
        if not sha:
            continue
        hist_by_sha.setdefault(sha, []).append(
            {
                "account_group": entry.get("account_group"),
                "date": entry.get("date"),
                "engine_id": entry.get("engine_id"),
                "job_id": entry.get("job_id"),
            }
        )

    batch_id = safe_slug(
        args.batch_id or f"{datetime.now().strftime('%Y%m%d-%H%M')}-{uniq_clips[0].parent.name}", 56
    )
    batch_dir = svp_root() / "runs" / "batches" / batch_id
    batch_dir.mkdir(parents=True, exist_ok=True)

    # Pre-analyze clips
    clip_metas: list[dict[str, Any]] = []
    for idx, cp in enumerate(uniq_clips, start=1):
        sha = file_sha256(cp)
        clip_metas.append(
            {
                "idx": idx,
                "path": cp,
                "rel_path": rel_path(cp),
                "stem": cp.stem,
                "sha256": sha,
                "shoot_session_id": infer_shoot_session(cp),
            }
        )

    # Build jobs: primary pass assigns each unique clip once to its best-fit balanced account.
    # If `--expand-to-accounts` is enabled and clip count < len(group_order) * target_rounds,
    # secondary staggered reuse jobs are created ONLY after cooldown_days with mandatory recut + supplementary B-roll.
    account_counts: dict[str, int] = {g: 0 for g in group_order}
    date_account_used: set[tuple[str, str]] = set()  # (date_iso, group_id)
    date_sha_used: set[tuple[str, str]] = set()      # (date_iso, sha256)
    session_last_date: dict[str, date] = {}
    jobs: list[dict[str, Any]] = []

    def next_available_date(group_id: str, sha: str, session_id: str, min_date: date, enforce_session_stagger: bool) -> date:
        cur = min_date
        for _ in range(365):
            iso = cur.isoformat()
            # Never assign same account twice on same day (unless daily_cap > 1)
            acct_today = sum(1 for j in jobs if j["scheduled_date"] == iso and j["account_group"] == group_id)
            if acct_today >= daily_cap:
                cur += timedelta(days=1)
                continue
            # Hard rule: zero same-day identical source audio across any accounts
            if (iso, sha) in date_sha_used:
                cur += timedelta(days=1)
                continue
            # Check cooldown against history & already planned jobs for same sha
            conflict_cool = False
            for h in hist_by_sha.get(sha, []):
                hd = h.get("date")
                if hd is not None and abs((cur - hd).days) < cooldown_days:
                    conflict_cool = True
                    break
            if conflict_cool:
                cur += timedelta(days=1)
                continue
            # Shoot-session staggering: cap same wardrobe/interview session clips per day
            # consistently on every candidate date (do not rely on mutable session_last_date).
            if enforce_session_stagger and session_stagger > 0:
                same_sess_today = sum(
                    1 for j in jobs if j["scheduled_date"] == iso and j["shoot_session_id"] == session_id
                )
                max_sess_per_day = max(1, len(group_order) // 2)
                if same_sess_today >= max_sess_per_day:
                    cur += timedelta(days=1)
                    continue
            return cur
        return cur

    # Primary allocation pass: 1 unique clip -> 1 best-fit balanced account
    for cm in clip_metas:
        # Pick account with lowest load first, tie-broken by topic affinity
        min_load = min(account_counts.values())
        cands = [g for g in group_order if account_counts[g] <= min_load + 1]
        used_groups_for_sha = {h.get("account_group") for h in hist_by_sha.get(cm["sha256"], [])}
        fresh_cands = [g for g in cands if g not in used_groups_for_sha] or cands
        chosen_g = max(
            fresh_cands,
            key=lambda g: (
                -account_counts[g],
                score_account_affinity(cm["stem"], g),
                -group_order.index(g),
            ),
        )
        sched_d = next_available_date(chosen_g, cm["sha256"], cm["shoot_session_id"], start_d, True)
        acc = accounts[chosen_g]
        job_num = len(jobs) + 1
        job_id = f"{job_num:02d}-{chosen_g}-{safe_slug(cm['stem'], 28)}"
        job_dir = batch_dir / "jobs" / job_id
        job_rec: dict[str, Any] = {
            "schema_version": "2.0",
            "batch_id": batch_id,
            "job_id": job_id,
            "qc_profile": "v2_human_first",
            "account_group": chosen_g,
            "slot_id": acc["slot_id"],
            "ip_name": acc["ip_name"],
            "engine_id": acc["engine_id"],
            "lut": acc["lut"],
            "scheduled_date": sched_d.isoformat(),
            "source_clip": cm["rel_path"],
            "source_sha256": cm["sha256"],
            "shoot_session_id": cm["shoot_session_id"],
            "allocation_mode": "primary_unique",
            "reuse_enrichment_required": False,
            "reuse_of_job_id": None,
            "opening_mode": "real_voice_0s_direct_or_punchline_recut",
            "supplementary_broll_required": False,
            "ai_visual_enabled": False,
            "required_fixed_tag": "CAIO",
            "job_dir": rel_path(job_dir),
            "status": "allocated",
        }
        jobs.append(job_rec)
        account_counts[chosen_g] += 1
        date_account_used.add((sched_d.isoformat(), chosen_g))
        date_sha_used.add((sched_d.isoformat(), cm["sha256"]))
        session_last_date[cm["shoot_session_id"]] = sched_d
        hist_by_sha.setdefault(cm["sha256"], []).append(
            {"account_group": chosen_g, "date": sched_d, "engine_id": acc["engine_id"], "job_id": job_id}
        )

    # Optional secondary reuse pass: when user passes `--allow-reuse`, expand short clip pool
    # into additional accounts ONLY after cooldown_days with mandatory format switch + real supplementary B-roll.
    if args.allow_reuse:
        target_per_acct = max(1, int(args.target_per_account or 1))
        for g in group_order:
            while account_counts[g] < target_per_acct:
                # Pick clip not yet assigned to this account with earliest available cooldown
                best_cm = None
                best_d: date | None = None
                best_parent_job: str | None = None
                for cm in clip_metas:
                    used_g = {h.get("account_group") for h in hist_by_sha.get(cm["sha256"], [])}
                    if g in used_g:
                        continue
                    prev_dates = [h["date"] for h in hist_by_sha.get(cm["sha256"], []) if h.get("date") is not None]
                    min_d = max(prev_dates) + timedelta(days=cooldown_days) if prev_dates else start_d
                    cand_d = next_available_date(g, cm["sha256"], cm["shoot_session_id"], max(start_d, min_d), False)
                    if best_d is None or cand_d < best_d:
                        best_d = cand_d
                        best_cm = cm
                        best_parent_job = next(
                            (h.get("job_id") for h in hist_by_sha.get(cm["sha256"], []) if h.get("job_id")), None
                        )
                if best_cm is None or best_d is None:
                    break
                acc = accounts[g]
                job_num = len(jobs) + 1
                job_id = f"{job_num:02d}-{g}-{safe_slug(best_cm['stem'], 24)}-remix"
                job_dir = batch_dir / "jobs" / job_id
                job_rec = {
                    "schema_version": "2.0",
                    "batch_id": batch_id,
                    "job_id": job_id,
                    "qc_profile": "v2_human_first",
                    "account_group": g,
                    "slot_id": acc["slot_id"],
                    "ip_name": acc["ip_name"],
                    "engine_id": acc["engine_id"],
                    "lut": acc["lut"],
                    "scheduled_date": best_d.isoformat(),
                    "source_clip": best_cm["rel_path"],
                    "source_sha256": best_cm["sha256"],
                    "shoot_session_id": best_cm["shoot_session_id"],
                    "allocation_mode": "staggered_reuse_enriched",
                    "reuse_enrichment_required": True,
                    "reuse_of_job_id": best_parent_job,
                    "opening_mode": "recut_punchline_plus_supplementary_broll",
                    "supplementary_broll_required": True,
                    "ai_visual_enabled": False,
                    "required_fixed_tag": "CAIO",
                    "job_dir": rel_path(job_dir),
                    "status": "allocated",
                }
                jobs.append(job_rec)
                account_counts[g] += 1
                date_sha_used.add((best_d.isoformat(), best_cm["sha256"]))
                hist_by_sha.setdefault(best_cm["sha256"], []).append(
                    {"account_group": g, "date": best_d, "engine_id": acc["engine_id"], "job_id": job_id}
                )

    # Create job directories and write explicit `job.json` (eliminates path-guessing in svp_concurrency & qc_video)
    for j in jobs:
        jd = svp_root() / j["job_dir"]
        for sub in ("script", "materials", "film", "covers", "output", "publish"):
            (jd / sub).mkdir(parents=True, exist_ok=True)
        (jd / "job.json").write_text(json.dumps(j, ensure_ascii=False, indent=2), encoding="utf-8")

    manifest = {
        "schema_version": "2.0",
        "batch_id": batch_id,
        "qc_profile": "v2_human_first",
        "created_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "delivery_grouping": "by_publish_date",
        "reuse_cooldown_days": cooldown_days,
        "shoot_session_stagger_days": session_stagger,
        "clips_count": len(clip_metas),
        "jobs_count": len(jobs),
        "account_distribution": account_counts,
        "jobs": jobs,
    }
    manifest_fp = batch_dir / "batch-manifest.json"
    manifest_fp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # Append planned entries to persistent cross-run ledger unless --dry-run
    if not args.dry_run:
        now_iso = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        for j in jobs:
            append_jsonl(
                ledger_path(),
                {
                    "event": "allocated",
                    "recorded_at": now_iso,
                    "batch_id": batch_id,
                    "job_id": j["job_id"],
                    "account_group": j["account_group"],
                    "engine_id": j["engine_id"],
                    "scheduled_date": j["scheduled_date"],
                    "published_at": None,
                    "source_clip": j["source_clip"],
                    "source_sha256": j["source_sha256"],
                    "shoot_session_id": j["shoot_session_id"],
                    "allocation_mode": j["allocation_mode"],
                    "reuse_enrichment_required": j["reuse_enrichment_required"],
                },
            )

    print(
        json.dumps(
            {
                "status": "planned",
                "batch_id": batch_id,
                "manifest": rel_path(manifest_fp),
                "clips_count": len(clip_metas),
                "jobs_count": len(jobs),
                "account_distribution": account_counts,
                "schedule_preview": [
                    {
                        "date": j["scheduled_date"],
                        "account": f"{j['account_group']} {j['ip_name']}",
                        "engine": j["engine_id"],
                        "mode": j["allocation_mode"],
                        "source": Path(j["source_clip"]).name,
                    }
                    for j in jobs
                ],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _link_or_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    try:
        os.link(src, dst)
    except Exception:
        shutil.copy2(src, dst)


def cmd_deliver(args: argparse.Namespace) -> int:
    m_path = Path(args.batch_manifest)
    if not m_path.is_absolute():
        m_path = (svp_root() / m_path).resolve()
    if not m_path.is_file():
        print(f"[batch_allocator] manifest 不存在: {m_path}", file=sys.stderr)
        return 2
    manifest = json.loads(m_path.read_text(encoding="utf-8"))
    batch_dir = m_path.parent

    # Immutable versioned delivery folder (avoids Windows NTFS file-lock PermissionError on rm -rf)
    existing_vers = []
    for d in batch_dir.iterdir():
        if d.is_dir():
            m = re.match(r"^delivery-v(\d+)$", d.name)
            if m:
                existing_vers.append(int(m.group(1)))
    next_ver = (max(existing_vers) + 1) if existing_vers else 1
    delivery_dir = batch_dir / f"delivery-v{next_ver}"
    delivery_dir.mkdir(parents=True, exist_ok=True)

    by_date: dict[str, list[dict[str, Any]]] = {}
    delivered_count = 0
    pending_count = 0
    now_iso = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

    # Detect if any (date, account_group) has >1 job so we know whether to add a sub-folder
    date_acct_counts: dict[tuple[str, str], int] = {}
    for j in manifest.get("jobs", []):
        k_da = (j.get("scheduled_date") or "unscheduled", j.get("account_group") or "")
        date_acct_counts[k_da] = date_acct_counts.get(k_da, 0) + 1

    cover_cn_map = {
        "-douyin-3x4.png": "抖音封面-3x4.png",
        "-douyin-4x3.png": "抖音封面-4x3.png",
        "douyin-3x4.png": "抖音封面-3x4.png",
        "douyin-4x3.png": "抖音封面-4x3.png",
        "-douyin.png": "抖音封面.png",
        "-xhs.png": "小红书封面.png",
        "-shipinhao.png": "视频号封面.png",
        "douyin.png": "抖音封面.png",
        "xhs.png": "小红书封面.png",
        "shipinhao.png": "视频号封面.png",
    }
    group_sort_idx = {"G0": 0, "G1": 1, "G2": 2, "G3": 3, "G4": 4}
    group_num_prefix = {"G0": "00", "G1": "01", "G2": "02", "G3": "03", "G4": "04"}

    for j in manifest.get("jobs", []):
        sched = j.get("scheduled_date") or "unscheduled"
        jd = svp_root() / j["job_dir"]
        acct_prefix = group_num_prefix.get(j["account_group"], "99")
        ip_clean = safe_slug(j["ip_name"], 28)
        acct_folder = f"{acct_prefix}-{ip_clean}"
        clip_stem = safe_slug(Path(j.get("source_clip") or j["job_id"]).stem, 36)
        multi_same_day = date_acct_counts.get((sched, j.get("account_group") or ""), 1) > 1
        rel_folder = f"delivery-v{next_ver}/{sched}/{acct_folder}"
        dest_job_dir = batch_dir / rel_folder
        mp4s = sorted((jd / "output").glob("*.mp4")) if (jd / "output").is_dir() else []
        covers = sorted((jd / "covers").glob("*.png")) if (jd / "covers").is_dir() else []
        pub_json = jd / "publish" / "publish.json"
        copy_md = jd / "publish" / "copy.md"
        human_mp4_name = f"{acct_folder}-{clip_stem}.mp4"
        copy_out_name = f"{acct_folder}-{clip_stem}-文案与标签.md" if multi_same_day else "文案与标签.md"

        entry_summary = {
            "job_id": j["job_id"],
            "account_group": j["account_group"],
            "acct_folder": acct_folder,
            "ip_name": j["ip_name"],
            "clip_stem": clip_stem,
            "rel_folder": rel_folder,
            "mp4_name": human_mp4_name,
            "account": acct_folder,
            "engine_id": j["engine_id"],
            "mode": j["allocation_mode"],
            "ready": bool(mp4s),
            "files": [],
        }

        if mp4s:
            delivered_count += 1
            for idx_m, f in enumerate(mp4s):
                out_name = human_mp4_name if idx_m == 0 else f"{acct_folder}-{clip_stem}-{idx_m + 1}.mp4"
                dst = dest_job_dir / out_name
                _link_or_copy(f, dst)
                entry_summary["files"].append(rel_path(dst))
            for f in covers:
                fn_low = f.name.lower()
                cn_suf = next((v for k, v in cover_cn_map.items() if fn_low.endswith(k)), f.name)
                cov_out = f"{acct_folder}-{clip_stem}-{cn_suf}" if cn_suf != f.name else f"{acct_folder}-{f.name}"
                dst = dest_job_dir / cov_out
                _link_or_copy(f, dst)
                entry_summary["files"].append(rel_path(dst))
            if copy_md.is_file():
                dst = dest_job_dir / copy_out_name
                _link_or_copy(copy_md, dst)
                entry_summary["files"].append(rel_path(dst))
            elif pub_json.is_file():
                # Auto-render clean zero-Markdown copy-ready 文案与标签.md from publish.json
                pub_data = json.loads(pub_json.read_text(encoding="utf-8"))
                clean_txt = render_clean_copy_md(pub_data)
                copy_md.write_text(clean_txt, encoding="utf-8")
                dst = dest_job_dir / copy_out_name
                _link_or_copy(copy_md, dst)
                entry_summary["files"].append(rel_path(dst))

            append_jsonl(
                experiment_ledger_path(),
                {
                    "event": "delivered",
                    "recorded_at": now_iso,
                    "batch_id": manifest["batch_id"],
                    "delivery_version": f"delivery-v{next_ver}",
                    "job_id": j["job_id"],
                    "qc_profile": j.get("qc_profile", "v2_human_first"),
                    "account_group": j["account_group"],
                    "engine_id": j["engine_id"],
                    "scheduled_date": sched,
                    "source_sha256": j["source_sha256"],
                    "shoot_session_id": j["shoot_session_id"],
                    "allocation_mode": j["allocation_mode"],
                    "reuse_enrichment_required": j.get("reuse_enrichment_required", False),
                    "ai_visual_enabled": j.get("ai_visual_enabled", False),
                    "metrics": None,
                },
            )
        else:
            pending_count += 1

        by_date.setdefault(sched, []).append(entry_summary)

    # Write human-friendly date-grouped PUBLISH-CHECKLIST.md
    lines = [
        f"# 按日发片交付总表（{manifest['batch_id']} · delivery-v{next_ver}）",
        "",
        f"- **生成时间**：{now_iso}",
        f"- **已就绪成片**：{delivered_count} / {len(manifest.get('jobs', []))}（待渲染：{pending_count}）",
        "- **怎么发（无套娃直发）**：每天只打开当天 `YYYY-MM-DD/` 文件夹，里面直接平铺 **`00-跨境AI十亿增长局` ～ `04-老郑AI经营论`** 5 个账号文件夹，进去直接上传成片 `.mp4`、4 张平台抠图封面（抖音 `3:4` 与 `4:3`、小红书、视频号）和纯文本 `文案与标签.md`（零 Markdown 干扰符号，拖选即可粘贴）。",
        "- **转化与置顶提醒**：发前确认主页简介写清目标客群；视频号可在发布页手动挂企微客服/留资组件；发后立刻把 `文案与标签.md` 里的「首评置顶」发出并置顶。",
        "",
    ]
    for sched in sorted(by_date.keys()):
        lines.append(f"## 发布日：{sched}")
        lines.append("")
        lines.append("| 发到哪个号 | 视频主题 | 风格引擎 | 状态 | 交付文件夹 | 成片文件 |")
        lines.append("|---|---|---|---|---|---|")
        day_items = sorted(by_date[sched], key=lambda x: group_sort_idx.get(x["account_group"], 99))
        for it in day_items:
            st = "就绪" if it["ready"] else "待完成"
            lines.append(
                f"| **{it['acct_folder']}** | {it['clip_stem']} | `{it['engine_id']}` | {st} | `{it['rel_folder']}` | `{it['mp4_name']}` |"
            )
        lines.append("")

    (delivery_dir / "PUBLISH-CHECKLIST.md").write_text("\n".join(lines), encoding="utf-8")
    (batch_dir / "LATEST.txt").write_text(f"delivery-v{next_ver}\n", encoding="utf-8")

    print(
        json.dumps(
            {
                "delivery_dir": rel_path(delivery_dir),
                "latest_pointer": rel_path(batch_dir / "LATEST.txt"),
                "delivered_jobs": delivered_count,
                "pending_jobs": pending_count,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def _format_topics_plain(raw_topics: Any) -> str:
    if isinstance(raw_topics, str):
        items = [t.strip().lstrip("#") for t in re.split(r"[,，\s]+", raw_topics) if t.strip()]
    else:
        items = [str(t).strip().lstrip("#") for t in (raw_topics or []) if str(t).strip()]
    return " ".join(f"#{t}" for t in items)


def render_clean_copy_md(pub_data: dict[str, Any]) -> str:
    """Render zero-Markdown, flush-left plain-text 文案与标签.md for effortless copy-paste."""
    platforms_node = pub_data.get("platforms") if isinstance(pub_data.get("platforms"), dict) else pub_data
    acct = str(pub_data.get("account_ip_name") or pub_data.get("account_group") or "").strip()
    job_id = str(pub_data.get("job_id") or "").strip()
    sched = str(pub_data.get("scheduled_date") or "").strip()

    out: list[str] = []
    header_parts = [x for x in [acct, job_id, sched] if x]
    if header_parts:
        out.append(" ".join(header_parts))
        out.append("")

    order = [
        ("douyin", "抖音", "标题"),
        ("xhs", "小红书", "标题"),
        ("shipinhao", "视频号", "短标题"),
    ]
    for pname, plabel, title_label in order:
        pobj = platforms_node.get(pname)
        if not isinstance(pobj, dict):
            continue
        out.append(plabel)
        out.append("")

        raw_ct = pobj.get("cover_title")
        if isinstance(raw_ct, list):
            ct = " ".join(str(x).strip() for x in raw_ct if str(x).strip())
        else:
            ct = str(raw_ct or "").strip()
        if ct:
            out.append("封面标题")
            out.append(ct)
            out.append("")

        title = str(pobj.get("title") or "").strip()
        if title:
            out.append(title_label)
            out.append(title)
            out.append("")

        desc = str(pobj.get("desc") or "").strip()
        if desc:
            out.append("正文")
            out.append(desc)
            out.append("")

        topics_str = _format_topics_plain(pobj.get("topics"))
        if topics_str:
            out.append("话题")
            out.append(topics_str)
            out.append("")

        pinned = str(pobj.get("pinned_comment") or "").strip()
        if pinned:
            out.append("置顶首评")
            out.append(pinned)
            out.append("")

        decl = str(pobj.get("native_declaration") or "").strip()
        if decl:
            out.append("发布提醒")
            out.append(decl)
            out.append("")

        out.append("")

    chapters = pub_data.get("chapters")
    if isinstance(chapters, list) and chapters:
        out.append("章节看点")
        for ch in chapters:
            if isinstance(ch, dict):
                tm = str(ch.get("time") or "").strip()
                tt = str(ch.get("title") or "").strip()
                if tm or tt:
                    out.append(f"{tm} {tt}".strip())
        out.append("")

    return "\n".join(out).rstrip() + "\n"


def cmd_render_copy(args: argparse.Namespace) -> int:
    pub_p = Path(args.publish_json).resolve()
    if not pub_p.is_file():
        print(json.dumps({"ok": False, "error": f"publish.json not found: {pub_p}"}, ensure_ascii=False))
        return 2
    pub_data = json.loads(pub_p.read_text(encoding="utf-8"))
    out_p = Path(args.out).resolve() if args.out else (pub_p.parent / "copy.md")
    out_p.parent.mkdir(parents=True, exist_ok=True)
    txt = render_clean_copy_md(pub_data)
    out_p.write_text(txt, encoding="utf-8")
    print(json.dumps({"ok": True, "publish_json": rel_path(pub_p), "out": rel_path(out_p), "chars": len(txt)}, ensure_ascii=False))
    return 0


def cmd_confirm_publish(args: argparse.Namespace) -> int:
    now_iso = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    pub_date = args.published_at or date.today().isoformat()
    src_sha = (args.source_sha256 or "").strip()
    engine_id = ""
    # Auto-resolve source_sha256 & engine_id from batch-manifest.json or prior ledger entry when omitted
    if not src_sha:
        mf_path = svp_root() / "runs" / "batches" / args.batch_id / "batch-manifest.json"
        if mf_path.is_file():
            try:
                mf = json.loads(mf_path.read_text(encoding="utf-8"))
                for j in mf.get("jobs", []):
                    if j.get("job_id") == args.job_id:
                        src_sha = str(j.get("source_sha256") or "").strip()
                        engine_id = str(j.get("engine_id") or "").strip()
                        break
            except Exception:
                pass
    if not src_sha or not engine_id:
        for prev in reversed(load_ledger_records()):
            if prev.get("batch_id") == args.batch_id and prev.get("job_id") == args.job_id:
                if not src_sha and prev.get("source_sha256"):
                    src_sha = str(prev["source_sha256"]).strip()
                if not engine_id and prev.get("engine_id"):
                    engine_id = str(prev["engine_id"]).strip()
                if src_sha and engine_id:
                    break
    rec = {
        "event": "published_confirmed",
        "recorded_at": now_iso,
        "batch_id": args.batch_id,
        "job_id": args.job_id,
        "account_group": args.account_group.upper(),
        "engine_id": engine_id or None,
        "platform": args.platform,
        "published_at": pub_date,
        "source_sha256": src_sha,
        "post_url": args.post_url or "",
        "metrics": {
            "window": args.window,
            "plays": args.plays,
            "drop_2s_pct": args.drop_2s_pct,
            "complete_pct": args.complete_pct,
            "likes": args.likes,
            "comments": args.comments,
            "profile_visits": args.profile_visits,
            "dms": args.dms,
            "leads": args.leads,
        },
    }
    append_jsonl(ledger_path(), rec)
    append_jsonl(experiment_ledger_path(), rec)
    print(json.dumps({"recorded": True, "record": rec}, ensure_ascii=False, indent=2))
    return 0


def main() -> int:
    for _s in (sys.stdout, sys.stderr):
        if hasattr(_s, "reconfigure"):
            try:
                _s.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    p = argparse.ArgumentParser(description="短视频 v2_human_first 批次错峰分配、按日聚合交付与实验回流工具")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_plan = sub.add_parser("plan", help="将一批粗剪原片按日期错开分配给 G0-G4 五个号并生成 batch-manifest.json")
    p_plan.add_argument("--input-dir", default="", help="包含多条粗剪原片的目录")
    p_plan.add_argument("--clips", nargs="*", help="显式指定的一组原片路径")
    p_plan.add_argument("--batch-id", default="", help="批次 ID（默认自动生成）")
    p_plan.add_argument("--start-date", default="", help="起始发布日期 YYYY-MM-DD（默认今天）")
    p_plan.add_argument("--accounts", default="", help="目标账号组逗号分隔（默认 G0,G1,G2,G3,G4）")
    p_plan.add_argument("--daily-per-account", type=int, default=1, help="单号每日最大排片数（默认 1）")
    p_plan.add_argument("--reuse-cooldown-days", type=int, default=None, help="同原片跨号复用冷却天数（默认读 config/accounts.json=14）")
    p_plan.add_argument("--session-stagger-days", type=int, default=None, help="同场次衣着背景切片错峰天数")
    p_plan.add_argument("--allow-reuse", action="store_true", help="原片少于目标排片数时，按冷却期+换引擎+补真实素材规则生成错峰复用任务")
    p_plan.add_argument("--target-per-account", type=int, default=1, help="启用 --allow-reuse 时每号目标排片条数")
    p_plan.add_argument("--dry-run", action="store_true", help="仅生成 manifest 不追加持久化账本")
    p_plan.set_defaults(func=cmd_plan)

    p_del = sub.add_parser("deliver", help="构建不可变按发布日期聚合交付快照 delivery-vN/YYYY-MM-DD/")
    p_del.add_argument("--batch-manifest", required=True, help="batch-manifest.json 路径")
    p_del.set_defaults(func=cmd_deliver)

    p_rc = sub.add_parser("render-copy", help="由 publish.json 确定性生成零 Markdown 干扰符号的纯文本 copy.md / 文案与标签.md")
    p_rc.add_argument("--publish-json", required=True, help="publish.json 路径")
    p_rc.add_argument("--out", default="", help="输出路径（默认同目录 copy.md）")
    p_rc.set_defaults(func=cmd_render_copy)

    p_cf = sub.add_parser("confirm-publish", help="回填实际发布日与 24h/72h 平台留存/转化指标")
    p_cf.add_argument("--batch-id", required=True)
    p_cf.add_argument("--job-id", required=True)
    p_cf.add_argument("--account-group", required=True)
    p_cf.add_argument("--platform", choices=["douyin", "xhs", "shipinhao"], default="douyin")
    p_cf.add_argument("--published-at", default="", help="YYYY-MM-DD")
    p_cf.add_argument("--source-sha256", default="")
    p_cf.add_argument("--post-url", default="")
    p_cf.add_argument("--window", default="24h")
    p_cf.add_argument("--plays", type=int, default=None)
    p_cf.add_argument("--drop-2s-pct", type=float, default=None)
    p_cf.add_argument("--complete-pct", type=float, default=None)
    p_cf.add_argument("--likes", type=int, default=None)
    p_cf.add_argument("--comments", type=int, default=None)
    p_cf.add_argument("--profile-visits", type=int, default=None)
    p_cf.add_argument("--dms", type=int, default=None)
    p_cf.add_argument("--leads", type=int, default=None)
    p_cf.set_defaults(func=cmd_confirm_publish)

    args = p.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

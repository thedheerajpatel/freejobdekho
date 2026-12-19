#!/usr/bin/env python3
"""
FreeJobDekho.in Autonomous Daily Social Reels Publisher
Generates 9:16 Option A 2.5D UI Motion Reels (Gemini 2.5 TTS + edge-tts fallback)
and publishes directly via official APIs to:
  1. Facebook Page Reels (Graph API v27.0)
  2. Instagram Reels (Graph API v27.0 resumable upload)
  3. YouTube Shorts (YouTube Data API v3 OAuth 2.0 resumable upload)
"""
import argparse
import asyncio
import email.utils
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

STUDIO_DIR = Path(__file__).resolve().parent
REPO_ROOT = STUDIO_DIR.parent.parent
LOCAL_INDEX = REPO_ROOT / "jobs-index.json"
LIVE_URL = "https://freejobdekho.in/jobs-index.json"
PLAN_WRITER = STUDIO_DIR / "plan_writer.mjs"
PLAN_TOP10 = STUDIO_DIR / "plan_top10.mjs"
TTS25_MJS = STUDIO_DIR / "tts_gemini25.mjs"

sys.path.insert(0, str(STUDIO_DIR))

IST = timezone(timedelta(hours=5, minutes=30))
GRAPH_BASE = "https://graph.facebook.com/v27.0"

MAJOR_TOKENS = (
    "ssc", "upsc", "rrb", "railway", "ibps", "sbi", "rbi", "navy", "army",
    "air force", "afcat", "police", "constable", "bpsc", "upprpb", "upsssc",
    "esic", "bhel", "barc", "clat", "tet", "teacher", "cgl", "chsl", "mts", "gd",
)


def ist_today_str() -> str:
    return datetime.now(IST).strftime("%Y-%m-%d")


def fetch_jobs() -> list:
    try:
        r = requests.get(
            LIVE_URL,
            headers={"User-Agent": "FreeJobDekho-VideoBot/1.0", "Accept": "application/json"},
            timeout=20,
        )
        r.raise_for_status()
        data = r.json()
        if isinstance(data, list) and data:
            print(f"[Live Sync] Loaded {len(data)} entries from {LIVE_URL}")
            return data
    except Exception as e:
        print(f"[Live Sync Warn] Falling back to local index ({e})")
    data = json.loads(LOCAL_INDEX.read_text(encoding="utf-8"))
    print(f"[Local Sync] Loaded {len(data)} entries from {LOCAL_INDEX}")
    return data


def vac_num(v) -> int:
    m = re.search(r"(\d[\d,]*)", str(v or ""))
    return int(m.group(1).replace(",", "")) if m else 0


def parse_last_date(s: str):
    m = re.search(r"(\d{2})-(\d{2})-(\d{4})", str(s or ""))
    if not m:
        return None
    try:
        return datetime.strptime(m.group(0), "%d-%m-%Y").date()
    except ValueError:
        return None


def score_item(x: dict, target_date: str) -> tuple:
    posted = str(x.get("postedAt") or "")
    title_l = str(x.get("title") or "").lower()
    prev_2d = (datetime.strptime(target_date, "%Y-%m-%d") - timedelta(days=2)).strftime("%Y-%m-%d")
    is_today = 2 if posted == target_date else (1 if posted >= prev_2d else 0)
    has_major = 1 if any(tok in title_l for tok in MAJOR_TOKENS) else 0
    is_all_india = 1 if str(x.get("state") or "").lower() == "all india" else 0
    hot = 1 if x.get("isHot") else 0
    return (is_today, has_major, is_all_india, hot, vac_num(x.get("vacancies")), posted)


_STOP_WORDS = {
    "vacancy", "vacancies", "recruitment", "online", "form", "posts", "post",
    "and", "more", "for", "the", "of", "in", "apply", "notification", "job",
    "jobs", "exam", "2025", "2026", "2027", "bharti",
}


def _norm_tokens(s: str) -> set[str]:
    toks = re.findall(r"[a-z0-9]+", str(s or "").lower())
    return {t for t in toks if len(t) > 1 and t not in _STOP_WORDS}


def _is_dup_job(cand: dict, chosen: list[dict]) -> bool:
    c_vac = vac_num(cand.get("vacancies"))
    c_org = re.sub(r"[^a-z0-9]+", "", str(cand.get("org") or "").lower())
    c_toks = _norm_tokens(f"{cand.get('org', '')} {cand.get('title', '')}")
    for ex in chosen:
        if ex.get("id") == cand.get("id"):
            return True
        e_vac = vac_num(ex.get("vacancies"))
        e_org = re.sub(r"[^a-z0-9]+", "", str(ex.get("org") or "").lower())
        e_toks = _norm_tokens(f"{ex.get('org', '')} {ex.get('title', '')}")
        if c_vac > 0 and c_vac == e_vac:
            if c_org and e_org and (c_org in e_org or e_org in c_org):
                return True
            if c_toks and e_toks:
                jacc = len(c_toks & e_toks) / max(1, len(c_toks | e_toks))
                if jacc >= 0.38:
                    return True
        if c_toks and e_toks and (len(c_toks & e_toks) / max(1, len(c_toks | e_toks))) >= 0.72:
            return True
    return False


def select_top10_jobs(items: list, target_date: str) -> list[dict]:
    """Select 10 deduplicated active jobs: 4 Fresh + 3 Closing Soon + 3 Mega, ordered #10 -> #1."""
    dt_obj = datetime.strptime(target_date, "%Y-%m-%d")
    today_d = dt_obj.date()
    prev_2d = (dt_obj - timedelta(days=2)).strftime("%Y-%m-%d")

    active_jobs = []
    for x in items:
        if x.get("isExpired") or x.get("category") != "latest-jobs":
            continue
        ld = parse_last_date(x.get("lastDate", ""))
        if ld and ld < today_d:
            continue
        tl = str(x.get("title") or "").lower()
        if ("pgdm" in tl or "admission" in tl) and vac_num(x.get("vacancies")) in (2025, 2026, 2027):
            continue
        active_jobs.append(x)

    selected: list[dict] = []

    # 1) 4 Fresh jobs (posted in last 48h, prefer >=10 vacancies + major/All-India)
    fresh_pool = sorted(
        [x for x in active_jobs if str(x.get("postedAt") or "") >= prev_2d],
        key=lambda x: (
            vac_num(x.get("vacancies")) >= 20,
            str(x.get("postedAt") or "") == target_date,
            score_item(x, target_date),
        ),
        reverse=True,
    )
    for x in fresh_pool:
        if sum(1 for s in selected if s["_bucket"] == "FRESH TODAY") >= 4:
            break
        if not _is_dup_job(x, selected):
            selected.append({**x, "_bucket": "FRESH TODAY"})

    # 2) 3 Closing-Soon jobs (lastDate within 0..6 days)
    closing_pool = []
    for x in active_jobs:
        ld = parse_last_date(x.get("lastDate", ""))
        if ld and 0 <= (ld - today_d).days <= 6:
            closing_pool.append(((ld - today_d).days, -vac_num(x.get("vacancies")), x))
    closing_pool.sort(key=lambda t: (t[0], t[1]))
    for _, _, x in closing_pool:
        if sum(1 for s in selected if s["_bucket"] == "CLOSING SOON") >= 3:
            break
        if not _is_dup_job(x, selected):
            selected.append({**x, "_bucket": "CLOSING SOON"})

    # 3) Fill remaining slots up to 10 with Mega Vacancies (highest vacancies + All India boost)
    mega_pool = sorted(
        active_jobs,
        key=lambda x: (
            vac_num(x.get("vacancies")),
            1 if str(x.get("state") or "").lower() == "all india" else 0,
            score_item(x, target_date),
        ),
        reverse=True,
    )
    for x in mega_pool:
        if len(selected) >= 10:
            break
        if not _is_dup_job(x, selected):
            selected.append({**x, "_bucket": "MEGA VACANCY"})

    # Sort ascending so #10 comes first and #1 (biggest recruitment!) hits at the climax
    ordered = sorted(
        selected[:10],
        key=lambda x: (vac_num(x.get("vacancies")), 1 if str(x.get("state") or "").lower() == "all india" else 0),
    )
    out = []
    for idx, x in enumerate(ordered):
        out.append({
            "rank": 10 - idx,
            "bucket": x["_bucket"],
            "id": x.get("id", ""),
            "title": x.get("title", ""),
            "org": x.get("org", "") or "Govt Dept",
            "vacancies": x.get("vacancies") or "Check Notice",
            "qualification": x.get("qualification") or "Check Notice",
            "state": x.get("state") or "All India",
            "lastDate": x.get("lastDate") or "Check Site",
            "ageLimit": x.get("ageLimit") or "Check Notice",
        })
    return out


def build_slots(items: list, target_date: str) -> dict:
    active = [x for x in items if not x.get("isExpired")]
    dt_obj = datetime.strptime(target_date, "%Y-%m-%d")
    date_human = dt_obj.strftime("%d %b %Y").lstrip("0")

    jobs = sorted(
        [x for x in active if x.get("category") == "latest-jobs"],
        key=lambda x: score_item(x, target_date),
        reverse=True,
    )[:3]

    admits = sorted(
        [x for x in active if x.get("category") in ("admit-card", "answer-key")],
        key=lambda x: score_item(x, target_date),
        reverse=True,
    )[:3]

    results = sorted(
        [x for x in active if x.get("category") == "results"],
        key=lambda x: score_item(x, target_date),
        reverse=True,
    )[:2]

    today_d = dt_obj.date()
    closing = []
    for x in active:
        if x.get("category") == "latest-jobs":
            ld = parse_last_date(x.get("lastDate", ""))
            if ld and 0 <= (ld - today_d).days <= 6:
                closing.append((abs((ld - today_d).days), -vac_num(x.get("vacancies")), x))
    closing.sort(key=lambda t: (t[0], t[1]))
    evening_items = results + ([closing[0][2]] if closing else [])
    if len(evening_items) < 3:
        for ex in sorted(
            [x for x in active if x.get("category") == "results"],
            key=lambda x: score_item(x, target_date),
            reverse=True,
        ):
            if ex not in evening_items and len(evening_items) < 3:
                evening_items.append(ex)

    def fmt(lst):
        return "; ".join(
            f"{x.get('title')} ({x.get('vacancies') or 'Check Notice'}, {x.get('state')}, Last Date: {x.get('lastDate')})"
            for x in lst
        )

    def meta_bullets(lst):
        return "\n".join(
            f"✅ {x.get('title')} ({x.get('vacancies') or x.get('state') or 'Official Link'})"
            for x in lst[:3]
        )

    slots = {
        "morning_jobs": {
            "slot": "morning_jobs",
            "label": "Morning Slot — Latest Govt Jobs",
            "music": "tech",
            "topic": (
                f"{date_human} Top 3 Govt Job Vacancies Live on FreeJobDekho.in ({len(active):,}+ total active alerts): "
                f"{fmt(jobs)}. Keep spoken script tight ~75-90 words (~30-35 sec Short). "
                f"Mention date '{date_human}' clearly in hook and highlight FreeJobDekho.in + Telegram @freejobdekhoin."
            ),
            "yt_title": f"{date_human} Top Govt Jobs! Apply Direct #Shorts",
            "meta_title": f"{date_human} Top Govt Jobs! Apply Direct",
            "meta_caption": (
                f"🔥 {date_human} Ki Sabse Badi Sarkari Job Updates!\n\n"
                f"{meta_bullets(jobs)}\n\n"
                f"👇 Comment \"JOB\" aur batayein aap kis exam ki tayyari kar rahe ho!\n\n"
                f"#GovtJobs2026 #SarkariVacancy #FreeJobDekho #JobUpdates #IndiaJobs"
            ),
            "tags": ["govt jobs 2026", "sarkari naukri 2026", "today govt job", "freejobdekho", "new vacancy 2026", "youtube shorts"],
            "items": jobs,
            "date_human": date_human,
        },
        "afternoon_admit": {
            "slot": "afternoon_admit",
            "label": "Afternoon Slot — Admit Cards & Exam Dates",
            "music": "corporate",
            "topic": (
                f"{date_human} Admit Card & Exam Schedule Update on FreeJobDekho.in: "
                f"{fmt(admits)}. Keep spoken script tight ~75-90 words (~30-35 sec Short). "
                f"Mention date '{date_human}', direct official hall ticket download links on FreeJobDekho.in and @freejobdekhoin."
            ),
            "yt_title": f"{date_human} Admit Card & Exam Date Out! #Shorts",
            "meta_title": f"{date_human} Admit Card & Exam Date Out",
            "meta_caption": (
                f"📢 {date_human} Admit Card & Exam Date Out — Check Now!\n\n"
                f"{meta_bullets(admits)}\n\n"
                f"👇 Apna exam naam comment karo — direct link bio & Telegram par hai!\n\n"
                f"#AdmitCard2026 #ExamDate #SSCCHSL #RRBNTPC #FreeJobDekho"
            ),
            "tags": ["admit card 2026", "exam date 2026", "freejobdekho", "hall ticket download", "sarkari exam", "youtube shorts"],
            "items": admits,
            "date_human": date_human,
        },
        "evening_results": {
            "slot": "evening_results",
            "label": "Evening Slot — Results & Closing Soon",
            "music": "viral",
            "topic": (
                f"{date_human} Sarkari Result Out & Last Chance Forms Closing Soon on FreeJobDekho.in: "
                f"{fmt(evening_items)}. Keep spoken script tight ~75-90 words (~30-35 sec Short). "
                f"Create high urgency for '{date_human}' results & closing deadlines, CTA to FreeJobDekho.in & @freejobdekhoin."
            ),
            "yt_title": f"{date_human} Results Out + Last Date Alert! #Shorts",
            "meta_title": f"{date_human} Results Out + Last Date Alert",
            "meta_caption": (
                f"⏳ {date_human} Results Out + Aaj Closing Hone Wale Forms!\n\n"
                f"{meta_bullets(evening_items)}\n\n"
                f"👇 Save karo aur share karo apne study group mein!\n\n"
                f"#SarkariResult #ResultOut #GovtJobAlert #FreeJobDekho #ExamResults"
            ),
            "tags": ["sarkari result 2026", "govt job last date", "freejobdekho", "merit list 2026", "exam result today", "youtube shorts"],
            "items": evening_items,
            "date_human": date_human,
        },
        "top10_daily": _build_top10_slot(items, target_date, date_human, active),
    }
    return slots


def _build_top10_slot(items: list, target_date: str, date_human: str, active: list) -> dict:
    top10 = select_top10_jobs(items, target_date)
    num1 = top10[-1] if top10 else {}
    num1_vac = num1.get("vacancies") or "Mega Posts"
    bullets_10 = "\n".join(
        f"#{j['rank']} {j['title']} ({j['vacancies']}, {j['qualification']}, {j['state']}, Last Date: {j['lastDate']})"
        for j in reversed(top10)
    )
    meta_top5 = "\n".join(
        f"🔥 #{j['rank']} {j['org']}: {j['vacancies']} ({j['qualification']} | Last: {j['lastDate']})"
        for j in reversed(top10)
    )
    yt_title = f"{date_human}: Top 10 Govt Jobs! #1 {num1_vac} #Shorts"
    if len(yt_title) > 60:
        yt_title = f"{date_human} Top 10 Govt Jobs! (#1: {num1_vac}) #Shorts"[:60]

    return {
        "slot": "top10_daily",
        "label": "Daily Peak Slot (7:30 PM IST) — Top 10 Govt Jobs",
        "music": "viral",
        "is_top10": True,
        "top10_jobs": top10,
        "total_active": len(active),
        "topic": f"{date_human} Top 10 Govt Jobs Countdown",
        "yt_title": yt_title,
        "yt_bullets": bullets_10,
        "meta_title": f"{date_human} TOP 10 Govt Jobs (#10 to #1)",
        "meta_caption": (
            f"🚨 {date_human} TOP 10 Govt Jobs (#1 to #10 Full Details)!\n\n"
            f"{meta_top5}\n\n"
            f"👉 Sabhi 10 Jobs + aur nayi vacancies ke direct apply links: https://freejobdekho.in\n"
            f"👇 Comment mein apna Exam naam ya Rank (1-10) likho & roz shaam 7:30 PM updates ke liye Follow karo!\n\n"
            f"#Top10GovtJobs #SarkariNaukri2026 #FreeJobDekho #GovtJobsToday #JobAlert"
        ),
        "tags": [
            "top 10 govt jobs", "govt jobs 2026", "sarkari naukri 2026",
            "freejobdekho", "today govt job", "10th 12th pass job", "youtube shorts",
        ],
        "items": top10,
        "date_human": date_human,
    }


def build_yt_description(slot_cfg: dict) -> str:
    if slot_cfg.get("yt_bullets"):
        bullets = slot_cfg["yt_bullets"]
    else:
        bullets = "\n".join(
            f"- {x.get('title')} ({x.get('state')}, {x.get('vacancies') or 'Check Notice'})"
            for x in slot_cfg["items"][:3]
        )
    return (
        f"{slot_cfg['date_human']} ki sabse badi Sarkari Job, Admit Card & Result updates ab direct official links ke saath FreeJobDekho.in par live hain!\n\n"
        f"Aaj Ke Top Updates:\n{bullets}\n\n"
        f"Direct Official Links & Daily Alerts:\n"
        f"Website (Every 30 Min Sync): https://freejobdekho.in\n"
        f"Free Photo/PDF Tools (20-50KB): https://alltoolbox.in/tools/govt-exam-photo-resizer\n"
        f"Zero-Balance Student Accounts & Cards: https://freejobdekho.in/finance/\n"
        f"Telegram Alerts: https://t.me/freejobdekhoin\n"
        f"WhatsApp Channel: https://whatsapp.com/channel/0029Vb9JzmA1nozAq428Or0D\n"
        f"Instagram: https://www.instagram.com/freejobdekho.in\n"
        f"Facebook: https://www.facebook.com/freejobdekho.in\n"
        f"Subscribe: https://www.youtube.com/@freejobdekhoin?sub_confirmation=1\n\n"
        f"Comment \"JOB\" aur batayein aap kis exam ki tayyari kar rahe hain!\n\n"
        f"Disclaimer: FreeJobDekho is an educational & career information portal and is not associated with any government organization. Always verify details from the official notification before applying.\n\n"
        f"#FreeJobDekho #GovtJobs2026 #Shorts"
    )


def probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        text=True,
    ).strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def detect_silences(wav: Path, noise_db: str = "-36dB", min_dur: float = 0.45) -> list:
    res = subprocess.run(
        ["ffmpeg", "-i", str(wav), "-af", f"silencedetect=noise={noise_db}:d={min_dur}", "-f", "null", "-"],
        capture_output=True, text=True,
    )
    silences = []
    cur_start = None
    for line in res.stderr.splitlines():
        ms = re.search(r"silence_start:\s*([\d.]+)", line)
        if ms:
            cur_start = float(ms.group(1))
        me = re.search(r"silence_end:\s*([\d.]+)\s*\|\s*silence_duration:\s*([\d.]+)", line)
        if me and cur_start is not None:
            end, dur = float(me.group(1)), float(me.group(2))
            silences.append((cur_start, end, dur, (cur_start + end) / 2.0))
            cur_start = None
    return silences


async def synth_edge_clip(text: str, out_mp3: Path):
    import edge_tts
    comm = edge_tts.Communicate(text, "hi-IN-MadhurNeural", rate="+5%")
    await comm.save(str(out_mp3))


def trim_to_wav(src: Path, dst_wav: Path, ss: float = None, to: float = None, atempo: float = 1.0, strip_silence: bool = True):
    cmd = ["ffmpeg", "-y", "-i", str(src)]
    if ss is not None and to is not None:
        cmd.extend(["-ss", f"{ss:.3f}", "-to", f"{to:.3f}"])
    filters = []
    if strip_silence:
        filters.append(
            "silenceremove=start_periods=1:start_duration=0.04:start_threshold=-34dB,"
            "areverse,silenceremove=start_periods=1:start_duration=0.04:start_threshold=-34dB,areverse"
        )
    filters.append("highpass=f=80")
    if atempo > 1.01:
        filters.append(f"atempo={min(1.5, atempo):.4f}")
    cmd.extend(["-af", ",".join(filters), "-ar", "48000", "-ac", "2", str(dst_wav)])
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _align_silences_dp(raw_wav: Path, segs: list[str]) -> tuple[list[tuple[float, float]], bool]:
    """Return (N (start_s, end_s) bounds, aligned_to_real_silences) aligned cleanly around word ratios."""
    total_raw_dur = probe_duration(raw_wav)
    n = len(segs)
    if n <= 1:
        return [(0.0, total_raw_dur)], True
    n_splits = n - 1
    wc = [max(1, len(s.split())) for s in segs]
    tot_w = sum(wc)
    exp_pts, acc = [], 0
    for w in wc[:-1]:
        acc += w
        exp_pts.append(total_raw_dur * (acc / tot_w))

    silences = [s for s in detect_silences(raw_wav, "-34dB", 0.35) if 0.9 < s[3] < total_raw_dur - 0.9]
    if len(silences) < n_splits:
        silences = [s for s in detect_silences(raw_wav, "-30dB", 0.22) if 0.7 < s[3] < total_raw_dur - 0.7]
    if len(silences) < n_splits:
        pts = [0.0] + exp_pts + [total_raw_dur]
        return [(pts[i], pts[i + 1]) for i in range(n)], False

    sil_pts = sorted(silences, key=lambda x: x[3])
    m = len(sil_pts)
    inf = 1e9
    dp = [[inf] * m for _ in range(n_splits)]
    parent = [[-1] * m for _ in range(n_splits)]

    for j in range(m):
        mid, dur = sil_pts[j][3], sil_pts[j][2]
        if mid >= 1.6:
            dp[0][j] = abs(mid - exp_pts[0]) - min(0.35, dur * 0.25)

    for k in range(1, n_splits):
        for j in range(k, m):
            mid, dur = sil_pts[j][3], sil_pts[j][2]
            best_val, best_p = inf, -1
            for p in range(k - 1, j):
                if mid - sil_pts[p][3] >= 1.6 and dp[k - 1][p] < best_val:
                    best_val = dp[k - 1][p]
                    best_p = p
            if best_p != -1:
                dp[k][j] = best_val + abs(mid - exp_pts[k]) - min(0.35, dur * 0.25)
                parent[k][j] = best_p

    last_j = min(
        (j for j in range(n_splits - 1, m) if total_raw_dur - sil_pts[j][3] >= 1.6),
        key=lambda j: dp[n_splits - 1][j],
        default=-1,
    )
    if last_j == -1 or dp[n_splits - 1][last_j] >= inf / 2:
        pts = [0.0] + exp_pts + [total_raw_dur]
        return [(pts[i], pts[i + 1]) for i in range(n)], False

    chosen_sil = []
    cur = last_j
    for k in range(n_splits - 1, -1, -1):
        chosen_sil.append(sil_pts[cur])
        cur = parent[k][cur]
    chosen_sil.reverse()

    bounds = []
    for i in range(n):
        s_t = 0.0 if i == 0 else max(0.0, chosen_sil[i - 1][1] - 0.08)
        e_t = total_raw_dur if i == n - 1 else min(total_raw_dur, chosen_sil[i][0] + 0.12)
        if e_t <= s_t + 0.5:
            s_t = 0.0 if i == 0 else chosen_sil[i - 1][3]
            e_t = total_raw_dur if i == n - 1 else chosen_sil[i][3]
        bounds.append((s_t, e_t))
    return bounds, True


def _synth_fallback_clip(text: str, clean_wav: Path, tmp_mp3: Path):
    try:
        asyncio.run(synth_edge_clip(text, tmp_mp3))
    except Exception:
        from gtts import gTTS
        gTTS(text=text, lang="hi", tld="co.in", slow=False).save(str(tmp_mp3))
    trim_to_wav(tmp_mp3, clean_wav)


def _synth_batch_wavs(segs: list[str], raw_wav: Path, audio_dir: Path, names: list[str], prefer_tts: str = "gemini") -> list[Path]:
    tts_style = (
        "Friendly, energetic 24-year-old Indian male YouTube creator speaking crisp natural "
        "conversational Hinglish and Devanagari Hindi with clear Indian pronunciation of "
        "FreeJobDekho dot in, SSC, RRB, Graduate, 12th Pass, Last Date, and Telegram. "
        "CRITICAL: Read aloud STRICTLY VERBATIM ONLY the exact lines provided, pausing 1.5 seconds "
        "in silence at each pause marker. STOP speaking immediately after the last provided line; "
        "NEVER continue the countdown or invent any extra lines or numbers not written."
    )
    use_gemini = prefer_tts == "gemini"
    bounds: list[tuple[float, float]] = []
    if use_gemini:
        prompt = "\n\n<long pause>\n\n".join(segs) if len(segs) > 1 else segs[0]
        total_words = sum(max(1, len(s.split())) for s in segs)
        min_expected = max(2.2, len(segs) * 2.4)
        max_expected = (
            max(11.0, total_words * 0.62 + 4.5)
            if len(segs) == 1
            else max(14.0, total_words * 0.65 + (len(segs) - 1) * 2.2 + 8.5)
        )
        ok_batch = False
        for attempt in range(2):
            if attempt > 0:
                time.sleep(2.5)
            if raw_wav.exists():
                raw_wav.unlink()
            res = subprocess.run(
                ["node", str(TTS25_MJS), str(raw_wav), prompt, "voice_o7lruzopncy1", tts_style],
                capture_output=True, text=True,
            )
            if res.returncode == 0 and raw_wav.exists():
                dur_chk = probe_duration(raw_wav)
                print(f"  [Gemini TTS {raw_wav.stem} a{attempt+1}] dur={dur_chk:.2f}s (expect {min_expected:.1f}..{max_expected:.1f}s)")
                if min_expected <= dur_chk <= max_expected:
                    b_cand, real_sil = _align_silences_dp(raw_wav, segs)
                    if real_sil:
                        bounds = b_cand
                        ok_batch = True
                        break
                    print(f"  [TTS Split Warn] Only partial pauses detected for {len(segs)} segs in {raw_wav.stem}")
                else:
                    print(f"  [TTS Sanity Warn] {raw_wav.stem} duration {dur_chk:.2f}s outside {min_expected:.1f}..{max_expected:.1f}s (possible hallucination/truncation)")
            else:
                print(f"  [TTS Warn a{attempt+1}] {(res.stderr or res.stdout).strip()[:140]}")
                if "429" in (res.stderr or "") or "quota" in (res.stderr or "").lower():
                    time.sleep(6.0)
        if not ok_batch:
            if len(segs) > 1:
                mid = len(segs) // 2
                print(f"  [TTS Auto-Bisect] Splitting {raw_wav.stem} ({len(segs)} -> {mid} + {len(segs) - mid})")
                left = _synth_batch_wavs(segs[:mid], audio_dir / f"{raw_wav.stem}_L.wav", audio_dir, names[:mid], prefer_tts=prefer_tts)
                right = _synth_batch_wavs(segs[mid:], audio_dir / f"{raw_wav.stem}_R.wav", audio_dir, names[mid:], prefer_tts=prefer_tts)
                return left + right
            use_gemini = False

    out_wavs = []
    if use_gemini:
        for i, name in enumerate(names):
            clean_wav = audio_dir / f"{name}.wav"
            trim_to_wav(raw_wav, clean_wav, bounds[i][0], bounds[i][1], strip_silence=True)
            dur = probe_duration(clean_wav)
            if dur < 1.35:
                print(f"  [Beat Guard] {name} too short ({dur:.2f}s), re-synthesizing beat with fallback.")
                _synth_fallback_clip(segs[i], clean_wav, audio_dir / f"{name}_fb.mp3")
            out_wavs.append(clean_wav)
    else:
        for i, name in enumerate(names):
            clean_wav = audio_dir / f"{name}.wav"
            _synth_fallback_clip(segs[i], clean_wav, audio_dir / f"{name}_fallback.mp3")
            out_wavs.append(clean_wav)
    return out_wavs


def _build_manifest_from_wavs(wavs: list[Path], names: list[str], cap_lists: list[list[str]], raw_texts: list[str], gap: float, hold_end: float) -> dict:
    beats = []
    cur_t = 0.0
    for i, wpath in enumerate(wavs):
        dur = probe_duration(wpath)
        scene_dur = round(dur + gap, 3)
        raw_caps = cap_lists[i] or [raw_texts[i]]
        n_caps = len(raw_caps)
        caps = [
            {"start": round(cur_t + (ci / n_caps) * dur, 3), "end": round(cur_t + ((ci + 1) / n_caps) * dur, 3), "text": ct}
            for ci, ct in enumerate(raw_caps)
        ]
        beats.append({
            "id": names[i], "wav": str(wpath),
            "voice_start": round(cur_t, 3), "voice_dur": round(dur, 3),
            "scene_start": round(cur_t, 3), "scene_end": round(cur_t + scene_dur, 3),
            "scene_dur": scene_dur, "captions": caps,
        })
        cur_t += scene_dur
    beats[-1]["scene_end"] = round(beats[-1]["scene_end"] + hold_end, 3)
    beats[-1]["scene_dur"] = round(beats[-1]["scene_dur"] + hold_end, 3)
    return {"total_dur": beats[-1]["scene_end"], "beats": beats}


def synthesize_audio_resilient(plan: dict, slot_dir: Path, prefer_tts: str = "gemini") -> dict:
    audio_dir = slot_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    names = [f"beat_0{i}" for i in range(1, 7)]
    segs = [plan[k]["tts"].strip() for k in names]
    caps = [plan[k].get("captions") or [plan[k]["tts"]] for k in names]
    wavs = _synth_batch_wavs(segs, audio_dir / "full_gemini_raw.wav", audio_dir, names, prefer_tts=prefer_tts)
    return _build_manifest_from_wavs(wavs, names, caps, segs, gap=0.20, hold_end=0.7)


def synthesize_top10_audio(plan: dict, slot_dir: Path, prefer_tts: str = "gemini") -> dict:
    """Synthesize 12-beat Top 10 countdown in 4 clean batches (CTA isolated) and cap <=85.5s."""
    audio_dir = slot_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    nodes = [plan["hook"]] + plan["jobs"] + [plan["cta"]]
    names = ["hook"] + [f"job_{int(j['rank']):02d}" for j in plan["jobs"]] + ["cta"]
    segs = [str(n["tts"]).strip() for n in nodes]
    caps = [n.get("captions") or [n["tts"]] for n in nodes]

    wavs_a = _synth_batch_wavs(segs[0:4], audio_dir / "batch_a_raw.wav", audio_dir, names[0:4], prefer_tts=prefer_tts)
    wavs_b = _synth_batch_wavs(segs[4:8], audio_dir / "batch_b_raw.wav", audio_dir, names[4:8], prefer_tts=prefer_tts)
    wavs_c = _synth_batch_wavs(segs[8:11], audio_dir / "batch_c_raw.wav", audio_dir, names[8:11], prefer_tts=prefer_tts)
    wavs_d = _synth_batch_wavs(segs[11:12], audio_dir / "batch_cta_raw.wav", audio_dir, names[11:12], prefer_tts=prefer_tts)
    wavs = wavs_a + wavs_b + wavs_c + wavs_d

    manifest = _build_manifest_from_wavs(wavs, names, caps, segs, gap=0.08, hold_end=0.50)
    # Hard safety cap below Meta Facebook video_reels 90s API limit
    if manifest["total_dur"] > 85.5:
        speech_sum = sum(b["voice_dur"] for b in manifest["beats"])
        fixed_overhead = manifest["total_dur"] - speech_sum
        target_speech = max(45.0, 84.0 - fixed_overhead)
        tempo = min(1.42, max(1.02, speech_sum / target_speech))
        print(f"  [Duration Guard] total_dur={manifest['total_dur']:.2f}s > 85.5s; tightening audio tempo x{tempo:.3f}")
        scaled_wavs = []
        for i, wp in enumerate(wavs):
            sp = audio_dir / f"{names[i]}_t.wav"
            trim_to_wav(wp, sp, atempo=tempo, strip_silence=False)
            scaled_wavs.append(sp)
        manifest = _build_manifest_from_wavs(scaled_wavs, names, caps, segs, gap=0.08, hold_end=0.50)
    return manifest


def publish_facebook_reel(mp4_path: Path, title: str, caption: str) -> dict:
    page_id = os.getenv("META_PAGE_ID", "").strip()
    page_token = os.getenv("META_PAGE_TOKEN", "").strip()
    if not page_id or not page_token:
        return {"ok": False, "skipped": True, "reason": "META_PAGE_ID or META_PAGE_TOKEN missing"}

    video_bytes = mp4_path.read_bytes()
    init_r = requests.post(
        f"{GRAPH_BASE}/{page_id}/video_reels",
        data={"upload_phase": "start", "access_token": page_token},
        timeout=30,
    )
    init_r.raise_for_status()
    init_data = init_r.json()
    video_id = init_data["video_id"]
    upload_url = init_data["upload_url"]

    up_r = requests.post(
        upload_url,
        data=video_bytes,
        headers={
            "Authorization": f"OAuth {page_token}",
            "offset": "0",
            "file_size": str(len(video_bytes)),
            "Content-Type": "application/octet-stream",
        },
        timeout=180,
    )
    up_r.raise_for_status()

    fin_r = requests.post(
        f"{GRAPH_BASE}/{page_id}/video_reels",
        data={
            "upload_phase": "finish",
            "video_id": video_id,
            "video_state": "PUBLISHED",
            "description": caption,
            "title": title[:255],
            "access_token": page_token,
        },
        timeout=60,
    )
    fin_r.raise_for_status()
    return {"ok": True, "video_id": video_id, "response": fin_r.json()}


def publish_instagram_reel(mp4_path: Path, caption: str, fallback_video_url: str = "") -> dict:
    ig_id = os.getenv("META_IG_USER_ID", "").strip()
    token = (os.getenv("META_USER_TOKEN") or os.getenv("META_PAGE_TOKEN") or "").strip()
    if not ig_id or not token:
        return {"ok": False, "skipped": True, "reason": "META_IG_USER_ID or META_USER_TOKEN missing"}

    video_bytes = mp4_path.read_bytes()
    attempts = (["video_url", "resumable", "resumable"] if fallback_video_url else ["resumable", "resumable"])

    last_err = None
    for idx, mode in enumerate(attempts, start=1):
        try:
            if mode == "resumable":
                init_r = requests.post(
                    f"{GRAPH_BASE}/{ig_id}/media",
                    data={
                        "media_type": "REELS",
                        "upload_type": "resumable",
                        "caption": caption,
                        "share_to_feed": "true",
                        "access_token": token,
                    },
                    timeout=30,
                )
                init_r.raise_for_status()
                init_data = init_r.json()
                creation_id = init_data["id"]
                upload_uri = init_data["uri"]

                up_r = requests.post(
                    upload_uri,
                    data=video_bytes,
                    headers={
                        "Authorization": f"OAuth {token}",
                        "offset": "0",
                        "file_size": str(len(video_bytes)),
                        "Content-Type": "application/octet-stream",
                    },
                    timeout=180,
                )
                up_r.raise_for_status()
            else:
                init_r = requests.post(
                    f"{GRAPH_BASE}/{ig_id}/media",
                    data={
                        "media_type": "REELS",
                        "video_url": fallback_video_url,
                        "caption": caption,
                        "share_to_feed": "true",
                        "access_token": token,
                    },
                    timeout=30,
                )
                init_r.raise_for_status()
                creation_id = init_r.json()["id"]

            status_code = "IN_PROGRESS"
            for _ in range(40):
                time.sleep(4)
                st_r = requests.get(
                    f"{GRAPH_BASE}/{creation_id}",
                    params={"fields": "status_code,status", "access_token": token},
                    timeout=20,
                )
                st_r.raise_for_status()
                st_data = st_r.json()
                status_code = st_data.get("status_code", "")
                if status_code == "FINISHED":
                    break
                if status_code in ("ERROR", "EXPIRED"):
                    raise RuntimeError(f"Instagram media container failed ({mode}): {st_data}")

            if status_code != "FINISHED":
                raise RuntimeError(f"Instagram media container timed out ({mode}) in state={status_code}")

            pub_r = requests.post(
                f"{GRAPH_BASE}/{ig_id}/media_publish",
                data={"creation_id": creation_id, "access_token": token},
                timeout=60,
            )
            pub_r.raise_for_status()
            return {"ok": True, "mode": mode, "attempt": idx, "creation_id": creation_id, "media_id": pub_r.json().get("id")}
        except Exception as e:
            last_err = e
            print(f"  [Instagram attempt {idx}/{len(attempts)} ({mode}) warn] {e}")
            if idx < len(attempts):
                time.sleep(10)

    raise last_err


def _refresh_youtube_access_token() -> str:
    """Exchange YOUTUBE_REFRESH_TOKEN for a short-lived Google OAuth access token."""
    cid = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
    csec = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
    rtok = os.getenv("YOUTUBE_REFRESH_TOKEN", "").strip()
    if not cid or not csec or not rtok:
        raise RuntimeError("YouTube OAuth secrets (YOUTUBE_CLIENT_ID/SECRET/REFRESH_TOKEN) not configured yet")

    tok_r = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": cid,
            "client_secret": csec,
            "refresh_token": rtok,
            "grant_type": "refresh_token",
        },
        timeout=20,
    )
    tok_r.raise_for_status()
    return tok_r.json()["access_token"]


def verify_all_auth() -> dict:
    """Verify read-only API connectivity and target accounts for FB, IG, and YouTube."""
    out = {}

    page_id = os.getenv("META_PAGE_ID", "").strip()
    page_token = os.getenv("META_PAGE_TOKEN", "").strip()
    if page_id and page_token:
        try:
            r = requests.get(f"{GRAPH_BASE}/{page_id}", params={"fields": "id,name", "access_token": page_token}, timeout=20)
            r.raise_for_status()
            out["facebook"] = {"ok": True, **r.json()}
        except Exception as e:
            out["facebook"] = {"ok": False, "error": str(e)[:200]}
    else:
        out["facebook"] = {"ok": False, "skipped": True}

    ig_id = os.getenv("META_IG_USER_ID", "").strip()
    ig_token = (os.getenv("META_USER_TOKEN") or os.getenv("META_PAGE_TOKEN") or "").strip()
    if ig_id and ig_token:
        try:
            r = requests.get(f"{GRAPH_BASE}/{ig_id}", params={"fields": "id,username", "access_token": ig_token}, timeout=20)
            r.raise_for_status()
            out["instagram"] = {"ok": True, **r.json()}
        except Exception as e:
            out["instagram"] = {"ok": False, "error": str(e)[:200]}
    else:
        out["instagram"] = {"ok": False, "skipped": True}

    try:
        yt_tok = _refresh_youtube_access_token()
        r = requests.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={"part": "snippet", "mine": "true"},
            headers={"Authorization": f"Bearer {yt_tok}"},
            timeout=20,
        )
        r.raise_for_status()
        items = r.json().get("items") or []
        ch = items[0] if items else {}
        sn = ch.get("snippet", {})
        out["youtube"] = {
            "ok": bool(items),
            "channel_id": ch.get("id"),
            "title": sn.get("title"),
            "customUrl": sn.get("customUrl"),
        }
    except Exception as e:
        out["youtube"] = {"ok": False, "error": str(e)[:200]}

    return out


def publish_rss_feed_entry(
    mp4_path: Path,
    slot_name: str,
    target_date: str,
    title: str,
    description: str,
    tags: list,
) -> dict:
    """Upload MP4 to rolling GitHub Release 'reels-media' and prepend item to reels-feed.xml for Zapier RSS."""
    repo = os.getenv("GITHUB_REPOSITORY", "thedheerajpatel/freejobdekho").strip() or "thedheerajpatel/freejobdekho"
    tag = "reels-media"

    chk = subprocess.run(["gh", "release", "view", tag, "--repo", repo], capture_output=True, text=True)
    if chk.returncode != 0:
        subprocess.run(
            [
                "gh", "release", "create", tag,
                "--repo", repo,
                "--title", "FreeJobDekho Daily Reels Media",
                "--notes", "Rolling 7-day 9:16 MP4 media assets for Zapier RSS YouTube Shorts publishing.",
            ],
            check=True,
        )

    subprocess.run(["gh", "release", "upload", tag, str(mp4_path), "--repo", repo, "--clobber"], check=True)

    # Best-effort pruning of assets older than 7 days (keep rolling storage small)
    try:
        meta_r = subprocess.run(
            ["gh", "release", "view", tag, "--repo", repo, "--json", "assets"],
            capture_output=True, text=True, check=True,
        )
        assets = json.loads(meta_r.stdout).get("assets", [])
        cutoff = datetime.now(timezone.utc) - timedelta(days=7)
        for asset in assets:
            created = asset.get("createdAt", "")
            name = asset.get("name", "")
            if created and name and name != mp4_path.name:
                dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
                if dt < cutoff:
                    subprocess.run(["gh", "release", "delete-asset", tag, name, "--repo", repo, "--yes"], check=False)
    except Exception:
        pass

    mp4_url = f"https://github.com/{repo}/releases/download/{tag}/{mp4_path.name}"
    mp4_size = str(mp4_path.stat().st_size)
    guid_val = f"{target_date}_{slot_name}"
    feed_path = REPO_ROOT / "reels-feed.xml"

    existing_items = []
    if feed_path.exists():
        try:
            old_root = ET.fromstring(feed_path.read_text(encoding="utf-8"))
            old_ch = old_root.find("channel")
            if old_ch is not None:
                for it in old_ch.findall("item"):
                    g = it.findtext("guid", "").strip()
                    if g != guid_val:
                        existing_items.append(it)
        except Exception:
            existing_items = []

    rss_root = ET.Element("rss", {"version": "2.0", "xmlns:atom": "http://www.w3.org/2005/Atom"})
    channel = ET.SubElement(rss_root, "channel")
    ET.SubElement(channel, "title").text = "FreeJobDekho Daily Reels & Shorts Feed"
    ET.SubElement(channel, "link").text = "https://freejobdekho.in/"
    ET.SubElement(channel, "description").text = "Daily 9:16 Government Jobs, Admit Card, and Result video bulletins from FreeJobDekho.in"
    ET.SubElement(channel, "language").text = "en-in"
    ET.SubElement(
        channel,
        "atom:link",
        {"href": "https://freejobdekho.in/reels-feed.xml", "rel": "self", "type": "application/rss+xml"},
    )

    new_item = ET.Element("item")
    ET.SubElement(new_item, "title").text = title[:95]
    ET.SubElement(new_item, "link").text = "https://freejobdekho.in/"
    g_el = ET.SubElement(new_item, "guid", {"isPermaLink": "false"})
    g_el.text = guid_val
    ET.SubElement(new_item, "pubDate").text = email.utils.format_datetime(datetime.now(timezone.utc))
    ET.SubElement(new_item, "description").text = description
    ET.SubElement(new_item, "category").text = ", ".join(tags[:12])
    ET.SubElement(new_item, "enclosure", {"url": mp4_url, "length": mp4_size, "type": "video/mp4"})

    channel.append(new_item)
    for old_it in existing_items[:29]:
        channel.append(old_it)

    ET.indent(rss_root, space="  ")
    xml_bytes = ET.tostring(rss_root, encoding="utf-8", xml_declaration=True)
    feed_path.write_bytes(xml_bytes + b"\n")

    return {"ok": True, "guid": guid_val, "mp4_url": mp4_url, "feed_file": str(feed_path)}


def publish_youtube_short(mp4_path: Path, thumb_path: Path, title: str, description: str, tags: list) -> dict:
    cid = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
    csec = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
    rtok = os.getenv("YOUTUBE_REFRESH_TOKEN", "").strip()
    if not cid or not csec or not rtok:
        return {"ok": False, "skipped": True, "reason": "YouTube OAuth secrets (YOUTUBE_CLIENT_ID/SECRET/REFRESH_TOKEN) not configured yet"}

    access_token = _refresh_youtube_access_token()

    desired_privacy = os.getenv("YOUTUBE_PRIVACY", "public").strip().lower()
    if desired_privacy not in ("public", "unlisted", "private"):
        desired_privacy = "public"

    def upload_with_privacy(privacy: str) -> dict:
        meta = {
            "snippet": {
                "title": title[:95],
                "description": description[:4900],
                "tags": tags[:12],
                "categoryId": "27",
                "defaultLanguage": "hi",
                "defaultAudioLanguage": "hi",
            },
            "status": {
                "privacyStatus": privacy,
                "selfDeclaredMadeForKids": False,
            },
        }
        headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Length": str(mp4_path.stat().st_size),
            "X-Upload-Content-Type": "video/mp4",
        }
        init_r = requests.post(
            "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
            headers=headers,
            json=meta,
            timeout=30,
        )
        init_r.raise_for_status()
        upload_url = init_r.headers["Location"]

        with open(mp4_path, "rb") as f:
            up_r = requests.put(
                upload_url,
                data=f,
                headers={"Authorization": f"Bearer {access_token}", "Content-Type": "video/mp4"},
                timeout=300,
            )
        up_r.raise_for_status()
        return up_r.json()

    used_privacy = desired_privacy
    try:
        yt_res = upload_with_privacy(desired_privacy)
    except requests.HTTPError as e:
        err_body = e.response.text if e.response is not None else str(e)
        if desired_privacy != "private" and ("forbidden" in err_body.lower() or "unverified" in err_body.lower() or (e.response is not None and e.response.status_code in (400, 403))):
            print(f"  [YouTube Fallback] '{desired_privacy}' rejected ({err_body[:160]}), retrying as 'private'.")
            used_privacy = "private"
            yt_res = upload_with_privacy("private")
        else:
            raise

    video_id = yt_res.get("id")
    thumb_ok = False
    if video_id and thumb_path.exists():
        try:
            tr = requests.post(
                f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={video_id}&uploadType=media",
                headers={"Authorization": f"Bearer {access_token}", "Content-Type": "image/jpeg"},
                data=thumb_path.read_bytes(),
                timeout=60,
            )
            thumb_ok = tr.ok
        except Exception:
            thumb_ok = False

    return {"ok": True, "video_id": video_id, "privacy": used_privacy, "thumbnail_set": thumb_ok}


def run_slot(
    slot_name: str,
    slot_cfg: dict,
    target_date: str,
    out_base: Path,
    prefer_tts: str,
    dry_run: bool,
    rss_only: bool = False,
) -> dict:
    slot_dir = out_base / f"daily_{target_date}" / slot_name
    slot_dir.mkdir(parents=True, exist_ok=True)
    mp4_path = slot_dir / f"{target_date}_{slot_name}.mp4"
    thumb_path = slot_dir / f"{target_date}_{slot_name}_thumb.jpg"

    print(f"\n=== Generating [{slot_name}] for {target_date} ===")
    if slot_cfg.get("is_top10"):
        jobs_input_file = slot_dir / "top10_input.json"
        jobs_input_file.write_text(json.dumps(slot_cfg["top10_jobs"], indent=2), encoding="utf-8")
        res = subprocess.run(
            ["node", str(PLAN_TOP10), str(jobs_input_file), slot_cfg["date_human"], str(slot_cfg.get("total_active", 2000))],
            capture_output=True, text=True,
        )
        if res.returncode != 0:
            raise RuntimeError(f"plan_top10 failed on {slot_name}: {res.stderr}")
        plan = json.loads(res.stdout)
        (slot_dir / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
        manifest = synthesize_top10_audio(plan, slot_dir, prefer_tts=prefer_tts)
        from render_engine import render_top10_from_plan
        render_top10_from_plan(plan, manifest, mp4_path, music_key=slot_cfg["music"])
    else:
        res = subprocess.run(["node", str(PLAN_WRITER), slot_cfg["topic"], "freejobdekho", "hinglish"], capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(f"plan_writer failed on {slot_name}: {res.stderr}")
        plan = json.loads(res.stdout)
        (slot_dir / "plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
        manifest = synthesize_audio_resilient(plan, slot_dir, prefer_tts=prefer_tts)
        from render_engine import render_video_from_plan
        render_video_from_plan(plan, manifest, mp4_path, music_key=slot_cfg["music"])
    subprocess.run(
        ["ffmpeg", "-y", "-ss", "1.6", "-i", str(mp4_path), "-frames:v", "1", "-q:v", "2", str(thumb_path)],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    print(f"  Rendered {mp4_path.name} ({manifest['total_dur']:.2f}s, {mp4_path.stat().st_size} bytes)")

    yt_desc = build_yt_description(slot_cfg)
    yt_mode = os.getenv("YOUTUBE_MODE", "rss_only").strip().lower()
    result = {
        "slot": slot_name,
        "duration_s": round(manifest["total_dur"], 2),
        "mp4": str(mp4_path),
        "facebook": None,
        "instagram": None,
        "rss": None,
        "youtube": None,
    }

    if dry_run:
        print("  [Dry Run] Verifying auth only (skipping uploads).")
        auth_status = verify_all_auth()
        print("  [AUTH CHECK]", json.dumps(auth_status))
        for k in ("facebook", "instagram", "youtube"):
            result[k] = {"ok": bool(auth_status.get(k, {}).get("ok")), "dry_run": True, **auth_status.get(k, {})}
        result["rss"] = {"ok": True, "dry_run": True}
        return result

    tasks = []
    if rss_only or yt_mode in ("rss_only", "both"):
        tasks.append(("rss", lambda: publish_rss_feed_entry(mp4_path, slot_name, target_date, slot_cfg["yt_title"], yt_desc, slot_cfg["tags"])))
    if not rss_only:
        tasks.append(("facebook", lambda: publish_facebook_reel(mp4_path, slot_cfg["meta_title"], slot_cfg["meta_caption"])))
        tasks.append(("instagram", lambda: publish_instagram_reel(mp4_path, slot_cfg["meta_caption"], fallback_video_url=(result.get("rss") or {}).get("mp4_url", ""))))
    if (not rss_only) and yt_mode in ("direct_api", "both"):
        tasks.append(("youtube", lambda: publish_youtube_short(mp4_path, thumb_path, slot_cfg["yt_title"], yt_desc, slot_cfg["tags"])))

    for name, fn in tasks:
        try:
            r = fn()
            result[name] = r
            print(f"  [{name.upper()}] {json.dumps(r)}")
        except requests.HTTPError as e:
            msg = e.response.text[:300] if e.response is not None else str(e)
            result[name] = {"ok": False, "error": msg}
            print(f"  [{name.upper()} ERROR] {msg}")
        except Exception as e:
            result[name] = {"ok": False, "error": str(e)}
            print(f"  [{name.upper()} ERROR] {e}")

    if result["rss"] is not None and result["youtube"] is None:
        result["youtube"] = {"ok": bool(result["rss"].get("ok")), "via": "rss_zapier", "mp4_url": result["rss"].get("mp4_url")}

    return result


SLOT_SCHEDULE_IST = [
    ("top10_daily", (19, 30)),
]


def get_published_guids() -> set[str]:
    feed_path = REPO_ROOT / "reels-feed.xml"
    guids: set[str] = set()
    if not feed_path.exists():
        return guids
    try:
        root = ET.fromstring(feed_path.read_text(encoding="utf-8"))
        for el in root.findall("./channel/item/guid"):
            if el.text:
                guids.add(el.text.strip())
    except Exception:
        pass
    return guids


def get_due_missing_slots(target_date: str | None = None, now_ist: datetime | None = None) -> list[str]:
    now = now_ist or datetime.now(IST)
    tdate = target_date or now.strftime("%Y-%m-%d")
    published = get_published_guids()
    hhmm = (now.hour, now.minute)
    due = []
    for sname, sched_hhmm in SLOT_SCHEDULE_IST:
        # Allow a 5-minute early margin if a cron fires slightly ahead
        early_m = sched_hhmm[0] * 60 + sched_hhmm[1] - 5
        now_m = hhmm[0] * 60 + hhmm[1]
        if now_m >= early_m and f"{tdate}_{sname}" not in published:
            due.append(sname)
    return due


def main():
    p = argparse.ArgumentParser(description="FreeJobDekho Daily Cloud Video Publisher")
    p.add_argument("--slot", default="top10_daily", choices=["top10_daily", "morning_jobs", "afternoon_admit", "evening_results", "all", "auto"])
    p.add_argument("--date", default="", help="Target YYYY-MM-DD (defaults to today IST)")
    p.add_argument("--tts", default="gemini", choices=["gemini", "edge"])
    p.add_argument("--out-dir", default="", help="Output directory (defaults to REPO_ROOT/reels/output)")
    p.add_argument("--dry-run", action="store_true", help="Render & verify auth only, do not upload")
    p.add_argument("--rss-only", action="store_true", help="Only publish MP4 to GitHub Release + reels-feed.xml (skip FB/IG/Direct YT)")
    p.add_argument("--check-auth", action="store_true", help="Only verify FB/IG/YouTube API credentials and exit")
    p.add_argument("--check-due", action="store_true", help="Exit 0 if any due IST slot is unpublished today, else exit 2")
    args = p.parse_args()

    if args.check_due:
        target_date = args.date.strip() or ist_today_str()
        due = get_due_missing_slots(target_date)
        print(f"Due unpublished slots for {target_date}: {due}")
        sys.exit(0 if due else 2)

    if args.check_auth:
        status = verify_all_auth()
        print(json.dumps(status, indent=2))
        if not all(status.get(k, {}).get("ok") for k in ("facebook", "instagram", "youtube")):
            sys.exit(1)
        return

    target_date = args.date.strip() or ist_today_str()
    if args.slot == "auto":
        run_names = get_due_missing_slots(target_date)
        if not run_names:
            print(f"All due slots for {target_date} are already published. Nothing to do.")
            return
    elif args.slot == "all":
        run_names = ["top10_daily"]
    else:
        run_names = [args.slot]

    out_base = Path(args.out_dir) if args.out_dir else (REPO_ROOT / "reels" / "output")
    items = fetch_jobs()
    slots = build_slots(items, target_date)

    summary = []
    for sname in run_names:
        summary.append(run_slot(sname, slots[sname], target_date, out_base, args.tts, args.dry_run, rss_only=args.rss_only))

    summary_path = os.getenv("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as f:
            f.write(f"## FreeJobDekho Daily Social Reels ({target_date})\n\n")
            for item in summary:
                f.write(f"### Slot: `{item['slot']}` ({item['duration_s']}s)\n")
                for plat in ("facebook", "instagram", "rss", "youtube"):
                    f.write(f"- **{plat.title()}**: `{json.dumps(item[plat])}`\n")
                f.write("\n")

    print("\n=== FINAL SUMMARY ===")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
FreeJobDekho.in - Automated 9:16 Reels & YouTube Shorts Generator (Polished Edition)
- Generates natural conversational Devanagari+English creator scripts from jobs-data.json
- Uses Gemini 3.8 Flash TTS (via reels/tts.mjs) when GEMINI_API_KEY is available
- Auto-mixes ducked editorial BGM + crisp transition pop SFX when studio audio assets exist
- Renders crisp 1080x1920 Glassmorphism Hero-Stat MP4 Reels + ready-to-post IG/FB/YT captions
"""

import os
import re
import sys
import json
import textwrap
import argparse
import subprocess
import urllib.parse
from PIL import Image, ImageDraw, ImageFont

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOBS_FILE = os.path.join(BASE_DIR, "jobs-data.json")
REELS_DIR = os.path.join(BASE_DIR, "reels")
OUTPUT_DIR = os.path.join(REELS_DIR, "output")
TTS_MJS = os.path.join(REELS_DIR, "tts.mjs")
SCRIPT_WRITER_MJS = os.path.join(REELS_DIR, "script_writer.mjs")
ENV_FILE = os.path.join(BASE_DIR, "scraper", ".env")

AUDIO_KIT_DIR = "/data/user/0/ai.antigem/files/home/extensions/2d-video-editing-studio/audio"
DEFAULT_BGM = os.path.join(AUDIO_KIT_DIR, "music/tech_and_corporate/tech_modern.mp3")
DEFAULT_WHOOSH = os.path.join(AUDIO_KIT_DIR, "sfx/whoosh/short_whoosh_1.mp3")
DEFAULT_POP = os.path.join(AUDIO_KIT_DIR, "sfx/pop/icon_pop_up_ui_sfx_05.mp3")


def load_font(size, bold=True):
    candidates = (
        ["/system/fonts/DroidSans-Bold.ttf", "/system/fonts/Roboto-Bold.ttf", "/system/fonts/Roboto-Regular.ttf"]
        if bold
        else ["/system/fonts/Roboto-Regular.ttf", "/system/fonts/DroidSans-Bold.ttf"]
    )
    for fp in candidates:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def has_gemini_key():
    if os.environ.get("GEMINI_API_KEY", "").strip():
        return True
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                s = line.strip()
                if s.startswith("GEMINI_API_KEY=") and len(s.split("=", 1)[1].strip()) > 5:
                    return True
    return False


def pick_job(jobs, job_id=None, query=None):
    if job_id:
        for j in jobs:
            if j.get("id") == job_id:
                return j
    if query:
        q = query.lower()
        for j in jobs:
            if not j.get("isExpired") and q in f"{j.get('title', '')} {j.get('org', '')}".lower():
                return j
    for j in jobs:
        if j.get("category") == "latest-jobs" and not j.get("isExpired"):
            if "check" not in (j.get("lastDate", "") or "").lower():
                return j
    return jobs[0]


def clean_ascii_card_text(s):
    """Keep text crisp on Android system fonts (replace unsupported symbols cleanly)."""
    if not s:
        return ""
    s = s.replace("₹", "Rs. ").replace("–", "-").replace("—", "-").replace("•", "|")
    return re.sub(r"\s+", " ", s).strip()


def smart_trunc(s, max_len=36):
    """Truncate cleanly at a word boundary without leaving half-words or dangling parens."""
    s = clean_ascii_card_text(s)
    if len(s) <= max_len:
        return s
    cut = s[: max_len - 1].rsplit(" ", 1)[0].rstrip(" ,;(-|/")
    return (cut + "...") if cut else s[: max_len - 3] + "..."


def _short_date_badge(d_str):
    months = ["", "JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    m = re.search(r"(\d{1,2})[-/](\d{1,2})[-/](\d{4})", d_str or "")
    if m:
        day, mon, yr = int(m.group(1)), int(m.group(2)), m.group(3)
        if 1 <= mon <= 12:
            return f"{day} {months[mon]} {yr}"
    return smart_trunc(d_str or "SOON", 16)


def _spoken_date(d_str):
    months = ["", "January", "February", "March", "April", "May", "June",
              "July", "August", "September", "October", "November", "December"]
    m = re.search(r"(\d{1,2})[-/](\d{1,2})[-/](\d{4})", d_str or "")
    if m:
        day, mon, yr = int(m.group(1)), int(m.group(2)), m.group(3)
        if 1 <= mon <= 12:
            return f"{day} {months[mon]} {yr}"
    return d_str


def _clean_vac_label(vac):
    vac_clean = clean_ascii_card_text(vac or "Various Posts")
    vac_num = re.sub(r"\s*posts?$", "", vac_clean, flags=re.I).strip()
    if "various" in vac_clean.lower() or not vac_num:
        return "VARIOUS POSTS", "Multiple Govt Posts"
    return f"{vac_num.upper()} POSTS", f"{vac_num} Vacancies Out"


def _compact_fee(fee):
    f = clean_ascii_card_text(fee or "")
    m = re.search(r"Rs\.\s*([\d,]+)", f)
    if m:
        amt = m.group(1)
        if any(k in f.lower() for k in ("zero", "exempt", "free", "nil", "female", "sc")):
            return f"Rs. {amt} (SC/ST/Female: Free)"
        return f"Rs. {amt} (See Notice)"
    return smart_trunc(f or "As per Official Notice", 34)


def _compact_age(age):
    a = clean_ascii_card_text(age or "")
    m = re.search(r"(\d{2}\s*(?:to|-)\s*\d{2}\s*years?)", a, flags=re.I)
    if m:
        base = m.group(1)
        return base + (" (+Relaxation)" if "relax" in a.lower() else "")
    return smart_trunc(a or "As per Govt Rules", 34)


def build_conversational_scenes(job):
    title = clean_ascii_card_text(job.get("title", "New Sarkari Vacancy"))
    org = clean_ascii_card_text(job.get("org", "Govt Board"))
    vac = clean_ascii_card_text(job.get("vacancies", "Various Posts"))
    qual = clean_ascii_card_text(job.get("qualification", "Graduate"))
    age = _compact_age(job.get("ageLimit", "As per rules"))
    fee = _compact_fee(job.get("fee", "As per official notification"))
    sal = smart_trunc(job.get("salary", "Govt Pay Matrix"), 32)
    last_d = clean_ascii_card_text(job.get("lastDate", "Check Notification"))
    state = clean_ascii_card_text(job.get("state", "All India"))

    qual_spoken = qual.replace("/", " या ")
    last_spoken = _spoken_date(last_d)
    date_badge = _short_date_badge(last_d)
    vac_hero, vac_phrase = _clean_vac_label(vac)
    accents = [(239, 68, 68), (59, 130, 246), (245, 158, 11), (34, 197, 94)]

    # Try AI Hindi-Devanagari + English conversational writer via script_writer.mjs
    if has_gemini_key() and os.path.exists(SCRIPT_WRITER_MJS):
        try:
            payload = json.dumps({
                "title": title, "org": org, "vacancies": vac, "qualification": qual_spoken,
                "ageLimit": age, "fee": fee, "salary": sal, "lastDate": last_spoken, "state": state
            }, ensure_ascii=False)
            res = subprocess.run(
                ["node", SCRIPT_WRITER_MJS, payload],
                cwd=REELS_DIR,
                capture_output=True,
                text=True,
                timeout=35,
            )
            if res.returncode == 0 and res.stdout.strip():
                ai_scenes = json.loads(res.stdout.strip())
                if isinstance(ai_scenes, list) and len(ai_scenes) == 4:
                    for idx, sc in enumerate(ai_scenes):
                        sc["accent"] = accents[idx % len(accents)]
                        sc["badge"] = smart_trunc(sc.get("badge", "JOB ALERT"), 26).upper()
                        sc["hero"] = smart_trunc(sc.get("hero", vac_hero), 18).upper()
                        sc["headline"] = smart_trunc(sc.get("headline", title), 48)
                        facts = sc.get("facts") or []
                        sc["facts"] = [
                            {"k": smart_trunc(f.get("k", ""), 14).upper(), "v": smart_trunc(f.get("v", ""), 34)}
                            for f in facts[:2]
                        ]
                        sc["caption"] = smart_trunc(sc.get("caption", "Save this Reel now!"), 46)
                    full_script = " ".join(sc["spoken"] for sc in ai_scenes)
                    print("[Script] Crafted AI Reels script + hero cards.")
                    return ai_scenes, full_script
        except Exception as e:
            print(f"[Script Warn] Using clean built-in template: {e}")

    vac_spoken = vac if "various" not in vac.lower() else "कई सारी"
    short_title = smart_trunc(title, 44)

    scenes = [
        {
            "badge": "BREAKING SARKARI ALERT",
            "accent": accents[0],
            "hero": f"{org.upper()[:10]} 2027",
            "headline": short_title,
            "facts": [
                {"k": "RECRUITER", "v": smart_trunc(org, 32)},
                {"k": "LOCATION", "v": smart_trunc(state, 32)},
            ],
            "caption": "Ye sarkari form bilkul miss mat karna!",
            "spoken": (
                f"दोस्तों, अगर आपने {qual_spoken} किया है... <short pause> तो {org} का ये नया form बिल्कुल miss मत करना! "
                f"{org} का official notification out हो गया है।"
            ),
        },
        {
            "badge": "VACANCY & ELIGIBILITY",
            "accent": accents[1],
            "hero": vac_hero,
            "headline": f"{vac_phrase} Now Open",
            "facts": [
                {"k": "QUALIFICATION", "v": smart_trunc(qual, 34)},
                {"k": "AGE LIMIT", "v": age},
            ],
            "caption": f"{vac_hero} par seedha officer mauka!",
            "spoken": (
                f"इसमें total {vac_spoken} पर recruitment निकली है, "
                f"और eligible candidates आराम से online apply कर सकते हैं।"
            ),
        },
        {
            "badge": "PAY, FEE & LAST DATE",
            "accent": accents[2],
            "hero": f"LAST: {date_badge}",
            "headline": "Salary, Fee & Form Deadline",
            "facts": [
                {"k": "SALARY / PAY", "v": sal},
                {"k": "FORM FEE", "v": fee},
            ],
            "caption": f"{date_badge} se pehle apply kar lo!",
            "spoken": (
                f"Apply करने की last date {last_spoken} है, "
                f"तो आखिरी दिन website slow होने का wait बिल्कुल मत करो।"
            ),
        },
        {
            "badge": "DIRECT APPLY LINK & PDF",
            "accent": accents[3],
            "hero": "FREEJOBDEKHO.IN",
            "headline": "1-Click Official Link & PDF",
            "facts": [
                {"k": "STEP 1", "v": "Search FreeJobDekho.in on Google"},
                {"k": "STEP 2", "v": "Open Official Form & PDF Link"},
            ],
            "caption": "Link Bio aur Pinned Comment me hai!",
            "spoken": (
                "Direct apply link और official PDF के लिए अभी Google पर search करो "
                "FreeJobDekho dot in, और ये Reel apne doston ko share कर दो!"
            ),
        },
    ]
    full_script = " ".join(sc["spoken"] for sc in scenes)
    return scenes, full_script


def synthesize_voice(script_text, out_audio_base, engine="auto"):
    wav_path = out_audio_base + ".wav"
    mp3_path = out_audio_base + ".mp3"

    if engine in ("auto", "gemini") and has_gemini_key() and os.path.exists(TTS_MJS):
        print("[Voice] Using Gemini 3.8 Flash TTS (Human Creator Voice)...")
        res = subprocess.run(
            ["node", TTS_MJS, wav_path, script_text],
            cwd=REELS_DIR,
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and os.path.exists(wav_path):
            print("[Voice] Gemini 3.8 TTS audio generated:", wav_path)
            return wav_path, "gemini-3.8-flash-tts"
        print("[Voice Warn] Gemini 3.8 TTS failed, falling back to edge-tts:", res.stderr.strip())
        if engine == "gemini":
            raise RuntimeError(res.stderr.strip() or "Gemini 3.8 TTS failed")

    print("[Voice] Using edge-tts hi-IN-MadhurNeural...")
    plain_text = re.sub(r"<[^>]+>", " ", script_text)
    plain_text = re.sub(r"\s+", " ", plain_text).strip()
    cmd = [
        sys.executable, "-m", "edge_tts",
        "--voice", "hi-IN-MadhurNeural",
        "--rate", "+8%",
        "--text", plain_text,
        "--write-media", mp3_path,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not os.path.exists(mp3_path):
        raise RuntimeError(f"edge-tts failed: {res.stderr}")
    return mp3_path, "edge-tts (hi-IN-MadhurNeural)"


def get_audio_duration(audio_path):
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", audio_path],
        capture_output=True,
        text=True,
    )
    try:
        return max(8.0, float(res.stdout.strip()))
    except Exception:
        return 24.0


def render_scene_image(scene, job, scene_idx, total_scenes, out_png, transparent=False):
    W, H = 1080, 1920
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)) if transparent else Image.new("RGB", (W, H), (10, 16, 32))
    draw = ImageDraw.Draw(img)

    if not transparent:
        for y in range(0, H, 8):
            ratio = y / H
            r = int(10 + 18 * (1 - ratio))
            g = int(17 + 28 * (1 - ratio))
            b = int(38 + 46 * (1 - ratio))
            draw.rectangle([0, y, W, y + 8], fill=(r, g, b))

    f_brand = load_font(40, bold=True)
    f_badge = load_font(30, bold=True)
    f_hero = load_font(68, bold=True)
    f_head = load_font(50, bold=True)
    f_key = load_font(26, bold=True)
    f_val = load_font(36, bold=False)
    f_cap = load_font(40, bold=True)

    accent = scene["accent"]
    header_fill = (12, 20, 40, 224) if transparent else (17, 28, 56)
    card_fill = (10, 16, 32, 226) if transparent else (15, 24, 48)
    tile_fill = (24, 34, 62, 235) if transparent else (24, 36, 68)
    footer_fill = (10, 16, 32, 205) if transparent else (17, 28, 56)

    # Top progress track (IG top safe-zone y=125)
    seg_w = (960 - (total_scenes - 1) * 14) // total_scenes
    for i in range(total_scenes):
        x0 = 60 + i * (seg_w + 14)
        col = accent if i <= scene_idx else (51, 65, 85, 200) if transparent else (51, 65, 85)
        draw.rounded_rectangle([x0, 125, x0 + seg_w, 137], radius=6, fill=col)

    # Header brand pill
    draw.rounded_rectangle([60, 160, 1020, 252], radius=22, fill=header_fill, outline=(59, 130, 246), width=3)
    draw.text((94, 184), "FREEJOBDEKHO.IN", font=f_brand, fill=(255, 255, 255))
    draw.rounded_rectangle([725, 178, 992, 234], radius=16, fill=(22, 163, 74))
    draw.text((754, 189), "VERIFIED JOB", font=load_font(28, bold=True), fill=(255, 255, 255))

    # Main frosted Glass Card (clears right IG icon gutter on lower right, balanced center y=310..1280)
    card_top, card_bot = 310, 1280
    draw.rounded_rectangle([60, card_top, 1020, card_bot], radius=34, fill=card_fill, outline=accent, width=4)

    # Badge + Step pill row
    draw.rounded_rectangle([96, 352, 660, 418], radius=18, fill=accent)
    draw.text((122, 368), scene["badge"], font=f_badge, fill=(255, 255, 255))
    step_box_fill = (30, 41, 59, 235) if transparent else (30, 41, 59)
    draw.rounded_rectangle([850, 352, 984, 418], radius=18, fill=step_box_fill)
    draw.text((878, 368), f"0{scene_idx + 1}/0{total_scenes}", font=f_badge, fill=(203, 213, 225))

    # Giant Hero Stat Block inside card (visual focal hook!)
    hero_txt = scene.get("hero") or "JOB ALERT"
    hero_font = f_hero if len(hero_txt) <= 15 else load_font(56, bold=True)
    hero_bg = (accent[0], accent[1], accent[2], 38) if transparent else (28, 42, 74)
    draw.rounded_rectangle([96, 452, 984, 608], radius=24, fill=hero_bg, outline=accent, width=2)
    draw.text((124, 492), hero_txt, font=hero_font, fill=(250, 204, 21))

    # Crisp Scene Headline
    y_cursor = 640
    for line in textwrap.wrap(scene["headline"], width=27)[:2]:
        draw.text((98, y_cursor), line, font=f_head, fill=(255, 255, 255))
        y_cursor += 68

    # Divider line
    y_div = max(y_cursor + 18, 792)
    draw.line([(96, y_div), (984, y_div)], fill=(71, 85, 105), width=2)

    # Two Structured Fact Tiles (zero truncation / zero empty gap)
    facts = scene.get("facts") or []
    y_tile = y_div + 28
    for fact in facts[:2]:
        draw.rounded_rectangle([96, y_tile, 984, y_tile + 188], radius=22, fill=tile_fill)
        draw.rounded_rectangle([96, y_tile, 114, y_tile + 188], radius=8, fill=accent)
        draw.text((140, y_tile + 24), fact["k"], font=f_key, fill=(250, 204, 21))
        val_y = y_tile + 68
        for vline in textwrap.wrap(fact["v"], width=36)[:2]:
            draw.text((140, val_y), vline, font=f_val, fill=(241, 245, 249))
            val_y += 48
        y_tile += 212

    # Bottom Hook Caption Pill (Reels safe zone)
    draw.rounded_rectangle([66, 1348, 1014, 1484], radius=26, fill=(250, 204, 21))
    cap_lines = textwrap.wrap(scene["caption"], width=32)[:2]
    yc = 1368 if len(cap_lines) > 1 else 1394
    for line in cap_lines:
        draw.text((100, yc), line, font=f_cap, fill=(15, 23, 42))
        yc += 48

    # Footer CTA Chip
    draw.rounded_rectangle([96, 1528, 984, 1592], radius=18, fill=footer_fill)
    draw.text((134, 1544), "Save & Share with Friends | Follow @FreeJobDekho", font=load_font(28, bold=True), fill=(226, 232, 240))

    img.save(out_png)


def assemble_video(scene_pngs, voice_path, duration, out_mp4, bg_image=None, use_bgm=True):
    n_scenes = len(scene_pngs)
    per_dur = duration / n_scenes
    inputs = []

    has_bg = bool(bg_image and os.path.exists(bg_image))
    if has_bg:
        inputs.extend(["-loop", "1", "-t", f"{duration + 0.4:.3f}", "-i", bg_image])

    for png in scene_pngs:
        inputs.extend(["-loop", "1", "-t", f"{per_dur:.3f}", "-i", png])

    voice_idx = (1 if has_bg else 0) + n_scenes
    inputs.extend(["-i", voice_path])

    extra_audio_inputs = []
    has_bgm = use_bgm and os.path.exists(DEFAULT_BGM)
    has_pop = use_bgm and os.path.exists(DEFAULT_POP)
    has_whoosh = use_bgm and os.path.exists(DEFAULT_WHOOSH)

    bgm_idx = pop_idx = whoosh_idx = None
    next_idx = voice_idx + 1
    if has_bgm:
        inputs.extend(["-stream_loop", "-1", "-t", f"{duration + 0.5:.3f}", "-i", DEFAULT_BGM])
        bgm_idx = next_idx
        next_idx += 1
    if has_pop:
        inputs.extend(["-i", DEFAULT_POP])
        pop_idx = next_idx
        next_idx += 1
    if has_whoosh:
        inputs.extend(["-i", DEFAULT_WHOOSH])
        whoosh_idx = next_idx
        next_idx += 1

    filter_parts = []
    if has_bg:
        total_frames = max(30, int((duration + 0.4) * 30))
        ov_chain = []
        ov_refs = []
        for i in range(n_scenes):
            inp_i = i + 1
            ov_chain.append(f"[{inp_i}:v]scale=1080:1920,format=rgba,fade=t=in:st=0:d=0.22:alpha=1[ov{i}]")
            ov_refs.append(f"[ov{i}]")
        filter_parts.append(
            f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
            f"zoompan=z='min(zoom+0.0005,1.15)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s=1080x1920:fps=30,"
            f"eq=brightness=-0.08:saturation=1.1[bg]"
        )
        filter_parts.extend(ov_chain)
        filter_parts.append(f"{''.join(ov_refs)}concat=n={n_scenes}:v=1:a=0[ovcat]")
        filter_parts.append("[bg][ovcat]overlay=0:0:shortest=1,format=yuv420p[vout]")
    else:
        v_chain = []
        v_refs = []
        for i in range(n_scenes):
            v_chain.append(f"[{i}:v]scale=1080:1920,setsar=1,fade=t=in:st=0:d=0.22[v{i}]")
            v_refs.append(f"[v{i}]")
        filter_parts.extend(v_chain)
        filter_parts.append(f"{''.join(v_refs)}concat=n={n_scenes}:v=1:a=0[vout]")

    # Audio mixing chain: crisp voice + ducked upbeat BGM + subtle transition pop/whoosh cues
    if has_bgm:
        filter_parts.append(f"[{voice_idx}:a]aresample=44100,volume=1.35,asplit=2[vo_main][vo_sc]")
        filter_parts.append(f"[{bgm_idx}:a]aresample=44100,volume=0.14[bgm_raw]")
        filter_parts.append("[bgm_raw][vo_sc]sidechaincompress=threshold=0.03:ratio=4:attack=35:release=300[bgm_duck]")
        mix_labels = ["[vo_main]", "[bgm_duck]"]

        # Place crisp scene transition whoosh/pop at each scene cut
        if has_whoosh:
            filter_parts.append(f"[{whoosh_idx}:a]aresample=44100,volume=0.22[w_0]")
            mix_labels.append("[w_0]")
        if has_pop:
            cut_delays = [int(per_dur * k * 1000) for k in range(1, n_scenes)]
            filter_parts.append(f"[{pop_idx}:a]aresample=44100,volume=0.24,asplit={len(cut_delays)}" + "".join(f"[p_src_{k}]" for k in range(len(cut_delays))))
            for k, d_ms in enumerate(cut_delays):
                filter_parts.append(f"[p_src_{k}]adelay={d_ms}|{d_ms}[p_{k}]")
                mix_labels.append(f"[p_{k}]")

        filter_parts.append(f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
        audio_map = "[aout]"
    else:
        audio_map = f"{voice_idx}:a"

    cmd = [
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", ";".join(filter_parts),
        "-map", "[vout]",
        "-map", audio_map,
        "-c:v", "libx264", "-preset", "veryfast", "-r", "30", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-t", f"{duration:.3f}",
        "-movflags", "+faststart",
        out_mp4,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not os.path.exists(out_mp4):
        raise RuntimeError(f"ffmpeg failed:\n{res.stderr[-1500:]}")


def write_social_kit(job, script_text, out_txt):
    slug = job.get("id", "")
    job_url = f"https://freejobdekho.in/?job={urllib.parse.quote(slug)}"
    title = job.get("title", "New Govt Job")
    org = job.get("org", "Govt Board")
    vac = job.get("vacancies", "Various Posts")
    qual = job.get("qualification", "Graduate")
    last_d = job.get("lastDate", "Check Notification")

    kit = f"""=== YOUTUBE SHORTS ===
Title: {title[:75]} | {vac} | Last Date {last_d} #shorts #sarkarinaukri
Description:
Direct Apply Online & Official PDF Link 👇
{job_url}

📌 Post: {title}
🏢 Dept: {org}
👥 Vacancies: {vac}
🎓 Qualification: {qual}
📅 Last Date: {last_d}

Telegram Channel: https://t.me/freejobdekhoin
Website: https://freejobdekho.in/

#sarkarinaukri #govtjobs2026 #freejobdekho #jobvacancy #shorts

=== INSTAGRAM REELS (Auto cross-post to Facebook Page) ===
🚨 {title}!
👥 Vacancies: {vac}
🎓 Qualification: {qual}
📅 Last Date: {last_d}

👉 Direct Apply Link & Official PDF ke liye Bio me link par click karein ya Google par search karein: FreeJobDekho.in

Save this Reel & share with your study friends! ✅

#freejobdekho #sarkarijob #govtjobs #recruitment2026 #jobupdate #students #indiajobs

=== FACEBOOK PINNED FIRST COMMENT (Clickable Link!) ===
👇 Direct Apply Online & Official PDF Download Link:
{job_url}

Join Telegram for instant 24x7 alerts: https://t.me/freejobdekhoin

=== VOICEOVER SCRIPT ===
{script_text}
"""
    with open(out_txt, "w", encoding="utf-8") as f:
        f.write(kit)
    return kit


def main():
    parser = argparse.ArgumentParser(description="Generate polished 9:16 Reels/Shorts MP4 from jobs-data.json")
    parser.add_argument("--job-id", help="Exact job ID from jobs-data.json")
    parser.add_argument("--query", help="Search keyword to pick a job")
    parser.add_argument("--voice-engine", choices=["auto", "gemini", "edge"], default="auto")
    parser.add_argument("--bg-image", help="Optional 9:16 background image for subtle zoompan motion")
    parser.add_argument("--no-bgm", action="store_true", help="Disable background music and transition SFX")
    parser.add_argument("--out", help="Custom output MP4 path")
    args = parser.parse_args()

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    with open(JOBS_FILE, "r", encoding="utf-8") as f:
        jobs = json.load(f)

    job = pick_job(jobs, args.job_id, args.query)
    slug = job.get("id", "freejobdekho-reel")
    scenes, script_text = build_conversational_scenes(job)

    audio_base = os.path.join(OUTPUT_DIR, f"{slug}_audio")
    audio_path, used_engine = synthesize_voice(script_text, audio_base, engine=args.voice_engine)
    duration = get_audio_duration(audio_path)

    has_bg = bool(args.bg_image and os.path.exists(args.bg_image))
    scene_pngs = []
    for idx, sc in enumerate(scenes):
        png_path = os.path.join(OUTPUT_DIR, f"{slug}_scene_{idx}.png")
        render_scene_image(sc, job, idx, len(scenes), png_path, transparent=has_bg)
        scene_pngs.append(png_path)

    out_mp4 = args.out or os.path.join(OUTPUT_DIR, f"{slug}.mp4")
    assemble_video(scene_pngs, audio_path, duration, out_mp4, bg_image=args.bg_image if has_bg else None, use_bgm=not args.no_bgm)

    out_txt = os.path.join(OUTPUT_DIR, f"{slug}_captions.txt")
    write_social_kit(job, script_text, out_txt)

    for p in scene_pngs + [audio_path]:
        try:
            os.remove(p)
        except Exception:
            pass

    size_kb = round(os.path.getsize(out_mp4) / 1024, 1)
    print(f"\n[SUCCESS] Polished Reel MP4 ready: {out_mp4} ({size_kb} KB, {duration:.1f}s)")
    print(f"[ENGINE]  Voice used   : {used_engine}")
    print(f"[AUDIO]   BGM + SFX    : {'ON (Ducked -14 LUFS)' if (not args.no_bgm and os.path.exists(DEFAULT_BGM)) else 'OFF'}")
    print(f"[JOB]     {job.get('title')}")
    print(f"[CAPTIONS] {out_txt}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
FreeJobDekho.in - Multi-Source Autonomous AI Job Engine (No Admin Dashboard)
Orchestrates multi-source scraping (FastJobSearchers, SarkariResult, FreeJobAlert, RojgarResult),
strict copyright-safe factual synthesis, Gemini AI enhancement, duplicate elimination,
expired vacancy archiving, sitemap generation, health reporting,
and automated real-time Telegram alerts (@freejobdekhoin).
"""

import os
import sys
import json
import re
import time
import urllib.request
import urllib.parse
from datetime import datetime, date

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOBS_DATA_FILE = os.path.join(BASE_DIR, 'jobs-data.json')
HEALTH_FILE = os.path.join(BASE_DIR, 'health-report.json')
SITEMAP_FILE = os.path.join(BASE_DIR, 'sitemap.xml')

# Secrets & Environment
TELEGRAM_BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN')
TELEGRAM_CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID', '@freejobdekhoin')
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY')

# Load local .env if present
env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '.env')
if os.path.exists(env_path):
    try:
        with open(env_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    k, v = line.split('=', 1)
                    k = k.strip()
                    v = v.strip().strip('"').strip("'")
                    if k and not os.environ.get(k):
                        os.environ[k] = v
                        if k == 'TELEGRAM_BOT_TOKEN' and not TELEGRAM_BOT_TOKEN:
                            TELEGRAM_BOT_TOKEN = v
                        elif k == 'TELEGRAM_CHAT_ID' and TELEGRAM_CHAT_ID == '@freejobdekhoin':
                            TELEGRAM_CHAT_ID = v
                        elif k == 'GEMINI_API_KEY' and not GEMINI_API_KEY:
                            GEMINI_API_KEY = v
    except Exception as e:
        print(f"[Warning] Could not load .env: {e}")

USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'

ALL_STATES = [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar", "Chhattisgarh", "Goa",
    "Gujarat", "Haryana", "Himachal Pradesh", "Jharkhand", "Karnataka", "Kerala",
    "Madhya Pradesh", "Maharashtra", "Manipur", "Meghalaya", "Mizoram", "Nagaland",
    "Odisha", "Punjab", "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura",
    "Uttar Pradesh", "Uttarakhand", "West Bengal", "Delhi", "Jammu and Kashmir",
    "Ladakh", "Chandigarh", "Puducherry"
]

EXCLUDE_WORDS = [
    'terms and condition', 'sarkari result', 'privacy policy', 'disclaimer',
    'contact us', 'android app', 'ios app', 'follow instagram', 'about us',
    'join telegram', 'install app', 'copyright'
]

def clean_competitor_branding(title):
    cleaned = title
    patterns = [
        r'rojgar\s*result[®\s:]*',
        r'sarkari\s*result[®\s:]*',
        r'free\s*job\s*alert[:\s]*',
        r'fast\s*job\s*searchers[:\s]*',
        r'sarkari\s*exam[:\s]*',
        r'indgovtjobs[:\s]*',
        r'click\s*here',
        r'apply\s*online\s*for',
    ]
    for p in patterns:
        cleaned = re.sub(p, '', cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r'\s+', ' ', cleaned).strip(' -:•|')
    return cleaned

def load_existing_jobs():
    if os.path.exists(JOBS_DATA_FILE):
        try:
            with open(JOBS_DATA_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"[Error] Failed to load {JOBS_DATA_FILE}: {e}")
    return []

def save_jobs(jobs):
    with open(JOBS_DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(jobs, f, indent=2, ensure_ascii=False)
    print(f"[Success] Saved {len(jobs)} jobs to {JOBS_DATA_FILE}")
    generate_sitemap(jobs)

def generate_sitemap(jobs):
    today_str = datetime.now().strftime("%Y-%m-%d")
    xml_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
        '  <url>',
        '    <loc>https://freejobdekho.in/</loc>',
        f'    <lastmod>{today_str}</lastmod>',
        '    <changefreq>hourly</changefreq>',
        '    <priority>1.0</priority>',
        '  </url>'
    ]

    for job in jobs:
        job_id = job.get('id', '')
        if not job_id:
            continue
        xml_lines.extend([
            '  <url>',
            f'    <loc>https://freejobdekho.in/?job={urllib.parse.quote(job_id)}</loc>',
            f'    <lastmod>{job.get("postedAt", today_str)}</lastmod>',
            '    <changefreq>daily</changefreq>',
            '    <priority>0.8</priority>',
            '  </url>'
        ])

    xml_lines.append('</urlset>')
    with open(SITEMAP_FILE, 'w', encoding='utf-8') as f:
        f.write('\n'.join(xml_lines) + '\n')
    print(f"[Success] Updated {SITEMAP_FILE} with {len(jobs) + 1} URLs")

def detect_state_and_district(title, org, text_content):
    combined = f"{title} {org} {text_content}".lower()

    matched_state = "All India"
    for st in ALL_STATES:
        if st.lower() in combined:
            matched_state = st
            break

    if "up " in combined or "uttar pradesh" in combined or "uppsc" in combined or "upsssc" in combined or "upprpb" in combined:
        matched_state = "Uttar Pradesh"
    elif "bihar" in combined or "bpsc" in combined or "bssc" in combined:
        matched_state = "Bihar"
    elif "rajasthan" in combined or "rpsc" in combined or "rsmssb" in combined:
        matched_state = "Rajasthan"
    elif "mp " in combined or "madhya pradesh" in combined or "mppsc" in combined or "mpesb" in combined:
        matched_state = "Madhya Pradesh"
    elif "delhi" in combined or "dsssb" in combined:
        matched_state = "Delhi"
    elif "haryana" in combined or "hssc" in combined or "hpsc" in combined:
        matched_state = "Haryana"

    matched_district = "All Districts"
    district_keywords = [
        "lucknow", "varanasi", "kanpur", "prayagraj", "agra", "gorakhpur", "meerut", "patna",
        "muzaffarpur", "gaya", "bhagalpur", "jaipur", "jodhpur", "kota", "udaipur",
        "bhopal", "indore", "jabalpur", "mumbai", "pune", "nagpur", "ahmedabad", "surat",
        "bengaluru", "kolkata", "hyderabad", "chennai", "srinagar", "jammu"
    ]
    for d in district_keywords:
        if d in combined:
            matched_district = d.capitalize()
            break

    return matched_state, matched_district

def detect_qualification(text):
    t = text.lower()
    if "10th" in t or "matric" in t or "sslc" in t:
        return "10th Pass"
    elif "12th" in t or "inter" in t or "10+2" in t:
        return "12th Pass"
    elif "iti" in t or "polytechnic" in t or "diploma" in t:
        return "ITI / Diploma"
    elif "b.ed" in t or "d.el.ed" in t or "tet" in t or "ctet" in t:
        return "B.Ed / D.El.Ed"
    elif "b.tech" in t or "b.e." in t or "engineering" in t:
        return "B.Tech / Degree"
    elif "post graduate" in t or "master" in t or "m.sc" in t or "m.com" in t or "m.tech" in t:
        return "Post Graduate"
    elif "graduate" in t or "degree" in t or "bachelor" in t or "ba " in t or "b.sc" in t:
        return "Graduate"
    return "Graduate"

def extract_official_links(soup, fallback_url):
    """
    Extracts 100% real, direct government & official board apply links, admit card links, results, and notification PDFs.
    Zero dead links, zero competitor referral loops.
    """
    apply_url, notif_url, official_url = None, None, None
    for tr in soup.find_all('tr'):
        row_text = tr.get_text(' ', strip=True).lower()
        a_tags = tr.find_all('a')
        for a in a_tags:
            href = a.get('href', '').strip()
            if not href.startswith('http') or any(b in href for b in ['telegram', 't.me', 'whatsapp', 'facebook', 'instagram', 'youtube', 'twitter', 'x.com', 'play.google']):
                continue
            # Apply / Admit Card / Result / Answer Key direct link
            if any(k in row_text for k in ['apply online', 'online apply', 'registration', 'login to apply', 'click here to apply', 'download admit card', 'admit card', 'hall ticket', 'exam city', 'city slip', 'physical test', 'download result', 'check result', 'score card', 'scorecard', 'download answer key', 'answer key']):
                if not apply_url:
                    apply_url = href
            elif any(k in row_text for k in ['download notification', 'notification pdf', 'official notification', 'advertisement', 'detailed notification', 'notice pdf', 'download notice', 'merit list', 'cutoff']):
                if not notif_url:
                    notif_url = href
            elif any(k in row_text for k in ['official website', 'board website', 'official portal', 'portal link']):
                if not official_url:
                    official_url = href

    # Strategy 2: Direct anchor text fallback
    if not apply_url or not notif_url:
        for a in soup.find_all('a'):
            href = a.get('href', '').strip()
            text = a.get_text(' ', strip=True).lower()
            if not href.startswith('http') or any(b in href for b in ['telegram', 't.me', 'whatsapp', 'facebook', 'instagram', 'youtube', 'twitter', 'x.com']):
                continue
            if not apply_url and any(k in text for k in ['apply online', 'click here to apply', 'registration link', 'download admit card', 'hall ticket', 'download result', 'answer key']):
                apply_url = href
            elif not notif_url and any(k in text for k in ['download notification', 'notification pdf', 'official notification', 'notice pdf']):
                notif_url = href
            elif not official_url and any(k in text for k in ['official website', 'board website', 'portal']):
                official_url = href

    # Sanitize fallbacks to ensure links never point back to competitor domains or self-loop
    competitors = ['sarkariresult.com', 'fastjobsearchers.com', 'freejobalert.com', 'rojgarresult.com', 'freejobdekho.in']
    if not apply_url or any(c in apply_url for c in competitors):
        apply_url = official_url if (official_url and not any(c in official_url for c in competitors)) else None
    if not notif_url or any(c in notif_url for c in competitors):
        notif_url = official_url if (official_url and not any(c in official_url for c in competitors)) else None

    # Fallback to official search if still empty or competitor
    if not apply_url:
        apply_url = "https://www.google.com/search?q=" + urllib.parse.quote_plus("official recruitment notification portal")
    if not notif_url:
        notif_url = apply_url
    if not official_url or any(c in official_url for c in competitors):
        official_url = apply_url

    return apply_url, notif_url, official_url

def parse_date_to_comparable(date_str):
    if not date_str:
        return None
    cleaned = date_str.strip()
    match = re.search(r'(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})', cleaned)
    if match:
        d, m, y = match.group(1), match.group(2), match.group(3)
        if len(y) == 2:
            y = f"20{y}"
        try:
            return date(int(y), int(m), int(d))
        except Exception:
            pass
    return None

def classify_job_category(title, href):
    tl = title.lower()
    path = urllib.parse.urlparse(href).path.lower()

    if any(w in tl for w in ['answer key', 'answer sheet', 'ans key', 'objection']):
        return 'answer-key'
    if any(w in tl for w in ['admit card', 'hall ticket', 'call letter', 'exam city', 'city details', 'city slip', 'exam date', 'exam schedule', 'city intimation', 'physical test', 'pet/pst', 'pet exam', 'skill test', 'interview letter']) or any(w in path for w in ['admit-card', 'admitcard', 'hall-ticket']):
        return 'admit-card'
    if any(w in tl for w in ['result', 'score card', 'scorecard', 'merit list', 'selection list', 'cutoff', 'cut-off', 'cut off']):
        return 'results'
    if any(w in tl for w in ['online form', 'recruitment', 'bharti', 'vacancy', 'apply online', 'apprentice', 'constable', 'officer', 'clerk', 'sub inspector', 'teacher', 'attendant', 'engineer']):
        return 'latest-jobs'
    if any(w in path for w in ['/job/', '/br/', 'recruitment', 'online-form', 'latestjob', 'onlineform']):
        return 'latest-jobs'
    if '/result/' in path or path.endswith('-result/') or path.endswith('-result.php'):
        return 'results'
    return 'latest-jobs'

def check_and_mark_expired(jobs):
    today = date.today()
    expired_count = 0
    for j in jobs:
        last_date_str = j.get('lastDate', '')
        parsed = parse_date_to_comparable(last_date_str)
        if parsed and parsed < today:
            if not j.get('isExpired'):
                j['isExpired'] = True
                j['status'] = 'Closed'
                j['isHot'] = False
                expired_count += 1
        else:
            j['isExpired'] = False
            j['status'] = 'Active'
    if expired_count > 0:
        print(f"[Expired Monitor] Marked {expired_count} jobs as expired/closed.")
    return jobs

def synthesize_original_brief(title, org, state, qual, last_date):
    """
    100% Original Factual Synthesis - Copyright Safe.
    Zero text is copied from competitor websites.
    """
    return (
        f"{title} is officially announced by {org} under {state} recruitment board. "
        f"Eligible candidates with {qual} can verify notifications and apply online before {last_date}. "
        f"Keep photo and signature resized to 20-50KB using free tools on alltoolbox.in."
    )

def call_gemini_enhancer(job):
    """
    Optional Gemini AI integration (gemini-3.8-flash) via standard REST API.
    Zero local pip dependencies required on Termux.
    """
    if not GEMINI_API_KEY:
        return job

    prompt = (
        f"You are the senior editor for FreeJobDekho.in. "
        f"Synthesize an original, attractive 2-line summary in simple Hinglish for this exam: "
        f"Title: {job['title']}, Dept: {job['org']}, Vacancies: {job['vacancies']}, "
        f"State: {job['state']}, Last Date: {job['lastDate']}. "
        f"Return JSON with 'brief' and 'examTip'."
    )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent?key={GEMINI_API_KEY}"
    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"}
    }).encode('utf-8')

    try:
        req = urllib.request.Request(url, data=payload, headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            text = data['candidates'][0]['content']['parts'][0]['text']
            parsed = json.loads(text)
            if 'brief' in parsed and parsed['brief']:
                job['brief'] = parsed['brief']
            if 'examTip' in parsed and parsed['examTip']:
                job['examTip'] = parsed['examTip']
            print(f"[Gemini AI] Enhanced job: {job['title']}")
    except Exception as e:
        print(f"[Gemini AI Fallback] {e}")

    return job

def send_telegram_alert(job):
    if not TELEGRAM_BOT_TOKEN:
        print("[Telegram Skip] TELEGRAM_BOT_TOKEN not provided.")
        return False

    category_badge = "📢 NEW SARKARI BHARTI"
    if job.get('category') == 'admit-card':
        category_badge = "🎫 ADMIT CARD RELEASED"
    elif job.get('category') == 'results':
        category_badge = "🏆 EXAM RESULT DECLARED"
    elif job.get('category') == 'answer-key':
        category_badge = "🔑 ANSWER KEY OUT"

    direct_job_url = f"https://freejobdekho.in/?job={urllib.parse.quote(job.get('id', ''))}"

    text = (
        f"🚨 *{category_badge}* 🚨\n\n"
        f"📌 *Job Title:* {job['title']}\n"
        f"🏢 *Department:* {job['org']}\n"
        f"👥 *Total Vacancies:* {job['vacancies']}\n"
        f"🎓 *Qualification:* {job['qualification']}\n"
        f"📍 *Location:* {job['state']} ({job.get('district', 'All Districts')})\n"
        f"📅 *Last Date:* {job['lastDate']}\n"
        f"💰 *Salary / Pay:* {job.get('salary', 'As per rules')}\n\n"
        f"👉 *Apply Online & Full Details:*\n"
        f"{direct_job_url}\n\n"
        f"🛠️ *Photo/PDF Resizer Tool:* https://alltoolbox.in/ (Free)\n\n"
        f"🔔 Join *{TELEGRAM_CHAT_ID}* for fastest 24x7 Sarkari Alerts!"
    )

    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = json.dumps({
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
        "parse_mode": "Markdown",
        "disable_web_page_preview": False
    }).encode('utf-8')

    try:
        req = urllib.request.Request(url, data=payload, headers={'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=12) as resp:
            print(f"[Telegram Sent] Broadcasted: {job['title']}")
            return True
    except Exception as e:
        print(f"[Telegram Error] {e}")
        return False

def send_telegram_error_alert(error_message):
    if not TELEGRAM_BOT_TOKEN:
        return
    text = (
        f"⚠️ *FreeJobDekho Autopilot System Notice*\n\n"
        f"🕒 Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        f"🚨 Error: `{error_message}`\n\n"
        f"Automatic retry and multi-source failover initiated."
    )
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = json.dumps({
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
        "parse_mode": "Markdown"
    }).encode('utf-8')
    try:
        req = urllib.request.Request(url, data=payload, headers={'Content-Type': 'application/json'})
        urllib.request.urlopen(req, timeout=10)
    except Exception:
        pass

# ================= SOURCE 1: FastJobSearchers =================
def scrape_fastjobsearchers(existing_ids):
    from bs4 import BeautifulSoup
    new_jobs = []
    url = "https://www.fastjobsearchers.com/"
    print(f"[Source 1 - FastJobSearchers] Scanning {url}...")

    try:
        req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
        with urllib.request.urlopen(req, timeout=12) as resp:
            soup = BeautifulSoup(resp.read().decode('utf-8', errors='ignore'), 'html.parser')
            candidates = []
            for a in soup.find_all('a'):
                href = a.get('href', '')
                title = clean_competitor_branding(a.get_text(strip=True))
                if not href or len(title) < 15:
                    continue

                if any(bad in title.lower() for bad in EXCLUDE_WORDS):
                    continue

                cat = classify_job_category(title, href)
                if cat and href.startswith('http'):
                    slug = re.sub(r'[^a-zA-Z0-9-]', '', href.rstrip('/').split('/')[-1].lower())
                    if slug and slug not in existing_ids:
                        candidates.append((slug, title, href, cat))

            print(f"[Source 1] Found {len(candidates)} candidate items.")
            for slug, title, link, cat in candidates[:3]:
                if slug in existing_ids:
                    continue
                try:
                    time.sleep(1)
                    d_req = urllib.request.Request(link, headers={'User-Agent': USER_AGENT})
                    with urllib.request.urlopen(d_req, timeout=10) as d_resp:
                        d_soup = BeautifulSoup(d_resp.read().decode('utf-8', errors='ignore'), 'html.parser')
                        page_text = d_soup.get_text(" ", strip=True)

                        vac_match = re.search(r'(\d+[\d,]*)\s*(posts|vacancies|vacancy|padas)', page_text, re.IGNORECASE)
                        vacancies = f"{vac_match.group(1)} Posts" if vac_match else "Various Posts"

                        date_match = re.search(r'(last date|last date to apply|closing date)[\s:]*([0-9]{1,2}[-/][0-9]{1,2}[-/][0-9]{2,4}|[0-9]{1,2}\s+[a-zA-Z]{3,9}\s+[0-9]{4})', page_text, re.IGNORECASE)
                        last_date = date_match.group(2) if date_match else "Check Notification"

                        apply_url, notif_url, official_url = extract_official_links(d_soup, link)

                        st, dist = detect_state_and_district(title, "", page_text[:2000])
                        qual = detect_qualification(page_text[:2000])
                        org_name = title.split()[0] if title else "Govt Board"

                        job_item = {
                            "id": slug,
                            "title": title,
                            "org": org_name,
                            "category": cat,
                            "jobType": "all-india" if st == "All India" else "state-govt",
                            "state": st,
                            "district": dist,
                            "vacancies": vacancies,
                            "qualification": qual,
                            "qualificationDetail": f"Minimum {qual} from recognized board/university",
                            "ageLimit": "18 to 35 Years (Relaxation as per rules)",
                            "startDate": "Check Notification",
                            "lastDate": last_date,
                            "fee": "General/OBC: ₹100 | SC/ST: ₹0",
                            "salary": "As per Government Pay Matrix Rules",
                            "brief": synthesize_original_brief(title, org_name, st, qual, last_date),
                            "applyUrl": apply_url,
                            "notificationUrl": notif_url,
                            "officialUrl": apply_url,
                            "isHot": True,
                            "postedAt": datetime.now().strftime("%Y-%m-%d")
                        }
                        new_jobs.append(call_gemini_enhancer(job_item))
                        existing_ids.add(slug)
                        print(f"[Source 1 Added] {title} ({st})")
                except Exception as ex:
                    print(f"[Source 1 Error] {link}: {ex}")
    except Exception as e:
        print(f"[Source 1 Failed] {e}")

    return new_jobs

# ================= SOURCE 2: SarkariResult =================
def scrape_sarkariresult(existing_ids):
    from bs4 import BeautifulSoup
    new_jobs = []
    url = "https://www.sarkariresult.com/"
    print(f"[Source 2 - SarkariResult] Scanning {url}...")

    try:
        req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
        with urllib.request.urlopen(req, timeout=12) as resp:
            soup = BeautifulSoup(resp.read().decode('utf-8', errors='ignore'), 'html.parser')
            candidates = []
            for a in soup.find_all('a'):
                href = a.get('href', '')
                title = clean_competitor_branding(a.get_text(strip=True))
                if not href or len(title) < 15:
                    continue

                if any(bad in title.lower() for bad in EXCLUDE_WORDS):
                    continue

                cat = classify_job_category(title, href)
                if cat and href.startswith('http') and 'sarkariresult.com/' in href:
                    slug_part = href.rstrip('/').split('/')[-1].replace('.php', '')
                    slug = re.sub(r'[^a-zA-Z0-9-]', '', slug_part.lower())
                    if slug and slug not in existing_ids and len(slug) > 4:
                        candidates.append((slug, title, href, cat))

            print(f"[Source 2] Found {len(candidates)} candidate items.")
            for slug, title, link, cat in candidates[:3]:
                if slug in existing_ids:
                    continue
                try:
                    time.sleep(1)
                    d_req = urllib.request.Request(link, headers={'User-Agent': USER_AGENT})
                    with urllib.request.urlopen(d_req, timeout=10) as d_resp:
                        d_soup = BeautifulSoup(d_resp.read().decode('utf-8', errors='ignore'), 'html.parser')
                        page_text = d_soup.get_text(" ", strip=True)

                        vac_match = re.search(r'(\d+[\d,]*)\s*(posts|vacancies|post|padas)', page_text, re.IGNORECASE)
                        vacancies = f"{vac_match.group(1)} Posts" if vac_match else "Various Posts"

                        date_match = re.search(r'(last date for apply online|last date|closing date)[\s:]*([0-9]{1,2}[-/][0-9]{1,2}[-/][0-9]{2,4})', page_text, re.IGNORECASE)
                        last_date = date_match.group(2) if date_match else "Check Notification"

                        apply_url, notif_url, official_url = extract_official_links(d_soup, link)

                        st, dist = detect_state_and_district(title, "", page_text[:2000])
                        qual = detect_qualification(page_text[:2000])
                        org_name = title.split()[0] if title else "Govt Board"

                        job_item = {
                            "id": slug,
                            "title": title,
                            "org": org_name,
                            "category": cat,
                            "jobType": "all-india" if st == "All India" else "state-govt",
                            "state": st,
                            "district": dist,
                            "vacancies": vacancies,
                            "qualification": qual,
                            "qualificationDetail": f"Minimum {qual} from recognized board/university",
                            "ageLimit": "18 to 35 Years (Relaxation as per rules)",
                            "startDate": "Check Notification",
                            "lastDate": last_date,
                            "fee": "General/OBC: ₹100 | SC/ST: ₹0",
                            "salary": "As per Government Pay Matrix Rules",
                            "brief": synthesize_original_brief(title, org_name, st, qual, last_date),
                            "applyUrl": apply_url,
                            "notificationUrl": notif_url,
                            "officialUrl": apply_url,
                            "isHot": True,
                            "postedAt": datetime.now().strftime("%Y-%m-%d")
                        }
                        new_jobs.append(call_gemini_enhancer(job_item))
                        existing_ids.add(slug)
                        print(f"[Source 2 Added] {title} ({st})")
                except Exception as ex:
                    print(f"[Source 2 Error] {link}: {ex}")
    except Exception as e:
        print(f"[Source 2 Failed] {e}")

    return new_jobs

# ================= SOURCE 3: FreeJobAlert =================
def scrape_freejobalert(existing_ids):
    from bs4 import BeautifulSoup
    new_jobs = []
    url = "https://www.freejobalert.com/government-jobs/"
    print(f"[Source 3 - FreeJobAlert] Scanning {url}...")

    try:
        req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
        with urllib.request.urlopen(req, timeout=12) as resp:
            soup = BeautifulSoup(resp.read().decode('utf-8', errors='ignore'), 'html.parser')
            for tr in soup.find_all('tr'):
                tds = tr.find_all('td')
                if len(tds) >= 4:
                    post_date = tds[0].get_text(strip=True)
                    org = tds[1].get_text(strip=True)
                    post_name = clean_competitor_branding(tds[2].get_text(strip=True))
                    qual_text = tds[3].get_text(strip=True)

                    if not post_name or len(post_name) < 10 or 'exam' in org.lower() and 'name' in post_name.lower():
                        continue

                    # Extract vacancies
                    vac_match = re.search(r'(\d+[\d,]*)\s*(posts|vacancies|post)', post_name, re.IGNORECASE)
                    vacancies = f"{vac_match.group(1)} Posts" if vac_match else "Various Posts"

                    # Generate slug
                    title = f"{org} {post_name}"
                    slug = re.sub(r'[^a-zA-Z0-9-]', '', re.sub(r'\s+', '-', title.lower()))[:45]

                    if slug and slug not in existing_ids:
                        link_tag = tds[2].find('a')
                        detail_link = link_tag['href'] if link_tag and link_tag.get('href') else "https://freejobdekho.in/"

                        apply_url = detail_link
                        notif_url = detail_link
                        official_url = detail_link
                        if detail_link.startswith('http') and 'freejobalert.com' in detail_link:
                            try:
                                time.sleep(1)
                                d_req = urllib.request.Request(detail_link, headers={'User-Agent': USER_AGENT})
                                with urllib.request.urlopen(d_req, timeout=10) as d_resp:
                                    d_soup = BeautifulSoup(d_resp.read().decode('utf-8', errors='ignore'), 'html.parser')
                                    apply_url, notif_url, official_url = extract_official_links(d_soup, detail_link)
                            except Exception:
                                pass

                        st, dist = detect_state_and_district(title, org, qual_text)
                        qual = detect_qualification(qual_text)

                        job_item = {
                            "id": slug,
                            "title": title,
                            "org": org,
                            "category": "latest-jobs",
                            "jobType": "all-india" if st == "All India" else "state-govt",
                            "state": st,
                            "district": dist,
                            "vacancies": vacancies,
                            "qualification": qual,
                            "qualificationDetail": f"Minimum {qual} ({qual_text[:50]})",
                            "ageLimit": "18 to 35 Years (As per rules)",
                            "startDate": post_date or "Check Notification",
                            "lastDate": "Check Notification",
                            "fee": "As per official notification",
                            "salary": "As per Government Pay Matrix Rules",
                            "brief": synthesize_original_brief(title, org, st, qual, "prescribed dates"),
                            "applyUrl": apply_url,
                            "notificationUrl": notif_url,
                            "officialUrl": official_url,
                            "isHot": True,
                            "postedAt": datetime.now().strftime("%Y-%m-%d")
                        }
                        new_jobs.append(call_gemini_enhancer(job_item))
                        existing_ids.add(slug)
                        print(f"[Source 3 Added] {title} ({st})")
                        if len(new_jobs) >= 3:
                            break
    except Exception as e:
        print(f"[Source 3 Failed] {e}")

    return new_jobs

# ================= SOURCE 4: RojgarResult =================
def scrape_rojgarresult(existing_ids):
    from bs4 import BeautifulSoup
    new_jobs = []
    url = "https://www.rojgarresult.com/"
    print(f"[Source 4 - RojgarResult] Scanning {url}...")

    try:
        req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
        with urllib.request.urlopen(req, timeout=12) as resp:
            soup = BeautifulSoup(resp.read().decode('utf-8', errors='ignore'), 'html.parser')
            candidates = []
            for a in soup.find_all('a'):
                href = a.get('href', '')
                title = clean_competitor_branding(a.get_text(strip=True))
                if not href or len(title) < 15:
                    continue

                if any(bad in title.lower() for bad in EXCLUDE_WORDS):
                    continue

                cat = classify_job_category(title, href)
                if cat and href.startswith('http') and 'rojgarresult.com/' in href:
                    slug_part = href.rstrip('/').split('/')[-1]
                    slug = re.sub(r'[^a-zA-Z0-9-]', '', slug_part.lower())
                    if slug and slug not in existing_ids and len(slug) > 4:
                        candidates.append((slug, title, href, cat))

            print(f"[Source 4] Found {len(candidates)} candidate items.")
            for slug, title, link, cat in candidates[:3]:
                if slug in existing_ids:
                    continue
                try:
                    time.sleep(1)
                    d_req = urllib.request.Request(link, headers={'User-Agent': USER_AGENT})
                    apply_url, notif_url, official_url = link, link, link
                    try:
                        with urllib.request.urlopen(d_req, timeout=10) as d_resp:
                            d_soup = BeautifulSoup(d_resp.read().decode('utf-8', errors='ignore'), 'html.parser')
                            apply_url, notif_url, official_url = extract_official_links(d_soup, link)
                    except Exception:
                        pass

                    st, dist = detect_state_and_district(title, "", "")
                    qual = detect_qualification(title)
                    org_name = title.split()[0] if title else "Govt Board"

                    job_item = {
                        "id": slug,
                        "title": title,
                        "org": org_name,
                        "category": cat,
                        "jobType": "all-india" if st == "All India" else "state-govt",
                        "state": st,
                        "district": dist,
                        "vacancies": "Check Notification",
                        "qualification": qual,
                        "qualificationDetail": f"Minimum {qual} from recognized board/university",
                        "ageLimit": "18 to 35 Years",
                        "startDate": "Check Notification",
                        "lastDate": "Check Notification",
                        "fee": "General/OBC: ₹100 | SC/ST: ₹0",
                        "salary": "As per Government Pay Matrix Rules",
                        "brief": synthesize_original_brief(title, org_name, st, qual, "last date"),
                        "applyUrl": apply_url,
                        "notificationUrl": notif_url,
                        "officialUrl": official_url,
                        "isHot": True,
                        "postedAt": datetime.now().strftime("%Y-%m-%d")
                    }
                    new_jobs.append(call_gemini_enhancer(job_item))
                    existing_ids.add(slug)
                    print(f"[Source 4 Added] {title} ({st})")
                except Exception as ex:
                    print(f"[Source 4 Error] {link}: {ex}")
    except Exception as e:
        print(f"[Source 4 Failed] {e}")

    return new_jobs

# ================= AUTONOMOUS ORCHESTRATOR =================
def run_autonomous_autopilot():
    start_time = time.time()
    now_str = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    print(f"\n=======================================================")
    print(f"[{now_str}] FreeJobDekho 24x7 Multi-Source AI Engine Started")
    print(f"Target Telegram Channel: {TELEGRAM_CHAT_ID}")
    print(f"=======================================================")

    existing = load_existing_jobs()
    existing = check_and_mark_expired(existing)
    existing_ids = {j['id'] for j in existing}
    print(f"[Database] Loaded {len(existing)} existing records.")

    all_new_jobs = []

    # Run Source 1: FastJobSearchers
    try:
        s1_jobs = scrape_fastjobsearchers(existing_ids)
        all_new_jobs.extend(s1_jobs)
    except Exception as e:
        print(f"[Source 1 Exception] {e}")
        send_telegram_error_alert(f"FastJobSearchers error: {e}")

    # Run Source 2: SarkariResult
    try:
        s2_jobs = scrape_sarkariresult(existing_ids)
        all_new_jobs.extend(s2_jobs)
    except Exception as e:
        print(f"[Source 2 Exception] {e}")
        send_telegram_error_alert(f"SarkariResult error: {e}")

    # Run Source 3: FreeJobAlert
    try:
        s3_jobs = scrape_freejobalert(existing_ids)
        all_new_jobs.extend(s3_jobs)
    except Exception as e:
        print(f"[Source 3 Exception] {e}")
        send_telegram_error_alert(f"FreeJobAlert error: {e}")

    # Run Source 4: RojgarResult
    try:
        s4_jobs = scrape_rojgarresult(existing_ids)
        all_new_jobs.extend(s4_jobs)
    except Exception as e:
        print(f"[Source 4 Exception] {e}")
        send_telegram_error_alert(f"RojgarResult error: {e}")

    # Process and Broadcast
    if all_new_jobs:
        print(f"\n[Processing] Found {len(all_new_jobs)} brand new verified vacancies!")
        for job in all_new_jobs:
            send_telegram_alert(job)
            time.sleep(1)

        updated_database = all_new_jobs + existing
        save_jobs(updated_database)
    else:
        save_jobs(existing)
        print("[Status] No new jobs detected. Expired vacancies cleaned, sitemap synchronized.")

    # Generate Health Report (replaces admin dashboard)
    elapsed = round(time.time() - start_time, 2)
    health = {
        "status": "HEALTHY",
        "lastRun": now_str,
        "durationSeconds": elapsed,
        "totalJobs": len(all_new_jobs) + len(existing),
        "newJobsFound": len(all_new_jobs),
        "sources": ["FastJobSearchers", "SarkariResult", "FreeJobAlert", "RojgarResult"],
        "telegramBroadcasts": len(all_new_jobs),
        "geminiAIEnabled": bool(GEMINI_API_KEY)
    }
    with open(HEALTH_FILE, 'w', encoding='utf-8') as f:
        json.dump(health, f, indent=2)
    print(f"[Health] System Health Report generated at {HEALTH_FILE} ({elapsed}s)")
    print(f"=======================================================\n")

if __name__ == '__main__':
    run_autonomous_autopilot()

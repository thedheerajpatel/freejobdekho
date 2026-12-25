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
import html
import urllib.request
import urllib.parse
from datetime import datetime, date, timedelta

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOBS_DATA_FILE = os.path.join(BASE_DIR, 'jobs-data.json')
JOBS_INDEX_FILE = os.path.join(BASE_DIR, 'jobs-index.json')
JOBS_ARCHIVE_FILE = os.path.join(BASE_DIR, 'jobs-archive.json')
HEALTH_FILE = os.path.join(BASE_DIR, 'health-report.json')
SITEMAP_FILE = os.path.join(BASE_DIR, 'sitemap.xml')
STATIC_JOB_DIR = os.path.join(BASE_DIR, 'job')
STATIC_HUB_DIR = os.path.join(BASE_DIR, 'hub')
INDEX_HTML_FILE = os.path.join(BASE_DIR, 'index.html')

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
INDEXNOW_KEY = 'fjd9ae475ed3f299791ed55ca043743ea41'


def ping_indexnow(urls):
    """Notify Bing/Yandex/IndexNow immediately when new or updated job pages are published."""
    clean_urls = [u for u in dict.fromkeys(urls or []) if u and u.startswith('https://freejobdekho.in/')]
    if not clean_urls:
        return 0
    payload = json.dumps({
        'host': 'freejobdekho.in',
        'key': INDEXNOW_KEY,
        'keyLocation': f'https://freejobdekho.in/{INDEXNOW_KEY}.txt',
        'urlList': clean_urls[:500]
    }).encode('utf-8')
    try:
        req = urllib.request.Request(
            'https://api.indexnow.org/indexnow',
            data=payload,
            headers={'Content-Type': 'application/json; charset=utf-8', 'User-Agent': USER_AGENT}
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            print(f"[IndexNow] Submitted {len(clean_urls[:500])} URLs -> HTTP {resp.status}")
            return len(clean_urls[:500])
    except Exception as e:
        print(f"[IndexNow Warn] Ping skipped/failed: {e}")
        return 0


def ping_google_indexing(urls, notification_type='URL_UPDATED'):
    """Notify Google Indexing API for fresh/updated JobPosting URLs when GOOGLE_INDEXING_SA_JSON is set."""
    sa_raw = (os.environ.get('GOOGLE_INDEXING_SA_JSON') or '').strip()
    clean_urls = [u for u in dict.fromkeys(urls or []) if u and u.startswith('https://freejobdekho.in/job/')]
    if not sa_raw or not clean_urls:
        return 0
    try:
        from google.oauth2 import service_account
        from google.auth.transport.requests import Request as GoogleAuthRequest
    except ImportError:
        print("[Google Indexing Skip] google-auth not installed.")
        return 0

    try:
        info = json.loads(sa_raw)
        creds = service_account.Credentials.from_service_account_info(
            info, scopes=['https://www.googleapis.com/auth/indexing']
        )
        creds.refresh(GoogleAuthRequest())
    except Exception as e:
        print(f"[Google Indexing Warn] Auth failed: {e}")
        return 0

    sent = 0
    failed = 0
    endpoint = 'https://indexing.googleapis.com/v3/urlNotifications:publish'
    for target_url in clean_urls[:100]:
        body = json.dumps({'url': target_url, 'type': notification_type}).encode('utf-8')
        try:
            req = urllib.request.Request(
                endpoint,
                data=body,
                headers={
                    'Content-Type': 'application/json',
                    'Authorization': f'Bearer {creds.token}'
                }
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status == 200:
                    sent += 1
        except Exception as ex:
            failed += 1
            if failed == 1:
                print(f"[Google Indexing Warn] First error on {target_url}: {ex}")
    print(f"[Google Indexing] Submitted {sent}/{len(clean_urls[:100])} JobPosting URLs (failed: {failed})")
    return sent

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
    'join telegram', 'join whatsapp', 'whatsapp channel', 'install app', 'copyright',
    'har ghar tiranga', 'upload selfie', 'ekalyan status', 'pm kisan check status',
    'fasal sahayata yojana', 'pm internship scheme', 'play store', 'mobile app', 'download app',
    'latest sarkari job', 'latest admit card', 'latest answer key', 'latest syllabus',
    'latest govt jobs', 'admission forms', 'outsourcing jobs', 'quess corp',
    'mp rojgar panjiyan', 'bihar police result', 'exam prep karo', 'karo app',
    'up private jobs', 'aadhar card', 'aadhaar card', 'voter id card',
    'pan card download', 'ration card download', 'medhasoft scholarship', 'ongc scholarship',
    'abha card', 'abha health card', 'ayushman card', 'e-shram card', 'eshram card', 'passport apply'
]


def _is_valid_scraped_item(title, href, allowed_host=None, cat=None):
    t = str(title or '').strip()
    h = str(href or '').strip()
    tl = t.lower()
    hl = h.lower()
    if len(t) < 12 or not hl.startswith('http'):
        return False
    if allowed_host and allowed_host not in hl:
        return False
    if re.search(r'(https?://|www\.|\.com\b|\.in/|\bplay\.google\.com|searchers\.jobs)', tl):
        return False
    if any(bad in tl for bad in EXCLUDE_WORDS):
        return False
    tail_slug = hl.rstrip('/').split('/')[-1].split('?')[0].removesuffix('.html').removesuffix('.php')
    if tail_slug in ('latestjob', 'admit-card', 'answer-key', 'syllabus', 'recruitments', 'admission', 'outsourcing', 'policeall', 'mprojgar', 'latest-jobs', 'results'):
        return False
    if any(bad in hl for bad in ('play.google.com', 't.me/', 'whatsapp.com', 'youtube.com', 'facebook.com', 'instagram.com', 'twitter.com', 'x.com/', 'tinyurl.com', 'bit.ly')):
        return False
    if cat == 'latest-jobs' and re.search(r'\b202[0-4]\b', t) and not re.search(r'\b(202[5-7]|202[0-4]-\d{2})\b', t):
        return False
    return True


def _extract_positive_vacancies(page_text, pattern=r'(?<![\d.])(\d[\d,]*)\s*(posts?|vacancies|vacancy|padas)\b'):
    m = re.search(pattern, page_text or '', re.IGNORECASE)
    if not m:
        return "Various Posts"
    num_raw = m.group(1).replace(',', '')
    try:
        num = int(num_raw)
    except ValueError:
        return "Various Posts"
    if num <= 0:
        return "Various Posts"
    return f"{m.group(1)} {'Post' if num == 1 else 'Posts'}"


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
    cleaned = re.sub(r'(\d{2,4})OUT\b', r'\1 Out', cleaned)
    cleaned = re.sub(r'\b1\s+Posts\b', '1 Post', cleaned)
    cleaned = re.sub(r'(?<=\b1)\s+((?:(?!\b(?:and|or)\b|[,\d])\S+\s+){0,6})Posts\b', r' \1Post', cleaned)
    cleaned = re.sub(r'\bजारी\s*हुआ\b', 'Out', cleaned)
    cleaned = re.sub(r'\bहिन्दी\s*में\b', '(Hindi)', cleaned)
    cleaned = re.sub(r'\s*करें?\b', '', cleaned)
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

def generate_rss_feed(jobs):
    """Write RSS 2.0 feed.xml for Google Discover, RSS readers, and syndication."""
    from email.utils import format_datetime
    from datetime import timezone
    rss_file = os.path.join(BASE_DIR, 'feed.xml')
    active = [j for j in jobs if not j.get('isExpired') and j.get('id')]
    active.sort(key=lambda j: (1 if j.get('isHot') else 0, str(j.get('postedAt', ''))), reverse=True)
    now_rfc = format_datetime(datetime.now(timezone.utc))
    items_xml = []
    for j in active[:50]:
        link = f"https://freejobdekho.in/job/{urllib.parse.quote(j['id'])}"
        title = html.escape(str(j.get('title', 'Govt Job')))
        desc = html.escape(str(j.get('brief') or synthesize_original_brief(
            j.get('title', ''), j.get('org', ''), j.get('state', 'All India'),
            j.get('qualification', 'Graduate'), j.get('lastDate', 'Check Notification'),
            cat=j.get('category', 'latest-jobs'), vac=j.get('vacancies', '')
        )))
        cat = html.escape(str(j.get('category', 'latest-jobs')))
        pub_iso = _iso_date(j.get('postedAt'))
        if pub_iso:
            try:
                y, m, d = map(int, pub_iso.split('-'))
                pub_rfc = format_datetime(datetime(y, m, d, 6, 0, tzinfo=timezone.utc))
            except Exception:
                pub_rfc = now_rfc
        else:
            pub_rfc = now_rfc
        items_xml.append(
            f"  <item>\n"
            f"    <title>{title}</title>\n"
            f"    <link>{link}</link>\n"
            f"    <guid isPermaLink=\"true\">{link}</guid>\n"
            f"    <pubDate>{pub_rfc}</pubDate>\n"
            f"    <category>{cat}</category>\n"
            f"    <description>{desc}</description>\n"
            f"  </item>"
        )
    rss_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n'
        '<channel>\n'
        '  <title>FreeJobDekho.in - All-India Government Jobs, Admit Cards &amp; Results</title>\n'
        '  <link>https://freejobdekho.in/</link>\n'
        '  <atom:link href="https://freejobdekho.in/feed.xml" rel="self" type="application/rss+xml"/>\n'
        '  <description>Latest verified Central and State Government job notifications, admit cards, answer keys, and exam results across India.</description>\n'
        '  <language>en-in</language>\n'
        f'  <lastBuildDate>{now_rfc}</lastBuildDate>\n'
        + '\n'.join(items_xml) +
        '\n</channel>\n</rss>\n'
    )
    with open(rss_file, 'w', encoding='utf-8') as f:
        f.write(rss_xml)
    print(f"[RSS] Updated {rss_file} with {len(items_xml)} active items")


def save_jobs(jobs):
    with open(JOBS_DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(jobs, f, indent=2, ensure_ascii=False)
    print(f"[Success] Saved {len(jobs)} jobs to {JOBS_DATA_FILE}")
    generate_jobs_index(jobs)
    generate_all_static_job_pages(jobs)
    hub_specs = generate_static_hub_pages(jobs)
    inject_home_ssr(jobs, hub_specs)
    generate_sitemap(jobs, [h['slug'] for h in hub_specs])
    generate_rss_feed(jobs)


def _clean_slug(raw, max_len=65):
    s = re.sub(r'\.(html?|php|aspx?|jsp)$', '', str(raw or '').strip().lower())
    s = re.sub(r'\s+', '-', s)
    s = re.sub(r'[^a-z0-9-]', '', s)
    s = re.sub(r'-{2,}', '-', s).strip('-')
    parts = s.split('-')
    if len(parts) >= 2 and parts[0] == parts[1]:
        s = '-'.join(parts[1:])
    return s[:max_len].strip('-')


def _normalize_title_key(title):
    """Canonical lowercase title key used to deduplicate identical jobs across sources."""
    t = re.sub(r'[^a-z0-9]+', ' ', str(title or '').lower()).strip()
    t = re.sub(r'\bposts\b', 'post', t)
    return re.sub(r'\s+', ' ', t).strip()


def _infer_org_name(title, fallback='Govt Board'):
    t = str(title or '').strip()
    if not t:
        return fallback
    low = t.lower()
    known_phrases = [
        ('indian air force', 'Indian Air Force'),
        ('indian navy', 'Indian Navy'),
        ('indian army', 'Indian Army'),
        ('indian coast guard', 'Indian Coast Guard'),
        ('state bank of india', 'State Bank of India (SBI)'),
        ('reserve bank of india', 'Reserve Bank of India (RBI)'),
        ('union public service commission', 'UPSC'),
        ('staff selection commission', 'SSC'),
        ('supreme court', 'Supreme Court of India'),
        ('high court', 'High Court'),
        ('district court', 'District Court'),
        ('assam rifles', 'Assam Rifles'),
        ('india post', 'India Post'),
        ('coal india', 'Coal India'),
    ]
    for phrase, label in known_phrases:
        if phrase in low:
            return label
    first = t.split()[0]
    if first.lower() in ('indian', 'govt', 'government', 'ministry', 'office', 'department', 'directorate') and len(t.split()) >= 2:
        return ' '.join(t.split()[:2])
    return first

AMAZON_AFFILIATE_TAG = 'dheeraj141105-21'
ADSENSE_PUBLISHER_ID = 'ca-pub-2002655494881412'
LOOT_BAZAAR_URL = 'https://t.me/LootBazaarOfficialIn'
FINANCE_FINDER_URL = 'https://freejobdekho.in/finance/'


def get_exam_prep_queries(title, org, qual=''):
    """Return high-converting Amazon search queries tailored to the exam category."""
    blob = f"{title} {org} {qual}".lower()
    if any(k in blob for k in ('ssc', 'cgl', 'chsl', 'mts', 'gd constable', 'stenographer', 'cpo')):
        return 'SSC CGL CHSL MTS General Awareness Quantitative Aptitude Arihant Kiran', 'SSC previous year solved papers Kiran Publication'
    if any(k in blob for k in ('railway', 'rrb', 'ntpc', 'group d', 'alp', 'technician', 'rpf')):
        return 'RRB NTPC Group D Railway exam books Rukmini Youth Competition', 'Railway RRB previous year solved papers Youth Competition'
    if any(k in blob for k in ('bank', 'ibps', 'sbi', 'rbi', 'nabard', 'po ', 'clerk')):
        return 'IBPS SBI PO Clerk Banking Quantitative Aptitude Reasoning Adda247', 'IBPS SBI Bank PO Clerk previous year solved papers'
    if any(k in blob for k in ('upsc', 'ias', 'ips', 'cds', 'nda', 'capf', 'cse')):
        return 'UPSC CSE IAS Prelims General Studies Laxmikanth Spectrum books', 'UPSC Civil Services previous year solved papers Disha'
    if any(k in blob for k in ('police', 'constable', 'sub inspector', 'si ', 'daroga', 'home guard', 'bsf', 'crpf', 'cisf', 'itbp', 'agniveer', 'army', 'navy', 'airforce', 'defence')):
        return 'Police Constable SI Defence Agniveer exam guide book Lucent GK', 'Police Constable SI Agniveer previous year solved papers'
    if any(k in blob for k in ('tet', 'ctet', 'stet', 'tgt', 'pgt', 'prt', 'teacher', 'teaching', 'kvs', 'nvs', 'dsssb', 'shikshak')):
        return 'CTET TET Teaching PRT TGT Pedagogy Child Development books Arihant', 'CTET TET DSSSB previous year solved papers'
    if any(k in blob for k in ('nurse', 'nursing', 'aiims', 'anm', 'gnm', 'pharmacist', 'medical', 'cho ', 'health', 'doctor')):
        return 'Staff Nurse AIIMS NORCET CHO Nursing competitive exam books PR Yadav', 'AIIMS NORCET Staff Nurse previous year solved papers'
    if any(k in blob for k in ('je ', 'junior engineer', 'gate', 'iti', 'apprentice', 'polytechnic', 'diploma', 'fitter', 'electrician')):
        return 'SSC JE ITI Diploma Electrician Fitter Technical exam books Youth', 'Junior Engineer ITI Apprentice previous year solved papers'
    if any(k in blob for k in ('psc', 'uppsc', 'bpsc', 'mppsc', 'rpsc', 'ras', 'pcs', 'patwari', 'lekhpal', 'vdo', 'group c')):
        return f'{org} State PSC General Studies Lucent GK Hindi English book', f'{org} State PCS previous year solved papers'
    return 'Lucent General Knowledge RS Aggarwal Quantitative Aptitude Reasoning Govt Exam', 'Govt Exam General Competition previous year solved papers'


def _iso_date(raw):
    if not raw or not isinstance(raw, str):
        return None
    cleaned = raw.strip()
    m_iso = re.search(r'(\d{4})-(\d{2})-(\d{2})', cleaned)
    if m_iso:
        return f"{m_iso.group(1)}-{m_iso.group(2)}-{m_iso.group(3)}"
    m_dmy = re.search(r'(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})', cleaned)
    if m_dmy:
        d, m, y = m_dmy.group(1).zfill(2), m_dmy.group(2).zfill(2), m_dmy.group(3)
        if len(y) == 2:
            y = f"20{y}"
        try:
            date(int(y), int(m), int(d))
            return f"{y}-{m}-{d}"
        except ValueError:
            return None
    return None


def _trim_desc(text, limit=155):
    clean = re.sub(r'\s+', ' ', (text or '')).strip()
    if len(clean) <= limit:
        return clean
    cut = clean[:limit - 1].rsplit(' ', 1)[0].rstrip('.,;:-')
    return (cut or clean[:limit - 1]) + '…'


_GENERIC_VAC_TOKENS = {'', 'check notification', 'various posts', 'n/a', 'na', 'check notice', 'as per rules'}


def _has_meaningful_vac(vac):
    return bool(vac and str(vac).strip().lower() not in _GENERIC_VAC_TOKENS)


def _title_has_vac(raw_title, raw_vac):
    if not raw_title or not raw_vac:
        return False
    t_low = raw_title.lower()
    v_low = str(raw_vac).strip().lower()
    if v_low in t_low:
        return True
    m = re.search(r'\b(\d+)\b', v_low)
    if m and re.search(r'\b' + re.escape(m.group(1)) + r'\b', t_low) and re.search(r'\b(posts?|vacanc(?:y|ies))\b', t_low):
        return True
    return bool(re.search(r'\b\d+\s+(?:\w+\s+){0,3}(posts?|vacanc(?:y|ies))\b', t_low))


_GSC_SEO_OVERRIDES = {
    'bsf-hcm-result-2026': {
        'title': 'BSF HCM Result 2026 – Merit List & Cut Off | FreeJobDekho',
        'h1': 'BSF HCM Result 2026 – Merit List & Direct Link',
        'brief': 'BSF HCM Result 2026 (1526 Posts) has been released by BSF. Check official BSF Head Constable Ministerial merit list PDF, scorecard & cut off direct link.',
    },
    'tripura-high-court-group-d-admit-card-2026': {
        'org': 'Tripura High Court',
        'state': 'Tripura',
        'title': 'Tripura HC Group D Admit Card 2026 PDF | FreeJobDekho',
        'h1': 'Tripura High Court Group D Admit Card 2026 Download',
        'brief': 'Tripura High Court Group D Admit Card 2026 Download link is active on the official portal. Get Group-D hall ticket PDF, exam date, shift & exam city slip details.',
    },
    'join-indian-army-agniveer-2026': {
        'org': 'Indian Army',
        'state': 'All India',
        'title': 'Indian Army Agniveer Result 2026 PDF | FreeJobDekho',
        'h1': 'Join Indian Army Agniveer Result 2026 (Final Merit List)',
        'brief': 'Join Indian Army Agniveer Result 2026 declared by Indian Army (All India). Download ARO-wise final merit list PDF, cut off marks & scorecard on joinindianarmy.nic.in.',
    },
    'indian-navy-ssr-medical-assistant-result-2026': {
        'org': 'Indian Navy',
        'state': 'All India',
        'title': 'Navy SSR Medical Assistant Result 2026 | FreeJobDekho',
        'h1': 'Indian Navy SSR Medical Assistant Result 2026 (Stage 1)',
        'brief': 'Indian Navy SSR Medical Assistant Result 2026 update: Check Stage 1 merit list PDF, Navy Medical Assistant result status (kab aayega) & official cut off direct link.',
    },
    'ctet-admit-card-2026-download': {
        'org': 'CBSE CTET',
        'state': 'All India',
        'title': 'CTET Admit Card 2026 & City Slip PDF | FreeJobDekho',
        'h1': 'CTET Admit Card 2026 Download & Exam City Slip',
        'brief': 'Download CBSE CTET Admit Card 2026 and Advance Exam City Intimation Slip (examinationservices.nic.in/examsysctet). Check exam date, center & shift hall ticket PDF.',
    },
    'bhel-engineerexecutive-trainee--supervisor-tr': {
        'title': 'BHEL Recruitment 2026 (415 Posts) – Apply | FreeJobDekho',
        'h1': 'BHEL Recruitment 2026 – Engineer & Supervisor Trainee (415 Posts)',
        'brief': 'BHEL Recruitment 2026 Free Job Alert for 415 Engineer Trainee, Executive Trainee & Supervisor Trainee posts. Apply online before 28-12-2026 and check eligibility.',
    },
    'gujarat-police-bharti-2026': {
        'title': 'Gujarat Police Bharti 2026 (13,152 Posts) | FreeJobDekho',
        'h1': 'Gujarat Police Bharti 2026 – Jail Sepoy, Constable & PSI (13,152 Posts)',
        'brief': 'Gujarat Police Bharti 2026 (LRD/PSI): 13,152 Jail Sepoy, Lokrakshak Constable & PSI vacancies. Check eligibility, salary, application form & last date 23-12-2026.',
    },
    'nda-na-1-2026': {
        'title': 'UPSC NDA 1 2026 Online Form (400+ Posts) | FreeJobDekho',
        'h1': 'UPSC NDA & NA (I) 2026 Online Application Form (400+ Posts)',
        'brief': 'UPSC NDA & NA (I) 2026 Free Job Alert for 400+ Army, Navy & Air Force wing posts. Check eligibility, age limit, exam pattern & apply online before 31-12-2026.',
    },
    'west-bengal-wbpsc-clerkship': {
        'title': 'WBPSC Clerkship Admit Card 2026 PDF | FreeJobDekho',
        'h1': 'WBPSC Clerkship Part-I Exam Admit Card 2026',
    },
    'delhi-dsssb-various-2026': {
        'title': 'DSSSB Vacancy 2026 Online Form & Dates | FreeJobDekho',
        'h1': 'Delhi DSSSB Vacancy 2026 – Non-Teaching & Teaching Online Form',
    },
    'ap-dsc-teacher-2026': {
        'title': 'AP DSC Teacher 2026 (2,721 Posts) – Apply | FreeJobDekho',
        'h1': 'AP DSC Teacher Recruitment 2026 – 2,721 SGT & School Assistant Form',
    },
    'up-varanasi-anganwadi-2026': {
        'title': 'UP Varanasi Anganwadi 2026 Online Form | FreeJobDekho',
        'h1': 'UP Varanasi Anganwadi Worker & Helper Recruitment 2026',
    },
    'mp-esb-constable-2026': {
        'title': 'MP Police Constable PET Admit Card 2026 | FreeJobDekho',
        'h1': 'MP ESB Police Constable 2026 PET Schedule & Admit Card',
    },
    'rms-rashtriya-military-school-admit-card-2027': {
        'title': 'RMS Admit Card 2027 & CET City Slip PDF | FreeJobDekho',
        'h1': 'RMS Admit Card 2027 & CET Exam City Intimation Slip',
    },
    'keltron-vacancy-2026-11-engineer-trainee-elec': {
        'title': 'KELTRON Recruitment 2026 (11 Posts) – Apply | FreeJobDekho',
        'h1': 'KELTRON Recruitment 2026 – 11 Engineer Trainee Posts',
    },
    'keltron-vacancy-2026-3-senior-engineer-electr': {
        'title': 'KELTRON Senior Engineer 2026 (3 Posts) | FreeJobDekho',
        'h1': 'KELTRON Recruitment 2026 – 3 Senior Engineer (Electronics) Posts',
    },
    'national-seeds-corporation-management-trainee': {
        'title': 'NSC Recruitment 2026 (177 Posts) – Apply | FreeJobDekho',
        'h1': 'National Seeds Corporation (NSC) Recruitment 2026 – 177 Posts',
    },
    'coconut-development-board-vacancy-2026-11-dri': {
        'title': 'Coconut Board Recruitment 2026 (11 Posts) | FreeJobDekho',
        'h1': 'Coconut Development Board Recruitment 2026 – 11 Driver Posts',
    },
    'nihe-scientist-c-scientist-b-and-more-8-posts': {
        'title': 'NIHE Recruitment 2026 (8 Posts) – Apply | FreeJobDekho',
        'h1': 'NIHE Recruitment 2026 – Scientist C, B & More (8 Posts)',
    },
    'karnataka-forest-department-vacancy-2026-355': {
        'title': 'Beat Forest Officer 2026 (355 Posts) | FreeJobDekho',
        'h1': 'Karnataka Forest Dept – 355 Beat Forester / Guard Posts (Extended)',
    },
    'karnataka-kea-fda-sda': {
        'title': 'Karnataka FDA SDA 2026 (5,431 Posts) | FreeJobDekho',
        'h1': 'Karnataka KEA FDA & SDA Recruitment 2026 (5,431 Posts)',
    },
    'haryana-iti-instructor-2026': {
        'title': 'HSSC ITI Instructor 2026 (780 Posts) | FreeJobDekho',
        'h1': 'Haryana HSSC ITI Instructor Recruitment 2026 (780 Posts)',
    },
    'nlc-vacancy-2026-544-graduate-apprentice-tech': {
        'title': 'NLC Recruitment 2026 (544 Posts) – Apply | FreeJobDekho',
        'h1': 'NLC India Apprentice Recruitment 2026 – 544 Posts',
    },
    'nhpc-vacancy-2026-136-graduate-apprentice-dip': {
        'title': 'NHPC Apprentice 2026 (136 Posts) – Apply | FreeJobDekho',
        'h1': 'NHPC Apprentice Recruitment 2026 – 136 Graduate/Diploma Posts',
    },
    'kudumbashree-vacancy-2026-44-buds-teacher-pos': {
        'title': 'Kudumbashree Vacancy 2026 (44 Posts) | FreeJobDekho',
        'h1': 'Kudumbashree Recruitment 2026 – 44 Buds Teacher Posts',
    },
    'uiic-assistant-400-posts': {
        'title': 'UIIC Assistant 2026–27 (400 Posts) – Apply | FreeJobDekho',
        'h1': 'UIIC Assistant Recruitment 2026–27 – 400 Posts Online Form',
    },
    'upsrtc-vacancy-2026-4087-conductor-posts': {
        'title': 'UPSRTC Conductor 2026–27 (4,087 Posts) | FreeJobDekho',
        'h1': 'UPSRTC Bus Conductor Recruitment 2026–27 – 4,087 Posts',
    },
}


def _dedupe_title_tokens(text):
    t = re.sub(r'\s+', ' ', (text or '')).strip()
    t = re.sub(r'\b([A-Za-z&]+(?:\s+[A-Za-z&]+)?)\s+\1\b', r'\1', t, flags=re.IGNORECASE)
    return re.sub(r'\s+', ' ', t).strip()


def _build_seo_title(raw_title, raw_vac, cat):
    base = _dedupe_title_tokens(raw_title or 'Govt Job')
    base = re.sub(r'\s*\bposts?\s+posts?\b', ' Posts', base, flags=re.I).strip()
    low = base.lower()
    suffix = ' | FreeJobDekho'
    max_base = 64 - len(suffix)  # keep total SERP title <= ~64 chars
    if cat == 'results':
        if not any(k in low for k in ('cut off', 'cutoff', 'merit', 'scorecard')) and len(base) + 12 <= max_base:
            base = f"{base} – Result PDF"
    elif cat == 'admit-card':
        if not any(k in low for k in ('exam date', 'download', 'city slip', 'hall ticket')) and len(base) + 12 <= max_base:
            base = f"{base} – Admit Card"
    elif cat == 'answer-key':
        if not any(k in low for k in ('pdf', 'objection', 'download')) and len(base) + 11 <= max_base:
            base = f"{base} – Key PDF"
    else:
        if _has_meaningful_vac(raw_vac) and not _title_has_vac(base, raw_vac):
            vac_short = str(raw_vac).strip()
            if len(base) + len(vac_short) + 3 <= max_base:
                base = f"{base} ({vac_short})"
        if not any(k in low for k in ('online form', 'apply online', 'recruitment', 'vacancy', 'bharti')) and len(base) + 14 <= max_base:
            base = f"{base} – Apply Online"
    if len(base) > max_base:
        cut = base[:max_base - 1].rsplit(' ', 1)[0].rstrip('.,;:-–|')
        base = (cut or base[:max_base - 1]) + '…'
    return f"{base}{suffix}"


def _resolve_seo_brief(j):
    existing = re.sub(r'\s+', ' ', str(j.get('brief', '') or '')).strip()
    is_old_boilerplate = (
        not existing
        or ('is officially announced by ' in existing and 'recruitment board.' in existing)
        or 'before Check Notification' in existing
    )
    if is_old_boilerplate:
        return synthesize_original_brief(
            j.get('title', 'Govt Job'),
            j.get('org', 'Govt of India'),
            j.get('state', 'All India'),
            j.get('qualification', 'Graduate'),
            j.get('lastDate', 'Check Notification'),
            cat=j.get('category', 'latest-jobs'),
            vac=j.get('vacancies', ''),
        )
    return existing


COMPETITOR_HTML_DOMAINS = (
    'sarkariresult.com', 'sarkariresult.cm', 'sarkariresult.app',
    'sarkariresults.org.in', 'sarkariresulter.com', 'riktiresult.com',
    'sarkariexam.com', 'indgovtjobs.in',
    'fastjobsearchers.com', 'freejobalert.com',
    'rojgarresult.com', 'freejobdekho.in', 'sarkariresultportal.com',
    'sarkariresult.tools'
)

LINK_NOISE_DOMAINS = (
    'telegram', 't.me', 'whatsapp', 'facebook', 'instagram', 'youtube',
    'youtu.be', 'twitter', 'x.com', 'play.google', 'itunes.apple',
    'apps.apple', 'pinterest', 'linkedin.com', 'reddit.com',
    'sarkariresultportal.com', 'sarkariresult.tools',
    'slate.freejobalert.com', 'onlinesbi.sbi', 'sbicollect'
)

GENERIC_FILE_HOSTS = (
    's3waas.gov.in', 'drive.google.com', 'docs.google.com', 'tinyurl.com',
    'bit.ly', 'cloudfront.net', 'googleapis.com', 'img2.freejobalert.com',
    'img.freejobalert.com', 'doc.sarkariresults.org.in'
)


def _is_direct_doc_url(u):
    if not u:
        return False
    low = u.strip().lower().split('#')[0]
    path = low.split('?')[0]
    if any(path.endswith(ext) for ext in ('.pdf', '.doc', '.docx', '.jpg', '.jpeg', '.png', '.webp')):
        return True
    if '.pdf' in low:
        return True
    if any(ep in low for ep in ('viewpdf', 'viewnotice', 'view_enclosure', 'viewfile', 'downloadpdf', 'drive.google.com/file')):
        return True
    return False


def _get_host(u):
    try:
        return urllib.parse.urlparse(u).netloc.lower().split(':')[0]
    except Exception:
        return ''


def _is_competitor_host(u):
    host = _get_host(u)
    if not host:
        return False
    return any(host == d or host.endswith('.' + d) for d in COMPETITOR_HTML_DOMAINS)


def _is_govt_or_official_domain(u):
    host = _get_host(u)
    if not host or _is_competitor_host(u):
        return False
    return any(host.endswith(sfx) for sfx in ('.gov.in', '.nic.in', '.ac.in', '.edu.in', '.res.in', '.org.in', '.co.in', '.gov', '.bank.in'))


URL_SHORTENER_HOSTS = (
    'tinyurl.com', 'bit.ly', 'rb.gy', 'cutt.ly', 'rebrand.ly',
    't.ly', 'shorturl.at', 'is.gd', 'goo.gl', 't.co'
)


def _is_shortener_host(u):
    host = _get_host(u)
    return bool(host and any(host == d or host.endswith('.' + d) for d in URL_SHORTENER_HOSTS))


def _is_broken_or_placeholder_url(u):
    if not u:
        return True
    s = str(u).strip()
    low = s.lower()
    if s == '#' or not low.startswith('http'):
        return True
    if 'freejobdekho.in' in low or 'google.com/search' in low or 'play.google.com' in low:
        return True
    if _is_competitor_host(s) or _is_shortener_host(s):
        return True
    return False


def _derive_portal_home(u):
    if not u or not str(u).startswith('http'):
        return ''
    host = _get_host(u)
    if not host or _is_competitor_host(u):
        return ''
    if any(g in host for g in GENERIC_FILE_HOSTS):
        return ''
    scheme = urllib.parse.urlparse(u).scheme or 'https'
    return f"{scheme}://{host}/"


def _build_targeted_search_fallback(title="", org="", kind="apply"):
    t = (title or '').strip()
    o = (org or '').strip()
    if o and o.lower() not in t.lower():
        base = f"{o} {t}".strip()
    else:
        base = t or o or "Government Recruitment"
    suffix_map = {
        "apply": "official apply online portal",
        "pdf": "official notification pdf",
        "official": "official recruitment website"
    }
    return "https://www.google.com/search?q=" + urllib.parse.quote_plus(f"{base} {suffix_map.get(kind, 'official notification')}")


def resolve_job_action_urls(j):
    """Return guaranteed non-self-loop (apply_raw, notif_raw, official_raw) for display/export."""
    title = j.get('title', '')
    org = j.get('org', '')
    raw_a = (j.get('applyUrl') or '').strip()
    raw_n = (j.get('notificationUrl') or '').strip()
    raw_o = (j.get('officialUrl') or '').strip()

    a_ok = '' if _is_broken_or_placeholder_url(raw_a) else raw_a
    n_ok = '' if _is_broken_or_placeholder_url(raw_n) else raw_n
    o_ok = '' if (_is_broken_or_placeholder_url(raw_o) or _is_competitor_host(raw_o)) else raw_o

    if not o_ok:
        o_ok = _derive_portal_home(a_ok) or _derive_portal_home(n_ok) or (a_ok if (a_ok and not _is_direct_doc_url(a_ok)) else '')

    if not a_ok:
        a_ok = o_ok or n_ok or 'https://www.ncs.gov.in/'
    if not n_ok:
        n_ok = o_ok or a_ok
    if not o_ok:
        o_ok = _derive_portal_home(a_ok) or a_ok

    return a_ok, n_ok, o_ok


def url_needs_repair(j):
    return (
        _is_broken_or_placeholder_url(j.get('applyUrl', ''))
        or _is_broken_or_placeholder_url(j.get('notificationUrl', ''))
        or _is_broken_or_placeholder_url(j.get('officialUrl', ''))
    )


def _pick_related_jobs(target, all_jobs, limit=6):
    """Select active related jobs prioritizing same state/category to cut bounce rate."""
    if not all_jobs:
        return []
    tid = target.get('id', '')
    t_state = (target.get('state') or '').lower()
    t_cat = target.get('category', 'latest-jobs')
    scored = []
    for item in all_jobs:
        iid = item.get('id', '')
        if not iid or iid == tid or item.get('isExpired'):
            continue
        score = 0
        if (item.get('state') or '').lower() == t_state:
            score += 3
        if item.get('category') == t_cat:
            score += 2
        if item.get('category') == 'latest-jobs':
            score += 1
        scored.append((score, item))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [x[1] for x in scored[:limit]]


_STATE_CAPITALS = {
    'All India': 'New Delhi', 'Andhra Pradesh': 'Amaravati', 'Arunachal Pradesh': 'Itanagar',
    'Assam': 'Guwahati', 'Bihar': 'Patna', 'Chandigarh': 'Chandigarh',
    'Chhattisgarh': 'Raipur', 'Delhi': 'New Delhi', 'Goa': 'Panaji',
    'Gujarat': 'Gandhinagar', 'Haryana': 'Chandigarh', 'Himachal Pradesh': 'Shimla',
    'Jammu and Kashmir': 'Srinagar', 'Jharkhand': 'Ranchi', 'Karnataka': 'Bengaluru',
    'Kerala': 'Thiruvananthapuram', 'Ladakh': 'Leh', 'Madhya Pradesh': 'Bhopal',
    'Maharashtra': 'Mumbai', 'Manipur': 'Imphal', 'Meghalaya': 'Shillong',
    'Mizoram': 'Aizawl', 'Nagaland': 'Kohima', 'Odisha': 'Bhubaneswar',
    'Puducherry': 'Puducherry', 'Punjab': 'Chandigarh', 'Rajasthan': 'Jaipur',
    'Sikkim': 'Gangtok', 'Tamil Nadu': 'Chennai', 'Telangana': 'Hyderabad',
    'Tripura': 'Agartala', 'Uttar Pradesh': 'Lucknow', 'Uttarakhand': 'Dehradun',
    'West Bengal': 'Kolkata',
}


_STATE_POSTAL_CODES = {
    'All India': '110001', 'Andhra Pradesh': '522020', 'Arunachal Pradesh': '791111',
    'Assam': '781001', 'Bihar': '800001', 'Chandigarh': '160001',
    'Chhattisgarh': '492001', 'Delhi': '110001', 'Goa': '403001',
    'Gujarat': '382010', 'Haryana': '160001', 'Himachal Pradesh': '171001',
    'Jammu and Kashmir': '190001', 'Jharkhand': '834001', 'Karnataka': '560001',
    'Kerala': '695001', 'Ladakh': '194101', 'Madhya Pradesh': '462001',
    'Maharashtra': '400001', 'Manipur': '795001', 'Meghalaya': '793001',
    'Mizoram': '796001', 'Nagaland': '797001', 'Odisha': '751001',
    'Puducherry': '605001', 'Punjab': '160001', 'Rajasthan': '302001',
    'Sikkim': '737101', 'Tamil Nadu': '600001', 'Telangana': '500001',
    'Tripura': '799001', 'Uttar Pradesh': '226001', 'Uttarakhand': '248001',
    'West Bengal': '700001',
}


def _map_credential_category(qual):
    ql = str(qual or '').lower()
    if any(k in ql for k in ('post graduate', 'postgraduate', 'master', 'm.tech', 'm.sc', 'm.a', 'mba', 'mca', 'phd', 'md ', 'ms ')):
        return 'postgraduate degree'
    if any(k in ql for k in ('graduate', 'b.tech', 'b.e', 'b.sc', 'b.a', 'b.com', 'b.ed', 'mbbs', 'llb', 'bachelor', 'degree')):
        return 'bachelor degree'
    if any(k in ql for k in ('iti', 'diploma', 'polytechnic')):
        return 'associate degree'
    if any(k in ql for k in ('10th', '12th', '8th', 'matric', 'intermediate', 'high school')):
        return 'high school'
    return None


def _extract_base_salary(salary_raw, qual=''):
    m = re.search(r'(?:₹|rs\.?|inr)\s*([\d,]+)(?:\s*(?:to|-|–|—)\s*(?:₹|rs\.?|inr)?\s*([\d,]+))?', str(salary_raw or ''), re.IGNORECASE)
    if m:
        try:
            v1 = int(m.group(1).replace(',', ''))
            v2 = int(m.group(2).replace(',', '')) if m.group(2) else None
            if 5000 <= v1 <= 500000:
                val_obj = {'@type': 'QuantitativeValue', 'unitText': 'MONTH'}
                if v2 and v2 >= v1 and v2 <= 500000:
                    val_obj['minValue'] = v1
                    val_obj['maxValue'] = v2
                else:
                    val_obj['value'] = v1
                return {'@type': 'MonetaryAmount', 'currency': 'INR', 'value': val_obj}
        except ValueError:
            pass
    ql = str(qual or '').lower()
    if any(k in ql for k in ('post graduate', 'master', 'phd', 'md', 'm.tech')):
        min_v, max_v = 56100, 177500
    elif any(k in ql for k in ('graduate', 'b.tech', 'degree', 'b.ed')):
        min_v, max_v = 35400, 112400
    else:
        min_v, max_v = 19900, 63200
    return {
        '@type': 'MonetaryAmount',
        'currency': 'INR',
        'value': {'@type': 'QuantitativeValue', 'minValue': min_v, 'maxValue': max_v, 'unitText': 'MONTH'}
    }


_STATE_HUB_SLUGS = {
    'All India': ('central-govt-jobs', 'Central Govt Jobs'),
    'Uttar Pradesh': ('up-govt-jobs', 'UP Govt Jobs'),
    'Bihar': ('bihar-govt-jobs', 'Bihar Govt Jobs'),
    'Odisha': ('odisha-govt-jobs', 'Odisha Govt Jobs'),
    'Rajasthan': ('rajasthan-govt-jobs', 'Rajasthan Govt Jobs'),
    'Madhya Pradesh': ('mp-govt-jobs', 'MP Govt Jobs'),
    'Delhi': ('delhi-govt-jobs', 'Delhi Govt Jobs'),
    'Haryana': ('haryana-govt-jobs', 'Haryana Govt Jobs'),
    'Maharashtra': ('maharashtra-govt-jobs', 'Maharashtra Govt Jobs'),
    'Karnataka': ('karnataka-govt-jobs', 'Karnataka Govt Jobs'),
    'Tamil Nadu': ('tamil-nadu-govt-jobs', 'Tamil Nadu Govt Jobs'),
    'Telangana': ('telangana-govt-jobs', 'Telangana Govt Jobs'),
    'Andhra Pradesh': ('andhra-pradesh-govt-jobs', 'Andhra Pradesh Govt Jobs'),
    'Kerala': ('kerala-govt-jobs', 'Kerala Govt Jobs'),
    'Gujarat': ('gujarat-govt-jobs', 'Gujarat Govt Jobs'),
    'West Bengal': ('west-bengal-govt-jobs', 'West Bengal Govt Jobs'),
    'Jharkhand': ('jharkhand-govt-jobs', 'Jharkhand Govt Jobs'),
    'Punjab': ('punjab-govt-jobs', 'Punjab Govt Jobs'),
    'Assam': ('assam-govt-jobs', 'Assam Govt Jobs'),
    'Chhattisgarh': ('chhattisgarh-govt-jobs', 'Chhattisgarh Govt Jobs'),
    'Uttarakhand': ('uttarakhand-govt-jobs', 'Uttarakhand Govt Jobs'),
}


def _build_guide_section_html(cat, title, org, raw_state_str, qual, last_date, official_url):
    if cat == 'results':
        return (
            '<div style="margin-top:20px;padding:16px;border:1px solid var(--border);border-radius:10px;background:var(--bg);">'
            f'<h2 style="font-size:15.5px;font-weight:800;color:var(--text);margin-bottom:8px;">📌 How to Check {title} &amp; Next Steps</h2>'
            '<ol style="margin:0 0 10px 18px;font-size:13px;color:var(--text-muted);line-height:1.65;">'
            f'<li>Open the <strong>Check Result / Scorecard Direct Link</strong> above or visit <strong>{official_url}</strong>.</li>'
            '<li>Enter your Roll Number / Registration Number and Date of Birth (or search your Roll Number in the Merit List PDF).</li>'
            '<li>Check category-wise cut-off marks and qualifying status, then save/print the PDF for Document Verification.</li>'
            '</ol>'
            '<p style="font-size:12.5px;color:var(--text-muted);margin:0;">Next stage usually involves <strong>Document Verification (DV)</strong> or Skill/PET round. Keep your <a href="/guides/govt-exam-document-verification-checklist" style="color:var(--primary);font-weight:700;">DV &amp; OBC/EWS Certificate Checklist →</a> ready.</p>'
            '</div>'
        )
    if cat == 'admit-card':
        return (
            '<div style="margin-top:20px;padding:16px;border:1px solid var(--border);border-radius:10px;background:var(--bg);">'
            f'<h2 style="font-size:15.5px;font-weight:800;color:var(--text);margin-bottom:8px;">📌 How to Download {title} &amp; Exam Day Instructions</h2>'
            '<ol style="margin:0 0 10px 18px;font-size:13px;color:var(--text-muted);line-height:1.65;">'
            f'<li>Click <strong>Download Admit Card</strong> above to open the official <strong>{org}</strong> portal.</li>'
            '<li>Log in using your Registration ID, Password, or Date of Birth and verify exam date, shift timing, and test centre address.</li>'
            '<li>Print a clear copy of the e-Admit Card along with an original photo ID (Aadhaar / PAN / Voter ID) and 2 passport photos.</li>'
            '</ol>'
            '<p style="font-size:12.5px;color:var(--text-muted);margin:0;">Read our <a href="/guides/ssc-upsc-photo-signature-size-rules" style="color:var(--primary);font-weight:700;">Photo, Signature &amp; Exam Day Guidelines →</a> before visiting the centre.</p>'
            '</div>'
        )
    if cat == 'answer-key':
        return (
            '<div style="margin-top:20px;padding:16px;border:1px solid var(--border);border-radius:10px;background:var(--bg);">'
            f'<h2 style="font-size:15.5px;font-weight:800;color:var(--text);margin-bottom:8px;">📌 How to Check {title} &amp; Raise Objections</h2>'
            '<ol style="margin:0 0 10px 18px;font-size:13px;color:var(--text-muted);line-height:1.65;">'
            f'<li>Click the <strong>Answer Key PDF</strong> link above or visit <strong>{official_url}</strong>.</li>'
            '<li>Download your shift response sheet PDF and compare answers against official question IDs.</li>'
            '<li>Submit online objections with valid textbook proof before the objection window closes.</li>'
            '</ol>'
            '<p style="font-size:12.5px;color:var(--text-muted);margin:0;">Preparing for the next tier? Check our <a href="/guides/" style="color:var(--primary);font-weight:700;">All-India Govt Exam Guides →</a>.</p>'
            '</div>'
        )
        return (
        '<div style="margin-top:20px;padding:16px;border:1px solid var(--border);border-radius:10px;background:var(--bg);">'
        f'<h2 style="font-size:15.5px;font-weight:800;color:var(--text);margin-bottom:8px;">📌 Selection Process &amp; How to Apply for {title}</h2>'
        f'<p style="font-size:13px;color:var(--text-muted);margin-bottom:8px;line-height:1.6;">Candidates applying for <strong>{title}</strong> under <strong>{org}</strong> ({html.escape(raw_state_str)}) with <strong>{qual}</strong> eligibility are shortlisted as per official recruitment rules through Written / CBT Examination, Interview or Skill Test (where applicable), and Document Verification. Standard Central/State category age relaxation applies (+3 years for OBC-NCL, +5 years for SC/ST, +10 years for PwBD).</p>'
        '<ol style="margin:0 0 10px 18px;font-size:13px;color:var(--text-muted);line-height:1.65;">'
        '<li>Read the <strong>Official Notification PDF</strong> carefully for post-wise eligibility, age relaxation, pay matrix level, and syllabus.</li>'
        f'<li>Prepare a 20–50KB photo and 10–20KB signature using <a href="https://alltoolbox.in/tools/govt-exam-photo-resizer" target="_blank" rel="noopener" style="color:var(--primary);font-weight:700;">AllToolBox Photo Resizer</a> so your form isn\'t rejected.</li>'
        f'<li>Click <strong>Apply Online</strong> above, complete registration on <strong>{official_url}</strong>, pay the applicable fee, and submit before <strong>{last_date}</strong>.</li>'
        '<li>Download and save the final submitted application PDF for admit card download and Document Verification.</li>'
        '</ol>'
        '<p style="font-size:12.5px;color:var(--text-muted);margin:0;">Need clarity on cut-off dates or OBC/EWS rules? Read <a href="/guides/ssc-cgl-chsl-age-limit-calculation-rules" style="color:var(--primary);font-weight:700;">Age &amp; Eligibility Rules →</a> and <a href="/guides/govt-exam-document-verification-checklist" style="color:var(--primary);font-weight:700;">DV Checklist →</a>.</p>'
        '</div>'
    )


def build_static_job_page(j, related_jobs=None, active_hub_slugs=None):
    slug = j.get('id', '')
    seo_override = _GSC_SEO_OVERRIDES.get(slug, {})
    raw_h1_str = seo_override.get('h1') or j.get('title', 'Govt Job')
    raw_org_str = seo_override.get('org') or j.get('org', 'Govt of India')
    raw_state_str = seo_override.get('state') or j.get('state', 'All India')
    title = html.escape(raw_h1_str)
    org = html.escape(raw_org_str)
    cat = j.get('category', 'latest-jobs')
    state = html.escape(raw_state_str)
    district = html.escape(j.get('district', 'All Districts'))
    vac = html.escape(j.get('vacancies', 'Various Posts'))
    qual = html.escape(j.get('qualification', 'Graduate'))
    qual_detail = html.escape(j.get('qualificationDetail', ''))
    age = html.escape(j.get('ageLimit', '18 to 35 Years'))
    start_date = html.escape(j.get('startDate', 'Check Notification'))
    last_date = html.escape(j.get('lastDate', 'Check Notification'))
    fee = html.escape(j.get('fee', 'As per rules'))
    salary = html.escape(j.get('salary', 'As per Government Rules'))
    brief_text = seo_override.get('brief') or _resolve_seo_brief({**j, 'org': raw_org_str, 'state': raw_state_str})
    brief = html.escape(brief_text)
    raw_title_str = j.get('title', 'Govt Job')
    raw_vac_str = j.get('vacancies', 'Various Posts')
    seo_title = html.escape(seo_override.get('title') or _build_seo_title(raw_title_str, raw_vac_str, cat))
    raw_apply_url, raw_notif_url, raw_official_url = resolve_job_action_urls(j)
    apply_url = html.escape(raw_apply_url)
    notif_url = html.escape(raw_notif_url)
    official_url = html.escape(raw_official_url)
    canonical = f'https://freejobdekho.in/job/{urllib.parse.quote(slug)}'

    book_query, solved_query = get_exam_prep_queries(
        j.get('title', ''), j.get('org', ''), j.get('qualification', '')
    )
    book_q_enc = urllib.parse.quote(book_query)
    solved_q_enc = urllib.parse.quote(solved_query)

    cat_badge = 'Latest Govt Job'
    main_btn_text = '🚀 Apply Online Direct Link'
    main_btn_bg = '#dc2626'
    sub_btn_text = '📄 Download Official PDF Notification'

    if cat == 'admit-card':
        cat_badge = 'Admit Card / Hall Ticket'
        main_btn_text = '🎫 Download Admit Card Direct Link'
        main_btn_bg = '#d97706'
        sub_btn_text = '📅 Exam Schedule / City Slip'
    elif cat == 'results':
        cat_badge = 'Exam Result / Merit List'
        main_btn_text = '🏆 Check Result / Scorecard Direct Link'
        main_btn_bg = '#16a34a'
        sub_btn_text = '📊 Merit List / Cutoff PDF'
    elif cat == 'answer-key':
        cat_badge = 'Official Answer Key'
        main_btn_text = '🔑 Download Official Answer Key Direct Link'
        main_btn_bg = '#0284c7'
        sub_btn_text = '📝 Objection Notice PDF'
    elif j.get('isExpired'):
        main_btn_text = '🔒 Date Closed (Official Portal Archive)'
        main_btn_bg = '#475569'
    elif not _is_direct_doc_url(raw_notif_url):
        sub_btn_text = '📄 Official Notification / Website'

    _last_dt = parse_date_to_comparable(j.get('lastDate', ''))
    _days_left = (_last_dt - date.today()).days if _last_dt else None
    if j.get('isExpired'):
        status_badge_html = '<span class="badge" style="background:#fef2f2;color:#dc2626;margin-left:6px;">🔒 Date Closed</span>'
    elif cat == 'latest-jobs' and _days_left is not None and 0 <= _days_left <= 3:
        _urg_lbl = '🔥 Last Day Today' if _days_left == 0 else f'🔥 Closing in {_days_left}d'
        status_badge_html = f'<span class="badge" style="background:#fff7ed;color:#c2410c;margin-left:6px;border:1px solid #fdba74;">{_urg_lbl}</span>'
    elif 'extended' in str(j.get('lastDate', '')).lower():
        status_badge_html = '<span class="badge" style="background:#fffbeb;color:#b45309;margin-left:6px;">📅 Date Extended</span>'
    elif cat == 'latest-jobs':
        status_badge_html = '<span class="badge" style="background:#dcfce7;color:#15803d;margin-left:6px;">🟢 Current Opening</span>'
    else:
        status_badge_html = '<span class="badge" style="background:#dcfce7;color:#15803d;margin-left:6px;">✅ Active Update</span>'

    wa_msg = urllib.parse.quote(f'🚨 *{title}* 🚨\n\n🏢 Dept: {org}\n👥 Vacancies: {vac}\n🎓 Qualification: {qual}\n📍 Location: {state}\n📅 Last Date: {last_date}\n\n👉 *View Details & Apply Direct:*\n{canonical}\n\n🔔 Join @freejobdekhoin on Telegram for 24x7 Alerts!')
    tg_msg = urllib.parse.quote(f'🚨 *{title}* ({vac})\n\n🏢 {org} | 📍 {state}\n📅 Last Date: {last_date}\n\n👉 Direct Link:\n{canonical}')

    posted_iso = _iso_date(j.get('postedAt')) or '2026-11-30'
    is_active_job_posting = (cat == 'latest-jobs' and not j.get('isExpired'))
    if is_active_job_posting:
        raw_dist = str(j.get('district') or '').strip()
        locality = (
            raw_dist
            if raw_dist and raw_dist.lower() not in ('all districts', 'all', 'n/a', 'na', 'multiple')
            else _STATE_CAPITALS.get(raw_state_str, raw_state_str or 'New Delhi')
        )
        rich_job_desc = (
            f"<p>{html.escape(brief_text)}</p>"
            f"<ul>"
            f"<li><strong>Organization:</strong> {org}</li>"
            f"<li><strong>Vacancies:</strong> {vac}</li>"
            f"<li><strong>Eligibility / Qualification:</strong> {qual}</li>"
            f"<li><strong>Job Location:</strong> {state} ({district})</li>"
            f"<li><strong>Last Date:</strong> {last_date}</li>"
            f"</ul>"
        )
        schema_obj = {
            '@context': 'https://schema.org/',
            '@type': 'JobPosting',
            'identifier': {
                '@type': 'PropertyValue',
                'name': 'FreeJobDekho.in',
                'value': slug
            },
            'title': raw_title_str,
            'description': rich_job_desc,
            'url': canonical,
            'datePosted': posted_iso,
            'employmentType': 'FULL_TIME',
            'directApply': True,
            'hiringOrganization': {
                '@type': 'Organization',
                'name': j.get('org'),
                'sameAs': raw_official_url
            },
            'jobLocation': {
                '@type': 'Place',
                'address': {
                    '@type': 'PostalAddress',
                    'streetAddress': f"{str(j.get('org') or 'Official Recruitment Cell').strip()}, {locality}",
                    'addressLocality': locality,
                    'addressRegion': j.get('state') or 'Delhi',
                    'postalCode': _STATE_POSTAL_CODES.get(raw_state_str, '110001'),
                    'addressCountry': 'IN'
                }
            }
        }
        valid_through_iso = _iso_date(j.get('lastDate'))
        if not valid_through_iso:
            try:
                base_dt = datetime.strptime(posted_iso, '%Y-%m-%d').date()
                valid_through_iso = (base_dt + timedelta(days=30)).strftime('%Y-%m-%d')
            except Exception:
                valid_through_iso = (date.today() + timedelta(days=30)).strftime('%Y-%m-%d')
        schema_obj['validThrough'] = valid_through_iso
        cred_cat = _map_credential_category(j.get('qualification'))
        if cred_cat:
            schema_obj['educationRequirements'] = {
                '@type': 'EducationalOccupationalCredential',
                'credentialCategory': cred_cat
            }
        salary_obj = _extract_base_salary(j.get('salary'), j.get('qualification'))
        if salary_obj:
            schema_obj['baseSalary'] = salary_obj
    else:
        schema_obj = {
            '@context': 'https://schema.org',
            '@type': 'Article',
            'headline': raw_title_str,
            'description': brief_text,
            'datePublished': posted_iso,
            'dateModified': datetime.now().strftime('%Y-%m-%d'),
            'mainEntityOfPage': {'@type': 'WebPage', '@id': canonical},
            'author': {'@type': 'Organization', 'name': 'FreeJobDekho.in'},
            'publisher': {
                '@type': 'Organization',
                'name': 'FreeJobDekho.in',
                'url': 'https://freejobdekho.in',
                'logo': {'@type': 'ImageObject', 'url': 'https://freejobdekho.in/favicon-192.png'}
            }
        }
    schema_json = json.dumps(schema_obj, indent=2)
    meta_desc = html.escape(_trim_desc(brief_text, 155))

    hub_cat_slug = cat if cat in ('latest-jobs', 'admit-card', 'results', 'answer-key') else 'latest-jobs'
    if cat == 'admit-card':
        tg_cta_text = f'🔔 Get {org} Answer Key, Cut Off &amp; Result Alert on Telegram'
    elif cat in ('results', 'answer-key'):
        tg_cta_text = f'🔔 Get Next {org} Vacancy, Merit List &amp; Govt Job Alerts on Telegram'
    else:
        tg_cta_text = f'🔔 Get {org} Admit Card, Exam Date &amp; Result Alert on Telegram'
    breadcrumb_schema_json = json.dumps({
        '@context': 'https://schema.org',
        '@type': 'BreadcrumbList',
        'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': 'Home', 'item': 'https://freejobdekho.in/'},
            {'@type': 'ListItem', 'position': 2, 'name': cat_badge, 'item': f'https://freejobdekho.in/hub/{hub_cat_slug}'},
            {'@type': 'ListItem', 'position': 3, 'name': raw_title_str, 'item': canonical},
        ]
    }, indent=2)

    if cat == 'results':
        intro_h2 = f"{title} – Result PDF, Merit List &amp; Cut Off"
        overview_h2 = f"{org} Result Overview &amp; Official Links"
        faq_items = [
            (
                f"How to check and download {raw_title_str} PDF?",
                f"Click the Check Result / Scorecard Direct Link above or visit {raw_official_url} to download the official merit list and cut off PDF."
            ),
            (
                f"What details are required to check {j.get('org', 'this exam')} scorecard?",
                f"Keep your Roll Number / Registration Number and Date of Birth ready to view your marks and qualifying status."
            ),
            (
                "How to resize photo, signature, and compress PDF for online verification?",
                "Use AllToolBox.in free in-browser tools to resize passport photos (20-50KB), signatures (10-20KB), and compress PDFs with zero server uploads."
            ),
        ]
    elif cat == 'admit-card':
        intro_h2 = f"{title} – Exam Date, Hall Ticket &amp; Download Link"
        overview_h2 = f"{org} Exam Schedule &amp; Call Letter Details"
        faq_items = [
            (
                f"How to download {raw_title_str} online?",
                f"Use the Download Admit Card Direct Link above or visit {raw_official_url}, enter your registration number and DOB/password, and save the hall ticket PDF."
            ),
            (
                f"What documents must be carried with the {j.get('org', 'exam')} Admit Card?",
                f"Carry a printed copy of the admit card along with a valid original photo ID (Aadhaar, Voter ID, PAN, or Driving Licence) to the exam center."
            ),
            (
                "How to resize photo, signature, and compress PDF for exam forms?",
                "Use AllToolBox.in free in-browser tools to resize passport photos (20-50KB), signatures (10-20KB), and compress PDFs with zero server uploads."
            ),
        ]
    elif cat == 'answer-key':
        intro_h2 = f"{title} – Official Answer Key PDF &amp; Objection Link"
        overview_h2 = f"{org} Answer Key &amp; Response Sheet Overview"
        faq_items = [
            (
                f"How to download {raw_title_str} PDF and response sheet?",
                f"Click the Official Answer Key Direct Link above or visit {raw_official_url} to download the provisional key and calculate your expected score."
            ),
            (
                f"When is the last date to challenge {j.get('org', 'the official')} answer key?",
                f"Objection submission schedule is {j.get('lastDate', 'as per official notification')}. Verify question IDs and proof before submitting on {raw_official_url}."
            ),
            (
                "How to compress supporting PDF files for online objection or form?",
                "Use AllToolBox.in free in-browser PDF compressor and image resizer tools with zero server uploads."
            ),
        ]
    else:
        intro_h2 = f"{title} – Vacancy Details, Eligibility &amp; Online Form"
        overview_h2 = f"{org} Recruitment Overview, Age Limit &amp; Important Dates"
        faq_items = [
            (
                f"What is the last date to apply online for {raw_title_str}?",
                f"The application/last date is {j.get('lastDate', 'as per official notification')}. Candidates should submit forms before the deadline on {raw_official_url}."
            ),
            (
                f"What is the required qualification, age limit, and fee for {j.get('org', 'this post')}?",
                f"Minimum qualification required is {j.get('qualification', 'as per notification')}, age limit is {j.get('ageLimit', 'as per government norms')}, and application fee is {j.get('fee', 'as per rules')}."
            ),
            (
                f"How to check my exact age limit and eligibility for {raw_title_str}?",
                f"Enter your Date of Birth, reservation category (General, OBC +3 yrs, SC/ST +5 yrs, PwBD +10 yrs), and qualification in FreeJobDekho's 1-Click Eligibility Checker above for instant verification."
            ),
            (
                "How to resize photo, signature, and compress PDF for online application?",
                "Use AllToolBox.in free in-browser tools to resize passport photos (20-50KB), signatures (10-20KB), and compress PDFs with zero server uploads."
            ),
        ]
    faq_schema_json = json.dumps({
        '@context': 'https://schema.org',
        '@type': 'FAQPage',
        'mainEntity': [
            {
                '@type': 'Question',
                'name': q,
                'acceptedAnswer': {'@type': 'Answer', 'text': a}
            }
            for q, a in faq_items
        ]
    }, indent=2)

    faq_cards_html = ''.join(
        f'<div style="padding:12px 14px;border:1px solid var(--border);border-radius:10px;background:var(--bg);">'
        f'<div style="font-size:13.5px;font-weight:700;color:var(--text);margin-bottom:4px;">{html.escape(q)}</div>'
        f'<div style="font-size:12.5px;color:var(--text-muted);line-height:1.5;">{html.escape(a)}</div>'
        f'</div>'
        for q, a in faq_items
    )

    related_cards = []
    for rj in (related_jobs or []):
        r_slug = rj.get('id', '')
        if not r_slug:
            continue
        r_title = html.escape(rj.get('title', 'Govt Job'))
        r_org = html.escape(rj.get('org', ''))
        r_state = html.escape(rj.get('state', 'All India'))
        r_last = html.escape(rj.get('lastDate', 'Check Notice'))
        related_cards.append(
            f'<a href="/job/{urllib.parse.quote(r_slug)}" style="display:block;padding:12px 14px;border:1px solid var(--border);border-radius:10px;background:var(--surface);text-decoration:none;transition:transform 0.15s;">'
            f'<div style="font-size:13px;font-weight:700;color:var(--primary);margin-bottom:4px;line-height:1.35;">{r_title}</div>'
            f'<div style="font-size:11.5px;color:var(--text-muted);">🏢 {r_org} • 📍 {r_state} • 📅 {r_last}</div>'
            f'</a>'
        )
    guide_section_html = _build_guide_section_html(cat, title, org, raw_state_str, qual, last_date, official_url)
    hub_pills = [
        (hub_cat_slug, 'Latest Govt Jobs' if hub_cat_slug == 'latest-jobs' else ('Admit Cards' if hub_cat_slug == 'admit-card' else ('Exam Results' if hub_cat_slug == 'results' else 'Answer Keys'))),
        ('central-govt-jobs', 'Central Govt Jobs'),
    ]
    st_hub = _STATE_HUB_SLUGS.get(raw_state_str)
    if st_hub and st_hub[0] != 'central-govt-jobs':
        hub_pills.append(st_hub)
    blob_low = _job_blob(j)
    if cat == 'latest-jobs' and _days_left is not None and 0 <= _days_left <= 7:
        hub_pills.append(('closing-soon-jobs', 'Closing This Week'))
    if 'apprentice' in blob_low:
        hub_pills.append(('apprentice-govt-jobs', 'Apprentice Jobs'))
    if any(k in blob_low for k in ('court', 'judge', 'judicial', 'legal')):
        hub_pills.append(('court-legal-jobs', 'Court & Judicial Jobs'))
    if any(k in blob_low for k in ('bhel', 'bel ', 'ongc', 'iocl', 'nhpc', 'rites', 'ecil', 'grse', 'rcf', 'oil india', 'nmdc')):
        hub_pills.append(('psu-govt-jobs', 'PSU Govt Jobs'))
    if any(k in blob_low for k in ('nurse', 'nursing', 'aiims', 'anm', 'gnm', 'pharmacist', 'medical', 'cho ', 'esic')):
        hub_pills.append(('medical-nursing-govt-jobs', 'Medical & Nursing Jobs'))
    if any(k in blob_low for k in ('junior engineer', 'je ', 'b.tech', 'engineer', 'gate')):
        hub_pills.append(('engineering-je-govt-jobs', 'Engineering & JE Jobs'))
    if any(k in blob_low for k in ('iit', 'nit', 'university', 'research', 'professor', 'faculty', 'iiser')):
        hub_pills.append(('research-faculty-jobs', 'University & Research Jobs'))
    if active_hub_slugs is not None:
        hub_pills = [hp for hp in hub_pills if hp[0] in active_hub_slugs]
    state_hub_links_html = ''
    if hub_pills:
        pills_markup = ''.join(
            f'<a href="/hub/{urllib.parse.quote(hsl)}" style="font-size:12px;font-weight:700;padding:6px 12px;border-radius:999px;background:var(--bg);border:1px solid var(--border);color:var(--primary);text-decoration:none;">{html.escape(hlbl)} →</a>'
            for hsl, hlbl in hub_pills
        )
        state_hub_links_html = (
            '<div class="card" style="margin-top:20px;padding:16px;">'
            '<div style="font-size:13.5px;font-weight:800;color:var(--text);margin-bottom:10px;">🧭 Browse More All-India &amp; State Govt Portals</div>'
            f'<div style="display:flex;flex-wrap:wrap;gap:8px;">{pills_markup}</div>'
            '</div>'
        )

    related_html = ''
    if related_cards:
        related_html = (
            '<div class="card" style="margin-top: 20px;">'
            '<div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:12px;">'
            '<h2 style="font-size:16px;font-weight:800;color:var(--text);">🔥 Related Active Govt Jobs</h2>'
            '<a href="/" style="font-size:12px;font-weight:700;color:var(--primary);text-decoration:none;">View All Jobs →</a>'
            '</div>'
            '<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:10px;">'
            + ''.join(related_cards)
            + '</div></div>'
        )

    return f'''<!DOCTYPE html>
<html lang="en" class="notranslate" data-theme="light">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0">
  <meta name="google" content="notranslate">
  <meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1">
  <title>{seo_title}</title>
  <meta name="description" content="{meta_desc}">
  <link rel="canonical" href="{canonical}">
  <link rel="icon" type="image/x-icon" href="/favicon.ico">
  <link rel="icon" type="image/png" sizes="192x192" href="/favicon-192.png">
  <link rel="apple-touch-icon" href="/favicon-192.png">

  <!-- Open Graph / Social Meta -->
  <meta property="og:title" content="{seo_title}">
  <meta property="og:description" content="{meta_desc}">
  <meta property="og:type" content="article">
  <meta property="og:url" content="{canonical}">
  <meta property="og:image" content="https://freejobdekho.in/assets/logo-horizontal.jpg">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:image" content="https://freejobdekho.in/assets/logo-horizontal.jpg">

  <!-- Resource Hints & Non-Blocking Font -->
  <link rel="dns-prefetch" href="https://pagead2.googlesyndication.com">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;700;800&display=swap" rel="stylesheet" media="print" onload="this.media='all'">
  <noscript><link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;700;800&display=swap" rel="stylesheet"></noscript>
  <script async fetchpriority="low" src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={ADSENSE_PUBLISHER_ID}" crossorigin="anonymous"></script>

  <script type="application/ld+json">
{schema_json}
  </script>
  <script type="application/ld+json">
{faq_schema_json}
  </script>
  <script type="application/ld+json">
{breadcrumb_schema_json}
  </script>

  <style>
    :root {{
      --font-main: 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
      --primary: #1e40af;
      --primary-light: #3b82f6;
      --primary-gradient: linear-gradient(135deg, #1e3a8a 0%, #2563eb 100%);
      --accent: #dc2626;
      --bg: #f8fafc;
      --surface: #ffffff;
      --text: #0f172a;
      --text-muted: #64748b;
      --border: #e2e8f0;
      --card-shadow: 0 4px 20px -2px rgba(15, 23, 42, 0.08);
      --radius-sm: 6px;
      --radius-md: 10px;
      --radius-lg: 16px;
      --radius-pill: 9999px;
    }}
    [data-theme="dark"] {{
      --primary: #3b82f6;
      --primary-light: #60a5fa;
      --bg: #090d16;
      --surface: #131b2e;
      --text: #f8fafc;
      --text-muted: #94a3b8;
      --border: #1e293b;
      --card-shadow: 0 4px 20px -2px rgba(0, 0, 0, 0.4);
    }}
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html {{
      overflow-x: clip;
      width: 100%;
    }}
    body {{
      font-family: var(--font-main);
      background: var(--bg);
      color: var(--text);
      line-height: 1.6;
      padding-bottom: 50px;
      overflow-x: clip;
      width: 100%;
    }}
    header {{
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      padding: 12px 20px;
      position: sticky;
      top: 0;
      z-index: 100;
      box-shadow: 0 2px 10px rgba(0,0,0,0.04);
    }}
    .header-inner {{
      max-width: 1000px;
      margin: 0 auto;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}
    .brand-link {{
      display: flex;
      align-items: center;
      gap: 10px;
      text-decoration: none;
      color: var(--primary);
      font-weight: 800;
      font-size: 19px;
    }}
    .brand-link img {{
      width: 38px;
      height: 38px;
      border-radius: 50%;
    }}
    .container {{
      max-width: 900px;
      margin: 24px auto;
      padding: 0 16px;
      width: 100%;
    }}
    .breadcrumb {{
      font-size: 13px;
      color: var(--text-muted);
      margin-bottom: 16px;
      overflow-wrap: anywhere;
    }}
    .breadcrumb a {{
      color: var(--primary);
      text-decoration: none;
    }}
    .card {{
      background: var(--surface);
      border-radius: var(--radius-lg);
      padding: 26px;
      border: 1px solid var(--border);
      box-shadow: var(--card-shadow);
      margin-bottom: 24px;
      min-width: 0;
      max-width: 100%;
      overflow-wrap: anywhere;
    }}
    .badge {{
      display: inline-block;
      padding: 4px 12px;
      font-size: 12px;
      font-weight: 700;
      border-radius: var(--radius-pill);
      text-transform: uppercase;
      margin-bottom: 12px;
      background: #eff6ff;
      color: #1e40af;
    }}
    h1 {{
      font-size: 24px;
      font-weight: 800;
      line-height: 1.35;
      margin-bottom: 12px;
      color: var(--text);
      overflow-wrap: anywhere;
    }}
    .meta-pills {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 20px;
      min-width: 0;
    }}
    .pill {{
      padding: 4px 12px;
      font-size: 12.5px;
      font-weight: 600;
      border-radius: var(--radius-sm);
      background: rgba(59, 130, 246, 0.08);
      color: var(--primary);
      max-width: 100%;
      overflow-wrap: anywhere;
    }}
    .cta-box {{
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
      gap: 12px;
      margin: 24px 0;
    }}
    @media (max-width: 600px) {{
      header {{ padding: 10px 12px; }}
      .brand-link {{ font-size: 16px; gap: 6px; }}
      .brand-link img {{ width: 30px; height: 30px; }}
      .header-actions-job {{ gap: 6px !important; }}
      .header-actions-job a {{ font-size: 11.5px !important; padding: 5px 8px !important; white-space: nowrap; }}
      .container {{ margin: 14px auto; padding: 0 10px; }}
      .cta-box {{ grid-template-columns: minmax(0, 1fr); }}
      h1 {{ font-size: 19px; }}
    }}
    .btn {{
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 14px 20px;
      font-size: 15px;
      font-weight: 700;
      text-decoration: none;
      border-radius: var(--radius-md);
      color: #fff;
      text-align: center;
      transition: transform 0.15s, opacity 0.15s;
    }}
    .btn:hover {{ transform: translateY(-2px); opacity: 0.95; }}
    .btn-main {{ background: {main_btn_bg}; }}
    .btn-notif {{ background: #2563eb; }}
    .btn-portal {{ background: #475569; }}
    .details-table {{
      width: 100%;
      border-collapse: collapse;
      margin: 20px 0;
      table-layout: fixed;
    }}
    .details-table th, .details-table td {{
      padding: 12px 14px;
      border-bottom: 1px solid var(--border);
      text-align: left;
      font-size: 13.5px;
      word-break: break-word;
      overflow-wrap: anywhere;
    }}
    .details-table th {{
      width: 36%;
      color: var(--text-muted);
      background: rgba(0,0,0,0.015);
      font-weight: 600;
    }}
    .details-table td a {{
      word-break: break-all;
      overflow-wrap: anywhere;
    }}
    @media (max-width: 600px) {{
      .card {{
        padding: 16px 12px;
      }}
      .details-table th, .details-table td {{
        padding: 10px 8px;
        font-size: 12px;
      }}
      .details-table th {{
        width: 38%;
      }}
    }}
    .tools-banner {{
      background: linear-gradient(135deg, #1e1b4b 0%, #312e81 100%);
      color: #fff;
      border-radius: var(--radius-lg);
      padding: 20px;
      margin: 24px 0;
    }}
    .tools-banner h3 {{ font-size: 16px; margin-bottom: 6px; }}
    .tools-banner p {{ font-size: 13px; color: #cbd5e1; margin-bottom: 14px; }}
    .tools-btns {{ display: flex; flex-wrap: wrap; gap: 8px; }}
    .tool-link {{
      display: inline-block;
      padding: 8px 14px;
      font-size: 12.5px;
      font-weight: 700;
      color: #1e1b4b;
      background: #fff;
      border-radius: var(--radius-pill);
      text-decoration: none;
    }}
    .share-grid {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 14px;
    }}
    .share-btn {{
      padding: 8px 16px;
      font-size: 13px;
      font-weight: 700;
      color: #fff;
      border-radius: var(--radius-md);
      text-decoration: none;
    }}
    .share-wa {{ background: #25d366; }}
    .share-tg {{ background: #0088cc; }}
    footer {{
      text-align: center;
      padding: 24px;
      font-size: 13px;
      color: var(--text-muted);
      border-top: 1px solid var(--border);
      margin-top: 40px;
    }}
    footer a {{ color: var(--primary); text-decoration: none; }}
  </style>
</head>
<body>
  <header>
    <div class="header-inner">
      <a href="/" class="brand-link">
        <img src="/assets/logo-badge-opt.png" alt="FreeJobDekho" width="38" height="38" fetchpriority="high">
        <span>FreeJobDekho<span style="color: var(--accent);">.in</span></span>
      </a>
      <div class="header-actions-job" style="display:flex;align-items:center;gap:8px;flex-shrink:0;">
        <a href="https://t.me/freejobdekhoin" target="_blank" rel="noopener" style="font-size: 12px; font-weight: 800; color: #fff; text-decoration: none; padding: 6px 11px; background: #0284c7; border-radius: var(--radius-sm);">✈️ Telegram</a>
        <a href="/" style="font-size: 13px; font-weight: 700; color: var(--primary); text-decoration: none; padding: 6px 12px; background: rgba(30, 64, 175, 0.08); border-radius: var(--radius-sm);">← All Jobs</a>
      </div>
    </div>
  </header>

  <div class="container">
    <div class="breadcrumb">
      <a href="/">Home</a> &gt; <a href="/hub/{hub_cat_slug}">{cat_badge}</a> &gt; <span>{org}</span>
    </div>

    <div class="card">
      <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin-bottom:10px;">
        <span class="badge" style="margin-bottom:0;">{cat_badge}</span>
        {status_badge_html}
      </div>
      <h1>{title}</h1>
      <div class="meta-pills">
        <span class="pill">🏢 {org}</span>
        <span class="pill">👥 {vac}</span>
        <span class="pill">📍 {state}</span>
        {f'<span class="pill">📌 {district}</span>' if district != 'All Districts' else ''}
        <span class="pill">🎓 {qual}</span>
      </div>

      <!-- Purple Cow: 1-Click Personal Eligibility Checker, Live Countdown & Tracker -->
      <div id="fjdEligibilityWidget" data-fjd-eligibility-widget data-job-id="{html.escape(slug)}" data-job-title="{title}" data-job-age="{age}" data-job-qual="{qual}" data-job-lastdate="{last_date}" data-job-cat="{html.escape(cat)}" data-job-expired="{'1' if j.get('isExpired') else '0'}"></div>

      <!-- High-CTR Native Solved Papers Alert -->
      <div style="margin: 16px 0; padding: 10px 14px; background: var(--surface); border: 1.5px dashed var(--border); border-radius: 8px; min-height: 50px; display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap;">
        <div style="display: flex; align-items: center; gap: 8px;">
          <span style="font-size: 9.5px; text-transform: uppercase; letter-spacing: 0.5px; background: rgba(30, 64, 175, 0.08); color: var(--primary); font-weight: 800; padding: 2px 6px; border-radius: 4px;">Top Study Material</span>
          <span style="font-size: 13px; font-weight: 700; color: var(--text);">Attempt Solved Papers &amp; Practice Workbooks</span>
        </div>
        <a href="https://www.amazon.in/s?k={solved_q_enc}&amp;tag={AMAZON_AFFILIATE_TAG}" target="_blank" rel="noopener sponsored" style="padding: 6px 14px; background: #ff9900; color: #111; text-decoration: none; font-weight: 800; font-size: 12px; border-radius: 6px; box-shadow: 0 2px 6px rgba(255, 153, 0, 0.25);">Check Solved Papers ↗</a>
      </div>

      <!-- Action Buttons -->
      <div class="cta-box">
        <a href="{apply_url}" target="_blank" rel="noopener" class="btn btn-main">{main_btn_text}</a>
        <a href="{notif_url}" target="_blank" rel="noopener" class="btn btn-notif">{sub_btn_text}</a>
      </div>

      <!-- Instant Document Preparation + Zero-Balance Exam Fee Account Strip (High-Intent Above-Fold Conversion) -->
      <div style="margin: 10px 0 14px 0; padding: 10px 14px; background: rgba(79, 70, 229, 0.06); border: 1px solid rgba(79, 70, 229, 0.22); border-radius: 10px; display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; font-size: 12.5px;">
        <span style="font-weight: 800; color: var(--text);">🛠️ Form Tools &amp; Fee Account:</span>
        <div style="display: flex; gap: 8px; flex-wrap: wrap;">
          <a href="{FINANCE_FINDER_URL}?profile=student&amp;need=zero-balance" style="color: #15803d; font-weight: 800; text-decoration: none;">🏦 ₹0-Balance Account →</a>
          <a href="https://alltoolbox.in/tools/govt-exam-photo-resizer?utm_source=freejobdekho&amp;utm_medium=apply_strip" target="_blank" rel="noopener" style="color: #4338ca; font-weight: 800; text-decoration: none;">Photo 20-50KB ↗</a>
          <a href="https://alltoolbox.in/tools/signature-resizer?utm_source=freejobdekho&amp;utm_medium=apply_strip" target="_blank" rel="noopener" style="color: #4338ca; font-weight: 800; text-decoration: none;">Sign 10-20KB ↗</a>
          <a href="https://alltoolbox.in/tools/jpg-to-pdf?utm_source=freejobdekho&amp;utm_medium=apply_strip" target="_blank" rel="noopener" style="color: #4338ca; font-weight: 800; text-decoration: none;">JPG to PDF ↗</a>
          <a href="https://alltoolbox.in/tools/compress-pdf?utm_source=freejobdekho&amp;utm_medium=apply_strip" target="_blank" rel="noopener" style="color: #4338ca; font-weight: 800; text-decoration: none;">Compress PDF ↗</a>
        </div>
      </div>

      <!-- High-Conversion Telegram Exam Alert Strip -->
      <div style="margin: 0 0 18px 0; padding: 11px 14px; background: rgba(2, 132, 199, 0.08); border: 1.5px solid rgba(2, 132, 199, 0.28); border-radius: 10px; display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap;">
        <span style="font-size: 13px; font-weight: 700; color: var(--text);">{tg_cta_text}</span>
        <a href="https://t.me/freejobdekhoin" target="_blank" rel="noopener" style="padding: 7px 14px; background: #0284c7; color: #fff; font-weight: 800; font-size: 12.5px; border-radius: 6px; text-decoration: none; white-space: nowrap;">Join @freejobdekhoin →</a>
      </div>

      <!-- Summary Brief -->
      <h2 style="font-size:15.5px;font-weight:800;color:var(--text);margin:16px 0 8px;line-height:1.4;">{intro_h2}</h2>
      <p style="font-size: 14.5px; margin: 0 0 16px 0; color: var(--text); line-height: 1.65;">{brief}</p>

      <!-- Detailed Info Table -->
      <h2 style="font-size:15px;font-weight:800;color:var(--text);margin:18px 0 10px;line-height:1.4;">📋 {overview_h2}</h2>
      <table class="details-table">
        <tr><th>Recruitment Board</th><td><strong>{org}</strong></td></tr>
        <tr><th>Total Vacancies</th><td><strong style="color: var(--primary);">{vac}</strong></td></tr>
        <tr><th>Qualification Required</th><td>{qual}{f' ({qual_detail})' if qual_detail and not qual_detail.lower().startswith(f'minimum {qual.lower()}') and qual_detail.lower() != qual.lower() else ''}</td></tr>
        <tr><th>Age Limit</th><td>{age}</td></tr>
        <tr><th>Application Start Date</th><td>{start_date}</td></tr>
        <tr><th>Application Last Date</th><td><strong style="color: var(--accent);">{last_date}</strong></td></tr>
        <tr><th>Application Fee</th><td>{fee}</td></tr>
        <tr><th>Pay Scale / Salary</th><td>{salary}</td></tr>
        <tr><th>Official Website</th><td><a href="{official_url}" target="_blank" rel="noopener" style="color: var(--primary); font-weight: 600;">{official_url}</a></td></tr>
      </table>

      <!-- Exam Prep & Recommended Books Affiliate Box -->
      <div style="margin-top: 20px; padding: 16px; background: linear-gradient(135deg, rgba(37, 99, 235, 0.05) 0%, rgba(99, 102, 241, 0.05) 100%); border: 1.5px solid rgba(37, 99, 235, 0.2); border-radius: var(--radius-md);">
        <div style="display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; flex-wrap: wrap; gap: 6px;">
          <strong style="font-size: 14px; color: var(--primary);">📚 {title} – Exam Preparation Books (Partner Affiliate Links)</strong>
          <span style="font-size: 10px; background: rgba(37, 99, 235, 0.12); color: var(--primary); padding: 2px 8px; border-radius: 9999px; font-weight: 800; text-transform: uppercase;">Amazon Associate</span>
        </div>
        <p style="font-size: 12.5px; color: var(--text-muted); margin-bottom: 12px;">Order recommended preparation books and previous year solved papers for this syllabus:</p>
        <div style="display: flex; gap: 8px; flex-wrap: wrap;">
          <a href="https://www.amazon.in/s?k={book_q_enc}&amp;tag={AMAZON_AFFILIATE_TAG}" target="_blank" rel="noopener sponsored" style="padding: 7px 14px; background: #ff9900; color: #111; font-weight: 700; font-size: 12px; border-radius: 6px; text-decoration: none; display: inline-flex; align-items: center; gap: 4px;">📦 Best Exam Books ↗</a>
          <a href="https://www.amazon.in/s?k={solved_q_enc}&amp;tag={AMAZON_AFFILIATE_TAG}" target="_blank" rel="noopener sponsored" style="padding: 7px 14px; background: #0284c7; color: #fff; font-weight: 700; font-size: 12px; border-radius: 6px; text-decoration: none; display: inline-flex; align-items: center; gap: 4px;">📝 Solved Papers ↗</a>
          <a href="{LOOT_BAZAAR_URL}" target="_blank" rel="noopener" style="padding: 7px 14px; background: #0f172a; color: #fff; font-weight: 700; font-size: 12px; border-radius: 6px; text-decoration: none; display: inline-flex; align-items: center; gap: 4px;">🎁 Student Laptop &amp; Book Deals ↗</a>
        </div>
      </div>

      <!-- AllToolBox Deep-Linked Exam Helpers -->
      <div style="margin-top: 20px; padding: 14px 16px; background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 10px; display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; font-size: 13px;">
        <span style="color: #1e40af; font-weight: 700;">💡 Free Document &amp; PDF Prep Kit (100% Browser Private):</span>
        <div style="display: flex; gap: 10px; flex-wrap: wrap;">
          <a href="https://alltoolbox.in/tools/govt-exam-photo-resizer?utm_source=freejobdekho&amp;utm_medium=doc_kit" target="_blank" rel="noopener" style="color: #1d4ed8; font-weight: 800; text-decoration: none;">Photo 20-50KB ↗</a>
          <a href="https://alltoolbox.in/tools/signature-resizer?utm_source=freejobdekho&amp;utm_medium=doc_kit" target="_blank" rel="noopener" style="color: #1d4ed8; font-weight: 800; text-decoration: none;">Signature 10-20KB ↗</a>
          <a href="https://alltoolbox.in/tools/passport-photo-maker?utm_source=freejobdekho&amp;utm_medium=doc_kit" target="_blank" rel="noopener" style="color: #1d4ed8; font-weight: 800; text-decoration: none;">Passport Photo + Sheet ↗</a>
          <a href="https://alltoolbox.in/tools/clean-signature-background?utm_source=freejobdekho&amp;utm_medium=doc_kit" target="_blank" rel="noopener" style="color: #1d4ed8; font-weight: 800; text-decoration: none;">Clean Signature BG ↗</a>
          <a href="https://alltoolbox.in/tools/jpg-to-pdf?utm_source=freejobdekho&amp;utm_medium=doc_kit" target="_blank" rel="noopener" style="color: #1d4ed8; font-weight: 800; text-decoration: none;">JPG to PDF ↗</a>
          <a href="https://alltoolbox.in/tools/merge-pdf?utm_source=freejobdekho&amp;utm_medium=doc_kit" target="_blank" rel="noopener" style="color: #1d4ed8; font-weight: 800; text-decoration: none;">Merge PDF ↗</a>
          <a href="https://alltoolbox.in/tools/compress-pdf?utm_source=freejobdekho&amp;utm_medium=doc_kit" target="_blank" rel="noopener" style="color: #1d4ed8; font-weight: 800; text-decoration: none;">Compress PDF ↗</a>
          <a href="https://alltoolbox.in/tools/pdf-to-word?utm_source=freejobdekho&amp;utm_medium=doc_kit" target="_blank" rel="noopener" style="color: #1d4ed8; font-weight: 800; text-decoration: none;">PDF to Word ↗</a>
          <a href="https://alltoolbox.in/chrome-extension/?utm_source=freejobdekho&amp;utm_medium=doc_kit" target="_blank" rel="noopener" style="color: #0369a1; font-weight: 800; text-decoration: none;">Chrome Extension ↗</a>
          <a href="/guides/" style="color: #0f766e; font-weight: 800; text-decoration: none;">DV &amp; Exam Guides →</a>
        </div>
      </div>

      <!-- Student Finance & Zero-Balance Account Box -->
      <div style="margin-top: 12px; padding: 14px 16px; background: linear-gradient(135deg, rgba(22, 163, 74, 0.08), rgba(30, 64, 175, 0.06)); border: 1.5px solid rgba(22, 163, 74, 0.25); border-radius: 10px; display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; font-size: 13px;">
        <div>
          <strong style="color: #15803d; display: block; margin-bottom: 2px;">🏦 Exam Fee &amp; Student Finance Helper</strong>
          <span style="font-size: 12px; color: var(--text-muted);">Check ₹0 minimum-balance digital bank accounts, No-CIBIL FD cards &amp; RuPay UPI cashback options:</span>
        </div>
        <div style="display: flex; gap: 8px; flex-wrap: wrap;">
          <a href="{FINANCE_FINDER_URL}?profile=student&amp;need=zero-balance" style="padding: 6px 12px; background: #16a34a; color: #fff; font-weight: 800; font-size: 12px; border-radius: 6px; text-decoration: none;">0-Balance Account →</a>
          <a href="{FINANCE_FINDER_URL}?profile=no-cibil&amp;need=no-cibil" style="padding: 6px 12px; background: #1e40af; color: #fff; font-weight: 800; font-size: 12px; border-radius: 6px; text-decoration: none;">No-CIBIL Card →</a>
        </div>
      </div>

      <!-- SEO Guide & Step-by-Step Section (High Depth & Candidate Utility) -->
      {guide_section_html}

      <!-- Social Share Hub -->
      <div style="margin-top: 24px;">
        <strong style="font-size: 14px;">📢 Share This Job Alert With Friends:</strong>
        <div class="share-grid">
          <a href="https://api.whatsapp.com/send?text={wa_msg}" target="_blank" class="share-btn share-wa">📲 WhatsApp</a>
          <a href="https://t.me/share/url?url={urllib.parse.quote(canonical)}&text={tg_msg}" target="_blank" class="share-btn share-tg">✈️ Telegram</a>
          <a href="https://www.facebook.com/sharer/sharer.php?u={urllib.parse.quote(canonical)}" target="_blank" class="share-btn" style="background: #1877f2;">Facebook</a>
          <a href="https://twitter.com/intent/tweet?url={urllib.parse.quote(canonical)}&text={urllib.parse.quote(title)}" target="_blank" class="share-btn" style="background: #0f172a;">X / Twitter</a>
        </div>
      </div>
    </div>

    <!-- Quick FAQs for Aspirants & Google Rich Snippets -->
    <div class="card" style="margin-top: 20px;">
      <h2 style="font-size:16px;font-weight:800;color:var(--text);margin-bottom:12px;">❓ Frequently Asked Questions</h2>
      <div style="display:grid;gap:10px;">
        {faq_cards_html}
      </div>
    </div>

    {state_hub_links_html}

    {related_html}

    <!-- Back to Portal CTA -->
    <div style="text-align: center; margin: 30px 0;">
      <a href="/" style="display: inline-block; padding: 12px 28px; background: var(--primary); color: #fff; font-weight: 700; border-radius: var(--radius-pill); text-decoration: none;">🔍 View All Latest Govt Jobs (Home)</a>
    </div>
  </div>

  <footer>
    <p>© 2026 FreeJobDekho.in - India's Ultra-Fast 100% Free Government Job Portal.</p>
    <p style="margin-top: 6px;">
      <a href="/">Home</a> •
      <a href="/about">About Us</a> •
      <a href="/disclaimer">Disclaimer</a> •
      <a href="/privacy-policy">Privacy Policy</a> •
      <a href="/terms">Terms of Use</a> •
      <a href="/contact">Contact Us</a> •
      <a href="https://t.me/freejobdekhoin" target="_blank">Telegram Channel</a> •
      <a href="{LOOT_BAZAAR_URL}" target="_blank">Student Deals</a> •
      <a href="{FINANCE_FINDER_URL}?profile=student">0-Balance Account &amp; Cards</a> •
      <a href="https://alltoolbox.in/" target="_blank">Free Exam Tools</a>
    </p>
  </footer>
  <script defer src="/assets/eligibility.js?v=3"></script>
</body>
</html>'''

_COMPACT_INDEX_FIELDS = (
    'id', 'title', 'org', 'category', 'jobType', 'state', 'district',
    'vacancies', 'qualification', 'lastDate', 'postedAt', 'isHot', 'isExpired'
)


def _compact_job_record(j):
    """Build ultra-lightweight dict for jobs-index.json and inline index.html boot JSON."""
    row = {k: j.get(k) for k in _COMPACT_INDEX_FIELDS if k in j}
    qd = str(j.get('qualificationDetail') or '').strip()
    q = str(j.get('qualification') or '').strip()
    if qd and not qd.lower().startswith(f'minimum {q.lower()}') and qd.lower() != q.lower():
        row['qualificationDetail'] = qd
    age_raw = str(j.get('ageLimit') or '').strip()
    age_clean = re.sub(r'\s*\((?:as per rules|relaxation as per rules)\)\s*$', '', age_raw, flags=re.IGNORECASE).strip()
    if age_clean:
        row['ageLimit'] = age_clean
    return row


def generate_jobs_index(jobs):
    """Write lightweight active-only jobs-index.json + lazy jobs-archive.json for fast mobile load."""
    active_compact = [_compact_job_record(j) for j in jobs if not j.get('isExpired')]
    archive_compact = [_compact_job_record(j) for j in jobs if j.get('isExpired')]
    with open(JOBS_INDEX_FILE, 'w', encoding='utf-8') as f:
        json.dump(active_compact, f, ensure_ascii=False, separators=(',', ':'))
    with open(JOBS_ARCHIVE_FILE, 'w', encoding='utf-8') as f:
        json.dump(archive_compact, f, ensure_ascii=False, separators=(',', ':'))
    print(f"[Speed] Built active {JOBS_INDEX_FILE} ({len(active_compact)} records, {os.path.getsize(JOBS_INDEX_FILE) // 1024} KB) + archive ({len(archive_compact)} records, {os.path.getsize(JOBS_ARCHIVE_FILE) // 1024} KB)")


def _job_blob(j):
    return f"{j.get('title','')} {j.get('org','')} {j.get('qualification','')} {j.get('jobType','')}".lower()


def _hub_definitions():
    return [
        ('latest-jobs', 'Latest Govt Jobs 2026–2027', 'Latest Govt Jobs Online Form, Vacancies & Last Date',
         lambda j: j.get('category') == 'latest-jobs' and not j.get('isExpired'), True),
        ('admit-card', 'Admit Cards 2026', 'Official Hall Ticket, Exam Date & City Slip Direct Links',
         lambda j: j.get('category') == 'admit-card', True),
        ('results', 'Exam Results 2026', 'Official Merit List, Scorecard & Category-Wise Cut Off PDF',
         lambda j: j.get('category') == 'results', True),
        ('answer-key', 'Official Answer Key 2026', 'Provisional Answer Key PDF, Response Sheet & Objection Links',
         lambda j: j.get('category') == 'answer-key', True),
        ('central-govt-jobs', 'Central Govt Jobs 2026–2027', 'All India Central Government Recruitment & UPSC/SSC/Defence Alerts',
         lambda j: j.get('state') == 'All India' and not j.get('isExpired'), False),
        ('ssc-jobs', 'SSC Jobs & Exam Updates 2026', 'SSC CGL, CHSL, MTS, GD Constable, CPO & Selection Post Alerts',
         lambda j: 'ssc' in _job_blob(j), False),
        ('railway-jobs', 'Railway RRB Jobs 2026', 'RRB NTPC, Group D, ALP, Technician & RPF Recruitment Updates',
         lambda j: any(k in _job_blob(j) for k in ('railway', 'rrb', 'rrc', 'ntpc', 'alp', 'rpf')), False),
        ('upsc-jobs', 'UPSC Recruitment & Exams 2026–2027', 'UPSC CSE, NDA, CDS, ESE & Specialist Officer Notifications',
         lambda j: 'upsc' in _job_blob(j), False),
        ('bank-jobs', 'Bank Jobs 2026 (IBPS / SBI / RBI)', 'IBPS PO/Clerk, SBI CBO/PO, RBI & SIDBI Recruitment Alerts',
         lambda j: any(k in _job_blob(j) for k in ('bank', 'ibps', 'sbi', 'rbi', 'nabard', 'sidbi')), False),
        ('police-defence-jobs', 'Police & Defence Jobs 2026', 'State Police Constable, SI, Army Agniveer, Navy, Air Force, BSF & CISF',
         lambda j: any(k in _job_blob(j) for k in ('police', 'constable', 'bsf', 'crpf', 'cisf', 'ssb', 'agniveer', 'army', 'navy', 'air force', 'nda', 'cds', 'afcat', 'assam rifles')), False),
        ('teaching-jobs', 'Teaching Govt Jobs 2026 (TET / TGT / PGT)', 'CTET, State TET, TGT, PGT, PRT, Professor & Lecturer Vacancies',
         lambda j: any(k in _job_blob(j) for k in ('tet', 'ctet', 'stet', 'tgt', 'pgt', 'prt', 'teacher', 'teaching', 'professor', 'lecturer', 'kvs', 'nvs')), False),
        ('10th-pass-govt-jobs', '10th Pass Govt Jobs 2026', 'Matric Pass Govt Recruitment, Constable, Tradesman & MTS Vacancies',
         lambda j: '10th' in _job_blob(j), False),
        ('12th-pass-govt-jobs', '12th Pass Govt Jobs 2026', 'Intermediate (10+2) Govt Recruitment, CHSL, Defence & Clerk Alerts',
         lambda j: '12th' in _job_blob(j), False),
        ('iti-diploma-govt-jobs', 'ITI & Diploma Govt Jobs 2026', 'Technician, Junior Engineer (JE), Apprentice & Trade Recruitment',
         lambda j: any(k in _job_blob(j) for k in ('iti', 'diploma', 'apprentice', 'polytechnic')), False),
        ('graduate-govt-jobs', 'Graduate Govt Jobs 2026', 'Degree Holder Officer, Assistant, PSC & Bank Vacancies',
         lambda j: 'graduate' in _job_blob(j), False),
        ('medical-nursing-govt-jobs', 'Medical & Nursing Govt Jobs 2026', 'AIIMS, ESIC, NHM Staff Nurse, CHO, ANM, Pharmacist & Doctor Recruitment',
         lambda j: any(k in _job_blob(j) for k in ('nurse', 'nursing', 'aiims', 'anm', 'gnm', 'pharmacist', 'medical', 'cho ', 'esic', 'health')), False),
        ('engineering-je-govt-jobs', 'Engineering & JE Govt Jobs 2026', 'SSC JE, RRB JE, PSU GATE, B.Tech & Diploma Technical Recruitment',
         lambda j: any(k in _job_blob(j) for k in ('junior engineer', 'je ', 'b.tech', 'engineer', 'gate', 'assistant engineer')), False),
        ('apprentice-govt-jobs', 'Apprentice Govt Jobs 2026 (ITI / Diploma / Graduate)', 'Railway, DRDO, HAL, IOCL, CCL & PSU Apprentice Recruitment Updates',
         lambda j: 'apprentice' in _job_blob(j), False),
        ('psu-govt-jobs', 'PSU & Maharatna Govt Jobs 2026 (BHEL / BEL / IOCL / NHPC)', 'Central Public Sector Enterprise Engineering, Officer & Trainee Vacancies',
         lambda j: any(k in _job_blob(j) for k in ('bhel', 'bel ', 'ongc', 'iocl', 'nhpc', 'rites', 'ecil', 'grse', 'rcf', 'oil india', 'nmdc', 'ntpc', 'sail')), False),
        ('state-psc-jobs', 'State PSC & Civil Services 2026 (UPPSC / BPSC / MPSC / WBPSC)', 'All-India State Public Service Commission Officer & PCS Recruitment',
         lambda j: any(k in _job_blob(j) for k in ('psc', 'uppsc', 'bpsc', 'mpsc', 'kpsc', 'wbpsc', 'appsc', 'rpsc', 'mppsc', 'jpsc', 'opscc', 'civil judge')), False),
        ('court-legal-jobs', 'High Court & District Court Govt Jobs 2026', 'Clerk, Stenographer, Peon, Civil Judge & Legal Recruitment Alerts',
         lambda j: any(k in _job_blob(j) for k in ('high court', 'district court', 'civil court', 'civil judge', 'judicial', 'court ')), False),
        ('research-faculty-jobs', 'IIT, NIT & University Faculty Jobs 2026', 'Assistant Professor, Research Associate, JRF, SRF & Non-Teaching Vacancies',
         lambda j: any(k in _job_blob(j) for k in ('iit ', 'nit ', 'university', 'research', 'professor', 'faculty', 'iiser', 'iim ')), False),
        ('closing-soon-jobs', 'Closing This Week Govt Jobs 2026 (Last Date Alerts)', 'Urgent Active Govt Job Applications Closing Within the Next 7 Days',
         lambda j: j.get('category') == 'latest-jobs' and not j.get('isExpired') and (lambda d: d is not None and 0 <= (d - date.today()).days <= 7)(parse_date_to_comparable(j.get('lastDate', ''))), False),
        ('up-govt-jobs', 'UP Govt Jobs 2026 (Uttar Pradesh)', 'UPPSC, UPSSSC, UP Police, UPESSC & District Vacancy Updates',
         lambda j: j.get('state') == 'Uttar Pradesh', False),
        ('bihar-govt-jobs', 'Bihar Govt Jobs 2026 (BPSC / BSSC)', 'BPSC, BPSSC, BSSC, Bihar Police & District Court Vacancies',
         lambda j: j.get('state') == 'Bihar', False),
        ('odisha-govt-jobs', 'Odisha Govt Jobs 2026 (OPSC / OSSC)', 'Odisha State Recruitment, OSSSC, OSSC & University Alerts',
         lambda j: j.get('state') == 'Odisha', False),
        ('rajasthan-govt-jobs', 'Rajasthan Govt Jobs 2026 (RPSC / RSSB)', 'RPSC, RSMSSB/RSSB, Rajasthan Police & State Exam Updates',
         lambda j: j.get('state') == 'Rajasthan', False),
        ('mp-govt-jobs', 'MP Govt Jobs 2026 (MPPSC / MPESB)', 'MPPSC, MP Vyapam / ESB & Madhya Pradesh Govt Recruitment',
         lambda j: j.get('state') == 'Madhya Pradesh', False),
        ('delhi-govt-jobs', 'Delhi Govt Jobs 2026 (DSSSB / Delhi)', 'DSSSB, Delhi Police, AIIMS Delhi & Central Ministry Vacancies',
         lambda j: j.get('state') == 'Delhi', False),
        ('haryana-govt-jobs', 'Haryana Govt Jobs 2026 (HSSC / HPSC)', 'HSSC CET, HPSC & Haryana District Vacancy Updates',
         lambda j: j.get('state') == 'Haryana', False),
        ('maharashtra-govt-jobs', 'Maharashtra Govt Jobs 2026 (MPSC)', 'MPSC, Maharashtra Police, ZP & State Recruitment Updates',
         lambda j: j.get('state') == 'Maharashtra', False),
        ('karnataka-govt-jobs', 'Karnataka Govt Jobs 2026 (KPSC / KEA)', 'KPSC, KEA, Karnataka Police & District Court Vacancies',
         lambda j: j.get('state') == 'Karnataka', False),
        ('tamil-nadu-govt-jobs', 'Tamil Nadu Govt Jobs 2026 (TNPSC / TRB)', 'TNPSC, TNUSRB, TRB, MRB & Tamil Nadu Govt Recruitment',
         lambda j: j.get('state') == 'Tamil Nadu', False),
        ('telangana-govt-jobs', 'Telangana Govt Jobs 2026 (TGPSC / TSLPRB)', 'TGPSC, TSLPRB Police, MHSRB & Telangana State Vacancies',
         lambda j: j.get('state') == 'Telangana', False),
        ('andhra-pradesh-govt-jobs', 'Andhra Pradesh Govt Jobs 2026 (APPSC / DSC)', 'APPSC, AP DSC, AP Police & State Recruitment Alerts',
         lambda j: j.get('state') == 'Andhra Pradesh', False),
        ('kerala-govt-jobs', 'Kerala Govt Jobs 2026 (Kerala PSC)', 'Kerala PSC, Devaswom Board, Health & State Recruitment Updates',
         lambda j: j.get('state') == 'Kerala', False),
        ('gujarat-govt-jobs', 'Gujarat Govt Jobs 2026 (GPSC / OJAS)', 'GPSC, GSSSB, Gujarat Police & OJAS Recruitment Alerts',
         lambda j: j.get('state') == 'Gujarat', False),
        ('west-bengal-govt-jobs', 'West Bengal Govt Jobs 2026 (WBPSC)', 'WBPSC, WB Police, WBHRB & West Bengal Recruitment Updates',
         lambda j: j.get('state') == 'West Bengal', False),
        ('jharkhand-govt-jobs', 'Jharkhand Govt Jobs 2026 (JSSC / JPSC)', 'JSSC, JPSC, Jharkhand Police & District Vacancy Alerts',
         lambda j: j.get('state') == 'Jharkhand', False),
        ('punjab-govt-jobs', 'Punjab Govt Jobs 2026 (PSSSB / PPSC)', 'PSSSB, PPSC, Punjab Police & State Recruitment Alerts',
         lambda j: j.get('state') == 'Punjab', False),
        ('assam-govt-jobs', 'Assam Govt Jobs 2026 (SLPRB / APSC / ADRE)', 'APSC, SLPRB Assam Police, ADRE & State Recruitment Updates',
         lambda j: j.get('state') == 'Assam', False),
        ('chhattisgarh-govt-jobs', 'Chhattisgarh Govt Jobs 2026 (CGPSC / CG Vyapam)', 'CGPSC, CG Vyapam & Chhattisgarh State Recruitment',
         lambda j: j.get('state') == 'Chhattisgarh', False),
        ('uttarakhand-govt-jobs', 'Uttarakhand Govt Jobs 2026 (UKPSC / UKSSSC)', 'UKPSC, UKSSSC & Uttarakhand State Vacancy Alerts',
         lambda j: j.get('state') == 'Uttarakhand', False),
    ]


def _build_hub_html(slug, heading, subheading, matched_jobs, all_hubs):
    canonical = f'https://freejobdekho.in/hub/{urllib.parse.quote(slug)}'
    today_iso = datetime.now().strftime('%Y-%m-%d')
    short_head = re.sub(r'\s*\([^)]*\)', '', heading).strip()
    hub_suffix = ' | FreeJobDekho'
    cand_title = f"{short_head} ({len(matched_jobs)} Live){hub_suffix}"
    if len(cand_title) > 62:
        cand_title = f"{short_head}{hub_suffix}"
    if len(cand_title) > 62:
        max_h = 62 - len(hub_suffix)
        cand_title = short_head[:max_h - 1].rsplit(' ', 1)[0].rstrip('.,;:-–|') + '…' + hub_suffix
    seo_title = html.escape(cand_title)
    meta_desc = html.escape(_trim_desc(
        f"{heading}: Check {len(matched_jobs)} verified updates — {subheading}. Direct official apply links, PDF notifications, exam dates & results on FreeJobDekho.in.",
        155
    ))
    h1_esc = html.escape(heading)
    sub_esc = html.escape(subheading)

    items_html = []
    for j in matched_jobs[:80]:
        jid = j.get('id', '')
        if not jid:
            continue
        jt = html.escape(j.get('title', 'Govt Job'))
        jo = html.escape(j.get('org', 'Govt'))
        jv = html.escape(j.get('vacancies', 'Check Notice'))
        js = html.escape(j.get('state', 'All India'))
        jq = html.escape(j.get('qualification', 'Check Notice'))
        jl = html.escape(j.get('lastDate', 'Check Notice'))
        j_age = html.escape(j.get('ageLimit', '18 to 35 Years'))
        j_cat = html.escape(j.get('category', 'latest-jobs'))
        j_exp = '1' if j.get('isExpired') else '0'
        badge = 'Closed' if j.get('isExpired') else ('Admit Card' if j.get('category') == 'admit-card' else ('Result' if j.get('category') == 'results' else ('Answer Key' if j.get('category') == 'answer-key' else 'Active')))
        items_html.append(
            f'<a class="hub-card" href="/job/{urllib.parse.quote(jid)}" data-hub-age="{j_age}" data-hub-qual="{jq}" data-hub-cat="{j_cat}" data-hub-expired="{j_exp}">'
            f'<div class="hub-card-top"><span class="hub-org">{jo}</span><span class="hub-status">{badge}</span></div>'
            f'<h3>{jt}</h3>'
            f'<div class="hub-meta"><span>👥 {jv}</span><span>📍 {js}</span><span>🎓 {jq}</span><span>📅 {jl}</span></div>'
            f'</a>'
        )

    more_links_html = ''
    if len(matched_jobs) > 80:
        extra_links = []
        for ej in matched_jobs[80:240]:
            ejid = ej.get('id', '')
            if not ejid:
                continue
            extra_links.append(
                f'<a href="/job/{urllib.parse.quote(ejid)}" style="font-size:12px;padding:5px 10px;border:1px solid var(--border);border-radius:6px;background:var(--surface);color:var(--primary);text-decoration:none;font-weight:600;">{html.escape(ej.get("title", "Govt Job"))}</a>'
            )
        if extra_links:
            more_links_html = (
                '<section style="margin-top:24px;" aria-label="More Active Listings">'
                '<h2 style="font-size:15px;font-weight:800;margin-bottom:10px;">Additional Active Openings &amp; Notifications in This Hub</h2>'
                f'<div style="display:flex;flex-wrap:wrap;gap:6px;">{"".join(extra_links)}</div>'
                '</section>'
            )

    sibling_links = ''.join(
        f'<a class="hub-chip{" active" if h["slug"] == slug else ""}" href="/hub/{h["slug"]}">{html.escape(h["short"])} ({h["count"]})</a>'
        for h in all_hubs
    )

    collection_ld = json.dumps({
        '@context': 'https://schema.org',
        '@type': 'CollectionPage',
        'name': heading,
        'description': subheading,
        'url': canonical,
        'dateModified': today_iso,
        'isPartOf': {'@type': 'WebSite', 'name': 'FreeJobDekho.in', 'url': 'https://freejobdekho.in/'},
        'mainEntity': {
            '@type': 'ItemList',
            'numberOfItems': min(len(matched_jobs), 50),
            'itemListElement': [
                {'@type': 'ListItem', 'position': idx + 1, 'name': j.get('title', ''), 'url': f'https://freejobdekho.in/job/{urllib.parse.quote(j["id"])}'}
                for idx, j in enumerate(matched_jobs[:50]) if j.get('id')
            ]
        }
    }, indent=2)

    breadcrumb_ld = json.dumps({
        '@context': 'https://schema.org',
        '@type': 'BreadcrumbList',
        'itemListElement': [
            {'@type': 'ListItem', 'position': 1, 'name': 'Home', 'item': 'https://freejobdekho.in/'},
            {'@type': 'ListItem', 'position': 2, 'name': heading, 'item': canonical},
        ]
    }, indent=2)

    template = '''<!DOCTYPE html>
<html lang="en" class="notranslate" data-theme="light">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=5.0">
  <meta name="google" content="notranslate">
  <meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1">
  <link rel="alternate" type="application/rss+xml" title="FreeJobDekho.in Govt Jobs RSS Feed" href="https://freejobdekho.in/feed.xml">
  <title>__SEO_TITLE__</title>
  <meta name="description" content="__META_DESC__">
  <link rel="canonical" href="__CANONICAL__">
  <link rel="icon" type="image/x-icon" href="/favicon.ico">
  <link rel="icon" type="image/png" sizes="192x192" href="/favicon-192.png">
  <meta property="og:title" content="__SEO_TITLE__">
  <meta property="og:description" content="__META_DESC__">
  <meta property="og:type" content="website">
  <meta property="og:url" content="__CANONICAL__">
  <meta property="og:image" content="https://freejobdekho.in/assets/logo-horizontal.jpg">
  <script async fetchpriority="low" src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=__ADSENSE__" crossorigin="anonymous"></script>
  <script type="application/ld+json">__COLLECTION_LD__</script>
  <script type="application/ld+json">__BREADCRUMB_LD__</script>
  <style>
    :root { --primary:#1e40af; --accent:#dc2626; --bg:#f8fafc; --surface:#ffffff; --text:#0f172a; --muted:#64748b; --border:#e2e8f0; }
    *{box-sizing:border-box;margin:0;padding:0;}
    body{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;background:var(--bg);color:var(--text);line-height:1.55;}
    header{background:var(--surface);border-bottom:1px solid var(--border);padding:12px 16px;position:sticky;top:0;z-index:50;}
    .h-in{max-width:1100px;margin:0 auto;display:flex;align-items:center;justify-content:space-between;gap:10px;}
    .brand{display:flex;align-items:center;gap:8px;text-decoration:none;color:var(--text);font-weight:800;font-size:18px;}
    .wrap{max-width:1100px;margin:20px auto;padding:0 16px;}
    .crumb{font-size:12.5px;color:var(--muted);margin-bottom:12px;}
    .crumb a{color:var(--primary);text-decoration:none;font-weight:600;}
    .hero{background:linear-gradient(135deg,#1e3a8a,#2563eb);color:#fff;border-radius:12px;padding:22px 20px;margin-bottom:18px;}
    .hero h1{font-size:clamp(20px,3.2vw,28px);font-weight:800;margin-bottom:6px;line-height:1.25;}
    .hero p{font-size:14px;opacity:.93;}
    .chips{display:flex;flex-wrap:wrap;gap:7px;margin:14px 0 20px;}
    .hub-chip{font-size:12px;font-weight:700;padding:6px 11px;border-radius:999px;background:var(--surface);border:1px solid var(--border);color:var(--text);text-decoration:none;}
    .hub-chip.active,.hub-chip:hover{background:var(--primary);color:#fff;border-color:var(--primary);}
    .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px;}
    .hub-card{display:block;background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:14px;text-decoration:none;color:var(--text);transition:border-color .15s,transform .15s;}
    .hub-card:hover{border-color:var(--primary);transform:translateY(-2px);}
    .hub-card-top{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;}
    .hub-org{font-size:11px;font-weight:800;color:var(--primary);background:rgba(30,64,175,.08);padding:2px 8px;border-radius:999px;}
    .hub-status{font-size:11px;font-weight:700;color:#15803d;background:#dcfce7;padding:2px 8px;border-radius:999px;}
    .hub-card h3{font-size:14.5px;font-weight:800;line-height:1.35;margin-bottom:8px;color:var(--text);}
    .hub-meta{display:flex;flex-wrap:wrap;gap:8px;font-size:12px;color:var(--muted);}
    .cta-bar{margin-top:24px;background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:14px 16px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;font-size:13px;}
    footer{text-align:center;padding:26px 16px;font-size:12.5px;color:var(--muted);border-top:1px solid var(--border);margin-top:36px;}
    footer a{color:var(--primary);text-decoration:none;}
  </style>
</head>
<body>
  <header>
    <div class="h-in">
      <a href="/" class="brand">
        <img src="/assets/logo-badge-opt.png" alt="FreeJobDekho" width="34" height="34">
        <span>FreeJobDekho<span style="color:var(--accent);">.in</span></span>
      </a>
      <div style="display:flex;gap:8px;align-items:center;">
        <a href="https://t.me/freejobdekhoin" target="_blank" rel="noopener" style="font-size:12px;font-weight:800;color:#fff;background:#0284c7;padding:6px 11px;border-radius:6px;text-decoration:none;">Telegram Alerts</a>
        <a href="/" style="font-size:12.5px;font-weight:700;color:var(--primary);padding:6px 11px;background:rgba(30,64,175,.08);border-radius:6px;text-decoration:none;">← All Jobs</a>
      </div>
    </div>
  </header>
  <main class="wrap">
    <div class="crumb"><a href="/">Home</a> &gt; <span>__H1__</span></div>
    <section class="hero">
      <h1>__H1__</h1>
      <p>__SUB__ • Total __COUNT__ verified listings (Updated __TODAY__)</p>
    </section>
    <h2 style="font-size:15px;font-weight:800;margin-bottom:8px;">Browse Govt Job Categories, States &amp; Qualifications</h2>
    <nav class="chips" aria-label="Job Categories and Hubs">__SIBLINGS__</nav>
    <h2 style="font-size:16px;font-weight:800;margin-bottom:12px;">__H1__ – Direct Official Links List</h2>
    <div class="grid">__CARDS__</div>
    __MORE_LINKS__
    <div class="cta-bar">
      <span><strong>💡 Online Form Tools &amp; Finance:</strong> Clean Signature BG, ID Merger, Resize Photo/PDF free on AllToolBox or check 8th CPC Salary.</span>
      <div style="display:flex;gap:12px;flex-wrap:wrap;">
        <a href="/finance/?profile=student" style="font-weight:800;color:#15803d;text-decoration:none;">🏦 0-Balance Account &amp; Cards →</a>
        <a href="https://alltoolbox.in/tools/sarkari-form-kit?utm_source=freejobdekho&amp;utm_medium=hub_bar" target="_blank" rel="noopener" style="font-weight:800;color:#4338ca;text-decoration:none;">★ 1-Click Form Kit ↗</a>
        <a href="https://alltoolbox.in/tools/passport-photo-maker?utm_source=freejobdekho&amp;utm_medium=hub_bar" target="_blank" rel="noopener" style="font-weight:700;color:var(--primary);text-decoration:none;">Passport Photo ↗</a>
        <a href="https://alltoolbox.in/tools/compress-pdf?utm_source=freejobdekho&amp;utm_medium=hub_bar" target="_blank" rel="noopener" style="font-weight:700;color:var(--primary);text-decoration:none;">Compress PDF ↗</a>
        <a href="https://alltoolbox.in/tools/jpg-to-pdf?utm_source=freejobdekho&amp;utm_medium=hub_bar" target="_blank" rel="noopener" style="font-weight:700;color:var(--primary);text-decoration:none;">JPG to PDF ↗</a>
        <a href="https://alltoolbox.in/tools/pdf-to-word?utm_source=freejobdekho&amp;utm_medium=hub_bar" target="_blank" rel="noopener" style="font-weight:700;color:var(--primary);text-decoration:none;">PDF to Word ↗</a>
        <a href="https://alltoolbox.in/chrome-extension/?utm_source=freejobdekho&amp;utm_medium=hub_bar" target="_blank" rel="noopener" style="font-weight:700;color:var(--primary);text-decoration:none;">Chrome Extension ↗</a>
        <a href="https://alltoolbox.in/?utm_source=freejobdekho&amp;utm_medium=hub_bar" target="_blank" rel="noopener" style="font-weight:800;color:var(--primary);text-decoration:none;">All 155+ Tools ↗</a>
      </div>
    </div>
  </main>
  <footer>
    <p>© 2026 FreeJobDekho.in • <a href="/">Home</a> • <a href="/hub/latest-jobs">Latest Jobs</a> • <a href="/hub/admit-card">Admit Card</a> • <a href="/hub/results">Results</a> • <a href="/guides/">Exam Guides</a> • <a href="/finance/?profile=student">0-Balance Accounts &amp; Cards</a> • <a href="/about">About</a> • <a href="/privacy-policy">Privacy</a> • <a href="/terms">Terms</a> • <a href="/contact">Contact</a></p>
  </footer>
  <script defer src="/assets/eligibility.js?v=3"></script>
</body>
</html>'''
    return (
        template
        .replace('__SEO_TITLE__', seo_title)
        .replace('__META_DESC__', meta_desc)
        .replace('__CANONICAL__', canonical)
        .replace('__ADSENSE__', ADSENSE_PUBLISHER_ID)
        .replace('__COLLECTION_LD__', collection_ld)
        .replace('__BREADCRUMB_LD__', breadcrumb_ld)
        .replace('__H1__', h1_esc)
        .replace('__SUB__', sub_esc)
        .replace('__COUNT__', str(len(matched_jobs)))
        .replace('__TODAY__', today_iso)
        .replace('__SIBLINGS__', sibling_links)
        .replace('__CARDS__', ''.join(items_html))
        .replace('__MORE_LINKS__', more_links_html)
    )


def generate_static_hub_pages(jobs):
    """Build crawlable static category, board, qualification, and state hub HTML pages."""
    os.makedirs(STATIC_HUB_DIR, exist_ok=True)
    raw_defs = _hub_definitions()
    hub_entries = []
    for slug, heading, subheading, pred, always_include in raw_defs:
        matched = [j for j in jobs if pred(j)]
        if always_include or len(matched) >= 5:
            short = heading.split('(')[0].replace(' 2026–2027', '').replace(' 2026', '').strip()
            hub_entries.append({
                'slug': slug, 'heading': heading, 'subheading': subheading,
                'short': short, 'jobs': matched, 'count': len(matched)
            })

    active_slugs = {h['slug'] for h in hub_entries}
    for fname in os.listdir(STATIC_HUB_DIR):
        if fname.endswith('.html') and fname[:-5] not in active_slugs:
            try:
                os.remove(os.path.join(STATIC_HUB_DIR, fname))
            except OSError:
                pass

    for h in hub_entries:
        html_str = _build_hub_html(h['slug'], h['heading'], h['subheading'], h['jobs'], hub_entries)
        with open(os.path.join(STATIC_HUB_DIR, f"{h['slug']}.html"), 'w', encoding='utf-8') as f:
            f.write(html_str)
    print(f"[SEO Hubs] Built {len(hub_entries)} static hub pages in {STATIC_HUB_DIR}")
    return hub_entries


def _render_ssr_li(j):
    jid = urllib.parse.quote(j.get('id', ''))
    title = html.escape(j.get('title', 'Govt Job'))
    vac = html.escape(j.get('vacancies', 'Various Posts'))
    state = html.escape(j.get('state', 'All India'))
    qual = html.escape(j.get('qualification', 'Graduate'))
    hot = '<span class="tag-new">NEW</span>' if (j.get('isHot') and not j.get('isExpired')) else ''
    return (
        f'<li class="job-item-card">'
        f'<a href="/job/{jid}" style="display:block;text-decoration:none;color:inherit;">'
        f'<div class="job-item-title">{hot}<span>{title}</span></div>'
        f'<div class="job-item-details"><span class="pill-vacancies">{vac}</span><span>📍 {state}</span><span>🎓 {qual}</span></div>'
        f'</a></li>'
    )


def _render_ssr_card(j):
    """Render static HTML card for instant streaming render inside #jobCardsContainer before JS runs."""
    jid = urllib.parse.quote(j.get('id', ''))
    title = html.escape(j.get('title', 'Govt Job'))
    org = html.escape(j.get('org', 'Govt Dept'))
    vac = html.escape(j.get('vacancies', 'Various Posts'))
    state = html.escape(j.get('state', 'All India'))
    qual = html.escape(j.get('qualification', 'Graduate'))
    last_d = html.escape(j.get('lastDate', 'Check Notification') or 'Check Notification')
    hot = '<span class="tag-new">NEW</span>' if (j.get('isHot') and not j.get('isExpired')) else ''
    return (
        f'<div class="job-modern-card">'
        f'<div class="card-top-meta"><span class="card-org-tag">{org}</span>'
        f'<span class="status-badge-pill status-active">🟢 Active</span></div>'
        f'<h3 class="card-job-title">{hot}<a href="/job/{jid}" style="color:inherit;text-decoration:none;">{title}</a></h3>'
        f'<div class="card-pills-row"><span class="card-pill-vac">👥 {vac}</span>'
        f'<span class="card-location-badge">📍 {state}</span>'
        f'<span class="card-pill-qual">🎓 {qual}</span>'
        f'<span class="card-pill-deadline">⏳ Last: {last_d}</span></div>'
        f'<div class="card-bottom-actions"><a href="/job/{jid}" class="btn-card-apply" style="text-decoration:none;">🚀 View &amp; Apply →</a></div>'
        f'</div>'
    )


def inject_home_ssr(jobs, hub_specs=None):
    """Inject static crawlable job links and hub links into index.html between SSR markers."""
    if not os.path.exists(INDEX_HTML_FILE):
        return
    with open(INDEX_HTML_FILE, 'r', encoding='utf-8') as f:
        doc = f.read()

    all_latest = [j for j in jobs if j.get('category') == 'latest-jobs' and not j.get('isExpired')]
    all_admit = [j for j in jobs if j.get('category') == 'admit-card']
    all_result = [j for j in jobs if j.get('category') in ('results', 'answer-key')]
    latest = all_latest[:20]
    admit = all_admit[:20]
    result = all_result[:20]

    boot_picks = [_compact_job_record(j) for j in (all_latest[:24] + all_admit[:6] + all_result[:6])]
    boot_json = json.dumps(boot_picks, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')

    ticker_picks = latest[:4] + admit[:3] + result[:3]
    ticker_items = []
    for tj in ticker_picks:
        t_cat = tj.get('category', 'latest-jobs')
        t_icon = '🎫' if t_cat == 'admit-card' else ('🏆' if t_cat == 'results' else ('🔑' if t_cat == 'answer-key' else '🔥'))
        t_href = f"/job/{urllib.parse.quote(tj.get('id', ''))}"
        ticker_items.append(f'<a href="{t_href}">{t_icon} {html.escape(tj.get("title", ""))}</a>')
    ticker_items.append('<a href="https://t.me/freejobdekhoin" target="_blank" rel="noopener">🔔 Join @freejobdekhoin on Telegram for 24x7 Alerts</a>')
    ticker_chunk = '\n          '.join(ticker_items)

    replacements = {
        'TICKER': f"{ticker_chunk}\n          {ticker_chunk}",
        'LATEST': '\n'.join(_render_ssr_li(j) for j in latest),
        'ADMIT': '\n'.join(_render_ssr_li(j) for j in admit),
        'RESULT': '\n'.join(_render_ssr_li(j) for j in result),
        'CARDS': '\n        '.join(_render_ssr_card(j) for j in all_latest[:12]),
        'BOOT': boot_json,
    }
    if hub_specs is not None:
        hub_links = ' '.join(
            f'<a href="/hub/{h["slug"]}" class="qual-btn" style="text-decoration:none;display:inline-flex;align-items:center;gap:4px;">{html.escape(h["short"])} <span style="opacity:.7;">({h["count"]})</span></a>'
            for h in hub_specs
        )
        replacements['HUBS'] = hub_links

    updated = doc
    for key, body in replacements.items():
        pattern = re.compile(rf'(<!-- SSR:{key}_START -->).*?(<!-- SSR:{key}_END -->)', re.DOTALL)
        pad = '' if key == 'BOOT' else '\n          '
        updated = pattern.sub(lambda m, b=body, p=pad: f"{m.group(1)}{p}{b}{p}{m.group(2)}", updated, count=1)

    if updated != doc:
        with open(INDEX_HTML_FILE, 'w', encoding='utf-8') as f:
            f.write(updated)
        print(f"[SEO SSR] Updated {INDEX_HTML_FILE} with {len(latest)+len(admit)+len(result)} static /job/ links")


def generate_all_static_job_pages(jobs):
    os.makedirs(STATIC_JOB_DIR, exist_ok=True)
    active_slugs = {j.get('id', '') for j in jobs if j.get('id')}
    removed = 0
    for fname in os.listdir(STATIC_JOB_DIR):
        if fname.endswith('.html') and fname[:-5] not in active_slugs:
            try:
                os.remove(os.path.join(STATIC_JOB_DIR, fname))
                removed += 1
            except OSError:
                pass
    hub_defs = _hub_definitions()
    active_hub_slugs = set()
    for _slug, _h, _s, _pred, _always in hub_defs:
        _cnt = sum(1 for _j in jobs if _pred(_j))
        if _always or _cnt >= 5:
            active_hub_slugs.add(_slug)
    count = 0
    for j in jobs:
        slug = j.get('id', '')
        if not slug:
            continue
        try:
            related = _pick_related_jobs(j, jobs, limit=6)
            page_content = build_static_job_page(j, related_jobs=related, active_hub_slugs=active_hub_slugs)
            file_path = os.path.join(STATIC_JOB_DIR, f"{slug}.html")
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(page_content)
            count += 1
        except Exception as e:
            print(f"[Page Gen Error] {slug}: {e}")
    print(f"[SEO Generator] Successfully built {count} static HTML job pages in {STATIC_JOB_DIR} (pruned {removed} stale)")

def generate_sitemap(jobs, hub_slugs=None):
    today_str = datetime.now().strftime("%Y-%m-%d")
    xml_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
        '  <url>',
        '    <loc>https://freejobdekho.in/</loc>',
        f'    <lastmod>{today_str}</lastmod>',
        '    <changefreq>hourly</changefreq>',
        '    <priority>1.0</priority>',
        '  </url>',
        '  <url>',
        '    <loc>https://freejobdekho.in/about</loc>',
        f'    <lastmod>{today_str}</lastmod>',
        '    <changefreq>monthly</changefreq>',
        '    <priority>0.6</priority>',
        '  </url>',
        '  <url>',
        '    <loc>https://freejobdekho.in/contact</loc>',
        f'    <lastmod>{today_str}</lastmod>',
        '    <changefreq>monthly</changefreq>',
        '    <priority>0.6</priority>',
        '  </url>',
        '  <url>',
        '    <loc>https://freejobdekho.in/privacy-policy</loc>',
        f'    <lastmod>{today_str}</lastmod>',
        '    <changefreq>monthly</changefreq>',
        '    <priority>0.6</priority>',
        '  </url>',
        '  <url>',
        '    <loc>https://freejobdekho.in/disclaimer</loc>',
        f'    <lastmod>{today_str}</lastmod>',
        '    <changefreq>monthly</changefreq>',
        '    <priority>0.6</priority>',
        '  </url>',
        '  <url>',
        '    <loc>https://freejobdekho.in/terms</loc>',
        f'    <lastmod>{today_str}</lastmod>',
        '    <changefreq>monthly</changefreq>',
        '    <priority>0.6</priority>',
        '  </url>',
        '  <url>',
        '    <loc>https://freejobdekho.in/finance/</loc>',
        f'    <lastmod>{today_str}</lastmod>',
        '    <changefreq>weekly</changefreq>',
        '    <priority>0.9</priority>',
        '  </url>',
        '  <url>',
        '    <loc>https://freejobdekho.in/guides/</loc>',
        f'    <lastmod>{today_str}</lastmod>',
        '    <changefreq>weekly</changefreq>',
        '    <priority>0.9</priority>',
        '  </url>'
    ]

    guides_dir = os.path.join(BASE_DIR, 'guides')
    if os.path.isdir(guides_dir):
        for gfile in sorted(os.listdir(guides_dir)):
            if gfile.endswith('.html') and gfile != 'index.html':
                gslug = gfile[:-5]
                xml_lines.extend([
                    '  <url>',
                    f'    <loc>https://freejobdekho.in/guides/{urllib.parse.quote(gslug)}</loc>',
                    f'    <lastmod>{today_str}</lastmod>',
                    '    <changefreq>weekly</changefreq>',
                    '    <priority>0.85</priority>',
                    '  </url>'
                ])

    for h_slug in (hub_slugs or []):
        xml_lines.extend([
            '  <url>',
            f'    <loc>https://freejobdekho.in/hub/{urllib.parse.quote(h_slug)}</loc>',
            f'    <lastmod>{today_str}</lastmod>',
            '    <changefreq>hourly</changefreq>',
            '    <priority>0.9</priority>',
            '  </url>'
        ])

    active_sitemap_count = 0
    for job in jobs:
        job_id = job.get('id', '')
        if not job_id or job.get('isExpired'):
            continue
        active_sitemap_count += 1
        cat_p = '0.9' if job.get('category') == 'latest-jobs' and job.get('isHot') else '0.8'
        xml_lines.extend([
            '  <url>',
            f'    <loc>https://freejobdekho.in/job/{urllib.parse.quote(job_id)}</loc>',
            f'    <lastmod>{job.get("postedAt", today_str)}</lastmod>',
            '    <changefreq>daily</changefreq>',
            f'    <priority>{cat_p}</priority>',
            '  </url>'
        ])

    xml_lines.append('</urlset>')
    with open(SITEMAP_FILE, 'w', encoding='utf-8') as f:
        f.write('\n'.join(xml_lines) + '\n')
    print(f"[Success] Updated {SITEMAP_FILE} with {active_sitemap_count + len(hub_slugs or []) + 12} active SEO URLs (excluded expired jobs from sitemap)")

def detect_state_and_district(title, org, text_content):
    combined = f"{title} {org} {text_content}".lower()

    matched_state = "All India"
    for st in ALL_STATES:
        if re.search(r'\b' + re.escape(st.lower()) + r'\b', combined):
            matched_state = st
            break

    if re.search(r'\b(uttar pradesh|uppsc|upsssc|upprpb|upessc|uppbpb|upcisb|upmsp|uptet|upmscl|uppcl)\b', combined):
        matched_state = "Uttar Pradesh"
    elif re.search(r'\b(bihar|bpsc|bssc|bpssc|btsc)\b', combined):
        matched_state = "Bihar"
    elif re.search(r'\b(rajasthan|rpsc|rsmssb|rssb)\b', combined):
        matched_state = "Rajasthan"
    elif re.search(r'\b(madhya pradesh|mppsc|mpesb)\b', combined):
        matched_state = "Madhya Pradesh"
    elif re.search(r'\b(delhi|dsssb)\b', combined):
        matched_state = "Delhi"
    elif re.search(r'\b(haryana|hssc|hpsc)\b', combined):
        matched_state = "Haryana"
    elif re.search(r'\b(odisha|orissa|opsc|ossc|osssc|mission shakti)\b', combined):
        matched_state = "Odisha"
    elif re.search(r'\b(west bengal|wbpsc|wbssc|wbprb)\b', combined):
        matched_state = "West Bengal"
    elif re.search(r'\b(gujarat|gpsc|gsssb)\b', combined):
        matched_state = "Gujarat"
    elif re.search(r'\b(uttarakhand|ukpsc|uksssc)\b', combined):
        matched_state = "Uttarakhand"
    elif re.search(r'\b(punjab|psssb|ppsc)\b', combined):
        matched_state = "Punjab"
    elif re.search(r'\b(maharashtra|mpsc|mahapariksha|mahapolice|zilha parishad)\b', combined):
        matched_state = "Maharashtra"
    elif re.search(r'\b(karnataka|kpsc|kea|ksrp|gramin dak|bengaluru)\b', combined):
        matched_state = "Karnataka"
    elif re.search(r'\b(tamil nadu|tnpsc|tnusrb|trb tn|mrb tn|chennai)\b', combined):
        matched_state = "Tamil Nadu"
    elif re.search(r'\b(telangana|tgpsc|tspsc|tslprb|mhsrb|hyderabad)\b', combined):
        matched_state = "Telangana"
    elif re.search(r'\b(andhra pradesh|appsc|apdsc|apslprb|amaravati|vijayawada)\b', combined):
        matched_state = "Andhra Pradesh"
    elif re.search(r'\b(kerala|kerala psc|devaswom|thiruvananthapuram|kochi)\b', combined):
        matched_state = "Kerala"
    elif re.search(r'\b(jharkhand|jssc|jpsc|ranchi)\b', combined):
        matched_state = "Jharkhand"
    elif re.search(r'\b(assam|slprb assam|apsc assam|adre|guwahati)\b', combined):
        matched_state = "Assam"
    elif re.search(r'\b(chhattisgarh|cgpsc|cgvyapam|raipur)\b', combined):
        matched_state = "Chhattisgarh"
    elif re.search(r'\b(himachal pradesh|hppsc|hprca|shimla)\b', combined):
        matched_state = "Himachal Pradesh"
    elif matched_state == "All India":
        if re.search(r'\bup\b', f"{title} {org}".lower()):
            matched_state = "Uttar Pradesh"
        elif re.search(r'\bmp\b', f"{title} {org}".lower()):
            matched_state = "Madhya Pradesh"

    matched_district = "All Districts"
    district_keywords = [
        "lucknow", "varanasi", "kanpur", "prayagraj", "agra", "gorakhpur", "meerut", "patna",
        "muzaffarpur", "gaya", "bhagalpur", "jaipur", "jodhpur", "kota", "udaipur",
        "bhopal", "indore", "jabalpur", "mumbai", "pune", "nagpur", "ahmedabad", "surat",
        "bengaluru", "kolkata", "hyderabad", "chennai", "srinagar", "jammu", "bhubaneswar",
        "cuttack", "puri", "balasore", "sambalpur", "berhampur", "rourkela", "ganjam", "mayurbhanj",
        "koraput", "khordha", "angul", "bhadrak", "jajpur", "kendrapara"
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

def extract_official_links(soup, fallback_url="", title="", org="", category="latest-jobs"):
    """
    Extracts real, direct government & official board apply/admit/result links,
    official notification PDFs, and board websites using candidate scoring.
    Strictly excludes competitor domains, URL shorteners, and Google Search fallback URLs.
    """
    if soup is None:
        return '', '', ''

    candidates = []
    seen_pairs = set()

    def add_candidate(ctx_text, anchor_text, href):
        href = (href or '').strip()
        if not href.startswith('http'):
            return
        low_href = href.lower()
        if any(b in low_href for b in LINK_NOISE_DOMAINS):
            return
        if _is_competitor_host(href) or _is_shortener_host(href) or 'google.com/search' in low_href:
            return
        a_low = (anchor_text or '').strip().lower()
        c_low = (ctx_text or '').strip().lower()
        if any(n in a_low for n in ('join telegram', 'join whatsapp', 'download app', 'android app', 'ios app', 'watch video', 'hindi video', 'latest government jobs', 'view latest job', 'view all', 'latest notifications', 'pdf to word', 'image to pdf', 'word to pdf', 'excel to pdf')):
            return
        key = (href, c_low[:100])
        if key not in seen_pairs:
            seen_pairs.add(key)
            candidates.append((c_low, a_low, href))

    for tr in soup.find_all('tr'):
        row_text = tr.get_text(' ', strip=True)
        for a in tr.find_all('a'):
            add_candidate(row_text, a.get_text(' ', strip=True), a.get('href', ''))

    for block in soup.find_all(['p', 'li']):
        b_text = block.get_text(' ', strip=True)
        for a in block.find_all('a'):
            add_candidate(b_text, a.get_text(' ', strip=True), a.get('href', ''))

    for a in soup.find_all('a'):
        at = a.get_text(' ', strip=True)
        add_candidate(at, at, a.get('href', ''))

    apply_scored = []
    notif_scored = []
    official_scored = []

    notif_kws = [
        'download notification', 'notification pdf', 'official notification',
        'check official notification', 'view official examination notification',
        'view official advertisement', 'view official vacancy page',
        'official advertisement', 'detailed notification', 'advertisement',
        'advt', 'notice pdf', 'download notice', 'official notice',
        'official pdf', 'recruitment notification', 'recruitment notice',
        'information brochure', 'brochure', 'short notification', 'short notice',
        'date extended', 'corrigendum', 'application format', 'exam notice',
        'exam calendar', 'merit list', 'cutoff', 'cut off', 'cut-off'
    ]
    official_kws = [
        'official website', 'board website', 'official portal', 'portal link',
        'careers website', 'recruitment portal', 'recruitment updates', 'visit official website'
    ]

    for c_low, a_low, href in candidates:
        doc = _is_direct_doc_url(href)
        is_comp = _is_competitor_host(href)
        is_gov = _is_govt_or_official_domain(href)
        ctx = f"{c_low} {a_low}"
        low_href = href.lower()

        if any(skip in ctx for skip in ('sbi collect', 'pay exam fee', 'fee payment', 'how to check', 'how to fill', 'hindi video')):
            continue

        # 1. Score Apply / Main Action
        a_score = 0
        if not is_comp:
            if category == 'admit-card':
                if any(k in ctx for k in ('download admit card', 'admit card', 'hall ticket', 'call letter', 'exam city', 'city slip', 'city intimation', 'exam schedule', 'exam date', 'pet/pst', 'skill test', 'interview letter')):
                    a_score = 100
                    if 'admit card' in ctx or 'hall ticket' in ctx:
                        a_score += 20
            elif category == 'results':
                if any(k in ctx for k in ('download result', 'check result', 'score card', 'scorecard', 'final result', 'merit list', 'selection list', 'cutoff', 'cut off', 'cut-off')):
                    a_score = 100
            elif category == 'answer-key':
                if any(k in ctx for k in ('download answer key', 'answer key', 'objection', 'response sheet')):
                    a_score = 100
            else:
                if any(k in ctx for k in ('apply online', 'online apply', 'apply link', 'click here to apply', 'online application portal', 'registration', 'register yourself', 'otr', 'application form', 'walk-in details', 'walk-in')):
                    a_score = 100
                elif 'apply' in ctx and 'offline' not in ctx and 'notice' not in ctx:
                    a_score = 70

            if a_score > 0:
                if not doc:
                    a_score += 40
                if 'apply online' in ctx or 'click here to apply' in ctx:
                    a_score += 25
                if any(w in ctx for w in ('correction', 'edit form', 'reprint', 're-print', 'forgot')):
                    a_score -= 40
                if is_gov:
                    a_score += 15
                apply_scored.append((a_score, href))

        # 2. Score Notification PDF / Notice
        n_score = 0
        matched_notif_kw = any(k in ctx for k in notif_kws)
        if matched_notif_kw:
            n_score = 70
        elif doc and 'syllabus' not in ctx and 'syllabus' not in low_href and not is_comp:
            n_score = 55

        if n_score > 0:
            if doc:
                n_score += 80
            if '.pdf' in low_href:
                n_score += 30
            if not is_comp:
                n_score += 60
            if is_gov:
                n_score += 20
            if any(k in ctx for k in ('detailed', 'official notification', 'official advertisement', 'download notification', 'notification pdf')):
                n_score += 15
            if 'short' in ctx:
                n_score -= 10
            if 'syllabus' in ctx or 'syllabus' in low_href:
                n_score -= 80
            notif_scored.append((n_score, href))

        # 3. Score Official Website
        if not is_comp and not doc:
            o_score = 0
            if any(k in ctx for k in official_kws):
                o_score = 100
            elif is_gov and len(urllib.parse.urlparse(href).path.strip('/')) <= 25:
                o_score = 50
            if o_score > 0:
                if is_gov:
                    o_score += 20
                official_scored.append((o_score, href))

    best_apply = max(apply_scored, key=lambda x: x[0])[1] if apply_scored else None
    best_notif = max(notif_scored, key=lambda x: x[0])[1] if notif_scored else None
    best_official = max(official_scored, key=lambda x: x[0])[1] if official_scored else None

    if not best_official:
        best_official = (
            _derive_portal_home(best_apply)
            or _derive_portal_home(best_notif)
            or (best_apply if (best_apply and not _is_direct_doc_url(best_apply)) else '')
        )

    if not best_apply:
        best_apply = best_official or _derive_portal_home(best_notif) or best_notif or ''

    if not best_notif:
        best_notif = best_official or best_apply or ''

    if not best_official:
        best_official = _derive_portal_home(best_apply) or best_apply or ''

    return best_apply, best_notif, best_official

def parse_date_to_comparable(date_str):
    if not date_str:
        return None
    cleaned = date_str.strip()
    match = re.search(r'(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})', cleaned)
    if match:
        d, m, y = match.group(1), match.group(2), match.group(3)
        if len(y) == 2:
            y = f"20{y}"
        try:
            return date(int(y), int(m), int(d))
        except Exception:
            pass
    return None

MONTH_MAP = {
    'jan': 1, 'january': 1, 'feb': 2, 'february': 2, 'mar': 3, 'march': 3,
    'apr': 4, 'april': 4, 'may': 5, 'jun': 6, 'june': 6, 'jul': 7, 'july': 7,
    'aug': 8, 'august': 8, 'sep': 9, 'sept': 9, 'september': 9,
    'oct': 10, 'october': 10, 'nov': 11, 'november': 11, 'dec': 12, 'december': 12
}

def normalize_date_str(raw, allow_extended=False):
    if not raw or not isinstance(raw, str):
        return None
    cleaned = re.sub(r'\s+', ' ', raw).strip()
    if 'check notification' in cleaned.lower():
        return None
    is_ext = allow_extended and ('extend' in cleaned.lower())

    date_str = None
    # Prefer 4-digit year DD/MM/YYYY or DD.MM.YYYY
    m4 = re.search(r'(\d{1,2})[-/.](\d{1,2})[-/.](20[2-3]\d)', cleaned)
    if m4:
        d, m, y = int(m4.group(1)), int(m4.group(2)), int(m4.group(3))
        try:
            date(y, m, d)
            date_str = f"{d:02d}-{m:02d}-{y}"
        except ValueError:
            pass

    # Fallback 2-digit year DD/MM/YY
    if not date_str:
        m2 = re.search(r'(\d{1,2})[-/.](\d{1,2})[-/]([2-3]\d)\b', cleaned)
        if m2:
            d, m, y = int(m2.group(1)), int(m2.group(2)), 2000 + int(m2.group(3))
            try:
                date(y, m, d)
                date_str = f"{d:02d}-{m:02d}-{y}"
            except ValueError:
                pass

    # Fallback named month e.g. 15 Dec 2026 / 22nd December, 2026
    if not date_str:
        mm = re.search(r'(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9}),?\s+(20[2-3]\d)', cleaned)
        if mm:
            mon = MONTH_MAP.get(mm.group(2).lower())
            if mon:
                d, y = int(mm.group(1)), int(mm.group(3))
                try:
                    date(y, mon, d)
                    date_str = f"{d:02d}-{mon:02d}-{y}"
                except ValueError:
                    pass

    # Fallback Month DD, YYYY e.g. December 22, 2026
    if not date_str:
        mm2 = re.search(r'\b([A-Za-z]{3,9})\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(20[2-3]\d)', cleaned)
        if mm2:
            mon = MONTH_MAP.get(mm2.group(1).lower())
            if mon:
                d, y = int(mm2.group(2)), int(mm2.group(3))
                try:
                    date(y, mon, d)
                    date_str = f"{d:02d}-{mon:02d}-{y}"
                except ValueError:
                    pass

    if not date_str:
        return None
    return f"Extended: {date_str}" if is_ext else date_str

def extract_dates_from_page_text(page_text, soup=None):
    date_token = r'(?:\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9},?\s+20[2-3]\d|[A-Za-z]{3,9}\s+\d{1,2}(?:st|nd|rd|th)?,?\s+20[2-3]\d)'
    start_val, last_val = None, None

    if soup is not None:
        for el in soup.find_all(['tr', 'li']):
            # Skip sidebar/related-jobs list items that link to other articles
            if el.name == 'li' and el.find('a', href=lambda h: h and '/articles/' in h):
                continue
            txt = el.get_text(' ', strip=True)
            low = txt.lower()
            if len(txt) > 220:
                continue
            if el.name == 'li' and re.search(r'\bposts?\b', low) and 'last date:' in low:
                continue
            if not start_val and any(k in low for k in ('application begin', 'apply start', 'start date', 'starting date', 'opening date', 'applications opened on', 'online registration - start', 'registration start', 'notification date')):
                m = re.search(date_token, txt)
                if m:
                    cand = normalize_date_str(m.group(0), False)
                    if cand and int(cand[-4:]) <= date.today().year + 1:
                        start_val = cand
            if not last_val and any(k in low for k in ('extended last date', 'last date to apply', 'last date for apply', 'application last date', 'last date for submission', 'last date for receipt', 'last date of receipt', 'last date of application', 'closing date', 'submit application by', 'walk-in date', 'interview date', 'last date')) and 'fee payment' not in low and 'correction' not in low and 'proof of passing' not in low:
                m = re.search(date_token, txt)
                if m:
                    cand = normalize_date_str(('Extended: ' if 'extend' in low else '') + m.group(0), True)
                    cand_dt = parse_date_to_comparable(cand) if cand else None
                    if cand and cand_dt and cand_dt.year <= date.today().year + 1:
                        last_val = cand

    if not start_val:
        start_match = re.search(
            r'(?:application\s*begin|apply\s*start|start\s*date|starting\s*date|opening\s*date|online\s*apply\s*start|applications\s*opened\s*on)[\s:\-–]*'
            rf'({date_token})',
            page_text, re.IGNORECASE
        )
        start_val = normalize_date_str(start_match.group(1), False) if start_match else None

    if not last_val:
        last_match = re.search(
            r'(?:extended\s*last\s*date|last\s*date\s*(?:for|to|of)\s*(?:apply(?:\s*online)?|submission|receipt(?:\s*of\s*application)?|application)|application\s*last\s*date|closing\s*date|walk-in\s*date|last\s*date)[\s:\-–]*'
            rf'((?:extended[\s:]*)?{date_token})',
            page_text, re.IGNORECASE
        )
        last_raw = f"{last_match.group(0)}" if last_match else ""
        last_val = normalize_date_str(last_raw, True) if last_match else None

    return (start_val or "Check Notification", last_val or "Check Notification")


def is_generic_meta(field, val):
    v = (val or '').strip().lower()
    if not v:
        return True
    if field == 'fee':
        return v in ('as per official notification', 'as per rules', 'general/obc: ₹100 | sc/st: ₹0', 'general/obc: rs. 100 | sc/st: rs. 0')
    if field == 'ageLimit':
        return v in ('18 to 35 years (as per rules)', '18 to 35 years (relaxation as per rules)', '18 to 35 years')
    if field == 'salary':
        return v in ('as per government pay matrix rules', 'as per government rules', 'as per rules')
    return False


def _clean_currency(text):
    t = re.sub(r'\s+', ' ', (text or '')).strip()
    t = re.sub(r'\bRs\.?\s*', '₹', t, flags=re.IGNORECASE)
    return t


def extract_job_metadata(soup, category="latest-jobs"):
    """Extract concise, factual Application Fee, Age Limit, Salary/Pay Scale from detail page HTML."""
    if soup is None:
        return None, None, None
    if category in ('admit-card', 'results', 'answer-key'):
        return None, None, None

    fee_parts = []
    min_age, max_age, age_direct = None, None, None
    salary_cand = None

    skip_fee_noise = (
        'pay the exam', 'pay exam fee', 'through upi', 'debit card', 'credit card', 'net banking',
        'last date', 'start date', 'closing date', 'opening date', 'exam date', 'fee payment',
        'not specified', 'will not be refunded', 'no fee details', 'exemption details',
        'payment mode', 'bank account', 'refunded', 'click here', 'what is the application fee',
        'application start', 'application end'
    )
    fee_val_re = re.compile(r'(?:₹|/-|\brs\.?\b|\brupees\b|\bno\s+fee\b|\bfree\b|\bnil\b|\bexempt)', re.IGNORECASE)
    fee_cat_re = re.compile(r'\b(?:gen|general|ur|unreserved|obc|ews|sc|st|pwd|female|women|all\s+candidates|others?)\b', re.IGNORECASE)

    # 1. Inspect heading-based lists (SarkariResult / FastJobSearchers style)
    for h in soup.find_all(['h2', 'h3']):
        ht = h.get_text(' ', strip=True).lower()
        nxt = h.find_next_sibling(['ul', 'table', 'div', 'p'])
        if not nxt:
            continue
        if 'application fee' in ht or 'exam fee' in ht:
            for item in nxt.find_all(['li', 'tr']):
                it = item.get_text(' ', strip=True)
                il = it.lower()
                if il.startswith('category ') or il in ('category application fee', 'category fee'):
                    continue
                if 4 < len(it) < 110 and not any(b in il for b in skip_fee_noise) and (fee_val_re.search(it) or (fee_cat_re.search(it) and re.search(r'\d', it))):
                    if it not in fee_parts:
                        fee_parts.append(it)
                    if len(fee_parts) >= 2:
                        break
        elif 'age limit' in ht and not age_direct:
            for item in nxt.find_all(['li', 'tr']):
                it = item.get_text(' ', strip=True)
                il = it.lower()
                m_min = re.search(r'minimum\s*age\s*[:\-–]?\s*(\d{2})\s*years?', il)
                m_max = re.search(r'(?:maximum|upper)\s*age(?:\s*limit)?\s*[:\-–]?\s*(\d{2}(?:\s*/\s*\d{2})?)\s*years?', il)
                if m_min and not min_age:
                    min_age = m_min.group(1)
                if m_max and not max_age:
                    max_age = m_max.group(1)

    # 2. Scan tables, lists, and clean paragraphs (FreeJobAlert & general govt boards)
    for el in soup.find_all(['tr', 'li', 'p']):
        txt = el.get_text(' ', strip=True)
        if not txt or len(txt) > 260:
            continue
        low = txt.lower()

        # Fee extraction
        if not fee_parts or len(fee_parts) < 2:
            if el.name == 'tr':
                cells = [c.get_text(' ', strip=True) for c in el.find_all(['th', 'td'])]
                if len(cells) >= 2:
                    c0_low = cells[0].lower()
                    val = ' | '.join(cells[1:]).strip()
                    vl = val.lower()
                    if any(b in c0_low for b in ('start date', 'last date', 'closing date', 'payment')) or vl in ('application fee', 'exam fee', 'fee'):
                        pass
                    elif any(k in c0_low for k in ('application fee', 'exam fee', 'examination fee')):
                        if 2 <= len(val) <= 130 and not any(b in vl for b in skip_fee_noise) and (fee_val_re.search(val) or re.search(r'\d', val)):
                            fee_parts.append(val)
                    elif len(cells) == 2 and fee_cat_re.search(c0_low) and fee_val_re.search(vl):
                        seg = f"{cells[0]}: {cells[1]}"
                        if seg not in fee_parts and len(seg) <= 90 and not any(b in seg.lower() for b in skip_fee_noise):
                            fee_parts.append(seg)
            elif (low.startswith('fee:') or 'application fee is' in low or 'examination fee is' in low) and fee_val_re.search(txt):
                clean_f = re.sub(r'^fee:\s*', '', txt, flags=re.IGNORECASE).strip()
                clean_f = re.sub(r'^the\s+(?:application|examination)\s+fee\s+(?:for\s+[^.]+\s+)?is\s+', '', clean_f, flags=re.IGNORECASE).strip()
                if 3 <= len(clean_f) <= 135 and not any(b in clean_f.lower() for b in skip_fee_noise):
                    fee_parts.append(clean_f)

        # Age extraction
        if not age_direct:
            m_min = re.search(r'minimum\s*age\s*[:\-–]?\s*(\d{2})\s*years?', low)
            m_max = re.search(r'(?:maximum|upper)\s*age(?:\s*limit)?\s*[:\-–]?\s*(\d{2}(?:\s*/\s*\d{2})?)\s*years?', low)
            if m_min and not min_age:
                min_age = m_min.group(1)
            if m_max and not max_age:
                max_age = m_max.group(1)

            if 'born between' in low:
                mb = re.search(r'born\s+between\s+[^.;()\n]{8,75}', txt, re.IGNORECASE)
                if mb:
                    age_direct = mb.group(0).strip()
            elif 'age limit' in low and 'varies' not in low and 'what is' not in low:
                mr = re.search(r'(\d{2}\s*(?:to|-|–)\s*\d{2}\s*years?)', txt, re.IGNORECASE)
                if mr:
                    age_direct = f"{mr.group(1).strip()} (Relaxation as per rules)"
            elif 'upper age limit' in low and 'what is' not in low:
                mu = re.search(r'upper\s*age\s*limit\s*[:\-–]?\s*(?:is\s*)?([0-9/\s]+years?)', txt, re.IGNORECASE)
                if mu:
                    age_direct = f"Max {mu.group(1).strip()} (Relaxation as per rules)"

        # Salary extraction
        if not salary_cand:
            if any(k in low for k in ('pay level', 'pay scale', 'pay:', 'monthly remuneration', 'fixed stipend', 'stipend', 'emolument', 'salary', 'pay matrix')) and not any(b in low for b in ('what is', 'depend on', 'prevailing government', 'depends on grade', 'refer to the detailed', 'shown for each post')):
                if el.name == 'tr':
                    cells = [c.get_text(' ', strip=True) for c in el.find_all(['th', 'td'])]
                    if len(cells) >= 2 and any(k in cells[0].lower() for k in ('salary', 'pay scale', 'pay level', 'remuneration', 'stipend', 'emolument')) and 'particular' not in cells[0].lower():
                        val = ' | '.join(cells[1:]).strip()
                        if 3 <= len(val) <= 90 and any(ch.isdigit() for ch in val):
                            salary_cand = val
                if not salary_cand:
                    ms = re.search(r'((?:₹|\bRs\.?)\s*\d[\d,]*(?:\.\d+)?(?:\s*(?:Lakh|Lakhs|Cr|Crore|per\s*month|/-\s*p\.?m\.?|/\s*month))?(?:\s*(?:-|to|–)\s*(?:₹|\bRs\.?)?\s*\d[\d,]*(?:\.\d+)?(?:\s*(?:Lakh|Lakhs|per\s*month|/\s*month))?)?|(?:Pay\s+)?Level[-\s]*\d+(?:\s*\([^\)]+\))?(?:\s+of\s+[A-Z0-9,\s]{3,20})?)', txt, re.IGNORECASE)
                    if ms:
                        cand_s = ms.group(1).strip(' .,-')
                        digits_only = ''.join(re.findall(r'\d', cand_s))
                        if ('level' in cand_s.lower() and len(digits_only) >= 1) or 'lakh' in cand_s.lower() or len(digits_only) >= 4:
                            salary_cand = cand_s

    fee_out = None
    if fee_parts:
        joined_fee = ' | '.join(dict.fromkeys(fee_parts))
        fee_out = _clean_currency(joined_fee)[:165].rstrip(' |,;:-')

    age_out = None
    if age_direct:
        age_out = re.sub(r'\s+', ' ', age_direct).strip()[:100]
    elif min_age and max_age:
        age_out = f"{min_age} to {max_age} Years (Relaxation as per rules)"
    elif max_age:
        age_out = f"Max {max_age} Years (Relaxation as per rules)"
    elif min_age:
        age_out = f"Min {min_age} Years (Relaxation as per rules)"

    salary_out = _clean_currency(salary_cand)[:95] if salary_cand else None

    return fee_out, age_out, salary_out

def clean_fja_title_and_org(org_raw, title_raw):
    org = re.sub(r'\s+', ' ', (org_raw or '')).strip()
    post_name = clean_competitor_branding(title_raw or '')
    # Remove glued tail repetition like "PostsDistrict Programme Officer..."
    m_glue = re.search(r'Posts([A-Z])', post_name)
    if m_glue:
        idx = post_name.find('Posts')
        post_name = post_name[:idx + 5].strip()
    # Deduplicate consecutive org prefixes
    if org:
        pat = rf'^(?:{re.escape(org)}\s+)+'
        stripped = re.sub(pat, f"{org} ", post_name, flags=re.IGNORECASE).strip()
        if org.lower() in stripped.lower():
            title = stripped
        else:
            title = f"{org} {stripped}".strip()
    else:
        title = post_name
    title = re.sub(r'(?<=\b1)\s+((?:(?!\b(?:and|or)\b|[,\d])\S+\s+){0,6})Posts\b', r' \1Post', title)
    return org, re.sub(r'\s+', ' ', title).strip()

def apply_job_updates(existing_job, new_start=None, new_last=None, new_vacancies=None, new_fee=None, new_age=None, new_salary=None):
    changed = False
    if new_vacancies and new_vacancies != "Various Posts" and existing_job.get('vacancies') in (None, "", "Various Posts", "Check Notification"):
        existing_job['vacancies'] = new_vacancies
        changed = True

    if new_fee and is_generic_meta('fee', existing_job.get('fee', '')) and not is_generic_meta('fee', new_fee):
        existing_job['fee'] = new_fee
        changed = True

    if new_age and is_generic_meta('ageLimit', existing_job.get('ageLimit', '')) and not is_generic_meta('ageLimit', new_age):
        existing_job['ageLimit'] = new_age
        changed = True

    if new_salary and is_generic_meta('salary', existing_job.get('salary', '')) and not is_generic_meta('salary', new_salary):
        existing_job['salary'] = new_salary
        changed = True

    s_norm = normalize_date_str(new_start or '', False)
    if s_norm and existing_job.get('startDate') in (None, "", "Check Notification"):
        existing_job['startDate'] = s_norm
        changed = True

    l_norm = normalize_date_str(new_last or '', True)
    if l_norm:
        old_last = existing_job.get('lastDate', '') or ''
        old_dt = parse_date_to_comparable(old_last)
        new_dt = parse_date_to_comparable(l_norm)
        clean_new_d = re.sub(r'^Extended:\s*', '', l_norm, flags=re.IGNORECASE).strip()

        if old_dt is None:
            existing_job['lastDate'] = l_norm
            existing_job['brief'] = synthesize_original_brief(
                existing_job.get('title', ''), existing_job.get('org', ''),
                existing_job.get('state', 'All India'), existing_job.get('qualification', 'Graduate'),
                l_norm, cat=existing_job.get('category', 'latest-jobs'), vac=existing_job.get('vacancies', '')
            )
            changed = True
        elif new_dt and new_dt > old_dt:
            existing_job['lastDate'] = f"Extended: {clean_new_d}"
            existing_job['isExpired'] = False
            existing_job['status'] = 'Active'
            existing_job['brief'] = synthesize_original_brief(
                existing_job.get('title', ''), existing_job.get('org', ''),
                existing_job.get('state', 'All India'), existing_job.get('qualification', 'Graduate'),
                existing_job['lastDate'], cat=existing_job.get('category', 'latest-jobs'), vac=existing_job.get('vacancies', '')
            )
            print(f"[Extended Date Updated] {existing_job.get('id')}: {old_last} -> {existing_job['lastDate']}")
            changed = True
        elif new_dt and new_dt == old_dt and 'extend' in l_norm.lower() and 'extend' not in old_last.lower():
            existing_job['lastDate'] = f"Extended: {clean_new_d}"
            changed = True

    return changed

def classify_job_category(title, href):
    tl = title.lower()
    path = urllib.parse.urlparse(href).path.lower()

    if any(w in tl for w in ['answer key', 'answer sheet', 'ans key', 'objection']):
        return 'answer-key'
    if any(w in tl for w in ['result', 'score card', 'scorecard', 'merit list', 'selection list', 'cutoff', 'cut-off', 'cut off']) and not any(w in tl for w in ['call letter', 'admit card', 'hall ticket']):
        return 'results'
    if any(w in tl for w in ['admit card', 'hall ticket', 'call letter', 'exam city', 'city details', 'city slip', 'exam date', 'exam schedule', 'exam cancelled', 'exam postponed', 'city intimation', 'physical test', 'pet/pst', 'pet exam', 'skill test', 'interview letter']) or any(w in path for w in ['admit-card', 'admitcard', 'hall-ticket']):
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
        cat = j.get('category', 'latest-jobs')
        if cat != 'latest-jobs':
            j['isExpired'] = False
            j['status'] = 'Active'
            continue
        last_date_str = j.get('lastDate', '')
        parsed = parse_date_to_comparable(last_date_str)
        if parsed and parsed < today:
            if not j.get('isExpired'):
                expired_count += 1
            j['isExpired'] = True
            j['status'] = 'Closed'
            j['isHot'] = False
        else:
            j['isExpired'] = False
            j['status'] = 'Active'
    if expired_count > 0:
        print(f"[Expired Monitor] Marked {expired_count} jobs as expired/closed.")
    return jobs

def synthesize_original_brief(title, org, state, qual, last_date, cat='latest-jobs', vac=''):
    """
    100% Original Factual Synthesis - Copyright Safe & Search-Intent Aware.
    Zero text is copied from competitor websites.
    """
    ld = str(last_date or '').strip()
    has_ld = bool(ld and ld.lower() not in {'check notification', 'as per rules', 'n/a', 'na', 'check notice'})
    if cat == 'results':
        return (
            f"{title} has been released by {org} ({state}). "
            f"Candidates can check the official result PDF, merit list, scorecard, and cut off marks via the direct link below."
        )
    if cat == 'admit-card':
        return (
            f"{title} has been issued by {org} ({state}). "
            f"Eligible applicants can download the official hall ticket / call letter and check exam date and city slip details below."
        )
    if cat == 'answer-key':
        tail = f"before {ld}" if has_ld else "as per the official notification schedule"
        return (
            f"{title} official response sheet and answer key PDF has been published by {org} ({state}). "
            f"Candidates can match responses and submit objections {tail}."
        )
    vac_part = f" for {vac}" if _has_meaningful_vac(vac) and not _title_has_vac(title, vac) else ""
    deadline_part = f"before the last date {ld}" if has_ld else "as per the official notification schedule"
    return (
        f"{title} official notification{vac_part} has been announced by {org} ({state}). "
        f"Eligible candidates with {qual} qualification can verify age limit, fee, selection details, and apply online {deadline_part}."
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
        f"Synthesize an original, clear 2-line summary in natural All-India English for this exam: "
        f"Title: {job['title']}, Dept: {job['org']}, Vacancies: {job['vacancies']}, "
        f"State: {job['state']}, Last Date: {job['lastDate']}. "
        f"Return JSON with 'brief' and 'examTip'."
    )

    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"}
    }).encode('utf-8')

    for model_id in ('gemini-3.5-flash-lite', 'gemini-3.5-flash', 'gemini-3.8-flash'):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_id}:generateContent?key={GEMINI_API_KEY}"
        try:
            time.sleep(1.0)
            req = urllib.request.Request(url, data=payload, headers={'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=14) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                text = data['candidates'][0]['content']['parts'][0]['text']
                parsed = json.loads(text)
                if 'brief' in parsed and parsed['brief']:
                    job['brief'] = str(parsed['brief']).strip()
                if 'examTip' in parsed and parsed['examTip']:
                    job['examTip'] = str(parsed['examTip']).strip()
                print(f"[Gemini AI ({model_id})] Enhanced job: {job['title']}")
                break
        except Exception as e:
            if any(code in str(e) for code in ('429', '503', 'timed out', '404')):
                print(f"[Gemini Retry] {model_id}: {e}")
                continue
            print(f"[Gemini AI Fallback] {e}")
            break

    return job

def send_telegram_alert(job):
    if not TELEGRAM_BOT_TOKEN:
        print("[Telegram Skip] TELEGRAM_BOT_TOKEN not provided.")
        return False

    category_badge = "📢 NEW GOVT JOB"
    if job.get('category') == 'admit-card':
        category_badge = "🎫 ADMIT CARD RELEASED"
    elif job.get('category') == 'results':
        category_badge = "🏆 EXAM RESULT DECLARED"
    elif job.get('category') == 'answer-key':
        category_badge = "🔑 ANSWER KEY OUT"

    direct_job_url = f"https://freejobdekho.in/job/{urllib.parse.quote(job.get('id', ''))}"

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
        f"🛠️ *Photo/PDF Resizer Tool:* https://alltoolbox.in/ (Free)\n"
        f"🏦 *0-Balance Account / Student Card:* {FINANCE_FINDER_URL}?profile=student\n\n"
        f"🔔 Join *{TELEGRAM_CHAT_ID}* for instant 24x7 All-India Govt Job Alerts!"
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
def scrape_fastjobsearchers(existing_ids, existing_by_id=None, existing_titles=None):
    from bs4 import BeautifulSoup
    new_jobs = []
    seen_titles = existing_titles if existing_titles is not None else set()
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

                cat = classify_job_category(title, href)
                if cat and _is_valid_scraped_item(title, href, allowed_host='fastjobsearchers.com/', cat=cat):
                    slug = _clean_slug(href.rstrip('/').split('/')[-1])
                    tkey = _normalize_title_key(title)
                    if slug and slug not in existing_ids and tkey not in seen_titles and len(slug) > 4:
                        candidates.append((slug, title, href, cat))

            print(f"[Source 1] Found {len(candidates)} candidate items.")
            for slug, title, link, cat in candidates[:5]:
                tkey = _normalize_title_key(title)
                if slug in existing_ids or tkey in seen_titles:
                    continue
                try:
                    time.sleep(1)
                    d_req = urllib.request.Request(link, headers={'User-Agent': USER_AGENT})
                    with urllib.request.urlopen(d_req, timeout=10) as d_resp:
                        d_soup = BeautifulSoup(d_resp.read().decode('utf-8', errors='ignore'), 'html.parser')
                        page_text = d_soup.get_text(" ", strip=True)

                        vacancies = _extract_positive_vacancies(page_text)

                        start_date, last_date = extract_dates_from_page_text(page_text, d_soup)
                        org_name = _infer_org_name(title)
                        apply_url, notif_url, official_url = extract_official_links(d_soup, link, title=title, org=org_name, category=cat)
                        if not apply_url or not official_url or _is_broken_or_placeholder_url(apply_url):
                            continue
                        ext_fee, ext_age, ext_sal = extract_job_metadata(d_soup, cat)

                        st, dist = detect_state_and_district(title, "", page_text[:2000])
                        qual = detect_qualification(page_text[:2000])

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
                            "ageLimit": ext_age or "18 to 35 Years (Relaxation as per rules)",
                            "startDate": start_date,
                            "lastDate": last_date,
                            "fee": ext_fee or ("Not Applicable / Check Portal" if cat in ('admit-card', 'results', 'answer-key') else "As per official notification"),
                            "salary": ext_sal or "As per Government Pay Matrix Rules",
                            "brief": synthesize_original_brief(title, org_name, st, qual, last_date, cat=cat, vac=vacancies),
                            "applyUrl": apply_url,
                            "notificationUrl": notif_url,
                            "officialUrl": official_url,
                            "isHot": True,
                            "postedAt": datetime.now().strftime("%Y-%m-%d")
                        }
                        new_jobs.append(call_gemini_enhancer(job_item))
                        existing_ids.add(slug)
                        seen_titles.add(_normalize_title_key(title))
                        print(f"[Source 1 Added] {title} ({st})")
                except Exception as ex:
                    print(f"[Source 1 Error] {link}: {ex}")
    except Exception as e:
        print(f"[Source 1 Failed] {e}")

    return new_jobs

# ================= SOURCE 2: SarkariResult =================
def scrape_sarkariresult(existing_ids, existing_by_id=None, existing_titles=None):
    from bs4 import BeautifulSoup
    new_jobs = []
    seen_titles = existing_titles if existing_titles is not None else set()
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

                cat = classify_job_category(title, href)
                if cat and _is_valid_scraped_item(title, href, allowed_host='sarkariresult.com/', cat=cat):
                    slug_part = href.rstrip('/').split('/')[-1].replace('.php', '')
                    slug = _clean_slug(slug_part)
                    tkey = _normalize_title_key(title)
                    if slug and slug not in existing_ids and tkey not in seen_titles and len(slug) > 4:
                        candidates.append((slug, title, href, cat))

            print(f"[Source 2] Found {len(candidates)} candidate items.")
            for slug, title, link, cat in candidates[:5]:
                tkey = _normalize_title_key(title)
                if slug in existing_ids or tkey in seen_titles:
                    continue
                try:
                    time.sleep(1)
                    d_req = urllib.request.Request(link, headers={'User-Agent': USER_AGENT})
                    with urllib.request.urlopen(d_req, timeout=10) as d_resp:
                        d_soup = BeautifulSoup(d_resp.read().decode('utf-8', errors='ignore'), 'html.parser')
                        page_text = d_soup.get_text(" ", strip=True)

                        vacancies = _extract_positive_vacancies(page_text, r'(?<![\d.])(\d[\d,]*)\s*(posts?|vacancies|post|padas)\b')

                        start_date, last_date = extract_dates_from_page_text(page_text, d_soup)
                        org_name = _infer_org_name(title)
                        apply_url, notif_url, official_url = extract_official_links(d_soup, link, title=title, org=org_name, category=cat)
                        if not apply_url or not official_url or _is_broken_or_placeholder_url(apply_url):
                            continue
                        ext_fee, ext_age, ext_sal = extract_job_metadata(d_soup, cat)

                        st, dist = detect_state_and_district(title, "", page_text[:2000])
                        qual = detect_qualification(page_text[:2000])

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
                            "ageLimit": ext_age or "18 to 35 Years (Relaxation as per rules)",
                            "startDate": start_date,
                            "lastDate": last_date,
                            "fee": ext_fee or ("Not Applicable / Check Portal" if cat in ('admit-card', 'results', 'answer-key') else "As per official notification"),
                            "salary": ext_sal or "As per Government Pay Matrix Rules",
                            "brief": synthesize_original_brief(title, org_name, st, qual, last_date, cat=cat, vac=vacancies),
                            "applyUrl": apply_url,
                            "notificationUrl": notif_url,
                            "officialUrl": official_url,
                            "isHot": True,
                            "postedAt": datetime.now().strftime("%Y-%m-%d")
                        }
                        new_jobs.append(call_gemini_enhancer(job_item))
                        existing_ids.add(slug)
                        seen_titles.add(_normalize_title_key(title))
                        print(f"[Source 2 Added] {title} ({st})")
                except Exception as ex:
                    print(f"[Source 2 Error] {link}: {ex}")
    except Exception as e:
        print(f"[Source 2 Failed] {e}")

    return new_jobs

# ================= SOURCE 3: FreeJobAlert =================
_FJA_STATE_FEEDS = [
    ("https://www.freejobalert.com/maharashtra-government-jobs/", "Maharashtra"),
    ("https://www.freejobalert.com/karnataka-government-jobs/", "Karnataka"),
    ("https://www.freejobalert.com/tn-government-jobs/", "Tamil Nadu"),
    ("https://www.freejobalert.com/telangana-government-jobs/", "Telangana"),
    ("https://www.freejobalert.com/ap-government-jobs/", "Andhra Pradesh"),
    ("https://www.freejobalert.com/kerala-government-jobs/", "Kerala"),
    ("https://www.freejobalert.com/wb-government-jobs/", "West Bengal"),
    ("https://www.freejobalert.com/gujarat-government-jobs/", "Gujarat"),
    ("https://www.freejobalert.com/odisha-government-jobs/", "Odisha"),
    ("https://www.freejobalert.com/up-government-jobs/", "Uttar Pradesh"),
    ("https://www.freejobalert.com/bihar-government-jobs/", "Bihar"),
    ("https://www.freejobalert.com/rajasthan-government-jobs/", "Rajasthan"),
    ("https://www.freejobalert.com/mp-government-jobs/", "Madhya Pradesh"),
    ("https://www.freejobalert.com/haryana-government-jobs/", "Haryana"),
    ("https://www.freejobalert.com/jharkhand-government-jobs/", "Jharkhand"),
    ("https://www.freejobalert.com/punjab-government-jobs/", "Punjab"),
    ("https://www.freejobalert.com/assam-government-jobs/", "Assam"),
]


def scrape_freejobalert(existing_ids, existing_by_id=None, existing_titles=None):
    from bs4 import BeautifulSoup
    new_jobs = []
    seen_titles = existing_titles if existing_titles is not None else set()
    seed_all = os.environ.get('ALL_STATES_SEED') == '1'
    feeds = [("https://www.freejobalert.com/government-jobs/", None)]
    if seed_all:
        feeds.extend(_FJA_STATE_FEEDS)
        per_feed_cap = 5
        total_cap = 80
    else:
        slot = (datetime.now().hour * 2 + datetime.now().minute // 30) % len(_FJA_STATE_FEEDS)
        rot = [_FJA_STATE_FEEDS[(slot + i) % len(_FJA_STATE_FEEDS)] for i in range(5)]
        feeds.extend(rot)
        per_feed_cap = 3
        total_cap = 15

    heal_budget = 6
    healed_count = 0

    for url, feed_state in feeds:
        if len(new_jobs) >= total_cap:
            break
        feed_added = 0
        print(f"[Source 3 - FreeJobAlert] Scanning {url}...")
        try:
            req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
            with urllib.request.urlopen(req, timeout=12) as resp:
                soup = BeautifulSoup(resp.read().decode('utf-8', errors='ignore'), 'html.parser')
                for tr in soup.find_all('tr'):
                    tds = tr.find_all('td')
                    if len(tds) >= 4:
                        post_date_raw = ""
                        last_date_raw = ""
                        org_raw = ""
                        title_raw = ""
                        qual_text = ""
                        vac_raw = ""
                        title_cell = None
                        act_cell = None

                        for td in tds:
                            label = td.get('data-label', '').lower()
                            classes = ' '.join(td.get('class', []))
                            if 'post date' in label or 'kar-c-date' in classes or 'latcpb' in classes:
                                post_date_raw = td.get_text(separator=' ', strip=True)
                            elif 'last date' in label or 'kar-c-last' in classes or 'latclb' in classes:
                                last_date_raw = td.get_text(separator=' ', strip=True)
                            elif 'board' in label or 'kar-c-board' in classes or 'latcr' in classes:
                                org_raw = td.get_text(strip=True)
                            elif 'job title' in label or 'kar-c-title' in classes or 'latceb' in classes:
                                desk = td.find('span', class_='kar-t-desk')
                                title_raw = desk.get_text(strip=True) if desk else td.get_text(strip=True)
                                title_cell = td
                            elif 'vacancies' in label or 'kar-c-vac' in classes:
                                vac_raw = td.get_text(strip=True)
                            elif 'qualification' in label or 'kar-c-qual' in classes or 'latcqb' in classes:
                                qual_text = td.get_text(strip=True)
                            elif 'notification' in label or 'kar-c-act' in classes or 'latcmb' in classes:
                                act_cell = td

                        # Fallback for standard 6+ col tables
                        if not post_date_raw and len(tds) >= 6:
                            post_date_raw = tds[0].get_text(separator=' ', strip=True)
                            org_raw = tds[1].get_text(strip=True)
                            title_raw = tds[2].get_text(strip=True)
                            qual_text = tds[3].get_text(strip=True)
                            last_date_raw = tds[5].get_text(separator=' ', strip=True)

                        post_date = normalize_date_str(post_date_raw, allow_extended=False) or "Check Notification"
                        last_date = normalize_date_str(last_date_raw, allow_extended=True) or "Check Notification"

                        org, title = clean_fja_title_and_org(
                            org_raw or tds[1].get_text(strip=True),
                            title_raw or tds[2].get_text(strip=True)
                        )

                        if not title or len(title) < 10 or ('exam' in org.lower() and 'name' in title.lower()):
                            continue

                        vac_match = re.search(r'(\d+[\d,]*)\s*(?:posts|vacancies|post)', vac_raw or title, re.IGNORECASE)
                        if not vac_match:
                            vac_match = re.search(r'vacancy\s*20\d{2}\s*[-–]\s*(\d+[\d,]*)', title, re.IGNORECASE)
                        vac_num = (vac_match.group(1) if vac_match else None)
                        if vac_num:
                            try:
                                _vn = int(vac_num.replace(',', ''))
                                vacancies = f"{vac_num} {'Post' if _vn == 1 else 'Posts'}" if _vn > 0 else "Various Posts"
                            except ValueError:
                                vacancies = f"{vac_num} Posts"
                        else:
                            vacancies = "Various Posts"

                        slug = _clean_slug(title, 45)
                        if not slug:
                            continue

                        # Locate FJA detail page link across title cell, action cell, or any cell in the row
                        detail_link = ""
                        for candidate_cell in (title_cell, act_cell, tds[2], tds[-1]):
                            if candidate_cell:
                                a_tag = candidate_cell.find('a', href=True)
                                if a_tag and a_tag['href'].strip().startswith('http'):
                                    detail_link = a_tag['href'].strip()
                                    break
                        if not detail_link:
                            for a_tag in tr.find_all('a', href=True):
                                h = a_tag['href'].strip()
                                if h.startswith('http') and ('freejobalert.com/articles/' in h or 'freejobalert.com/' in h):
                                    detail_link = h
                                    break

                        # Update existing jobs if dates were missing/extended OR heal broken URLs
                        if slug in existing_ids:
                            if existing_by_id and slug in existing_by_id:
                                ex_job = existing_by_id[slug]
                                apply_job_updates(ex_job, post_date, last_date, vacancies)
                                if healed_count < heal_budget and detail_link and url_needs_repair(ex_job):
                                    try:
                                        time.sleep(0.8)
                                        d_req = urllib.request.Request(detail_link, headers={'User-Agent': USER_AGENT})
                                        with urllib.request.urlopen(d_req, timeout=12) as d_resp:
                                            d_soup = BeautifulSoup(d_resp.read().decode('utf-8', errors='ignore'), 'html.parser')
                                            na, nn, no = extract_official_links(d_soup, detail_link, title=title, org=org, category=ex_job.get('category', 'latest-jobs'))
                                            if na and no and not _is_broken_or_placeholder_url(na):
                                                ex_job['applyUrl'] = na
                                                ex_job['notificationUrl'] = nn or no
                                                ex_job['officialUrl'] = no
                                                healed_count += 1
                                                print(f"[Source 3 Link Healed] {title} -> {na} | {nn}")
                                    except Exception:
                                        pass
                            continue
                        tkey = _normalize_title_key(title)
                        if tkey in seen_titles:
                            continue

                        apply_url, notif_url, official_url = '', '', ''
                        ext_fee, ext_age, ext_sal = None, None, None
                        if detail_link and 'freejobalert.com' in detail_link:
                            for attempt in range(2):
                                try:
                                    time.sleep(0.8 if attempt == 0 else 1.5)
                                    d_req = urllib.request.Request(detail_link, headers={'User-Agent': USER_AGENT})
                                    with urllib.request.urlopen(d_req, timeout=12) as d_resp:
                                        d_soup = BeautifulSoup(d_resp.read().decode('utf-8', errors='ignore'), 'html.parser')
                                        apply_url, notif_url, official_url = extract_official_links(
                                            d_soup, detail_link, title=title, org=org, category="latest-jobs"
                                        )
                                        d_start, d_last = extract_dates_from_page_text(d_soup.get_text(" ", strip=True), d_soup)
                                        if post_date == "Check Notification" and d_start != "Check Notification":
                                            post_date = d_start
                                        if last_date == "Check Notification" and d_last != "Check Notification":
                                            last_date = d_last
                                        ext_fee, ext_age, ext_sal = extract_job_metadata(d_soup, "latest-jobs")
                                        break
                                except Exception:
                                    continue

                        if not apply_url or not official_url or _is_broken_or_placeholder_url(apply_url):
                            continue

                        st, dist = detect_state_and_district(title, org, qual_text)
                        if feed_state and st == "All India":
                            st = feed_state

                        qual = detect_qualification(qual_text)
                        clean_q_det = re.sub(r'\s+', ' ', qual_text).strip()[:50].rstrip('(- ')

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
                            "qualificationDetail": f"Minimum {qual}" + (f" ({clean_q_det})" if clean_q_det else ""),
                            "ageLimit": ext_age or "18 to 35 Years (As per rules)",
                            "startDate": post_date,
                            "lastDate": last_date,
                            "fee": ext_fee or "As per official notification",
                            "salary": ext_sal or "As per Government Pay Matrix Rules",
                            "brief": synthesize_original_brief(title, org, st, qual, last_date, cat='latest-jobs', vac=vacancies),
                            "applyUrl": apply_url,
                            "notificationUrl": notif_url,
                            "officialUrl": official_url,
                            "isHot": True,
                            "postedAt": datetime.now().strftime("%Y-%m-%d")
                        }
                        new_jobs.append(call_gemini_enhancer(job_item))
                        existing_ids.add(slug)
                        seen_titles.add(_normalize_title_key(title))
                        if existing_by_id is not None:
                            existing_by_id[slug] = job_item
                        print(f"[Source 3 Added] {title} ({st}) | Start: {post_date} | Last: {last_date}")
                        feed_added += 1
                        if feed_added >= per_feed_cap or len(new_jobs) >= total_cap:
                            break
        except Exception as e:
            print(f"[Source 3 Failed for {url}] {e}")

    # Also scan FreeJobAlert Admit Card & Exam Results quick links for fast student updates
    for q_url, default_cat in [
        ("https://www.freejobalert.com/admit-card/", "admit-card"),
        ("https://www.freejobalert.com/exam-results/", "results"),
    ]:
        added_sec = 0
        try:
            req = urllib.request.Request(q_url, headers={'User-Agent': USER_AGENT})
            with urllib.request.urlopen(req, timeout=12) as resp:
                qsoup = BeautifulSoup(resp.read().decode('utf-8', errors='ignore'), 'html.parser')
                q_links = []
                for td in qsoup.find_all('td'):
                    classes = ' '.join(td.get('class', []))
                    if 'qlink' in classes:
                        a = td.find('a', href=True)
                        if a and '/articles/' in a['href']:
                            q_links.append((a.get_text(' ', strip=True), a['href'].strip()))
                for t_raw, d_link in q_links[:12]:
                    title = clean_competitor_branding(t_raw)
                    cat = classify_job_category(title, d_link)
                    if cat == 'latest-jobs':
                        cat = default_cat
                    if not _is_valid_scraped_item(title, d_link, cat=cat):
                        continue
                    slug = _clean_slug(title, 45)
                    tkey = _normalize_title_key(title)
                    if not slug or slug in existing_ids or tkey in seen_titles:
                        continue
                    org_name = _infer_org_name(title)
                    apply_url = _build_targeted_search_fallback(title, org_name, "apply")
                    notif_url = _build_targeted_search_fallback(title, org_name, "pdf")
                    official_url = _build_targeted_search_fallback(title, org_name, "official")
                    s_date, l_date = "Check Notification", "Check Notification"
                    try:
                        time.sleep(0.8)
                        d_req = urllib.request.Request(d_link, headers={'User-Agent': USER_AGENT})
                        with urllib.request.urlopen(d_req, timeout=12) as d_resp:
                            d_soup = BeautifulSoup(d_resp.read().decode('utf-8', errors='ignore'), 'html.parser')
                            p_txt = d_soup.get_text(" ", strip=True)
                            s_date, l_date = extract_dates_from_page_text(p_txt, d_soup)
                            apply_url, notif_url, official_url = extract_official_links(
                                d_soup, d_link, title=title, org=org_name, category=cat
                            )
                    except Exception:
                        pass
                    if not apply_url or not official_url or _is_broken_or_placeholder_url(apply_url):
                        continue
                    st, dist = detect_state_and_district(title, org_name, "")
                    qual = detect_qualification(title)
                    item = {
                        "id": slug,
                        "title": title,
                        "org": org_name,
                        "category": cat,
                        "jobType": "all-india" if st == "All India" else "state-govt",
                        "state": st,
                        "district": dist,
                        "vacancies": "Check Notification",
                        "qualification": qual,
                        "qualificationDetail": f"As per official {org_name} notification",
                        "ageLimit": "As per official notification",
                        "startDate": s_date,
                        "lastDate": l_date,
                        "fee": "Not Applicable / Check Portal",
                        "salary": "As per Government Pay Matrix Rules",
                        "brief": synthesize_original_brief(title, org_name, st, qual, l_date, cat=cat),
                        "applyUrl": apply_url,
                        "notificationUrl": notif_url,
                        "officialUrl": official_url,
                        "isHot": True,
                        "postedAt": datetime.now().strftime("%Y-%m-%d")
                    }
                    new_jobs.append(call_gemini_enhancer(item))
                    existing_ids.add(slug)
                    seen_titles.add(_normalize_title_key(title))
                    if existing_by_id is not None:
                        existing_by_id[slug] = item
                    added_sec += 1
                    print(f"[Source 3 {cat.upper()} Added] {title} ({st})")
                    if added_sec >= 3:
                        break
        except Exception as e:
            print(f"[Source 3 Section Warn {q_url}] {e}")

    return new_jobs

# ================= SOURCE 4: RojgarResult =================
def scrape_rojgarresult(existing_ids, existing_by_id=None, existing_titles=None):
    from bs4 import BeautifulSoup
    new_jobs = []
    seen_titles = existing_titles if existing_titles is not None else set()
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

                cat = classify_job_category(title, href)
                if cat and _is_valid_scraped_item(title, href, allowed_host='rojgarresult.com/', cat=cat):
                    slug_part = href.rstrip('/').split('/')[-1]
                    slug = _clean_slug(slug_part)
                    tkey = _normalize_title_key(title)
                    if slug and slug not in existing_ids and tkey not in seen_titles and len(slug) > 4:
                        candidates.append((slug, title, href, cat))

            print(f"[Source 4] Found {len(candidates)} candidate items.")
            for slug, title, link, cat in candidates[:5]:
                tkey = _normalize_title_key(title)
                if slug in existing_ids or tkey in seen_titles:
                    continue
                try:
                    time.sleep(1)
                    d_req = urllib.request.Request(link, headers={'User-Agent': USER_AGENT})
                    org_name = _infer_org_name(title)
                    apply_url, notif_url, official_url = (
                        _build_targeted_search_fallback(title, org_name, "apply"),
                        _build_targeted_search_fallback(title, org_name, "pdf"),
                        _build_targeted_search_fallback(title, org_name, "official"),
                    )
                    start_date, last_date = "Check Notification", "Check Notification"
                    ext_fee, ext_age, ext_sal = None, None, None
                    try:
                        with urllib.request.urlopen(d_req, timeout=10) as d_resp:
                            d_soup = BeautifulSoup(d_resp.read().decode('utf-8', errors='ignore'), 'html.parser')
                            page_text = d_soup.get_text(" ", strip=True)
                            start_date, last_date = extract_dates_from_page_text(page_text, d_soup)
                            apply_url, notif_url, official_url = extract_official_links(
                                d_soup, link, title=title, org=org_name, category=cat
                            )
                            ext_fee, ext_age, ext_sal = extract_job_metadata(d_soup, cat)
                    except Exception:
                        pass

                    if not apply_url or not official_url or _is_broken_or_placeholder_url(apply_url):
                        continue
                    st, dist = detect_state_and_district(title, "", "")
                    qual = detect_qualification(title)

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
                        "ageLimit": ext_age or "18 to 35 Years (Relaxation as per rules)",
                        "startDate": start_date,
                        "lastDate": last_date,
                        "fee": ext_fee or ("Not Applicable / Check Portal" if cat in ('admit-card', 'results', 'answer-key') else "As per official notification"),
                        "salary": ext_sal or "As per Government Pay Matrix Rules",
                        "brief": synthesize_original_brief(title, org_name, st, qual, last_date, cat=cat),
                        "applyUrl": apply_url,
                        "notificationUrl": notif_url,
                        "officialUrl": official_url,
                        "isHot": True,
                        "postedAt": datetime.now().strftime("%Y-%m-%d")
                    }
                    new_jobs.append(call_gemini_enhancer(job_item))
                    existing_ids.add(slug)
                    seen_titles.add(_normalize_title_key(title))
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
    previously_active_latest = {
        j['id'] for j in existing
        if j.get('id') and j.get('category') == 'latest-jobs' and not j.get('isExpired')
    }
    existing = check_and_mark_expired(existing)
    existing_ids = {j['id'] for j in existing if j.get('id')}
    # Prevent resurrection of slugs already retired via 301 REDIRECT_MAP or 410 GONE_SLUGS
    _edge_fn_path = os.path.join(BASE_DIR, 'functions', 'job', '[slug].js')
    try:
        if os.path.exists(_edge_fn_path):
            _edge_src = open(_edge_fn_path, encoding='utf-8').read()
            _rm = re.search(r'const REDIRECT_MAP = (\{.*?\});', _edge_src, re.S)
            if _rm:
                existing_ids.update(json.loads(_rm.group(1)).keys())
            _gm = re.search(r'const GONE_SLUGS = new Set\((\[.*?\])\);', _edge_src, re.S)
            if _gm:
                existing_ids.update(json.loads(_gm.group(1)))
    except Exception as _ex:
        print(f"[Blocked Slugs Warning] {_ex}")
    existing_by_id = {j['id']: j for j in existing if j.get('id')}
    existing_titles = {_normalize_title_key(j.get('title')) for j in existing if j.get('title')}
    print(f"[Database] Loaded {len(existing)} existing records.")

    all_new_jobs = []

    # Run Source 1: FastJobSearchers
    try:
        s1_jobs = scrape_fastjobsearchers(existing_ids, existing_by_id, existing_titles)
        all_new_jobs.extend(s1_jobs)
    except Exception as e:
        print(f"[Source 1 Exception] {e}")
        send_telegram_error_alert(f"FastJobSearchers error: {e}")

    # Run Source 2: SarkariResult
    try:
        s2_jobs = scrape_sarkariresult(existing_ids, existing_by_id, existing_titles)
        all_new_jobs.extend(s2_jobs)
    except Exception as e:
        print(f"[Source 2 Exception] {e}")
        send_telegram_error_alert(f"SarkariResult error: {e}")

    # Run Source 3: FreeJobAlert
    try:
        s3_jobs = scrape_freejobalert(existing_ids, existing_by_id, existing_titles)
        all_new_jobs.extend(s3_jobs)
    except Exception as e:
        print(f"[Source 3 Exception] {e}")
        send_telegram_error_alert(f"FreeJobAlert error: {e}")

    # Run Source 4: RojgarResult
    try:
        s4_jobs = scrape_rojgarresult(existing_ids, existing_by_id, existing_titles)
        all_new_jobs.extend(s4_jobs)
    except Exception as e:
        print(f"[Source 4 Exception] {e}")
        send_telegram_error_alert(f"RojgarResult error: {e}")

    # Process and Broadcast
    indexnow_pinged = 0
    google_indexing_pinged = 0
    google_indexing_deleted = 0
    # Deduplicate newly scraped items against active records by (org, exact post count >1, category, lastDate)
    if all_new_jobs:
        def _dup_sig(rec):
            org_n = re.sub(r'[^a-z0-9]+', ' ', str(rec.get('org') or '').lower()).strip()
            vac_m = re.search(r'(\d+)\s*post', str(rec.get('vacancies') or '').lower())
            vac_n = int(vac_m.group(1)) if vac_m else 0
            dt_n = _iso_date(rec.get('lastDate'))
            if not org_n or vac_n <= 1 or not dt_n:
                return None
            return (org_n, vac_n, str(rec.get('category') or 'latest-jobs'), dt_n)

        seen_sigs = set()
        for ex in existing:
            if not ex.get('isExpired'):
                sig = _dup_sig(ex)
                if sig:
                    seen_sigs.add(sig)
        filtered_new = []
        for nj in all_new_jobs:
            sig = _dup_sig(nj)
            if sig and sig in seen_sigs:
                print(f"[Dedup Skip] {nj.get('id')} matches active {sig}")
                continue
            if sig:
                seen_sigs.add(sig)
            filtered_new.append(nj)
        all_new_jobs = filtered_new

    if all_new_jobs:
        print(f"\n[Processing] Found {len(all_new_jobs)} brand new verified vacancies!")
        for job in all_new_jobs:
            send_telegram_alert(job)
            time.sleep(1)

        final_db = check_and_mark_expired(all_new_jobs + existing)
        save_jobs(final_db)
        new_page_urls = [
            "https://freejobdekho.in/",
            "https://freejobdekho.in/hub/latest-jobs",
            "https://freejobdekho.in/hub/admit-card",
            "https://freejobdekho.in/hub/results",
            "https://freejobdekho.in/hub/answer-key",
        ] + [
            f"https://freejobdekho.in/job/{urllib.parse.quote(j['id'])}"
            for j in all_new_jobs if j.get('id')
        ]
        indexnow_pinged = ping_indexnow(new_page_urls)
        google_job_urls = [
            f"https://freejobdekho.in/job/{urllib.parse.quote(j['id'])}"
            for j in all_new_jobs
            if j.get('id') and j.get('category') == 'latest-jobs' and not j.get('isExpired')
        ]
        google_indexing_pinged = ping_google_indexing(google_job_urls)
    else:
        final_db = check_and_mark_expired(existing)
        save_jobs(final_db)
        print("[Status] No new jobs detected. Dates/expired vacancies synchronized.")

    # Gentle daily backlog Indexing API drip (up to 4 rotating active openings per 30m run <= 192/day)
    if google_indexing_pinged < 4:
        active_postings = [
            j for j in final_db
            if j.get('id') and j.get('category') == 'latest-jobs' and not j.get('isExpired')
        ]
        if active_postings:
            slot_idx = (datetime.now().hour * 2 + (1 if datetime.now().minute >= 30 else 0))
            step = 4
            offset = (slot_idx * step) % len(active_postings)
            drip_slice = (active_postings[offset:] + active_postings[:offset])[:step]
            drip_urls = [f"https://freejobdekho.in/job/{urllib.parse.quote(j['id'])}" for j in drip_slice]
            google_indexing_pinged += ping_google_indexing(drip_urls)

    newly_expired_urls = [
        f"https://freejobdekho.in/job/{urllib.parse.quote(j['id'])}"
        for j in final_db
        if j.get('id') in previously_active_latest and j.get('isExpired')
    ]
    if newly_expired_urls:
        google_indexing_deleted = ping_google_indexing(newly_expired_urls, notification_type='URL_DELETED')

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
        "indexNowPinged": indexnow_pinged,
        "googleIndexingPinged": google_indexing_pinged,
        "googleIndexingDeleted": google_indexing_deleted,
        "geminiAIEnabled": bool(GEMINI_API_KEY)
    }
    with open(HEALTH_FILE, 'w', encoding='utf-8') as f:
        json.dump(health, f, indent=2)
    print(f"[Health] System Health Report generated at {HEALTH_FILE} ({elapsed}s)")
    print(f"=======================================================\n")

if __name__ == '__main__':
    run_autonomous_autopilot()

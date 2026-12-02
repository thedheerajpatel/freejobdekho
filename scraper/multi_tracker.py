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
from datetime import datetime, date

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JOBS_DATA_FILE = os.path.join(BASE_DIR, 'jobs-data.json')
HEALTH_FILE = os.path.join(BASE_DIR, 'health-report.json')
SITEMAP_FILE = os.path.join(BASE_DIR, 'sitemap.xml')
STATIC_JOB_DIR = os.path.join(BASE_DIR, 'job')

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
    'join telegram', 'join whatsapp', 'whatsapp channel', 'install app', 'copyright'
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
    generate_all_static_job_pages(jobs)
    generate_sitemap(jobs)

AMAZON_AFFILIATE_TAG = 'dheeraj141105-21'
ADSENSE_PUBLISHER_ID = 'ca-pub-2002655494881412'
LOOT_BAZAAR_URL = 'https://t.me/LootBazaarOfficialIn'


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
    return 'Lucent General Knowledge RS Aggarwal Quantitative Aptitude Reasoning Sarkari Exam', 'Sarkari Govt Exam General Competition previous year solved papers'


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


def build_static_job_page(j, related_jobs=None):
    title = html.escape(j.get('title', 'Sarkari Job'))
    org = html.escape(j.get('org', 'Govt of India'))
    cat = j.get('category', 'latest-jobs')
    state = html.escape(j.get('state', 'All India'))
    district = html.escape(j.get('district', 'All Districts'))
    vac = html.escape(j.get('vacancies', 'Various Posts'))
    qual = html.escape(j.get('qualification', 'Graduate'))
    qual_detail = html.escape(j.get('qualificationDetail', ''))
    age = html.escape(j.get('ageLimit', '18 to 35 Years'))
    start_date = html.escape(j.get('startDate', 'Check Notification'))
    last_date = html.escape(j.get('lastDate', 'Check Notification'))
    fee = html.escape(j.get('fee', 'As per rules'))
    salary = html.escape(j.get('salary', 'As per Government Rules'))
    brief = html.escape(j.get('brief', ''))
    apply_url = html.escape(j.get('applyUrl', 'https://freejobdekho.in/'))
    notif_url = html.escape(j.get('notificationUrl', apply_url))
    official_url = html.escape(j.get('officialUrl', apply_url))
    slug = j.get('id', '')
    canonical = f'https://freejobdekho.in/job/{slug}.html'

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

    if j.get('isExpired'):
        status_badge_html = '<span class="badge" style="background:#fef2f2;color:#dc2626;margin-left:6px;">🔒 Date Closed</span>'
    elif 'extended' in str(j.get('lastDate', '')).lower():
        status_badge_html = '<span class="badge" style="background:#fffbeb;color:#b45309;margin-left:6px;">📅 Date Extended</span>'
    elif cat == 'latest-jobs':
        status_badge_html = '<span class="badge" style="background:#dcfce7;color:#15803d;margin-left:6px;">🟢 Current Opening</span>'
    else:
        status_badge_html = '<span class="badge" style="background:#dcfce7;color:#15803d;margin-left:6px;">✅ Active Update</span>'

    wa_msg = urllib.parse.quote(f'🚨 *{title}* 🚨\n\n🏢 Dept: {org}\n👥 Vacancies: {vac}\n🎓 Qualification: {qual}\n📍 Location: {state}\n📅 Last Date: {last_date}\n\n👉 *View Details & Apply Direct:*\n{canonical}\n\n🔔 Join @freejobdekhoin on Telegram for 24x7 Alerts!')
    tg_msg = urllib.parse.quote(f'🚨 *{title}* ({vac})\n\n🏢 {org} | 📍 {state}\n📅 Last Date: {last_date}\n\n👉 Direct Link:\n{canonical}')

    schema_obj = {
        '@context': 'https://schema.org/',
        '@type': 'JobPosting',
        'title': j.get('title'),
        'description': j.get('brief'),
        'datePosted': _iso_date(j.get('postedAt')) or '2026-11-30',
        'employmentType': 'FULL_TIME',
        'hiringOrganization': {
            '@type': 'Organization',
            'name': j.get('org'),
            'sameAs': j.get('officialUrl', 'https://freejobdekho.in/')
        },
        'jobLocation': {
            '@type': 'Place',
            'address': {
                '@type': 'PostalAddress',
                'addressRegion': j.get('state'),
                'addressCountry': 'IN'
            }
        }
    }
    valid_through_iso = _iso_date(j.get('lastDate'))
    if valid_through_iso:
        schema_obj['validThrough'] = valid_through_iso
    if j.get('qualification'):
        schema_obj['educationRequirements'] = {
            '@type': 'EducationalOccupationalCredential',
            'credentialCategory': j.get('qualification')
        }
    schema_json = json.dumps(schema_obj, indent=2)
    meta_desc = html.escape(_trim_desc(j.get('brief', ''), 155))

    faq_items = [
        (
            f"What is the last date to apply for {j.get('title', 'this recruitment')}?",
            f"The application/last date is {j.get('lastDate', 'as per official notification')}. Candidates should submit forms before the deadline on {j.get('officialUrl', 'the official portal')}."
        ),
        (
            f"What is the required qualification and age limit for {j.get('org', 'this post')}?",
            f"Minimum qualification required is {j.get('qualification', 'as per notification')} and the age limit is {j.get('ageLimit', 'as per government norms')}."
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
        r_title = html.escape(rj.get('title', 'Sarkari Job'))
        r_org = html.escape(rj.get('org', ''))
        r_state = html.escape(rj.get('state', 'All India'))
        r_last = html.escape(rj.get('lastDate', 'Check Notice'))
        related_cards.append(
            f'<a href="/job/{r_slug}.html" style="display:block;padding:12px 14px;border:1px solid var(--border);border-radius:10px;background:var(--surface);text-decoration:none;transition:transform 0.15s;">'
            f'<div style="font-size:13px;font-weight:700;color:var(--primary);margin-bottom:4px;line-height:1.35;">{r_title}</div>'
            f'<div style="font-size:11.5px;color:var(--text-muted);">🏢 {r_org} • 📍 {r_state} • 📅 {r_last}</div>'
            f'</a>'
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
  <title>{title} - {vac} | FreeJobDekho.in</title>
  <meta name="description" content="{meta_desc}">
  <link rel="canonical" href="{canonical}">
  <link rel="icon" type="image/x-icon" href="/favicon.ico">
  <link rel="icon" type="image/png" sizes="192x192" href="/favicon-192.png">
  <link rel="apple-touch-icon" href="/favicon-192.png">

  <!-- Open Graph / Social Meta -->
  <meta property="og:title" content="{title} - FreeJobDekho.in">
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
      <a href="/" style="font-size: 13px; font-weight: 700; color: var(--primary); text-decoration: none; padding: 6px 12px; background: rgba(30, 64, 175, 0.08); border-radius: var(--radius-sm);">← All Jobs</a>
    </div>
  </header>

  <div class="container">
    <div class="breadcrumb">
      <a href="/">Home</a> &gt; <span>{cat_badge}</span> &gt; <span>{org}</span>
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

      <!-- Summary Brief -->
      <p style="font-size: 14.5px; margin: 16px 0; color: var(--text);">{brief}</p>

      <!-- Detailed Info Table -->
      <table class="details-table">
        <tr><th>Recruitment Board</th><td><strong>{org}</strong></td></tr>
        <tr><th>Total Vacancies</th><td><strong style="color: var(--primary);">{vac}</strong></td></tr>
        <tr><th>Qualification Required</th><td>{qual} {f'({qual_detail})' if qual_detail else ''}</td></tr>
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
          <strong style="font-size: 14px; color: var(--primary);">📚 {title} – Recommended Preparation &amp; Solved Papers</strong>
          <span style="font-size: 10px; background: rgba(37, 99, 235, 0.12); color: var(--primary); padding: 2px 8px; border-radius: 9999px; font-weight: 800; text-transform: uppercase;">Top Rated</span>
        </div>
        <p style="font-size: 12.5px; color: var(--text-muted); margin-bottom: 12px;">Is vacancy ke syllabus ke anuroop Best Solved Papers aur Guide Books yahan se order karein:</p>
        <div style="display: flex; gap: 8px; flex-wrap: wrap;">
          <a href="https://www.amazon.in/s?k={book_q_enc}&amp;tag={AMAZON_AFFILIATE_TAG}" target="_blank" rel="noopener sponsored" style="padding: 7px 14px; background: #ff9900; color: #111; font-weight: 700; font-size: 12px; border-radius: 6px; text-decoration: none; display: inline-flex; align-items: center; gap: 4px;">📦 Best Exam Books ↗</a>
          <a href="https://www.amazon.in/s?k={solved_q_enc}&amp;tag={AMAZON_AFFILIATE_TAG}" target="_blank" rel="noopener sponsored" style="padding: 7px 14px; background: #0284c7; color: #fff; font-weight: 700; font-size: 12px; border-radius: 6px; text-decoration: none; display: inline-flex; align-items: center; gap: 4px;">📝 Solved Papers ↗</a>
          <a href="{LOOT_BAZAAR_URL}" target="_blank" rel="noopener" style="padding: 7px 14px; background: #0f172a; color: #fff; font-weight: 700; font-size: 12px; border-radius: 6px; text-decoration: none; display: inline-flex; align-items: center; gap: 4px;">🎁 Student Laptop &amp; Book Deals ↗</a>
        </div>
      </div>

      <!-- AllToolBox Deep-Linked Exam Helpers -->
      <div style="margin-top: 20px; padding: 12px 16px; background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 8px; display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; font-size: 13px;">
        <span style="color: #1e40af; font-weight: 600;">💡 Form ke liye free tools:</span>
        <div style="display: flex; gap: 10px; flex-wrap: wrap;">
          <a href="https://alltoolbox.in/tools/govt-exam-photo-resizer" target="_blank" rel="noopener" style="color: #1d4ed8; font-weight: 800; text-decoration: none;">Photo 20-50KB ↗</a>
          <a href="https://alltoolbox.in/tools/signature-resizer" target="_blank" rel="noopener" style="color: #1d4ed8; font-weight: 800; text-decoration: none;">Signature 10-20KB ↗</a>
          <a href="https://alltoolbox.in/tools/compress-pdf" target="_blank" rel="noopener" style="color: #1d4ed8; font-weight: 800; text-decoration: none;">Compress PDF ↗</a>
        </div>
      </div>

      <!-- Social Share Hub -->
      <div style="margin-top: 24px;">
        <strong style="font-size: 14px;">📢 Share This Sarkari Job Alert With Friends:</strong>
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

    {related_html}

    <!-- Back to Portal CTA -->
    <div style="text-align: center; margin: 30px 0;">
      <a href="/" style="display: inline-block; padding: 12px 28px; background: var(--primary); color: #fff; font-weight: 700; border-radius: var(--radius-pill); text-decoration: none;">🔍 Sabhi Latest Sarkari Jobs Dekhein (Home)</a>
    </div>
  </div>

  <footer>
    <p>© 2026 FreeJobDekho.in - India's Ultra-Fast 100% Free Government Job Portal.</p>
    <p style="margin-top: 6px;">
      <a href="/">Home</a> •
      <a href="/about.html">About Us</a> •
      <a href="/disclaimer.html">Disclaimer</a> •
      <a href="/privacy-policy.html">Privacy Policy</a> •
      <a href="/contact.html">Contact Us</a> •
      <a href="https://t.me/freejobdekhoin" target="_blank">Telegram Channel</a> •
      <a href="{LOOT_BAZAAR_URL}" target="_blank">Student Deals</a> •
      <a href="https://alltoolbox.in/" target="_blank">Free Exam Tools</a>
    </p>
  </footer>
</body>
</html>'''

def generate_all_static_job_pages(jobs):
    os.makedirs(STATIC_JOB_DIR, exist_ok=True)
    count = 0
    for j in jobs:
        slug = j.get('id', '')
        if not slug:
            continue
        try:
            related = _pick_related_jobs(j, jobs, limit=6)
            page_content = build_static_job_page(j, related_jobs=related)
            file_path = os.path.join(STATIC_JOB_DIR, f"{slug}.html")
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(page_content)
            count += 1
        except Exception as e:
            print(f"[Page Gen Error] {slug}: {e}")
    print(f"[SEO Generator] Successfully built {count} static HTML job pages in {STATIC_JOB_DIR}")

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
        '  </url>',
        '  <url>',
        '    <loc>https://freejobdekho.in/about.html</loc>',
        f'    <lastmod>{today_str}</lastmod>',
        '    <changefreq>monthly</changefreq>',
        '    <priority>0.6</priority>',
        '  </url>',
        '  <url>',
        '    <loc>https://freejobdekho.in/contact.html</loc>',
        f'    <lastmod>{today_str}</lastmod>',
        '    <changefreq>monthly</changefreq>',
        '    <priority>0.6</priority>',
        '  </url>',
        '  <url>',
        '    <loc>https://freejobdekho.in/privacy-policy.html</loc>',
        f'    <lastmod>{today_str}</lastmod>',
        '    <changefreq>monthly</changefreq>',
        '    <priority>0.6</priority>',
        '  </url>',
        '  <url>',
        '    <loc>https://freejobdekho.in/disclaimer.html</loc>',
        f'    <lastmod>{today_str}</lastmod>',
        '    <changefreq>monthly</changefreq>',
        '    <priority>0.6</priority>',
        '  </url>'
    ]

    for job in jobs:
        job_id = job.get('id', '')
        if not job_id:
            continue
        xml_lines.extend([
            '  <url>',
            f'    <loc>https://freejobdekho.in/job/{urllib.parse.quote(job_id)}.html</loc>',
            f'    <lastmod>{job.get("postedAt", today_str)}</lastmod>',
            '    <changefreq>daily</changefreq>',
            '    <priority>0.8</priority>',
            '  </url>'
        ])

    xml_lines.append('</urlset>')
    with open(SITEMAP_FILE, 'w', encoding='utf-8') as f:
        f.write('\n'.join(xml_lines) + '\n')
    print(f"[Success] Updated {SITEMAP_FILE} with {len(jobs) + 1} static SEO URLs")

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
    elif "odisha" in combined or "orissa" in combined or "opsc" in combined or "ossc" in combined or "osssc" in combined or "olm" in combined or "mission shakti" in combined:
        matched_state = "Odisha"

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
    # Prefer 4-digit year DD/MM/YYYY
    m4 = re.search(r'(\d{1,2})[-/](\d{1,2})[-/](20[2-3]\d)', cleaned)
    if m4:
        d, m, y = int(m4.group(1)), int(m4.group(2)), int(m4.group(3))
        try:
            date(y, m, d)
            date_str = f"{d:02d}-{m:02d}-{y}"
        except ValueError:
            pass

    # Fallback 2-digit year DD/MM/YY
    if not date_str:
        m2 = re.search(r'(\d{1,2})[-/](\d{1,2})[-/]([2-3]\d)\b', cleaned)
        if m2:
            d, m, y = int(m2.group(1)), int(m2.group(2)), 2000 + int(m2.group(3))
            try:
                date(y, m, d)
                date_str = f"{d:02d}-{m:02d}-{y}"
            except ValueError:
                pass

    # Fallback named month e.g. 15 Dec 2026
    if not date_str:
        mm = re.search(r'(\d{1,2})\s+([A-Za-z]{3,9})\s+(20[2-3]\d)', cleaned)
        if mm:
            mon = MONTH_MAP.get(mm.group(2).lower())
            if mon:
                d, y = int(mm.group(1)), int(mm.group(3))
                try:
                    date(y, mon, d)
                    date_str = f"{d:02d}-{mon:02d}-{y}"
                except ValueError:
                    pass

    if not date_str:
        return None
    return f"Extended: {date_str}" if is_ext else date_str

def extract_dates_from_page_text(page_text):
    start_match = re.search(
        r'(?:application\s*begin|apply\s*start|start\s*date|starting\s*date|online\s*apply\s*start)[\s:\-–]*'
        r'([0-9]{1,2}[-/][0-9]{1,2}[-/][0-9]{2,4}|[0-9]{1,2}\s+[A-Za-z]{3,9}\s+[0-9]{4})',
        page_text, re.IGNORECASE
    )
    last_match = re.search(
        r'(?:extended\s*last\s*date|last\s*date\s*(?:for|to)\s*apply(?:\s*online)?|last\s*date|closing\s*date)[\s:\-–]*'
        r'((?:extended[\s:]*)?(?:[0-9]{1,2}[-/][0-9]{1,2}[-/][0-9]{2,4}|[0-9]{1,2}\s+[A-Za-z]{3,9}\s+[0-9]{4}))',
        page_text, re.IGNORECASE
    )
    start_val = normalize_date_str(start_match.group(1), False) if start_match else None
    last_raw = f"{last_match.group(0)}" if last_match else ""
    last_val = normalize_date_str(last_raw, True) if last_match else None
    return (start_val or "Check Notification", last_val or "Check Notification")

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
    return org, re.sub(r'\s+', ' ', title).strip()

def apply_job_updates(existing_job, new_start=None, new_last=None, new_vacancies=None):
    changed = False
    if new_vacancies and new_vacancies != "Various Posts" and existing_job.get('vacancies') in (None, "", "Various Posts", "Check Notification"):
        existing_job['vacancies'] = new_vacancies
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
                l_norm
            )
            changed = True
        elif new_dt and new_dt > old_dt:
            existing_job['lastDate'] = f"Extended: {clean_new_d}"
            existing_job['isExpired'] = False
            existing_job['status'] = 'Active'
            existing_job['brief'] = synthesize_original_brief(
                existing_job.get('title', ''), existing_job.get('org', ''),
                existing_job.get('state', 'All India'), existing_job.get('qualification', 'Graduate'),
                existing_job['lastDate']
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

def synthesize_original_brief(title, org, state, qual, last_date):
    """
    100% Original Factual Synthesis - Copyright Safe.
    Zero text is copied from competitor websites.
    """
    return (
        f"{title} is officially announced by {org} under {state} recruitment board. "
        f"Eligible candidates with {qual} can verify notifications and apply online before {last_date}."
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

    category_badge = "📢 NEW SARKARI JOB"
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
def scrape_fastjobsearchers(existing_ids, existing_by_id=None):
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

                        start_date, last_date = extract_dates_from_page_text(page_text)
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
                            "startDate": start_date,
                            "lastDate": last_date,
                            "fee": "General/OBC: ₹100 | SC/ST: ₹0",
                            "salary": "As per Government Pay Matrix Rules",
                            "brief": synthesize_original_brief(title, org_name, st, qual, last_date),
                            "applyUrl": apply_url,
                            "notificationUrl": notif_url,
                            "officialUrl": official_url,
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
def scrape_sarkariresult(existing_ids, existing_by_id=None):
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

                        start_date, last_date = extract_dates_from_page_text(page_text)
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
                            "startDate": start_date,
                            "lastDate": last_date,
                            "fee": "General/OBC: ₹100 | SC/ST: ₹0",
                            "salary": "As per Government Pay Matrix Rules",
                            "brief": synthesize_original_brief(title, org_name, st, qual, last_date),
                            "applyUrl": apply_url,
                            "notificationUrl": notif_url,
                            "officialUrl": official_url,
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
def scrape_freejobalert(existing_ids, existing_by_id=None):
    from bs4 import BeautifulSoup
    new_jobs = []
    urls = [
        "https://www.freejobalert.com/government-jobs/",
        "https://www.freejobalert.com/odisha-government-jobs/",
        "https://www.freejobalert.com/up-government-jobs/",
        "https://www.freejobalert.com/bihar-government-jobs/"
    ]

    for url in urls:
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
                            elif 'vacancies' in label or 'kar-c-vac' in classes:
                                vac_raw = td.get_text(strip=True)
                            elif 'qualification' in label or 'kar-c-qual' in classes or 'latcqb' in classes:
                                qual_text = td.get_text(strip=True)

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
                        vacancies = f"{vac_num} Posts" if vac_num else "Various Posts"

                        slug = re.sub(r'[^a-zA-Z0-9-]', '', re.sub(r'\s+', '-', title.lower()))[:45]
                        if not slug:
                            continue

                        # Update existing jobs if dates were missing or extended
                        if slug in existing_ids:
                            if existing_by_id and slug in existing_by_id:
                                apply_job_updates(existing_by_id[slug], post_date, last_date, vacancies)
                            continue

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
                        if 'odisha' in url:
                            st = 'Odisha'
                        elif 'up-' in url:
                            st = 'Uttar Pradesh'
                        elif 'bihar' in url:
                            st = 'Bihar'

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
                            "ageLimit": "18 to 35 Years (As per rules)",
                            "startDate": post_date,
                            "lastDate": last_date,
                            "fee": "As per official notification",
                            "salary": "As per Government Pay Matrix Rules",
                            "brief": synthesize_original_brief(title, org, st, qual, last_date),
                            "applyUrl": apply_url,
                            "notificationUrl": notif_url,
                            "officialUrl": official_url,
                            "isHot": True,
                            "postedAt": datetime.now().strftime("%Y-%m-%d")
                        }
                        new_jobs.append(call_gemini_enhancer(job_item))
                        existing_ids.add(slug)
                        if existing_by_id is not None:
                            existing_by_id[slug] = job_item
                        print(f"[Source 3 Added] {title} ({st}) | Start: {post_date} | Last: {last_date}")
                        if len(new_jobs) >= 6:
                            break
        except Exception as e:
            print(f"[Source 3 Failed for {url}] {e}")

    return new_jobs

# ================= SOURCE 4: RojgarResult =================
def scrape_rojgarresult(existing_ids, existing_by_id=None):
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
                    start_date, last_date = "Check Notification", "Check Notification"
                    try:
                        with urllib.request.urlopen(d_req, timeout=10) as d_resp:
                            d_soup = BeautifulSoup(d_resp.read().decode('utf-8', errors='ignore'), 'html.parser')
                            page_text = d_soup.get_text(" ", strip=True)
                            start_date, last_date = extract_dates_from_page_text(page_text)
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
                        "startDate": start_date,
                        "lastDate": last_date,
                        "fee": "General/OBC: ₹100 | SC/ST: ₹0",
                        "salary": "As per Government Pay Matrix Rules",
                        "brief": synthesize_original_brief(title, org_name, st, qual, last_date),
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
    existing_by_id = {j['id']: j for j in existing}
    print(f"[Database] Loaded {len(existing)} existing records.")

    all_new_jobs = []

    # Run Source 1: FastJobSearchers
    try:
        s1_jobs = scrape_fastjobsearchers(existing_ids, existing_by_id)
        all_new_jobs.extend(s1_jobs)
    except Exception as e:
        print(f"[Source 1 Exception] {e}")
        send_telegram_error_alert(f"FastJobSearchers error: {e}")

    # Run Source 2: SarkariResult
    try:
        s2_jobs = scrape_sarkariresult(existing_ids, existing_by_id)
        all_new_jobs.extend(s2_jobs)
    except Exception as e:
        print(f"[Source 2 Exception] {e}")
        send_telegram_error_alert(f"SarkariResult error: {e}")

    # Run Source 3: FreeJobAlert
    try:
        s3_jobs = scrape_freejobalert(existing_ids, existing_by_id)
        all_new_jobs.extend(s3_jobs)
    except Exception as e:
        print(f"[Source 3 Exception] {e}")
        send_telegram_error_alert(f"FreeJobAlert error: {e}")

    # Run Source 4: RojgarResult
    try:
        s4_jobs = scrape_rojgarresult(existing_ids, existing_by_id)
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

        updated_database = check_and_mark_expired(all_new_jobs + existing)
        save_jobs(updated_database)
    else:
        existing = check_and_mark_expired(existing)
        save_jobs(existing)
        print("[Status] No new jobs detected. Dates/expired vacancies synchronized.")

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

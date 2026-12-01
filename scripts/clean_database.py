import os
import sys
import json
import re
import urllib.request
from bs4 import BeautifulSoup

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE_DIR, 'scraper'))
import multi_tracker

DATA_FILE = os.path.join(BASE_DIR, 'jobs-data.json')
JOB_DIR = os.path.join(BASE_DIR, 'job')

with open(DATA_FILE, 'r', encoding='utf-8') as f:
    jobs = json.load(f)

print(f"Loaded {len(jobs)} jobs from jobs-data.json.")

fixed_dates_count = 0
fixed_titles_count = 0
fixed_vac_count = 0

for j in jobs:
    # 1. Clean startDate
    old_start = j.get('startDate', '')
    clean_s = multi_tracker.normalize_date_str(str(old_start), allow_extended=False)
    new_start = clean_s or 'Check Notification'
    if new_start != old_start:
        j['startDate'] = new_start
        fixed_dates_count += 1

    # 2. Clean lastDate
    old_last = j.get('lastDate', '')
    clean_l = multi_tracker.normalize_date_str(str(old_last), allow_extended=True)
    new_last = clean_l or 'Check Notification'
    if new_last != old_last:
        j['lastDate'] = new_last
        fixed_dates_count += 1

    # 3. Clean title and org
    old_title = j.get('title', '')
    org, new_title = multi_tracker.clean_fja_title_and_org(j.get('org', ''), old_title)
    if new_title and new_title != old_title:
        j['title'] = new_title
        fixed_titles_count += 1
        # Refresh brief if brief echoed the corrupted title
        if org and j.get('brief', '').startswith(f"{org} {org}"):
            j['brief'] = multi_tracker.synthesize_original_brief(
                new_title, org, j.get('state', 'All India'), j.get('qualification', 'Graduate'), j['lastDate']
            )

    # 4. Extract vacancy count from title / qual detail if marked Various Posts
    if j.get('vacancies') in (None, '', 'Various Posts'):
        src = f"{j.get('title', '')} {j.get('qualificationDetail', '')}"
        m_v = re.search(r'(\d+[\d,]*)\s*(?:posts|vacancies|post)', src, re.IGNORECASE)
        if not m_v:
            m_v = re.search(r'vacancy\s*20\d{2}\s*[-–]\s*(\d+[\d,]*)', j.get('title', ''), re.IGNORECASE)
        if m_v:
            j['vacancies'] = f"{m_v.group(1)} Posts"
            fixed_vac_count += 1

    # 5. Fix unbalanced parentheses in qualificationDetail
    qd = j.get('qualificationDetail', '')
    if qd and qd.count('(') != qd.count(')'):
        qd_fixed = re.sub(r'\s*\([^)]*$', '', qd).strip().rstrip('(- ')
        if qd.count('(') > qd.count(')'):
            qd_fixed = qd.rstrip(') ') + ')' * qd.count('(')
        else:
            qd_fixed = qd.rstrip(')')
        j['qualificationDetail'] = qd_fixed

# 6. Deduplicate duplicate entries created before title deduplication
def norm_key(job):
    t = re.sub(r'[^a-z0-9]+', ' ', job.get('title', '').lower()).strip()
    return t

best_by_title = {}
deduped = []
removed_ids = []
for j in jobs:
    k = norm_key(j)
    if k in best_by_title:
        prev = best_by_title[k]
        # Prefer whichever has real lastDate or shorter/cleaner slug (without repeated org)
        prev_score = (0 if 'check' in prev.get('lastDate', '').lower() else 2) + (0 if prev.get('id','').count(re.sub(r'[^a-z0-9]+','-',prev.get('org','').lower()).strip('-')) >= 2 else 1)
        curr_score = (0 if 'check' in j.get('lastDate', '').lower() else 2) + (0 if j.get('id','').count(re.sub(r'[^a-z0-9]+','-',j.get('org','').lower()).strip('-')) >= 2 else 1)
        if curr_score > prev_score:
            idx = deduped.index(prev)
            removed_ids.append(prev['id'])
            deduped[idx] = j
            best_by_title[k] = j
        else:
            removed_ids.append(j['id'])
    else:
        best_by_title[k] = j
        deduped.append(j)

jobs = deduped
print(f"Cleaned {fixed_dates_count} dates, {fixed_titles_count} titles, {fixed_vac_count} vacancies. Deduped {len(removed_ids)} duplicates.")

# 7. Live Backfill missing startDate/lastDate from FreeJobAlert
FJA_URLS = [
    "https://www.freejobalert.com/government-jobs/",
    "https://www.freejobalert.com/odisha-government-jobs/",
    "https://www.freejobalert.com/up-government-jobs/",
    "https://www.freejobalert.com/bihar-government-jobs/"
]
live_rows = []
for url in FJA_URLS:
    try:
        req = urllib.request.Request(url, headers={'User-Agent': multi_tracker.USER_AGENT})
        with urllib.request.urlopen(req, timeout=12) as resp:
            soup = BeautifulSoup(resp.read().decode('utf-8', errors='ignore'), 'html.parser')
            for tr in soup.find_all('tr'):
                tds = tr.find_all('td')
                if len(tds) < 4:
                    continue
                post_date_raw = ""
                last_date_raw = ""
                org_raw = ""
                title_raw = ""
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
                if not post_date_raw and len(tds) >= 6:
                    post_date_raw = tds[0].get_text(separator=' ', strip=True)
                    org_raw = tds[1].get_text(strip=True)
                    title_raw = tds[2].get_text(strip=True)
                    last_date_raw = tds[5].get_text(separator=' ', strip=True)

                s_val = multi_tracker.normalize_date_str(post_date_raw, False)
                l_val = multi_tracker.normalize_date_str(last_date_raw, True)
                org_c, title_c = multi_tracker.clean_fja_title_and_org(
                    org_raw or tds[1].get_text(strip=True),
                    title_raw or tds[2].get_text(strip=True)
                )
                vac_m = re.search(r'(\d+[\d,]*)\s*(posts|vacancies|post)', title_c, re.IGNORECASE)
                vac_c = f"{vac_m.group(1)} Posts" if vac_m else None
                if title_c:
                    live_rows.append((norm_key({'title': title_c}), org_c.lower(), s_val, l_val, vac_c))
    except Exception as e:
        print(f"[Backfill warning] {url}: {e}")

backfilled = 0
live_by_key = {r[0]: r for r in live_rows}
for j in jobs:
    k = norm_key(j)
    match = live_by_key.get(k)
    if match:
        _, _, s_val, l_val, vac_c = match
        if multi_tracker.apply_job_updates(j, s_val, l_val, vac_c):
            backfilled += 1

print(f"Backfilled/updated {backfilled} jobs from live FreeJobAlert tables.")

# 8. Mark expired/active accurately and regenerate static HTML + sitemap
jobs = multi_tracker.check_and_mark_expired(jobs)
multi_tracker.save_jobs(jobs)

# Remove orphaned HTML files in job/ for deduped IDs
valid_files = {f"{j['id']}.html" for j in jobs if j.get('id')}
removed_files = 0
for fname in os.listdir(JOB_DIR):
    if fname.endswith('.html') and fname not in valid_files:
        os.remove(os.path.join(JOB_DIR, fname))
        removed_files += 1
if removed_files:
    print(f"Removed {removed_files} orphaned static job HTML files.")

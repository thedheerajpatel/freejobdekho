import subprocess
import json
import re

# Read original jobs from git HEAD to restore uncorrupted source data
raw_json = subprocess.check_output(['git', 'show', 'HEAD:jobs-data.json'], cwd='/data/user/0/ai.antigem/files/home/projects/freejobdekho').decode('utf-8')
jobs = json.loads(raw_json)

print(f"Loaded {len(jobs)} jobs from git HEAD.")

fixed_dates_count = 0
fixed_titles_count = 0

for j in jobs:
    # 1. Clean startDate
    start = j.get('startDate', '').strip()
    if start and start != 'Check Notification':
        # E.g. "29/11/2629/11/2026", "29-11-2026", "29/11/26"
        m = re.search(r'(\d{1,2})[/-](\d{1,2})', start)
        if m:
            day = m.group(1).zfill(2)
            month = m.group(2).zfill(2)
            # Find year if present
            y_m = re.search(r'(202[4-9]|203[0-9])', start)
            year = y_m.group(1) if y_m else "2026"
            clean_date = f"{day}-{month}-{year}"
            j['startDate'] = clean_date
            fixed_dates_count += 1
        else:
            j['startDate'] = 'Check Notification'
    else:
        j['startDate'] = 'Check Notification'

    # 2. Clean lastDate
    last = j.get('lastDate', '').strip()
    if not last or last.lower() in ['none', 'null', 'check notification']:
        j['lastDate'] = 'Check Notification'
    else:
        is_ext = 'extend' in last.lower()
        m = re.search(r'(\d{1,2})[/-](\d{1,2})', last)
        if m:
            day = m.group(1).zfill(2)
            month = m.group(2).zfill(2)
            y_m = re.search(r'(202[4-9]|203[0-9])', last)
            year = y_m.group(1) if y_m else "2026"
            clean_ld = f"{day}-{month}-{year}"
            j['lastDate'] = f"Extended: {clean_ld}" if is_ext else clean_ld
        else:
            j['lastDate'] = 'Check Notification'

    # 3. Clean Title repetition
    title = j.get('title', '')
    org = j.get('org', '')
    if org and title.count(org) >= 2:
        pattern = rf'({re.escape(org)}\s*)+'
        new_title = re.sub(pattern, f"{org} ", title).strip()
        if 'Posts' in new_title:
            idx = new_title.find('Posts')
            new_title = new_title[:idx+5].strip()
        j['title'] = new_title
        fixed_titles_count += 1
    elif 'Posts' in title:
        m_glue = re.search(r'Posts([A-Z])', title)
        if m_glue:
            idx = title.find('Posts')
            j['title'] = title[:idx+5].strip()
            fixed_titles_count += 1

DATA_FILE = '/data/user/0/ai.antigem/files/home/projects/freejobdekho/jobs-data.json'
with open(DATA_FILE, 'w', encoding='utf-8') as f:
    json.dump(jobs, f, indent=2, ensure_ascii=False)

print(f"Cleaned {fixed_dates_count} dates.")
print(f"Cleaned {fixed_titles_count} titles.")
print("Saved cleaned jobs-data.json successfully.")

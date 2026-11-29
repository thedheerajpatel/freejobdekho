#!/usr/bin/env python3
"""
FreeJobDekho Autopilot Job Tracker
Monitors job notifications, formats them with AI/rules, updates jobs-data.json, and sends Telegram alerts.
"""
import os
import json
import time
import urllib.request
import urllib.parse
from datetime import datetime

JOBS_DATA_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'jobs-data.json')
TELEGRAM_BOT_TOKEN = os.environ.get('TELEGRAM_BOT_TOKEN')
TELEGRAM_CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID', '@freejobdekhoin')

def load_existing_jobs():
    if os.path.exists(JOBS_DATA_FILE):
        try:
            with open(JOBS_DATA_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"Error loading jobs: {e}")
    return []

def save_jobs(jobs):
    with open(JOBS_DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(jobs, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(jobs)} jobs to {JOBS_DATA_FILE}")

def send_telegram_alert(job):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        print("Telegram tokens not set. Skipping Telegram broadcast.")
        return False
    
    text = (
        f"🚨 *NEW SARKARI BHARTI ALERT* 🚨\n\n"
        f"📌 *Post:* {job['title']}\n"
        f"🏢 *Dept:* {job['org']}\n"
        f"👥 *Total Posts:* {job['vacancies']}\n"
        f"🎓 *Qualification:* {job['qualification']}\n"
        f"📅 *Last Date:* {job['lastDate']}\n"
        f"📍 *Location:* {job['state']}\n\n"
        f"👉 *Apply Online & Full Details:* https://freejobdekho.in/\n\n"
        f"🔔 Join @FreeJobDekho for fastest updates!"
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
        with urllib.request.urlopen(req, timeout=10) as resp:
            print(f"Telegram alert sent for: {job['title']}")
            return True
    except Exception as e:
        print(f"Telegram broadcast error: {e}")
        return False

def run_tracker():
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Starting FreeJobDekho Autopilot Tracker...")
    existing = load_existing_jobs()
    existing_ids = {j['id'] for j in existing}
    
    print(f"Loaded {len(existing)} existing posts.")
    print("Tracker ready for automated ingestion.")

if __name__ == '__main__':
    run_tracker()

#!/usr/bin/env python3
"""Generate llms.txt from jobs-data.json for FreeJobDekho.in."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
JOBS_FILE = ROOT / "jobs-data.json"
OUT_FILE = ROOT / "llms.txt"
JOB_DIR = ROOT / "job"

SECTIONS = [
    ("latest-jobs", "Latest Government Jobs (Sarkari Naukri)", 40),
    ("admit-card", "Admit Cards & Exam City Intimation", 25),
    ("results", "Exam Results & Merit Lists", 20),
    ("answer-key", "Official Answer Keys & Cut-Offs", 15),
]


def format_job_line(item: dict) -> str:
    """Format one active job entry as a markdown bullet for llms.txt."""
    job_id = item.get("id", "").strip()
    title = item.get("title", "").strip()
    url = f"https://freejobdekho.in/job/{job_id}.html"
    details = []
    if item.get("org"):
        details.append(f"Org: {item['org']}")
    if item.get("state"):
        details.append(f"Region: {item['state']}")
    if item.get("vacancies") and item["vacancies"] != "Various Posts":
        details.append(f"Vacancies: {item['vacancies']}")
    if item.get("qualification"):
        details.append(f"Eligibility: {item['qualification']}")
    if item.get("lastDate") and item["lastDate"] != "Check Notification":
        details.append(f"Last Date: {item['lastDate']}")
    meta = " | ".join(details)
    return f"- [{title}]({url}): {meta}" if meta else f"- [{title}]({url})"


def main() -> None:
    jobs = json.loads(JOBS_FILE.read_text(encoding="utf-8"))
    active = [
        j
        for j in jobs
        if not j.get("isExpired", False)
        and j.get("status", "Active") == "Active"
        and j.get("id")
        and (JOB_DIR / f"{j['id']}.html").exists()
    ]

    counts = {}
    for cat, _, _ in SECTIONS:
        counts[cat] = sum(1 for j in active if j.get("category") == cat)

    lines = [
        "# FreeJobDekho.in",
        "",
        "> India's trusted Sarkari Naukri, Government Job Notifications, Admit Cards, Exam Results, and Official Answer Key portal. Tracks Central & State Government recruitments (SSC, UPSC, Railway RRB, IBPS/SBI Banking, Police, Defence, Teaching, PSU) with direct official apply links and eligibility summaries.",
        "",
        "## Portal Overview & Navigation",
        "- **Homepage**: https://freejobdekho.in/",
        "- **Sitemap**: https://freejobdekho.in/sitemap.xml",
        "- **About / Contact / Disclaimer / Privacy**: https://freejobdekho.in/about.html | https://freejobdekho.in/contact.html | https://freejobdekho.in/disclaimer.html | https://freejobdekho.in/privacy-policy.html",
        f"- **Live Tracking Summary**: {len(active)} active notifications ({counts.get('latest-jobs', 0)} Latest Jobs, {counts.get('admit-card', 0)} Admit Cards, {counts.get('results', 0)} Results, {counts.get('answer-key', 0)} Answer Keys).",
        "- **Update Frequency**: Automated verification against official recruitment boards every 30 minutes.",
        "",
        "## Related Student Utility Portal (AllToolBox.in)",
        "- [AllToolBox.in](https://alltoolbox.in/): Free 100% client-side exam form utilities for candidates applying to jobs listed on FreeJobDekho.in — including SSC/UPSC Photo Resizer (20KB-50KB), Signature Resizer (10KB-20KB), Signature Background Cleaner, ID Front-Back Merger, PDF Compressor, and 8th CPC Salary Calculator.",
        "",
        "## Evergreen Exam & Eligibility Guides",
        "- [All Exam Guides](https://freejobdekho.in/guides/): Central & State govt exam handbooks.",
        "- [DV & OBC/EWS Validity Checklist](https://freejobdekho.in/guides/govt-exam-document-verification-checklist): SSC, RRB & Bank Document Verification and crucial date rules.",
        "- [Photo & Signature Size Rules](https://freejobdekho.in/guides/ssc-upsc-photo-signature-size-rules): SSC, UPSC, IBPS photo & signature rejection fixes.",
        "- [Age Limit & Relaxation Rules](https://freejobdekho.in/guides/ssc-cgl-chsl-age-limit-calculation-rules): 1 Jan / 1 Aug cut-off dates and OBC/SC/ST/PwBD relaxations.",
        "- [Army Agniveer Physical Standards](https://freejobdekho.in/guides/army-agniveer-physical-test-height-chest-running): 1600m run marks, beam pull-ups, chest & height chart.",
        "- [8th Pay Commission Salary Guide](https://freejobdekho.in/guides/8th-pay-commission-salary-level-1-to-12-guide): Level 1 to Level 12 basic pay, fitment factor, HRA & NPS breakdown.",
        "",
    ]

    for cat, heading, limit in SECTIONS:
        items = [j for j in active if j.get("category") == cat]
        items.sort(
            key=lambda x: (1 if x.get("isHot") else 0, x.get("postedAt", "")),
            reverse=True,
        )
        lines.append(f"## {heading} ({len(items)} Active)")
        for item in items[:limit]:
            lines.append(format_job_line(item))
        lines.append("")

    OUT_FILE.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")
    print(f"Wrote {OUT_FILE} ({len(lines)} lines, {len(active)} active indexed)")


if __name__ == "__main__":
    main()

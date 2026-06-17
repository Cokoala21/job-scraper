"""Working Nomads (workingnomads.com) — public JSON feed of remote jobs.
All listings are remote; we keep those open to Latin America / worldwide so
they're realistically applicable from Colombia."""
import re

import pandas as pd
import requests

API_URL = "https://www.workingnomads.com/api/exposed_jobs/"
HEADERS = {"User-Agent": "Mozilla/5.0 (Job Search Tool)"}

# Region strings that include Colombia-based applicants.
_LATAM_HINTS = ("latin america", "latam", "americas", "south america",
                "worldwide", "anywhere", "global")


def search_workingnomads(keywords: str = "", limit: int = 50,
                         latam_only: bool = True, log=None) -> pd.DataFrame:
    try:
        resp = requests.get(API_URL, headers=HEADERS, timeout=20)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        print(f"[workingnomads] Error: {e}")
        if log:
            log(f"workingnomads: error ({e})")
        return pd.DataFrame()

    jobs = data if isinstance(data, list) else []
    terms = [t for t in (keywords or "").lower().split() if t]

    rows = []
    for j in jobs:
        title = j.get("title", "") or ""
        tags = j.get("tags", "") or ""
        desc = j.get("description", "") or ""
        loc = j.get("location", "") or ""

        if terms and not any(t in f"{title} {tags} {desc}".lower() for t in terms):
            continue
        # Region filter: keep worldwide/LATAM-eligible (or unspecified) postings.
        if latam_only and loc and not any(h in loc.lower() for h in _LATAM_HINTS):
            continue

        rows.append({
            "site": "workingnomads",
            "title": title,
            "company": j.get("company_name", ""),
            "location": loc or "Remote",
            "job_url": j.get("url", ""),
            "date_posted": str(j.get("pub_date", ""))[:10],
            "is_remote": True,
            "salary_range": "",
            "description": _strip_html(desc),
            "tags": tags,
        })
        if len(rows) >= limit:
            break

    if log:
        log(f"workingnomads: {len(rows)} jobs")
    return pd.DataFrame(rows)


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text or "").strip()

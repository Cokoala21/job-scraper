"""Get on Board (getonbrd.com) — public JSON:API. LATAM-focused tech jobs,
strong coverage in Colombia. Keeps remote roles and Colombia-based roles."""
import datetime
import re

import pandas as pd
import requests

API_URL = "https://www.getonbrd.com/api/v0/search/jobs"
HEADERS = {"User-Agent": "Mozilla/5.0 (Job Search Tool)"}


def search_getonboard(keywords: str = "", limit: int = 20,
                      remote_only: bool = False, log=None) -> pd.DataFrame:
    params = [
        ("query", keywords or ""),
        ("per_page", str(max(1, min(limit, 100)))),
        ("expand[]", "company"),
    ]
    try:
        resp = requests.get(API_URL, headers=HEADERS, params=params, timeout=20)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        print(f"[getonboard] Error: {e}")
        if log:
            log(f"getonboard: error ({e})")
        return pd.DataFrame()

    rows = []
    for item in data.get("data", []) if isinstance(data, dict) else []:
        a = item.get("attributes", {})
        countries = a.get("countries") or []
        is_remote = bool(a.get("remote"))
        # Colombia focus: keep remote roles and Colombia-based roles only.
        if not (is_remote or "Colombia" in countries):
            continue
        if remote_only and not is_remote:
            continue

        company = ""
        try:
            company = a["company"]["data"]["attributes"]["name"]
        except (KeyError, TypeError):
            company = ""

        rows.append({
            "site": "getonboard",
            "title": a.get("title", ""),
            "company": company,
            "location": "Remote" if is_remote else ", ".join(countries),
            "job_url": item.get("links", {}).get("public_url", ""),
            "date_posted": _date(a.get("published_at")),
            "is_remote": is_remote,
            "salary_range": _salary(a),
            "description": _strip_html(a.get("description", "")),
            "tags": "",
            "applicants": a.get("applications_count"),
        })

    if log:
        log(f"getonboard: {len(rows)} jobs")
    return pd.DataFrame(rows)


def _salary(a: dict) -> str:
    lo, hi = a.get("min_salary"), a.get("max_salary")
    try:
        if lo and hi:
            return f"${int(lo):,} – ${int(hi):,}/yr"
        if lo:
            return f"${int(lo):,}+/yr"
    except (ValueError, TypeError):
        pass
    return ""


def _date(pub) -> str:
    if isinstance(pub, (int, float)):
        try:
            return datetime.datetime.utcfromtimestamp(int(pub)).strftime("%Y-%m-%d")
        except (ValueError, OSError, OverflowError):
            return ""
    if isinstance(pub, str):
        return pub[:10]
    return ""


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text or "").strip()

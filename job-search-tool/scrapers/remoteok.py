import requests
import pandas as pd


API_URL = "https://remoteok.com/api"
HEADERS = {"User-Agent": "Mozilla/5.0 (Job Search Tool)"}


def search_remoteok(keywords: str = "", limit: int = 50) -> pd.DataFrame:
    try:
        resp = requests.get(API_URL, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except Exception as e:
        print(f"[remoteok] Error: {e}")
        return pd.DataFrame()

    # First element is API metadata — skip it
    jobs = [j for j in data if isinstance(j, dict) and j.get("position")]

    if keywords:
        terms = keywords.lower().split()
        jobs = [
            j for j in jobs
            if any(
                term in (
                    j.get("position", "") + " " +
                    j.get("company", "") + " " +
                    " ".join(j.get("tags", []))
                ).lower()
                for term in terms
            )
        ]

    rows = []
    for j in jobs[:limit]:
        rows.append({
            "site": "remoteok",
            "title": j.get("position", ""),
            "company": j.get("company", ""),
            "location": "Remote",
            "job_url": j.get("url", ""),
            "date_posted": j.get("date", "")[:10] if j.get("date") else "",
            "is_remote": True,
            "salary_range": _fmt_salary(j),
            "description": _strip_html(j.get("description", "")),
            "tags": ", ".join(j.get("tags", [])),
        })

    return pd.DataFrame(rows)


def _fmt_salary(job: dict) -> str:
    lo, hi = job.get("salary_min"), job.get("salary_max")
    if lo and hi:
        return f"${int(lo):,} – ${int(hi):,}/yr"
    if lo:
        return f"${int(lo):,}+/yr"
    return ""


def _strip_html(text: str) -> str:
    import re
    return re.sub(r"<[^>]+>", " ", text).strip()

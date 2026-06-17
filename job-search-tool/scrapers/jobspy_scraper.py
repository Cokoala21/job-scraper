import time
import pandas as pd
from typing import Callable, List, Optional


SALARY_INTERVALS = {
    "yearly": "/yr",
    "monthly": "/mo",
    "weekly": "/wk",
    "hourly": "/hr",
}

# Substrings that hint a response was throttled / challenged rather than a
# plain bug. These are worth a backoff-and-retry; other errors usually aren't.
_RATE_LIMIT_HINTS = (
    "429", "rate limit", "too many", "captcha", "challenge",
    "blocked", "forbidden", "403", "timed out", "timeout",
)


def search_jobs(
    keywords: str,
    location: str = "",
    sites: Optional[List[str]] = None,
    results_per_site: int = 20,
    hours_old: int = 168,
    is_remote: bool = False,
    country: str = "Colombia",
    also_terms: Optional[List[str]] = None,
    max_retries: int = 2,
    base_delay: float = 2.0,
    log: Optional[Callable[[str], None]] = None,
) -> pd.DataFrame:
    """Scrape jobspy sites one at a time so we can space out requests and
    isolate a single site's failure (rate limit / CAPTCHA) from the rest.

    ``also_terms`` adds extra search passes (e.g. a Spanish translation of the
    query); results from all passes are merged and de-duplicated.

    Returns a DataFrame, or a 1-column ``error`` DataFrame if jobspy is missing.
    """
    try:
        from jobspy import scrape_jobs
    except ImportError:
        return pd.DataFrame(columns=["error"])

    if not sites:
        sites = ["linkedin", "indeed", "glassdoor"]

    # De-duplicated, order-preserving list of search terms to run.
    terms = [keywords] + [t for t in (also_terms or []) if t and t != keywords]

    def _log(msg: str) -> None:
        print(f"[jobspy] {msg}")
        if log:
            log(msg)

    frames = []
    first_request = True
    for site in sites:
        for term in terms:
            if not first_request:  # subtle delay between every request
                time.sleep(base_delay)
            first_request = False
            label = site if term == keywords else f"{site} (es: '{term}')"
            df = _scrape_one(
                scrape_jobs, site, term, location, results_per_site,
                hours_old, is_remote, country, max_retries, base_delay, _log, label,
            )
            if df is not None and not df.empty:
                frames.append(df)

    if not frames:
        return pd.DataFrame()

    out = pd.concat(frames, ignore_index=True)

    # De-dup across passes: by URL when present, else by title+company.
    if "job_url" in out.columns:
        url = out["job_url"].astype(str)
        out["_dedup"] = url.where(
            url.str.startswith("http"),
            out.get("title", "").astype(str) + "|" + out.get("company", "").astype(str),
        )
        before = len(out)
        out = out.drop_duplicates(subset="_dedup").drop(columns="_dedup").reset_index(drop=True)
        if before != len(out):
            _log(f"merged passes: {before} -> {len(out)} after de-dup")

    out["salary_range"] = out.apply(_format_salary, axis=1)
    return out


def _scrape_one(scrape_jobs, site, term, location, n, hours_old,
                is_remote, country, max_retries, base_delay, log, label=None) -> pd.DataFrame:
    label = label or site
    attempt = 0
    while True:
        try:
            df = scrape_jobs(
                site_name=[site],
                search_term=term,
                location=location if location else ("Remote" if is_remote else ""),
                results_wanted=n,
                hours_old=hours_old,
                country_indeed=country,
                is_remote=is_remote,
            )
            count = 0 if df is None or df.empty else len(df)
            log(f"{label}: {count} jobs")
            return df if df is not None else pd.DataFrame()

        except Exception as e:
            msg = str(e).lower()
            is_rate = any(h in msg for h in _RATE_LIMIT_HINTS)
            if attempt < max_retries:
                wait = base_delay * (2 ** attempt)  # exponential backoff
                kind = "rate-limited / CAPTCHA" if is_rate else "error"
                log(f"{label}: {kind} ({e}); retrying in {wait:.0f}s "
                    f"(attempt {attempt + 1}/{max_retries})")
                time.sleep(wait)
                attempt += 1
                continue
            log(f"{label}: gave up after {attempt + 1} attempts ({e})")
            return pd.DataFrame()


def _format_salary(row) -> str:
    min_a = row.get("min_amount")
    max_a = row.get("max_amount")
    interval = row.get("interval", "")
    suffix = SALARY_INTERVALS.get(str(interval).lower(), "")

    try:
        if pd.notna(min_a) and pd.notna(max_a):
            return f"${int(min_a):,} – ${int(max_a):,}{suffix}"
        if pd.notna(min_a):
            return f"${int(min_a):,}+{suffix}"
    except (ValueError, TypeError):
        pass
    return ""

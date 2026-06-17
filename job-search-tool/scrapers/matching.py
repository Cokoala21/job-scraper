"""Local, dependency-free CV ↔ job matching heuristic.

We avoid heavy ML deps (scikit-learn etc.) and instead use a weighted
token-overlap score that behaves like a lightweight TF-IDF recall:

  * "key terms" (target roles, core skills, preferred keywords) are the
    signal you care about most -> 70% of the score.
  * the broader CV text contributes the remaining 30% (amplified, since a
    single job posting will only ever echo a fraction of a full CV).
"""
import re
from typing import Dict, Set

_TOKEN_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9+#.]*")

# Small, hand-picked stopword list — enough to stop generic words from
# inflating the overlap without dragging in a full NLP corpus.
_STOPWORDS = {
    "the", "and", "for", "with", "you", "your", "our", "are", "will", "this",
    "that", "have", "has", "from", "all", "any", "can", "but", "not", "out",
    "who", "how", "why", "what", "when", "where", "they", "them", "their",
    "a", "an", "to", "of", "in", "on", "as", "at", "be", "is", "or", "we",
    "it", "by", "if", "do", "so", "up", "us", "job", "role", "team", "work",
    "working", "experience", "years", "year", "company", "looking", "join",
}


def tokenize(text: str) -> Set[str]:
    """Lowercase word/skill tokens, stopwords and 1-char noise removed."""
    if not text:
        return set()
    return {
        t.lower()
        for t in _TOKEN_RE.findall(text)
        if len(t) > 1 and t.lower() not in _STOPWORDS
    }


def build_profile(cv_text: str, roles: str, skills: str, keywords: str) -> Dict[str, Set[str]]:
    """Split the profile into 'key terms' (high signal) and broad CV terms."""
    key_terms = tokenize(roles) | tokenize(skills) | tokenize(keywords)
    cv_terms = tokenize(cv_text)
    return {"key_terms": key_terms, "cv_terms": cv_terms}


def score_job(job_text: str, profile: Dict[str, Set[str]]) -> float:
    """Return a 0–100 match score for a job's combined text vs. the profile."""
    key_terms = profile.get("key_terms", set())
    cv_terms = profile.get("cv_terms", set())
    if not (key_terms or cv_terms):
        return 0.0

    job_tokens = tokenize(job_text)
    if not job_tokens:
        return 0.0

    key_hit = len(key_terms & job_tokens) / len(key_terms) if key_terms else 0.0
    cv_hit = len(cv_terms & job_tokens) / len(cv_terms) if cv_terms else 0.0

    # Amplify the CV component (x3, capped at 1.0): a posting echoing even a
    # third of your CV vocabulary is a strong signal.
    score = 100 * (0.70 * key_hit + 0.30 * min(cv_hit * 3, 1.0))
    return round(score, 1)


def matched_terms(job_text: str, profile: Dict[str, Set[str]], limit: int = 8) -> list:
    """The overlapping key terms, for display as chips on the job card."""
    job_tokens = tokenize(job_text)
    hits = sorted(profile.get("key_terms", set()) & job_tokens)
    return hits[:limit]

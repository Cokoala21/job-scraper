"""Local, dependency-free ATS (Applicant Tracking System) optimizer.

Pairs the user's CV against (a) their stated target roles/skills/keywords and
(b) the keywords that actually dominate the jobs we scraped, then reports an
ATS-readiness score, a keyword gap analysis, and formatting warnings — and
returns a cleaned, single-column, ATS-friendly version of the CV.

It deliberately does NOT invent experience: missing keywords are surfaced as
labeled *suggestions* to incorporate where truthful, never claimed as skills.
"""
import re
from collections import Counter
from typing import Dict, List

from scrapers import matching

# Section name -> heading words an ATS expects to find.
_SECTION_HINTS = {
    "summary": ["summary", "objective", "profile", "about me"],
    "experience": ["experience", "employment", "work history", "professional"],
    "education": ["education", "academic", "degree"],
    "skills": ["skills", "competencies", "technologies", "technical"],
}

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE_RE = re.compile(r"\+?\d[\d\s().-]{7,}\d")
# Fancy bullets / glyphs that some ATS parsers mangle -> normalize to "- ".
_BAD_BULLETS = ["•", "▪", "●", "◦", "‣", "·", "∙", "►", "➤", "*"]


def market_keywords(job_texts: List[str], top_n: int = 25) -> List[str]:
    """Most common meaningful tokens across the scraped job postings."""
    counter: Counter = Counter()
    for text in job_texts:
        counter.update(matching.tokenize(text))
    return [w for w, _ in counter.most_common(top_n * 2) if not w.isdigit()][:top_n]


def analyze(cv_text: str, key_terms: List[str], market_terms: List[str]) -> Dict:
    """Produce an ATS-readiness report for the CV."""
    cv_tokens = matching.tokenize(cv_text)
    # Ordered, de-duplicated target vocabulary: user's own terms first.
    target = list(dict.fromkeys(list(key_terms) + list(market_terms)))
    present = [t for t in target if t in cv_tokens]
    missing = [t for t in target if t not in cv_tokens]
    coverage = len(present) / len(target) if target else 0.0

    lower = cv_text.lower()
    sections = {name: any(h in lower for h in hints)
                for name, hints in _SECTION_HINTS.items()}

    warnings: List[str] = []
    for name, found in sections.items():
        if not found:
            warnings.append(f"No clear **{name.title()}** section detected.")
    if not _EMAIL_RE.search(cv_text):
        warnings.append("No email address found — ATS parsers expect contact info.")
    if not _PHONE_RE.search(cv_text):
        warnings.append("No phone number found.")
    if any(b in cv_text for b in _BAD_BULLETS):
        warnings.append("Uses special bullet glyphs — replace with plain `-` for reliable parsing.")
    if "\t" in cv_text:
        warnings.append("Contains tabs / column layout — ATS reads single-column text most reliably.")

    words = len(cv_text.split())
    if 0 < words < 150:
        warnings.append(f"CV is short ({words} words) — consider adding detail.")
    elif words > 1200:
        warnings.append(f"CV is long ({words} words) — consider trimming to the most relevant content.")

    # Score: 60% keyword coverage, 25% section completeness, 15% formatting.
    section_score = sum(sections.values()) / len(sections)
    fmt_flags = sum(1 for w in warnings
                    if any(k in w for k in ("bullet", "tab", "email", "phone")))
    fmt_score = max(0.0, 1 - 0.2 * fmt_flags)
    ats = 100 * (0.60 * coverage + 0.25 * section_score + 0.15 * fmt_score)

    return {
        "ats_score": round(ats, 1),
        "coverage": round(coverage * 100, 1),
        "present": present,
        "missing": missing,
        "sections": sections,
        "warnings": warnings,
        "word_count": words,
    }


def optimize(cv_text: str, missing: List[str]) -> str:
    """Return a cleaned, ATS-friendly version of the CV.

    Safe transforms only: normalize bullets/whitespace to single-column plain
    text, then append a clearly-labeled keyword-suggestion block (NOT presented
    as claimed experience).
    """
    text = cv_text
    for bullet in _BAD_BULLETS:
        text = text.replace(bullet, "-")
    text = text.replace("\t", " ")
    text = re.sub(r"[ ]{3,}", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()

    if missing:
        kw_line = ", ".join(sorted(set(missing)))
        text += (
            "\n\n"
            "SUGGESTED KEYWORDS TO INCORPORATE (where they reflect your real experience)\n"
            f"- {kw_line}\n"
        )
    return text


def build_llm_prompt(cv_text: str, target_roles: str, missing: List[str],
                     market_terms: List[str]) -> str:
    """A copy-paste prompt that hands an external LLM everything it needs to
    rewrite the CV for ATS — works in ChatGPT, Gemini, or Claude."""
    roles = target_roles.strip() or "the roles I am targeting"
    missing_line = ", ".join(sorted(set(missing))) or "(none — coverage is already strong)"
    market_line = ", ".join(market_terms) or "(no market data available)"
    return f"""You are an expert resume writer and ATS (Applicant Tracking System) optimization specialist.

Rewrite my CV below so it ranks well in ATS software for {roles}, while staying truthful.

Rules:
1. Do NOT invent experience, employers, dates, or skills I don't have. Only rephrase, reorganize, and surface what is already true.
2. Use a clean, single-column, ATS-friendly layout: standard section headings (Summary, Experience, Skills, Education), plain `-` bullets, no tables/columns/graphics.
3. Naturally weave in the missing keywords below ONLY where they genuinely apply to my experience. Flag any keyword you could not justify rather than forcing it.
4. Lead bullets with strong action verbs and quantify impact where the source material allows.
5. Keep it concise (ideally one page of content).

Keywords I appear to be MISSING vs. my targets and the current job market:
{missing_line}

Keywords currently common in the live job market for these roles:
{market_line}

After the rewritten CV, add a short section "Changes made" summarizing what you adjusted and listing any keywords you intentionally left out (and why).

=== MY CURRENT CV ===
{cv_text.strip()}
=== END CV ===
"""

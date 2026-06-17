"""Application assistant: a persistent application tracker plus per-job
cover-letter prompt generation. No ToS-violating auto-submit — the human
stays in the loop and clicks apply."""
import json
import os
from typing import Dict

STATUS_OPTIONS = ["—", "Saved", "Applied", "Interviewing", "Offer", "Rejected"]


def load(path: str) -> Dict[str, dict]:
    """Load the tracker from disk; tolerate a missing/corrupt file."""
    if not os.path.exists(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, OSError):
        return {}


def save(path: str, data: Dict[str, dict]) -> None:
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except OSError:
        pass


def build_tailor_prompt(cv_text: str, job_title: str, company: str,
                        job_description: str, target_roles: str = "") -> str:
    """A per-listing prompt: read what THIS job asks for, then tailor both the
    CV and a cover letter to it. Auto-matches the listing's language (so a
    Spanish posting yields Spanish output — useful for the Colombia market)."""
    company = company.strip() or "the company"
    job_title = job_title.strip() or "this role"
    desc = (job_description or "").strip()
    if len(desc) > 4000:
        desc = desc[:4000] + " …(truncated)"
    return f"""You are an expert resume writer, ATS optimization specialist, and career coach.

I am applying to the role below. Tailor BOTH my CV and a cover letter specifically to THIS listing.

Role: {job_title}
Company: {company}

Step 1 — Analyze the listing. Extract its must-have requirements, key skills, tools, and the exact keywords/phrases the employer uses (these matter for ATS).

Step 2 — Tailored, ATS-optimized CV. Reorder and rephrase my CV to foreground the experience that matches this listing, weaving in the listing's exact keywords ONLY where they truthfully apply. Use single-column plain text, `-` bullets, and standard headings. Do NOT invent experience, employers, dates, or skills.

Step 3 — Tailored cover letter. Write a concise cover letter (3 short paragraphs, under 300 words) mapping my real experience to this listing's needs and mirroring its language.

Step 4 — Gaps. List any must-have requirements my background does not clearly cover, instead of fabricating them.

Step 5 — Language. Write the Tailored CV and Cover letter in the SAME LANGUAGE as the job description below. If the listing is in Spanish, respond in Spanish.

Output four clearly separated sections: "Listing requirements", "Tailored CV", "Cover letter", "Gaps to address".

=== JOB DESCRIPTION ===
{desc or "(no description available — infer from the role title and ask me for anything you need)"}
=== END JOB DESCRIPTION ===

=== MY CURRENT CV ===
{cv_text.strip() or "(no CV provided — ask me for the details you need)"}
=== END CV ===
"""


def build_cover_letter_prompt(cv_text: str, job_title: str, company: str,
                              job_description: str, target_roles: str) -> str:
    """A copy-paste prompt to draft a tailored cover letter in any LLM."""
    company = company.strip() or "the company"
    job_title = job_title.strip() or "this role"
    desc = (job_description or "").strip()
    if len(desc) > 3000:
        desc = desc[:3000] + " …(truncated)"
    return f"""You are an expert career writer. Draft a concise, tailored cover letter for me.

Role: {job_title}
Company: {company}

Rules:
1. Use ONLY facts present in my CV below — do not invent experience, metrics, or employers.
2. 3 short paragraphs, under 300 words: (a) why this role/company, (b) the 2-3 most relevant things I've done mapped to the job's needs, (c) a brief close.
3. Professional but human tone — no clichés like "I am writing to apply" or "team player".
4. Mirror key language from the job description where it truthfully fits.
5. End with: "If any claim isn't supported by my CV, flag it instead of including it."

=== JOB DESCRIPTION ===
{desc or "(no description available — infer from the role title)"}
=== END JOB DESCRIPTION ===

=== MY CV ===
{cv_text.strip() or "(no CV provided — ask me for the details you need)"}
=== END CV ===
"""

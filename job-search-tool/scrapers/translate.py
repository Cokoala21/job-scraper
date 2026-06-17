"""Tiny EN→ES glossary for bilingual job search in the Colombian market.

Not a full translator — just maps the role/skill words that actually differ
between English and Spanish job postings so an English query also surfaces
local Spanish listings (e.g. "developer" -> "desarrollador").
"""
import re
from typing import Optional

# Longer (multi-word) keys are applied first so "data scientist" beats "data".
GLOSSARY = {
    "software developer": "desarrollador de software",
    "data scientist": "científico de datos",
    "data analyst": "analista de datos",
    "data engineer": "ingeniero de datos",
    "product manager": "gerente de producto",
    "project manager": "gerente de proyecto",
    "product designer": "diseñador de producto",
    "customer support": "soporte al cliente",
    "machine learning": "aprendizaje automático",
    "full stack": "full stack",
    "developer": "desarrollador",
    "engineer": "ingeniero",
    "designer": "diseñador",
    "analyst": "analista",
    "manager": "gerente",
    "accountant": "contador",
    "lawyer": "abogado",
    "teacher": "profesor",
    "nurse": "enfermero",
    "salesperson": "vendedor",
    "sales": "ventas",
    "marketing": "mercadeo",
    "designer/ux": "diseñador ux",
    "consultant": "consultor",
    "administrator": "administrador",
    "support": "soporte",
    "intern": "practicante",
    "internship": "práctica",
    "remote": "remoto",
    "writer": "redactor",
    "recruiter": "reclutador",
    "researcher": "investigador",
}


def to_spanish(keywords: str) -> Optional[str]:
    """Return a Spanish variant of the keyword string, or None if nothing maps."""
    if not keywords or not keywords.strip():
        return None
    text = keywords
    changed = False
    for en in sorted(GLOSSARY, key=len, reverse=True):
        pattern = re.compile(rf"\b{re.escape(en)}\b", re.IGNORECASE)
        if pattern.search(text):
            text = pattern.sub(GLOSSARY[en], text)
            changed = True
    norm = text.strip().lower() != keywords.strip().lower()
    return text if (changed and norm) else None

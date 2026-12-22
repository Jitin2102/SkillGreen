import re

from config.constants import MAX_RELEVANT_SKILLS

ENVIRONMENTAL_SKILLS = {
    "carbon accounting",
    "renewable energy",
    "environmental impact assessment",
    "supply chain sustainability",
}

SOCIAL_SKILLS = {
    "diversity & inclusion",
    "community engagement",
}

GOVERNANCE_SKILLS = {
    "corporate governance",
    "regulatory compliance",
    "risk management",
}

_CERT_PATTERNS = (
    r"\bcfa\s+(?:certificate\s+in\s+)?esg\b",
    r"\bgri\s+(?:certified|professional)\b",
    r"\bleed\s*(?:ap|ga|green\s+associate|accredited)?\b",
    r"\b(?:garp\s+)?scr\b",
    r"\b(?:sasb|issb)\s*fsa\b",
    r"\bfsa\s+credential\b",
    r"\bcesga\b",
    r"\biso\s*14001\s+(?:lead\s+)?auditor\b",
    r"\b(?:certified\s+)?sustainability\s+(?:practitioner|professional|analyst)\b",
    r"\besg\s+(?:certification|certificate|certified)\b",
)


def detect_esg_certification(raw_text: str | None) -> bool:
    if not raw_text:
        return False
    text = raw_text.lower()
    return any(re.search(pattern, text) for pattern in _CERT_PATTERNS)


def infer_predict_fields_from_skills(
    skills: list[str], raw_text: str | None = None
) -> dict:
    skill_set = set(skills or [])

    return {
        "environmental_project_exposure": bool(skill_set & ENVIRONMENTAL_SKILLS),
        "social_impact_exposure": bool(skill_set & SOCIAL_SKILLS),
        "governance_exposure": bool(skill_set & GOVERNANCE_SKILLS),
        "has_esg_certification": detect_esg_certification(raw_text),
        "relevant_skills_count": min(len(skill_set), MAX_RELEVANT_SKILLS),
    }

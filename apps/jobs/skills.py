"""Helpers for turning typed skill text into a clean list (reused in Phase 7)."""
import re

MAX_SKILLS = 30
MAX_SKILL_LENGTH = 50


def parse_skills(text):
    """
    'Python, SQL; machine  learning\\nPython' -> ['Python', 'SQL', 'machine learning']
    Splits on comma, semicolon, new line and the Arabic comma. Removes duplicates
    (ignoring capital letters) but keeps the first spelling.
    """
    seen, skills = set(), []
    for part in re.split(r"[,;\n\u060c]+", text or ""):
        skill = " ".join(part.split())
        if skill and skill.lower() not in seen:
            seen.add(skill.lower())
            skills.append(skill)
    return skills

"""Finds the highest education level and the years of experience in CV text."""
import re
from datetime import date

from .cv_sections import split_sections

# Education levels, lowest to highest
LEVEL_RANK = {"HIGH_SCHOOL": 1, "DIPLOMA": 2, "BACHELOR": 3, "MASTER": 4, "PHD": 5}
LEVEL_LABELS = {
    "HIGH_SCHOOL": "High school / intermediate",
    "DIPLOMA": "Diploma / associate degree",
    "BACHELOR": "Bachelor's degree",
    "MASTER": "Master's degree",
    "PHD": "PhD / doctorate",
}

_MS_NOT_DEGREE = r"(?!\s*(?:Office|Excel|Word|Project|SQL|Access|Teams|Azure|Visio|Power|Dynamics|Outlook))"
_I = re.IGNORECASE
_DEGREE_PATTERNS = {
    "PHD": [re.compile(r"\b(?:Ph\.?\s?D\.?|Doctorate|Doctor of Philosophy)(?!\w)", _I)],
    "MASTER": [
        re.compile(r"\b(?:Master(?:'s|\u2019s|s)?|M\.?Sc\.?|MBA|M\.?Phil|M\.?Eng|M\.?Tech|MCA)(?!\w)", _I),
        re.compile(r"\bMS\b" + _MS_NOT_DEGREE),
        re.compile(r"\bM\.S\.?(?!\w)"),
    ],
    "BACHELOR": [
        re.compile(r"\b(?:Bachelor(?:'s|\u2019s|s)?|B\.?Sc\.?|BBA|B\.?Eng|B\.?Tech|BCS|BSCS|BSSE|BSAI|BSIT|BCA)(?!\w)", _I),
        re.compile(r"\bBS\b"),
        re.compile(r"\bB\.S\.?(?!\w)"),
        re.compile(r"\bB\.?E\.(?!\w)"),
    ],
    "DIPLOMA": [re.compile(r"\b(?:Diploma|Associate(?:'s|\u2019s)? (?:degree|of))", _I)],
    "HIGH_SCHOOL": [
        re.compile(r"\b(?:F\.?Sc\.?|HSSC|Intermediate|A[- ]Levels?|High School|Higher Secondary)(?!\w)", _I),
    ],
}


def degree_levels_in(text):
    """Set of level codes mentioned in `text`."""
    return {level for level, patterns in _DEGREE_PATTERNS.items() if any(p.search(text) for p in patterns)}


def extract_education(text, sections=None):
    """Returns (highest level code or '', list of up to 5 education lines)."""
    sections = sections or split_sections(text)
    scopes = [sections.text_of(text, "education"), text] if sections.has("education") else [text]
    for scope in scopes:  # look in the Education section first, then everywhere
        entries, levels = [], set()
        for line in scope.splitlines():
            found = degree_levels_in(line)
            line = " ".join(line.split())
            if found and line and line[:160] not in entries:
                entries.append(line[:160])
                levels |= found
        if levels:
            best = max(levels, key=LEVEL_RANK.get)
            return best, entries[:5]
    return "", []


# ------------------------------------------------------------------ experience
_MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_MONTH_NUMBER = {name: i + 1 for i, name in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_RANGE = re.compile(
    rf"(?:(?P<m1>{_MONTH})\.?,?\s+)?(?P<y1>(?:19|20)\d{{2}})\s*(?:-|\u2013|\u2014|to|until)\s*"
    rf"(?:(?P<m2>{_MONTH})\.?,?\s+)?(?P<y2>(?:19|20)\d{{2}}|present|current|now|ongoing|till date|to date)",
    re.IGNORECASE,
)
_STATED = re.compile(
    r"(\d{1,2})\s*\+?\s*years?\s+(?:of\s+)?(?:(?:professional|work|industry|relevant|hands-on|practical)\s+)?experience",
    re.IGNORECASE,
)


def _month_number(name):
    return _MONTH_NUMBER[name[:3].lower()] if name else None


def extract_experience(text, sections=None, today=None):
    """
    Returns (years or None, source). source is 'stated' (the CV says "3 years of experience"),
    'estimated' (added up from date ranges inside the Experience section) or ''.
    """
    today = today or date.today()
    stated = [int(n) for n in _STATED.findall(text) if 0 < int(n) <= 50]
    if stated:
        return float(max(stated)), "stated"

    sections = sections or split_sections(text)
    experience_text = sections.text_of(text, "experience")
    intervals = []
    for match in _RANGE.finditer(experience_text):
        start_month = _month_number(match["m1"]) or 6  # no month written: assume mid-year (so 2019 - 2021 = 2 years)
        start = int(match["y1"]) * 12 + start_month
        end_word = match["y2"].lower()
        if end_word.isdigit():
            end = int(end_word) * 12 + (_month_number(match["m2"]) or 6)
        else:  # "Present", "Current"...
            end = today.year * 12 + today.month
        if end > start:
            intervals.append((start, end))

    if not intervals:
        return None, ""
    intervals.sort()
    merged = [list(intervals[0])]
    for start, end in intervals[1:]:  # join overlapping jobs so time is not counted twice
        if start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    months = sum(end - start for start, end in merged)
    return round(months / 12, 1), "estimated"

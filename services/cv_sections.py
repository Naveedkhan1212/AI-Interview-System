"""Splits CV text into sections (Skills, Experience, Projects, Education...)."""
import bisect
import re
from dataclasses import dataclass

_HEADINGS = {
    "skills": [
        "skills", "technical skills", "key skills", "core skills", "core competencies",
        "technical expertise", "technologies", "tools and technologies", "technical proficiencies",
        "skills and tools", "computer skills", "programming languages", "skills summary",
        "technical skills and tools", "tools",
    ],
    "experience": [
        "experience", "work experience", "professional experience", "employment",
        "employment history", "work history", "career history", "internship", "internships",
        "internship experience", "relevant experience", "industry experience", "professional background",
    ],
    "projects": [
        "projects", "personal projects", "academic projects", "selected projects", "key projects",
        "project experience", "research projects", "research",
    ],
    "education": [
        "education", "academic background", "academic qualifications", "qualifications",
        "education and training", "academics",
    ],
    "summary": [
        "summary", "professional summary", "profile", "career objective", "objective",
        "about me", "personal statement", "executive summary", "professional profile",
    ],
    "certifications": [
        "certifications", "certificates", "licenses and certifications", "courses", "training",
        "online courses", "courses and certifications", "certifications and courses",
    ],
    "other": [
        "languages", "references", "interests", "hobbies", "awards", "publications", "volunteering",
        "volunteer experience", "extracurricular activities", "achievements", "awards and achievements",
        "personal details", "personal information", "contact", "contact information",
    ],
}
HEADINGS = {name: kind for kind, names in _HEADINGS.items() for name in names}


def _normalise(text):
    text = text.lower().replace("&", " and ")
    return " ".join(re.sub(r"[^a-z ]", " ", text).split())


def heading_kind(line):
    """Returns the section kind if this line is a heading (like 'Skills' or 'Skills: Python'), else None."""
    stripped = line.strip().strip(":-\u2013\u2014\u2022*#_ ")
    if not stripped:
        return None
    colon = stripped.find(":")
    if 0 < colon <= 40:  # "Skills: Python, SQL" counts as a heading too
        return HEADINGS.get(_normalise(stripped[:colon]))
    if len(stripped) <= 45:
        return HEADINGS.get(_normalise(stripped))
    return None


@dataclass
class Sections:
    """Section spans as (start, end, kind). Text before the first heading is kind 'header'."""

    spans: list

    def __post_init__(self):
        self._starts = [s for s, _e, _k in self.spans]

    def kind_at(self, position):
        index = bisect.bisect_right(self._starts, position) - 1
        return self.spans[max(index, 0)][2]

    def text_of(self, text, kind):
        return "\n".join(text[s:e] for s, e, k in self.spans if k == kind)

    def has(self, kind):
        return any(k == kind for _s, _e, k in self.spans)


def split_sections(text):
    marks = []
    for match in re.finditer(r"^.*$", text, flags=re.MULTILINE):
        kind = heading_kind(match.group())
        if kind:
            marks.append((match.start(), kind))
    spans, previous_start, previous_kind = [], 0, "header"
    for start, kind in marks:
        if start > previous_start or not spans:
            spans.append((previous_start, start, previous_kind))
        previous_start, previous_kind = start, kind
    spans.append((previous_start, len(text), previous_kind))
    spans = [s for s in spans if s[1] > s[0]] or [(0, len(text), "header")]
    return Sections(spans)

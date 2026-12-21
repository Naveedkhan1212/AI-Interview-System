"""Compares a CV with the requirements of a job."""
from dataclasses import dataclass

from .cv_profile import LEVEL_LABELS, LEVEL_RANK, degree_levels_in
from .skill_extractor import analyze_skills, canonicalize, normalise_term

LISTED_CREDIT = 0.5  # a skill that is only listed counts as half a match


@dataclass
class SkillMatch:
    name: str
    status: str      # "matched", "listed" or "missing"
    mentions: int = 0


@dataclass
class JobMatch:
    skills: list
    score: int
    education: dict
    experience: dict

    def of_status(self, status):
        return [s for s in self.skills if s.status == status]

    # Templates cannot call methods that take an argument, so these are plain properties.
    @property
    def matched(self):
        return self.of_status("matched")

    @property
    def listed(self):
        return self.of_status("listed")

    @property
    def missing(self):
        return self.of_status("missing")


def match_skills(required_skills, cv_text):
    """
    matched = found AND shown in experience/projects (or mentioned 3+ times)
    listed  = found, but only named in a skills list ("insufficiently evidenced")
    missing = not found at all
    Returns (list of SkillMatch, score 0-100).
    """
    resolved, seen = [], set()
    for raw in required_skills:
        canonical = canonicalize(raw)
        key = canonical or "custom:" + normalise_term(raw)
        if key not in seen:
            seen.add(key)
            resolved.append((raw, canonical))

    unknown_terms = [raw for raw, canonical in resolved if canonical is None]
    analysis = analyze_skills(cv_text, extra_terms=unknown_terms)

    matches = []
    for raw, canonical in resolved:
        evidence = analysis.skills.get(canonical) if canonical else analysis.custom.get(normalise_term(raw))
        name = canonical or raw.strip()
        if evidence is None:
            matches.append(SkillMatch(name, "missing"))
        else:
            status = "matched" if evidence.level == "demonstrated" else "listed"
            matches.append(SkillMatch(name, status, evidence.mentions))

    if not matches:
        return [], 0
    points = sum(1 if m.status == "matched" else LISTED_CREDIT if m.status == "listed" else 0 for m in matches)
    return matches, round(100 * points / len(matches))


def compare_education(requirement_text, cv_level):
    """Compares the job's education wording ('BS in CS') with the highest level found in the CV."""
    required_levels = degree_levels_in(requirement_text or "")
    cv_label = LEVEL_LABELS.get(cv_level, "")
    if not required_levels:
        return {"status": "not_specified", "cv_label": cv_label, "required_label": ""}
    lowest_accepted = min(required_levels, key=LEVEL_RANK.get)  # "Bachelor's or Master's" -> Bachelor's
    info = {"cv_label": cv_label, "required_label": LEVEL_LABELS[lowest_accepted]}
    if not cv_level:
        return {**info, "status": "not_found"}
    return {**info, "status": "meets" if LEVEL_RANK[cv_level] >= LEVEL_RANK[lowest_accepted] else "below"}


def compare_experience(required_years, cv_years, source):
    info = {"required": required_years, "cv_years": cv_years, "source": source}
    if not required_years:
        return {**info, "status": "not_required"}
    if cv_years is None:
        return {**info, "status": "unknown"}
    return {**info, "status": "meets" if cv_years >= required_years else "below"}


def match_job(job_skills, job_education, job_min_years, cv_text, cv_education_level, cv_years, cv_years_source):
    skills, score = match_skills(job_skills, cv_text)
    return JobMatch(
        skills=skills,
        score=score,
        education=compare_education(job_education, cv_education_level),
        experience=compare_experience(job_min_years, cv_years, cv_years_source),
    )

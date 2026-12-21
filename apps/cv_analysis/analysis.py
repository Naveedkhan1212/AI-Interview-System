"""Runs the CV analysis and saves the results in the database."""
from django.db import transaction
from django.utils import timezone

from services.cv_profile import extract_education, extract_experience
from services.cv_sections import split_sections
from services.skill_extractor import analyze_skills

from .models import CV, CVSkill


@transaction.atomic
def analyze_cv(cv):
    """(Re)reads the CV text and stores skills, education and experience."""
    # Lock this CV's row: if two requests analyse the same CV at once (for example a job page and the CV page),
    # the second waits for the first instead of inserting the same skills twice (unique_skill_per_cv).
    if not CV.objects.select_for_update().filter(pk=cv.pk).exists():
        return cv  # the CV was deleted while we were waiting
    text = cv.extracted_text
    sections = split_sections(text)
    found = analyze_skills(text).skills
    level, entries = extract_education(text, sections)
    years, source = extract_experience(text, sections)

    cv.skills.all().delete()
    CVSkill.objects.bulk_create(
        CVSkill(cv=cv, name=e.name, category=e.category, mentions=min(e.mentions, 999), level=e.level)
        for e in found.values()
    )
    cv.education_level = level
    cv.education_entries = entries
    cv.experience_years = years
    cv.experience_source = source
    cv.analyzed_at = timezone.now()
    cv.save(update_fields=["education_level", "education_entries", "experience_years", "experience_source", "analyzed_at"])
    return cv


def ensure_analyzed(cv):
    """Analyses CVs that were uploaded before Phase 7 (or whose analysis is missing)."""
    if cv.analyzed_at is None:
        analyze_cv(cv)
    return cv

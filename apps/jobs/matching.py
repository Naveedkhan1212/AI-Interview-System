from services.job_matcher import match_job


def compute_match(job, cv):
    """How well one candidate's CV fits one job."""
    return match_job(
        job_skills=job.required_skills,
        job_education=job.education_requirement,
        job_min_years=job.min_experience_years,
        cv_text=cv.extracted_text,
        cv_education_level=cv.education_level,
        cv_years=cv.experience_years,
        cv_years_source=cv.experience_source,
    )

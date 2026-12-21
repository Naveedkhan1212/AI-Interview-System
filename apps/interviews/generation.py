"""Connects the question generator to the database. Runs in the background so pages stay fast."""
import logging
import threading
import time
from datetime import timedelta

from django.conf import settings
from django.db import connections, transaction
from django.utils import timezone

from apps.cv_analysis.analysis import ensure_analyzed
from apps.jobs.matching import compute_match
from services.cv_sections import split_sections
from services.llm import get_llm
from services.ollama_client import OllamaError
from services.question_generator import InterviewContext, generate_interview_questions

from .models import Interview, InterviewQuestion

logger = logging.getLogger(__name__)

# The local model handles one job at a time, so interviews are prepared one after another.
LLM_LOCK = threading.Lock()
STALE_AFTER = timedelta(minutes=15)

CANDIDATE_ERROR = "The interview could not be prepared right now. Please try again, or ask the administrator for help."


def build_context(interview):
    """Collects everything the AI should know: the job, and the candidate's CV analysis."""
    application = interview.application
    job, cv = application.job, application.candidate.cv
    ensure_analyzed(cv)
    match = compute_match(job, cv)

    sections = split_sections(cv.extracted_text)
    excerpt = "\n".join(filter(None, [sections.text_of(cv.extracted_text, "projects"), sections.text_of(cv.extracted_text, "experience")])).strip()
    if not excerpt:
        excerpt = cv.extracted_text[:1500]

    experience = ""
    if cv.experience_years is not None:
        experience = f"about {cv.experience_years} years ({cv.experience_source})"
    education = "; ".join(filter(None, [cv.education_label, *cv.education_entries[:2]]))
    return InterviewContext(
        job_title=job.title,
        job_description=job.description,
        job_skills=list(job.required_skills),
        difficulty=interview.difficulty,
        language=interview.language,
        matched=[s.name for s in match.matched],
        listed=[s.name for s in match.listed],
        missing=[s.name for s in match.missing],
        education=education,
        experience=experience,
        cv_excerpt=excerpt,
    )


def create_interview(application):
    profile = getattr(application.candidate, "profile", None)
    return Interview.objects.create(
        application=application,
        difficulty=application.job.difficulty,
        language=getattr(profile, "preferred_language", "en") or "en",
        planned_count=settings.INTERVIEW_NUM_QUESTIONS,
        llm_model=settings.OLLAMA_MODEL,
    )


def _mark_failed(interview, reason):
    interview.questions.all().delete()
    interview.status = Interview.Status.FAILED
    interview.error_message = str(reason)[:300]
    interview.save(update_fields=["status", "error_message", "updated_at"])


def run_generation(interview_id):
    """Writes the questions and saves them one by one, so the progress bar can follow."""
    interview = Interview.objects.select_related("application__job", "application__candidate__cv").get(pk=interview_id)
    started = time.monotonic()
    try:
        with LLM_LOCK:
            llm = get_llm()
            context = build_context(interview)

            def save_question(question, _done, _total):
                InterviewQuestion.objects.create(
                    interview=interview, order=question.number, category=question.category, skill=question.skill[:100],
                    text=question.text[:500], expected_points=question.key_points, source=question.source,
                )

            generate_interview_questions(llm, context, interview.planned_count, on_question=save_question)
        interview.status = Interview.Status.READY
        interview.error_message = ""
        interview.generation_seconds = round(time.monotonic() - started, 1)
        interview.save(update_fields=["status", "error_message", "generation_seconds", "updated_at"])
    except OllamaError as error:
        _mark_failed(interview, error)
    except Exception as error:  # never leave an interview stuck on "preparing"
        logger.exception("Interview %s: unexpected error while writing questions", interview_id)
        _mark_failed(interview, f"Unexpected error: {error}")
    return interview


def _background(interview_id):
    try:
        run_generation(interview_id)
    finally:
        connections.close_all()  # this thread has its own database connection


def start_generation(interview):
    """Starts writing the questions. In a background thread normally, or right away in tests."""
    interview.questions.all().delete()
    interview.status = Interview.Status.PREPARING
    interview.error_message = ""
    interview.generation_started_at = timezone.now()
    interview.save(update_fields=["status", "error_message", "generation_started_at", "updated_at"])
    if settings.INTERVIEW_BACKGROUND:
        threading.Thread(target=_background, args=(interview.pk,), daemon=True).start()
    else:
        run_generation(interview.pk)


def fail_if_stale(interview):
    """A server restart can interrupt preparation. After 15 minutes we call it failed so it can be retried."""
    if interview.status == Interview.Status.PREPARING and timezone.now() - interview.generation_started_at > STALE_AFTER:
        _mark_failed(interview, "Preparation was interrupted or took too long.")
        interview.refresh_from_db()
    return interview

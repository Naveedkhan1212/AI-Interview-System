"""Builds the candidate report from the saved evaluations."""
from django.conf import settings

from apps.interviews.generation import LLM_LOCK
from apps.interviews.models import AnswerEvaluation, Interview
from services.llm import get_llm
from services.ollama_client import OllamaError
from services.report_writer import (
    ReportInput, aggregate, fallback_narrative, weakest_topics, write_narrative,
)

from .models import InterviewReport


def build_items(interview):
    evaluations = AnswerEvaluation.objects.filter(question__interview=interview).select_related("question").order_by("question__order")
    return [
        {
            "category": e.question.category, "skill": e.question.skill, "score": e.effective_score,
            "strengths": e.strengths, "weaknesses": e.weaknesses, "missing": e.missing_concepts,
        }
        for e in evaluations
    ]


def generate_report(interview_id, use_ai=True):
    """Creates or replaces the report. Never raises because of the AI: a rule-based text is the safety net."""
    interview = Interview.objects.select_related("application__job").get(pk=interview_id)
    items = build_items(interview)
    if not items:
        return None
    inp = ReportInput(job_title=interview.application.job.title, language=interview.language, items=items)
    strengths, weaknesses, missing = aggregate(items)
    topics = weakest_topics(items)

    narrative = None
    if use_ai:
        try:
            with LLM_LOCK:
                narrative = write_narrative(get_llm(), inp, strengths, weaknesses, missing, topics)
        except OllamaError:
            narrative = None
    if narrative is None:
        narrative = fallback_narrative(inp, strengths, missing, topics)

    report, _created = InterviewReport.objects.update_or_create(
        interview=interview,
        defaults=dict(
            summary=narrative.summary, strengths=strengths, weaknesses=weaknesses, missing_concepts=missing,
            improvement_areas=narrative.improvement_areas, recommendations=narrative.recommendations,
            source=narrative.source, llm_model=settings.OLLAMA_MODEL if narrative.source == "ai" else "",
        ),
    )
    return report


def ensure_report(interview):
    """Interviews scored before reports existed get a rule-based report instantly (no AI call while a page loads)."""
    report = InterviewReport.objects.filter(interview=interview).first()
    return report or generate_report(interview.pk, use_ai=False)

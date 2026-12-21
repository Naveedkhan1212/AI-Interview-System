"""
Scores a finished interview, one question at a time, in the background.

Results are saved after EVERY question, so if something goes wrong (Ollama stops, the server restarts) the
work done so far is kept and "try again" only evaluates the questions that are still missing.
"""
import logging
import threading
import time
from datetime import timedelta

from django.conf import settings
from django.db import connections
from django.utils import timezone

from services.evaluator import EvalInput, evaluate_answer, final_interview_score
from services.llm import get_llm
from services.ollama_client import OllamaError
from services.similarity import get_embedder

from .generation import LLM_LOCK
from .models import AnswerEvaluation, Interview, InterviewMessage

logger = logging.getLogger(__name__)
STALE_AFTER = timedelta(minutes=30)
Kind = InterviewMessage.Kind
Status = Interview.EvaluationStatus


def exchanges_for(messages, question):
    """[(question that was asked, the candidate's answer), ...] for one main question, in order."""
    exchanges, asked = [], question.text
    for message in messages:
        if message.question_id != question.pk:
            continue
        if message.kind == Kind.FOLLOW_UP:
            asked = message.content.split("\n\n")[-1]  # the message is "reaction + follow-up question"
        elif message.kind == Kind.QUESTION:
            asked = question.text
        elif message.kind == Kind.ANSWER:
            exchanges.append((asked, message.content))
    return exchanges


def evaluation_progress(interview):
    return {
        "done": AnswerEvaluation.objects.filter(question__interview=interview).count(),
        "total": interview.questions.count(),
    }


def _effective_final(interview_id):
    evaluations = AnswerEvaluation.objects.filter(question__interview_id=interview_id).select_related("question")
    return final_interview_score([(e.question.category, e.effective_score) for e in evaluations])


def ai_final_score(interview_id):
    """The final score from the AI's original scores only (ignores any administrator review)."""
    evaluations = AnswerEvaluation.objects.filter(question__interview_id=interview_id).select_related("question")
    return final_interview_score([(e.question.category, e.score) for e in evaluations])


def recompute_final_score(interview_id):
    """Called after an administrator changes a score. Returns the new final score."""
    final = _effective_final(interview_id)
    Interview.objects.filter(pk=interview_id).update(final_score=final, updated_at=timezone.now())
    return final


def _fail(interview_id, reason):
    Interview.objects.filter(pk=interview_id).update(
        evaluation_status=Status.FAILED, evaluation_error=str(reason)[:300], updated_at=timezone.now()
    )


def run_evaluation(interview_id):
    interview = Interview.objects.select_related("application__job").get(pk=interview_id)
    if interview.status != Interview.Status.COMPLETED:
        return interview
    started = time.monotonic()
    try:
        embedder = get_embedder(settings.EMBEDDING_MODEL, settings.EVAL_SEMANTIC_ENABLED)  # may load a model: slow once
        messages = list(interview.messages.all())
        questions = list(interview.questions.all())
        already = set(AnswerEvaluation.objects.filter(question__interview=interview).values_list("question_id", flat=True))
        for question in questions:
            if question.pk in already:
                continue
            item = EvalInput(
                job_title=interview.application.job.title, difficulty=interview.difficulty, language=interview.language,
                category=question.category, question=question.text, key_points=question.expected_points,
                exchanges=exchanges_for(messages, question),
            )
            with LLM_LOCK:  # one question at a time, so the chat can take turns with the model
                result = evaluate_answer(get_llm(), embedder, item)
            AnswerEvaluation.objects.create(
                question=question, relevance=result.relevance, correctness=result.correctness,
                completeness=result.completeness, clarity=result.clarity, llm_covered=result.llm_covered,
                semantic_scores=result.semantic_scores, llm_coverage=result.llm_coverage,
                semantic_coverage=result.semantic_coverage, coverage=result.coverage,
                similarity_method=result.similarity_method[:100], score=result.score, strengths=result.strengths,
                weaknesses=result.weaknesses, missing_concepts=result.missing_concepts, feedback=result.feedback,
                flags=result.flags, source=result.source, llm_model=settings.OLLAMA_MODEL,
            )
        final = _effective_final(interview_id)
        Interview.objects.filter(pk=interview_id).update(
            evaluation_status=Status.DONE, evaluation_error="", final_score=final, evaluated_at=timezone.now(),
            evaluation_seconds=round(time.monotonic() - started, 1), updated_at=timezone.now(),
        )
    except OllamaError as error:
        _fail(interview_id, error)
    except Exception as error:  # never leave an interview stuck on "evaluating"
        logger.exception("Interview %s: unexpected error during evaluation", interview_id)
        _fail(interview_id, f"Unexpected error: {error}")
    interview.refresh_from_db()
    if interview.evaluation_status == Status.DONE:
        _write_report(interview_id)
    return interview


def _write_report(interview_id):
    """The candidate report is a bonus: if it cannot be written, the scores are still safe."""
    try:
        from apps.reports.generation import generate_report  # imported here to avoid a circular import

        generate_report(interview_id)
    except Exception:
        logger.exception("Interview %s: the report could not be written", interview_id)


def _background(interview_id):
    try:
        run_evaluation(interview_id)
    finally:
        connections.close_all()


def claim_evaluation(interview_id, reset=False):
    """
    Marks the interview as "evaluating". `reset=True` throws away old scores first.
    Returns False (and changes nothing) if the interview is not finished or an evaluation is already running.
    """
    changes = {"evaluation_status": Status.RUNNING, "evaluation_started_at": timezone.now(), "evaluation_error": ""}
    claimed = Interview.objects.filter(pk=interview_id, status=Interview.Status.COMPLETED).exclude(
        evaluation_status=Status.RUNNING
    ).update(**changes)
    if claimed and reset:
        AnswerEvaluation.objects.filter(question__interview_id=interview_id).delete()
        Interview.objects.filter(pk=interview_id).update(final_score=None, evaluated_at=None, evaluation_seconds=None)
    return bool(claimed)


def start_evaluation(interview_id, reset=False):
    """Starts (or restarts) the scoring: in a background thread normally, or right away in tests."""
    if not claim_evaluation(interview_id, reset):
        return False
    if settings.INTERVIEW_BACKGROUND:
        threading.Thread(target=_background, args=(interview_id,), daemon=True).start()
    else:
        run_evaluation(interview_id)
    return True


def fail_if_stale_evaluation(interview):
    """A restart can interrupt an evaluation. After 30 minutes it counts as failed, so it can be retried."""
    started = interview.evaluation_started_at
    if interview.evaluation_status == Status.RUNNING and started and timezone.now() - started > STALE_AFTER:
        _fail(interview.pk, "The evaluation was interrupted or took too long.")
        interview.refresh_from_db()
    return interview

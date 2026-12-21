"""
The interview conversation, step by step.

State lives in the database (the messages and two counters on the Interview), never in memory, so
a candidate can close the browser and come back. The key rule: a candidate's answer is SAVED FIRST.
If the AI is unavailable, nothing is lost and the reply can simply be retried.
"""
from contextlib import contextmanager

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from services.interviewer import MAX_ANSWER_CHARS, TurnInput, process_answer, write_greeting
from services.llm import get_llm
from services.ollama_client import OllamaTimeout

from .evaluation import start_evaluation
from .generation import LLM_LOCK
from .models import Interview, InterviewMessage

LOCK_WAIT_SECONDS = 60
Role, Kind, Source = InterviewMessage.Role, InterviewMessage.Kind, InterviewMessage.Source


class ChatError(Exception):
    """A problem with what the candidate sent. The message is safe to show."""


@contextmanager
def llm_turn():
    """The local model does one job at a time. Wait briefly if it is busy preparing another interview."""
    if not LLM_LOCK.acquire(timeout=LOCK_WAIT_SECONDS):
        raise OllamaTimeout("The AI is busy preparing another interview. Please try again in a moment.")
    try:
        yield
    finally:
        LLM_LOCK.release()


def _source(used_fallback):
    return Source.FALLBACK if used_fallback else Source.AI


def candidate_first_name(interview):
    user = interview.application.candidate
    return user.first_name or user.username


def pending_answer(interview):
    """The candidate's last message if the interviewer has not replied to it yet, else None."""
    last = interview.messages.last()
    return last if last is not None and last.role == Role.CANDIDATE else None


# ---------------------------------------------------------------- begin
def begin_interview(interview_id):
    """Greeting (written by the AI) + the first question. Moves READY -> IN_PROGRESS."""
    interview = Interview.objects.select_related("application__job", "application__candidate").get(pk=interview_id)
    if interview.status != Interview.Status.READY:
        return interview
    first = interview.questions.first()
    with llm_turn():
        greeting, used_fallback = write_greeting(
            get_llm(), candidate_first_name(interview), interview.application.job.title,
            interview.questions.count(), interview.language,
        )
    with transaction.atomic():
        interview = Interview.objects.select_for_update().get(pk=interview_id)
        if interview.status != Interview.Status.READY:
            return interview  # someone else already began
        InterviewMessage.objects.create(interview=interview, role=Role.INTERVIEWER, kind=Kind.GREETING,
                                        content=greeting, source=_source(used_fallback))
        InterviewMessage.objects.create(interview=interview, role=Role.INTERVIEWER, kind=Kind.QUESTION,
                                        question=first, content=first.text)
        interview.status = Interview.Status.IN_PROGRESS
        interview.current_order = first.order
        interview.followups_used = 0
        interview.started_at = timezone.now()
        interview.save()
    return interview


# --------------------------------------------------------------- answers
def submit_answer(interview_id, text):
    """Saves the candidate's answer. Does not call the AI."""
    text = (text or "").strip()
    if not text:
        raise ChatError("Please type your answer first.")
    if len(text) > MAX_ANSWER_CHARS:
        raise ChatError(f"Your answer is too long. Please keep it under {MAX_ANSWER_CHARS} characters.")
    with transaction.atomic():
        interview = Interview.objects.select_for_update().get(pk=interview_id)
        if interview.status != Interview.Status.IN_PROGRESS:
            raise ChatError("This interview is not active.")
        last = interview.messages.last()
        if last is None or last.role == Role.CANDIDATE:
            raise ChatError("Please wait for the interviewer to reply before sending another answer.")
        return InterviewMessage.objects.create(
            interview=interview, role=Role.CANDIDATE, kind=Kind.ANSWER, question=last.question, content=text
        )


def respond(interview_id):
    """
    The interviewer replies to the candidate's pending answer: a follow-up, the next question, or the closing.
    Returns the new interviewer messages ([] if there was nothing to answer).
    Raises an OllamaError if the AI is unavailable; the answer stays saved and respond() can be called again.
    """
    interview = Interview.objects.select_related("application__job").get(pk=interview_id)
    answer = pending_answer(interview)
    if interview.status != Interview.Status.IN_PROGRESS or answer is None:
        return []

    question = answer.question
    questions = list(interview.questions.all())
    earlier = [m for m in interview.messages.all() if m.pk < answer.pk]
    turn = TurnInput(
        job_title=interview.application.job.title,
        difficulty=interview.difficulty,
        language=interview.language,
        question=question.text,
        key_points=question.expected_points,
        answer=answer.content,
        history=[("Interviewer" if m.role == Role.INTERVIEWER else "Candidate", m.content) for m in earlier],
        followups_used=interview.followups_used,
        max_followups=settings.INTERVIEW_MAX_FOLLOWUPS,
        is_last=question.order >= questions[-1].order,
    )
    with llm_turn():
        result = process_answer(get_llm(), turn)

    with transaction.atomic():
        interview = Interview.objects.select_for_update().get(pk=interview_id)
        last = interview.messages.last()
        if interview.status != Interview.Status.IN_PROGRESS or last is None or last.pk != answer.pk:
            return []  # another request already replied
        make = lambda kind, content, q=None: InterviewMessage.objects.create(  # noqa: E731
            interview=interview, role=Role.INTERVIEWER, kind=kind, question=q, content=content,
            source=_source(result.used_fallback),
        )
        if result.follow_up:
            created = make(Kind.FOLLOW_UP, f"{result.reaction}\n\n{result.follow_up}", question)
            interview.followups_used += 1
        elif not turn.is_last:
            next_question = next(q for q in questions if q.order > question.order)
            created = make(Kind.QUESTION, f"{result.reaction}\n\n{next_question.text}", next_question)
            interview.current_order = next_question.order
            interview.followups_used = 0
        else:
            created = make(Kind.CLOSING, f"{result.reaction}\n\n{result.closing}")
            interview.status = Interview.Status.COMPLETED
            interview.completed_at = timezone.now()
        interview.save()
    if created.kind == Kind.CLOSING:
        start_evaluation(interview_id)  # scoring runs in the background
    return [created]

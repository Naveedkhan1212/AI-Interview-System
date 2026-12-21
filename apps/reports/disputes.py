"""The rules of the score-dispute process. Views only call these functions."""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.interviews.evaluation import recompute_final_score
from apps.interviews.models import AnswerEvaluation, Interview

from .models import ScoreDispute

MIN_REASON, MAX_REASON = 20, 1000
MIN_RESPONSE, MAX_RESPONSE = 10, 1000


class DisputeError(Exception):
    """A rule was broken. The message is safe to show to the user."""


def eligibility(interview, evaluation, has_dispute):
    """Empty text means 'the candidate may dispute this score'. Otherwise the reason why not."""
    if interview.evaluation_status != Interview.EvaluationStatus.DONE or evaluation is None:
        return "Scores are not final yet."
    if has_dispute:
        return "This score has already been disputed."
    window = timedelta(days=settings.DISPUTE_WINDOW_DAYS)
    if interview.evaluated_at is None or timezone.now() > interview.evaluated_at + window:
        return f"The dispute period ({settings.DISPUTE_WINDOW_DAYS} days after scoring) is over."
    return ""


def file_dispute(interview, question, reason):
    reason = (reason or "").strip()
    if len(reason) < MIN_REASON:
        raise DisputeError(f"Please explain your reason in at least {MIN_REASON} characters.")
    if len(reason) > MAX_REASON:
        raise DisputeError(f"Please keep your reason under {MAX_REASON} characters.")
    with transaction.atomic():
        Interview.objects.select_for_update().get(pk=interview.pk)  # two quick clicks cannot create two disputes
        evaluation = AnswerEvaluation.objects.filter(question=question).first()
        problem = eligibility(interview, evaluation, ScoreDispute.objects.filter(question=question).exists())
        if problem:
            raise DisputeError(problem)
        return ScoreDispute.objects.create(
            interview=interview, question=question, reason=reason, original_score=evaluation.effective_score
        )


def decide_dispute(dispute_id, admin_user, accept, new_score, response):
    """An administrator accepts (with a new score) or rejects. The AI's original score is never overwritten."""
    response = (response or "").strip()
    if not (MIN_RESPONSE <= len(response) <= MAX_RESPONSE):
        raise DisputeError(f"Please write an explanation for the candidate ({MIN_RESPONSE} to {MAX_RESPONSE} characters).")
    if accept and (new_score is None or not 0 <= new_score <= 10):
        raise DisputeError("Enter the new score, a number from 0 to 10.")
    with transaction.atomic():
        dispute = ScoreDispute.objects.select_for_update().select_related("question").get(pk=dispute_id)
        if dispute.status != ScoreDispute.Status.OPEN:
            raise DisputeError("This dispute has already been decided. Decisions are final.")
        if accept:
            AnswerEvaluation.objects.filter(question=dispute.question).update(adjusted_score=round(new_score, 1))
            dispute.status = ScoreDispute.Status.ACCEPTED
            dispute.adjusted_score = round(new_score, 1)
        else:
            dispute.status = ScoreDispute.Status.REJECTED
        dispute.admin_response = response
        dispute.reviewed_by = admin_user
        dispute.reviewed_at = timezone.now()
        dispute.save()
        if accept:
            recompute_final_score(dispute.interview_id)
    return dispute

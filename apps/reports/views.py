from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.accounts.decorators import admin_required, candidate_required
from apps.interviews.evaluation import ai_final_score
from apps.interviews.models import AnswerEvaluation, Interview, InterviewMessage, InterviewQuestion

from .disputes import DisputeError, decide_dispute, eligibility, file_dispute
from .forms import DecisionForm, DisputeForm
from .generation import ensure_report
from .models import ScoreDispute

CRITERIA = ("relevance", "correctness", "completeness", "clarity")


def _paginate(request, queryset, per_page=10):
    return Paginator(queryset, per_page).get_page(request.GET.get("page"))


# ============================================================ report building
def build_report_context(interview, viewer_is_admin):
    """Everything the report page shows: scores, charts, narrative and the full annotated transcript."""
    evaluations = {e.question_id: e for e in AnswerEvaluation.objects.filter(question__interview=interview)}
    disputes = {d.question_id: d for d in ScoreDispute.objects.filter(interview=interview)}
    questions = list(interview.questions.all())

    groups = {
        q.pk: {"question": q, "evaluation": evaluations.get(q.pk), "dispute": disputes.get(q.pk), "messages": []}
        for q in questions
    }
    intro, closing = [], []
    for message in interview.messages.all():
        if message.question_id is None:
            (intro if message.kind == InterviewMessage.Kind.GREETING else closing).append(message)
        elif message.question_id in groups:
            groups[message.question_id]["messages"].append(message)

    ordered = list(groups.values())
    for group in ordered:
        reason = eligibility(interview, group["evaluation"], group["dispute"] is not None)
        group["can_dispute"] = not viewer_is_admin and not reason
        group["blocked_reason"] = "" if group["dispute"] or viewer_is_admin else reason

    scored = [g["evaluation"] for g in ordered if g["evaluation"]]
    labels = {c: str(c).capitalize() for c in CRITERIA}
    final, ai_final = interview.final_score, ai_final_score(interview.pk)
    return {
        "interview": interview, "job": interview.application.job, "report": ensure_report(interview),
        "intro": intro, "groups": ordered, "closing": closing,
        "final_score": final, "ai_final_score": ai_final,
        "reviewed": final is not None and ai_final is not None and abs(final - ai_final) >= 0.05,
        "score_chart": {
            "type": "bar", "label": _("Score"), "max": 10,
            "labels": [f"Q{g['question'].order}" for g in ordered if g["evaluation"]],
            "values": [g["evaluation"].effective_score for g in ordered if g["evaluation"]],
        },
        "criteria_chart": {
            "type": "radar", "label": _("Average"), "max": 10,
            "labels": [labels[c] for c in CRITERIA],
            "values": [round(sum(getattr(e, c) for e in scored) / len(scored), 1) if scored else 0 for c in CRITERIA],
        },
        "viewer_is_admin": viewer_is_admin,
    }


def _report_page(request, interview, viewer_is_admin):
    if interview.evaluation_status != Interview.EvaluationStatus.DONE:
        messages.info(request, _("The report is ready once all answers have been scored."))
        if viewer_is_admin:
            return redirect("interviews:admin_detail", pk=interview.pk)
        return redirect("interviews:chat" if interview.status in (Interview.Status.IN_PROGRESS, Interview.Status.COMPLETED) else "interviews:prepare", pk=interview.pk)
    return render(request, "reports/report.html", build_report_context(interview, viewer_is_admin))


# ================================================================== candidate
@candidate_required
def my_interviews(request):
    interviews = Interview.objects.filter(application__candidate=request.user).select_related("application__job")
    return render(request, "reports/my_interviews.html", {"page_obj": _paginate(request, interviews)})


@candidate_required
def report(request, pk):
    interview = get_object_or_404(
        Interview.objects.select_related("application__job"), pk=pk, application__candidate=request.user
    )
    return _report_page(request, interview, viewer_is_admin=False)


@candidate_required
@require_POST
def dispute_create(request, interview_pk, question_pk):
    interview = get_object_or_404(Interview, pk=interview_pk, application__candidate=request.user)
    question = get_object_or_404(InterviewQuestion, pk=question_pk, interview=interview)
    try:
        file_dispute(interview, question, request.POST.get("reason", ""))
    except DisputeError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, _("Your dispute was sent. An administrator will review it."))
    return redirect(f"{reverse('reports:report', args=[interview.pk])}#q{question.order}")


@candidate_required
def my_disputes(request):
    disputes = ScoreDispute.objects.filter(interview__application__candidate=request.user).select_related(
        "question", "interview__application__job"
    )
    return render(request, "reports/my_disputes.html", {"page_obj": _paginate(request, disputes)})


# ===================================================================== admin
@admin_required
def admin_interviews(request):
    query = request.GET.get("q", "").strip()
    interviews = (
        Interview.objects.filter(status=Interview.Status.COMPLETED)
        .select_related("application__job", "application__candidate")
        .annotate(open_disputes=Count("disputes", filter=Q(disputes__status=ScoreDispute.Status.OPEN)))
        .order_by("-completed_at", "-pk")
    )
    if query:
        interviews = interviews.filter(
            Q(application__candidate__username__icontains=query) | Q(application__candidate__first_name__icontains=query)
            | Q(application__candidate__last_name__icontains=query) | Q(application__candidate__email__icontains=query)
            | Q(application__job__title__icontains=query)
        )
    return render(request, "reports/admin_interviews.html", {"page_obj": _paginate(request, interviews), "q": query})


@admin_required
def admin_report(request, pk):
    interview = get_object_or_404(Interview.objects.select_related("application__job", "application__candidate"), pk=pk)
    return _report_page(request, interview, viewer_is_admin=True)


@admin_required
def admin_disputes(request):
    status = request.GET.get("status", "OPEN")
    disputes = ScoreDispute.objects.select_related("question", "interview__application__job", "interview__application__candidate")
    if status in ScoreDispute.Status.values:
        disputes = disputes.filter(status=status)
    else:
        status = ""
    return render(request, "reports/admin_disputes.html", {"page_obj": _paginate(request, disputes), "status": status})


@admin_required
def admin_dispute_detail(request, pk):
    dispute = get_object_or_404(
        ScoreDispute.objects.select_related("question", "interview__application__job", "interview__application__candidate", "reviewed_by"), pk=pk
    )
    form = DecisionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        try:
            decide_dispute(dispute.pk, request.user, data["decision"] == "accept", data["new_score"], data["response"])
        except DisputeError as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, _("The decision was saved and the candidate can see it."))
            return redirect("reports:admin_disputes")
    question = dispute.question
    exchanges = [m for m in dispute.interview.messages.all() if m.question_id == question.pk]
    context = {
        "dispute": dispute, "question": question, "evaluation": AnswerEvaluation.objects.filter(question=question).first(),
        "exchanges": exchanges, "form": form, "interview": dispute.interview,
    }
    return render(request, "reports/admin_dispute_detail.html", context)

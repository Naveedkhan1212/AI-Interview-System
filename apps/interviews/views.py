import importlib.util

from django.conf import settings
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.accounts.decorators import admin_required, candidate_required
from apps.cv_analysis.models import CV
from apps.jobs.models import Application
from services.interviewer import MAX_ANSWER_CHARS
from services.llm import get_llm
from services.ollama_client import OllamaConfigError, OllamaError

from .chat import ChatError, begin_interview, pending_answer, respond, submit_answer
from .evaluation import evaluation_progress, fail_if_stale_evaluation, start_evaluation
from .generation import CANDIDATE_ERROR, create_interview, fail_if_stale, start_generation
from .models import Interview, InterviewQuestion


# ================================================================ AI engine (admin)
@admin_required
def ai_status(request):
    """Shows whether the local AI (Ollama) is running and lets the administrator test it."""
    try:
        llm = get_llm()
    except OllamaConfigError as error:
        return render(request, "interviews/ai_status.html", {"config_error": str(error)})

    status = llm.status()
    diagnostics = None
    if request.method == "POST":
        if status["model_ready"]:
            diagnostics = llm.self_test()
        else:
            messages.error(request, _("The AI model is not ready, so the test was not run."))
    embedding = {
        "model": settings.EMBEDDING_MODEL,
        "enabled": settings.EVAL_SEMANTIC_ENABLED,
        "installed": importlib.util.find_spec("sentence_transformers") is not None,
    }
    context = {"status": status, "diagnostics": diagnostics, "base_url": llm.base_url, "embedding": embedding}
    return render(request, "interviews/ai_status.html", context)


# ============================================================== candidate side
def _my_interview(request, pk):
    interview = get_object_or_404(
        Interview.objects.select_related("application__job"), pk=pk, application__candidate=request.user
    )
    return fail_if_stale(interview)


@candidate_required
@require_POST
def start_interview(request, application_id):
    application = get_object_or_404(
        Application.objects.select_related("job"), pk=application_id, candidate=request.user
    )
    if not CV.objects.filter(candidate=request.user).exists():
        messages.error(request, _("Please upload your CV first. The questions are based on it."))
        return redirect("cv_analysis:cv_manage")

    interview = application.interviews.exclude(status=Interview.Status.FAILED).first()
    if interview is None:
        interview = application.interviews.first()  # a failed one is simply tried again
    if interview is None:
        interview = create_interview(application)
        start_generation(interview)
    elif interview.status == Interview.Status.FAILED:
        start_generation(interview)
    return redirect("interviews:prepare", pk=interview.pk)


@candidate_required
def interview_prepare(request, pk):
    """Shows progress while the AI writes the questions. The questions themselves stay hidden."""
    interview = _my_interview(request, pk)
    if interview.status in (Interview.Status.IN_PROGRESS, Interview.Status.COMPLETED):
        return redirect("interviews:chat", pk=interview.pk)
    labels = dict(InterviewQuestion.Category.choices)
    counts = {}
    for category in interview.questions.values_list("category", flat=True):
        counts[labels[category]] = counts.get(labels[category], 0) + 1
    context = {"interview": interview, "done": interview.questions.count(), "category_counts": counts,
               "candidate_error": CANDIDATE_ERROR}
    return render(request, "interviews/prepare.html", context)


@candidate_required
def interview_status(request, pk):
    """Small JSON answer used by the progress bar. It never contains the questions."""
    interview = _my_interview(request, pk)
    return JsonResponse({
        "status": interview.status,
        "done": interview.questions.count(),
        "planned": interview.planned_count,
    })


@candidate_required
@require_POST
def interview_retry(request, pk):
    interview = _my_interview(request, pk)
    if interview.status == Interview.Status.FAILED:
        start_generation(interview)
    return redirect("interviews:prepare", pk=interview.pk)


# ================================================================ the interview chat
CHAT_ERROR = _("The interviewer could not reply right now. Your answer is saved. Please try again in a moment.")


def _wants_json(request):
    return request.headers.get("x-requested-with") == "XMLHttpRequest"


def _message_json(message):
    """What the browser may know about a message. Never includes the expected answers."""
    return {"id": message.pk, "role": message.role, "kind": message.kind, "content": message.content}


def _progress(interview):
    total = interview.questions.count()
    if interview.status == Interview.Status.COMPLETED:
        done = total
    elif interview.status == Interview.Status.IN_PROGRESS:
        done = max(interview.current_order - 1, 0)
    else:
        done = 0
    return {"done": done, "total": total}


def _chat_reply(request, interview, new_messages=(), error="", status=200, pending=False):
    interview.refresh_from_db()
    if _wants_json(request):
        payload = {
            "ok": not error, "error": str(error), "pending": pending, "status": interview.status,
            "messages": [_message_json(m) for m in new_messages], **_progress(interview),
        }
        return JsonResponse(payload, status=status)
    if error:
        messages.error(request, error)
    return redirect("interviews:chat", pk=interview.pk)


@candidate_required
def interview_chat(request, pk):
    interview = _my_interview(request, pk)
    if interview.status in (Interview.Status.PREPARING, Interview.Status.FAILED):
        return redirect("interviews:prepare", pk=interview.pk)
    if interview.status == Interview.Status.COMPLETED:
        if interview.evaluation_status == Interview.EvaluationStatus.PENDING:
            start_evaluation(interview.pk)  # interviews finished before scoring existed
            interview.refresh_from_db()
        fail_if_stale_evaluation(interview)
    chat_messages = list(interview.messages.all())
    context = {
        "interview": interview, "chat_messages": chat_messages,
        "pending": pending_answer(interview) is not None,
        "max_answer_chars": MAX_ANSWER_CHARS, **_progress(interview),
    }
    if interview.status == Interview.Status.COMPLETED:
        context["eval_progress"] = evaluation_progress(interview)
        if interview.evaluation_status == Interview.EvaluationStatus.DONE:
            context["results"] = [
                (q, q.evaluation) for q in interview.questions.select_related("evaluation") if hasattr(q, "evaluation")
            ]
    context["percent"] = round(100 * context["done"] / context["total"]) if context["total"] else 0
    return render(request, "interviews/chat.html", context)


@candidate_required
@require_POST
def chat_begin(request, pk):
    interview = _my_interview(request, pk)
    try:
        begin_interview(interview.pk)
    except OllamaError:
        return _chat_reply(request, interview, error=CHAT_ERROR, status=503)
    return _chat_reply(request, interview)


@candidate_required
@require_POST
def chat_answer(request, pk):
    interview = _my_interview(request, pk)
    try:
        submit_answer(interview.pk, request.POST.get("answer", ""))
    except ChatError as error:
        return _chat_reply(request, interview, error=str(error), status=400)
    try:
        new_messages = respond(interview.pk)
    except OllamaError:
        return _chat_reply(request, interview, error=CHAT_ERROR, status=503, pending=True)
    return _chat_reply(request, interview, new_messages)


@candidate_required
@require_POST
def chat_respond(request, pk):
    """Retry: the interviewer replies to an answer that is already saved."""
    interview = _my_interview(request, pk)
    try:
        new_messages = respond(interview.pk)
    except OllamaError:
        return _chat_reply(request, interview, error=CHAT_ERROR, status=503, pending=True)
    return _chat_reply(request, interview, new_messages)


# ===================================================================== evaluation
@candidate_required
def evaluation_status(request, pk):
    """Progress of the scoring. Small JSON for the progress bar; contains no answers or key points."""
    interview = fail_if_stale_evaluation(_my_interview(request, pk))
    return JsonResponse({
        "status": interview.evaluation_status, "final_score": interview.final_score,
        **evaluation_progress(interview),
    })


@candidate_required
@require_POST
def evaluation_retry(request, pk):
    interview = _my_interview(request, pk)
    if interview.evaluation_status == Interview.EvaluationStatus.FAILED:
        start_evaluation(interview.pk)  # carries on with the questions that are not scored yet
    return redirect("interviews:chat", pk=interview.pk)


# ================================================================== admin side
@admin_required
def admin_interview_detail(request, pk):
    """Administrators can read the generated questions and what a good answer should contain."""
    interview = get_object_or_404(
        Interview.objects.select_related("application__job", "application__candidate"), pk=pk
    )
    fail_if_stale_evaluation(interview)
    questions = interview.questions.select_related("evaluation")
    context = {
        "interview": interview, "questions": questions,
        "transcript": interview.messages.select_related("question"),
        "eval_progress": evaluation_progress(interview),
        "ai_count": sum(1 for q in questions if q.source == InterviewQuestion.Source.AI),
        "fallback_count": sum(1 for q in questions if q.source == InterviewQuestion.Source.FALLBACK),
    }
    return render(request, "interviews/admin_interview_detail.html", context)


@admin_required
@require_POST
def admin_reevaluate(request, pk):
    """Scores the interview again from scratch (for example after switching to a better model)."""
    interview = get_object_or_404(Interview, pk=pk)
    if interview.status != Interview.Status.COMPLETED:
        messages.error(request, _("Only a finished interview can be evaluated."))
    elif interview.disputes.exists():
        messages.error(request, _("This interview has score disputes. Scoring again would erase the reviewed scores, so it is blocked."))
    elif start_evaluation(interview.pk, reset=True):
        messages.success(request, _("The evaluation was started again."))
    else:
        messages.info(request, _("An evaluation is already running."))
    return redirect("interviews:admin_detail", pk=interview.pk)

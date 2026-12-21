from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.accounts.decorators import admin_required, candidate_required
from apps.accounts.models import User

from .analysis import analyze_cv, ensure_analyzed
from .forms import CVUploadForm
from .models import CV


def _pdf_response(cv):
    """Sends the PDF to the browser. Only called after a permission check."""
    try:
        handle = cv.file.open("rb")
    except FileNotFoundError:
        raise Http404("The CV file is missing.")
    response = FileResponse(handle, content_type="application/pdf", filename=cv.original_filename)
    response["Cache-Control"] = "private, no-store"
    return response


@candidate_required
def cv_manage(request):
    cv = CV.objects.filter(candidate=request.user).first()
    form = CVUploadForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        old_name = cv.file.name if cv else None
        if cv is None:
            cv = CV(candidate=request.user)
        cv.file = form.cleaned_data["file"]
        cv.original_filename = form.display_name
        cv.file_size = form.cleaned_data["file"].size
        cv.page_count = form.result.page_count
        cv.extracted_text = form.result.text
        cv.save()
        if old_name and old_name != cv.file.name:
            cv.file.storage.delete(old_name)  # remove the replaced PDF
        analyze_cv(cv)
        messages.success(request, _("Your CV was uploaded and analysed successfully."))
        return redirect("cv_analysis:cv_manage")

    skill_groups = {}
    if cv:
        ensure_analyzed(cv)
        for skill in cv.skills.all():
            skill_groups.setdefault(skill.category, []).append(skill)
    return render(request, "cv_analysis/cv_manage.html", {"cv": cv, "form": form, "skill_groups": skill_groups})


@candidate_required
def cv_download(request):
    return _pdf_response(get_object_or_404(CV, candidate=request.user))


@candidate_required
@require_POST
def cv_delete(request):
    cv = get_object_or_404(CV, candidate=request.user)
    cv.delete()
    messages.success(request, _("Your CV was deleted."))
    return redirect("cv_analysis:cv_manage")


@admin_required
def admin_cv_download(request, user_id):
    candidate = get_object_or_404(User, pk=user_id, role=User.Role.CANDIDATE)
    return _pdf_response(get_object_or_404(CV, candidate=candidate))

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.accounts.decorators import admin_required, candidate_required
from apps.cv_analysis.analysis import ensure_analyzed
from apps.cv_analysis.models import CV

from .forms import JobForm
from .matching import compute_match
from .models import Application, Job


def _paginate(request, queryset, per_page=10):
    return Paginator(queryset, per_page).get_page(request.GET.get("page"))


# ======================================================== Candidate side
@candidate_required
def job_list(request):
    """Candidates browse jobs that are open for applications."""
    query = request.GET.get("q", "").strip()
    jobs = Job.objects.filter(is_active=True)
    if query:
        jobs = jobs.filter(Q(title__icontains=query) | Q(description__icontains=query))
    applied_ids = set(Application.objects.filter(candidate=request.user).values_list("job_id", flat=True))
    context = {"page_obj": _paginate(request, jobs, 9), "q": query, "applied_ids": applied_ids}
    return render(request, "jobs/job_list.html", context)


@candidate_required
def job_detail(request, pk):
    job = get_object_or_404(Job, pk=pk)
    application = Application.objects.filter(candidate=request.user, job=job).first()
    if not job.is_active and application is None:
        raise Http404  # closed jobs stay visible only to people who already applied
    cv = CV.objects.filter(candidate=request.user).first()
    match = compute_match(job, ensure_analyzed(cv)) if cv else None
    return render(request, "jobs/job_detail.html", {"job": job, "application": application, "has_cv": cv is not None, "match": match,
                "interview": application.interviews.first() if application else None})


@candidate_required
@require_POST
def apply(request, pk):
    job = get_object_or_404(Job, pk=pk)
    if not job.is_active:
        messages.error(request, _("This job is no longer accepting applications."))
        return redirect("jobs:job_list")
    _application, created = Application.objects.get_or_create(candidate=request.user, job=job)
    if created:
        messages.success(request, _("Your application was submitted."))
    else:
        messages.info(request, _("You have already applied for this job."))
    return redirect("jobs:job_detail", pk=job.pk)


@candidate_required
def my_applications(request):
    applications = Application.objects.filter(candidate=request.user).select_related("job")
    return render(request, "jobs/my_applications.html", {"page_obj": _paginate(request, applications)})


# ========================================================== Admin side
@admin_required
def admin_job_list(request):
    query = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    jobs = Job.objects.annotate(applicant_count=Count("applications")).order_by("-created_at", "-pk")
    if query:
        jobs = jobs.filter(title__icontains=query)
    if status == "active":
        jobs = jobs.filter(is_active=True)
    elif status == "closed":
        jobs = jobs.filter(is_active=False)
    context = {"page_obj": _paginate(request, jobs), "q": query, "status": status}
    return render(request, "jobs/admin_job_list.html", context)


def _job_form_view(request, job=None):
    form = JobForm(request.POST or None, instance=job)
    if request.method == "POST" and form.is_valid():
        saved = form.save(commit=False)
        if job is None:
            saved.created_by = request.user
        saved.save()
        messages.success(request, _("The job was saved."))
        return redirect("jobs:admin_job_detail", pk=saved.pk)
    return render(request, "jobs/admin_job_form.html", {"form": form, "job": job})


@admin_required
def admin_job_create(request):
    return _job_form_view(request)


@admin_required
def admin_job_edit(request, pk):
    return _job_form_view(request, get_object_or_404(Job, pk=pk))


@admin_required
def admin_job_detail(request, pk):
    job = get_object_or_404(Job, pk=pk)
    applications = list(job.applications.select_related("candidate__profile", "candidate__cv").prefetch_related("interviews"))
    for application in applications:
        cv = getattr(application.candidate, "cv", None)
        application.match_score = compute_match(job, cv).score if cv else None
        scores = [i.final_score for i in application.interviews.all() if i.final_score is not None]
        application.interview_score = max(scores) if scores else None
    # Best CV matches first; candidates without a CV go last
    applications.sort(key=lambda a: -1 if a.match_score is None else a.match_score, reverse=True)
    return render(request, "jobs/admin_job_detail.html", {"job": job, "applications": applications})


@admin_required
def admin_application_detail(request, pk):
    """One candidate's application with the full CV-to-job match."""
    application = get_object_or_404(Application.objects.select_related("candidate__profile", "job"), pk=pk)
    cv = CV.objects.filter(candidate=application.candidate).first()
    match = compute_match(application.job, ensure_analyzed(cv)) if cv else None
    skills = cv.skills.all() if cv else []
    context = {"application": application, "job": application.job, "cv": cv, "match": match, "skills": skills,
               "interviews": application.interviews.all()}
    return render(request, "jobs/admin_application_detail.html", context)


@admin_required
def admin_job_delete(request, pk):
    job = get_object_or_404(Job, pk=pk)
    if request.method == "POST":
        job.delete()
        messages.success(request, _("The job was deleted."))
        return redirect("jobs:admin_job_list")
    return render(request, "jobs/admin_job_confirm_delete.html", {"job": job, "application_count": job.applications.count()})


@admin_required
def admin_applications(request):
    query = request.GET.get("q", "").strip()
    applications = Application.objects.select_related("candidate__profile", "job")
    if query:
        applications = applications.filter(
            Q(candidate__username__icontains=query) | Q(candidate__first_name__icontains=query)
            | Q(candidate__last_name__icontains=query) | Q(candidate__email__icontains=query)
            | Q(job__title__icontains=query)
        )
    return render(request, "jobs/admin_applications.html", {"page_obj": _paginate(request, applications), "q": query})

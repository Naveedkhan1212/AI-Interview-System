from datetime import timedelta

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.cv_analysis.models import CV
from apps.interviews.models import Interview
from apps.jobs.models import Application, Job

from .decorators import admin_required, candidate_required
from .forms import (
    CandidateProfileForm, CandidateRegistrationForm, LoginForm,
    StyledPasswordChangeForm, UserNameForm,
)
from .dashboard import profile_completeness, registrations_by_month, score_trend
from .models import CandidateProfile, User


class SignInView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


class ChangePasswordView(SuccessMessageMixin, PasswordChangeView):
    template_name = "accounts/password_change.html"
    form_class = StyledPasswordChangeForm
    success_url = reverse_lazy("accounts:dashboard")
    success_message = _("Your password was changed successfully.")


def register(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")
    form = CandidateRegistrationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, _("Welcome! Your account was created."))
        return redirect("accounts:dashboard")
    return render(request, "accounts/register.html", {"form": form})


@login_required
def dashboard(request):
    """Sends each person to the right home page for their role."""
    if request.user.is_admin_role:
        return redirect("accounts:admin_home")
    return redirect("accounts:candidate_home")


@admin_required
def admin_home(request):
    candidates = User.objects.filter(role=User.Role.CANDIDATE)
    context = {
        "total_candidates": candidates.count(),
        "new_this_week": candidates.filter(date_joined__gte=timezone.now() - timedelta(days=7)).count(),
        "recent_candidates": candidates.select_related("profile").order_by("-date_joined")[:5],
        "registrations_chart": registrations_by_month(6),
        "active_jobs": Job.objects.filter(is_active=True).count(),
        "total_applications": Application.objects.count(),
    }
    return render(request, "accounts/admin_home.html", context)


@admin_required
def candidate_list(request):
    """Administrator view of all registered candidates, with search and pages."""
    query = request.GET.get("q", "").strip()
    candidates = User.objects.filter(role=User.Role.CANDIDATE).select_related("profile", "cv").order_by("-date_joined")
    if query:
        candidates = candidates.filter(
            Q(username__icontains=query) | Q(first_name__icontains=query) | Q(last_name__icontains=query)
            | Q(email__icontains=query) | Q(profile__country__icontains=query)
        )
    page_obj = Paginator(candidates, 10).get_page(request.GET.get("page"))
    return render(request, "accounts/candidate_list.html", {"page_obj": page_obj, "q": query})


@candidate_required
def candidate_home(request):
    profile_obj, _created = CandidateProfile.objects.get_or_create(user=request.user)
    context = {
        "completeness": profile_completeness(profile_obj),
        "available_jobs": Job.objects.filter(is_active=True).count(),
        "my_application_count": Application.objects.filter(candidate=request.user).count(),
        "cv": CV.objects.filter(candidate=request.user).first(),
        "score_trend": score_trend(request.user),
        "completed_interviews": Interview.objects.filter(
            application__candidate=request.user, status=Interview.Status.COMPLETED
        ).count(),
    }
    return render(request, "accounts/candidate_home.html", context)


@candidate_required
def profile(request):
    profile_obj, _created = CandidateProfile.objects.get_or_create(user=request.user)
    name_form = UserNameForm(request.POST or None, instance=request.user, prefix="u")
    profile_form = CandidateProfileForm(request.POST or None, instance=profile_obj, prefix="p")
    if request.method == "POST" and name_form.is_valid() and profile_form.is_valid():
        name_form.save()
        profile_form.save()
        messages.success(request, _("Your profile was updated."))
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {"name_form": name_form, "profile_form": profile_form})

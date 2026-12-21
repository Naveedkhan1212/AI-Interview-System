from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _


class Job(models.Model):
    """A job announcement created by an administrator."""

    class Difficulty(models.TextChoices):
        EASY = "EASY", _("Easy")
        MEDIUM = "MEDIUM", _("Medium")
        HARD = "HARD", _("Hard")

    title = models.CharField(_("job title"), max_length=150)
    description = models.TextField(_("job description"))
    # A JSON list such as ["Python", "SQL"]. Phase 7 compares this with the CV skills.
    required_skills = models.JSONField(_("required skills"), default=list)
    education_requirement = models.CharField(_("education requirement"), max_length=200, blank=True)
    min_experience_years = models.PositiveSmallIntegerField(
        _("minimum experience (years)"), default=0, validators=[MaxValueValidator(40)]
    )
    difficulty = models.CharField(
        _("interview difficulty"), max_length=10, choices=Difficulty.choices, default=Difficulty.MEDIUM
    )
    is_active = models.BooleanField(_("accepting applications"), default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="created_jobs"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class Application(models.Model):
    """A candidate applying to a job. One candidate can apply to a job only once."""

    candidate = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="applications",
        limit_choices_to={"role": "CANDIDATE"},
    )
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="applications")
    applied_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-applied_at"]
        constraints = [
            models.UniqueConstraint(fields=["candidate", "job"], name="unique_application_per_job"),
        ]

    def __str__(self):
        return f"{self.candidate} -> {self.job}"

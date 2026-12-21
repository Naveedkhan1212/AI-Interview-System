import uuid

from django.conf import settings
from django.db import models

from services.cv_profile import LEVEL_LABELS

from .storage import get_private_storage


def cv_upload_path(instance, filename):
    """Files are saved under a random name, never the name the user typed."""
    return f"cvs/{uuid.uuid4().hex}.pdf"


class CV(models.Model):
    """The current CV of a candidate (uploading again replaces it)."""

    candidate = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="cv",
        limit_choices_to={"role": "CANDIDATE"},
    )
    file = models.FileField(upload_to=cv_upload_path, storage=get_private_storage)
    original_filename = models.CharField(max_length=255)  # only for display
    file_size = models.PositiveIntegerField(help_text="bytes")
    page_count = models.PositiveSmallIntegerField()
    extracted_text = models.TextField()
    uploaded_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Filled in by the CV analysis (Phase 7)
    education_level = models.CharField(max_length=12, blank=True)
    education_entries = models.JSONField(default=list, blank=True)
    experience_years = models.FloatField(null=True, blank=True)
    experience_source = models.CharField(max_length=10, blank=True)  # "stated" or "estimated"
    analyzed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "CV"
        verbose_name_plural = "CVs"

    def __str__(self):
        return f"CV of {self.candidate}"

    @property
    def education_label(self):
        return LEVEL_LABELS.get(self.education_level, "")


class CVSkill(models.Model):
    """A skill found in a CV. One row per skill per CV."""

    class Level(models.TextChoices):
        DEMONSTRATED = "demonstrated", "Demonstrated"
        LISTED = "listed", "Listed only"

    cv = models.ForeignKey(CV, on_delete=models.CASCADE, related_name="skills")
    name = models.CharField(max_length=100)
    category = models.CharField(max_length=60)
    mentions = models.PositiveSmallIntegerField(default=1)
    level = models.CharField(max_length=12, choices=Level.choices)

    class Meta:
        ordering = ["category", "name"]
        constraints = [models.UniqueConstraint(fields=["cv", "name"], name="unique_skill_per_cv")]

    def __str__(self):
        return f"{self.name} ({self.level})"

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator, RegexValidator
from django.db import models
from django.utils.translation import gettext_lazy as _


class User(AbstractUser):
    """
    One user table for everybody. The `role` field decides what the person can do.
    We extend Django's AbstractUser so password hashing, sessions and permissions
    all keep working without us rebuilding them.
    """

    class Role(models.TextChoices):
        ADMIN = "ADMIN", _("Administrator")
        CANDIDATE = "CANDIDATE", _("Candidate")

    email = models.EmailField(_("email address"), unique=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.CANDIDATE)

    def save(self, *args, **kwargs):
        # A Django superuser (made with `createsuperuser`) is always an Administrator.
        if self.is_superuser:
            self.role = self.Role.ADMIN
        if self.email:
            self.email = self.email.strip().lower()
        super().save(*args, **kwargs)

    @property
    def is_admin_role(self):
        return self.role == self.Role.ADMIN

    @property
    def is_candidate_role(self):
        return self.role == self.Role.CANDIDATE

    def __str__(self):
        return self.get_full_name() or self.username


phone_validator = RegexValidator(
    regex=r"^\+?[0-9 ()\-]{7,20}$",
    message=_("Enter a valid phone number, for example +92 300 1234567."),
)


class CandidateProfile(models.Model):
    """Extra information that only candidates have."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    phone = models.CharField(max_length=20, blank=True, validators=[phone_validator])
    country = models.CharField(max_length=100, blank=True)
    headline = models.CharField(_("professional headline"), max_length=150, blank=True)
    education = models.CharField(_("highest education"), max_length=150, blank=True)
    experience_years = models.PositiveSmallIntegerField(
        _("years of experience"), default=0, validators=[MaxValueValidator(60)]
    )
    linkedin_url = models.URLField(_("LinkedIn URL"), blank=True)
    bio = models.TextField(_("short bio"), blank=True, max_length=1000)
    preferred_language = models.CharField(
        _("preferred language"), max_length=5, choices=settings.LANGUAGES, default="en"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Profile of {self.user}"

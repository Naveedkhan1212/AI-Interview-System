from django.apps import AppConfig


class CvAnalysisConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.cv_analysis"

    def ready(self):
        from . import signals  # noqa: F401

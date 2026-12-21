from django.core.management.base import BaseCommand

from apps.cv_analysis.analysis import analyze_cv
from apps.cv_analysis.models import CV


class Command(BaseCommand):
    help = "Re-analyses every stored CV (use it after changing services/skills_data.py)."

    def handle(self, *args, **options):
        count = 0
        for cv in CV.objects.select_related("candidate"):
            analyze_cv(cv)
            count += 1
        self.stdout.write(self.style.SUCCESS(f"Analysed {count} CV(s)."))

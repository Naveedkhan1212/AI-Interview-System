from django.core.management.base import BaseCommand

from apps.interviews.models import Interview
from apps.reports.generation import generate_report


class Command(BaseCommand):
    help = "(Re)writes the candidate report of every scored interview. Add --ai to let the local AI write the text."

    def add_arguments(self, parser):
        parser.add_argument("--ai", action="store_true", help="use the AI for the summary and recommendations (slower)")

    def handle(self, *args, **options):
        count = 0
        for interview in Interview.objects.filter(evaluation_status=Interview.EvaluationStatus.DONE):
            if generate_report(interview.pk, use_ai=options["ai"]):
                count += 1
        self.stdout.write(self.style.SUCCESS(f"Wrote {count} report(s)."))

from django.core.management.base import BaseCommand, CommandError

from apps.interviews.generation import create_interview, run_generation
from apps.interviews.models import Interview
from apps.jobs.models import Application


class Command(BaseCommand):
    help = "Writes interview questions for one application and prints them (handy for testing the AI)."

    def add_arguments(self, parser):
        parser.add_argument("application_id", type=int)
        parser.add_argument("--questions", type=int, help="how many questions (4 to 15)")

    def handle(self, *args, **options):
        try:
            application = Application.objects.select_related("job", "candidate").get(pk=options["application_id"])
        except Application.DoesNotExist:
            raise CommandError(f"There is no application with id {options['application_id']}.")
        if not hasattr(application.candidate, "cv"):
            raise CommandError("This candidate has not uploaded a CV.")

        interview = create_interview(application)
        if options["questions"]:
            interview.planned_count = options["questions"]
            interview.save(update_fields=["planned_count"])
        self.stdout.write(f"Writing questions for '{application.job.title}' ({application.candidate})... this can take a few minutes.")
        interview = run_generation(interview.pk)

        if interview.status == Interview.Status.FAILED:
            raise CommandError(f"Failed: {interview.error_message}")
        for q in interview.questions.all():
            tag = " [backup]" if q.source == "fallback" else ""
            self.stdout.write(f"\n{q.order}. [{q.get_category_display()}{': ' + q.skill if q.skill else ''}]{tag}\n   {q.text}")
            for point in q.expected_points:
                self.stdout.write(f"     - {point}")
        self.stdout.write(self.style.SUCCESS(f"\nDone in {interview.generation_seconds} s (interview #{interview.pk})."))

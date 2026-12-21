from django.core.management.base import BaseCommand, CommandError

from apps.interviews.evaluation import claim_evaluation, run_evaluation
from apps.interviews.models import Interview


class Command(BaseCommand):
    help = "Scores one finished interview and prints the results (handy for testing the rubric)."

    def add_arguments(self, parser):
        parser.add_argument("interview_id", type=int)
        parser.add_argument("--reset", action="store_true", help="throw away old scores and score everything again")

    def handle(self, *args, **options):
        try:
            interview = Interview.objects.get(pk=options["interview_id"])
        except Interview.DoesNotExist:
            raise CommandError(f"There is no interview with id {options['interview_id']}.")
        if interview.status != Interview.Status.COMPLETED:
            raise CommandError("This interview is not finished yet, so it cannot be scored.")
        if not claim_evaluation(interview.pk, reset=options["reset"]):
            raise CommandError("An evaluation is already running for this interview.")

        self.stdout.write("Scoring the answers... this can take a few minutes on a CPU.")
        interview = run_evaluation(interview.pk)
        if interview.evaluation_status != Interview.EvaluationStatus.DONE:
            raise CommandError(f"Evaluation failed: {interview.evaluation_error}")

        for question in interview.questions.select_related("evaluation"):
            ev = question.evaluation
            flags = f"  flags: {', '.join(ev.flags)}" if ev.flags else ""
            self.stdout.write(
                f"\nQ{question.order} [{question.get_category_display()}]  {ev.score} / 10"
                f"   (relevance {ev.relevance:g}, correctness {ev.correctness:g}, completeness {ev.completeness:g}, clarity {ev.clarity:g})"
                f"   key points: AI {ev.llm_coverage:.2f}, {ev.similarity_method} {ev.semantic_coverage if ev.semantic_coverage is not None else '-'}{flags}"
            )
            self.stdout.write(f"   {question.text}")
            if ev.feedback:
                self.stdout.write(f"   feedback: {ev.feedback}")
        self.stdout.write(self.style.SUCCESS(f"\nFinal interview score: {interview.final_score} / 10  ({interview.evaluation_seconds} s)"))

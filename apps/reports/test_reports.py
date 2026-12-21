from io import StringIO
from unittest import mock

from django.core.management import call_command
from django.urls import reverse
from django.utils.html import escape

from apps.accounts.models import User
from apps.interviews.models import AnswerEvaluation, Interview
from apps.interviews.testing import PASSWORD, InterviewTestCase, make_candidate
from services.ollama_client import OllamaError

from .generation import ensure_report
from .models import InterviewReport

AJAX = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}


def q_text(n):
    return f"Please explain topic number {n} and give a practical example from your own work?"


class ReportTestCase(InterviewTestCase):
    """Alice's interview is finished and scored. Helpers for the three roles."""

    def setUp(self):
        super().setUp()
        self.start()
        self.interview_obj = self.interview()
        self.finish()

    def url(self, name, *args):
        return reverse(f"reports:{name}", args=args or [self.interview_obj.pk])

    def finish(self, answers=None, follow_up_on_first=False):
        base = reverse("interviews:chat_begin", args=[self.interview_obj.pk])
        self.client.post(base, **AJAX)
        answer_url = reverse("interviews:chat_answer", args=[self.interview_obj.pk])
        for number in range(1, 7):
            if number == 1 and follow_up_on_first:
                self.turn_data = {"needs_follow_up": True, "follow_up": "Could you give one concrete example of that?"}
            elif number == 2:
                self.turn_data = {}
            text = answers[number - 1] if answers else f"My detailed answer number {number} about this topic"
            self.client.post(answer_url, {"answer": text}, **AJAX)
            if number == 1 and follow_up_on_first:
                self.client.post(answer_url, {"answer": "Here is my concrete example."}, **AJAX)
        self.interview_obj.refresh_from_db()

    def as_admin(self):
        User.objects.get_or_create(username="boss", defaults=dict(email="boss@example.com", is_superuser=True, is_staff=True, role="ADMIN"))
        boss = User.objects.get(username="boss")
        boss.set_password(PASSWORD)
        boss.save()
        self.client.login(username="boss", password=PASSWORD)


class ReportGenerationTests(ReportTestCase):
    def test_the_report_is_written_automatically_after_scoring(self):
        report = InterviewReport.objects.get(interview=self.interview_obj)
        self.assertEqual(report.source, "ai")
        self.assertEqual(report.llm_model, "qwen2.5:3b")
        self.assertIn("clear answers", report.summary)
        self.assertEqual(report.strengths, ["Clear structure"])
        self.assertEqual(report.weaknesses, ["Lacks detail"])
        self.assertEqual(report.missing_concepts, ["Second point"])
        self.assertEqual(report.improvement_areas, ["Technical depth"])
        self.assertEqual(len(report.recommendations), 2)

    def test_the_ai_only_sees_aggregated_feedback_never_scores(self):
        request = self.report_requests()[0]
        prompt = request["messages"][1]["content"]
        self.assertIn("- Clear structure", prompt)
        self.assertIn("- Second point", prompt)
        self.assertNotIn("/10", prompt)
        self.assertEqual(len(self.report_requests()), 1)

    def test_unusable_ai_text_gives_a_rule_based_report(self):
        self.report_data = "not json"
        self.client.post(reverse("interviews:evaluation_retry", args=[self.interview_obj.pk]))
        from apps.reports.generation import generate_report
        report = generate_report(self.interview_obj.pk)
        self.assertEqual(report.source, "rule")
        self.assertEqual(report.llm_model, "")
        self.assertIn("ML Engineer", report.summary)

    def test_ollama_failing_never_blocks_scoring_or_the_report(self):
        from apps.reports.generation import generate_report
        with mock.patch("apps.reports.generation.write_narrative", side_effect=OllamaError("down")):
            report = generate_report(self.interview_obj.pk)
        self.assertEqual(report.source, "rule")
        self.assertEqual(InterviewReport.objects.filter(interview=self.interview_obj).count(), 1)

    def test_an_unexpected_report_error_does_not_break_the_evaluation(self):
        from apps.interviews.evaluation import start_evaluation
        with mock.patch("apps.reports.generation.build_items", side_effect=RuntimeError("boom")), \
                self.assertLogs("apps.interviews.evaluation", level="ERROR"):
            start_evaluation(self.interview_obj.pk, reset=True)
        self.assertEqual(self.interview_obj.__class__.objects.get(pk=self.interview_obj.pk).evaluation_status, "DONE")

    def test_scoring_again_replaces_the_report(self):
        from apps.interviews.evaluation import start_evaluation
        start_evaluation(self.interview_obj.pk, reset=True)
        self.assertEqual(InterviewReport.objects.filter(interview=self.interview_obj).count(), 1)
        self.assertEqual(len(self.report_requests()), 2)

    def test_interviews_scored_before_reports_existed_get_an_instant_rule_based_report(self):
        InterviewReport.objects.all().delete()
        calls = len(self.fake.chat_requests)
        report = ensure_report(self.interview_obj)
        self.assertEqual(report.source, "rule")
        self.assertEqual(len(self.fake.chat_requests), calls)   # no AI call while a page loads

    def test_generate_reports_command(self):
        InterviewReport.objects.all().delete()
        out = StringIO()
        call_command("generate_reports", stdout=out)
        self.assertIn("Wrote 1 report(s)", out.getvalue())
        self.assertEqual(InterviewReport.objects.get().source, "rule")
        call_command("generate_reports", "--ai", stdout=out)
        self.assertEqual(InterviewReport.objects.get().source, "ai")


class ReportPageTests(ReportTestCase):
    def test_candidate_sees_scores_charts_and_advice(self):
        page = self.client.get(self.url("report"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, f"{self.interview_obj.final_score:.1f}")
        self.assertContains(page, "ML Engineer")
        self.assertContains(page, "not definitive hiring decisions")
        self.assertContains(page, 'id="score-chart"')
        self.assertContains(page, 'id="criteria-chart"')
        self.assertContains(page, "Print / save as PDF")
        self.assertContains(page, "You gave clear answers on several topics")
        self.assertContains(page, "Practise explaining each concept with a concrete example.")
        self.assertContains(page, "Missing technical concepts")

    def test_chart_data_uses_the_scores_of_each_question(self):
        page = self.client.get(self.url("report"))
        evaluations = AnswerEvaluation.objects.filter(question__interview=self.interview_obj).order_by("question__order")
        self.assertEqual(page.context["score_chart"]["values"], [e.effective_score for e in evaluations])
        self.assertEqual(page.context["score_chart"]["labels"], [f"Q{n}" for n in range(1, 7)])
        self.assertEqual(page.context["criteria_chart"]["labels"], ["Relevance", "Correctness", "Completeness", "Clarity"])
        self.assertEqual(page.context["criteria_chart"]["values"], [8.0, 7.0, 6.0, 8.0])

    def test_the_full_transcript_comes_with_feedback_and_scores_in_order(self):
        body = self.client.get(self.url("report")).content.decode()
        positions = []
        for n in range(1, 7):
            positions += [body.index(q_text(n)), body.index(f"My detailed answer number {n} about this topic")]
        self.assertEqual(positions, sorted(positions))                    # question, answer, question, answer...
        self.assertIn("Hello Alice, welcome to your interview", body)     # the greeting
        self.assertIn("your interview is complete", body)                 # the closing
        self.assertEqual(body.count("Add a concrete example."), 6)         # the feedback of every question
        self.assertEqual(body.count("Clear structure"), 6 + 1)             # per question + aggregated strengths
        for n in range(1, 7):
            self.assertIn(f'id="q{n}"', body)

    def test_follow_up_questions_and_answers_are_part_of_the_transcript(self):
        # a fresh interview with a follow-up on the first question
        self.interview_obj.delete()
        self.start()
        self.interview_obj = Interview.objects.get(application=self.application)
        self.finish(follow_up_on_first=True)
        body = self.client.get(self.url("report")).content.decode()
        self.assertIn("Could you give one concrete example of that?", body)
        self.assertIn("Here is my concrete example.", body)
        self.assertLess(body.index("Could you give one concrete example"), body.index("Here is my concrete example."))
        second_question = self.interview_obj.questions.get(order=2).text   # a new interview has newly written questions
        self.assertLess(body.index("Here is my concrete example."), body.index(second_question))

    def test_key_points_and_examiner_data_are_hidden_from_the_candidate(self):
        body = self.client.get(self.url("report")).content.decode()
        self.assertNotIn("First point", body)
        self.assertNotIn("Key points of a strong answer", body)
        self.assertNotIn("Examiner view", body)

    def test_administrators_get_the_same_report_plus_examiner_details(self):
        self.as_admin()
        page = self.client.get(self.url("admin_report"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "alice@example.com")
        self.assertContains(page, "Key points of a strong answer")
        self.assertContains(page, "First point 1")
        self.assertContains(page, "Examiner view")
        self.assertNotContains(page, "I think this score is unfair")   # administrators cannot dispute

    def test_answers_typed_by_the_candidate_are_escaped(self):
        self.interview_obj.delete()
        self.start()
        self.interview_obj = Interview.objects.get(application=self.application)
        self.finish(["<script>alert(1)</script>"] + [f"Answer {n}" for n in range(2, 7)])
        body = self.client.get(self.url("report")).content.decode()
        self.assertIn(escape("<script>alert(1)</script>"), body)
        self.assertNotIn("<script>alert(1)", body)

    def test_an_unscored_interview_has_no_report_yet(self):
        Interview.objects.filter(pk=self.interview_obj.pk).update(evaluation_status="RUNNING")
        response = self.client.get(self.url("report"))
        self.assertRedirects(response, reverse("interviews:chat", args=[self.interview_obj.pk]), fetch_redirect_response=False)

    def test_access_rules(self):
        make_candidate("bob")
        self.client.login(username="bob", password=PASSWORD)
        self.assertEqual(self.client.get(self.url("report")).status_code, 404)
        self.assertEqual(self.client.get(self.url("admin_report")).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.url("report")).status_code, 302)
        self.as_admin()
        self.assertEqual(self.client.get(self.url("report")).status_code, 403)   # the candidate route is for candidates


class HistoryAndDashboardTests(ReportTestCase):
    def test_my_interviews_lists_only_my_interviews_with_a_link_to_the_report(self):
        make_candidate("bob")
        page = self.client.get(reverse("reports:my_interviews"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "ML Engineer")
        self.assertContains(page, reverse("reports:report", args=[self.interview_obj.pk]))
        self.assertContains(page, f"{self.interview_obj.final_score:.1f}")
        self.client.login(username="bob", password=PASSWORD)
        self.assertNotContains(self.client.get(reverse("reports:my_interviews")), "ML Engineer")

    def test_sidebar_links_are_live(self):
        page = self.client.get(reverse("accounts:candidate_home"))
        self.assertContains(page, reverse("reports:my_interviews"))
        self.assertContains(page, reverse("reports:my_disputes"))
        self.assertNotContains(page, "Performance reports")

    def test_dashboard_shows_the_score_trend_after_a_scored_interview(self):
        page = self.client.get(reverse("accounts:candidate_home"))
        self.assertEqual(page.context["score_trend"]["values"], [self.interview_obj.final_score])
        self.assertContains(page, 'id="trend-data"')
        self.assertEqual(page.context["score_trend"]["type"], "line")

    def test_the_chat_page_links_to_the_full_report(self):
        page = self.client.get(reverse("interviews:chat", args=[self.interview_obj.pk]))
        self.assertContains(page, reverse("reports:report", args=[self.interview_obj.pk]))

    def test_admin_results_list_search_and_access(self):
        self.as_admin()
        page = self.client.get(reverse("reports:admin_interviews"))
        self.assertContains(page, "Alice")
        self.assertContains(page, reverse("reports:admin_report", args=[self.interview_obj.pk]))
        self.assertEqual(len(self.client.get(reverse("reports:admin_interviews"), {"q": "ML Engineer"}).context["page_obj"]), 1)
        self.assertEqual(len(self.client.get(reverse("reports:admin_interviews"), {"q": "zzzz"}).context["page_obj"]), 0)
        self.assertContains(page, reverse("reports:admin_disputes"))     # sidebar link
        self.client.login(username="alice", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("reports:admin_interviews")).status_code, 403)

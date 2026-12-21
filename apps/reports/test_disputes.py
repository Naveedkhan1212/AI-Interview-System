from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape

from apps.accounts.models import User
from apps.interviews.evaluation import ai_final_score
from apps.interviews.models import AnswerEvaluation, Interview
from apps.interviews.testing import PASSWORD, make_candidate
from services.evaluator import final_interview_score

from .disputes import DisputeError, decide_dispute
from .models import ScoreDispute
from .test_reports import ReportTestCase

REASON = "My answer already explained the main idea with an example from my project."
RESPONSE = "I read your answer again and checked the key points carefully."


class DisputeTestCase(ReportTestCase):
    def setUp(self):
        super().setUp()
        self.question = self.interview_obj.questions.get(order=2)

    def dispute_url(self, question=None):
        return reverse("reports:dispute_create", args=[self.interview_obj.pk, (question or self.question).pk])

    def file(self, reason=REASON, question=None):
        return self.client.post(self.dispute_url(question), {"reason": reason})

    def evaluation(self, order=2):
        return AnswerEvaluation.objects.get(question__interview=self.interview_obj, question__order=order)

    def refresh(self):
        self.interview_obj.refresh_from_db()
        return self.interview_obj

    def decide(self, dispute, decision="accept", score="9", response=RESPONSE):
        return self.client.post(reverse("reports:admin_dispute_detail", args=[dispute.pk]),
                                {"decision": decision, "new_score": score, "response": response})

    def filed(self):
        self.file()
        return ScoreDispute.objects.get()


class FilingTests(DisputeTestCase):
    def test_a_candidate_can_dispute_one_question(self):
        response = self.file()
        self.assertRedirects(response, f"{reverse('reports:report', args=[self.interview_obj.pk])}#q2", fetch_redirect_response=False)
        dispute = ScoreDispute.objects.get()
        self.assertEqual((dispute.status, dispute.question, dispute.reason), ("OPEN", self.question, REASON))
        self.assertEqual(dispute.original_score, self.evaluation().score)
        self.assertIsNone(dispute.adjusted_score)

    def test_the_report_shows_the_button_then_the_status(self):
        before = self.client.get(reverse("reports:report", args=[self.interview_obj.pk]))
        self.assertContains(before, "I think this score is unfair")
        self.assertContains(before, self.dispute_url())
        self.file()
        after = self.client.get(reverse("reports:report", args=[self.interview_obj.pk]))
        self.assertContains(after, "Waiting for review")
        self.assertContains(after, REASON)
        self.assertNotContains(after, self.dispute_url())
        self.assertContains(after, self.dispute_url(self.interview_obj.questions.get(order=3)))   # other questions stay open

    def test_the_candidate_can_follow_their_disputes(self):
        self.file()
        page = self.client.get(reverse("reports:my_disputes"))
        self.assertContains(page, "Waiting for review")
        self.assertContains(page, "Q2")

    def test_reasons_that_are_too_short_or_too_long_are_refused(self):
        for reason in ("", "Unfair.", "x" * 19, "x" * 1001):
            self.file(reason)
        self.assertEqual(ScoreDispute.objects.count(), 0)
        self.assertContains(self.client.get(reverse("reports:report", args=[self.interview_obj.pk])), "at least 20 characters")

    def test_the_reason_is_escaped_everywhere(self):
        self.file("<script>alert('x')</script> this score ignores my example")
        self.as_admin()
        dispute = ScoreDispute.objects.get()
        page = self.client.get(reverse("reports:admin_dispute_detail", args=[dispute.pk]))
        self.assertNotContains(page, "<script>alert")
        self.assertContains(page, escape("<script>alert('x')</script>"))

    def test_only_one_dispute_per_question(self):
        self.file()
        self.file("A second attempt with another long enough reason.")
        self.assertEqual(ScoreDispute.objects.count(), 1)
        self.assertEqual(ScoreDispute.objects.get().reason, REASON)

    def test_the_dispute_period_ends(self):
        Interview.objects.filter(pk=self.interview_obj.pk).update(evaluated_at=timezone.now() - timezone.timedelta(days=15))
        self.file()
        self.assertEqual(ScoreDispute.objects.count(), 0)
        page = self.client.get(reverse("reports:report", args=[self.interview_obj.pk]))
        self.assertContains(page, "dispute period (14 days after scoring) is over")
        self.assertNotContains(page, self.dispute_url())
        with override_settings(DISPUTE_WINDOW_DAYS=30):
            self.file()
        self.assertEqual(ScoreDispute.objects.count(), 1)

    def test_scores_must_be_final(self):
        Interview.objects.filter(pk=self.interview_obj.pk).update(evaluation_status="RUNNING")
        self.file()
        self.assertEqual(ScoreDispute.objects.count(), 0)

    def test_access_rules(self):
        self.assertEqual(self.client.get(self.dispute_url()).status_code, 405)
        self.assertEqual(self.client.post(reverse("reports:dispute_create", args=[self.interview_obj.pk, 99999]), {"reason": REASON}).status_code, 404)
        make_candidate("bob")
        self.client.login(username="bob", password=PASSWORD)
        self.assertEqual(self.file().status_code, 404)
        self.client.logout()
        self.assertEqual(self.file().status_code, 302)
        self.as_admin()
        self.assertEqual(self.file().status_code, 403)
        self.assertEqual(ScoreDispute.objects.count(), 0)


class AdminReviewTests(DisputeTestCase):
    def test_the_queue_and_the_sidebar_counter(self):
        dispute = self.filed()
        self.as_admin()
        queue = self.client.get(reverse("reports:admin_disputes"))
        self.assertContains(queue, "Alice")
        self.assertContains(queue, reverse("reports:admin_dispute_detail", args=[dispute.pk]))
        self.assertEqual(queue.context["open_disputes"], 1)
        self.assertEqual(len(self.client.get(reverse("reports:admin_disputes"), {"status": "ACCEPTED"}).context["page_obj"]), 0)
        self.assertEqual(len(self.client.get(reverse("reports:admin_disputes"), {"status": "ALL"}).context["page_obj"]), 1)
        self.client.login(username="alice", password=PASSWORD)
        self.assertNotIn("open_disputes", self.client.get(reverse("accounts:candidate_home")).context)

    def test_the_review_page_has_everything_needed_to_decide(self):
        dispute = self.filed()
        self.as_admin()
        page = self.client.get(reverse("reports:admin_dispute_detail", args=[dispute.pk]))
        self.assertContains(page, REASON)
        self.assertContains(page, "My detailed answer number 2 about this topic")
        self.assertContains(page, "First point 2")                     # the key points, for the examiner
        self.assertContains(page, "Relevance 8")
        self.assertContains(page, "Save decision")

    def test_accepting_changes_the_score_but_keeps_the_ai_score(self):
        dispute = self.filed()
        ai_score, old_final = self.evaluation().score, self.refresh().final_score
        self.as_admin()
        response = self.decide(dispute, "accept", "9.5")
        self.assertRedirects(response, reverse("reports:admin_disputes"))
        dispute.refresh_from_db()
        evaluation = self.evaluation()
        self.assertEqual((dispute.status, dispute.adjusted_score), ("ACCEPTED", 9.5))
        self.assertEqual((evaluation.adjusted_score, evaluation.score, evaluation.effective_score), (9.5, ai_score, 9.5))
        self.assertEqual((dispute.original_score, dispute.reviewed_by.username), (ai_score, "boss"))
        self.assertIsNotNone(dispute.reviewed_at)
        evaluations = AnswerEvaluation.objects.filter(question__interview=self.interview_obj).select_related("question")
        expected = final_interview_score([(e.question.category, e.effective_score) for e in evaluations])
        self.assertEqual(self.refresh().final_score, expected)
        self.assertGreater(expected, old_final)
        self.assertEqual(ai_final_score(self.interview_obj.pk), old_final)   # the AI's own result is still reproducible

    def test_rejecting_changes_nothing_but_records_the_decision(self):
        dispute = self.filed()
        before = self.refresh().final_score
        self.as_admin()
        self.decide(dispute, "reject", "", RESPONSE)
        dispute.refresh_from_db()
        self.assertEqual((dispute.status, dispute.adjusted_score, dispute.admin_response), ("REJECTED", None, RESPONSE))
        self.assertIsNone(self.evaluation().adjusted_score)
        self.assertEqual(self.refresh().final_score, before)

    def test_the_candidate_sees_the_decision_and_the_reviewed_scores(self):
        dispute = self.filed()
        ai_score = self.evaluation().score
        self.as_admin()
        self.decide(dispute, "accept", "9")
        self.client.login(username="alice", password=PASSWORD)
        page = self.client.get(reverse("reports:report", args=[self.interview_obj.pk]))
        self.assertContains(page, "Accepted: score changed")
        self.assertContains(page, RESPONSE)
        self.assertContains(page, f"AI score was {ai_score:.1f}")
        self.assertContains(page, "Reviewed by an administrator")
        self.assertEqual(page.context["score_chart"]["values"][1], 9.0)
        self.assertTrue(page.context["reviewed"])
        listing = self.client.get(reverse("reports:my_disputes"))
        self.assertContains(listing, "Accepted: score changed")
        self.assertContains(listing, RESPONSE)
        self.assertEqual(self.client.get(reverse("accounts:candidate_home")).context["score_trend"]["values"], [self.refresh().final_score])

    def test_invalid_decisions_change_nothing(self):
        dispute = self.filed()
        self.as_admin()
        for decision, score, response in (("accept", "", RESPONSE), ("accept", "11", RESPONSE), ("accept", "-1", RESPONSE),
                                          ("accept", "abc", RESPONSE), ("accept", "8", "ok"), ("reject", "", ""), ("maybe", "8", RESPONSE)):
            self.assertEqual(self.decide(dispute, decision, score, response).status_code, 200, (decision, score, response))
        dispute.refresh_from_db()
        self.assertEqual(dispute.status, "OPEN")
        self.assertIsNone(self.evaluation().adjusted_score)

    def test_decisions_are_final(self):
        dispute = self.filed()
        self.as_admin()
        self.decide(dispute, "accept", "9")
        again = self.decide(dispute, "accept", "2", "Changing my mind about this decision now.")
        self.assertContains(again, "already been decided")            # the admin is told why nothing changed
        self.assertContains(again, "Decisions are final")
        dispute.refresh_from_db()
        self.assertEqual(dispute.adjusted_score, 9.0)
        with self.assertRaisesMessage(DisputeError, "already been decided"):
            decide_dispute(dispute.pk, User.objects.get(username="boss"), True, 3.0, RESPONSE)
        self.assertEqual(self.evaluation().adjusted_score, 9.0)

    def test_the_review_page_of_a_decided_dispute_shows_the_decision_and_no_form(self):
        dispute = self.filed()
        self.as_admin()
        self.decide(dispute, "reject", "", RESPONSE)
        page = self.client.get(reverse("reports:admin_dispute_detail", args=[dispute.pk]))
        self.assertContains(page, RESPONSE)
        self.assertContains(page, "Decided by")
        self.assertNotContains(page, "Save decision")

    def test_candidates_cannot_review_disputes(self):
        dispute = self.filed()
        for url in (reverse("reports:admin_disputes"), reverse("reports:admin_dispute_detail", args=[dispute.pk])):
            self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.decide(dispute).status_code, 403)
        dispute.refresh_from_db()
        self.assertEqual(dispute.status, "OPEN")

    def test_scoring_again_is_blocked_while_disputes_exist(self):
        dispute = self.filed()
        self.as_admin()
        self.decide(dispute, "accept", "9")
        count = len(self.eval_requests())
        self.client.post(reverse("interviews:admin_reevaluate", args=[self.interview_obj.pk]))
        self.assertEqual(len(self.eval_requests()), count)
        self.assertEqual(self.evaluation().adjusted_score, 9.0)         # the reviewed score survived
        self.assertContains(self.client.get(reverse("interviews:admin_detail", args=[self.interview_obj.pk])), "Evaluate again")

    def test_the_decision_is_visible_in_the_examiner_reports(self):
        dispute = self.filed()
        self.as_admin()
        self.decide(dispute, "accept", "9")
        page = self.client.get(reverse("reports:admin_report", args=[self.interview_obj.pk]))
        self.assertContains(page, "Accepted: score changed")
        self.assertEqual(page.context["ai_final_score"], ai_final_score(self.interview_obj.pk))

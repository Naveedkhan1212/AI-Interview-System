"""Phase 13: security regression tests that cut across all apps.

They check the rules every sensitive page must follow:
  * anonymous visitors are sent to the login page,
  * a role can only use its own pages,
  * a candidate can never reach another candidate's interview, report or dispute (no IDOR),
  * POST forms are protected by CSRF and GET cannot change anything,
  * a candidate cannot tamper with scores or decisions by posting extra fields.
"""
from django.test import Client
from django.urls import reverse

from apps.accounts.models import User
from apps.cv_analysis.models import CV
from apps.interviews.models import Interview
from apps.interviews.testing import PASSWORD, make_candidate
from apps.jobs.models import Job

from .disputes import DisputeError, decide_dispute
from .models import ScoreDispute
from .test_disputes import REASON, RESPONSE, DisputeTestCase


class SecurityTestCase(DisputeTestCase):
    """Alice (owner) has a finished, scored interview. Bob is another candidate."""

    def setUp(self):
        super().setUp()
        self.pk = self.interview_obj.pk
        self.qpk = self.question.pk
        self.bob = make_candidate("bob")

    # URLs that exist per role: (url name, arguments). Object ids are real so only permissions decide the result.
    def admin_urls(self):
        return [
            ("accounts:admin_home", []), ("accounts:candidate_list", []),
            ("jobs:admin_job_list", []), ("jobs:admin_job_create", []), ("jobs:admin_applications", []),
            ("jobs:admin_application_detail", [self.application.pk]), ("jobs:admin_job_detail", [self.job.pk]),
            ("jobs:admin_job_edit", [self.job.pk]), ("jobs:admin_job_delete", [self.job.pk]),
            ("interviews:ai_status", []), ("interviews:admin_detail", [self.pk]), ("interviews:admin_reevaluate", [self.pk]),
            ("cv_analysis:admin_cv_download", [self.alice.pk]),
            ("reports:admin_interviews", []), ("reports:admin_disputes", []), ("reports:admin_report", [self.pk]),
        ]

    def candidate_urls(self):
        return [
            ("accounts:candidate_home", []), ("accounts:profile", []),
            ("jobs:job_list", []), ("jobs:job_detail", [self.job.pk]), ("jobs:apply", [self.job.pk]), ("jobs:my_applications", []),
            ("cv_analysis:cv_manage", []), ("cv_analysis:cv_download", []), ("cv_analysis:cv_delete", []),
            ("interviews:start", [self.application.pk]), ("interviews:prepare", [self.pk]), ("interviews:status", [self.pk]),
            ("interviews:retry", [self.pk]), ("interviews:chat", [self.pk]), ("interviews:chat_begin", [self.pk]),
            ("interviews:chat_answer", [self.pk]), ("interviews:chat_respond", [self.pk]),
            ("interviews:evaluation_status", [self.pk]), ("interviews:evaluation_retry", [self.pk]),
            ("reports:my_interviews", []), ("reports:my_disputes", []), ("reports:report", [self.pk]),
            ("reports:dispute_create", [self.pk, self.qpk]),
        ]

    def both_methods(self, client, name, args):
        url = reverse(name, args=args)
        return [client.get(url), client.post(url, {})]


class RoleMatrixTests(SecurityTestCase):
    def test_anonymous_visitors_are_sent_to_the_login_page_everywhere(self):
        anonymous = Client()
        for name, args in self.admin_urls() + self.candidate_urls():
            for response in self.both_methods(anonymous, name, args):
                self.assertEqual(response.status_code, 302, name)
                self.assertTrue(response["Location"].startswith(reverse("accounts:login")), name)

    def test_a_candidate_gets_403_on_every_administrator_page(self):
        for name, args in self.admin_urls():
            for response in self.both_methods(self.client, name, args):  # self.client is logged in as Alice
                self.assertEqual(response.status_code, 403, name)

    def test_an_administrator_gets_403_on_every_candidate_page(self):
        self.as_admin()
        for name, args in self.candidate_urls():
            for response in self.both_methods(self.client, name, args):
                self.assertEqual(response.status_code, 403, name)

    def test_a_blocked_administrator_action_changes_nothing(self):
        before = (Job.objects.count(), CV.objects.count(), Interview.objects.count(), self.refresh().final_score)
        self.client.post(reverse("jobs:admin_job_delete", args=[self.job.pk]))
        self.client.post(reverse("interviews:admin_reevaluate", args=[self.pk]))
        self.assertEqual((Job.objects.count(), CV.objects.count(), Interview.objects.count(), self.refresh().final_score), before)


class CandidateIsolationTests(SecurityTestCase):
    """Bob is logged in and tries every address that belongs to Alice's interview."""

    def setUp(self):
        super().setUp()
        self.client.logout()
        self.client.login(username="bob", password=PASSWORD)

    def test_bob_cannot_open_or_change_anything_of_alices_interview(self):
        urls = [
            "interviews:prepare", "interviews:status", "interviews:retry", "interviews:chat", "interviews:chat_begin",
            "interviews:chat_answer", "interviews:chat_respond", "interviews:evaluation_status",
            "interviews:evaluation_retry", "reports:report",
        ]
        for name in urls:
            for response in self.both_methods(self.client, name, [self.pk]):
                self.assertIn(response.status_code, (404, 405), name)  # 405 = a GET on a POST-only page
        post = self.client.post(reverse("reports:dispute_create", args=[self.pk, self.qpk]), {"reason": REASON})
        self.assertEqual(post.status_code, 404)
        self.assertEqual(ScoreDispute.objects.count(), 0)

    def test_bob_cannot_start_an_interview_for_alices_application(self):
        before = Interview.objects.count()
        response = self.client.post(reverse("interviews:start", args=[self.application.pk]))
        self.assertEqual(response.status_code, 404)
        self.assertEqual(Interview.objects.count(), before)

    def test_bob_never_sees_alices_data_in_his_lists(self):
        self.file_as_alice()
        for name in ("reports:my_interviews", "reports:my_disputes", "jobs:my_applications"):
            page = self.client.get(reverse(name))
            self.assertEqual(len(page.context["page_obj"]), 0, name)

    def test_bob_cannot_download_alices_cv(self):
        self.assertEqual(self.client.get(reverse("cv_analysis:cv_download")).status_code, 404)  # he has none
        self.assertEqual(self.client.get(reverse("cv_analysis:admin_cv_download", args=[self.alice.pk])).status_code, 403)

    def file_as_alice(self):
        self.client.logout()
        self.client.login(username="alice", password=PASSWORD)
        self.file()
        self.client.logout()
        self.client.login(username="bob", password=PASSWORD)


class RequestSafetyTests(SecurityTestCase):
    def test_every_post_form_rejects_a_missing_csrf_token(self):
        strict = Client(enforce_csrf_checks=True)
        strict.login(username="alice", password=PASSWORD)
        for name, args in [
            ("reports:dispute_create", [self.pk, self.qpk]), ("cv_analysis:cv_delete", []),
            ("jobs:apply", [self.job.pk]), ("interviews:chat_answer", [self.pk]),
        ]:
            self.assertEqual(strict.post(reverse(name, args=args), {"reason": REASON, "answer": "x"}).status_code, 403, name)
        self.assertEqual(ScoreDispute.objects.count(), 0)
        self.assertTrue(CV.objects.filter(candidate=self.alice).exists())

    def test_the_login_form_is_csrf_protected(self):
        strict = Client(enforce_csrf_checks=True)
        response = strict.post(reverse("accounts:login"), {"username": "alice", "password": PASSWORD})
        self.assertEqual(response.status_code, 403)

    def test_pages_that_change_data_refuse_get(self):
        for name, args in [
            ("reports:dispute_create", [self.pk, self.qpk]), ("cv_analysis:cv_delete", []), ("jobs:apply", [self.job.pk]),
            ("interviews:chat_begin", [self.pk]), ("interviews:chat_answer", [self.pk]), ("interviews:chat_respond", [self.pk]),
            ("interviews:retry", [self.pk]), ("interviews:evaluation_retry", [self.pk]), ("interviews:start", [self.application.pk]),
        ]:
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 405, name)
        self.assertTrue(CV.objects.filter(candidate=self.alice).exists())
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)  # logging out needs a POST
        self.as_admin()
        self.assertEqual(self.client.get(reverse("interviews:admin_reevaluate", args=[self.pk])).status_code, 405)

    def test_registration_cannot_create_an_administrator(self):
        response = Client().post(reverse("accounts:register"), {
            "first_name": "Eve", "last_name": "Hacker", "username": "eve", "email": "eve@example.com",
            "password1": PASSWORD, "password2": PASSWORD,
            "role": "ADMIN", "is_staff": "on", "is_superuser": "on",
        })
        self.assertEqual(response.status_code, 302)
        eve = User.objects.get(username="eve")
        self.assertEqual(eve.role, User.Role.CANDIDATE)
        self.assertFalse(eve.is_staff or eve.is_superuser)


class ScoreTamperingTests(SecurityTestCase):
    def test_extra_fields_in_a_dispute_cannot_set_a_decision_or_score(self):
        self.client.post(self.dispute_url(), {
            "reason": REASON, "status": "ACCEPTED", "adjusted_score": "10", "admin_response": "ok", "original_score": "0",
        })
        dispute = ScoreDispute.objects.get()
        self.assertEqual(dispute.status, ScoreDispute.Status.OPEN)
        self.assertIsNone(dispute.adjusted_score)
        self.assertIsNone(self.evaluation().adjusted_score)
        self.assertEqual(dispute.original_score, self.evaluation().score)

    def test_a_candidate_cannot_decide_their_own_dispute(self):
        dispute = self.filed()
        response = self.decide(dispute, "accept", "10")
        self.assertEqual(response.status_code, 403)
        dispute.refresh_from_db()
        self.assertEqual(dispute.status, ScoreDispute.Status.OPEN)
        self.assertIsNone(self.evaluation().adjusted_score)

    def test_out_of_range_or_non_numeric_scores_are_refused_by_the_page_and_the_rules(self):
        dispute = self.filed()
        self.client.logout()
        self.as_admin()
        for bad in ("11", "-1", "nan", "inf", "abc"):
            self.decide(dispute, "accept", bad)
            dispute.refresh_from_db()
            self.assertEqual(dispute.status, ScoreDispute.Status.OPEN, bad)
            self.assertIsNone(self.evaluation().adjusted_score, bad)
        boss = User.objects.get(username="boss")
        for bad in (float("nan"), float("inf"), float("-inf"), 10.5, -0.1, None):
            with self.assertRaises(DisputeError):
                decide_dispute(dispute.pk, boss, True, bad, RESPONSE)
        dispute.refresh_from_db()
        self.assertEqual(dispute.status, ScoreDispute.Status.OPEN)

    def test_a_decided_dispute_cannot_be_decided_again_even_by_a_second_request(self):
        dispute = self.filed()
        ai_score = self.evaluation().score
        self.client.logout()
        self.as_admin()
        self.decide(dispute, "accept", "9")
        final_after_decision = self.refresh().final_score
        self.decide(dispute, "reject", "", "A different explanation that arrives too late.")
        self.decide(dispute, "accept", "1")
        dispute.refresh_from_db()
        self.assertEqual(dispute.status, ScoreDispute.Status.ACCEPTED)
        self.assertEqual(dispute.adjusted_score, 9.0)
        self.assertEqual(dispute.admin_response, RESPONSE)
        self.assertEqual(self.evaluation().effective_score, 9.0)
        self.assertEqual(self.evaluation().score, ai_score)  # the AI's original score is never overwritten
        self.assertEqual(self.refresh().final_score, final_after_decision)

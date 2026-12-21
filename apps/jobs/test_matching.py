from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User
from apps.cv_analysis.testing import RICH_LINES, PrivateFilesMixin, create_cv

from .matching import compute_match
from .models import Application, Job

PASSWORD = "Tr0ub4dor&3xyz"


def make_candidate(username="alice"):
    return User.objects.create_user(username=username, email=f"{username}@example.com", password=PASSWORD)


def make_admin():
    return User.objects.create_superuser("boss", "boss@example.com", PASSWORD)


def make_job(**kwargs):
    defaults = dict(title="ML Engineer", description="Build models.", required_skills=["Python", "SQL", "Kubernetes"],
                    education_requirement="BS in Computer Science", min_experience_years=1)
    defaults.update(kwargs)
    return Job.objects.create(**defaults)


class ComputeMatchTests(PrivateFilesMixin, TestCase):
    def test_match_against_a_real_cv(self):
        cv = create_cv(make_candidate(), RICH_LINES)
        match = compute_match(make_job(), cv)
        by_name = {s.name: s.status for s in match.skills}
        self.assertEqual(by_name, {"Python": "matched", "SQL": "listed", "Kubernetes": "missing"})
        self.assertEqual(match.score, 50)
        self.assertEqual(match.education["status"], "meets")
        self.assertEqual(match.experience["status"], "meets")

    def test_higher_requirements_are_reported_as_below(self):
        cv = create_cv(make_candidate(), RICH_LINES)
        match = compute_match(make_job(education_requirement="PhD", min_experience_years=5), cv)
        self.assertEqual(match.education["status"], "below")
        self.assertEqual(match.experience["status"], "below")


class CandidateMatchPageTests(PrivateFilesMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.user = make_candidate()
        self.job = make_job()
        self.client.login(username="alice", password=PASSWORD)
        self.url = reverse("jobs:job_detail", args=[self.job.pk])

    def test_no_cv_means_no_match_card_but_a_reminder(self):
        response = self.client.get(self.url)
        self.assertIsNone(response.context["match"])
        self.assertNotContains(response, "How your CV matches this job")

    def test_match_card_shows_matching_listed_and_missing_skills(self):
        create_cv(self.user, RICH_LINES)
        response = self.client.get(self.url)
        self.assertContains(response, "How your CV matches this job")
        self.assertEqual(response.context["match"].score, 50)
        self.assertContains(response, '<span class="badge rounded-pill chip-matched">Python</span>', html=False)
        self.assertContains(response, '<span class="badge rounded-pill chip-listed">SQL</span>', html=False)
        self.assertContains(response, '<span class="badge rounded-pill chip-missing">Kubernetes</span>', html=False)

    def test_old_cv_is_analysed_when_the_job_page_opens(self):
        cv = create_cv(self.user, RICH_LINES, analyze=False)
        response = self.client.get(self.url)
        cv.refresh_from_db()
        self.assertIsNotNone(cv.analyzed_at)
        self.assertEqual(response.context["match"].education["status"], "meets")


class AdminMatchPageTests(PrivateFilesMixin, TestCase):
    def setUp(self):
        super().setUp()
        make_admin()
        self.job = make_job()
        self.alice, self.bob, self.carol = make_candidate("alice"), make_candidate("bob"), make_candidate("carol")
        create_cv(self.alice, RICH_LINES)
        create_cv(self.bob, ["Bob", "Skills: Kubernetes", "Experience", "Ran Kubernetes for a bank 2020 - 2022."])
        for user in (self.alice, self.bob, self.carol):
            Application.objects.create(candidate=user, job=self.job)
        self.client.login(username="boss", password=PASSWORD)

    def test_applicants_are_sorted_by_match_and_carol_has_no_cv(self):
        response = self.client.get(reverse("jobs:admin_job_detail", args=[self.job.pk]))
        scores = [(a.candidate.username, a.match_score) for a in response.context["applications"]]
        self.assertEqual(scores, [("alice", 50), ("bob", 33), ("carol", None)])
        self.assertContains(response, "No CV")

    def test_application_detail_shows_full_match(self):
        application = Application.objects.get(candidate=self.alice)
        response = self.client.get(reverse("jobs:admin_application_detail", args=[application.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "CV match for this job")
        self.assertContains(response, reverse("cv_analysis:admin_cv_download", args=[self.alice.pk]))
        self.assertContains(response, "Python")

    def test_application_detail_without_cv_explains(self):
        application = Application.objects.get(candidate=self.carol)
        response = self.client.get(reverse("jobs:admin_application_detail", args=[application.pk]))
        self.assertContains(response, "has not uploaded a CV")

    def test_application_detail_is_admin_only(self):
        application = Application.objects.get(candidate=self.alice)
        url = reverse("jobs:admin_application_detail", args=[application.pk])
        self.client.login(username="alice", password=PASSWORD)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_missing_application_gives_404(self):
        self.assertEqual(self.client.get(reverse("jobs:admin_application_detail", args=[9999])).status_code, 404)

    def test_admin_lists_link_to_the_detail_page(self):
        application = Application.objects.get(candidate=self.alice)
        url = reverse("jobs:admin_application_detail", args=[application.pk])
        self.assertContains(self.client.get(reverse("jobs:admin_applications")), url)

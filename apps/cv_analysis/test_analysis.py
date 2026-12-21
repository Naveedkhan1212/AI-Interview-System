from io import StringIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from services.test_helpers import make_pdf

from .analysis import analyze_cv, ensure_analyzed
from .models import CV, CVSkill
from .testing import RICH_LINES, PrivateFilesMixin, create_cv

PASSWORD = "Tr0ub4dor&3xyz"


def make_candidate(username="alice"):
    return User.objects.create_user(username=username, email=f"{username}@example.com", password=PASSWORD)


class AnalysisStorageTests(PrivateFilesMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.user = make_candidate()

    def test_analysis_saves_skills_education_and_experience(self):
        cv = create_cv(self.user, RICH_LINES)
        cv.refresh_from_db()
        skills = {s.name: s for s in cv.skills.all()}
        self.assertEqual(skills["Python"].level, "demonstrated")
        self.assertEqual(skills["SQL"].level, "listed")
        self.assertIn("Machine Learning", skills)
        self.assertEqual(cv.education_level, "BACHELOR")
        self.assertEqual(cv.education_label, "Bachelor's degree")
        self.assertEqual(cv.experience_years, 2.0)
        self.assertEqual(cv.experience_source, "estimated")
        self.assertIsNotNone(cv.analyzed_at)

    def test_reanalysing_replaces_old_skills_without_duplicates(self):
        cv = create_cv(self.user, RICH_LINES)
        count = cv.skills.count()
        analyze_cv(cv)
        analyze_cv(cv)
        self.assertEqual(cv.skills.count(), count)

    def test_one_skill_per_cv_is_enforced_by_the_database(self):
        from django.db import IntegrityError, transaction
        cv = create_cv(self.user, RICH_LINES)
        with self.assertRaises(IntegrityError), transaction.atomic():
            CVSkill.objects.create(cv=cv, name="Python", category="x", level="listed")

    def test_deleting_the_cv_deletes_its_skills(self):
        cv = create_cv(self.user, RICH_LINES)
        cv.delete()
        self.assertEqual(CVSkill.objects.count(), 0)

    def test_ensure_analyzed_handles_cvs_from_before_phase_7(self):
        cv = create_cv(self.user, RICH_LINES, analyze=False)
        self.assertIsNone(cv.analyzed_at)
        ensure_analyzed(cv)
        self.assertIsNotNone(cv.analyzed_at)
        self.assertTrue(cv.skills.exists())

    def test_management_command_reanalyses_everything(self):
        create_cv(self.user, RICH_LINES)
        CVSkill.objects.all().delete()
        out = StringIO()
        call_command("analyze_cvs", stdout=out)
        self.assertIn("Analysed 1 CV(s)", out.getvalue())
        self.assertTrue(CVSkill.objects.exists())


class AnalysisPageTests(PrivateFilesMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.user = make_candidate()
        self.client.login(username="alice", password=PASSWORD)
        self.url = reverse("cv_analysis:cv_manage")

    def test_upload_runs_the_analysis(self):
        pdf = SimpleUploadedFile("cv.pdf", make_pdf(RICH_LINES), content_type="application/pdf")
        self.client.post(self.url, {"file": pdf})
        cv = CV.objects.get(candidate=self.user)
        self.assertIsNotNone(cv.analyzed_at)
        self.assertTrue(cv.skills.filter(name="Python").exists())

    def test_reupload_replaces_the_skills(self):
        self.client.post(self.url, {"file": SimpleUploadedFile("a.pdf", make_pdf(RICH_LINES))})
        other = ["Another CV", "Skills: Rust, Kubernetes, Terraform and Ansible", "Experience", "Ran Kubernetes clusters for a bank 2020 - 2022."]
        self.client.post(self.url, {"file": SimpleUploadedFile("b.pdf", make_pdf(other))})
        names = set(CV.objects.get().skills.values_list("name", flat=True))
        self.assertIn("Kubernetes", names)
        self.assertNotIn("Python", names)

    def test_page_shows_found_skills_education_and_experience(self):
        create_cv(self.user, RICH_LINES)
        response = self.client.get(self.url)
        self.assertContains(response, "chip-strong")
        self.assertContains(response, "Bachelor&#x27;s degree")
        self.assertContains(response, "about 2.0 years")
        self.assertEqual(list(response.context["skill_groups"]).count("Programming Languages"), 1)

    def test_page_analyses_an_old_cv_on_first_visit(self):
        cv = create_cv(self.user, RICH_LINES, analyze=False)
        self.client.get(self.url)
        cv.refresh_from_db()
        self.assertIsNotNone(cv.analyzed_at)

    def test_cv_without_known_skills_shows_a_friendly_message(self):
        create_cv(self.user, ["Naveed Khan", "I enjoy gardening and reading novels in the evening.", "Experience", "Managed a small flower shop for several seasons."])
        self.assertContains(self.client.get(self.url), "No known technical skills were detected")

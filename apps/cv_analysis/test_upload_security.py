"""Phase 13: extra checks for CV upload validation and for the CV analysis."""
import threading

from django.db import connection
from django.test import TransactionTestCase
from django.urls import reverse

from services.test_helpers import SAMPLE_LINES, make_pdf

from .analysis import analyze_cv
from .models import CV, CVSkill
from .test_analysis import make_candidate
from .testing import RICH_LINES, PrivateFilesMixin, create_cv
from .tests import PASSWORD, upload

from django.test import TestCase


class UploadValidationTests(PrivateFilesMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.alice = make_candidate("alice")
        self.client.login(username="alice", password=PASSWORD)
        self.url = reverse("cv_analysis:cv_manage")

    def post(self, **kwargs):
        return self.client.post(self.url, {"file": upload(**kwargs)})

    def test_a_real_pdf_is_accepted_whatever_content_type_the_browser_reports(self):
        # The content-type header is chosen by the sender, so it is not trusted either way.
        for content_type in ("application/pdf", "application/x-pdf", "application/octet-stream", "text/plain", "application/x-download"):
            CV.objects.all().delete()
            response = self.post(content_type=content_type)
            self.assertRedirects(response, self.url)
            self.assertEqual(CV.objects.count(), 1, content_type)

    def test_files_that_are_not_pdfs_are_refused_whatever_content_type_they_claim(self):
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 400
        html = b"<html><body><script>alert(1)</script></body></html>" * 10
        zipped = b"PK\x03\x04" + b"\x00" * 400
        for data in (png, html, zipped):
            for content_type in ("application/pdf", "image/png", "text/html"):
                response = self.post(data=data, content_type=content_type)
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "not a valid PDF")
        self.assertFalse(CV.objects.exists())
        self.assertEqual(self.stored_files(), [])

    def test_a_script_renamed_to_pdf_is_refused_even_with_a_pdf_content_type(self):
        fake = b"<script>alert(1)</script>" * 40
        response = self.post(name="cv.pdf", data=fake)
        self.assertContains(response, "not a valid PDF")
        self.assertFalse(CV.objects.exists())

    def test_the_stored_file_name_is_random_and_ignores_the_uploaded_name(self):
        self.post(name="../../etc/passwd.pdf")
        stored = self.stored_files()
        self.assertEqual(len(stored), 1)
        self.assertNotIn("passwd", stored[0])
        self.assertTrue(stored[0].endswith(".pdf"))
        self.assertNotIn("/", CV.objects.get().original_filename)

    def test_an_empty_file_is_refused(self):
        response = self.post(data=b"")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CV.objects.exists())


class AnalysisIntegrityTests(PrivateFilesMixin, TestCase):
    def test_analysing_the_same_cv_many_times_never_duplicates_skills(self):
        cv = create_cv(make_candidate("alice"), SAMPLE_LINES)
        first = sorted(cv.skills.values_list("name", flat=True))
        for _ in range(3):
            analyze_cv(cv)
        self.assertEqual(sorted(cv.skills.values_list("name", flat=True)), first)
        self.assertEqual(len(first), len(set(first)))

    def test_two_stale_copies_of_one_cv_can_both_be_analysed(self):
        cv = create_cv(make_candidate("alice"), SAMPLE_LINES, analyze=False)
        copy_one, copy_two = CV.objects.get(pk=cv.pk), CV.objects.get(pk=cv.pk)
        analyze_cv(copy_one)
        analyze_cv(copy_two)  # used to be able to raise IntegrityError: unique_skill_per_cv
        names = list(CVSkill.objects.filter(cv=cv).values_list("name", flat=True))
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(names)

    def test_analysing_a_cv_that_was_deleted_meanwhile_does_nothing(self):
        cv = create_cv(make_candidate("alice"), SAMPLE_LINES, analyze=False)
        stale = CV.objects.get(pk=cv.pk)
        cv.delete()
        analyze_cv(stale)  # must not raise
        self.assertFalse(CVSkill.objects.exists())


class AnalysisConcurrencyTests(PrivateFilesMixin, TransactionTestCase):
    """Real parallel requests (separate database connections), as when a job page and the CV page open together."""

    def test_parallel_analyses_of_one_cv_never_raise_and_never_duplicate(self):
        cv = create_cv(make_candidate("alice"), RICH_LINES, analyze=False)
        errors, barrier = [], threading.Barrier(4)

        def worker():
            try:
                stale = CV.objects.get(pk=cv.pk)
                barrier.wait(timeout=20)
                analyze_cv(stale)
            except Exception as error:  # noqa: BLE001 - every failure must be reported
                errors.append(repr(error))
            finally:
                connection.close()

        threads = [threading.Thread(target=worker) for _ in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=60)
        self.assertEqual(errors, [])
        names = list(CVSkill.objects.filter(cv=cv).values_list("name", flat=True))
        self.assertTrue(names)
        self.assertEqual(len(names), len(set(names)))

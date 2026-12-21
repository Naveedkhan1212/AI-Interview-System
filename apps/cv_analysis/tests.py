from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import User
from apps.jobs.models import Application, Job
from services.cv_parser import CVParseError, MAX_TEXT_CHARS, clean_text, extract_pdf_text
from services.test_helpers import SAMPLE_LINES, make_encrypted_pdf, make_pdf

from .models import CV
from .testing import PrivateFilesMixin

PASSWORD = "Tr0ub4dor&3xyz"


def make_candidate(username="alice"):
    return User.objects.create_user(username=username, email=f"{username}@example.com", password=PASSWORD)


def make_admin():
    return User.objects.create_superuser("boss", "boss@example.com", PASSWORD)


def upload(name="my cv.pdf", data=None, content_type="application/pdf"):
    return SimpleUploadedFile(name, data if data is not None else make_pdf(SAMPLE_LINES), content_type=content_type)


class ParserTests(SimpleTestCase):
    def test_extracts_text_and_pages(self):
        result = extract_pdf_text(make_pdf(SAMPLE_LINES, pages=2))
        self.assertEqual(result.page_count, 2)
        self.assertIn("Skills: Python, Pandas, SQL", result.text)

    def test_rejects_non_pdf_bytes(self):
        with self.assertRaises(CVParseError):
            extract_pdf_text(b"just some text pretending to be a pdf " * 10)

    def test_rejects_damaged_pdf(self):
        with self.assertRaises(CVParseError):
            extract_pdf_text(b"%PDF-1.4 this is not really a pdf")

    def test_rejects_pdf_without_text(self):
        with self.assertRaisesMessage(CVParseError, "scanned"):
            extract_pdf_text(make_pdf(None))

    def test_rejects_password_protected_pdf(self):
        with self.assertRaisesMessage(CVParseError, "password"):
            extract_pdf_text(make_encrypted_pdf())

    def test_rejects_too_many_pages(self):
        with self.assertRaises(CVParseError):
            extract_pdf_text(make_pdf(SAMPLE_LINES, pages=4), max_pages=3)

    def test_clean_text_tidies_whitespace_and_null_bytes(self):
        self.assertEqual(clean_text("a\x00b  \t c\n\n\n\n\nd "), "ab c\n\nd")

    def test_long_text_is_capped(self):
        many_lines = [f"Line number {i} of a very long curriculum vitae" for i in range(40)]
        result = extract_pdf_text(make_pdf(many_lines), min_chars=10)
        self.assertLessEqual(len(result.text), MAX_TEXT_CHARS)


class UploadTests(PrivateFilesMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.user = make_candidate()
        self.client.login(username="alice", password=PASSWORD)
        self.url = reverse("cv_analysis:cv_manage")

    def test_valid_upload_saves_cv_with_text_and_random_name(self):
        response = self.client.post(self.url, {"file": upload("My Resume.pdf")})
        self.assertRedirects(response, self.url)
        cv = CV.objects.get(candidate=self.user)
        self.assertEqual(cv.original_filename, "My_Resume.pdf")
        self.assertEqual(cv.page_count, 1)
        self.assertIn("Python", cv.extracted_text)
        stored = self.stored_files()
        self.assertEqual(len(stored), 1)
        self.assertNotIn("Resume", stored[0])  # random name, not the typed one
        self.assertTrue(stored[0].endswith(".pdf"))

    def test_path_in_filename_is_neutralised(self):
        self.client.post(self.url, {"file": upload("../../etc/evil.pdf")})
        cv = CV.objects.get(candidate=self.user)
        self.assertNotIn("/", cv.original_filename)
        self.assertNotIn("..", cv.original_filename)
        self.assertEqual(len(self.stored_files()), 1)

    def test_fake_pdf_is_rejected(self):
        fake = upload("cv.pdf", data=b"This is only text, not a PDF. " * 20, content_type="application/pdf")
        response = self.client.post(self.url, {"file": fake})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CV.objects.exists())
        self.assertEqual(self.stored_files(), [])

    def test_wrong_extension_is_rejected_even_if_content_is_pdf(self):
        response = self.client.post(self.url, {"file": upload("cv.txt")})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CV.objects.exists())

    @override_settings(CV_MAX_UPLOAD_MB=0.0001)
    def test_too_large_file_is_rejected(self):
        response = self.client.post(self.url, {"file": upload()})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CV.objects.exists())

    def test_scanned_pdf_is_rejected_with_clear_message(self):
        response = self.client.post(self.url, {"file": upload(data=make_pdf(None))})
        self.assertContains(response, "No readable text")
        self.assertFalse(CV.objects.exists())

    def test_password_protected_pdf_is_rejected(self):
        response = self.client.post(self.url, {"file": upload(data=make_encrypted_pdf())})
        self.assertContains(response, "password protected")
        self.assertFalse(CV.objects.exists())

    def test_no_file_selected_shows_error(self):
        response = self.client.post(self.url, {})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CV.objects.exists())

    def test_reupload_replaces_cv_and_removes_old_file(self):
        self.client.post(self.url, {"file": upload("first.pdf")})
        old_files = self.stored_files()
        new_lines = ["Replacement CV", "Skills: Go, Rust, Kubernetes and Linux administration experience", "Experience: ten years building backend systems for banks."]
        self.client.post(self.url, {"file": upload("second.pdf", make_pdf(new_lines))})
        self.assertEqual(CV.objects.count(), 1)
        self.assertIn("Kubernetes", CV.objects.get().extracted_text)
        new_files = self.stored_files()
        self.assertEqual(len(new_files), 1)
        self.assertNotEqual(new_files, old_files)

    def test_failed_reupload_keeps_old_cv(self):
        self.client.post(self.url, {"file": upload("first.pdf")})
        before = self.stored_files()
        self.client.post(self.url, {"file": upload("bad.pdf", data=b"nope")})
        self.assertEqual(self.stored_files(), before)
        self.assertEqual(CV.objects.get().original_filename, "first.pdf")

    def test_delete_removes_row_and_file(self):
        self.client.post(self.url, {"file": upload()})
        self.assertEqual(self.client.get(reverse("cv_analysis:cv_delete")).status_code, 405)
        self.client.post(reverse("cv_analysis:cv_delete"))
        self.assertFalse(CV.objects.exists())
        self.assertEqual(self.stored_files(), [])

    def test_deleting_the_user_removes_the_file(self):
        self.client.post(self.url, {"file": upload()})
        self.user.delete()
        self.assertFalse(CV.objects.exists())
        self.assertEqual(self.stored_files(), [])

    def test_page_shows_extracted_text_preview(self):
        self.client.post(self.url, {"file": upload()})
        self.assertContains(self.client.get(self.url), "Skills: Python, Pandas, SQL")


class AccessTests(PrivateFilesMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.alice = make_candidate("alice")
        self.bob = make_candidate("bob")
        self.client.login(username="alice", password=PASSWORD)
        self.client.post(reverse("cv_analysis:cv_manage"), {"file": upload()})
        self.client.logout()

    def test_owner_can_download_own_pdf(self):
        self.client.login(username="alice", password=PASSWORD)
        response = self.client.get(reverse("cv_analysis:cv_download"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertEqual(response["Cache-Control"], "private, no-store")
        # Reading the stream makes Django's test client close the file safely (like a real server).
        # Calling response.close() by hand would also close the test's database connection.
        body = b"".join(response.streaming_content)
        self.assertTrue(body.startswith(b"%PDF-"))

    def test_candidate_without_cv_gets_404(self):
        self.client.login(username="bob", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("cv_analysis:cv_download")).status_code, 404)

    def test_candidate_cannot_open_another_candidates_cv(self):
        self.client.login(username="bob", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("cv_analysis:admin_cv_download", args=[self.alice.pk])).status_code, 403)

    def test_admin_can_open_candidate_cv(self):
        make_admin()
        self.client.login(username="boss", password=PASSWORD)
        response = self.client.get(reverse("cv_analysis:admin_cv_download", args=[self.alice.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(b"".join(response.streaming_content).startswith(b"%PDF-"))  # reading closes the file safely
        self.assertEqual(self.client.get(reverse("cv_analysis:admin_cv_download", args=[self.bob.pk])).status_code, 404)

    def test_admin_cannot_use_candidate_upload_page(self):
        make_admin()
        self.client.login(username="boss", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("cv_analysis:cv_manage")).status_code, 403)

    def test_anonymous_is_redirected_to_login(self):
        for name in ("cv_manage", "cv_download"):
            response = self.client.get(reverse(f"cv_analysis:{name}"))
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse("accounts:login"), response["Location"])

    def test_pdf_is_not_reachable_through_a_public_media_address(self):
        cv = CV.objects.get(candidate=self.alice)
        for prefix in ("/media/", "/private_media/", "/static/"):
            self.assertEqual(self.client.get(prefix + cv.file.name).status_code, 404)

    def test_file_has_no_public_url(self):
        with self.assertRaises(ValueError):
            CV.objects.get(candidate=self.alice).file.url


class IntegrationTests(PrivateFilesMixin, TestCase):
    def test_dashboard_and_lists_reflect_cv_state(self):
        alice = make_candidate()
        make_admin()
        self.client.login(username="alice", password=PASSWORD)
        self.assertIsNone(self.client.get(reverse("accounts:candidate_home")).context["cv"])
        self.client.post(reverse("cv_analysis:cv_manage"), {"file": upload()})
        self.assertEqual(self.client.get(reverse("accounts:candidate_home")).context["cv"].candidate, alice)
        self.client.logout()
        self.client.login(username="boss", password=PASSWORD)
        response = self.client.get(reverse("accounts:candidate_list"))
        self.assertContains(response, reverse("cv_analysis:admin_cv_download", args=[alice.pk]))

    def test_job_page_reminds_applicant_to_upload_cv(self):
        alice = make_candidate()
        job = Job.objects.create(title="Dev", description="x", required_skills=["Python"])
        Application.objects.create(candidate=alice, job=job)
        self.client.login(username="alice", password=PASSWORD)
        url = reverse("jobs:job_detail", args=[job.pk])
        self.assertContains(self.client.get(url), reverse("cv_analysis:cv_manage"))
        self.client.post(reverse("cv_analysis:cv_manage"), {"file": upload()})
        self.assertNotContains(self.client.get(url), "Upload your CV to get questions")

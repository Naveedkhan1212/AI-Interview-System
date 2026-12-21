from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import User

from .forms import JobForm
from .models import Application, Job
from .skills import parse_skills

PASSWORD = "Tr0ub4dor&3xyz"


def make_candidate(username="alice"):
    return User.objects.create_user(username=username, email=f"{username}@example.com", password=PASSWORD)


def make_admin(username="boss"):
    return User.objects.create_superuser(username, f"{username}@example.com", PASSWORD)


def make_job(title="ML Engineer", **kwargs):
    defaults = dict(description="Build models.", required_skills=["Python", "SQL"], min_experience_years=1)
    defaults.update(kwargs)
    return Job.objects.create(title=title, **defaults)


def job_form_data(**overrides):
    data = {
        "title": "Data Analyst", "description": "Analyse data.", "required_skills_text": "Python, SQL",
        "education_requirement": "BS in CS", "min_experience_years": "2", "difficulty": "MEDIUM", "is_active": "on",
    }
    data.update(overrides)
    return data


class SkillParsingTests(TestCase):
    def test_splits_cleans_and_removes_duplicates(self):
        self.assertEqual(parse_skills("Python, SQL; machine   learning\npython"), ["Python", "SQL", "machine learning"])

    def test_handles_arabic_comma_and_empty_text(self):
        self.assertEqual(parse_skills("بايثون، SQL"), ["بايثون", "SQL"])
        self.assertEqual(parse_skills(""), [])
        self.assertEqual(parse_skills(None), [])


class JobFormTests(TestCase):
    def test_valid_form_stores_skills_as_list(self):
        form = JobForm(job_form_data())
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().required_skills, ["Python", "SQL"])

    def test_requires_at_least_one_skill(self):
        self.assertFalse(JobForm(job_form_data(required_skills_text=" , ; ")).is_valid())

    def test_rejects_too_many_or_too_long_skills(self):
        many = ", ".join(f"skill{i}" for i in range(31))
        self.assertFalse(JobForm(job_form_data(required_skills_text=many)).is_valid())
        self.assertFalse(JobForm(job_form_data(required_skills_text="x" * 51)).is_valid())

    def test_edit_form_prefills_skills(self):
        job = make_job(required_skills=["Python", "Pandas"])
        self.assertEqual(JobForm(instance=job).fields["required_skills_text"].initial, "Python, Pandas")

    def test_experience_limit(self):
        self.assertFalse(JobForm(job_form_data(min_experience_years="99")).is_valid())


class AdminJobTests(TestCase):
    def setUp(self):
        self.admin = make_admin()
        self.client.login(username="boss", password=PASSWORD)

    def test_create_job_sets_creator_and_skills(self):
        response = self.client.post(reverse("jobs:admin_job_create"), job_form_data())
        job = Job.objects.get(title="Data Analyst")
        self.assertRedirects(response, reverse("jobs:admin_job_detail", args=[job.pk]))
        self.assertEqual(job.created_by, self.admin)
        self.assertEqual(job.required_skills, ["Python", "SQL"])
        self.assertTrue(job.is_active)

    def test_invalid_create_shows_errors_and_saves_nothing(self):
        response = self.client.post(reverse("jobs:admin_job_create"), job_form_data(title="", required_skills_text=""))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Job.objects.count(), 0)

    def test_edit_updates_job_and_keeps_creator(self):
        job = make_job(created_by=self.admin)
        other = make_admin("boss2")
        self.client.login(username="boss2", password=PASSWORD)
        self.client.post(reverse("jobs:admin_job_edit", args=[job.pk]), job_form_data(title="Renamed", required_skills_text="Go"))
        job.refresh_from_db()
        self.assertEqual(job.title, "Renamed")
        self.assertEqual(job.required_skills, ["Go"])
        self.assertEqual(job.created_by, self.admin)
        self.assertNotEqual(job.created_by, other)

    def test_untick_active_closes_job(self):
        job = make_job()
        data = job_form_data()
        del data["is_active"]
        self.client.post(reverse("jobs:admin_job_edit", args=[job.pk]), data)
        job.refresh_from_db()
        self.assertFalse(job.is_active)

    def test_delete_needs_post_and_cascades(self):
        job = make_job()
        Application.objects.create(candidate=make_candidate(), job=job)
        url = reverse("jobs:admin_job_delete", args=[job.pk])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["application_count"], 1)
        self.assertTrue(Job.objects.filter(pk=job.pk).exists())
        self.client.post(url)
        self.assertFalse(Job.objects.filter(pk=job.pk).exists())
        self.assertEqual(Application.objects.count(), 0)

    def test_list_shows_applicant_counts_search_and_status_filter(self):
        a, b = make_job("Alpha Dev"), make_job("Beta Dev", is_active=False)
        Application.objects.create(candidate=make_candidate("c1"), job=a)
        Application.objects.create(candidate=make_candidate("c2"), job=a)
        response = self.client.get(reverse("jobs:admin_job_list"))
        counts = {j.title: j.applicant_count for j in response.context["page_obj"]}
        self.assertEqual(counts, {"Alpha Dev": 2, "Beta Dev": 0})
        self.assertEqual(len(self.client.get(reverse("jobs:admin_job_list"), {"q": "alpha"}).context["page_obj"]), 1)
        closed = self.client.get(reverse("jobs:admin_job_list"), {"status": "closed"}).context["page_obj"]
        self.assertEqual([j.title for j in closed], ["Beta Dev"])
        self.assertEqual(b.is_active, False)

    def test_job_detail_lists_applicants(self):
        job = make_job()
        Application.objects.create(candidate=make_candidate("zed"), job=job)
        response = self.client.get(reverse("jobs:admin_job_detail", args=[job.pk]))
        self.assertContains(response, "zed@example.com")

    def test_applications_page_searches_candidates_and_jobs(self):
        job = make_job("Quantum Dev")
        Application.objects.create(candidate=make_candidate("neo"), job=job)
        Application.objects.create(candidate=make_candidate("trinity"), job=make_job("Other"))
        response = self.client.get(reverse("jobs:admin_applications"), {"q": "quantum"})
        self.assertContains(response, "neo@example.com")
        self.assertNotContains(response, "trinity@example.com")

    def test_pagination(self):
        for i in range(12):
            make_job(f"Job {i}")
        self.assertEqual(len(self.client.get(reverse("jobs:admin_job_list")).context["page_obj"]), 10)
        self.assertEqual(len(self.client.get(reverse("jobs:admin_job_list"), {"page": 2}).context["page_obj"]), 2)


class CandidateJobTests(TestCase):
    def setUp(self):
        self.user = make_candidate()
        self.client.login(username="alice", password=PASSWORD)

    def test_list_shows_only_open_jobs_and_search(self):
        make_job("Open Role")
        make_job("Closed Role", is_active=False)
        response = self.client.get(reverse("jobs:job_list"))
        self.assertContains(response, "Open Role")
        self.assertNotContains(response, "Closed Role")
        self.assertNotContains(self.client.get(reverse("jobs:job_list"), {"q": "zzz"}), "Open Role")

    def test_apply_creates_one_application(self):
        job = make_job()
        self.client.post(reverse("jobs:apply", args=[job.pk]))
        self.client.post(reverse("jobs:apply", args=[job.pk]))  # second click
        self.assertEqual(Application.objects.filter(candidate=self.user, job=job).count(), 1)

    def test_apply_requires_post(self):
        job = make_job()
        self.assertEqual(self.client.get(reverse("jobs:apply", args=[job.pk])).status_code, 405)

    def test_cannot_apply_to_closed_job(self):
        job = make_job(is_active=False)
        self.client.post(reverse("jobs:apply", args=[job.pk]))
        self.assertEqual(Application.objects.count(), 0)

    def test_closed_job_hidden_unless_already_applied(self):
        job = make_job(is_active=False)
        self.assertEqual(self.client.get(reverse("jobs:job_detail", args=[job.pk])).status_code, 404)
        Application.objects.create(candidate=self.user, job=job)
        self.assertEqual(self.client.get(reverse("jobs:job_detail", args=[job.pk])).status_code, 200)

    def test_detail_shows_apply_button_then_applied_message(self):
        job = make_job()
        self.assertContains(self.client.get(reverse("jobs:job_detail", args=[job.pk])), reverse("jobs:apply", args=[job.pk]))
        Application.objects.create(candidate=self.user, job=job)
        response = self.client.get(reverse("jobs:job_detail", args=[job.pk]))
        self.assertNotContains(response, reverse("jobs:apply", args=[job.pk]))

    def test_my_applications_shows_only_own(self):
        mine, theirs = make_job("Mine"), make_job("Theirs")
        Application.objects.create(candidate=self.user, job=mine)
        Application.objects.create(candidate=make_candidate("bob"), job=theirs)
        response = self.client.get(reverse("jobs:my_applications"))
        self.assertContains(response, "Mine")
        self.assertNotContains(response, "Theirs")

    def test_database_blocks_duplicate_application(self):
        job = make_job()
        Application.objects.create(candidate=self.user, job=job)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Application.objects.create(candidate=self.user, job=job)


class AccessControlTests(TestCase):
    def test_candidate_cannot_use_admin_job_pages(self):
        job = make_job()
        make_candidate()
        self.client.login(username="alice", password=PASSWORD)
        for name, args in (("admin_job_list", []), ("admin_job_create", []), ("admin_applications", []),
                           ("admin_job_detail", [job.pk]), ("admin_job_edit", [job.pk]), ("admin_job_delete", [job.pk])):
            self.assertEqual(self.client.get(reverse(f"jobs:{name}", args=args)).status_code, 403, name)
        self.assertEqual(self.client.post(reverse("jobs:admin_job_delete", args=[job.pk])).status_code, 403)
        self.assertTrue(Job.objects.filter(pk=job.pk).exists())

    def test_admin_cannot_use_candidate_job_pages(self):
        job = make_job()
        make_admin()
        self.client.login(username="boss", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("jobs:job_list")).status_code, 403)
        self.assertEqual(self.client.post(reverse("jobs:apply", args=[job.pk])).status_code, 403)

    def test_anonymous_is_sent_to_login(self):
        for url in (reverse("jobs:job_list"), reverse("jobs:admin_job_list")):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse("accounts:login"), response["Location"])


class DashboardNumbersTests(TestCase):
    def test_admin_dashboard_counts_jobs_and_applications(self):
        make_admin()
        open_job = make_job()
        make_job("Closed", is_active=False)
        Application.objects.create(candidate=make_candidate(), job=open_job)
        self.client.login(username="boss", password=PASSWORD)
        response = self.client.get(reverse("accounts:admin_home"))
        self.assertEqual(response.context["active_jobs"], 1)
        self.assertEqual(response.context["total_applications"], 1)

    def test_candidate_dashboard_counts(self):
        user = make_candidate()
        job = make_job()
        make_job("Closed", is_active=False)
        Application.objects.create(candidate=user, job=job)
        self.client.login(username="alice", password=PASSWORD)
        response = self.client.get(reverse("accounts:candidate_home"))
        self.assertEqual(response.context["available_jobs"], 1)
        self.assertEqual(response.context["my_application_count"], 1)

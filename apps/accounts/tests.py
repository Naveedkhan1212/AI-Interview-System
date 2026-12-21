from django.test import TestCase
from django.urls import reverse

from .models import CandidateProfile, User

PASSWORD = "Tr0ub4dor&3xyz"


def make_candidate(username="alice", email="alice@example.com"):
    return User.objects.create_user(username=username, email=email, password=PASSWORD)


def make_admin(username="boss", email="boss@example.com"):
    return User.objects.create_superuser(username=username, email=email, password=PASSWORD)


def registration_data(**overrides):
    data = {
        "first_name": "Ada", "last_name": "Lovelace", "username": "ada",
        "email": "ada@example.com", "password1": PASSWORD, "password2": PASSWORD,
    }
    data.update(overrides)
    return data


class RegistrationTests(TestCase):
    def test_registration_creates_candidate_with_profile_and_logs_in(self):
        response = self.client.post(reverse("accounts:register"), registration_data())
        self.assertRedirects(response, reverse("accounts:dashboard"), fetch_redirect_response=False)
        user = User.objects.get(username="ada")
        self.assertEqual(user.role, User.Role.CANDIDATE)
        self.assertTrue(CandidateProfile.objects.filter(user=user).exists())
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_cannot_choose_admin_role_through_form(self):
        self.client.post(reverse("accounts:register"), registration_data(role="ADMIN", is_staff="on", is_superuser="on"))
        user = User.objects.get(username="ada")
        self.assertEqual(user.role, User.Role.CANDIDATE)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_duplicate_email_is_rejected_case_insensitively(self):
        make_candidate(email="ada@example.com", username="other")
        response = self.client.post(reverse("accounts:register"), registration_data(email="ADA@Example.com"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="ada").exists())

    def test_weak_password_is_rejected(self):
        response = self.client.post(reverse("accounts:register"), registration_data(password1="12345678", password2="12345678"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(User.objects.filter(username="ada").exists())

    def test_password_is_hashed(self):
        self.client.post(reverse("accounts:register"), registration_data())
        user = User.objects.get(username="ada")
        self.assertNotEqual(user.password, PASSWORD)
        self.assertTrue(user.password.startswith("pbkdf2_"))

    def test_unicode_username_and_name_are_accepted(self):
        response = self.client.post(
            reverse("accounts:register"),
            registration_data(username="نوید", first_name="نوید", last_name="خان", email="naveed@example.com"),
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(User.objects.filter(username="نوید").exists())


class LoginLogoutTests(TestCase):
    def test_login_with_username_goes_to_candidate_home(self):
        make_candidate()
        response = self.client.post(reverse("accounts:login"), {"username": "alice", "password": PASSWORD}, follow=True)
        self.assertEqual(response.redirect_chain[-1][0], reverse("accounts:candidate_home"))

    def test_login_with_email_works(self):
        make_candidate()
        ok = self.client.login(username="ALICE@example.com", password=PASSWORD)
        self.assertTrue(ok)

    def test_admin_login_goes_to_admin_home(self):
        make_admin()
        response = self.client.post(reverse("accounts:login"), {"username": "boss", "password": PASSWORD}, follow=True)
        self.assertEqual(response.redirect_chain[-1][0], reverse("accounts:admin_home"))

    def test_wrong_password_fails(self):
        make_candidate()
        response = self.client.post(reverse("accounts:login"), {"username": "alice", "password": "wrong-pass"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_unsafe_next_url_is_ignored(self):
        make_candidate()
        response = self.client.post(
            reverse("accounts:login") + "?next=//evil.example.com",
            {"username": "alice", "password": PASSWORD, "next": "//evil.example.com"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertNotIn("evil.example.com", response["Location"])

    def test_logout_requires_post_and_ends_session(self):
        make_candidate()
        self.client.login(username="alice", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.client.post(reverse("accounts:logout"))
        self.assertNotIn("_auth_user_id", self.client.session)


class RoleAccessTests(TestCase):
    def test_anonymous_is_redirected_to_login(self):
        response = self.client.get(reverse("accounts:candidate_home"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response["Location"])

    def test_candidate_cannot_open_admin_page(self):
        make_candidate()
        self.client.login(username="alice", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("accounts:admin_home")).status_code, 403)

    def test_admin_cannot_open_candidate_page(self):
        make_admin()
        self.client.login(username="boss", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("accounts:candidate_home")).status_code, 403)

    def test_each_role_can_open_its_own_page(self):
        make_candidate()
        make_admin()
        self.client.login(username="alice", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("accounts:candidate_home")).status_code, 200)
        self.client.login(username="boss", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("accounts:admin_home")).status_code, 200)

    def test_superuser_role_is_forced_to_admin(self):
        user = User.objects.create_superuser("root2", "root2@example.com", PASSWORD)
        self.assertEqual(user.role, User.Role.ADMIN)


class ProfileTests(TestCase):
    def setUp(self):
        make_candidate()
        self.client.login(username="alice", password=PASSWORD)

    def _data(self, **overrides):
        data = {
            "u-first_name": "Alice", "u-last_name": "Smith",
            "p-phone": "+92 300 1234567", "p-country": "Pakistan", "p-headline": "AI student",
            "p-education": "BS AI", "p-experience_years": "1", "p-linkedin_url": "",
            "p-preferred_language": "ur", "p-bio": "Hello",
        }
        data.update(overrides)
        return data

    def test_profile_update_saves(self):
        response = self.client.post(reverse("accounts:profile"), self._data())
        self.assertRedirects(response, reverse("accounts:profile"))
        profile = CandidateProfile.objects.get(user__username="alice")
        self.assertEqual(profile.country, "Pakistan")
        self.assertEqual(profile.preferred_language, "ur")
        self.assertEqual(profile.user.last_name, "Smith")

    def test_invalid_phone_rejected(self):
        response = self.client.post(reverse("accounts:profile"), self._data(**{"p-phone": "abc"}))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(CandidateProfile.objects.get(user__username="alice").phone, "")

    def test_password_change(self):
        response = self.client.post(reverse("accounts:password_change"), {
            "old_password": PASSWORD, "new_password1": "N3w-Passw0rd!xyz", "new_password2": "N3w-Passw0rd!xyz",
        })
        self.assertEqual(response.status_code, 302)
        self.client.logout()
        self.assertTrue(self.client.login(username="alice", password="N3w-Passw0rd!xyz"))


# ----------------------------------------------------------------- Phase 4
from datetime import timedelta  # noqa: E402

from django.utils import timezone  # noqa: E402

from .dashboard import profile_completeness, registrations_by_month  # noqa: E402


class DashboardHelperTests(TestCase):
    def test_empty_profile_is_zero_percent(self):
        user = make_candidate()
        result = profile_completeness(user.profile)
        self.assertEqual(result["percent"], 0)
        self.assertEqual(len(result["missing"]), 6)

    def test_filled_profile_is_hundred_percent(self):
        user = make_candidate()
        p = user.profile
        p.phone, p.country, p.headline = "+92 300 1234567", "Pakistan", "AI student"
        p.education, p.linkedin_url, p.bio = "BS AI", "https://linkedin.com/in/x", "Hello"
        p.save()
        result = profile_completeness(p)
        self.assertEqual(result["percent"], 100)
        self.assertEqual(result["missing"], [])

    def test_registrations_chart_has_six_months_and_counts_this_month(self):
        make_candidate()
        make_admin()  # admins must NOT be counted
        chart = registrations_by_month(6)
        self.assertEqual(len(chart["labels"]), 6)
        self.assertEqual(len(chart["values"]), 6)
        self.assertEqual(chart["values"][-1], 1)
        self.assertEqual(sum(chart["values"]), 1)

    def test_old_registrations_fall_in_earlier_bucket(self):
        user = make_candidate()
        User.objects.filter(pk=user.pk).update(date_joined=timezone.now() - timedelta(days=40))
        chart = registrations_by_month(6)
        self.assertEqual(chart["values"][-1], 0)
        self.assertEqual(sum(chart["values"]), 1)


class AdminDashboardTests(TestCase):
    def setUp(self):
        make_admin()
        make_candidate("alice", "alice@example.com")
        make_candidate("bob", "bob@example.com")
        self.client.login(username="boss", password=PASSWORD)

    def test_dashboard_shows_real_candidate_count(self):
        response = self.client.get(reverse("accounts:admin_home"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_candidates"], 2)
        self.assertEqual(response.context["new_this_week"], 2)
        self.assertContains(response, "registrations-data")

    def test_candidate_list_shows_only_candidates(self):
        response = self.client.get(reverse("accounts:candidate_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "alice@example.com")
        self.assertContains(response, "bob@example.com")
        self.assertNotContains(response, "boss@example.com")

    def test_candidate_list_search(self):
        response = self.client.get(reverse("accounts:candidate_list"), {"q": "alice"})
        self.assertContains(response, "alice@example.com")
        self.assertNotContains(response, "bob@example.com")

    def test_candidate_list_search_by_country(self):
        CandidateProfile.objects.filter(user__username="bob").update(country="Austria")
        response = self.client.get(reverse("accounts:candidate_list"), {"q": "austria"})
        self.assertContains(response, "bob@example.com")
        self.assertNotContains(response, "alice@example.com")

    def test_candidate_list_pagination(self):
        for i in range(12):
            make_candidate(f"user{i}", f"user{i}@example.com")
        response = self.client.get(reverse("accounts:candidate_list"))
        self.assertEqual(len(response.context["page_obj"]), 10)
        self.assertEqual(response.context["page_obj"].paginator.num_pages, 2)
        page2 = self.client.get(reverse("accounts:candidate_list"), {"page": 2})
        self.assertEqual(len(page2.context["page_obj"]), 4)

    def test_sidebar_has_admin_links_only(self):
        response = self.client.get(reverse("accounts:admin_home"))
        self.assertContains(response, reverse("accounts:candidate_list"))
        self.assertNotContains(response, reverse("accounts:profile"))


class CandidateDashboardTests(TestCase):
    def setUp(self):
        make_candidate()
        self.client.login(username="alice", password=PASSWORD)

    def test_dashboard_shows_completeness(self):
        response = self.client.get(reverse("accounts:candidate_home"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["completeness"]["percent"], 0)
        self.assertContains(response, reverse("accounts:profile"))

    def test_candidate_cannot_open_candidate_list(self):
        self.assertEqual(self.client.get(reverse("accounts:candidate_list")).status_code, 403)

    def test_anonymous_cannot_open_candidate_list(self):
        self.client.logout()
        response = self.client.get(reverse("accounts:candidate_list"))
        self.assertEqual(response.status_code, 302)

    def test_profile_and_password_pages_use_dashboard_layout(self):
        for name in ("accounts:profile", "accounts:password_change"):
            response = self.client.get(reverse(name))
            self.assertContains(response, "dash-sidebar")

    def test_rtl_language_loads_rtl_stylesheet(self):
        self.client.post(reverse("set_language"), {"language": "ar", "next": "/"})
        response = self.client.get(reverse("accounts:candidate_home"))
        self.assertContains(response, 'dir="rtl"')
        self.assertContains(response, "bootstrap.rtl.min.css")

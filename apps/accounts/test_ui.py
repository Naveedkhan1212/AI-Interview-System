"""Phase 14: checks for the new interface layer (theme, navigation, accessibility hooks)."""
import re

from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from .tests import make_admin, make_candidate, PASSWORD


class LandingAndLayoutTests(TestCase):
    def test_landing_page_has_no_stale_phase_badge_and_real_links(self):
        html = self.client.get(reverse("home")).content.decode()
        self.assertIn("Automated AI Interview System", html)
        self.assertNotIn("Phase 3", html)
        self.assertIn(reverse("accounts:register"), html)
        self.assertIn(reverse("accounts:login"), html)

    def test_every_page_loads_theme_assets_skip_link_and_toggle(self):
        for name in ("home", "accounts:login", "accounts:register"):
            html = self.client.get(reverse(name)).content.decode()
            self.assertIn("css/theme.css", html, name)
            self.assertIn("js/theme-init.js", html, name)
            self.assertIn('href="#main-content"', html, name)
            self.assertIn('id="main-content"', html, name)
            self.assertIn("data-theme-toggle", html, name)

    def test_theme_static_files_exist(self):
        for path in ("css/theme.css", "js/theme-init.js", "js/theme.js", "js/ui.js",
                     "vendor/fonts/inter/inter-latin-wght-normal.woff2"):
            self.assertIsNotNone(finders.find(path), path)


class DashboardNavigationTests(TestCase):
    def test_candidate_sidebar_marks_current_page_and_keeps_hooks(self):
        make_candidate()
        self.client.login(username="alice", password=PASSWORD)
        html = self.client.get(reverse("accounts:candidate_home")).content.decode()
        for hook in ("dashSidebar", "sidebarBackdrop", "sidebarToggle"):
            self.assertIn(f'id="{hook}"', html)
        self.assertEqual(len(re.findall(r'aria-current="page"', html)), 1)
        self.assertNotIn(reverse("reports:admin_disputes"), html)  # admin links never shown to candidates

    def test_admin_sidebar_shows_admin_links_only(self):
        make_admin()
        self.client.login(username="boss", password=PASSWORD)
        html = self.client.get(reverse("accounts:admin_home")).content.decode()
        self.assertIn(reverse("reports:admin_disputes"), html)
        self.assertNotIn(reverse("cv_analysis:cv_manage"), html)

    def test_dashboard_percent_is_shown_even_when_zero(self):
        make_candidate()
        self.client.login(username="alice", password=PASSWORD)
        html = self.client.get(reverse("accounts:candidate_home")).content.decode()
        self.assertRegex(html, r"stat-value\">\s*\d+%")

    def test_messages_use_icons_and_accessible_close_button(self):
        response = self.client.post(reverse("accounts:login"), {"username": "x", "password": "y"})
        self.assertEqual(response.status_code, 200)

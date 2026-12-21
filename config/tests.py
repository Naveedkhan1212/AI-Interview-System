from django.test import TestCase
from django.urls import reverse


class Phase2Tests(TestCase):
    def test_home_page_loads(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Automated AI Interview System")

    def test_health_reports_database(self):
        response = self.client.get(reverse("health"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["database"], "connected")

    def test_language_switch_to_urdu_sets_rtl(self):
        self.client.post(reverse("set_language"), {"language": "ur", "next": "/"})
        response = self.client.get("/", HTTP_ACCEPT_LANGUAGE="ur")
        self.assertContains(response, 'dir="rtl"')

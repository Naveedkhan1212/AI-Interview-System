from io import StringIO

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import User
from services.test_ollama import closed_port_url

from .testing import FakeLLMMixin

PASSWORD = "Tr0ub4dor&3xyz"


class AIStatusPageTests(FakeLLMMixin, TestCase):
    def setUp(self):
        super().setUp()
        User.objects.create_superuser("boss", "boss@example.com", PASSWORD)
        self.client.login(username="boss", password=PASSWORD)
        self.url = reverse("interviews:ai_status")

    def test_ready_state(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["status"]["model_ready"])
        self.assertContains(response, "Installed and ready")
        self.assertContains(response, "v0.5.0")
        self.assertContains(response, "No interview data is sent to any external service")

    def test_viewing_the_page_does_not_run_the_model(self):
        self.client.get(self.url)
        self.assertEqual(self.fake.chat_requests, [])

    def test_missing_model_shows_the_fix(self):
        self.fake.models = ["llama3.2:3b"]
        response = self.client.get(self.url)
        self.assertContains(response, "Not installed")
        self.assertContains(response, "ollama pull qwen2.5:3b")
        self.assertContains(response, "llama3.2:3b")

    @override_settings(OLLAMA_BASE_URL=closed_port_url())
    def test_ollama_not_running_shows_help_instead_of_crashing(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Ollama is not reachable")
        self.assertContains(response, "ollama.com/download")

    @override_settings(OLLAMA_BASE_URL="https://api.example.com")
    def test_external_address_is_refused_and_explained(self):
        response = self.client.get(self.url)
        self.assertContains(response, "must point to this computer")

    def test_running_the_test_shows_results(self):
        self.fake.queue("READY", '{"skill": "Python", "level": "expert"}')
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(self.fake.chat_requests), 2)
        self.assertContains(response, "READY")
        self.assertContains(response, "10.0")

    def test_failed_test_is_shown(self):
        self.fake.force_status, self.fake.force_error = 500, "out of memory"
        self.assertContains(self.client.post(self.url), "out of memory")

    def test_test_is_not_run_when_the_model_is_missing(self):
        self.fake.models = []
        response = self.client.post(self.url)
        self.assertContains(response, "test was not run")
        self.assertEqual(self.fake.chat_requests, [])

    def test_sidebar_has_the_link(self):
        self.assertContains(self.client.get(reverse("accounts:admin_home")), self.url)


class AIStatusAccessTests(FakeLLMMixin, TestCase):
    def test_candidates_cannot_open_or_run_it(self):
        User.objects.create_user("alice", "alice@example.com", PASSWORD)
        self.client.login(username="alice", password=PASSWORD)
        url = reverse("interviews:ai_status")
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.assertEqual(self.fake.chat_requests, [])

    def test_anonymous_is_sent_to_login(self):
        response = self.client.get(reverse("interviews:ai_status"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("accounts:login"), response["Location"])


class CheckLLMCommandTests(FakeLLMMixin, TestCase):
    def run_command(self, *args):
        out = StringIO()
        call_command("check_llm", *args, stdout=out)
        return out.getvalue()

    def test_quick_check(self):
        output = self.run_command("--quick")
        self.assertIn("Ollama is running", output)
        self.assertIn("is installed", output)
        self.assertEqual(self.fake.chat_requests, [])

    def test_full_check(self):
        self.fake.queue("READY", '{"skill": "Python", "level": "expert"}')
        output = self.run_command()
        self.assertIn("text test OK", output)
        self.assertIn("The local AI engine is ready", output)

    def test_missing_model_fails_with_instructions(self):
        self.fake.models = []
        with self.assertRaisesMessage(CommandError, "ollama pull qwen2.5:3b"):
            self.run_command("--quick")

    def test_wrong_answers_fail(self):
        self.fake.queue("banana", "not json", "still not json", "nope")
        with self.assertRaises(CommandError):
            self.run_command()

    @override_settings(OLLAMA_BASE_URL=closed_port_url())
    def test_ollama_down_fails_clearly(self):
        with self.assertRaisesMessage(CommandError, "not running"):
            self.run_command("--quick")

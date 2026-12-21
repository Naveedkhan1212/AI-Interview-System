"""Tests for the Ollama client. They use a pretend Ollama server, so no real AI model is needed."""
import os
import socket
from unittest import mock

from django.test import SimpleTestCase

from .fake_ollama import FakeOllama
from .ollama_client import (
    OllamaBadResponse, OllamaClient, OllamaConfigError, OllamaError, OllamaModelMissing,
    OllamaTimeout, OllamaUnavailable, check_local_url, extract_json, model_installed,
)


def closed_port_url():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    return f"http://127.0.0.1:{port}"  # nothing is listening here any more


class FakeServerCase(SimpleTestCase):
    def setUp(self):
        self.fake = FakeOllama().start()
        self.addCleanup(self.fake.stop)
        self.client_ = OllamaClient(self.fake.url, "qwen2.5:3b", timeout=5)


class LocalOnlyTests(SimpleTestCase):
    def test_local_addresses_are_accepted(self):
        for url in ("http://127.0.0.1:11434", "http://localhost:11434/", "http://[::1]:11434"):
            check_local_url(url)

    def test_everything_else_is_refused(self):
        for url in (
            "https://api.openai.com", "http://example.com:11434", "http://192.168.1.5:11434",
            "http://localhost.evil.com:11434", "http://localhost@evil.com", "ftp://localhost", "", "localhost:11434",
        ):
            with self.assertRaises(OllamaConfigError, msg=url):
                check_local_url(url)

    def test_client_refuses_an_external_address(self):
        with self.assertRaises(OllamaConfigError):
            OllamaClient(base_url="https://api.example.com")


class ModelNameTests(SimpleTestCase):
    def test_matching(self):
        self.assertTrue(model_installed("qwen2.5:3b", ["qwen2.5:3b"]))
        self.assertTrue(model_installed("Qwen2.5:3B", ["qwen2.5:3b"]))
        self.assertTrue(model_installed("qwen2.5", ["qwen2.5:latest"]))
        self.assertFalse(model_installed("qwen2.5:3b", ["qwen2.5:7b"]))
        self.assertFalse(model_installed("qwen2.5", ["qwen2.5:3b"]))
        self.assertFalse(model_installed("qwen2.5:3b", []))


class ExtractJsonTests(SimpleTestCase):
    def test_plain_json(self):
        self.assertEqual(extract_json('{"a": 1}'), {"a": 1})
        self.assertEqual(extract_json('[1, 2]'), [1, 2])

    def test_json_in_a_code_fence(self):
        self.assertEqual(extract_json('Here you go:\n```json\n{"a": 1}\n```'), {"a": 1})

    def test_json_surrounded_by_chatter(self):
        self.assertEqual(extract_json('Sure! {"score": 7, "ok": true} Hope that helps.'), {"score": 7, "ok": True})

    def test_nested_json(self):
        self.assertEqual(extract_json('x {"a": {"b": [1, {"c": 2}]}} y'), {"a": {"b": [1, {"c": 2}]}})

    def test_no_json(self):
        for text in ("no json here", "", "42", "true", "{broken"):
            with self.assertRaises(ValueError, msg=text):
                extract_json(text)


class StatusTests(FakeServerCase):
    def test_running_with_model(self):
        status = self.client_.status()
        self.assertTrue(status["running"] and status["model_ready"])
        self.assertEqual(status["version"], "0.5.0")
        self.assertEqual(status["models"][0]["name"], "qwen2.5:3b")

    def test_running_without_the_model(self):
        self.fake.models = ["llama3.2:3b"]
        status = self.client_.status()
        self.assertTrue(status["running"])
        self.assertFalse(status["model_ready"])

    def test_not_running_never_raises(self):
        status = OllamaClient(closed_port_url(), connect_timeout=1).status()
        self.assertFalse(status["running"])
        self.assertIn("not running", status["error"])


class ChatTests(FakeServerCase):
    def test_returns_text_and_speed(self):
        self.fake.queue("Hello!")
        reply = self.client_.ask("Hi")
        self.assertEqual(reply.text, "Hello!")
        self.assertEqual(reply.model, "qwen2.5:3b")
        self.assertEqual(reply.completion_tokens, 10)
        self.assertEqual(reply.tokens_per_second, 10.0)

    def test_request_is_built_correctly(self):
        self.client_.ask("Hi", system="Be brief.", temperature=0.5, max_tokens=50)
        body = self.fake.chat_requests[0]
        self.assertEqual(body["model"], "qwen2.5:3b")
        self.assertFalse(body["stream"])
        self.assertEqual(body["keep_alive"], "30m")
        self.assertEqual(body["options"], {"temperature": 0.5, "num_ctx": 4096, "num_predict": 50})
        self.assertEqual(body["messages"], [{"role": "system", "content": "Be brief."}, {"role": "user", "content": "Hi"}])
        self.assertNotIn("format", body)

    def test_conversation_history_is_sent(self):
        history = [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello"}, {"role": "user", "content": "And?"}]
        self.client_.chat(history)
        self.assertEqual(self.fake.chat_requests[0]["messages"], history)

    def test_missing_model_explains_how_to_fix_it(self):
        self.fake.models = []
        with self.assertRaises(OllamaModelMissing) as caught:
            self.client_.ask("Hi")
        self.assertIn("ollama pull qwen2.5:3b", str(caught.exception))

    def test_server_error(self):
        self.fake.force_status, self.fake.force_error = 500, "out of memory"
        with self.assertRaises(OllamaError) as caught:
            self.client_.ask("Hi")
        self.assertIn("out of memory", str(caught.exception))

    def test_garbage_reply(self):
        self.fake.raw_body = "<html>not json</html>"
        with self.assertRaises(OllamaBadResponse):
            self.client_.ask("Hi")

    def test_reply_without_text(self):
        self.fake.raw_body = '{"done": true}'
        with self.assertRaises(OllamaBadResponse):
            self.client_.ask("Hi")

    def test_slow_model_times_out(self):
        self.fake.delay = 1.5
        slow = OllamaClient(self.fake.url, "qwen2.5:3b", timeout=0.3)
        with self.assertRaises(OllamaTimeout):
            slow.ask("Hi")

    def test_ollama_not_running(self):
        with self.assertRaises(OllamaUnavailable):
            OllamaClient(closed_port_url(), connect_timeout=1).ask("Hi")

    def test_system_proxy_settings_are_ignored(self):
        dead_proxy = {"HTTP_PROXY": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9", "NO_PROXY": "", "no_proxy": ""}
        with mock.patch.dict(os.environ, dead_proxy):
            self.assertEqual(OllamaClient(self.fake.url, "qwen2.5:3b", timeout=5).ask("Hi").text, "OK")


class JsonChatTests(FakeServerCase):
    MESSAGES = [{"role": "user", "content": "Give JSON"}]

    def test_valid_json_in_one_try(self):
        self.fake.queue('{"score": 8}')
        result = self.client_.chat_json(self.MESSAGES, required_keys=("score",))
        self.assertEqual(result.data, {"score": 8})
        self.assertEqual(self.fake.chat_requests[0]["format"], "json")
        self.assertEqual(len(self.fake.chat_requests), 1)

    def test_json_inside_chatter_is_rescued_without_retry(self):
        self.fake.queue('Of course! ```json\n{"score": 8}\n```')
        self.assertEqual(self.client_.chat_json(self.MESSAGES).data, {"score": 8})
        self.assertEqual(len(self.fake.chat_requests), 1)

    def test_bad_reply_is_retried_with_a_correction(self):
        self.fake.queue("I think the score is eight.", '{"score": 8}')
        result = self.client_.chat_json(self.MESSAGES, required_keys=("score",))
        self.assertEqual(result.data, {"score": 8})
        second = self.fake.chat_requests[1]["messages"]
        self.assertEqual(second[-2], {"role": "assistant", "content": "I think the score is eight."})
        self.assertIn("score", second[-1]["content"])

    def test_missing_keys_are_retried(self):
        self.fake.queue('{"result": 8}', '{"score": 8}')
        self.assertEqual(self.client_.chat_json(self.MESSAGES, required_keys=("score",)).data, {"score": 8})

    def test_gives_up_after_the_retries(self):
        self.fake.default_reply = "never json"
        with self.assertRaises(OllamaBadResponse) as caught:
            self.client_.chat_json(self.MESSAGES, retries=2)
        self.assertEqual(len(self.fake.chat_requests), 3)
        self.assertIn("never json", str(caught.exception))

    def test_list_answers_are_allowed_when_no_keys_are_required(self):
        self.fake.queue('["a", "b"]')
        self.assertEqual(self.client_.chat_json(self.MESSAGES).data, ["a", "b"])


class SelfTestTests(FakeServerCase):
    def test_both_checks_pass(self):
        self.fake.queue("READY", '{"skill": "Python", "level": "expert"}')
        results = self.client_.self_test()
        self.assertTrue(results["text"]["ok"] and results["json"]["ok"])
        self.assertEqual(results["text"]["tokens_per_second"], 10.0)

    def test_wrong_answer_is_reported_not_raised(self):
        self.fake.queue("banana", '{"skill": "Python", "level": "expert"}')
        results = self.client_.self_test()
        self.assertFalse(results["text"]["ok"])
        self.assertTrue(results["json"]["ok"])

    def test_errors_are_reported_per_check(self):
        self.fake.models = []
        results = self.client_.self_test()
        self.assertFalse(results["text"]["ok"])
        self.assertIn("ollama pull", results["text"]["error"])
        self.assertIn("ollama pull", results["json"]["error"])

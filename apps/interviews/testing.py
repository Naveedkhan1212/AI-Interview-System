"""Shared helpers for interview tests."""
import itertools
import json

from django.test import TestCase, override_settings

from apps.accounts.models import User
from apps.cv_analysis.testing import RICH_LINES, PrivateFilesMixin, create_cv
from apps.jobs.models import Application, Job
from services.fake_ollama import FakeOllama

PASSWORD = "Tr0ub4dor&3xyz"
GREETING = "Hello Alice, welcome to your interview for ML Engineer. I will ask you 6 questions, one at a time. Take your time, and let's begin with the first question."
TURN_SYSTEM_START = "You are a professional, friendly interviewer in a typed job interview"
EVAL_SYSTEM_MARK = "scoring ONE interview answer"
REPORT_SYSTEM_MARK = "narrative part of an interview performance report"


def make_candidate(username="alice"):
    return User.objects.create_user(username=username, email=f"{username}@example.com", password=PASSWORD)


class FakeLLMMixin:
    """Starts a pretend Ollama and points the settings at it."""

    def setUp(self):
        super().setUp()
        self.fake = FakeOllama().start()
        self.addCleanup(self.fake.stop)
        override = override_settings(OLLAMA_BASE_URL=self.fake.url, OLLAMA_MODEL="qwen2.5:3b", LLM_TIMEOUT=5)
        override.enable()
        self.addCleanup(override.disable)


def numbered_reply():
    """A fake AI that writes a different, valid question every time it is asked."""
    counter = itertools.count(1)

    def reply(_body):
        n = next(counter)
        return json.dumps({
            "question": f"Please explain topic number {n} and give a practical example from your own work?",
            "key_points": [f"First point {n}", f"Second point {n}"],
        })

    return reply


def smart_reply(get_turn_data, get_eval_data=lambda: {}, get_report_data=lambda: {}):
    """
    A fake AI that can play every role: question writer, greeter, interviewer and examiner.
    `get_turn_data()` / `get_eval_data()` return a dict that overrides the JSON answer (or a ready-made string,
    or a function that returns one of those).
    """
    questions = numbered_reply()

    def reply(body):
        system = body["messages"][0]["content"]
        if REPORT_SYSTEM_MARK in system:
            data = get_report_data()
            data = data() if callable(data) else data
            if isinstance(data, str):
                return data
            return json.dumps({
                "summary": "You gave clear answers on several topics and can improve the depth of your technical explanations.",
                "improvement_areas": ["Technical depth"],
                "recommendations": ["Practise explaining each concept with a concrete example.", "Review the missing concepts listed in this report."],
                **data,
            })
        if EVAL_SYSTEM_MARK in system:
            data = get_eval_data()
            data = data() if callable(data) else data
            if isinstance(data, str):
                return data
            return json.dumps({
                "relevance": 8, "correctness": 7, "completeness": 6, "clarity": 8, "covered_points": [True, False],
                "strengths": ["Clear structure"], "weaknesses": ["Lacks detail"], "missing_concepts": ["Second point"],
                "feedback": "Add a concrete example.", **data,
            })
        if "You write ONE interview question" in system:
            return questions(body)
        if "opening message" in system:
            return GREETING
        data = get_turn_data()
        if isinstance(data, str):
            return data
        return json.dumps({
            "reaction": "Thank you for sharing that.", "needs_follow_up": False, "follow_up": "",
            "closing": "Thank you for your time. That was the final question and your interview is complete.",
            **data,
        })

    return reply


@override_settings(INTERVIEW_BACKGROUND=False, INTERVIEW_NUM_QUESTIONS=6, INTERVIEW_MAX_FOLLOWUPS=1, EVAL_SEMANTIC_ENABLED=False)
class InterviewTestCase(PrivateFilesMixin, FakeLLMMixin, TestCase):
    """Alice has applied for a job and uploaded a CV. The fake AI answers instantly."""

    def setUp(self):
        super().setUp()
        self.turn_data = {}
        self.eval_data = {}
        self.report_data = {}
        self.fake.default_reply = smart_reply(lambda: self.turn_data, lambda: self.eval_data, lambda: self.report_data)
        self.alice = make_candidate("alice")
        self.alice.first_name = "Alice"
        self.alice.save()
        self.cv = create_cv(self.alice, RICH_LINES)
        self.job = Job.objects.create(
            title="ML Engineer", description="Build and ship machine learning models.",
            required_skills=["Python", "SQL", "Kubernetes"], difficulty="MEDIUM",
        )
        self.application = Application.objects.create(candidate=self.alice, job=self.job)
        self.client.login(username="alice", password=PASSWORD)
        self.start_url = reverse_start(self.application.pk)

    def start(self):
        return self.client.post(self.start_url)

    def interview(self):
        from .models import Interview
        return Interview.objects.get(application=self.application)

    def report_requests(self):
        return [b for b in self.fake.chat_requests if REPORT_SYSTEM_MARK in b["messages"][0]["content"]]

    def eval_requests(self):
        return [b for b in self.fake.chat_requests if EVAL_SYSTEM_MARK in b["messages"][0]["content"]]

    def turn_requests(self):
        return [b for b in self.fake.chat_requests if b["messages"][0]["content"].startswith(TURN_SYSTEM_START)]


def reverse_start(application_id):
    from django.urls import reverse
    return reverse("interviews:start", args=[application_id])

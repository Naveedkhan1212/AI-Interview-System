from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from apps.jobs.models import Job


class Interview(models.Model):
    """One interview session of a candidate for a job application."""

    class Status(models.TextChoices):
        PREPARING = "PREPARING", "Preparing questions"
        READY = "READY", "Ready"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        COMPLETED = "COMPLETED", "Completed"
        FAILED = "FAILED", "Failed"

    class EvaluationStatus(models.TextChoices):
        PENDING = "PENDING", "Not evaluated yet"
        RUNNING = "RUNNING", "Evaluating"
        DONE = "DONE", "Evaluated"
        FAILED = "FAILED", "Evaluation failed"

    application = models.ForeignKey("jobs.Application", on_delete=models.CASCADE, related_name="interviews")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PREPARING)
    difficulty = models.CharField(max_length=10, choices=Job.Difficulty.choices)  # copied from the job
    language = models.CharField(max_length=5, default="en")                      # the candidate's language
    planned_count = models.PositiveSmallIntegerField()
    llm_model = models.CharField(max_length=100, blank=True)
    generation_started_at = models.DateTimeField(default=timezone.now)
    generation_seconds = models.FloatField(null=True, blank=True)
    error_message = models.CharField(max_length=300, blank=True)  # technical reason, for administrators
    # Chat progress (Phase 10)
    current_order = models.PositiveSmallIntegerField(default=0)   # order of the main question being discussed
    followups_used = models.PositiveSmallIntegerField(default=0)  # follow-ups already asked for that question
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    # Evaluation (Phase 11)
    evaluation_status = models.CharField(max_length=8, choices=EvaluationStatus.choices, default=EvaluationStatus.PENDING)
    evaluation_started_at = models.DateTimeField(null=True, blank=True)
    evaluated_at = models.DateTimeField(null=True, blank=True)
    evaluation_seconds = models.FloatField(null=True, blank=True)
    evaluation_error = models.CharField(max_length=300, blank=True)  # technical reason, for administrators
    final_score = models.FloatField(null=True, blank=True, validators=[MinValueValidator(0), MaxValueValidator(10)])  # out of 10
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"Interview #{self.pk} ({self.application})"


class InterviewQuestion(models.Model):
    """A question asked in an interview. `expected_points` are for scoring and are NEVER shown to candidates."""

    class Category(models.TextChoices):
        GENERAL = "GENERAL", "General"
        TECHNICAL = "TECHNICAL", "Technical"
        PROJECT = "PROJECT", "Project"
        BEHAVIORAL = "BEHAVIORAL", "Behavioural"

    class Source(models.TextChoices):
        AI = "ai", "Written by the AI"
        FALLBACK = "fallback", "Backup question"

    interview = models.ForeignKey(Interview, on_delete=models.CASCADE, related_name="questions")
    order = models.PositiveSmallIntegerField()
    category = models.CharField(max_length=10, choices=Category.choices)
    skill = models.CharField(max_length=100, blank=True)
    text = models.CharField(max_length=500)
    expected_points = models.JSONField(default=list)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.AI)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["order"]
        constraints = [models.UniqueConstraint(fields=["interview", "order"], name="unique_question_order")]

    def __str__(self):
        return f"Q{self.order}: {self.text[:50]}"


class InterviewMessage(models.Model):
    """
    One message of the interview chat. The candidate's answers are stored here too
    (role CANDIDATE, kind ANSWER), linked to the question they belong to.
    """

    class Role(models.TextChoices):
        INTERVIEWER = "INTERVIEWER", "Interviewer"
        CANDIDATE = "CANDIDATE", "Candidate"

    class Kind(models.TextChoices):
        GREETING = "GREETING", "Greeting"
        QUESTION = "QUESTION", "Question"
        FOLLOW_UP = "FOLLOW_UP", "Follow-up question"
        ANSWER = "ANSWER", "Answer"
        CLOSING = "CLOSING", "Closing"

    class Source(models.TextChoices):
        AI = "ai", "Written by the AI"
        FALLBACK = "fallback", "Safe backup wording"

    interview = models.ForeignKey(Interview, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=12, choices=Role.choices)
    kind = models.CharField(max_length=10, choices=Kind.choices)
    question = models.ForeignKey(InterviewQuestion, null=True, blank=True, on_delete=models.CASCADE, related_name="messages")
    content = models.TextField()
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.AI)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return f"{self.role}/{self.kind}: {self.content[:40]}"


class AnswerEvaluation(models.Model):
    """The score of the candidate's answer to ONE main question (including their answer to a follow-up)."""

    class Source(models.TextChoices):
        AI = "ai", "Scored by the AI with the rubric"
        RULE = "rule", "Scored by a rule (no real answer)"

    score_range = [MinValueValidator(0), MaxValueValidator(10)]

    question = models.OneToOneField(InterviewQuestion, on_delete=models.CASCADE, related_name="evaluation")
    # The four criteria judged by the AI (0-10)
    relevance = models.FloatField(validators=score_range)
    correctness = models.FloatField(validators=score_range)
    completeness = models.FloatField(validators=score_range)
    clarity = models.FloatField(validators=score_range)
    # Which key points of a strong answer were covered
    llm_covered = models.JSONField(default=list)          # [true, false, ...] judged by the AI
    semantic_scores = models.JSONField(default=list)      # best similarity per key point (0-1), from the maths check
    llm_coverage = models.FloatField(default=0)
    semantic_coverage = models.FloatField(null=True, blank=True)
    coverage = models.FloatField(default=0)               # 0-1, the value used in the formula
    similarity_method = models.CharField(max_length=100, blank=True)
    # The result
    score = models.FloatField(validators=score_range)      # the AI's score out of 10 (never overwritten)
    adjusted_score = models.FloatField(null=True, blank=True, validators=score_range)  # set when an administrator accepts a dispute
    strengths = models.JSONField(default=list)
    weaknesses = models.JSONField(default=list)
    missing_concepts = models.JSONField(default=list)
    feedback = models.TextField(blank=True)
    flags = models.JSONField(default=list)                 # e.g. "disagreement", "off_topic", "dont_know"
    source = models.CharField(max_length=6, choices=Source.choices, default=Source.AI)
    llm_model = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def effective_score(self):
        """The score that counts: the reviewed one if an administrator changed it, otherwise the AI's score."""
        return self.score if self.adjusted_score is None else self.adjusted_score

    def __str__(self):
        return f"Q{self.question.order}: {self.score}/10"

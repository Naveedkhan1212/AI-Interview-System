from django.conf import settings
from django.db import models


class InterviewReport(models.Model):
    """
    The written part of a candidate's report. The NUMBERS (scores, charts) are never stored here: they are
    always read from the interview and its evaluations, so there is one source of truth.
    """

    class Source(models.TextChoices):
        AI = "ai", "Written by the AI"
        RULE = "rule", "Built from the data by rules"

    interview = models.OneToOneField("interviews.Interview", on_delete=models.CASCADE, related_name="report")
    summary = models.TextField()
    strengths = models.JSONField(default=list)
    weaknesses = models.JSONField(default=list)
    missing_concepts = models.JSONField(default=list)
    improvement_areas = models.JSONField(default=list)
    recommendations = models.JSONField(default=list)
    source = models.CharField(max_length=4, choices=Source.choices, default=Source.AI)
    llm_model = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Report of interview #{self.interview_id}"


class ScoreDispute(models.Model):
    """
    A candidate's objection to the score of ONE question. An administrator reviews it and decides.
    The AI's original score is kept (`original_score`), so every change can be audited. Decisions are final.
    """

    class Status(models.TextChoices):
        OPEN = "OPEN", "Waiting for review"
        ACCEPTED = "ACCEPTED", "Accepted: score changed"
        REJECTED = "REJECTED", "Rejected: score kept"

    interview = models.ForeignKey("interviews.Interview", on_delete=models.CASCADE, related_name="disputes")
    question = models.OneToOneField("interviews.InterviewQuestion", on_delete=models.CASCADE, related_name="dispute")  # one per question
    reason = models.TextField()
    original_score = models.FloatField()                 # the score the candidate saw when disputing
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.OPEN)
    adjusted_score = models.FloatField(null=True, blank=True)
    admin_response = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviewed_disputes"
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Dispute on Q{self.question.order} ({self.status})"

from django.contrib import admin

from .models import InterviewReport, ScoreDispute


@admin.register(InterviewReport)
class InterviewReportAdmin(admin.ModelAdmin):
    list_display = ("interview", "source", "updated_at")


@admin.register(ScoreDispute)
class ScoreDisputeAdmin(admin.ModelAdmin):
    list_display = ("question", "status", "original_score", "adjusted_score", "reviewed_by", "created_at")
    list_filter = ("status",)
    readonly_fields = [f.name for f in ScoreDispute._meta.fields]  # the audit trail is never edited by hand

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

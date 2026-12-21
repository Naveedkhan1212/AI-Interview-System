from django.contrib import admin

from .models import Interview, InterviewQuestion


class QuestionInline(admin.TabularInline):
    model = InterviewQuestion
    extra = 0
    fields = ("order", "category", "skill", "text", "source")
    readonly_fields = fields
    can_delete = False


@admin.register(Interview)
class InterviewAdmin(admin.ModelAdmin):
    list_display = ("pk", "application", "status", "language", "planned_count", "generation_seconds", "created_at")
    list_filter = ("status", "language")
    inlines = [QuestionInline]

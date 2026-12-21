from django.contrib import admin

from .models import Application, Job


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ("title", "difficulty", "min_experience_years", "is_active", "created_at")
    list_filter = ("difficulty", "is_active")
    search_fields = ("title", "description")


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("candidate", "job", "applied_at")
    search_fields = ("candidate__username", "candidate__email", "job__title")

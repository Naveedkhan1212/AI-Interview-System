from django.contrib import admin

from .models import CV


@admin.register(CV)
class CVAdmin(admin.ModelAdmin):
    # The "file" field is left out on purpose: private files have no public address.
    fields = ("candidate", "original_filename", "file_size", "page_count", "uploaded_at")
    readonly_fields = ("candidate", "original_filename", "file_size", "page_count", "uploaded_at")
    list_display = ("candidate", "original_filename", "page_count", "uploaded_at")

    def has_add_permission(self, request):
        return False

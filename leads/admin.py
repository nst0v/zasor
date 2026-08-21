from django.contrib import admin

from .models import Lead


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "lead_type", "service", "source_page", "is_processed", "created_at")
    list_filter = ("lead_type", "is_processed", "service", "created_at")
    search_fields = ("name", "phone", "problem_description", "source_page")
    readonly_fields = ("created_at",)
    list_editable = ("is_processed",)

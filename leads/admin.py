from django.contrib import admin

from .models import Lead


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "lead_type", "service", "source_page", "is_processed", "created_at")
    list_filter = ("lead_type", "is_processed", "service", "created_at")
    search_fields = (
        "name", "phone", "problem_description", "source_page",
        "advertising_source__utm_source", "advertising_source__utm_campaign",
        "advertising_source__utm_content", "advertising_source__yclid",
    )
    readonly_fields = ("created_at", "advertising_source")
    list_editable = ("is_processed",)

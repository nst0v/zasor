from django.contrib import admin

from .models import SiteSettings


@admin.register(SiteSettings)
class SiteSettingsAdmin(admin.ModelAdmin):
    list_display = ("company_name", "phone", "email", "city", "address", "work_time")

    def has_add_permission(self, request):
        return not SiteSettings.objects.exists()

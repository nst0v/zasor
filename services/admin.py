from django.contrib import admin
from django.utils.html import format_html

from .models import JobExample, PriceItem, Service, ServiceFAQ, ServiceFeature


class ServiceFeatureInline(admin.TabularInline):
    model = ServiceFeature
    extra = 1


class ServiceFAQInline(admin.TabularInline):
    model = ServiceFAQ
    extra = 1


@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "is_published", "sort_order", "updated_at")
    list_filter = ("is_published",)
    search_fields = ("title", "short_description", "full_description")
    prepopulated_fields = {"slug": ("title",)}
    inlines = (ServiceFeatureInline, ServiceFAQInline)


@admin.register(ServiceFAQ)
class ServiceFAQAdmin(admin.ModelAdmin):
    list_display = ("question", "service", "is_published", "sort_order")
    list_filter = ("is_published", "service")
    search_fields = ("question", "answer")


@admin.register(JobExample)
class JobExampleAdmin(admin.ModelAdmin):
    list_display = ("title", "image_preview", "is_published", "sort_order")
    list_filter = ("is_published",)
    search_fields = ("title", "description")
    fields = ("title", "description", "video_file", "image", "video_url", "sort_order", "is_published")

    @admin.display(description="Фото")
    def image_preview(self, obj):
        if obj.image:
            return format_html('<img src="{}" style="height:48px;border-radius:6px;object-fit:cover;">', obj.image.url)
        return "—"


@admin.register(PriceItem)
class PriceItemAdmin(admin.ModelAdmin):
    list_display = ("title", "price_display", "unit", "is_published", "sort_order")
    list_filter = ("is_published", "is_negotiable")
    search_fields = ("title", "description")
    fields = ("title", "description", "is_negotiable", "price_from", "unit", "sort_order", "is_published")

    @admin.display(description="Цена")
    def price_display(self, obj):
        if obj.is_negotiable:
            return "Договорная"
        return f"от {obj.price_from} ₽" if obj.price_from else "—"

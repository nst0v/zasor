from django.http import HttpResponse
from django.shortcuts import render
from django.views.generic import TemplateView, View

from reviews.models import Review
from services.models import JobExample, PriceItem, Service, ServiceFAQ
from services.pricing import attach_service_prices
from .seo import public_url


class HomeView(TemplateView):
    template_name = "core/home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["services"] = attach_service_prices(Service.objects.filter(is_published=True).order_by("sort_order"))
        context["reviews"] = Review.objects.filter(is_published=True).order_by("-created_at")[:6]
        context["faqs"] = ServiceFAQ.objects.filter(service__isnull=True, is_published=True).order_by("sort_order")[:8]
        context["prices"] = PriceItem.objects.filter(is_published=True).order_by("sort_order")[:5]
        examples = list(JobExample.objects.filter(is_published=True).order_by("sort_order")[:6])
        context["job_examples"] = examples
        context["examples_have_reels"] = any(e.video_file for e in examples)
        context["seo_title"] = "Прочистка канализации в Омске — АкваГидроСервис"
        context["seo_description"] = "Устранение засоров, гидродинамическая и механическая прочистка канализации в Омске. Согласуем стоимость до начала работ. Позвоните или оставьте заявку."
        return context


class RobotsTxtView(View):
    def get(self, request, *args, **kwargs):
        lines = [
            "User-agent: *",
            "Allow: /",
            "Disallow: /admin/",
            "Disallow: /zayavka/",
            "",
            "User-agent: Yandex",
            "Allow: /",
            "Disallow: /admin/",
            "Disallow: /zayavka/",
            "Clean-param: utm_source&utm_medium&utm_campaign&utm_content&utm_term&yclid&gclid&etext /",
            "",
            f"Sitemap: {public_url('/sitemap.xml')}",
        ]
        return HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")


def custom_404(request, exception):
    return render(request, "errors/404.html", {
        "seo_title": "Страница не найдена — АкваГидроСервис, Омск",
        "seo_description": "Такой страницы нет. Перейдите к услугам, ценам или контактам АкваГидроСервиса в Омске.",
        "seo_noindex": True,
    }, status=404)

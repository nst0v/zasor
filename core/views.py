from django.http import HttpResponse
from django.shortcuts import render
from django.views.generic import TemplateView, View

from reviews.models import Review
from services.models import JobExample, PriceItem, Service, ServiceFAQ


class HomeView(TemplateView):
    template_name = "core/home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["services"] = Service.objects.filter(is_published=True).order_by("sort_order")
        context["reviews"] = Review.objects.filter(is_published=True).order_by("-created_at")[:6]
        context["faqs"] = ServiceFAQ.objects.filter(service__isnull=True, is_published=True).order_by("sort_order")[:8]
        context["prices"] = PriceItem.objects.filter(is_published=True).order_by("sort_order")[:5]
        examples = list(JobExample.objects.filter(is_published=True).order_by("sort_order")[:6])
        context["job_examples"] = examples
        context["examples_have_reels"] = any(e.video_file for e in examples)
        context["seo_title"] = "Прочистка канализации, устранение засоров и сантехник в Омске"
        context["seo_description"] = "Срочный выезд по Омску: устранение засоров, гидродинамическая и механическая прочистка, видеоинспекция, отогрев труб и сантехнические работы."
        return context


class RobotsTxtView(View):
    def get(self, request, *args, **kwargs):
        lines = ["User-agent: *", "Allow: /", f"Sitemap: {request.build_absolute_uri('/sitemap.xml')}"]
        return HttpResponse("\n".join(lines), content_type="text/plain")


def custom_404(request, exception):
    return render(request, "errors/404.html", status=404)

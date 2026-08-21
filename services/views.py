from django.db.models import Avg, Count
from django.views.generic import DetailView, ListView, TemplateView

from reviews.models import Review
from .models import PriceItem, Service


class ServiceListView(ListView):
    model = Service
    context_object_name = "services"
    template_name = "services/service_list.html"
    queryset = Service.objects.filter(is_published=True).order_by("sort_order")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["seo_title"] = "Услуги прочистки канализации и сантехника в Омске"
        context["seo_description"] = "Гидродинамическая и механическая прочистка, видеоинспекция труб, сантехник на дом и отогрев канализации в Омске."
        return context


class ServiceDetailView(DetailView):
    model = Service
    context_object_name = "service"
    template_name = "services/service_detail.html"
    slug_field = "slug"
    queryset = Service.objects.filter(is_published=True)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        service = self.object
        context["related_services"] = Service.objects.filter(is_published=True).exclude(pk=service.pk).order_by("sort_order")[:3]
        context["seo_title"] = service.seo_title or service.hero_title
        context["seo_description"] = service.seo_description or service.short_description
        context["service_faqs"] = service.faqs.filter(is_published=True)
        stats = Review.objects.filter(is_published=True).aggregate(avg=Avg("rating"), count=Count("id"))
        context["review_avg"] = round(stats["avg"], 1) if stats["avg"] else None
        context["review_count"] = stats["count"]
        return context


class PricesView(TemplateView):
    template_name = "services/prices.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["prices"] = PriceItem.objects.filter(is_published=True).order_by("sort_order")
        context["seo_title"] = "Цены на прочистку канализации и сантехнические работы в Омске"
        context["seo_description"] = "Ориентировочная стоимость прочистки канализации, видеоинспекции, отогрева труб и вызова сантехника в Омске."
        return context

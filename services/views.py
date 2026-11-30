from django.db.models import Case, IntegerField, When
from django.http import HttpResponsePermanentRedirect
from django.views.generic import DetailView, ListView, TemplateView

from core.seo import public_url

from .models import PriceItem, Service
from .pricing import attach_service_prices, service_description_with_price
from .winter_content import WINTER_CONTENT


_WINTER_SERVICE_SLUGS = (
    "otogrev-kanalizacii",
    "otogrev-vodoprovoda-parogeneratorom",
    "otogrev-livnevoy-kanalizacii",
)
_DIAGNOSTICS_SLUG = "videoinspetsiya-kanalizacionnyh-trub"
_HYDRO_SLUG = "gidrodinamicheskaya-prochistka"
_MECHANICAL_SLUG = "mekhanicheskaya-prochistka"
_PLUMBING_SLUG = "santehnik-v-kvartire"
_RELATED_SERVICE_SLUGS = {
    _HYDRO_SLUG: (_MECHANICAL_SLUG, _DIAGNOSTICS_SLUG, _PLUMBING_SLUG),
    _MECHANICAL_SLUG: (_HYDRO_SLUG, _DIAGNOSTICS_SLUG, _PLUMBING_SLUG),
    _DIAGNOSTICS_SLUG: (_HYDRO_SLUG, _MECHANICAL_SLUG, _PLUMBING_SLUG),
    _PLUMBING_SLUG: (_MECHANICAL_SLUG, _HYDRO_SLUG, _DIAGNOSTICS_SLUG),
}


class ServiceListView(ListView):
    model = Service
    context_object_name = "services"
    template_name = "services/service_list.html"
    queryset = Service.objects.filter(is_published=True).order_by("sort_order")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        attach_service_prices(context["services"])
        context["seo_title"] = "Отогрев труб, прочистка канализации и сантехник в Омске"
        context["seo_description"] = "Отогрев и разморозка водопровода, канализации и ливнёвки в Омске. Гидродинамическая и механическая прочистка, видеоинспекция и вызов сантехника."
        return context


class ServiceDetailView(DetailView):
    model = Service
    context_object_name = "service"
    template_name = "services/service_detail.html"
    slug_field = "slug"
    queryset = Service.objects.filter(is_published=True)

    def get(self, request, *args, **kwargs):
        self.object = self.get_object()
        canonical_path = self.object.get_absolute_url()
        # MySQL can match differently cased slugs under a case-insensitive
        # collation. Redirect only after the published object has been resolved.
        if request.path != canonical_path:
            query = request.META.get("QUERY_STRING", "")
            target = canonical_path + (f"?{query}" if query else "")
            return HttpResponsePermanentRedirect(target)
        return self.render_to_response(self.get_context_data(object=self.object))

    def get_related_services(self):
        service = self.object
        candidates = Service.objects.filter(is_published=True).exclude(pk=service.pk)
        if service.slug in _WINTER_SERVICE_SLUGS:
            preferred_slugs = _WINTER_SERVICE_SLUGS + (_DIAGNOSTICS_SLUG, _HYDRO_SLUG, _MECHANICAL_SLUG)
        else:
            preferred_slugs = _RELATED_SERVICE_SLUGS.get(service.slug, ())
        if preferred_slugs:
            priority = Case(
                *(When(slug=slug, then=position) for position, slug in enumerate(preferred_slugs)),
                default=len(preferred_slugs),
                output_field=IntegerField(),
            )
            return candidates.order_by(priority, "sort_order", "pk")[:3]
        return candidates.order_by("sort_order", "pk")[:3]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        service = self.object
        context["related_services"] = self.get_related_services()
        attach_service_prices([service, *context["related_services"]])
        context["price_item"] = service.price_item
        context["canonical_url"] = public_url(service.get_absolute_url())
        context["seo_title"] = service.seo_title or service.hero_title
        context["seo_description"] = service_description_with_price(service)
        context["service_faqs"] = service.faqs.filter(is_published=True)
        context["winter_guide"] = WINTER_CONTENT.get(service.slug)
        return context


class PricesView(TemplateView):
    template_name = "services/prices.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["prices"] = PriceItem.objects.filter(is_published=True).order_by("sort_order")
        context["seo_title"] = "Цены на отогрев труб и прочистку канализации в Омске"
        context["seo_description"] = "Стартовые цены на отогрев и разморозку водопровода, канализации и ливнёвки в Омске, прочистку труб, видеоинспекцию и вызов сантехника."
        return context

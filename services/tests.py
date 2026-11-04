import json
import re

from django.test import TestCase
from django.urls import reverse

from .models import PriceItem, Service, ServiceFAQ, ServiceFeature


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_service(slug="test-service", is_published=True, sort_order=100):
    return Service.objects.create(
        title="Тестовая услуга",
        slug=slug,
        short_description="Краткое описание",
        full_description="Полное описание",
        hero_title="Заголовок",
        hero_subtitle="Подзаголовок",
        is_published=is_published,
        sort_order=sort_order,
    )


def make_price(title="Прочистка", price=1500, is_published=True, sort_order=100):
    return PriceItem.objects.create(
        title=title,
        price_from=price,
        is_published=is_published,
        sort_order=sort_order,
    )


# ---------------------------------------------------------------------------
# Service model
# ---------------------------------------------------------------------------

class ServiceModelTest(TestCase):
    def test_str(self):
        svc = make_service()
        self.assertEqual(str(svc), "Тестовая услуга")

    def test_get_absolute_url(self):
        svc = make_service(slug="gidrodinamika")
        self.assertEqual(svc.get_absolute_url(), "/gidrodinamika/")

    def test_ordering_by_sort_order(self):
        make_service(slug="b", sort_order=200)
        make_service(slug="a", sort_order=50)
        slugs = list(Service.objects.values_list("slug", flat=True))
        self.assertEqual(slugs, ["a", "b"])


class ServiceFeatureModelTest(TestCase):
    def test_str(self):
        svc = make_service()
        feat = ServiceFeature.objects.create(service=svc, text="Быстро и надёжно")
        self.assertEqual(str(feat), "Быстро и надёжно")

    def test_cascade_delete_with_service(self):
        svc = make_service()
        ServiceFeature.objects.create(service=svc, text="Фича")
        svc.delete()
        self.assertEqual(ServiceFeature.objects.count(), 0)


class ServiceFAQModelTest(TestCase):
    def test_str(self):
        svc = make_service()
        faq = ServiceFAQ.objects.create(service=svc, question="Сколько стоит?", answer="Звоните")
        self.assertEqual(str(faq), "Сколько стоит?")

    def test_global_faq_has_no_service(self):
        faq = ServiceFAQ.objects.create(service=None, question="Как работаете?", answer="24/7")
        self.assertIsNone(faq.service)

    def test_unpublished_faq(self):
        faq = ServiceFAQ.objects.create(
            question="Вопрос", answer="Ответ", is_published=False
        )
        self.assertFalse(faq.is_published)


class PriceItemModelTest(TestCase):
    def test_str(self):
        item = make_price(title="Механическая прочистка")
        self.assertEqual(str(item), "Механическая прочистка")

    def test_ordering_by_sort_order(self):
        make_price(title="Б", sort_order=200)
        make_price(title="А", sort_order=50)
        titles = list(PriceItem.objects.values_list("title", flat=True))
        self.assertEqual(titles[0], "А")


# ---------------------------------------------------------------------------
# published_services context processor
# ---------------------------------------------------------------------------

class PublishedServicesContextProcessorTest(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def test_nav_services_in_context(self):
        make_service(slug="s1", is_published=True)
        response = self.client.get(reverse("home"))
        self.assertIn("nav_services", response.context)

    def test_nav_services_excludes_unpublished(self):
        make_service(slug="pub", is_published=True)
        make_service(slug="hidden", is_published=False)
        response = self.client.get(reverse("home"))
        slugs = [s.slug for s in response.context["nav_services"]]
        self.assertIn("pub", slugs)
        self.assertNotIn("hidden", slugs)

    def test_nav_services_at_most_8(self):
        for i in range(10):
            make_service(slug=f"svc-{i}", sort_order=i)
        response = self.client.get(reverse("home"))
        self.assertLessEqual(len(response.context["nav_services"]), 8)


# ---------------------------------------------------------------------------
# ServiceListView
# ---------------------------------------------------------------------------

class ServiceListViewTest(TestCase):
    def test_returns_200(self):
        response = self.client.get(reverse("services:list"))
        self.assertEqual(response.status_code, 200)

    def test_uses_correct_template(self):
        response = self.client.get(reverse("services:list"))
        self.assertTemplateUsed(response, "services/service_list.html")

    def test_only_published_in_context(self):
        make_service(slug="pub", is_published=True)
        make_service(slug="hidden", is_published=False)
        response = self.client.get(reverse("services:list"))
        slugs = list(response.context["services"].values_list("slug", flat=True))
        self.assertIn("pub", slugs)
        self.assertNotIn("hidden", slugs)

    def test_seo_context_keys(self):
        response = self.client.get(reverse("services:list"))
        self.assertIn("seo_title", response.context)
        self.assertIn("seo_description", response.context)


# ---------------------------------------------------------------------------
# ServiceDetailView
# ---------------------------------------------------------------------------

class ServiceDetailViewTest(TestCase):
    def setUp(self):
        self.service = make_service(slug="gidro", is_published=True)

    def test_published_service_returns_200(self):
        response = self.client.get(reverse("services:detail", kwargs={"slug": "gidro"}))
        self.assertEqual(response.status_code, 200)

    def test_unpublished_service_returns_404(self):
        make_service(slug="secret", is_published=False)
        response = self.client.get(reverse("services:detail", kwargs={"slug": "secret"}))
        self.assertEqual(response.status_code, 404)

    def test_wrong_slug_returns_404(self):
        response = self.client.get(reverse("services:detail", kwargs={"slug": "nesuschestvuet"}))
        self.assertEqual(response.status_code, 404)

    def test_context_has_related_services(self):
        make_service(slug="other-1")
        make_service(slug="other-2")
        response = self.client.get(reverse("services:detail", kwargs={"slug": "gidro"}))
        self.assertIn("related_services", response.context)

    def test_related_services_excludes_current(self):
        make_service(slug="other")
        response = self.client.get(reverse("services:detail", kwargs={"slug": "gidro"}))
        related_slugs = list(
            response.context["related_services"].values_list("slug", flat=True)
        )
        self.assertNotIn("gidro", related_slugs)

    def test_seo_title_falls_back_to_hero_title(self):
        """Если seo_title пустой — используется hero_title."""
        svc = Service.objects.get(slug="gidro")
        svc.seo_title = ""
        svc.hero_title = "Мой заголовок"
        svc.save()
        response = self.client.get(reverse("services:detail", kwargs={"slug": "gidro"}))
        self.assertEqual(response.context["seo_title"], "Мой заголовок")

    def test_seo_title_uses_seo_field_when_set(self):
        svc = Service.objects.get(slug="gidro")
        svc.seo_title = "SEO заголовок"
        svc.save()
        response = self.client.get(reverse("services:detail", kwargs={"slug": "gidro"}))
        self.assertEqual(response.context["seo_title"], "SEO заголовок")

    def test_uses_correct_template(self):
        response = self.client.get(reverse("services:detail", kwargs={"slug": "gidro"}))
        self.assertTemplateUsed(response, "services/service_detail.html")

    def test_service_schema_does_not_claim_company_reviews(self):
        from reviews.models import Review

        Review.objects.create(name="Клиент", text="Отзыв о компании", rating=4, is_published=True)
        response = self.client.get(self.service.get_absolute_url())
        blocks = re.findall(
            r'<script type="application/ld\+json">(.*?)</script>',
            response.content.decode(),
            flags=re.DOTALL,
        )
        schemas = [json.loads(block) for block in blocks]
        service_schema = next(schema for schema in schemas if schema.get("@type") == "Service")
        self.assertEqual(service_schema["name"], self.service.title)
        self.assertNotIn("aggregateRating", service_schema)


# ---------------------------------------------------------------------------
# PricesView
# ---------------------------------------------------------------------------

class PricesViewTest(TestCase):
    def test_returns_200(self):
        response = self.client.get(reverse("services:prices"))
        self.assertEqual(response.status_code, 200)

    def test_uses_correct_template(self):
        response = self.client.get(reverse("services:prices"))
        self.assertTemplateUsed(response, "services/prices.html")

    def test_only_published_prices_in_context(self):
        make_price(title="Видимая", is_published=True)
        make_price(title="Скрытая", is_published=False)
        response = self.client.get(reverse("services:prices"))
        titles = list(response.context["prices"].values_list("title", flat=True))
        self.assertIn("Видимая", titles)
        self.assertNotIn("Скрытая", titles)

    def test_seo_context_keys(self):
        response = self.client.get(reverse("services:prices"))
        self.assertIn("seo_title", response.context)
        self.assertIn("seo_description", response.context)

    def test_prices_page_renders_dogovornaya(self):
        make_price(title="Прочистка", price=1500, is_published=True)
        response = self.client.get(reverse("services:prices"))
        self.assertContains(response, "Договорная")

    def test_prices_page_no_raw_amounts(self):
        """Страница цен не должна показывать числа цен — только 'Договорная'."""
        make_price(title="Прочистка", price=1500, is_published=True)
        response = self.client.get(reverse("services:prices"))
        self.assertNotContains(response, "1 500")
        self.assertNotContains(response, "1500 ₽")
        self.assertNotContains(response, "от 1500")

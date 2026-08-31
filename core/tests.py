import time

from django.core import signing
from django.test import RequestFactory, TestCase
from django.urls import reverse

from .context_processors import _opening_hours_label, site_settings as site_settings_processor
from .forms import HoneypotFormMixin
from .models import SiteSettings
from .sitemaps import ServiceSitemap, StaticViewSitemap


def _form_time():
    return signing.dumps(time.time() - 10)


# ---------------------------------------------------------------------------
# SiteSettings model
# ---------------------------------------------------------------------------

class SiteSettingsModelTest(TestCase):
    def test_load_creates_singleton_when_empty(self):
        """load() создаёт запись, если ни одной нет."""
        self.assertEqual(SiteSettings.objects.count(), 0)
        obj = SiteSettings.load()
        self.assertIsNotNone(obj.pk)
        self.assertEqual(SiteSettings.objects.count(), 1)

    def test_load_returns_existing_singleton(self):
        """load() возвращает уже существующую запись, не создаёт новую."""
        first = SiteSettings.objects.create(company_name="Тест")
        second = SiteSettings.load()
        self.assertEqual(first.pk, second.pk)
        self.assertEqual(SiteSettings.objects.count(), 1)

    def test_str_returns_company_name(self):
        obj = SiteSettings.objects.create(company_name="Омск Канал")
        self.assertEqual(str(obj), "Омск Канал")

    def test_default_company_name(self):
        obj = SiteSettings.objects.create()
        self.assertEqual(obj.company_name, "АкваГидроСервис")

    def test_default_work_time_no_24_7(self):
        obj = SiteSettings.objects.create()
        self.assertNotIn("24/7", obj.work_time)

    def test_default_contact_details(self):
        obj = SiteSettings.objects.create()
        self.assertEqual(obj.address, "г. Омск, ул. Комбинатская, д. 12")
        self.assertEqual(obj.email, "Salkusan1985@gmail.com")

    def test_avito_link_blank_by_default(self):
        obj = SiteSettings.objects.create()
        self.assertEqual(obj.avito_link, "")


# ---------------------------------------------------------------------------
# HoneypotFormMixin
# ---------------------------------------------------------------------------

class _ConcreteHoneypotForm(HoneypotFormMixin):
    pass


class HoneypotFormMixinTest(TestCase):
    def test_clean_website_empty_is_valid(self):
        form = _ConcreteHoneypotForm(data={"website": "", "form_time": _form_time()})
        self.assertTrue(form.is_valid())

    def test_clean_website_filled_is_invalid(self):
        """Если бот заполнил honeypot-поле — форма невалидна."""
        form = _ConcreteHoneypotForm(data={"website": "http://spam.example.com", "form_time": _form_time()})
        self.assertFalse(form.is_valid())
        self.assertIn("website", form.errors)

    def test_form_time_missing_is_invalid(self):
        form = _ConcreteHoneypotForm(data={"website": "", "form_time": ""})
        self.assertFalse(form.is_valid())
        self.assertIn("form_time", form.errors)

    def test_form_time_too_fast_is_invalid(self):
        token = signing.dumps(time.time())  # только что создан — меньше 3 секунд
        form = _ConcreteHoneypotForm(data={"website": "", "form_time": token})
        self.assertFalse(form.is_valid())
        self.assertIn("form_time", form.errors)

    def test_form_time_tampered_is_invalid(self):
        form = _ConcreteHoneypotForm(data={"website": "", "form_time": "bad:token:value"})
        self.assertFalse(form.is_valid())
        self.assertIn("form_time", form.errors)


# ---------------------------------------------------------------------------
# site_settings context processor
# ---------------------------------------------------------------------------

class SiteSettingsContextProcessorTest(TestCase):
    def setUp(self):
        self.factory = RequestFactory()
        self.request = self.factory.get("/")

    def test_returns_site_settings_key(self):
        ctx = site_settings_processor(self.request)
        self.assertIn("site_settings", ctx)

    def test_returns_phone_href_key(self):
        ctx = site_settings_processor(self.request)
        self.assertIn("phone_href", ctx)
        self.assertTrue(ctx["phone_href"].startswith("tel:"))

    def test_phone_starting_with_8_normalized_to_plus7(self):
        SiteSettings.objects.create(phone="8 (3812) 20-20-20")
        ctx = site_settings_processor(self.request)
        self.assertTrue(ctx["phone_href"].startswith("tel:+7"))

    def test_phone_starting_with_plus7_unchanged(self):
        SiteSettings.objects.create(phone="+7 (3812) 20-20-20")
        ctx = site_settings_processor(self.request)
        self.assertIn("+7", ctx["phone_href"])

    def test_opening_hours_label_formats_daily_schema(self):
        self.assertEqual(
            _opening_hours_label("Mo-Su 08:00-22:00", "Запасной текст"),
            "Ежедневно 08:00–22:00",
        )

    def test_opening_hours_label_uses_fallback_for_custom_schema(self):
        self.assertEqual(
            _opening_hours_label("Mo-Fr 09:00-18:00", "По будням"),
            "По будням",
        )


# ---------------------------------------------------------------------------
# HomeView
# ---------------------------------------------------------------------------

class HomeViewTest(TestCase):
    def test_home_returns_200(self):
        response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)

    def test_home_contains_search_verification_tags(self):
        response = self.client.get(reverse("home"))
        self.assertContains(
            response,
            '<meta name="yandex-verification" content="78488bc349fd8cd3">',
        )
        self.assertContains(
            response,
            '<meta name="google-site-verification" '
            'content="NsLzDYK78HwGx_ORRBlgUcAo-kxr203IO9FAw2RcBRY">',
        )

    def test_home_context_keys_present(self):
        response = self.client.get(reverse("home"))
        for key in ("services", "reviews", "faqs", "prices", "seo_title", "seo_description"):
            self.assertIn(key, response.context)

    def test_home_uses_correct_template(self):
        response = self.client.get(reverse("home"))
        self.assertTemplateUsed(response, "core/home.html")

    def test_home_seo_title_no_24_7(self):
        response = self.client.get(reverse("home"))
        self.assertNotIn("24/7", response.context["seo_title"])

    def test_home_h1_contains_ustranenie_zasorov(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, "устранение засоров")


# ---------------------------------------------------------------------------
# avito_link — условный рендер
# ---------------------------------------------------------------------------

class AvitoLinkRenderTest(TestCase):
    def test_avito_link_shown_when_set(self):
        SiteSettings.objects.create(avito_link="https://www.avito.ru/test")
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Мы на Авито")
        self.assertContains(response, "avito.ru/test")

    def test_avito_link_hidden_when_empty(self):
        SiteSettings.objects.create(avito_link="")
        response = self.client.get(reverse("home"))
        self.assertNotContains(response, "Мы на Авито")

    def test_avito_link_on_contacts_page(self):
        SiteSettings.objects.create(avito_link="https://www.avito.ru/test")
        response = self.client.get(reverse("pages:contacts"))
        self.assertContains(response, "avito.ru/test")


class ContactDetailsRenderTest(TestCase):
    def test_contacts_page_shows_address_and_email(self):
        response = self.client.get(reverse("pages:contacts"))
        self.assertContains(response, "Адрес:")
        self.assertContains(response, "г. Омск, ул. Комбинатская, д. 12")
        self.assertContains(response, "Salkusan1985@gmail.com")

    def test_footer_shows_address_and_email(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, "г. Омск, ул. Комбинатская, д. 12")
        self.assertContains(response, 'mailto:Salkusan1985@gmail.com')

    def test_local_business_schema_has_email_and_no_stale_geo(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, '"email":"Salkusan1985@gmail.com"')
        self.assertNotContains(response, '"geo"')


# ---------------------------------------------------------------------------
# RobotsTxtView
# ---------------------------------------------------------------------------

class RobotsTxtViewTest(TestCase):
    def test_robots_txt_returns_200(self):
        response = self.client.get(reverse("robots"))
        self.assertEqual(response.status_code, 200)

    def test_robots_txt_content_type(self):
        response = self.client.get(reverse("robots"))
        self.assertIn("text/plain", response["Content-Type"])

    def test_robots_txt_contains_sitemap(self):
        response = self.client.get(reverse("robots"))
        self.assertIn(b"Sitemap:", response.content)

    def test_robots_txt_allows_all(self):
        response = self.client.get(reverse("robots"))
        self.assertIn(b"Allow: /", response.content)


# ---------------------------------------------------------------------------
# custom_404 handler
# ---------------------------------------------------------------------------

class Custom404Test(TestCase):
    def test_404_response_status(self):
        response = self.client.get("/nesuschestvuuschaya-stranica-xyz/")
        self.assertEqual(response.status_code, 404)


# ---------------------------------------------------------------------------
# Sitemaps
# ---------------------------------------------------------------------------

class StaticViewSitemapTest(TestCase):
    def test_items_returns_named_urls(self):
        sitemap = StaticViewSitemap()
        items = sitemap.items()
        self.assertIn("home", items)
        self.assertIn("services:list", items)
        self.assertIn("reviews:list", items)

    def test_location_returns_valid_path(self):
        sitemap = StaticViewSitemap()
        location = sitemap.location("home")
        self.assertEqual(location, "/")


class ServiceSitemapTest(TestCase):
    def _make_service(self, slug, is_published=True):
        from services.models import Service
        return Service.objects.create(
            title="Тест",
            slug=slug,
            short_description="Краткое",
            full_description="Полное",
            hero_title="Заголовок",
            hero_subtitle="Подзаголовок",
            is_published=is_published,
        )

    def test_items_returns_only_published_services(self):
        self._make_service("published-1", is_published=True)
        self._make_service("unpublished-1", is_published=False)
        sitemap = ServiceSitemap()
        pks = list(sitemap.items().values_list("pk", flat=True))
        from services.models import Service
        self.assertEqual(len(pks), Service.objects.filter(is_published=True).count())

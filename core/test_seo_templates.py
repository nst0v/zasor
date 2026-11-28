import json
import re
import time
from html.parser import HTMLParser
from unittest.mock import patch

from django.core import signing
from django.test import TestCase, override_settings

from core.models import SiteSettings
from reviews.models import Review
from services.models import JobExample, Service, ServiceFAQ


class PageParser(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.schemas = []
        self.meta = {}
        self.ids = []
        self.canonicals = []
        self.json_script = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if tag == "meta":
            self.meta[attrs.get("name", attrs.get("property"))] = attrs.get("content")
        if tag == "link" and attrs.get("rel") == "canonical":
            self.canonicals.append(attrs["href"])
        if tag == "script" and attrs.get("type") == "application/ld+json":
            self.json_script = ""

    def handle_data(self, data):
        if self.json_script is not None:
            self.json_script += data

    def handle_endtag(self, tag):
        if tag == "script" and self.json_script is not None:
            self.schemas.append(json.loads(self.json_script))
            self.json_script = None


@override_settings(PUBLIC_SITE_URL="https://xn--80aafbeghwdm3cxacme.xn--p1ai")
class SeoRenderingTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.site = SiteSettings.objects.create(company_name='Аква "Сервис" & партнёры')
        cls.service = Service.objects.create(
            title='Промывка "труб" & диагностика', slug="prochistka",
            short_description="Описание услуги", full_description="Полное описание услуги",
            hero_title="Прочистка в Омске", hero_subtitle="Выезд мастера",
        )
        cls.faq = ServiceFAQ.objects.create(
            service=cls.service, question='Что значит "промывка"?',
            answer="Камера O'Reilly <проверка> & </script> без HTML-инъекций.",
        )
        ServiceFAQ.objects.create(
            service=cls.service, question="Скрытый FAQ", answer="Скрытый ответ", is_published=False,
        )

    def page(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return response, PageParser(response.content.decode())

    def test_schema_strings_round_trip_and_provider_resolves(self):
        response, page = self.page(self.service.get_absolute_url())
        business = next(s for s in page.schemas if s["@type"] == "Plumber")
        service = next(s for s in page.schemas if s["@type"] == "Service")
        faq = next(s for s in page.schemas if s["@type"] == "FAQPage")
        self.assertEqual(business["name"], self.site.company_name)
        self.assertEqual(service["name"], self.service.title)
        self.assertEqual(service["provider"]["@id"], business["@id"])
        self.assertEqual(len(faq["mainEntity"]), 1)
        self.assertEqual(faq["mainEntity"][0]["acceptedAnswer"]["text"], self.faq.answer)
        self.assertNotContains(response, "Скрытый FAQ")
        self.assertNotIn("aggregateRating", service)

    def test_static_page_breadcrumbs_link_to_clean_canonical(self):
        response, page = self.page("/kontakty/?etext=sample&utm_source=test")
        crumbs = next(s for s in page.schemas if s["@type"] == "BreadcrumbList")
        self.assertEqual([c["name"] for c in crumbs["itemListElement"]], ["Главная", "Контакты"])
        self.assertEqual(crumbs["itemListElement"][-1]["item"], page.canonicals[0])
        self.assertContains(response, 'aria-current="page"')

    def test_og_url_matches_canonical_and_preview_is_absolute(self):
        _, page = self.page("/?utm_source=direct&yclid=123&etext=sample")
        self.assertEqual(page.canonicals, ["https://xn--80aafbeghwdm3cxacme.xn--p1ai/"])
        self.assertEqual(page.meta["og:url"], page.canonicals[0])
        self.assertEqual(page.meta["twitter:card"], "summary_large_image")
        self.assertTrue(page.meta["og:image"].startswith(page.canonicals[0] + "static/"))
        self.assertEqual(page.meta["og:image"], page.meta["twitter:image"])

    def test_reviews_last_page_has_numeric_canonical_and_unique_metadata(self):
        Review.objects.bulk_create([
            Review(name=f"Клиент {i}", text="Отзыв", rating=5, is_published=True)
            for i in range(9)
        ])
        _, first = self.page("/otzyvy/")
        response, last = self.page("/otzyvy/?page=last&utm_source=test")
        self.assertEqual(last.canonicals, ["https://xn--80aafbeghwdm3cxacme.xn--p1ai/otzyvy/?page=2"])
        self.assertEqual(last.meta["og:url"], last.canonicals[0])
        self.assertNotEqual(first.meta["description"], last.meta["description"])
        self.assertContains(response, "Отзывы — страница 2")

    def test_missing_media_file_does_not_break_html_rendering(self):
        self.service.image = "services/missing-test-image.webp"
        self.service.save()
        JobExample.objects.create(title="Пример", description="Описание", image="examples/missing-test-image.webp")
        self.page("/")
        self.page(self.service.get_absolute_url())

    def test_fallback_form_has_unique_ids_and_valid_antispam_token(self):
        response, page = self.page("/")
        self.assertEqual(len(page.ids), len(set(page.ids)))
        noscript = next(block for block in re.findall(r"<noscript>(.*?)</noscript>", response.content.decode(), re.S) if 'name="form_time"' in block)
        token = re.search(r'name="form_time" value="([^"]+)"', noscript).group(1)
        self.assertIsInstance(signing.loads(token), float)
        self.assertIn('action="/zayavka/" method="post"', noscript)
        self.assertIn('name="consent" required', noscript)

    @patch("leads.views.send_notification")
    def test_fallback_post_saves_lead_and_redirects_to_visible_form(self, notify):
        # Local test database only: verify server-side processing without AJAX.
        response = self.client.post("/zayavka/", {
            "name": "Тест", "phone": "+7 900 000 00 00", "consent": "on",
            "form_time": signing.dumps(time.time() - 10), "website": "",
            "source_page": "/kontakty/", "next": "/kontakty/#request-without-js",
        })
        self.assertRedirects(response, "/kontakty/#request-without-js")
        from leads.models import Lead
        self.assertEqual(Lead.objects.count(), 1)
        notify.assert_called_once()

import json
import os
from pathlib import Path
import runpy
from unittest.mock import patch
from xml.etree import ElementTree

from django.core.exceptions import ImproperlyConfigured
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import resolve

from reviews.models import Review
from services.models import Service

from .models import SiteSettings
from .seo import canonical_url, json_ld


ORIGIN = "https://xn--80aafbeghwdm3cxacme.xn--p1ai"
HOST = "xn--80aafbeghwdm3cxacme.xn--p1ai"


class PublicSiteSettingsTest(SimpleTestCase):
    def load_settings(self, **environment):
        values = {"DEBUG": "True"}
        values.update(environment)
        with patch.dict(os.environ, values, clear=True), patch("environ.Env.read_env"):
            return runpy.run_path(str(Path(__file__).resolve().parents[1] / "config" / "settings.py"))

    def test_default_public_origin_is_stable(self):
        self.assertEqual(self.load_settings()["PUBLIC_SITE_URL"], ORIGIN)

    def test_mysql_keeps_unicode_and_strict_mode(self):
        database = self.load_settings(DATABASE_URL="mysql://example:example@localhost/example")["DATABASES"]["default"]
        self.assertEqual(database["OPTIONS"]["charset"], "utf8mb4")
        self.assertEqual(database["OPTIONS"]["init_command"], "SET sql_mode='STRICT_TRANS_TABLES'")

    def test_unicode_hostname_and_default_port_are_normalized(self):
        settings = self.load_settings(PUBLIC_SITE_URL="https://аквагидросервис.рф:443/")
        self.assertEqual(settings["PUBLIC_SITE_URL"], ORIGIN)

    def test_invalid_public_origins_are_rejected(self):
        for value in ("http://example.com", "https://example.com/path", "https://example.com?tag=1",
                      "https://user:secret@example.com", "https://example.com:invalid", "https://[invalid"):
            with self.subTest(value=value), self.assertRaises(ImproperlyConfigured):
                self.load_settings(PUBLIC_SITE_URL=value)


@override_settings(PUBLIC_SITE_URL=ORIGIN, ALLOWED_HOSTS=["testserver", HOST, "www." + HOST])
class PublicSeoTest(TestCase):
    def test_local_requests_work_without_redirecting_to_production(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["canonical_url"], ORIGIN + "/")

    def test_www_http_and_missing_slash_are_consolidated_in_one_hop(self):
        response = self.client.get(
            "/uslugi?utm_source=yandex&yclid=123&etext=456", HTTP_HOST="www." + HOST
        )
        self.assertEqual(response.status_code, 301)
        self.assertEqual(
            response["Location"], ORIGIN + "/uslugi/?utm_source=yandex&yclid=123&etext=456"
        )

    def test_https_canonical_origin_does_not_redirect(self):
        response = self.client.get("/", HTTP_HOST=HOST, secure=True)
        self.assertEqual(response.status_code, 200)

    def test_internal_http_health_check_on_canonical_host_does_not_redirect(self):
        response = self.client.get("/", HTTP_HOST=HOST)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["canonical_url"], ORIGIN + "/")

    def test_default_https_port_is_removed(self):
        response = self.client.get("/", HTTP_HOST=HOST + ":443", secure=True)
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response["Location"], ORIGIN + "/")

    def test_tracking_parameters_do_not_enter_canonical(self):
        response = self.client.get("/?etext=123&utm_source=yandex&yclid=456")
        self.assertEqual(response.context["canonical_url"], ORIGIN + "/")
        self.assertEqual(self.client.session["lead_advertising_source"]["yclid"], "456")

    def test_review_pages_have_individual_canonical_urls(self):
        for number in range(9):
            Review.objects.create(name=f"Клиент {number}", text="Отзыв клиента", is_published=True)
        response = self.client.get("/otzyvy/?page=2&utm_source=yandex")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["canonical_url"], ORIGIN + "/otzyvy/?page=2")
        first = self.client.get("/otzyvy/?page=1")
        self.assertEqual(first.context["canonical_url"], ORIGIN + "/otzyvy/")

    def test_robots_discovery_is_independent_of_request_host(self):
        response = self.client.get("/robots.txt")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f"Sitemap: {ORIGIN}/sitemap.xml")
        self.assertContains(response, "Disallow: /admin/")
        self.assertContains(response, "Disallow: /zayavka/")
        self.assertContains(response, "&etext /")
        self.assertNotContains(response, "Disallow: /*?")
        self.assertNotContains(response, "&page")

    def test_sitemap_uses_only_public_https_urls_and_published_services(self):
        for slug, published in (("published-service", True), ("draft-service", False)):
            Service.objects.create(
                title="Услуга", slug=slug, short_description="Кратко", full_description="Полное описание",
                hero_title="Услуга в Омске", hero_subtitle="Описание", is_published=published,
            )
        response = self.client.get("/sitemap.xml")
        self.assertEqual(response.status_code, 200)
        root = ElementTree.fromstring(response.content)
        urls = [element.text for element in root.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
        self.assertTrue(all(url.startswith(ORIGIN + "/") for url in urls))
        self.assertIn(ORIGIN + "/published-service/", urls)
        self.assertNotIn(ORIGIN + "/draft-service/", urls)
        self.assertNotIn(ORIGIN + "/zayavka/", urls)

    @override_settings(DEBUG=False)
    def test_404_has_distinct_metadata_and_noindex(self):
        response = self.client.get("/does-not-exist/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response["X-Robots-Tag"], "noindex, follow")
        self.assertEqual(response.context["seo_title"], "Страница не найдена — АкваГидроСервис, Омск")
        self.assertTrue(response.context["seo_noindex"])

    def test_admin_and_form_action_are_noindex(self):
        for url in ("/admin/login/", "/zayavka/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")

    def test_lead_post_is_not_redirected_by_host_normalization(self):
        response = self.client.post(
            "/zayavka/", {}, HTTP_HOST="www." + HOST, HTTP_X_REQUESTED_WITH="XMLHttpRequest"
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")

    def test_business_schema_is_valid_for_quotes_and_script_delimiters(self):
        company = 'ООО "Аква" </script> & компания'
        SiteSettings.objects.create(company_name=company)
        response = self.client.get("/")
        encoded = response.context["local_business_json"]
        business = json.loads(encoded)
        self.assertEqual(business["name"], company)
        self.assertEqual(business["url"], ORIGIN + "/")
        self.assertEqual(business["@id"], ORIGIN + "/#organization")
        self.assertNotIn("</script>", encoded)

    def test_canonical_handles_an_unreasonably_long_page_parameter(self):
        request = RequestFactory().get("/otzyvy/", {"page": "9" * 5000})
        request.resolver_match = resolve("/otzyvy/")
        self.assertEqual(canonical_url(request), ORIGIN + "/otzyvy/")

    def test_json_serializer_keeps_apostrophes_valid_and_escapes_html(self):
        value = {"text": "O'Brien </script><script>alert(1)</script>"}
        encoded = json_ld(value)
        self.assertEqual(json.loads(encoded), value)
        self.assertNotIn("<", encoded)

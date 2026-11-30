"""Integration checks for winter landing pages and homepage service selection."""

import json
import re
from html.parser import HTMLParser
from io import StringIO

from django.core.management import call_command
from django.db.models import QuerySet
from django.test import TestCase, override_settings

from .models import PriceItem, Service, ServiceFAQ
from .winter_content import WINTER_CONTENT, WINTER_SERVICE_SLUGS


ORIGIN = "https://xn--80aafbeghwdm3cxacme.xn--p1ai"
SERVICE_ROWS = (
    ("mekhanicheskaya-prochistka", "Механическая прочистка засора", 3000, "за работу"),
    ("gidrodinamicheskaya-prochistka", "Гидродинамическая промывка", 200, "за погонный метр"),
    ("videoinspetsiya-kanalizacionnyh-trub", "Видеоинспекция труб", 6000, "за диагностику"),
    ("santehnik-v-kvartire", "Вызов сантехника", 3000, "за работу"),
    ("otogrev-kanalizacii", "Отогрев канализации", 500, "за погонный метр"),
    ("otogrev-vodoprovoda-parogeneratorom", "Отогрев водопровода парогенератором", 6000, "за работу"),
    ("otogrev-livnevoy-kanalizacii", "Отогрев ливневой канализации", 500, "за погонный метр"),
)


class FaqParser(HTMLParser):
    """Read the questions and answers a visitor can expand on a service page."""

    def __init__(self, html):
        super().__init__()
        self.questions = []
        self.answers = []
        self.in_details = False
        self.capture = None
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "details":
            self.in_details = True
        elif self.in_details and tag in {"summary", "p"}:
            self.capture = []

    def handle_data(self, data):
        if self.capture is not None:
            self.capture.append(data)

    def handle_endtag(self, tag):
        if self.in_details and tag in {"summary", "p"} and self.capture is not None:
            target = self.questions if tag == "summary" else self.answers
            target.append("".join(self.capture))
            self.capture = None
        elif tag == "details":
            self.in_details = False


@override_settings(PUBLIC_SITE_URL=ORIGIN)
class WinterPagesIntegrationTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        for position, (slug, title, amount, unit) in enumerate(SERVICE_ROWS):
            service = Service.objects.create(
                slug=slug, title=title, short_description="Описание услуги",
                full_description="Исходное описание работы", hero_title=title,
                hero_subtitle="Выезд мастера", sort_order=position,
            )
            PriceItem.objects.create(
                title=title, price_from=amount, unit=unit, is_negotiable=False,
                sort_order=position,
            )
            if slug in WINTER_SERVICE_SLUGS:
                ServiceFAQ.objects.create(
                    service=service, question="Сколько времени занимает работа?",
                    answer="Исходный общий ответ", sort_order=1,
                )
        call_command("update_winter_content", "--apply", stdout=StringIO())

    def winter_block(self, response):
        self.assertEqual(response.status_code, 200)
        match = re.search(
            r'<section\b[^>]*\bid="otogrev-trub"[^>]*>.*?</section>',
            response.content.decode(), re.S,
        )
        self.assertIsNotNone(match, "The winter service section must be present")
        return match.group()

    def winter_cards(self, response):
        return re.findall(
            r'<article\b[^>]*class="winter-card"[^>]*>(.*?)</article>',
            self.winter_block(response), re.S,
        )

    def test_home_selects_three_winter_services_without_reordering_the_catalog(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIsInstance(response.context["services"], QuerySet)
        self.assertEqual(
            [service.slug for service in response.context["services"]],
            [row[0] for row in SERVICE_ROWS],
        )
        self.assertEqual(
            [service.slug for service in response.context["winter_services"]],
            list(WINTER_SERVICE_SLUGS),
        )
        html = response.content.decode()
        self.assertLess(html.index('id="otogrev-trub"'), html.index("Основные услуги"))

    def test_winter_cards_use_current_prices_units_and_matching_service_ctas(self):
        # The block must read the live tariff, rather than repeat rollout prices.
        water = Service.objects.get(slug=WINTER_SERVICE_SLUGS[0])
        PriceItem.objects.filter(title=water.title).update(price_from=7420)
        response = self.client.get("/")
        cards = self.winter_cards(response)
        self.assertEqual(len(cards), 3)
        for card, slug in zip(cards, WINTER_SERVICE_SLUGS):
            with self.subTest(slug=slug):
                service = Service.objects.get(slug=slug)
                price = PriceItem.objects.get(title=service.title)
                self.assertIn(f'href="{service.get_absolute_url()}"', card)
                self.assertIn(f'class="price-val">от {price.price_from} ₽', card)
                self.assertIn(f'class="price-unit">{price.unit}</span>', card)
                self.assertIn('data-lead-type="service"', card)
                self.assertIn(f'data-lead-service="{service.pk}"', card)
        self.assertNotIn("от 6000 ₽", cards[0])

    def test_hidden_service_and_unpublished_price_do_not_leak_into_winter_cards(self):
        Service.objects.filter(slug=WINTER_SERVICE_SLUGS[0]).update(is_published=False)
        storm = Service.objects.get(slug=WINTER_SERVICE_SLUGS[2])
        PriceItem.objects.filter(title=storm.title).update(is_published=False, price_from=98765)
        response = self.client.get("/")
        cards = self.winter_cards(response)
        self.assertEqual(len(cards), 2)
        self.assertNotIn(f'/{WINTER_SERVICE_SLUGS[0]}/', self.winter_block(response))
        self.assertIn(f'href="{storm.get_absolute_url()}"', cards[1])
        self.assertNotIn('class="price-val"', cards[1])
        self.assertNotIn("98765", self.winter_block(response))
        self.assertIn('class="price-val">от 500 ₽', cards[0])

    def test_winter_section_disappears_when_all_winter_services_are_unpublished(self):
        Service.objects.filter(slug__in=WINTER_SERVICE_SLUGS).update(is_published=False)
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["winter_services"], [])
        self.assertNotContains(response, 'id="otogrev-trub"')

    def test_landing_pages_show_their_guide_and_only_visible_faqs_in_schema(self):
        for slug in WINTER_SERVICE_SLUGS:
            with self.subTest(slug=slug):
                service = Service.objects.get(slug=slug)
                ServiceFAQ.objects.create(
                    service=service, question="Скрытая заметка редактора",
                    answer="Не публиковать", is_published=False,
                )
                response = self.client.get(service.get_absolute_url() + "?utm_source=direct&yclid=123")
                self.assertEqual(response.status_code, 200)
                html = response.content.decode()
                copy = WINTER_CONTENT[slug]
                self.assertContains(response, f'<title>{copy["fields"]["seo_title"]}</title>')
                self.assertContains(response, f'<h1>{copy["fields"]["hero_title"]}</h1>', count=1)
                self.assertContains(
                    response, f'<link rel="canonical" href="{ORIGIN}{service.get_absolute_url()}">', count=1,
                )
                self.assertContains(response, 'class="winter-guide"', count=1)
                for section in copy["sections"]:
                    self.assertContains(response, f'<h2>{section["title"]}</h2>')
                faq_html = FaqParser(html)
                schemas = [json.loads(item) for item in re.findall(
                    r'<script type="application/ld\+json">(.*?)</script>', html, re.S,
                )]
                faq_schema = next(item for item in schemas if item["@type"] == "FAQPage")
                self.assertEqual(len(faq_html.questions), 6)
                self.assertEqual(
                    [(item["name"], item["acceptedAnswer"]["text"]) for item in faq_schema["mainEntity"]],
                    list(zip(faq_html.questions, faq_html.answers)),
                )
                self.assertNotContains(response, "Скрытая заметка редактора")

    def test_nonwinter_services_keep_their_own_content_without_winter_guide(self):
        service = Service.objects.get(slug=SERVICE_ROWS[0][0])
        response = self.client.get(service.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.context["winter_guide"])
        self.assertContains(response, "Исходное описание работы")
        self.assertNotContains(response, 'class="winter-guide"')

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from services.models import PriceItem


class HomePriceUnitsTest(TestCase):
    def setUp(self):
        cache.clear()

    def test_numeric_prices_keep_their_units_in_the_correct_homepage_rows(self):
        items = [
            PriceItem.objects.create(
                title="Гидродинамическая прочистка",
                price_from=200,
                unit="за погонный метр",
                is_negotiable=False,
                is_published=True,
                sort_order=1,
            ),
            PriceItem.objects.create(
                title="Видеоинспекция",
                price_from=500,
                unit="за обследование",
                is_negotiable=False,
                is_published=True,
                sort_order=2,
            ),
        ]

        response = self.client.get(reverse("home"))

        for item in items:
            with self.subTest(title=item.title):
                self.assertContains(
                    response,
                    f'<div class="price-row"><div><h3>{item.title}</h3></div>'
                    '<div style="text-align:right">'
                    f'<strong>от {item.price_from} ₽</strong>'
                    f'<span class="price-unit">{item.unit}</span></div></div>',
                    html=True,
                )

    def test_negotiable_price_keeps_the_existing_label_without_a_numeric_rate(self):
        PriceItem.objects.create(
            title="Договорная услуга",
            price_from=9876,
            unit="за погонный метр",
            is_negotiable=True,
            is_published=True,
        )

        response = self.client.get(reverse("home"))

        self.assertContains(response, "Договорная")
        self.assertNotContains(response, "9876")
        self.assertNotContains(response, '<span class="price-unit">')

from django.db.models import QuerySet
from django.test import SimpleTestCase, TestCase

from .models import PriceItem, Service
from .pricing import attach_service_prices, format_starting_price, service_description_with_price


EXPECTED_MAPPING = (
    ("mekhanicheskaya-prochistka", "Механическая прочистка засора", 3000, "за работу"),
    ("gidrodinamicheskaya-prochistka", "Гидродинамическая промывка", 200, "за погонный метр"),
    ("videoinspetsiya-kanalizacionnyh-trub", "Видеоинспекция труб", 6000, "за диагностику"),
    ("santehnik-v-kvartire", "Вызов сантехника", 3000, "за работу"),
    ("otogrev-kanalizacii", "Отогрев канализации", 500, "за погонный метр"),
    ("otogrev-vodoprovoda-parogeneratorom", "Отогрев водопровода парогенератором", 6000, "за работу"),
    ("otogrev-livnevoy-kanalizacii", "Отогрев ливневой канализации", 500, "за погонный метр"),
)


class StartingPriceTextTest(SimpleTestCase):
    def test_price_is_explicitly_starting_and_keeps_the_actual_unit(self):
        price = PriceItem(price_from=200, is_negotiable=False, unit="за погонный метр")
        self.assertEqual(format_starting_price(price), "от 200 ₽ за погонный метр")

    def test_zero_is_a_real_amount_and_empty_unit_is_supported(self):
        price = PriceItem(price_from=0, is_negotiable=False, unit="")
        self.assertEqual(format_starting_price(price), "от 0 ₽")

    def test_unpublished_negotiable_and_missing_amount_never_expose_old_values(self):
        prices = (
            None,
            PriceItem(price_from=99999, is_negotiable=True),
            PriceItem(price_from=99999, is_negotiable=False, is_published=False),
            PriceItem(price_from=None, is_negotiable=False),
        )
        for price in prices:
            with self.subTest(price=price):
                self.assertEqual(format_starting_price(price), "")
                service = Service(seo_description="Исходное описание", short_description="Краткое описание")
                service.price_item = price
                self.assertEqual(service_description_with_price(service), "Исходное описание")


class ServicePricingTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        for index, (slug, title, amount, unit) in enumerate(EXPECTED_MAPPING):
            Service.objects.create(
                slug=slug, title=title, hero_title=title, hero_subtitle="Описание",
                short_description="Краткое описание", full_description="Полное описание",
                seo_description="Описание услуги в Омске.", sort_order=index,
            )
            PriceItem.objects.create(
                title=title, price_from=amount, is_negotiable=False, unit=unit, sort_order=index,
            )

    def test_all_seven_prices_are_attached_without_n_plus_one_and_queryset_is_preserved(self):
        services = Service.objects.order_by("sort_order")
        with self.assertNumQueries(2):
            returned = attach_service_prices(services)
            self.assertIs(returned, services)
            self.assertIsInstance(returned, QuerySet)
            self.assertEqual(
                [(item.slug, item.price_item.title, item.price_item.price_from, item.price_item.unit) for item in returned],
                list(EXPECTED_MAPPING),
            )

    def test_home_and_list_cards_receive_the_current_published_price(self):
        for url in ("/", "/uslugi/"):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertIsInstance(response.context["services"], QuerySet)
                services = list(response.context["services"])
                self.assertEqual(len(services), 7)
                self.assertEqual(services[-1].price_item.price_from, 500)
                self.assertEqual(services[-1].price_item.unit, "за погонный метр")
                self.assertContains(response, 'class="price-val">от 200 ₽')

    def test_detail_and_related_keep_their_price_objects_and_starting_price_description(self):
        response = self.client.get("/gidrodinamicheskaya-prochistka/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["price_item"].title, "Гидродинамическая промывка")
        self.assertEqual(response.context["seo_description"], "Описание услуги в Омске. Стоимость — от 200 ₽ за погонный метр.")
        self.assertContains(response, 'name="description" content="Описание услуги в Омске. Стоимость — от 200 ₽ за погонный метр."')
        self.assertIsInstance(response.context["related_services"], QuerySet)
        self.assertTrue(all(item.price_item is not None for item in response.context["related_services"]))
        self.assertNotIn("gidrodinamicheskaya-prochistka", response.context["related_services"].values_list("slug", flat=True))

    def test_updated_or_unpublished_prices_refresh_even_on_an_evaluated_service_queryset(self):
        services = Service.objects.filter(slug="gidrodinamicheskaya-prochistka")
        attach_service_prices(services)
        PriceItem.objects.filter(title="Гидродинамическая промывка").update(price_from=250)
        with self.assertNumQueries(1):
            attach_service_prices(services)
            self.assertEqual(services[0].price_item.price_from, 250)
        PriceItem.objects.filter(title="Гидродинамическая промывка").update(is_published=False)
        attach_service_prices(services)
        self.assertIsNone(services[0].price_item)

    def test_detail_description_falls_back_for_negotiable_null_unpublished_or_missing_price(self):
        price = PriceItem.objects.get(title="Гидродинамическая промывка")
        for fields in (
            {"price_from": 99999, "is_negotiable": True, "is_published": True},
            {"price_from": None, "is_negotiable": False, "is_published": True},
            {"price_from": 99999, "is_negotiable": False, "is_published": False},
        ):
            with self.subTest(fields=fields):
                PriceItem.objects.filter(pk=price.pk).update(**fields)
                response = self.client.get("/gidrodinamicheskaya-prochistka/")
                self.assertEqual(response.context["seo_description"], "Описание услуги в Омске.")
                self.assertNotContains(response, "99999")
        price.delete()
        response = self.client.get("/gidrodinamicheskaya-prochistka/")
        self.assertIsNone(response.context["price_item"])
        self.assertEqual(response.context["seo_description"], "Описание услуги в Омске.")

    def test_duplicate_published_title_is_ambiguous_but_hidden_duplicate_is_ignored(self):
        duplicate = PriceItem.objects.create(
            title="Гидродинамическая промывка", price_from=99999, is_negotiable=False, is_published=False,
        )
        services = Service.objects.filter(slug="gidrodinamicheskaya-prochistka")
        attach_service_prices(services)
        self.assertEqual(services[0].price_item.price_from, 200)
        duplicate.is_published = True
        duplicate.save()
        attach_service_prices(services)
        self.assertIsNone(services[0].price_item)

    def test_unmapped_service_never_reuses_an_unrelated_or_stale_price(self):
        service = Service(slug="another-service")
        service.price_item = PriceItem.objects.first()
        with self.assertNumQueries(0):
            returned = attach_service_prices([service])
        self.assertEqual(returned, [service])
        self.assertIsNone(service.price_item)

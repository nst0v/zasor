from django.test import TestCase, override_settings
from django.urls import reverse


class MetricaRenderingTest(TestCase):
    @override_settings(YANDEX_METRICA_ID=0)
    def test_disabled_counter_makes_no_metrica_requests(self):
        response = self.client.get(reverse("home"))
        self.assertNotContains(response, "mc.yandex.ru")
        self.assertNotContains(response, "js/metrica.js")
        self.assertContains(response, 'name="yandex-verification"')

    @override_settings(YANDEX_METRICA_ID=12345678, YANDEX_METRICA_WEBVISOR=False)
    def test_counter_on_home_contacts_and_service_page(self):
        from services.models import Service

        service = Service.objects.create(title="Прочистка", slug="prochistka", is_published=True)
        for url in (reverse("home"), reverse("pages:contacts"), service.get_absolute_url()):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertContains(response, 'ym(12345678, "init"', count=1)
                self.assertContains(response, 'data-metrica-id="12345678"', count=1)
                self.assertContains(response, "https://mc.yandex.ru/metrika/tag.js?id=12345678", count=1)
                self.assertContains(response, "https://mc.yandex.ru/watch/12345678", count=1)
                self.assertContains(response, "webvisor: false")

    @override_settings(YANDEX_METRICA_ID=12345678, YANDEX_METRICA_WEBVISOR=True)
    def test_webvisor_can_be_enabled_with_masked_form_fields(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, "webvisor: true")
        form = response.context["global_lead_form"]
        for name in ("name", "phone", "problem_description"):
            self.assertIn("ym-disable-keys", form.fields[name].widget.attrs["class"])

    @override_settings(YANDEX_METRICA_ID=12345678)
    def test_privacy_page_describes_enabled_counter(self):
        response = self.client.get(reverse("pages:privacy"))
        self.assertContains(response, "Яндекс Метрика")
        self.assertContains(response, "yclid")

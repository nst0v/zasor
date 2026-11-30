from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from core.models import SiteSettings
from leads.models import Lead
from reviews.models import Review

from .models import JobExample, PriceItem, Service, ServiceFAQ, ServiceFeature
from .winter_content import WINTER_CONTENT, WINTER_SERVICE_SLUGS


class WinterContentCommandTest(TestCase):
    def setUp(self):
        self.services = []
        for position, slug in enumerate(WINTER_SERVICE_SLUGS):
            service = Service.objects.create(
                slug=slug, title=f"Исходное название {position}", short_description="Кратко",
                full_description="Подробно", hero_title="Исходный заголовок", hero_subtitle="Подзаголовок",
                seo_title="Старый title", seo_description="Старое описание", sort_order=40 - position,
                image=f"services/original-{position}.webp", is_published=position != 2,
            )
            self.services.append(service)
            ServiceFAQ.objects.create(service=service, question="Сколько времени занимает работа?", answer="Общий старый ответ", sort_order=15)
            ServiceFAQ.objects.create(service=service, question="Назовете цену до начала?", answer="Общая старая цена", sort_order=20)
            ServiceFAQ.objects.create(service=service, question="Авторский вопрос", answer="Не менять", sort_order=99)
            ServiceFeature.objects.create(service=service, text="Существующее преимущество")

    def command(self, apply=False):
        output = StringIO()
        call_command("update_winter_content", *(["--apply"] if apply else []), stdout=output)
        return output.getvalue()

    def snapshot(self):
        return {
            model._meta.label: list(model.objects.order_by("pk").values())
            for model in (Service, ServiceFAQ, ServiceFeature)
        }

    def test_dry_run_previews_all_services_without_writes(self):
        before = self.snapshot()
        output = self.command()
        self.assertEqual(self.snapshot(), before)
        self.assertIn("Режим проверки: база не изменена", output)
        for slug in WINTER_SERVICE_SLUGS:
            self.assertIn(f"/{slug}/", output)

    def test_apply_updates_owned_fields_and_faq_answers_preserving_editorial_metadata(self):
        before = {item.pk: item for item in Service.objects.all()}
        custom = list(ServiceFAQ.objects.filter(question="Авторский вопрос").values())
        output = self.command(apply=True)
        self.assertIn("Изменено услуг: 3", output)
        for service in Service.objects.all():
            for field, value in WINTER_CONTENT[service.slug]["fields"].items():
                self.assertEqual(getattr(service, field), value)
            for field in ("title", "slug", "sort_order", "is_published", "image", "created_at"):
                self.assertEqual(getattr(service, field), getattr(before[service.pk], field))
            self.assertGreater(service.updated_at, before[service.pk].updated_at)
            self.assertEqual(service.faqs.count(), 7)
            for copy in WINTER_CONTENT[service.slug]["faqs"]:
                self.assertEqual(service.faqs.get(question=copy["question"]).answer, copy["answer"])
            self.assertEqual(service.faqs.get(question="Сколько времени занимает работа?").sort_order, 15)
        self.assertEqual(list(ServiceFAQ.objects.filter(question="Авторский вопрос").values()), custom)

    def test_second_apply_is_idempotent_including_service_timestamps(self):
        self.command(apply=True)
        before = self.snapshot()
        output = self.command(apply=True)
        self.assertEqual(self.snapshot(), before)
        self.assertIn("Изменено услуг: 0. Изменено FAQ: 0", output)

    def test_hidden_faq_is_not_published_or_rewritten(self):
        copy = WINTER_CONTENT[self.services[0].slug]["faqs"][2]
        hidden = ServiceFAQ.objects.create(
            service=self.services[0], question=copy["question"], answer="Скрытый авторский ответ", is_published=False,
        )
        before = ServiceFAQ.objects.filter(pk=hidden.pk).values().get()
        self.command(apply=True)
        self.assertEqual(ServiceFAQ.objects.filter(pk=hidden.pk).values().get(), before)
        self.assertEqual(self.services[0].faqs.filter(question=copy["question"]).count(), 1)

    def test_missing_service_prevents_every_write_in_both_modes(self):
        self.services[-1].delete()
        before = self.snapshot()
        for apply in (False, True):
            with self.subTest(apply=apply), self.assertRaisesRegex(CommandError, "найдено 0"):
                self.command(apply=apply)
            self.assertEqual(self.snapshot(), before)

    def test_inexact_slug_is_not_accepted(self):
        Service.objects.filter(pk=self.services[-1].pk).update(slug=self.services[-1].slug.upper())
        before = self.snapshot()
        with self.assertRaisesRegex(CommandError, "найдено 0"):
            self.command(apply=True)
        self.assertEqual(self.snapshot(), before)

    def test_duplicate_faq_in_last_service_prevents_every_write(self):
        ServiceFAQ.objects.create(service=self.services[-1], question="Назовете цену до начала?", answer="Дубликат")
        before = self.snapshot()
        for apply in (False, True):
            with self.subTest(apply=apply), self.assertRaisesRegex(CommandError, "неоднозначные FAQ"):
                self.command(apply=apply)
            self.assertEqual(self.snapshot(), before)

    def test_write_failure_rolls_back_service_and_faq_updates(self):
        before = self.snapshot()
        original_save = Service.save
        writes = 0

        def fail_second_service(service, *args, **kwargs):
            nonlocal writes
            writes += 1
            if writes == 2:
                raise RuntimeError("failed service write")
            return original_save(service, *args, **kwargs)

        with patch.object(Service, "save", fail_second_service):
            with self.assertRaisesRegex(RuntimeError, "failed service write"):
                self.command(apply=True)
        self.assertEqual(self.snapshot(), before)

    def test_prices_contacts_customer_content_and_unrelated_services_are_unchanged(self):
        SiteSettings.objects.create(company_name="Компания", phone="+7 904 000-00-00")
        PriceItem.objects.create(title="Отогрев канализации", price_from=500, unit="за погонный метр", is_negotiable=False)
        Review.objects.create(name="Клиент", text="Реальный отзыв", is_published=True)
        JobExample.objects.create(title="Работа", description="Описание", is_published=True)
        Lead.objects.create(name="Клиент", phone="+7 900 000-00-00", service=self.services[0])
        unrelated = Service.objects.create(title="Прочистка", slug="other-service", hero_title="Оставить")
        unchanged_models = (SiteSettings, PriceItem, Review, JobExample, Lead, ServiceFeature)
        before = {model._meta.label: list(model.objects.order_by("pk").values()) for model in unchanged_models}
        unrelated_before = Service.objects.filter(pk=unrelated.pk).values().get()
        self.command(apply=True)
        self.assertEqual({model._meta.label: list(model.objects.order_by("pk").values()) for model in unchanged_models}, before)
        self.assertEqual(Service.objects.filter(pk=unrelated.pk).values().get(), unrelated_before)

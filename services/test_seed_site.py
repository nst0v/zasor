from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from core.models import SiteSettings
from reviews.models import Review
from services.models import JobExample, PriceItem, Service, ServiceFAQ, ServiceFeature


CONTENT_MODELS = (SiteSettings, Service, ServiceFAQ, ServiceFeature, PriceItem, Review, JobExample)


def snapshot():
    return {model._meta.label: list(model.objects.order_by("pk").values()) for model in CONTENT_MODELS}


class SeedSiteTest(TestCase):
    def seed(self):
        call_command("seed_site", stdout=StringIO())

    def test_empty_database_gets_services_but_no_published_demo_testimonials(self):
        self.seed()

        self.assertEqual(Service.objects.filter(is_published=True).count(), 7)
        self.assertEqual(SiteSettings.objects.count(), 1)
        self.assertEqual(Review.objects.count(), 6)
        self.assertEqual(JobExample.objects.count(), 6)
        self.assertFalse(Review.objects.filter(is_published=True).exists())
        self.assertFalse(JobExample.objects.filter(is_published=True).exists())

    def test_repeat_seed_refuses_without_changing_any_content(self):
        self.seed()
        review = Review.objects.first()
        review.text = "Подтверждённый отзыв клиента"
        review.is_published = True
        review.save()
        SiteSettings.objects.update(phone="+7 (999) 123-45-67")
        before = snapshot()

        with self.assertRaisesRegex(CommandError, "Существующие данные не изменены"):
            self.seed()

        self.assertEqual(snapshot(), before)

    def test_even_one_existing_record_prevents_initial_seed(self):
        examples = (
            (SiteSettings, {"company_name": "Действующая компания"}),
            (Service, {"title": "Действующая услуга", "slug": "existing"}),
            (ServiceFAQ, {"question": "Подтверждённый вопрос", "answer": "Ответ"}),
            (PriceItem, {"title": "Действующая цена", "price_from": 2345}),
            (Review, {"name": "Клиент", "text": "Реальный отзыв", "is_published": True}),
            (JobExample, {"title": "Реальная работа", "description": "Описание"}),
        )
        for model, fields in examples:
            with self.subTest(model=model._meta.label):
                item = model.objects.create(**fields)
                before = snapshot()
                with self.assertRaisesRegex(CommandError, model._meta.label):
                    self.seed()
                self.assertEqual(snapshot(), before)
                item.delete()

    def test_failure_rolls_back_all_new_content(self):
        before = snapshot()
        with patch.object(JobExample.objects, "create", side_effect=RuntimeError("write failed")):
            with self.assertRaisesRegex(RuntimeError, "write failed"):
                self.seed()
        self.assertEqual(snapshot(), before)

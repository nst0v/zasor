from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import Q
from django.test import TestCase

from core.models import SiteSettings
from leads.models import Lead
from reviews.models import Review

from .models import JobExample, PriceItem, Service, ServiceFAQ, ServiceFeature


EXPECTED_PRICES = {
    "Механическая прочистка засора": (3000, None),
    "Гидродинамическая промывка": (200, "за погонный метр"),
    "Видеоинспекция труб": (6000, None),
    "Вызов сантехника": (3000, None),
    "Отогрев канализации": (500, "за погонный метр"),
    "Отогрев водопровода парогенератором": (6000, None),
    "Отогрев ливневой канализации": (500, "за погонный метр"),
}


def price_snapshot():
    return list(PriceItem.objects.order_by("pk").values())


class ConfirmedPricesTest(TestCase):
    def setUp(self):
        self.originals = {}
        for index, title in enumerate(EXPECTED_PRICES):
            item = PriceItem.objects.create(
                title=title, price_from=1000 + index, is_negotiable=True,
                unit=f"исходная единица {index}", description=f"Описание {index}",
                sort_order=90 - index, is_published=index != 0,
            )
            self.originals[title] = {field.name: getattr(item, field.name) for field in item._meta.fields}
        self.other = PriceItem.objects.create(
            title="Другая работа", price_from=777, is_negotiable=True, unit="за выезд",
            description="Не изменять", sort_order=1, is_published=False,
        )

    def command(self, *, apply=False):
        output = StringIO()
        arguments = ("--apply",) if apply else ()
        call_command("set_confirmed_prices", *arguments, stdout=output)
        return output.getvalue()

    def test_default_dry_run_previews_all_prices_without_writing(self):
        before = price_snapshot()
        output = self.command()
        self.assertEqual(price_snapshot(), before)
        self.assertIn("Режим проверки: база не изменена", output)
        for title, (amount, unit) in EXPECTED_PRICES.items():
            self.assertIn(title, output)
            self.assertIn(f"от {amount} ₽", output)

    def test_apply_sets_exact_prices_and_only_explicit_units(self):
        output = self.command(apply=True)
        for title, (amount, explicit_unit) in EXPECTED_PRICES.items():
            with self.subTest(title=title):
                item = PriceItem.objects.get(title=title)
                self.assertEqual(item.price_from, amount)
                self.assertFalse(item.is_negotiable)
                self.assertEqual(item.unit, explicit_unit or self.originals[title]["unit"])
                for field in ("id", "title", "description", "sort_order", "is_published"):
                    self.assertEqual(getattr(item, field), self.originals[title][field])
        self.assertIn("Изменено записей: 7", output)

    def test_other_prices_and_all_other_content_are_unchanged(self):
        SiteSettings.objects.create(company_name="Компания")
        service = Service.objects.create(title="Услуга", slug="existing-service")
        ServiceFAQ.objects.create(service=service, question="Вопрос", answer="Ответ")
        ServiceFeature.objects.create(service=service, text="Преимущество")
        JobExample.objects.create(title="Работа", description="Описание")
        Review.objects.create(name="Клиент", text="Отзыв")
        Lead.objects.create(name="Клиент", phone="+7 (900) 000-00-00", service=service)
        models = (SiteSettings, Service, ServiceFAQ, ServiceFeature, JobExample, Review, Lead)
        before = {model._meta.label: list(model.objects.order_by("pk").values()) for model in models}
        other_before = PriceItem.objects.filter(pk=self.other.pk).values().get()

        self.command(apply=True)

        self.assertEqual(
            {model._meta.label: list(model.objects.order_by("pk").values()) for model in models}, before,
        )
        self.assertEqual(PriceItem.objects.filter(pk=self.other.pk).values().get(), other_before)

    def test_missing_title_prevents_every_write_in_both_modes(self):
        PriceItem.objects.filter(title="Отогрев ливневой канализации").delete()
        before = price_snapshot()
        for apply in (False, True):
            with self.subTest(apply=apply), self.assertRaisesRegex(CommandError, "найдено 0"):
                self.command(apply=apply)
            self.assertEqual(price_snapshot(), before)

    def test_duplicate_title_prevents_every_write_in_both_modes(self):
        PriceItem.objects.create(title="Отогрев ливневой канализации", price_from=1, is_published=False)
        before = price_snapshot()
        for apply in (False, True):
            with self.subTest(apply=apply), self.assertRaisesRegex(CommandError, "найдено 2"):
                self.command(apply=apply)
            self.assertEqual(price_snapshot(), before)

    def test_inexact_title_is_not_accepted_as_a_confirmed_title(self):
        PriceItem.objects.filter(title="Вызов сантехника").update(title="Вызов сантехника ")
        before = price_snapshot()
        with self.assertRaisesRegex(CommandError, "Вызов сантехника: найдено 0"):
            self.command(apply=True)
        self.assertEqual(price_snapshot(), before)

    def test_case_insensitive_database_match_still_requires_exact_stored_title(self):
        PriceItem.objects.filter(title="Вызов сантехника").update(title="ВЫЗОВ САНТЕХНИКА")
        before = price_snapshot()
        original_filter = PriceItem.objects.filter

        def case_insensitive_filter(*args, **kwargs):
            titles = kwargs.pop("title__in", None)
            if titles is None:
                return original_filter(*args, **kwargs)
            condition = Q()
            for title in titles:
                condition |= Q(title__iexact=title)
            return original_filter(condition, *args, **kwargs)

        with patch.object(PriceItem.objects, "filter", side_effect=case_insensitive_filter):
            with self.assertRaisesRegex(CommandError, "Вызов сантехника: найдено 0"):
                self.command(apply=True)
        self.assertEqual(price_snapshot(), before)

    def test_failure_during_apply_rolls_back_previous_updates(self):
        before = price_snapshot()
        save = PriceItem.save
        writes = 0

        def fail_on_second_save(item, *args, **kwargs):
            nonlocal writes
            writes += 1
            if writes == 2:
                raise RuntimeError("second price write failed")
            return save(item, *args, **kwargs)

        with patch.object(PriceItem, "save", fail_on_second_save):
            with self.assertRaisesRegex(RuntimeError, "second price write failed"):
                self.command(apply=True)
        self.assertEqual(writes, 2)
        self.assertEqual(price_snapshot(), before)

    def test_second_apply_is_idempotent(self):
        self.command(apply=True)
        before = price_snapshot()
        output = self.command(apply=True)
        self.assertEqual(price_snapshot(), before)
        self.assertIn("Изменено записей: 0", output)

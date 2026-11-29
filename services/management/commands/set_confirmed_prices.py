"""Apply only the seven prices confirmed by the owner on 29 November 2026."""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from services.models import PriceItem


# None means that the owner did not specify a new unit: retain the stored one.
CONFIRMED_PRICES = {
    "Механическая прочистка засора": (3000, None),
    "Гидродинамическая промывка": (200, "за погонный метр"),
    "Видеоинспекция труб": (6000, None),
    "Вызов сантехника": (3000, None),
    "Отогрев канализации": (500, "за погонный метр"),
    "Отогрев водопровода парогенератором": (6000, None),
    "Отогрев ливневой канализации": (500, "за погонный метр"),
}


class Command(BaseCommand):
    help = (
        "Проверить семь цен, подтверждённых 29.11.2026. "
        "По умолчанию база не изменяется; для записи нужен --apply."
    )

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Записать подтверждённые цены.")

    def handle(self, *args, **options):
        apply = options["apply"]
        preview = []
        changed = 0
        with transaction.atomic():
            queryset = PriceItem.objects.filter(title__in=CONFIRMED_PRICES).order_by("pk")
            if apply:
                queryset = queryset.select_for_update()
            matches = {title: [] for title in CONFIRMED_PRICES}
            for item in queryset:
                # MySQL may return case-insensitive or trailing-space matches.
                # A confirmed title must match the actual stored text exactly.
                if item.title in matches:
                    matches[item.title].append(item)
            invalid = [f"{title}: найдено {len(items)}" for title, items in matches.items() if len(items) != 1]
            if invalid:
                raise CommandError(
                    "Прайс не изменён: требуется ровно одна строка для каждого точного заголовка. "
                    + "; ".join(invalid)
                )

            for title, (amount, confirmed_unit) in CONFIRMED_PRICES.items():
                item = matches[title][0]
                unit = item.unit if confirmed_unit is None else confirmed_unit
                values = {"price_from": amount, "is_negotiable": False}
                if confirmed_unit is not None:
                    values["unit"] = confirmed_unit
                updates = {field: value for field, value in values.items() if getattr(item, field) != value}
                previous_amount = "не указана" if item.price_from is None else f"{item.price_from} ₽"
                previous_kind = "договорная" if item.is_negotiable else "цена от"
                preview.append(
                    f"{title}: {previous_amount}, {item.unit}, {previous_kind} "
                    f"→ от {amount} ₽, {unit}"
                )
                if apply and updates:
                    for field, value in updates.items():
                        setattr(item, field, value)
                    item.save(update_fields=list(updates))
                    changed += 1

        for line in preview:
            self.stdout.write(line)
        if apply:
            self.stdout.write(self.style.SUCCESS(f"Проверено 7 позиций. Изменено записей: {changed}."))
        else:
            self.stdout.write("Режим проверки: база не изменена. Для записи выполните команду с --apply.")

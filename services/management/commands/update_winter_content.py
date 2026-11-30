"""Apply the reviewed copy to exactly three existing winter service pages."""

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from services.models import Service, ServiceFAQ
from services.winter_content import WINTER_CONTENT, WINTER_SERVICE_SLUGS


CONTENT_FIELDS = (
    "seo_title", "seo_description", "hero_title", "hero_subtitle",
    "short_description", "full_description",
)


class Command(BaseCommand):
    help = (
        "Проверить зимние тексты трёх существующих услуг. "
        "По умолчанию база не изменяется; для записи нужен --apply."
    )

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Записать зимние тексты и FAQ.")

    def handle(self, *args, **options):
        apply = options["apply"]
        previews = []
        services_changed = 0
        faqs_changed = 0
        with transaction.atomic():
            queryset = Service.objects.filter(slug__in=WINTER_SERVICE_SLUGS).order_by("pk")
            if apply:
                queryset = queryset.select_for_update()
            matches = {slug: [] for slug in WINTER_SERVICE_SLUGS}
            for service in queryset:
                # MySQL may match a slug under a case-insensitive collation.
                if service.slug in matches:
                    matches[service.slug].append(service)
            invalid = [f"{slug}: найдено {len(items)}" for slug, items in matches.items() if len(items) != 1]
            if invalid:
                raise CommandError("Зимний контент не изменён: нужны три точных URL услуг. " + "; ".join(invalid))

            # Validate the whole plan before making any write. Hidden FAQs remain
            # hidden and untouched; a deliberate editorial decision is preserved.
            plans = []
            for slug in WINTER_SERVICE_SLUGS:
                service = matches[slug][0]
                data = WINTER_CONTENT[slug]
                updates = {
                    field: data["fields"][field]
                    for field in CONTENT_FIELDS
                    if getattr(service, field) != data["fields"][field]
                }
                questions = {faq["question"] for faq in data["faqs"]}
                faq_queryset = service.faqs.filter(question__in=questions).order_by("pk")
                if apply:
                    faq_queryset = faq_queryset.select_for_update()
                faq_matches = {question: [] for question in questions}
                for faq in faq_queryset:
                    if faq.question in faq_matches:
                        faq_matches[faq.question].append(faq)
                duplicates = [question for question, items in faq_matches.items() if len(items) > 1]
                if duplicates:
                    raise CommandError(
                        f"Зимний контент не изменён: неоднозначные FAQ для {slug}: " + "; ".join(sorted(duplicates))
                    )
                faq_plan = []
                for position, copy in enumerate(data["faqs"], start=1):
                    existing = faq_matches[copy["question"]]
                    faq = existing[0] if existing else None
                    if faq is not None and not faq.is_published:
                        continue
                    if faq is None or faq.answer != copy["answer"]:
                        faq_plan.append((faq, copy, position))
                previews.append(
                    f"/{slug}/: полей к обновлению — {len(updates)}, FAQ к обновлению или созданию — {len(faq_plan)}."
                )
                plans.append((service, updates, faq_plan))

            if apply:
                for service, updates, faq_plan in plans:
                    for faq, copy, position in faq_plan:
                        if faq is None:
                            ServiceFAQ.objects.create(
                                service=service, question=copy["question"], answer=copy["answer"],
                                sort_order=position, is_published=True,
                            )
                        else:
                            faq.answer = copy["answer"]
                            faq.save(update_fields=["answer"])
                        faqs_changed += 1
                    if updates or faq_plan:
                        for field, value in updates.items():
                            setattr(service, field, value)
                        service.save(update_fields=[*updates, "updated_at"])
                        services_changed += 1

        for line in previews:
            self.stdout.write(line)
        if apply:
            self.stdout.write(self.style.SUCCESS(
                f"Проверено 3 услуги. Изменено услуг: {services_changed}. Изменено FAQ: {faqs_changed}."
            ))
        else:
            self.stdout.write("Режим проверки: база не изменена. Для записи выполните команду с --apply.")

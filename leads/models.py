from django.db import models

from services.models import Service


class Lead(models.Model):
    GENERAL = "general"
    CALLBACK = "callback"
    SERVICE = "service"
    LEAD_TYPES = (
        (GENERAL, "Общая заявка"),
        (CALLBACK, "Обратный звонок"),
        (SERVICE, "Заявка по услуге"),
    )

    lead_type = models.CharField("Тип", max_length=20, choices=LEAD_TYPES, default=GENERAL)
    name = models.CharField("Имя", max_length=120)
    phone = models.CharField("Телефон", max_length=40)
    problem_description = models.TextField("Описание задачи", blank=True)
    service = models.ForeignKey(Service, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Услуга")
    source_page = models.CharField("Страница-источник", max_length=255, blank=True)
    advertising_source = models.JSONField("Рекламный источник", default=dict, blank=True)
    is_processed = models.BooleanField("Обработана", default=False)
    created_at = models.DateTimeField("Создана", auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Заявка"
        verbose_name_plural = "Заявки"

    def __str__(self):
        return f"{self.name} - {self.phone}"

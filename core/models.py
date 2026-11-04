from django.db import models


class RateLimitBucket(models.Model):
    """Shared, short-lived counters; the key contains no readable client IP."""

    key = models.CharField(max_length=64, primary_key=True)
    count = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(db_index=True)


class SiteSettings(models.Model):
    company_name = models.CharField("Название компании", max_length=160, default="АкваГидроСервис")
    phone = models.CharField("Телефон", max_length=32, default="+7 (904) 582-89-52")
    second_phone = models.CharField("Дополнительный телефон", max_length=32, blank=True)
    city = models.CharField("Город", max_length=80, default="Омск")
    address = models.CharField("Адрес", max_length=255, default="г. Омск, ул. Комбинатская, д. 12")
    work_time = models.CharField("Время работы", max_length=120, default="Без выходных, ночью по договорённости")
    email = models.EmailField("Email", blank=True, default="Salkusan1985@gmail.com")
    whatsapp_link = models.URLField("WhatsApp", blank=True)
    telegram_link = models.URLField("Telegram", blank=True)
    avito_link = models.URLField("Авито", blank=True)
    opening_hours_schema = models.CharField(
        "График (Schema.org)",
        max_length=120,
        default="Mo-Su 08:00-22:00",
        help_text="Формат Schema.org, например: Mo-Su 08:00-22:00 или Mo-Fr 09:00-18:00,Sa 10:00-16:00",
    )
    seo_default_title = models.CharField("SEO title по умолчанию", max_length=180, default="Прочистка канализации в Омске")
    seo_default_description = models.TextField("SEO description по умолчанию", default="Срочная прочистка канализации, сантехнические работы, видеоинспекция и отогрев труб в Омске.")

    class Meta:
        verbose_name = "Настройки сайта"
        verbose_name_plural = "Настройки сайта"

    def __str__(self):
        return self.company_name

    @classmethod
    def load(cls):
        return cls.objects.first() or cls.objects.create()

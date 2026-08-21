from urllib.parse import parse_qs, urlparse

from django.db import models
from django.urls import reverse


class Service(models.Model):
    title = models.CharField("Название", max_length=180)
    slug = models.SlugField("URL", max_length=180, unique=True)
    short_description = models.TextField("Краткое описание")
    full_description = models.TextField("Полное описание")
    seo_title = models.CharField("SEO title", max_length=180, blank=True)
    seo_description = models.TextField("SEO description", blank=True)
    hero_title = models.CharField("Заголовок первого экрана", max_length=220)
    hero_subtitle = models.TextField("Подзаголовок")
    is_published = models.BooleanField("Опубликовано", default=True)
    sort_order = models.PositiveIntegerField("Сортировка", default=100)
    image = models.ImageField("Изображение", upload_to="services/", blank=True)
    created_at = models.DateTimeField("Создано", auto_now_add=True)
    updated_at = models.DateTimeField("Обновлено", auto_now=True)

    class Meta:
        ordering = ("sort_order", "title")
        verbose_name = "Услуга"
        verbose_name_plural = "Услуги"

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("services:detail", kwargs={"slug": self.slug})


class ServiceFeature(models.Model):
    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name="features", verbose_name="Услуга")
    text = models.CharField("Текст", max_length=255)
    sort_order = models.PositiveIntegerField("Сортировка", default=100)

    class Meta:
        ordering = ("sort_order",)
        verbose_name = "Преимущество услуги"
        verbose_name_plural = "Преимущества услуги"

    def __str__(self):
        return self.text


class ServiceFAQ(models.Model):
    service = models.ForeignKey(Service, on_delete=models.CASCADE, related_name="faqs", null=True, blank=True, verbose_name="Услуга")
    question = models.CharField("Вопрос", max_length=255)
    answer = models.TextField("Ответ")
    sort_order = models.PositiveIntegerField("Сортировка", default=100)
    is_published = models.BooleanField("Опубликовано", default=True)

    class Meta:
        ordering = ("sort_order",)
        verbose_name = "FAQ"
        verbose_name_plural = "FAQ"

    def __str__(self):
        return self.question


class JobExample(models.Model):
    title = models.CharField("Заголовок", max_length=200)
    description = models.TextField("Описание")
    image = models.ImageField("Фото", upload_to="examples/", blank=True)
    video_file = models.FileField(
        "Видео-файл (Reels)",
        upload_to="examples/videos/",
        blank=True,
        help_text="Загрузите MP4. Вертикальный формат (9:16) — как Reels/Shorts.",
    )
    video_url = models.URLField(
        "Видео (YouTube / VK)",
        blank=True,
        help_text="Вставьте ссылку на видео: youtube.com/watch?v=..., youtu.be/... или ссылку из VK Видео.",
    )
    sort_order = models.PositiveIntegerField("Сортировка", default=100)
    is_published = models.BooleanField("Опубликовано", default=True)

    class Meta:
        ordering = ("sort_order",)
        verbose_name = "Пример задачи"
        verbose_name_plural = "Примеры задач"

    def __str__(self):
        return self.title

    @property
    def embed_url(self):
        if not self.video_url:
            return ""
        parsed = urlparse(self.video_url)
        # youtube.com/watch?v=ID
        if "youtube.com" in parsed.netloc:
            vid = parse_qs(parsed.query).get("v", [""])[0]
            if vid:
                return f"https://www.youtube.com/embed/{vid}?rel=0"
        # youtu.be/ID
        if "youtu.be" in parsed.netloc:
            vid = parsed.path.strip("/").split("?")[0]
            if vid:
                return f"https://www.youtube.com/embed/{vid}?rel=0"
        # VK или уже готовый embed — возвращаем как есть
        return self.video_url


class PriceItem(models.Model):
    title = models.CharField("Услуга", max_length=180)
    is_negotiable = models.BooleanField("Договорная цена", default=True)
    price_from = models.PositiveIntegerField("Цена от, ₽", null=True, blank=True)
    unit = models.CharField("Единица", max_length=80, default="за работу")
    description = models.TextField("Описание", blank=True)
    sort_order = models.PositiveIntegerField("Сортировка", default=100)
    is_published = models.BooleanField("Опубликовано", default=True)

    class Meta:
        ordering = ("sort_order", "title")
        verbose_name = "Позиция прайса"
        verbose_name_plural = "Прайс"

    def __str__(self):
        return self.title

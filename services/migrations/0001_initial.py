from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="PriceItem",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=180, verbose_name="Услуга")),
                ("price_from", models.PositiveIntegerField(verbose_name="Цена от")),
                ("unit", models.CharField(default="за работу", max_length=80, verbose_name="Единица")),
                ("description", models.TextField(blank=True, verbose_name="Описание")),
                ("sort_order", models.PositiveIntegerField(default=100, verbose_name="Сортировка")),
                ("is_published", models.BooleanField(default=True, verbose_name="Опубликовано")),
            ],
            options={"verbose_name": "Позиция прайса", "verbose_name_plural": "Прайс", "ordering": ("sort_order", "title")},
        ),
        migrations.CreateModel(
            name="Service",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=180, verbose_name="Название")),
                ("slug", models.SlugField(max_length=180, unique=True, verbose_name="URL")),
                ("short_description", models.TextField(verbose_name="Краткое описание")),
                ("full_description", models.TextField(verbose_name="Полное описание")),
                ("seo_title", models.CharField(blank=True, max_length=180, verbose_name="SEO title")),
                ("seo_description", models.TextField(blank=True, verbose_name="SEO description")),
                ("hero_title", models.CharField(max_length=220, verbose_name="Заголовок первого экрана")),
                ("hero_subtitle", models.TextField(verbose_name="Подзаголовок")),
                ("is_published", models.BooleanField(default=True, verbose_name="Опубликовано")),
                ("sort_order", models.PositiveIntegerField(default=100, verbose_name="Сортировка")),
                ("image", models.ImageField(blank=True, upload_to="services/", verbose_name="Изображение")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Создано")),
                ("updated_at", models.DateTimeField(auto_now=True, verbose_name="Обновлено")),
            ],
            options={"verbose_name": "Услуга", "verbose_name_plural": "Услуги", "ordering": ("sort_order", "title")},
        ),
        migrations.CreateModel(
            name="ServiceFAQ",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("question", models.CharField(max_length=255, verbose_name="Вопрос")),
                ("answer", models.TextField(verbose_name="Ответ")),
                ("sort_order", models.PositiveIntegerField(default=100, verbose_name="Сортировка")),
                ("is_published", models.BooleanField(default=True, verbose_name="Опубликовано")),
                ("service", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="faqs", to="services.service", verbose_name="Услуга")),
            ],
            options={"verbose_name": "FAQ", "verbose_name_plural": "FAQ", "ordering": ("sort_order",)},
        ),
        migrations.CreateModel(
            name="ServiceFeature",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("text", models.CharField(max_length=255, verbose_name="Текст")),
                ("sort_order", models.PositiveIntegerField(default=100, verbose_name="Сортировка")),
                ("service", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="features", to="services.service", verbose_name="Услуга")),
            ],
            options={"verbose_name": "Преимущество услуги", "verbose_name_plural": "Преимущества услуги", "ordering": ("sort_order",)},
        ),
    ]

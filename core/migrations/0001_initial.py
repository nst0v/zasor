from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="SiteSettings",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("company_name", models.CharField(default="Омск Канал Сервис", max_length=160, verbose_name="Название компании")),
                ("phone", models.CharField(default="+7 (3812) 20-20-20", max_length=32, verbose_name="Телефон")),
                ("second_phone", models.CharField(blank=True, max_length=32, verbose_name="Дополнительный телефон")),
                ("city", models.CharField(default="Омск", max_length=80, verbose_name="Город")),
                ("address", models.CharField(default="Работаем по Омску и Омской области", max_length=255, verbose_name="Адрес/география")),
                ("work_time", models.CharField(default="Круглосуточно, без выходных", max_length=120, verbose_name="Время работы")),
                ("email", models.EmailField(blank=True, max_length=254, verbose_name="Email")),
                ("whatsapp_link", models.URLField(blank=True, verbose_name="WhatsApp")),
                ("telegram_link", models.URLField(blank=True, verbose_name="Telegram")),
                ("seo_default_title", models.CharField(default="Прочистка канализации в Омске 24/7", max_length=180, verbose_name="SEO title по умолчанию")),
                ("seo_default_description", models.TextField(default="Срочная прочистка канализации, сантехнические работы, видеоинспекция и отогрев труб в Омске.", verbose_name="SEO description по умолчанию")),
            ],
            options={"verbose_name": "Настройки сайта", "verbose_name_plural": "Настройки сайта"},
        )
    ]

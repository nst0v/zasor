from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("services", "0002_priceitem_is_negotiable_alter_priceitem_price_from"),
    ]

    operations = [
        migrations.CreateModel(
            name="JobExample",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("title", models.CharField(max_length=200, verbose_name="Заголовок")),
                ("description", models.TextField(verbose_name="Описание")),
                ("image", models.ImageField(blank=True, upload_to="examples/", verbose_name="Фото")),
                ("sort_order", models.PositiveIntegerField(default=100, verbose_name="Сортировка")),
                ("is_published", models.BooleanField(default=True, verbose_name="Опубликовано")),
            ],
            options={
                "verbose_name": "Пример задачи",
                "verbose_name_plural": "Примеры задач",
                "ordering": ("sort_order",),
            },
        ),
    ]

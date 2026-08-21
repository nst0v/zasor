from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True
    dependencies = []
    operations = [
        migrations.CreateModel(
            name="Review",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=120, verbose_name="Имя")),
                ("text", models.TextField(verbose_name="Текст отзыва")),
                ("rating", models.PositiveSmallIntegerField(default=5, verbose_name="Оценка")),
                ("is_published", models.BooleanField(default=False, verbose_name="Опубликовано")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Создан")),
            ],
            options={"verbose_name": "Отзыв", "verbose_name_plural": "Отзывы", "ordering": ("-created_at",)},
        )
    ]

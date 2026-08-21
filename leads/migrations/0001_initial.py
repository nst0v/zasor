from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = [("services", "0001_initial")]
    operations = [
        migrations.CreateModel(
            name="Lead",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("lead_type", models.CharField(choices=[("general", "Общая заявка"), ("callback", "Обратный звонок"), ("service", "Заявка по услуге")], default="general", max_length=20, verbose_name="Тип")),
                ("name", models.CharField(max_length=120, verbose_name="Имя")),
                ("phone", models.CharField(max_length=40, verbose_name="Телефон")),
                ("problem_description", models.TextField(blank=True, verbose_name="Описание задачи")),
                ("source_page", models.CharField(blank=True, max_length=255, verbose_name="Страница-источник")),
                ("is_processed", models.BooleanField(default=False, verbose_name="Обработана")),
                ("created_at", models.DateTimeField(auto_now_add=True, verbose_name="Создана")),
                ("service", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, to="services.service", verbose_name="Услуга")),
            ],
            options={"verbose_name": "Заявка", "verbose_name_plural": "Заявки", "ordering": ("-created_at",)},
        )
    ]

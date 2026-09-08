from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("leads", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="lead",
            name="advertising_source",
            field=models.JSONField(blank=True, default=dict, verbose_name="Рекламный источник"),
        ),
    ]

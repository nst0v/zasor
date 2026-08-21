from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0001_initial"),
    ]
    operations = [
        migrations.AddField(
            model_name="sitesettings",
            name="avito_link",
            field=models.URLField(blank=True, verbose_name="Авито"),
        ),
    ]

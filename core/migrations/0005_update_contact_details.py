from django.db import migrations, models


CONTACT_ADDRESS = "г. Омск, ул. Комбинатская, д. 12"
CONTACT_EMAIL = "Salkusan1985@gmail.com"


def update_contact_details(apps, schema_editor):
    SiteSettings = apps.get_model("core", "SiteSettings")
    SiteSettings.objects.update(address=CONTACT_ADDRESS, email=CONTACT_EMAIL)


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0004_sitesettings_opening_hours_schema_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="sitesettings",
            name="address",
            field=models.CharField(default=CONTACT_ADDRESS, max_length=255, verbose_name="Адрес"),
        ),
        migrations.AlterField(
            model_name="sitesettings",
            name="email",
            field=models.EmailField(blank=True, default=CONTACT_EMAIL, max_length=254, verbose_name="Email"),
        ),
        migrations.RunPython(update_contact_details, migrations.RunPython.noop),
    ]

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("services", "0003_jobexample"),
    ]

    operations = [
        migrations.AddField(
            model_name="jobexample",
            name="video_url",
            field=models.URLField(
                blank=True,
                verbose_name="Видео (YouTube / VK)",
                help_text="Вставьте ссылку на видео: youtube.com/watch?v=..., youtu.be/... или ссылку из VK Видео.",
            ),
        ),
    ]

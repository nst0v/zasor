from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("services", "0004_jobexample_video_url"),
    ]

    operations = [
        migrations.AddField(
            model_name="jobexample",
            name="video_file",
            field=models.FileField(
                blank=True,
                upload_to="examples/videos/",
                verbose_name="Видео-файл (Reels)",
                help_text="Загрузите MP4. Вертикальный формат (9:16) — как Reels/Shorts.",
            ),
        ),
    ]

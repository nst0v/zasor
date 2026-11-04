import django.core.validators
from django.db import migrations, models


def check_existing_ratings(apps, schema_editor):
    Review = apps.get_model("reviews", "Review")
    invalid_ids = list(
        Review.objects.using(schema_editor.connection.alias)
        .exclude(rating__gte=1, rating__lte=5)
        .values_list("pk", flat=True)[:10]
    )
    if invalid_ids:
        raise RuntimeError(
            "Cannot restrict review ratings to 1–5: existing reviews have invalid "
            f"ratings (IDs: {invalid_ids}). Review and correct or delete these "
            "records before retrying the migration. No ratings have been changed."
        )


class Migration(migrations.Migration):
    dependencies = [("reviews", "0001_initial")]

    operations = [
        migrations.RunPython(check_existing_ratings, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="review",
            name="rating",
            field=models.PositiveSmallIntegerField(
                choices=[
                    (5, "5 — отлично"),
                    (4, "4 — хорошо"),
                    (3, "3 — нормально"),
                    (2, "2 — плохо"),
                    (1, "1 — очень плохо"),
                ],
                default=5,
                validators=[
                    django.core.validators.MinValueValidator(1),
                    django.core.validators.MaxValueValidator(5),
                ],
                verbose_name="Оценка",
            ),
        ),
        migrations.AddConstraint(
            model_name="review",
            constraint=models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5),
                name="review_rating_between_1_and_5",
            ),
        ),
    ]

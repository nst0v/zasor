from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class Review(models.Model):
    class Rating(models.IntegerChoices):
        EXCELLENT = 5, "5 — отлично"
        GOOD = 4, "4 — хорошо"
        AVERAGE = 3, "3 — нормально"
        POOR = 2, "2 — плохо"
        BAD = 1, "1 — очень плохо"

    name = models.CharField("Имя", max_length=120)
    text = models.TextField("Текст отзыва")
    rating = models.PositiveSmallIntegerField(
        "Оценка",
        choices=Rating.choices,
        default=Rating.EXCELLENT,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    is_published = models.BooleanField("Опубликовано", default=False)
    created_at = models.DateTimeField("Создан", auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Отзыв"
        verbose_name_plural = "Отзывы"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5),
                name="review_rating_between_1_and_5",
            ),
        ]

    def __str__(self):
        return f"{self.name}: {self.rating}"

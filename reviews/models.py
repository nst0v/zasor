from django.db import models


class Review(models.Model):
    name = models.CharField("Имя", max_length=120)
    text = models.TextField("Текст отзыва")
    rating = models.PositiveSmallIntegerField("Оценка", default=5)
    is_published = models.BooleanField("Опубликовано", default=False)
    created_at = models.DateTimeField("Создан", auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Отзыв"
        verbose_name_plural = "Отзывы"

    def __str__(self):
        return f"{self.name}: {self.rating}"

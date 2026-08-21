import time
from unittest.mock import patch

from django.core import signing
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from .forms import ReviewForm
from .models import Review


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_review(name="Клиент", text="Отличный сервис", rating=5, is_published=True):
    return Review.objects.create(
        name=name, text=text, rating=rating, is_published=is_published
    )


def _form_time():
    """Возвращает валидный form_time токен (10 секунд назад)."""
    return signing.dumps(time.time() - 10)


BASE_REVIEW_DATA = {
    "name": "Анна",
    "text": "Приехали быстро, сделали качественно, цена нормальная.",
    "rating": 5,
    "website": "",  # honeypot пустой
    "consent": True,
}


# ---------------------------------------------------------------------------
# Review model
# ---------------------------------------------------------------------------

class ReviewModelTest(TestCase):
    def test_str(self):
        review = make_review(name="Пётр", rating=4)
        self.assertEqual(str(review), "Пётр: 4")

    def test_is_published_default_false(self):
        review = Review.objects.create(name="А", text="Б", rating=5)
        self.assertFalse(review.is_published)

    def test_ordering_newest_first(self):
        """Модель объявляет ordering по -created_at."""
        self.assertEqual(Review._meta.ordering, ("-created_at",))


# ---------------------------------------------------------------------------
# ReviewForm
# ---------------------------------------------------------------------------

class ReviewFormTest(TestCase):
    def setUp(self):
        cache.clear()

    def _data(self, **overrides):
        d = dict(BASE_REVIEW_DATA)
        d["form_time"] = _form_time()
        d.update(overrides)
        return d

    def test_valid_form(self):
        form = ReviewForm(data=self._data())
        self.assertTrue(form.is_valid(), form.errors)

    def test_name_required(self):
        form = ReviewForm(data=self._data(name=""))
        self.assertFalse(form.is_valid())
        self.assertIn("name", form.errors)

    def test_text_required(self):
        form = ReviewForm(data=self._data(text=""))
        self.assertFalse(form.is_valid())
        self.assertIn("text", form.errors)

    def test_honeypot_filled_is_invalid(self):
        form = ReviewForm(data=self._data(website="http://spam.ru"))
        self.assertFalse(form.is_valid())
        self.assertIn("website", form.errors)

    def test_consent_required(self):
        form = ReviewForm(data=self._data(consent=False))
        self.assertFalse(form.is_valid())
        self.assertIn("consent", form.errors)

    def test_without_consent_no_review_created(self):
        self.client.post(reverse("reviews:list"), data={**BASE_REVIEW_DATA, "form_time": _form_time(), "consent": False})
        self.assertEqual(Review.objects.count(), 0)

    def test_valid_rating_choices(self):
        for rating in (3, 4, 5):
            form = ReviewForm(data=self._data(rating=rating))
            self.assertTrue(form.is_valid(), f"Оценка {rating} должна быть валидной: {form.errors}")

    def test_saved_review_not_published_by_default(self):
        form = ReviewForm(data=self._data())
        self.assertTrue(form.is_valid())
        review = form.save()
        self.assertFalse(review.is_published)


# ---------------------------------------------------------------------------
# ReviewListView — GET
# ---------------------------------------------------------------------------

class ReviewListViewGetTest(TestCase):
    def test_returns_200(self):
        response = self.client.get(reverse("reviews:list"))
        self.assertEqual(response.status_code, 200)

    def test_uses_correct_template(self):
        response = self.client.get(reverse("reviews:list"))
        self.assertTemplateUsed(response, "reviews/review_list.html")

    def test_context_has_form(self):
        response = self.client.get(reverse("reviews:list"))
        self.assertIn("form", response.context)
        self.assertIsInstance(response.context["form"], ReviewForm)

    def test_context_has_seo(self):
        response = self.client.get(reverse("reviews:list"))
        self.assertIn("seo_title", response.context)
        self.assertIn("seo_description", response.context)

    def test_only_published_reviews_shown(self):
        make_review(name="Видимый", is_published=True)
        make_review(name="Скрытый", is_published=False)
        response = self.client.get(reverse("reviews:list"))
        names = list(response.context["reviews"].values_list("name", flat=True))
        self.assertIn("Видимый", names)
        self.assertNotIn("Скрытый", names)

    def test_pagination_8_per_page(self):
        for i in range(10):
            make_review(name=f"Клиент {i}", is_published=True)
        response = self.client.get(reverse("reviews:list"))
        self.assertEqual(len(response.context["reviews"]), 8)

    def test_second_page_returns_remaining(self):
        for i in range(10):
            make_review(name=f"Клиент {i}", is_published=True)
        response = self.client.get(reverse("reviews:list") + "?page=2")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["reviews"]), 2)


# ---------------------------------------------------------------------------
# ReviewListView — POST
# ---------------------------------------------------------------------------

class ReviewListViewPostTest(TestCase):
    def setUp(self):
        cache.clear()

    def _post(self, **overrides):
        data = dict(BASE_REVIEW_DATA)
        data["form_time"] = _form_time()
        data.update(overrides)
        return self.client.post(reverse("reviews:list"), data=data)

    def test_valid_post_creates_review(self):
        self.assertEqual(Review.objects.count(), 0)
        self._post()
        self.assertEqual(Review.objects.count(), 1)

    @patch("reviews.views.send_notification")
    def test_valid_post_sends_notification(self, send_notification_mock):
        self._post(name="Анна", text="Всё отлично", rating=5)
        send_notification_mock.assert_called_once()
        notification = send_notification_mock.call_args.args[0]
        self.assertIn("Новый отзыв", notification)
        self.assertIn("Анна", notification)
        self.assertIn("Всё отлично", notification)

    def test_valid_post_review_not_published(self):
        self._post()
        review = Review.objects.first()
        self.assertFalse(review.is_published)

    def test_valid_post_redirects_to_review_list(self):
        response = self._post()
        self.assertRedirects(response, reverse("reviews:list"), fetch_redirect_response=False)

    def test_invalid_post_no_review_created(self):
        self._post(name="")  # имя обязательно
        self.assertEqual(Review.objects.count(), 0)

    def test_invalid_post_redirects_to_review_list(self):
        response = self._post(name="")
        self.assertRedirects(response, reverse("reviews:list"), fetch_redirect_response=False)

    def test_honeypot_prevents_review_creation(self):
        self._post(website="http://spam.ru")
        self.assertEqual(Review.objects.count(), 0)

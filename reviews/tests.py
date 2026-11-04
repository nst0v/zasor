import time
from unittest.mock import patch

from django.core import signing
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.test import TestCase, TransactionTestCase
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

    def test_full_clean_rejects_out_of_range_rating(self):
        for rating in (0, 6, 1000000000):
            with self.subTest(rating=rating), self.assertRaises(ValidationError):
                Review(name="Клиент", text="Отзыв", rating=rating).full_clean()

    def test_database_rejects_out_of_range_rating_without_form_validation(self):
        for rating in (0, 6):
            with self.subTest(rating=rating):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    Review.objects.create(name="Клиент", text="Отзыв", rating=rating)


# ---------------------------------------------------------------------------
# ReviewForm
# ---------------------------------------------------------------------------

class ReviewFormTest(TestCase):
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
        for rating in (1, 2, 3, 4, 5):
            form = ReviewForm(data=self._data(rating=rating))
            self.assertTrue(form.is_valid(), f"Оценка {rating} должна быть валидной: {form.errors}")

    def test_out_of_range_rating_is_rejected_on_server(self):
        for rating in (-1, 0, 6, 1000000000, 9223372036854775807):
            with self.subTest(rating=rating):
                form = ReviewForm(data=self._data(rating=rating))
                self.assertFalse(form.is_valid())
                self.assertIn("rating", form.errors)

    def test_review_field_ids_do_not_collide_with_global_lead_form(self):
        form = ReviewForm()
        self.assertEqual(form["name"].id_for_label, "id_review_name")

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

    def test_invalid_post_preserves_input_and_errors_in_open_form(self):
        response = self._post(name="")
        self.assertEqual(response.status_code, 422)
        form = response.context["form"]
        self.assertTrue(form.is_bound)
        self.assertIn("name", form.errors)
        self.assertEqual(form["text"].value(), BASE_REVIEW_DATA["text"])
        self.assertTrue(form["consent"].value())
        self.assertTrue(response.context["review_form_open"])
        self.assertContains(response, BASE_REVIEW_DATA["text"], status_code=422)

    @patch("reviews.views.send_notification")
    def test_large_rating_does_not_save_review_or_generate_notification(self, send_notification):
        response = self._post(rating=1000000000)
        self.assertEqual(response.status_code, 422)
        self.assertIn("rating", response.context["form"].errors)
        self.assertEqual(Review.objects.count(), 0)
        send_notification.assert_not_called()

    def test_bad_antispam_token_is_reported_and_replaced_for_retry(self):
        response = self._post(form_time="tampered")
        self.assertEqual(response.status_code, 422)
        form = response.context["form"]
        self.assertIn("form_time", form.errors)
        self.assertEqual(form["text"].value(), BASE_REVIEW_DATA["text"])
        self.assertAlmostEqual(signing.loads(form["form_time"].value()), time.time(), delta=5)

    @patch("reviews.views.is_rate_limited", return_value=True)
    def test_rate_limit_preserves_review_in_open_form(self, is_rate_limited):
        response = self._post()
        self.assertEqual(response.status_code, 429)
        form = response.context["form"]
        self.assertEqual(form["text"].value(), BASE_REVIEW_DATA["text"])
        self.assertTrue(form.non_field_errors())
        self.assertTrue(response.context["review_form_open"])
        self.assertEqual(Review.objects.count(), 0)

    def test_honeypot_prevents_review_creation(self):
        self._post(website="http://spam.ru")
        self.assertEqual(Review.objects.count(), 0)


class ReviewRatingMigrationTest(TransactionTestCase):
    def test_legacy_invalid_rating_stops_migration_without_changing_data(self):
        old_target = [("reviews", "0001_initial")]
        new_target = [("reviews", "0002_validate_review_rating")]
        executor = MigrationExecutor(connection)
        executor.migrate(old_target)
        old_apps = executor.loader.project_state(old_target).apps
        old_review = old_apps.get_model("reviews", "Review")
        review = old_review.objects.create(name="Клиент", text="Отзыв", rating=1000000000)
        try:
            with self.assertRaisesMessage(RuntimeError, "No ratings have been changed"):
                MigrationExecutor(connection).migrate(new_target)
            self.assertEqual(old_review.objects.get(pk=review.pk).rating, 1000000000)
        finally:
            # Restore the full test schema even if the assertion fails.
            old_review.objects.filter(pk=review.pk).update(rating=5)
            MigrationExecutor(connection).migrate(new_target)

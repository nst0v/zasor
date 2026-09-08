import time
from unittest.mock import patch

from django.contrib.messages import get_messages
from django.core.cache import cache
from django.core import signing
from django.test import TestCase, modify_settings
from django.urls import reverse

from services.models import Service

from .forms import LeadForm
from .middleware import ATTRIBUTION_FIELDS, ATTRIBUTION_SESSION_KEY
from .models import Lead


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def make_service(slug="test-svc", is_published=True):
    return Service.objects.create(
        title="Услуга",
        slug=slug,
        short_description="Краткое",
        full_description="Полное",
        hero_title="Заголовок",
        hero_subtitle="Подзаголовок",
        is_published=is_published,
    )


def _form_time():
    """Возвращает валидный form_time токен (10 секунд назад)."""
    return signing.dumps(time.time() - 10)


BASE_LEAD_DATA = {
    "name": "Иван Иванов",
    "phone": "+7 (999) 123-45-67",
    "lead_type": "general",
    "source_page": "/",
    "website": "",  # honeypot пустой
    "consent": True,
}


# ---------------------------------------------------------------------------
# Lead model
# ---------------------------------------------------------------------------

class LeadModelTest(TestCase):
    def test_str(self):
        lead = Lead.objects.create(name="Пётр", phone="89991234567")
        self.assertEqual(str(lead), "Пётр - 89991234567")

    def test_default_lead_type(self):
        lead = Lead.objects.create(name="А", phone="89991234567")
        self.assertEqual(lead.lead_type, Lead.GENERAL)

    def test_is_processed_default_false(self):
        lead = Lead.objects.create(name="А", phone="89991234567")
        self.assertFalse(lead.is_processed)

    def test_ordering_newest_first(self):
        """Модель объявляет ordering по -created_at."""
        self.assertEqual(Lead._meta.ordering, ("-created_at",))


# ---------------------------------------------------------------------------
# LeadForm
# ---------------------------------------------------------------------------

class LeadFormTest(TestCase):
    def _data(self, **overrides):
        d = dict(BASE_LEAD_DATA)
        d["form_time"] = _form_time()
        d.update(overrides)
        return d

    # -- phone validation --

    def test_valid_phone_10_digits(self):
        form = LeadForm(data=self._data(phone="9991234567"))
        self.assertTrue(form.is_valid(), form.errors)

    def test_valid_phone_with_plus7_format(self):
        form = LeadForm(data=self._data(phone="+7 (999) 123-45-67"))
        self.assertTrue(form.is_valid(), form.errors)

    def test_valid_phone_starting_with_8(self):
        form = LeadForm(data=self._data(phone="8(999)1234567"))
        self.assertTrue(form.is_valid(), form.errors)

    def test_phone_is_normalized(self):
        form = LeadForm(data=self._data(phone="8 999 123 45 67"))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["phone"], "+7 (999) 123-45-67")

    def test_invalid_phone_too_many_digits(self):
        form = LeadForm(data=self._data(phone="+7 999 123 45 678"))
        self.assertFalse(form.is_valid())
        self.assertIn("phone", form.errors)

    def test_invalid_phone_too_few_digits(self):
        form = LeadForm(data=self._data(phone="123"))
        self.assertFalse(form.is_valid())
        self.assertIn("phone", form.errors)

    def test_invalid_phone_empty(self):
        form = LeadForm(data=self._data(phone=""))
        self.assertFalse(form.is_valid())

    # -- lead_type validation --

    def test_lead_type_defaults_to_general_when_missing(self):
        form = LeadForm(data=self._data(lead_type=""))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["lead_type"], Lead.GENERAL)

    def test_lead_type_defaults_to_general_when_invalid(self):
        form = LeadForm(data=self._data(lead_type="garbage"))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["lead_type"], Lead.GENERAL)

    def test_valid_lead_type_callback(self):
        form = LeadForm(data=self._data(lead_type=Lead.CALLBACK))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["lead_type"], Lead.CALLBACK)

    def test_valid_lead_type_service(self):
        form = LeadForm(data=self._data(lead_type=Lead.SERVICE))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["lead_type"], Lead.SERVICE)

    # -- honeypot --

    def test_honeypot_filled_makes_form_invalid(self):
        form = LeadForm(data=self._data(website="http://spam.ru"))
        self.assertFalse(form.is_valid())
        self.assertIn("website", form.errors)

    # -- service queryset --

    def test_service_field_only_shows_published(self):
        pub = make_service(slug="pub", is_published=True)
        hidden = make_service(slug="hidden", is_published=False)
        form = LeadForm()
        qs = form.fields["service"].queryset
        self.assertIn(pub, qs)
        self.assertNotIn(hidden, qs)

    # -- name required --

    def test_name_required(self):
        form = LeadForm(data=self._data(name=""))
        self.assertFalse(form.is_valid())
        self.assertIn("name", form.errors)

    def test_name_whitespace_is_normalized(self):
        form = LeadForm(data=self._data(name="  Иван   Иванов  "))
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["name"], "Иван Иванов")

    # -- consent required --

    def test_consent_required(self):
        form = LeadForm(data=self._data(consent=False))
        self.assertFalse(form.is_valid())
        self.assertIn("consent", form.errors)

    def test_without_consent_no_lead_created(self):
        self.client.post(reverse("lead_create"), data={**BASE_LEAD_DATA, "form_time": _form_time(), "consent": False})
        self.assertEqual(Lead.objects.count(), 0)


# ---------------------------------------------------------------------------
# LeadCreateView
# ---------------------------------------------------------------------------

class LeadCreateViewTest(TestCase):
    def setUp(self):
        cache.clear()
        notification_patch = patch("leads.views.send_notification")
        notification_patch.start()
        self.addCleanup(notification_patch.stop)

    def _post(self, **overrides):
        data = dict(BASE_LEAD_DATA)
        data["form_time"] = _form_time()
        data.update(overrides)
        return self.client.post(reverse("lead_create"), data=data)

    def test_valid_post_creates_lead(self):
        self.assertEqual(Lead.objects.count(), 0)
        self._post()
        self.assertEqual(Lead.objects.count(), 1)

    @patch("leads.views.send_notification")
    def test_valid_post_sends_notification(self, send_notification_mock):
        self._post(name="Мария", phone="+7 (999) 000-00-00")
        send_notification_mock.assert_called_once()
        notification = send_notification_mock.call_args.args[0]
        self.assertIn("Заявка #", notification)
        self.assertIn("Мария", notification)
        self.assertIn("+7 (999) 000-00-00", notification)
        self.assertRegex(notification, r"🕒 \d{2}\.\d{2}\.\d{4} \d{2}:\d{2}")
        self.assertIn("Тип: Общая заявка", notification)
        self.assertNotIn("Страница:", notification)

    @patch("leads.views.send_notification")
    def test_notification_includes_problem_description_as_comment(self, send_notification_mock):
        self._post(problem_description="Засорилась раковина")
        notification = send_notification_mock.call_args.args[0]
        self.assertIn("Комментарий: Засорилась раковина", notification)

    @patch("leads.views.send_notification")
    def test_valid_ajax_post_returns_success_json(self, send_notification_mock):
        response = self.client.post(
            reverse("lead_create"),
            data={**BASE_LEAD_DATA, "form_time": _form_time()},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.json()["ok"])
        self.assertEqual(Lead.objects.count(), 1)
        send_notification_mock.assert_called_once()

    def test_invalid_ajax_post_returns_field_errors(self):
        response = self.client.post(
            reverse("lead_create"),
            data={**BASE_LEAD_DATA, "phone": "123", "form_time": _form_time()},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 422)
        self.assertFalse(response.json()["ok"])
        self.assertIn("phone", response.json()["errors"])
        self.assertEqual(Lead.objects.count(), 0)

    def test_valid_post_redirects(self):
        response = self._post()
        self.assertIn(response.status_code, (301, 302))

    def test_valid_post_redirects_to_home_by_default(self):
        response = self._post()
        self.assertRedirects(response, "/", fetch_redirect_response=False)

    def test_valid_post_redirects_to_safe_next(self):
        response = self._post(next="/uslugi/")
        self.assertRedirects(response, "/uslugi/", fetch_redirect_response=False)

    def test_valid_post_ignores_external_next(self):
        """Open redirect: внешний next должен быть отклонён."""
        response = self._post(next="https://evil.example.com/")
        self.assertRedirects(response, "/", fetch_redirect_response=False)

    def test_invalid_post_no_lead_created(self):
        self._post(phone="123")  # слишком короткий
        self.assertEqual(Lead.objects.count(), 0)

    def test_invalid_post_redirects(self):
        response = self._post(phone="123")
        self.assertIn(response.status_code, (301, 302))

    def test_get_method_not_allowed(self):
        response = self.client.get(reverse("lead_create"))
        self.assertEqual(response.status_code, 405)

    def test_lead_source_page_saved(self):
        self._post(source_page="/uslugi/")
        lead = Lead.objects.first()
        self.assertEqual(lead.source_page, "/uslugi/")

    def test_lead_name_and_phone_saved_correctly(self):
        self._post(name="Мария", phone="+7 (999) 000-00-00")
        lead = Lead.objects.first()
        self.assertEqual(lead.name, "Мария")

    def test_honeypot_prevents_lead_creation(self):
        self._post(website="http://spam.ru")
        self.assertEqual(Lead.objects.count(), 0)

    def test_success_message_has_conversion_marker_after_redirect(self):
        response = self.client.post(
            reverse("lead_create"),
            data={**BASE_LEAD_DATA, "form_time": _form_time()},
            follow=True,
        )
        success_messages = list(get_messages(response.wsgi_request))
        self.assertEqual(Lead.objects.count(), 1)
        self.assertEqual(len(success_messages), 1)
        self.assertEqual(success_messages[0].extra_tags, "lead-success")

    def test_invalid_and_spam_forms_have_no_conversion_marker(self):
        for overrides in ({"phone": "123"}, {"website": "https://spam.example"}):
            with self.subTest(overrides=overrides):
                response = self.client.post(
                    reverse("lead_create"),
                    data={**BASE_LEAD_DATA, "form_time": _form_time(), **overrides},
                    follow=True,
                )
                feedback = list(get_messages(response.wsgi_request))
                self.assertTrue(feedback)
                self.assertTrue(all("lead-success" not in message.tags for message in feedback))
        self.assertEqual(Lead.objects.count(), 0)

    @patch("leads.views.is_rate_limited", return_value=True)
    def test_rate_limited_form_has_no_conversion_marker(self, rate_limit_mock):
        response = self._post()
        feedback = list(get_messages(response.wsgi_request))
        self.assertTrue(feedback)
        self.assertTrue(all("lead-success" not in message.tags for message in feedback))
        self.assertEqual(Lead.objects.count(), 0)

    def test_ajax_success_does_not_leave_redirect_conversion_marker(self):
        response = self.client.post(
            reverse("lead_create"),
            data={**BASE_LEAD_DATA, "form_time": _form_time()},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(list(get_messages(response.wsgi_request)), [])

    def test_long_source_page_query_does_not_prevent_valid_lead(self):
        response = self._post(source_page="/uslugi/?utm_campaign=" + "x" * 1000 + "&phone=secret#form")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Lead.objects.get().source_page, "/uslugi/")

    def test_source_path_is_bounded_and_next_keeps_its_query(self):
        response = self._post(source_page="/" + "a" * 500, next="/uslugi/?utm_campaign=same#form")
        self.assertEqual(Lead.objects.get().source_page, "/" + "a" * 254)
        self.assertRedirects(response, "/uslugi/?utm_campaign=same#form", fetch_redirect_response=False)

    def test_malformed_source_page_is_safe(self):
        response = self._post(source_page="http://[broken/?token=secret")
        self.assertRedirects(response, "/", fetch_redirect_response=False)
        self.assertEqual(Lead.objects.get().source_page, "")


@modify_settings(MIDDLEWARE={"append": "leads.middleware.LeadAttributionMiddleware"})
class LeadAttributionTest(TestCase):
    def setUp(self):
        cache.clear()
        notification_patch = patch("leads.views.send_notification")
        notification_patch.start()
        self.addCleanup(notification_patch.stop)

    def _submit(self):
        return self.client.post(
            reverse("lead_create"),
            data={**BASE_LEAD_DATA, "form_time": _form_time()},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )

    def test_campaign_survives_navigation_and_is_saved_with_lead(self):
        campaign = {
            "utm_source": "yandex", "utm_medium": "cpc", "utm_campaign": "search_omsk",
            "utm_content": "ad_123", "utm_term": "прочистка канализации", "yclid": "987654321",
        }
        self.client.get(reverse("home"), campaign)
        self.client.get(reverse("pages:contacts"), {"tab": "phone", "email": "private@example.com"})
        response = self._submit()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Lead.objects.get().advertising_source, {**campaign, "landing_path": "/"})

    def test_new_campaign_replaces_all_old_fields(self):
        self.client.get(reverse("home"), {"utm_source": "yandex", "utm_campaign": "old", "yclid": "123"})
        self.client.get(reverse("pages:contacts"), {"utm_campaign": "new"})
        self._submit()
        self.assertEqual(
            Lead.objects.get().advertising_source,
            {"utm_campaign": "new", "landing_path": reverse("pages:contacts")},
        )

    def test_only_allowed_query_fields_are_saved_and_values_are_bounded(self):
        self.client.get(reverse("home"), {
            **{key: "x" * 1000 for key in ATTRIBUTION_FIELDS},
            "name": "Иван", "phone": "+79991234567", "token": "secret", "email": "private@example.com",
        })
        self._submit()
        self.assertEqual(
            Lead.objects.get().advertising_source,
            {**{key: "x" * 255 for key in ATTRIBUTION_FIELDS}, "landing_path": "/"},
        )

    def test_yclid_alone_is_an_advertising_visit(self):
        self.client.get(reverse("home"), {"yclid": "12345"})
        self._submit()
        self.assertEqual(Lead.objects.get().advertising_source, {"yclid": "12345", "landing_path": "/"})

    def test_untagged_visit_does_not_create_attribution(self):
        self.client.get(reverse("home"), {"phone": "private", "utm_source": " "})
        self.assertNotIn(ATTRIBUTION_SESSION_KEY, self.client.session)
        self._submit()
        self.assertEqual(Lead.objects.get().advertising_source, {})

    def test_attribution_is_not_shared_between_visitors(self):
        from django.test import Client

        self.client.get(reverse("home"), {"utm_campaign": "first_visitor"})
        other_visitor = Client()
        other_visitor.post(
            reverse("lead_create"),
            data={**BASE_LEAD_DATA, "form_time": _form_time()},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(Lead.objects.get().advertising_source, {})


# ---------------------------------------------------------------------------
# global_lead_form context processor
# ---------------------------------------------------------------------------

class GlobalLeadFormContextProcessorTest(TestCase):
    def test_global_lead_form_in_context(self):
        response = self.client.get(reverse("home"))
        self.assertIn("global_lead_form", response.context)

    def test_global_lead_form_is_lead_form_instance(self):
        response = self.client.get(reverse("home"))
        self.assertIsInstance(response.context["global_lead_form"], LeadForm)

    def test_global_lead_form_source_page_set(self):
        response = self.client.get(reverse("home"))
        form = response.context["global_lead_form"]
        self.assertEqual(form.initial.get("source_page"), "/")

    def test_lead_form_has_visible_labels_and_status_region(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Как к вам обращаться")
        self.assertContains(response, "Телефон для связи")
        self.assertContains(response, 'data-lead-form-status', html=False)

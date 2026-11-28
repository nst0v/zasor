import time
from unittest.mock import patch

from django.core import signing
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from .models import Lead


class LeadFormRecoveryTest(TestCase):
    def setUp(self):
        cache.clear()
        self.now = time.time()
        notification_patch = patch("leads.views.send_notification")
        self.notification = notification_patch.start()
        self.addCleanup(notification_patch.stop)

    def token(self, issued_at):
        with patch("core.forms.time.time", return_value=issued_at):
            return signing.dumps(issued_at)

    def submit(self, token, *, at=None, ajax=True, **overrides):
        data = {
            "name": "Иван Иванов",
            "phone": "+7 (999) 123-45-67",
            "problem_description": "Вода не уходит в раковине",
            "source_page": "/kontakty/",
            "lead_type": "general",
            "website": "",
            "consent": "on",
            "form_time": token,
            **overrides,
        }
        headers = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"} if ajax else {}
        with patch("core.forms.time.time", return_value=self.now if at is None else at):
            return self.client.post(reverse("lead_create"), data, **headers)

    def test_expired_form_recovers_after_wait_without_creating_an_early_lead(self):
        response = self.submit(self.token(self.now - 7200))
        self.assertEqual(response.status_code, 422)
        error = response.json()
        self.assertIn("Срок действия формы истёк", error["message"])
        self.assertEqual(error["message"], error["errors"]["form_time"][0])
        refreshed = error["form_time"]
        self.assertAlmostEqual(signing.loads(refreshed), self.now, places=4)
        self.assertEqual(Lead.objects.count(), 0)
        self.notification.assert_not_called()

        early = self.submit(refreshed, at=self.now + 1)
        self.assertEqual(early.status_code, 422)
        self.assertIn("слишком быстро", early.json()["message"])
        self.assertNotIn("form_time", early.json())
        self.assertEqual(Lead.objects.count(), 0)

        success = self.submit(refreshed, at=self.now + 3.1)
        self.assertEqual(success.status_code, 201)
        lead = Lead.objects.get()
        self.assertEqual(lead.name, "Иван Иванов")
        self.assertEqual(lead.problem_description, "Вода не уходит в раковине")
        self.notification.assert_called_once()

    def test_invalid_signature_has_its_own_visible_message_and_a_new_token(self):
        response = self.submit("tampered")
        self.assertEqual(response.status_code, 422)
        self.assertIn("подлинность формы", response.json()["message"])
        self.assertAlmostEqual(signing.loads(response.json()["form_time"]), self.now, places=4)
        self.assertFalse(Lead.objects.exists())
        self.notification.assert_not_called()

    def test_missing_token_has_an_actionable_message_and_can_be_replaced(self):
        response = self.submit("")
        self.assertEqual(response.status_code, 422)
        self.assertIn("Не удалось проверить форму", response.json()["message"])
        self.assertIn("3 секунды", response.json()["message"])
        self.assertAlmostEqual(signing.loads(response.json()["form_time"]), self.now, places=4)
        self.assertFalse(Lead.objects.exists())

    def test_too_fast_form_keeps_its_token_until_the_original_wait_passes(self):
        token = self.token(self.now)
        response = self.submit(token, at=self.now + 2.9)
        self.assertEqual(response.status_code, 422)
        self.assertIn("слишком быстро", response.json()["message"])
        self.assertNotIn("form_time", response.json())
        self.assertFalse(Lead.objects.exists())
        self.assertEqual(self.submit(token, at=self.now + 3.1).status_code, 201)
        self.assertEqual(Lead.objects.count(), 1)

    def test_token_recovery_does_not_bypass_the_honeypot(self):
        response = self.submit("tampered", website="https://spam.example")
        refreshed = response.json()["form_time"]
        retry = self.submit(refreshed, at=self.now + 3.1, website="https://spam.example")
        self.assertEqual(retry.status_code, 422)
        self.assertIn("website", retry.json()["errors"])
        self.assertFalse(Lead.objects.exists())
        self.notification.assert_not_called()

    def test_recovered_form_still_obeys_the_rate_limit(self):
        refreshed = self.submit(self.token(self.now - 7200)).json()["form_time"]
        with patch("leads.views.is_rate_limited", return_value=True) as limit:
            response = self.submit(refreshed, at=self.now + 3.1)
        self.assertEqual(response.status_code, 429)
        limit.assert_called_once()
        self.assertFalse(Lead.objects.exists())
        self.notification.assert_not_called()

    def test_regular_field_errors_do_not_replace_a_usable_token(self):
        response = self.submit(self.token(self.now - 10), phone="123")
        self.assertEqual(response.status_code, 422)
        self.assertIn("phone", response.json()["errors"])
        self.assertNotIn("form_time", response.json())
        self.assertFalse(Lead.objects.exists())

    def test_non_ajax_expiry_uses_the_specific_visible_flash_message(self):
        response = self.submit(self.token(self.now - 7200), ajax=False)
        self.assertEqual(response.status_code, 302)
        page = self.client.get(response["Location"])
        self.assertContains(page, "Срок действия формы истёк")
        self.assertNotContains(page, "lead-success")
        self.assertFalse(Lead.objects.exists())

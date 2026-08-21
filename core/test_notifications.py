import json
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from .notifications import send_max, send_notification


class MaxNotificationTest(SimpleTestCase):
    @override_settings(MAX_BOT_TOKEN="max-token", MAX_CHAT_ID="12345", MAX_USER_ID="")
    @patch("core.notifications.urllib.request.urlopen")
    def test_send_max_uses_official_endpoint_and_plain_text(self, urlopen):
        sent = send_max("📬 <b>Заявка #1</b>\n📞 <a href=\"tel:+7999\">+7 999</a>")

        self.assertTrue(sent)
        request = urlopen.call_args.args[0]
        self.assertEqual(
            request.full_url,
            "https://platform-api2.max.ru/messages?chat_id=12345",
        )
        self.assertEqual(request.get_header("Authorization"), "max-token")
        self.assertEqual(
            json.loads(request.data.decode("utf-8")),
            {"text": "📬 Заявка #1\n📞 +7 999"},
        )

    @override_settings(MAX_BOT_TOKEN="", MAX_CHAT_ID="", MAX_USER_ID="")
    @patch("core.notifications.urllib.request.urlopen")
    def test_send_max_without_credentials_does_not_call_api(self, urlopen):
        self.assertFalse(send_max("test"))
        urlopen.assert_not_called()


class NotificationRoutingTest(SimpleTestCase):
    @override_settings(NOTIFICATION_CHANNEL="both")
    @patch("core.notifications.send_telegram")
    @patch("core.notifications.send_max")
    def test_both_sends_to_max_and_telegram(self, send_max_mock, send_telegram_mock):
        send_notification("test")
        send_max_mock.assert_called_once_with("test")
        send_telegram_mock.assert_called_once_with("test")

    @override_settings(NOTIFICATION_CHANNEL="max")
    @patch("core.notifications.send_telegram")
    @patch("core.notifications.send_max")
    def test_max_channel_does_not_send_to_telegram(self, send_max_mock, send_telegram_mock):
        send_notification("test")
        send_max_mock.assert_called_once_with("test")
        send_telegram_mock.assert_not_called()

import os
import runpy
from pathlib import Path
from unittest.mock import patch

from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase


class SecuritySettingsTest(SimpleTestCase):
    def load_settings(self, **environment):
        values = {"DEBUG": "False", "SECRET_KEY": "isolated-settings-test-key-with-more-than-fifty-characters"}
        values.update(environment)
        with patch.dict(os.environ, values, clear=True), patch("environ.Env.read_env"):
            return runpy.run_path(str(Path(__file__).resolve().parents[1] / "config" / "settings.py"))

    def test_production_cookies_require_https(self):
        settings = self.load_settings()
        self.assertTrue(settings["SESSION_COOKIE_SECURE"])
        self.assertTrue(settings["CSRF_COOKIE_SECURE"])

    def test_local_http_and_direct_connections_work_by_default(self):
        settings = self.load_settings(DEBUG="True")
        self.assertFalse(settings["SESSION_COOKIE_SECURE"])
        self.assertFalse(settings["CSRF_COOKIE_SECURE"])
        self.assertEqual(settings["RATE_LIMIT_TRUSTED_PROXIES"], [])

    def test_proxy_trust_can_be_restricted_to_a_unix_socket(self):
        settings = self.load_settings(RATE_LIMIT_TRUSTED_PROXIES="unix")
        self.assertEqual(settings["RATE_LIMIT_TRUSTED_PROXIES"], ["unix"])

    def test_production_rejects_missing_or_example_secret(self):
        for key in ("", "dev-only-secret-key", "replace-with-a-local-development-key"):
            with self.subTest(key=key), self.assertRaises(ImproperlyConfigured):
                self.load_settings(SECRET_KEY=key)

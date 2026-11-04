from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone as datetime_timezone
from unittest.mock import patch

from django.core.cache import cache
from django.db import OperationalError, close_old_connections
from django.test import RequestFactory, SimpleTestCase, TestCase, TransactionTestCase, override_settings

from .models import RateLimitBucket
from .spam import _get_ip, is_rate_limited


@override_settings(RATE_LIMIT_TRUSTED_PROXIES=[])
class ClientIPTest(SimpleTestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_direct_client_cannot_change_ip_with_forwarded_header(self):
        request = self.factory.post("/", REMOTE_ADDR="198.51.100.20", HTTP_X_FORWARDED_FOR="203.0.113.5")
        self.assertEqual(_get_ip(request), "198.51.100.20")

    def test_loopback_is_not_implicitly_trusted(self):
        request = self.factory.post("/", HTTP_X_FORWARDED_FOR="203.0.113.5")
        self.assertEqual(_get_ip(request), "127.0.0.1")

    @override_settings(RATE_LIMIT_TRUSTED_PROXIES=["127.0.0.1"])
    def test_single_trusted_proxy_uses_rightmost_address(self):
        request = self.factory.post("/", HTTP_X_FORWARDED_FOR="203.0.113.5, 198.51.100.20")
        self.assertEqual(_get_ip(request), "198.51.100.20")

    @override_settings(RATE_LIMIT_TRUSTED_PROXIES=["unix"])
    def test_configured_unix_proxy_preserves_client_separation(self):
        for address in ("198.51.100.20", "203.0.113.5"):
            request = self.factory.post("/", REMOTE_ADDR="", HTTP_X_FORWARDED_FOR=address)
            self.assertEqual(_get_ip(request), address)

    def test_missing_peer_does_not_implicitly_trust_forwarded_header(self):
        request = self.factory.post("/", REMOTE_ADDR="", HTTP_X_FORWARDED_FOR="203.0.113.5")
        self.assertEqual(_get_ip(request), "unknown")

    @override_settings(RATE_LIMIT_TRUSTED_PROXIES=["127.0.0.1"])
    def test_invalid_forwarded_address_falls_back_to_peer(self):
        request = self.factory.post("/", HTTP_X_FORWARDED_FOR="203.0.113.5, invalid")
        self.assertEqual(_get_ip(request), "127.0.0.1")

    def test_equivalent_ipv6_addresses_are_normalized(self):
        request = self.factory.post("/", REMOTE_ADDR="2001:0db8:0000::1")
        self.assertEqual(_get_ip(request), "2001:db8::1")


@override_settings(RATE_LIMIT_TRUSTED_PROXIES=[])
class RateLimitTest(TestCase):
    def setUp(self):
        self.request = RequestFactory().post("/", REMOTE_ADDR="198.51.100.20")

    def test_allowance_is_shared_between_requests_and_survives_cache_clear(self):
        self.assertFalse(is_rate_limited(self.request, "lead", 2, 3600))
        cache.clear()
        other_request = RequestFactory().post("/", REMOTE_ADDR="198.51.100.20")
        self.assertFalse(is_rate_limited(other_request, "lead", 2, 3600))
        self.assertTrue(is_rate_limited(self.request, "lead", 2, 3600))
        self.assertEqual(RateLimitBucket.objects.get().count, 2)

    def test_clients_and_form_types_have_separate_allowances(self):
        other_request = RequestFactory().post("/", REMOTE_ADDR="203.0.113.5")
        self.assertFalse(is_rate_limited(self.request, "lead", 1, 3600))
        self.assertFalse(is_rate_limited(self.request, "review", 1, 3600))
        self.assertFalse(is_rate_limited(other_request, "lead", 1, 3600))
        self.assertTrue(is_rate_limited(self.request, "lead", 1, 3600))

    def test_next_window_resets_allowance_and_cleans_expired_buckets(self):
        RateLimitBucket.objects.create(key="old", count=1, expires_at=datetime.fromtimestamp(0, tz=datetime_timezone.utc))
        with patch("core.spam.time.time", return_value=7201):
            self.assertFalse(is_rate_limited(self.request, "lead", 1, 3600))
            self.assertTrue(is_rate_limited(self.request, "lead", 1, 3600))
        with patch("core.spam.time.time", return_value=10800):
            self.assertFalse(is_rate_limited(self.request, "lead", 1, 3600))
        self.assertEqual(RateLimitBucket.objects.count(), 1)

    def test_rejected_requests_do_not_extend_window_or_increment_count(self):
        self.assertFalse(is_rate_limited(self.request, "lead", 1, 3600))
        original_expiry = RateLimitBucket.objects.get().expires_at
        self.assertTrue(is_rate_limited(self.request, "lead", 1, 3600))
        bucket = RateLimitBucket.objects.get()
        self.assertEqual(bucket.count, 1)
        self.assertEqual(bucket.expires_at, original_expiry)
        self.assertNotIn("198.51.100.20", bucket.key)

    @patch("core.spam.time.sleep")
    @patch("core.spam._consume_once", side_effect=[OperationalError("database is locked"), False])
    def test_transient_database_lock_is_retried(self, consume, sleep):
        self.assertFalse(is_rate_limited(self.request, "lead", 1, 3600))
        self.assertEqual(consume.call_count, 2)
        sleep.assert_called_once()

    @patch("core.spam.time.sleep")
    @patch("core.spam._consume_once", side_effect=OperationalError("database is locked"))
    def test_unavailable_storage_fails_closed_after_bounded_retry(self, consume, sleep):
        with self.assertLogs("core.spam", level="WARNING"):
            self.assertTrue(is_rate_limited(self.request, "lead", 1, 3600))
        self.assertEqual(consume.call_count, 3)


@override_settings(RATE_LIMIT_TRUSTED_PROXIES=[])
class ConcurrentRateLimitTest(TransactionTestCase):
    def test_concurrent_connections_cannot_exceed_one_shared_allowance(self):
        def consume(_):
            close_old_connections()
            try:
                request = RequestFactory().post("/", REMOTE_ADDR="198.51.100.20")
                return not is_rate_limited(request, "lead", 5, 3600)
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=4) as workers:
            accepted = sum(workers.map(consume, range(16)))
        self.assertLessEqual(accepted, 5)
        self.assertEqual(RateLimitBucket.objects.get().count, accepted)
        # A lock may conservatively reject a concurrent request. The remaining
        # allowances stay available and the counter still stops exactly at 5.
        for _ in range(5):
            accepted += consume(None)
        self.assertEqual(accepted, 5)
        self.assertEqual(RateLimitBucket.objects.get().count, 5)

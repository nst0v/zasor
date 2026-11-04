import hashlib
import ipaddress
import logging
import time
from datetime import datetime, timezone

from django.conf import settings
from django.db import OperationalError
from django.db.models import F

from .models import RateLimitBucket

logger = logging.getLogger(__name__)


def _normalize_ip(value):
    try:
        address = ipaddress.ip_address(value.strip())
    except (AttributeError, ValueError):
        return None
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped:
        return str(address.ipv4_mapped)
    return address.compressed


def _get_ip(request) -> str:
    peer = request.META.get("REMOTE_ADDR", "")
    peer_ip = _normalize_ip(peer)
    trusted = getattr(settings, "RATE_LIMIT_TRUSTED_PROXIES", ())
    trusted_ips = {_normalize_ip(value) for value in trusted if value != "unix"}
    trusted_ips.discard(None)
    trusted_peer = (not peer and "unix" in trusted) or peer_ip in trusted_ips
    if trusted_peer:
        # A single nginx hop appends its actual client address on the right.
        # Never accept a client-controlled address from the left of the chain.
        xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
        forwarded_ip = _normalize_ip(xff.rsplit(",", 1)[-1])
        if forwarded_ip:
            return forwarded_ip
    return peer_ip or "unknown"


def _consume_once(key, expires_at, now, limit):
    # This simple model has no relations: Django can delete expired counters
    # directly. Active counters never accumulate beyond their fixed window.
    RateLimitBucket.objects.filter(expires_at__lte=now).delete()
    RateLimitBucket.objects.get_or_create(key=key, defaults={"expires_at": expires_at})
    # The condition and increment execute in one statement, so all Gunicorn
    # workers share one exact allowance without a read/modify/write race.
    return not RateLimitBucket.objects.filter(key=key, count__lt=limit).update(count=F("count") + 1)


def is_rate_limited(request, key_prefix: str, limit: int, window: int) -> bool:
    """Consume one allowance from a shared fixed window, or return True."""
    if limit <= 0 or window <= 0:
        raise ValueError("Rate limit and window must be positive.")
    ip = _get_ip(request)
    timestamp = time.time()
    window_start = int(timestamp // window) * window
    key = hashlib.sha256(f"{key_prefix}:{ip}:{window}:{window_start}".encode()).hexdigest()
    now = datetime.fromtimestamp(timestamp, tz=timezone.utc)
    expires_at = datetime.fromtimestamp(window_start + window, tz=timezone.utc)
    for attempt in range(3):
        try:
            return _consume_once(key, expires_at, now, limit)
        except OperationalError as error:
            # SQLite normally waits for writers itself. Shared-cache tests and
            # transient table locks can fail immediately; retry briefly, then
            # keep the form protected rather than silently bypassing its limit.
            if "locked" in str(error).lower() and attempt < 2:
                time.sleep(0.02 * (attempt + 1))
                continue
            logger.warning("Rate limit storage unavailable; request limited", exc_info=True)
            return True

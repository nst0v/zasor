from django.core.cache import cache


def _get_ip(request) -> str:
    xff = request.META.get("HTTP_X_FORWARDED_FOR")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def is_rate_limited(request, key_prefix: str, limit: int, window: int) -> bool:
    """Returns True if the IP has exceeded the rate limit (limit requests per window seconds)."""
    ip = _get_ip(request)
    cache_key = f"rl:{key_prefix}:{ip}"
    count = cache.get(cache_key, 0)
    if count >= limit:
        return True
    cache.set(cache_key, count + 1, window)
    return False

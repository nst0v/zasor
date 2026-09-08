import re

from django.conf import settings as django_settings

from .models import SiteSettings


def _opening_hours_label(schema_value, fallback):
    """Convert the common Schema.org schedule into compact Russian UI copy."""
    match = re.fullmatch(r"Mo-Su\s+(\d{2}:\d{2})-(\d{2}:\d{2})", (schema_value or "").strip())
    if match:
        return f"Ежедневно {match.group(1)}–{match.group(2)}"
    return fallback


def site_settings(request):
    settings = SiteSettings.load()
    phone_digits = "".join(ch for ch in settings.phone if ch.isdigit() or ch == "+")
    if phone_digits.startswith("8"):
        phone_digits = "+7" + phone_digits[1:]
    return {
        "site_settings": settings,
        "phone_href": f"tel:{phone_digits}",
        "header_hours": _opening_hours_label(settings.opening_hours_schema, settings.work_time),
        "yandex_metrica_id": django_settings.YANDEX_METRICA_ID,
        "yandex_metrica_webvisor": django_settings.YANDEX_METRICA_WEBVISOR,
    }

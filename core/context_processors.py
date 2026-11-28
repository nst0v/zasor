import re

from django.conf import settings as django_settings

from .models import SiteSettings
from .seo import canonical_url, json_ld, public_url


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
    business = {
        "@context": "https://schema.org",
        "@type": "Plumber",
        "@id": public_url("/#organization"),
        "name": settings.company_name,
        "url": public_url(),
        "telephone": settings.phone,
        "address": {
            "@type": "PostalAddress",
            "addressLocality": settings.city,
            "addressRegion": "Омская область",
            "addressCountry": "RU",
            "streetAddress": settings.address,
        },
        "areaServed": settings.city,
        "openingHours": settings.opening_hours_schema,
        "priceRange": "₽-₽₽",
    }
    if settings.email:
        business["email"] = settings.email
    if settings.avito_link:
        business["sameAs"] = [settings.avito_link]
    return {
        "site_settings": settings,
        "phone_href": f"tel:{phone_digits}",
        "header_hours": _opening_hours_label(settings.opening_hours_schema, settings.work_time),
        "yandex_metrica_id": django_settings.YANDEX_METRICA_ID,
        "yandex_metrica_webvisor": django_settings.YANDEX_METRICA_WEBVISOR,
        "public_site_url": django_settings.PUBLIC_SITE_URL,
        "canonical_url": canonical_url(request),
        "local_business_json": json_ld(business),
        "seo_noindex": request.path.startswith(("/admin/", "/zayavka/")),
    }

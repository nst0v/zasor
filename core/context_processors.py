from .models import SiteSettings


def site_settings(request):
    settings = SiteSettings.load()
    phone_digits = "".join(ch for ch in settings.phone if ch.isdigit() or ch == "+")
    if phone_digits.startswith("8"):
        phone_digits = "+7" + phone_digits[1:]
    return {"site_settings": settings, "phone_href": f"tel:{phone_digits}"}

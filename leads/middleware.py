from urllib.parse import urlsplit


ATTRIBUTION_SESSION_KEY = "lead_advertising_source"
ATTRIBUTION_FIELDS = (
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_content",
    "utm_term",
    "yclid",
)
ATTRIBUTION_VALUE_MAX_LENGTH = 255
SOURCE_PATH_MAX_LENGTH = 255


def source_path(value):
    """Keep a bounded page path without a host, query string or fragment."""
    try:
        path = urlsplit(value or "").path
    except ValueError:
        return ""
    if not path.startswith("/") or path.startswith("//") or "\\" in path:
        return ""
    return "".join(char for char in path if char.isprintable())[:SOURCE_PATH_MAX_LENGTH]


class LeadAttributionMiddleware:
    """Remember the latest tagged visit until another campaign replaces it."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == "GET":
            attribution = {
                key: request.GET[key].strip()[:ATTRIBUTION_VALUE_MAX_LENGTH]
                for key in ATTRIBUTION_FIELDS
                if request.GET.get(key, "").strip()
            }
            if attribution:
                attribution["landing_path"] = source_path(request.path)
                # Replace the whole visit; partial tags must not mix campaigns.
                request.session[ATTRIBUTION_SESSION_KEY] = attribution
        return self.get_response(request)

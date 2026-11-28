"""Stable public URLs and JSON data safe to embed inside an HTML script."""

import json
from urllib.parse import urlencode

from django.conf import settings
from django.utils.encoding import iri_to_uri


def public_url(path="/"):
    # Only site-relative paths are accepted; never turn user input into a host.
    return settings.PUBLIC_SITE_URL + iri_to_uri("/" + path.lstrip("/"))


def canonical_url(request):
    path = request.path
    query = ""
    if request.resolver_match and request.resolver_match.view_name == "reviews:list":
        page = request.GET.get("page", "")
        if page == "last" or (len(page) <= 12 and page.isdecimal() and int(page) > 1):
            query = "?" + urlencode({"page": str(int(page)) if page.isdecimal() else page})
    return public_url(path) + query


def json_ld(value):
    # Serialize the whole structure, including optional fields and arrays.
    # Escaping HTML delimiters prevents user content ending the script tag.
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).translate(
        {ord("<"): r"\u003C", ord(">"): r"\u003E", ord("&"): r"\u0026"}
    )

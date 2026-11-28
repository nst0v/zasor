from urllib.parse import urlsplit

from django.conf import settings
from django.http import HttpResponsePermanentRedirect
from django.urls import is_valid_path


class PublicSeoMiddleware:
    """Consolidate public hosts; TLS redirects belong to the terminating proxy."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = urlsplit(settings.PUBLIC_SITE_URL)
        incoming_host = request.get_host()
        incoming = urlsplit("//" + incoming_host)
        public_aliases = {origin.hostname, "www." + origin.hostname}
        if request.method in {"GET", "HEAD"} and incoming.hostname in public_aliases:
            # Internal Unix-socket health checks intentionally use HTTP. Do not
            # infer TLS from proxy headers here or redirect the canonical host:
            # nginx owns HTTP -> HTTPS and must preserve its own ACME exception.
            if incoming_host != origin.netloc:
                path = request.path
                # Resolve a missing slash in the same hop as the host/scheme.
                if settings.APPEND_SLASH and not path.endswith("/"):
                    if not is_valid_path(path) and is_valid_path(path + "/"):
                        path += "/"
                target = settings.PUBLIC_SITE_URL + request.get_full_path(force_append_slash=path != request.path)
                return HttpResponsePermanentRedirect(target)

        response = self.get_response(request)
        if request.path.startswith(("/admin/", "/zayavka/")):
            response["X-Robots-Tag"] = "noindex, nofollow"
        elif response.status_code >= 400:
            response["X-Robots-Tag"] = "noindex, follow"
        return response

from urllib.parse import urlsplit

from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from services.models import Service
from .seo import public_url

_STATIC_PRIORITIES = {
    "home": 1.0,
    "services:list": 0.9,
    "services:prices": 0.8,
    "pages:contacts": 0.8,
    "reviews:list": 0.7,
    "pages:about": 0.7,
    "pages:privacy": 0.3,
    "pages:consent": 0.3,
}


class PublicSitemap(Sitemap):
    protocol = "https"

    def get_urls(self, page=1, site=None, protocol=None):
        urls = super().get_urls(page=page, site=site, protocol="https")
        for entry in urls:
            entry["location"] = public_url(urlsplit(entry["location"]).path)
        return urls


class StaticViewSitemap(PublicSitemap):
    changefreq = "weekly"

    def items(self):
        return list(_STATIC_PRIORITIES.keys())

    def priority(self, item):
        return _STATIC_PRIORITIES.get(item, 0.5)

    def location(self, item):
        return reverse(item)


class ServiceSitemap(PublicSitemap):
    changefreq = "weekly"
    priority = 0.9

    def items(self):
        return Service.objects.filter(is_published=True)

    def lastmod(self, obj):
        return obj.updated_at

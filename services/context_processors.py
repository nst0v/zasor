from django.core.cache import cache

from .models import Service


def published_services(request):
    services = cache.get("published_services_list")
    if services is None:
        services = list(Service.objects.filter(is_published=True).order_by("sort_order")[:8])
        cache.set("published_services_list", services, 300)
    return {"nav_services": services}

from django import template
from django.urls import reverse
from django.utils.safestring import mark_safe

from core.seo import json_ld, public_url

register = template.Library()


@register.simple_tag
def faq_schema(faqs):
    """Serialize exactly the published questions shown in the page HTML."""
    data = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": faq.question,
                "acceptedAnswer": {"@type": "Answer", "text": faq.answer},
            }
            for faq in faqs
            if faq.is_published
        ],
    }
    return mark_safe(json_ld(data))


@register.simple_tag
def service_schema(service, site_settings):
    url = public_url(service.get_absolute_url())
    return mark_safe(json_ld({
        "@context": "https://schema.org",
        "@type": "Service",
        "@id": f"{url}#service",
        "url": url,
        "name": service.title,
        "description": service.seo_description or service.short_description,
        "areaServed": {"@type": "City", "name": site_settings.city},
        "provider": {"@id": public_url("/#organization")},
    }))


@register.inclusion_tag("partials/breadcrumbs.html", takes_context=True)
def seo_breadcrumbs(context):
    request = context["request"]
    match = request.resolver_match
    if not match or match.view_name == "home" or context.get("seo_noindex"):
        return {}
    labels = {
        "services:list": "Услуги",
        "services:prices": "Цены",
        "pages:about": "О компании",
        "pages:contacts": "Контакты",
        "pages:privacy": "Политика конфиденциальности",
        "pages:consent": "Согласие на обработку персональных данных",
        "reviews:list": "Отзывы",
    }
    items = [{"name": "Главная", "url": reverse("home")}]
    if match.view_name == "services:detail" and context.get("service"):
        service = context["service"]
        items.append({"name": "Услуги", "url": reverse("services:list")})
        items.append({"name": service.title, "url": service.get_absolute_url()})
    elif match.view_name in labels:
        label = labels[match.view_name]
        page = context.get("page_obj")
        if page and page.number > 1:
            label += f" — страница {page.number}"
        items.append({"name": label, "url": request.path})
    else:
        return {}
    data = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {
                "@type": "ListItem",
                "position": position,
                "name": item["name"],
                "item": context["canonical_url"] if position == len(items) else public_url(item["url"]),
            }
            for position, item in enumerate(items, start=1)
        ],
    }
    return {"items": items, "breadcrumb_json": mark_safe(json_ld(data))}

"""Read current published prices without copying tariff values into services."""

from .models import PriceItem


SERVICE_PRICE_TITLES = {
    "mekhanicheskaya-prochistka": "Механическая прочистка засора",
    "gidrodinamicheskaya-prochistka": "Гидродинамическая промывка",
    "videoinspetsiya-kanalizacionnyh-trub": "Видеоинспекция труб",
    "santehnik-v-kvartire": "Вызов сантехника",
    "otogrev-kanalizacii": "Отогрев канализации",
    "otogrev-vodoprovoda-parogeneratorom": "Отогрев водопровода парогенератором",
    "otogrev-livnevoy-kanalizacii": "Отогрев ливневой канализации",
}


def attach_service_prices(services):
    """Set .price_item in one price query, retaining the original collection.

    QuerySets are evaluated in place so their cached model instances retain the
    attribute during template rendering. Missing or ambiguous prices use None.
    """
    service_rows = list(services)
    titles = {SERVICE_PRICE_TITLES[item.slug] for item in service_rows if item.slug in SERVICE_PRICE_TITLES}
    prices_by_title = {}
    if titles:
        for price in PriceItem.objects.filter(is_published=True, title__in=titles):
            # Preserve exact title matching under MySQL's insensitive collation.
            if price.title in titles:
                prices_by_title[price.title] = None if price.title in prices_by_title else price
    for service in service_rows:
        service.price_item = prices_by_title.get(SERVICE_PRICE_TITLES.get(service.slug))
    return services


def format_starting_price(price_item):
    """A negotiable, unpublished or missing amount must not expose an old price."""
    if (
        price_item is None
        or not price_item.is_published
        or price_item.is_negotiable
        or price_item.price_from is None
    ):
        return ""
    price = f"от {price_item.price_from} ₽"
    unit = price_item.unit.strip()
    return f"{price} {unit}" if unit else price


def service_description_with_price(service):
    description = service.seo_description or service.short_description
    starting_price = format_starting_price(getattr(service, "price_item", None))
    if not starting_price:
        return description
    text = description.rstrip()
    if text:
        text += " " if text.endswith((".", "!", "?", "…")) else ". "
    ending = "" if starting_price.endswith((".", "!", "?", "…")) else "."
    return f"{text}Стоимость — {starting_price}{ending}"

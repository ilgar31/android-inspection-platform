import re
from datetime import datetime, timedelta

from .models import Offer, QualityPolicy, Query
from .normalization import clean


def rejection(
    offer: Offer, query: Query, policy: QualityPolicy, at: datetime, *, aliases=None
) -> str | None:
    for name in ("manufacturer", "model", "storage_gb"):
        value = getattr(offer, name)
        expected = getattr(query, name)
        if value is None:
            return "UNKNOWN_" + name.upper()
        if (clean(value) if isinstance(value, str) else value) != (
            clean(expected) if isinstance(expected, str) else expected
        ):
            return "WRONG_" + name.upper()
    for name in ("ram_gb", "variant", "region"):
        expected = getattr(query, name)
        if expected is not None:
            value = getattr(offer, name)
            if value is None:
                return "UNKNOWN_" + name.upper()
            if (clean(value) if isinstance(value, str) else value) != (
                clean(expected) if isinstance(expected, str) else expected
            ):
                return "WRONG_" + name.upper()
    if offer.condition == "unknown" or offer.seller_type == "unknown":
        return "UNKNOWN_SEGMENT"
    if offer.condition != query.condition or offer.seller_type != query.seller_type:
        return "OTHER_SEGMENT"
    if offer.price is None or offer.price <= 0 or offer.currency != "RUB":
        return "INVALID_OR_NON_RUB_PRICE"
    if not offer.url:
        return "MISSING_PUBLIC_LINK"
    if offer.availability != "active":
        return "INACTIVE_OR_UNKNOWN_AVAILABILITY"
    if any(
        t is not None and t > at
        for t in (
            offer.fetched_at,
            offer.published_at,
            offer.updated_at,
        )
    ):
        return "FUTURE_TIMESTAMP"
    if offer.published_at and at - offer.published_at > timedelta(days=policy.publication_days):
        return "PUBLICATION_TOO_OLD"
    title = clean(offer.title)
    patterns = (
        (
            r"\b(чехол|стекло|защитное|кабель|держатель|зарядка|аккумулятор|case|cover)\b",
            "ACCESSORY",
        ),
        (r"\b(дисплей|шлейф|плата|запчасти|запчасть|spares)\b", "PART"),
        (r"\b(копия|реплика|муляж|replica)\b", "COPY"),
        (r"\b(разбор|разборку|донор)\b", "FOR_PARTS"),
        (r"\b(месяц|мес|ежемесячно|рассрочка|платеж|платёж|подписка|monthly)\b", "PAYMENT"),
        (r"\bот\s+\d", "PRICE_FROM"),
    )
    for pattern, reason in patterns:
        if re.search(pattern, title):
            return reason
    if offer.condition == "used" and re.search(
        r"\b(нерабочий|неисправный|разбитый|восстановленный|новый|refurbished|new)\b"
        r"|периодически перезагружается",
        title,
    ):
        return "CONDITION_CONFLICT"
    names = [
        query.model,
        *[key for key, value in (aliases or {}).items() if clean(value) == clean(query.model)],
    ]
    matches = [re.search(r"\b" + re.escape(clean(name)) + r"\b(.*)", title) for name in names]
    if not any(
        match and not re.match(r"\s*(?:(?:pro|max|plus|ultra|lite|fe)\b|\+)", match[1])
        for match in matches
    ):
        return "TITLE_MODEL_CONFLICT"
    storage = set(
        re.findall(
            r"\b(?:\d{1,2}\s*/\s*)?(\d{2,4})\s*(?:gb|гб)\b",
            offer.title,
            re.I,
        )
    )
    storage.update(re.findall(r"\b\d{1,2}\s*/\s*(\d{2,4})\b", offer.title))
    if storage and storage != {str(query.storage_gb)}:
        return "TITLE_STORAGE_CONFLICT"
    return None

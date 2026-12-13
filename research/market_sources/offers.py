"""Pure research normalization. Synthetic tests are never market evidence."""

import re
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal
from statistics import median, quantiles
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Offer(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: Literal["market-offer/1"] = "market-offer/1"
    source: str
    external_id: str | None
    url: str | None
    original_title: str
    manufacturer: str | None
    model: str | None
    storage_gb: int | None = Field(strict=True, gt=0)
    condition: Literal["used", "new", "refurbished", "defective", "unknown"]
    price: Decimal | None = Field(gt=0)
    currency: str | None
    region: str | None
    seller_type: Literal["private", "retail", "unknown"]
    published_at: datetime | None
    fetched_at: datetime

    @field_validator("price", mode="before")
    @classmethod
    def exact_money(cls, value):
        if isinstance(value, (float, bool)):
            raise ValueError("Money must be a decimal string, Decimal or integer")
        return value

    @field_validator("published_at", "fetched_at")
    @classmethod
    def aware_time(cls, value):
        if value is not None and value.utcoffset() is None:
            raise ValueError("UTC offset is required")
        return value

    @field_validator("original_title")
    @classmethod
    def no_contacts(cls, value):
        if re.search(r"@|(?:\+7|\b8)[\s()-]*\d[\d\s()-]{8,}", value):
            raise ValueError("Contact-like title must not be stored")
        return value

    @field_validator("url")
    @classmethod
    def public_url(cls, value):
        if value is not None:
            url = urlsplit(value)
            if (
                url.scheme != "https"
                or not url.hostname
                or url.username is not None
                or url.query
                or url.fragment
            ):
                raise ValueError("Only canonical HTTPS URLs without credentials/query/fragment")
        return value


def clean(value: str) -> str:
    return " ".join(re.findall(r"[a-zа-яё0-9+]+", value.casefold()))


def parse_price(text: str | None) -> Decimal | None:
    if text is None:
        return None
    value = text.replace("\u00a0", " ").replace("\u202f", " ").strip()
    match = re.fullmatch(r"([0-9][0-9 ]*)(?:[,.]([0-9]{1,2}))?\s*(?:₽|руб\.?|RUB)?", value, re.I)
    if not match:
        return None
    result = Decimal(match[1].replace(" ", "") + "." + (match[2] or "0"))
    return result if result > 0 else None


def rejection(offer: Offer, variant: dict) -> str | None:
    title = clean(offer.original_title)
    exclusions = (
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
    for pattern, reason in exclusions:
        if re.search(pattern, title):
            return reason
    if offer.condition == "used" and re.search(
        r"\b(?:нерабочий|неисправный|разбитый|восстановленный|новый"
        r"|периодически перезагружается)\b",
        title,
    ):
        return "CONDITION_CONFLICT"
    expected = clean(variant["model"])
    aliases = [clean(x) for x in variant.get("aliases", [])]
    candidates = [expected, *aliases]
    matches = [re.search(r"\b" + re.escape(x) + r"\b(.*)", title) for x in candidates]
    matches = [x for x in matches if x]
    if matches and all(
        re.match(r"\s*(?:(?:pro|max|plus|ultra|lite|fe)\b|\+)", x[1]) for x in matches
    ):
        return "WRONG_OR_AMBIGUOUS_MODEL"
    if offer.model is not None:
        if clean(offer.model) not in [expected, *aliases]:
            return "WRONG_MODEL"
        if not matches:
            return "TITLE_MODEL_CONFLICT"
    else:
        if not matches:
            return "WRONG_OR_AMBIGUOUS_MODEL"
    if offer.manufacturer is not None and clean(offer.manufacturer) != clean(
        variant["manufacturer"]
    ):
        return "WRONG_MANUFACTURER"
    values = set(
        re.findall(r"\b(?:\d{1,2}\s*/\s*)?(\d{2,4})\s*(?:gb|гб)\b", offer.original_title, re.I)
    )
    values.update(re.findall(r"\b\d{1,2}\s*/\s*(\d{2,4})\b", offer.original_title))
    storage = offer.storage_gb
    if storage is not None and values and values != {str(storage)}:
        return "STORAGE_CONFLICT"
    if storage is None:
        if len(values) != 1:
            return "UNKNOWN_STORAGE"
        storage = int(values.pop())
    if storage != variant["storage_gb"]:
        return "WRONG_STORAGE"
    if offer.condition == "unknown":
        return "UNKNOWN_CONDITION"
    if offer.price is None or offer.currency != "RUB":
        return "UNKNOWN_OR_NON_RUB_PRICE"
    if offer.seller_type == "unknown":
        return "UNKNOWN_SELLER_TYPE"
    if not offer.external_id and not offer.url:
        return "NO_STABLE_KEY"
    return None


def normalize(raw: dict, variant: dict) -> tuple[Offer | None, str | None]:
    """Normalize an already permitted minimal record; never performs network access."""
    value = dict(raw)
    if isinstance(value.get("price"), str):
        value["price"] = parse_price(value["price"])
    offer = Offer.model_validate(value)
    reason = rejection(offer, variant)
    if reason:
        return None, reason
    return offer.model_copy(
        update={
            "manufacturer": variant["manufacturer"],
            "model": variant["model"],
            "storage_gb": variant["storage_gb"],
        }
    ), None


def summarize(offers: list[Offer], variant: dict, *, at: datetime | None = None) -> dict:
    at = at or datetime.now(UTC)
    excluded = Counter()
    groups: dict[tuple[str, str], list[Offer]] = {}
    seen = set()
    for offer in sorted(offers, key=lambda x: x.fetched_at, reverse=True):
        reason = "FUTURE_FETCH_TIMESTAMP" if offer.fetched_at > at else rejection(offer, variant)
        key = (offer.source, offer.external_id or offer.url)
        if reason:
            excluded[reason] += 1
        elif key in seen:
            excluded["DUPLICATE"] += 1
        else:
            seen.add(key)
            groups.setdefault((offer.condition, offer.seller_type), []).append(offer)
    result = []
    for (condition, seller), values in sorted(groups.items()):
        prices = sorted(x.price for x in values)
        retained = values
        outliers = 0
        if len(prices) >= 10:
            q1, _, q3 = quantiles(prices, n=4, method="inclusive")
            spread = q3 - q1
            retained = [
                x
                for x in values
                if q1 - Decimal("1.5") * spread <= x.price <= q3 + Decimal("1.5") * spread
            ]
            outliers = len(values) - len(retained)
        kept_prices = [x.price for x in retained]
        ages = [(at - x.fetched_at).total_seconds() for x in retained]
        result.append(
            {
                "condition": condition,
                "seller_type": seller,
                "filtered_count": len(retained),
                "iqr_outliers": outliers,
                "minimum": str(min(kept_prices)) if kept_prices else None,
                "maximum": str(max(kept_prices)) if kept_prices else None,
                "median": str(median(kept_prices)) if kept_prices else None,
                "oldest_snapshot_age_seconds": max(ages, default=None),
                "unknown_publication_date_count": sum(x.published_at is None for x in retained),
                "source_count": len({x.source for x in retained}),
                "independent_source_count": None,
                "regions": dict(Counter(x.region or "unknown" for x in retained)),
                "confidence": "insufficient"
                if len(retained) < 3
                else "low"
                if len(retained) < 10
                else "review_required",
            }
        )
    return {"received_count": len(offers), "exclusions": dict(excluded), "segments": result}

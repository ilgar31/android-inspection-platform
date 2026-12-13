"""Explicit aliases only. Unknown characteristics remain unknown."""

import re

from .models import Offer


def clean(value: str) -> str:
    return " ".join(re.findall(r"[a-zа-яё0-9+]+", value.casefold()))


def normalize(offer: Offer, aliases: dict[str, str] | None = None) -> Offer:
    aliases = aliases or {}
    changes = {}
    for field in ("manufacturer", "model", "variant"):
        value = getattr(offer, field)
        if value is not None:
            changes[field] = aliases.get(clean(value), value.strip())
    return Offer.model_validate({**offer.model_dump(), **changes})


def from_v1(
    raw,
    *,
    permission_revision: str,
    parser_version: str,
    method: str,
    provenance: str,
    availability: str,
) -> Offer:
    """Explicit v1 migration; no research-package dependency or implicit admission."""
    value = raw.model_dump(mode="json") if hasattr(raw, "model_dump") else dict(raw)
    if value.pop("schema_version", None) != "market-offer/1":
        raise ValueError("UNSUPPORTED_LEGACY_VERSION")
    value["source_id"] = value.pop("source")
    value["title"] = value.pop("original_title")
    return Offer.model_validate(
        {
            **value,
            "permission_revision": permission_revision,
            "parser_version": parser_version,
            "method": method,
            "provenance": provenance,
            "availability": availability,
        }
    )

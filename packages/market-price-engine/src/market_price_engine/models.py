"""Independent, versioned data contracts. Money crosses JSON boundaries as strings."""

import re
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)


def exact_decimal(value):
    if isinstance(value, (float, bool)) or not isinstance(value, (str, int, Decimal)):
        raise ValueError("DECIMAL_STRING_REQUIRED")
    return value


Number = Annotated[
    Decimal,
    BeforeValidator(exact_decimal),
    Field(allow_inf_nan=False, max_digits=64, decimal_places=48),
]
Money = Annotated[Number, Field(ge=0, le=Decimal("1000000000000"))]
Percent = Annotated[Number, Field(ge=0, le=100, decimal_places=8)]
Factor = Annotated[Number, Field(ge=0, le=1, decimal_places=8)]
InputMoney = Annotated[Money, Field(decimal_places=2)]
Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.:-]{1,120}$")]
Condition = Literal["used", "new", "refurbished", "defective", "unknown"]
Seller = Literal["private", "retail", "unknown"]
Method = Literal["automatic", "manual_import"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    @field_validator(
        "manufacturer", "model", "variant", "region", mode="before", check_fields=False
    )
    @classmethod
    def meaningful_text(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not re.search(r"[\w]", value, re.UNICODE):
                raise ValueError("EMPTY_CHARACTERISTIC")
        return value

    @field_validator("*", mode="after")
    @classmethod
    def aware_dates(cls, value):
        if isinstance(value, datetime) and value.utcoffset() is None:
            raise ValueError("TIMEZONE_REQUIRED")
        return value


class DeviceVariant(Model):
    manufacturer: str = Field(min_length=1, max_length=100)
    model: str = Field(min_length=1, max_length=100)
    storage_gb: int = Field(strict=True, gt=0, le=16384)
    ram_gb: int | None = Field(default=None, strict=True, gt=0, le=256)
    variant: str | None = Field(default=None, min_length=1, max_length=100)


class Query(DeviceVariant):
    condition: Condition = "used"
    seller_type: Seller = "retail"
    region: str | None = Field(default=None, min_length=1, max_length=100)


class Offer(Model):
    schema_version: Literal["market-offer/2"] = "market-offer/2"
    source_id: Identifier
    external_id: Identifier | None = None
    # Confirmed underlying seller catalogue, not the affiliate network.
    origin_id: Identifier | None = None
    origin_offer_id: Identifier | None = None
    url: str | None = Field(default=None, max_length=2048)
    title: str = Field(min_length=1, max_length=1000)
    manufacturer: str | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, max_length=100)
    storage_gb: int | None = Field(default=None, strict=True, gt=0, le=16384)
    ram_gb: int | None = Field(default=None, strict=True, gt=0, le=256)
    variant: str | None = Field(default=None, max_length=100)
    condition: Condition = "unknown"
    seller_type: Seller = "unknown"
    price: InputMoney | None = None
    currency: str | None = Field(default=None, max_length=3)
    region: str | None = Field(default=None, max_length=100)
    availability: Literal["active", "inactive", "unknown"] = "unknown"
    published_at: datetime | None = None
    updated_at: datetime | None = None
    fetched_at: datetime
    method: Method
    provenance: Literal["real", "synthetic"]
    parser_version: Identifier
    permission_revision: Identifier

    @field_validator("url")
    @classmethod
    def public_url(cls, value):
        if value is not None:
            parsed = urlsplit(value)
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.query
                or parsed.fragment
                or parsed.port not in (None, 443)
            ):
                raise ValueError("CANONICAL_PUBLIC_URL_REQUIRED")
        return value

    @field_validator("title")
    @classmethod
    def no_contacts(cls, value):
        if re.search(r"@|(?:\+7|\b8)[\s()-]*\d[\d\s()-]{8,}", value):
            raise ValueError("CONTACT_LIKE_TITLE")
        return value


class QualityPolicy(Model):
    version: Identifier = "quality-1"
    minimum_count: int = Field(default=10, strict=True, ge=3)
    fresh_seconds: int = Field(default=86400, strict=True, gt=0)
    stale_seconds: int = Field(default=259200, strict=True, gt=0)
    publication_days: int = Field(default=30, strict=True, gt=0)
    max_iqr_ratio: Number = Field(default=Decimal("0.35"), gt=0)
    require_known_publication: bool = True

    @model_validator(mode="after")
    def valid_age(self):
        if self.stale_seconds < self.fresh_seconds:
            raise ValueError("INVALID_FRESHNESS_THRESHOLDS")
        return self


class Statistics(Model):
    count: int
    minimum: Money | None = None
    maximum: Money | None = None
    median: Money | None = None
    q1: Money | None = None
    q3: Money | None = None


class MarketSnapshot(Model):
    schema_version: Literal["market-snapshot/1"] = "market-snapshot/1"
    snapshot_id: Identifier
    algorithm_version: Literal["market-engine/1", "market-engine/1.1"] = "market-engine/1.1"
    policy_version: Identifier
    quality_policy: QualityPolicy
    query: Query
    calculated_at: datetime
    offers: tuple[Offer, ...]
    # Full admitted evidence before filtering/IQR. Needed for a reproducible refresh.
    evidence_offers: tuple[Offer, ...] | None = None
    collection_key: Identifier | None = None
    received_count: int
    exclusions: dict[str, int]
    complete: bool
    failures: tuple[Identifier, ...] = ()
    statistics: Statistics
    observed_median: Money | None
    market_price: Money | None
    quality: Literal["none", "insufficient", "low", "medium", "high", "review_required"]
    flags: tuple[str, ...]
    source_count: int
    independent_source_count: int | None
    oldest_fetched_at: datetime | None
    newest_fetched_at: datetime | None
    oldest_source_updated_at: datetime | None
    freshness: Literal["unknown", "fresh", "aging", "stale"]
    links: tuple[str, ...]
    manual_import: bool
    price_kind: Literal["asking_price"] = "asking_price"


class DiagnosticResult(Model):
    """No dependency on diagnostic wire formats. Values must be evidenced by the caller."""

    schema_version: Literal["price-diagnostics/1"] = "price-diagnostics/1"
    snapshot_id: Identifier
    device: DeviceVariant
    measured_at: datetime
    checks: dict[Identifier, Literal["PASS", "FAIL", "WARNING", "UNKNOWN", "NOT_RUN"]]
    defect_ids: tuple[Identifier, ...] = ()
    critical_blocks: tuple[Identifier, ...] = ()
    condition: Condition = "unknown"
    grade: Literal["A", "B", "C", "D"] | None = None
    # Groups already reflected in the grade, used to prevent a second deduction.
    grade_groups: tuple[Identifier, ...] = ()

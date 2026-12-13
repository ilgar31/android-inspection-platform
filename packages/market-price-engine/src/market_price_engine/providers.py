from datetime import datetime
from typing import Literal, Protocol, runtime_checkable

from pydantic import Field

from .models import Model, Offer, Query

ErrorCode = Literal[
    "ENDPOINT_NOT_ALLOWED",
    "TRANSPORT_STOPPED",
    "REQUEST_BUDGET_EXHAUSTED",
    "NON_PUBLIC_ADDRESS",
    "ACCESS_STOPPED",
    "REDIRECT_STOPPED",
    "HTTP_ERROR",
    "ENCODING_NOT_SUPPORTED",
    "RESPONSE_TOO_LARGE_OR_INVALID_LENGTH",
    "RESPONSE_TIMEOUT",
    "RESPONSE_TOO_LARGE",
    "INCOMPLETE_RESPONSE",
    "CHALLENGE_OR_HTML",
    "NETWORK_ERROR",
    "INVALID_RECORDS",
    "UNSUPPORTED_CURSOR",
    "FEED_TOO_LARGE",
    "RECORD_BUDGET_EXHAUSTED",
    "MALFORMED_FEED",
    "XML_COMPLEXITY_LIMIT",
    "XML_DTD_OR_ENTITY_PROHIBITED",
    "UNSUPPORTED_ENCODING",
    "EMPTY_XML",
    "SYNTHETIC_PROHIBITED",
    "JSON_RECORDS_NOT_ARRAY",
    "SOURCE_NOT_APPROVED",
    "PERMISSION_EXPIRED_OR_NOT_EFFECTIVE",
    "PERMISSION_REVISION_CHANGED",
    "INCOMPLETE_PERMISSION",
    "METHOD_NOT_PERMITTED",
    "INVALID_CSV_HEADER",
    "INVALID_CSV_ROW",
]


class Page(Model):
    offers: tuple[Offer, ...] = Field(default=(), max_length=100000)
    next_cursor: str | None = Field(default=None, max_length=512)
    complete: bool = True
    errors: tuple[ErrorCode, ...] = ()
    rejected_records: int = Field(default=0, strict=True, ge=0)


class CapabilityResult(Model):
    status: Literal["BLOCKED", "READY", "UNSUPPORTED"]
    reason: str | None = None


@runtime_checkable
class PriceProvider(Protocol):
    source_id: str

    def healthcheck(self, at: datetime) -> CapabilityResult: ...
    def discover_variants(self, cursor: str | None = None) -> CapabilityResult: ...
    def fetch_page(self, query: Query, cursor: str | None, at: datetime) -> Page: ...
    def fetch_updates(self, since: datetime, cursor: str | None = None) -> CapabilityResult: ...
    def normalize(self, raw: dict, at: datetime) -> Offer: ...

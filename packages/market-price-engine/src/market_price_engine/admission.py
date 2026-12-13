"""Current grants are checked on ingestion, cache access and every quotation."""

from datetime import datetime
from typing import Literal

from pydantic import Field, model_validator

from .models import Identifier, Method, Model, Offer


class SourceGrant(Model):
    source_id: Identifier
    revision: Identifier
    status: Literal["BLOCKED", "APPROVED", "REVOKED"] = "BLOCKED"
    evidence_ref: Identifier | None = None
    zero_cost: bool = False
    automated_access: bool = False
    processing: bool = False
    retention: bool = False
    commercial_use: bool = False
    valid_from: datetime
    valid_until: datetime
    methods: tuple[Method, ...] = ()
    # Supplier-confirmed catalogues this channel is allowed to identify.
    origin_ids: tuple[Identifier, ...] = ()

    @model_validator(mode="after")
    def dates(self):
        if self.valid_until <= self.valid_from:
            raise ValueError("INVALID_GRANT_PERIOD")
        return self


class AdmissionRegistry:
    def __init__(self, grants=()):
        self._grants: dict[str, SourceGrant] = {}
        for grant in grants:
            self.set(grant)

    def set(self, grant: SourceGrant):
        self._grants[grant.source_id] = SourceGrant.model_validate(grant.model_dump())

    def get(self, source_id: str) -> SourceGrant | None:
        return self._grants.get(source_id)

    def reason(self, source_id: str, method: str, at: datetime, revision=None) -> str | None:
        grant = self.get(source_id)
        if grant is None or grant.status != "APPROVED":
            return "SOURCE_NOT_APPROVED"
        if not grant.valid_from <= at < grant.valid_until:
            return "PERMISSION_EXPIRED_OR_NOT_EFFECTIVE"
        if revision is not None and revision != grant.revision:
            return "PERMISSION_REVISION_CHANGED"
        if not all(
            (
                grant.evidence_ref,
                grant.zero_cost,
                grant.processing,
                grant.retention,
                grant.commercial_use,
            )
        ):
            return "INCOMPLETE_PERMISSION"
        if method not in grant.methods or (method == "automatic" and not grant.automated_access):
            return "METHOD_NOT_PERMITTED"
        return None

    def offer_reason(self, offer: Offer, at: datetime) -> str | None:
        reason = self.reason(offer.source_id, offer.method, at, offer.permission_revision)
        if reason:
            return reason
        grant = self.get(offer.source_id)
        if offer.origin_id is not None and offer.origin_id not in grant.origin_ids:
            return "UNCONFIRMED_ORIGIN"
        if offer.origin_offer_id and not offer.origin_id:
            return "UNCONFIRMED_ORIGIN"
        return None


class GrantFile(Model):
    grants: tuple[SourceGrant, ...] = Field(default=())

    @model_validator(mode="after")
    def unique_sources(self):
        if len({grant.source_id for grant in self.grants}) != len(self.grants):
            raise ValueError("DUPLICATE_SOURCE_GRANT")
        return self

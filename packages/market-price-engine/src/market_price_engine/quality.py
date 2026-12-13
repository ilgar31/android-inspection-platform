from collections import Counter
from datetime import datetime
from decimal import Decimal, localcontext
from uuid import uuid4

from .admission import AdmissionRegistry
from .deduplication import deduplicate
from .filtering import rejection
from .models import MarketSnapshot, Offer, QualityPolicy, Query
from .normalization import normalize
from .statistics import describe


def build_snapshot(*args, **kwargs) -> MarketSnapshot:
    with localcontext() as context:
        context.prec = 50
        return _build_snapshot(*args, **kwargs)


def _build_snapshot(
    offers: list[Offer],
    query: Query,
    registry: AdmissionRegistry,
    policy: QualityPolicy,
    at: datetime,
    *,
    complete=True,
    failures=(),
    aliases=None,
) -> MarketSnapshot:
    if at.utcoffset() is None:
        raise ValueError("TIMEZONE_REQUIRED")
    excluded = Counter()
    admitted = []
    for item in offers:
        offer = Offer.model_validate(item.model_dump())
        reason = (
            "SYNTHETIC_PROHIBITED"
            if offer.provenance != "real"
            else registry.offer_reason(offer, at)
        )
        if offer.fetched_at > at:
            reason = "FUTURE_TIMESTAMP"
        if reason:
            excluded[reason] += 1
        else:
            admitted.append(normalize(offer, aliases))
    unique, duplicates, conflicts = deduplicate(admitted)
    if duplicates:
        excluded["DUPLICATE"] += duplicates
    if conflicts:
        excluded["IDENTITY_CONFLICT"] += conflicts
    accepted = []
    for offer in unique:
        reason = rejection(offer, query, policy, at, aliases=aliases)
        if reason:
            excluded[reason] += 1
        else:
            accepted.append(offer)
    initial = describe([x.price for x in accepted])
    if initial.count >= 10:
        iqr = initial.q3 - initial.q1
        low = initial.q1 - Decimal("1.5") * iqr
        high = initial.q3 + Decimal("1.5") * iqr
        kept = [x for x in accepted if low <= x.price <= high]
        if len(kept) != len(accepted):
            excluded["IQR_OUTLIER"] += len(accepted) - len(kept)
        accepted = kept
    stats = describe([x.price for x in accepted])
    flags = []
    if not complete or failures:
        flags.append("PARTIAL_COLLECTION")
    if query.condition == "unknown" or query.seller_type == "unknown":
        flags.append("UNKNOWN_QUERY_SEGMENT")
    oldest = min((x.fetched_at for x in accepted), default=None)
    newest = max((x.fetched_at for x in accepted), default=None)
    oldest_effective = min(
        (min(x.fetched_at, x.updated_at or x.fetched_at) for x in accepted), default=None
    )
    age = (at - oldest_effective).total_seconds() if oldest_effective else None
    freshness = (
        "unknown"
        if age is None
        else (
            "fresh"
            if age <= policy.fresh_seconds
            else "aging"
            if age <= policy.stale_seconds
            else "stale"
        )
    )
    if freshness in ("aging", "stale"):
        flags.append(freshness.upper())
    if any(x.published_at is None for x in accepted):
        flags.append("UNKNOWN_PUBLICATION_DATE")
    if any(x.region is None for x in accepted):
        flags.append("UNKNOWN_REGION")
    origins = {x.origin_id for x in accepted}
    independent = len(origins) if origins and None not in origins else None
    if accepted and independent is None:
        flags.append("UNCONFIRMED_INDEPENDENCE")
    if stats.median and stats.q1 is not None:
        if (stats.q3 - stats.q1) / stats.median > policy.max_iqr_ratio:
            flags.append("HIGH_DISPERSION")
    if stats.count < policy.minimum_count:
        flags.append("INSUFFICIENT_SAMPLE")
    blockers = {
        "PARTIAL_COLLECTION",
        "UNKNOWN_QUERY_SEGMENT",
        "STALE",
        "HIGH_DISPERSION",
        "INSUFFICIENT_SAMPLE",
        "UNKNOWN_REGION",
        "UNCONFIRMED_INDEPENDENCE",
    }
    if policy.require_known_publication:
        blockers.add("UNKNOWN_PUBLICATION_DATE")
    usable = stats.count > 0 and not blockers.intersection(flags)
    quality = (
        "none"
        if not stats.count
        else "insufficient"
        if stats.count < 3
        else "low"
        if stats.count < policy.minimum_count
        else "review_required"
        if not usable
        else "high"
        if stats.count >= 30
        and independent is not None
        and independent >= 2
        and freshness == "fresh"
        else "medium"
    )
    return MarketSnapshot(
        snapshot_id=str(uuid4()),
        policy_version=policy.version,
        quality_policy=policy,
        query=query,
        calculated_at=at,
        offers=tuple(accepted),
        evidence_offers=tuple(admitted),
        received_count=len(offers),
        exclusions=dict(excluded),
        complete=complete and not failures,
        failures=tuple(failures),
        statistics=stats,
        observed_median=stats.median,
        market_price=stats.median if usable else None,
        quality=quality,
        flags=tuple(flags),
        source_count=len({x.source_id for x in accepted}),
        independent_source_count=independent,
        oldest_fetched_at=oldest,
        newest_fetched_at=newest,
        oldest_source_updated_at=min(
            (x.updated_at for x in accepted if x.updated_at), default=None
        ),
        freshness=freshness,
        links=tuple(sorted({x.url for x in accepted if x.url})),
        manual_import=any(x.method == "manual_import" for x in accepted),
    )

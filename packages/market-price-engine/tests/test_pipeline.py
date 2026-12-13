from datetime import timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from market_price_engine import AdmissionRegistry, Offer, QualityPolicy, from_v1
from market_price_engine.normalization import normalize
from market_price_engine.quality import build_snapshot
from market_price_engine.statistics import describe


@pytest.mark.parametrize(
    "count,quality",
    [(0, "none"), (1, "insufficient"), (2, "insufficient"), (3, "low"), (9, "low"), (10, "medium")],
)
def test_small_samples(engine, query, offer, at, count, quality):
    result = engine.analyze(query, [offer(i) for i in range(count)], at=at)
    assert result.statistics.count == count
    assert result.quality == quality
    assert result.market_price == (Decimal("22100") if count >= 10 else None)
    assert result.observed_median == (Decimal("22100") if count else None)


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"manufacturer": None}, "UNKNOWN_MANUFACTURER"),
        ({"model": None}, "UNKNOWN_MODEL"),
        ({"storage_gb": None}, "UNKNOWN_STORAGE_GB"),
        ({"model": "Pixel 8 Pro"}, "WRONG_MODEL"),
        ({"storage_gb": 256}, "WRONG_STORAGE_GB"),
        ({"condition": "unknown"}, "UNKNOWN_SEGMENT"),
        ({"seller_type": "unknown"}, "UNKNOWN_SEGMENT"),
        ({"condition": "new"}, "OTHER_SEGMENT"),
        ({"condition": "refurbished"}, "OTHER_SEGMENT"),
        ({"condition": "defective"}, "OTHER_SEGMENT"),
        ({"seller_type": "private"}, "OTHER_SEGMENT"),
        ({"currency": "USD"}, "INVALID_OR_NON_RUB_PRICE"),
        ({"price": None}, "INVALID_OR_NON_RUB_PRICE"),
        ({"price": 0}, "INVALID_OR_NON_RUB_PRICE"),
        ({"url": None}, "MISSING_PUBLIC_LINK"),
        ({"availability": "inactive"}, "INACTIVE_OR_UNKNOWN_AVAILABILITY"),
        ({"title": "Чехол Google Pixel 8 128 GB"}, "ACCESSORY"),
        ({"title": "Плата Google Pixel 8 128 GB"}, "PART"),
        ({"title": "Google Pixel 8 128 GB периодически перезагружается"}, "CONDITION_CONFLICT"),
        ({"title": "Google Pixel 8 Pro 128 GB"}, "TITLE_MODEL_CONFLICT"),
        ({"title": "Google Pixel 8 8/256 GB"}, "TITLE_STORAGE_CONFLICT"),
        ({"title": "Google Pixel 8 128 GB от 1000"}, "PRICE_FROM"),
        ({"title": "Google Pixel 8 128 GB рассрочка"}, "PAYMENT"),
        ({"provenance": "synthetic"}, "SYNTHETIC_PROHIBITED"),
    ],
)
def test_quarantine(engine, query, offer, at, changes, reason):
    result = engine.analyze(query, [offer(**changes)], at=at)
    assert result.market_price is None
    assert result.exclusions == {reason: 1}


@pytest.mark.parametrize("value", [-1, True, 12.5, "NaN", "Infinity", "-Infinity", "1e30"])
def test_invalid_prices(offer, value):
    with pytest.raises(ValidationError):
        offer(price=value)


def test_timestamps(engine, query, sample, at, offer):
    future = engine.analyze(query, [offer(fetched_at=at + timedelta(seconds=1))], at=at)
    assert future.exclusions == {"FUTURE_TIMESTAMP": 1}
    old = [x.model_copy(update={"fetched_at": at - timedelta(days=4)}) for x in sample]
    result = engine.analyze(query, old, at=at)
    assert result.observed_median == 22100
    assert result.market_price is None
    assert result.freshness == "stale"
    unknown = [x.model_copy(update={"published_at": None}) for x in sample]
    assert engine.analyze(query, unknown, at=at).market_price is None
    ancient = offer(published_at=at - timedelta(days=31))
    assert engine.analyze(query, [ancient], at=at).exclusions == {"PUBLICATION_TOO_OLD": 1}


def test_current_permission_and_quote_revocation(
    engine, registry, grant, query, sample, diagnostics, at
):
    snapshot = engine.analyze(query, sample, at=at)
    assert engine.quote(snapshot, diagnostics(), at=at).status == "READY"
    registry.set(grant(status="REVOKED"))
    quote = engine.quote(snapshot, diagnostics(), at=at)
    assert quote.market_price is None and quote.lower is None
    assert snapshot.market_price == 22100  # historical object remains unchanged


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "BLOCKED"},
        {"zero_cost": False},
        {"retention": False},
        {"commercial_use": False},
        {"processing": False},
        {"evidence_ref": None},
        {"automated_access": False},
        {"methods": ()},
    ],
)
def test_incomplete_permission(engine, registry, grant, query, sample, at, changes):
    registry.set(grant(**changes))
    assert engine.analyze(query, sample, at=at).observed_median is None


def test_missing_expired_and_revision_grants(engine, registry, query, sample, grant, at):
    result = build_snapshot(sample, query, AdmissionRegistry(), QualityPolicy(), at)
    assert result.exclusions == {"SOURCE_NOT_APPROVED": 10}
    registry.set(grant(valid_until=at))
    assert "PERMISSION_EXPIRED_OR_NOT_EFFECTIVE" in engine.analyze(query, sample, at=at).exclusions
    registry.set(grant(revision="new"))
    assert "PERMISSION_REVISION_CHANGED" in engine.analyze(query, sample, at=at).exclusions


def test_cross_channel_dedup(engine, registry, grant, offer, query, at):
    registry.set(grant("second"))
    records = [
        offer(),
        offer(
            source_id="second",
            external_id="other",
            url="https://example.test/another",
            fetched_at=at - timedelta(seconds=1),
        ),
    ]
    result = engine.analyze(query, records, at=at)
    assert result.statistics.count == 1 and result.exclusions == {"DUPLICATE": 1}
    # Equal prices alone are not duplicate evidence.
    assert engine.analyze(query, [offer(1), offer(2)], at=at).statistics.count == 2
    latest = offer(1, availability="inactive")
    older = offer(1, fetched_at=at - timedelta(seconds=1))
    assert engine.analyze(query, [older, latest], at=at).statistics.count == 0


def test_independence_and_partial(engine, query, sample, at, registry, grant, offer):
    assert engine.analyze(query, sample, at=at).independent_source_count == 1
    partial = engine.analyze(query, sample, at=at, complete=False)
    assert partial.observed_median == 22100 and partial.market_price is None
    assert "PARTIAL_COLLECTION" in partial.flags
    registry.set(grant("second", origin_ids=("other-shop",)))
    records = [offer(i) for i in range(20)] + [
        offer(i + 20, source_id="second", origin_id="other-shop") for i in range(20)
    ]
    assert engine.analyze(query, records, at=at).quality == "high"


def test_quartiles_iqr_and_dispersion(engine, query, offer, at):
    stats = describe([Decimal(x) for x in (10, 20, 30, 40)])
    assert (stats.median, stats.q1, stats.q3) == (25, Decimal("17.5"), Decimal("32.5"))
    result = engine.analyze(
        query, [offer(i) for i in range(10)] + [offer(10, price=1000000)], at=at
    )
    assert result.statistics.count == 10 and result.exclusions == {"IQR_OUTLIER": 1}
    spread = engine.analyze(
        query, [offer(i, price=10000 if i < 5 else 30000) for i in range(10)], at=at
    )
    assert spread.observed_median == 20000 and spread.market_price is None


def test_alias_and_explicit_v1(offer):
    assert normalize(offer(model="pixel8"), {"pixel8": "Pixel 8"}).model == "Pixel 8"
    raw = {
        "schema_version": "market-offer/1",
        "source": "test-source",
        "external_id": "1",
        "url": "https://example.test/1",
        "original_title": "Pixel 8 128 GB",
        "manufacturer": "Google",
        "model": "Pixel 8",
        "storage_gb": 128,
        "condition": "used",
        "price": "1",
        "currency": "RUB",
        "region": "test",
        "seller_type": "retail",
        "published_at": None,
        "fetched_at": offer().fetched_at,
    }
    converted = from_v1(
        raw,
        permission_revision="test-permission-1",
        parser_version="test",
        method="manual_import",
        provenance="real",
        availability="unknown",
    )
    assert converted.schema_version == "market-offer/2"
    assert converted.availability == "unknown" and converted.origin_id is None
    assert raw["schema_version"] == "market-offer/1"


def test_contract_and_unknown_query(query, offer, engine, sample, at):
    with pytest.raises(ValidationError):
        Offer.model_validate({**offer().model_dump(), "fetched_at": at.replace(tzinfo=None)})
    with pytest.raises(ValidationError):
        type(query)(manufacturer="Google", model="Pixel 8", storage_gb=True)
    with pytest.raises(ValidationError):
        offer(url="https://example.test/feed?api_key=SECRET")
    with pytest.raises(ValidationError):
        QualityPolicy(fresh_seconds=100, stale_seconds=10)
    unknown = query.model_copy(update={"ram_gb": 12})
    assert engine.analyze(unknown, sample, at=at).exclusions == {"UNKNOWN_RAM_GB": 10}

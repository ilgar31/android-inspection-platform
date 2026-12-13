"""All identities, grants, observations and approvals in tests are SYNTHETIC scenarios."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from market_price_engine import (
    AdmissionRegistry,
    DiagnosticResult,
    MarketPriceEngine,
    Offer,
    PricingRules,
    Query,
    RulesService,
    SourceGrant,
)

AT = datetime(2026, 12, 12, 12, tzinfo=UTC)


@pytest.fixture
def at():
    return AT


@pytest.fixture
def query():
    return Query(manufacturer="Google", model="Pixel 8", storage_gb=128)


@pytest.fixture
def grant():
    def make(source="test-source", **changes):
        return SourceGrant.model_validate(
            {
                "source_id": source,
                "revision": "test-permission-1",
                "status": "APPROVED",
                "evidence_ref": "synthetic-test-evidence",
                "zero_cost": True,
                "automated_access": True,
                "processing": True,
                "retention": True,
                "commercial_use": True,
                "valid_from": AT - timedelta(days=1),
                "valid_until": AT + timedelta(days=7),
                "methods": ("automatic", "manual_import"),
                "origin_ids": ("test-shop",),
                **changes,
            }
        )

    return make


@pytest.fixture
def registry(grant):
    return AdmissionRegistry([grant()])


@pytest.fixture
def offer():
    def make(index=0, **changes):
        # provenance=real simulates a permitted runtime record only inside unit tests.
        return Offer.model_validate(
            {
                "source_id": "test-source",
                "external_id": str(index),
                "origin_id": "test-shop",
                "origin_offer_id": str(index),
                "url": f"https://example.test/offer/{index}",
                "title": "Google Pixel 8 8/128 GB б/у",
                "manufacturer": "Google",
                "model": "Pixel 8",
                "storage_gb": 128,
                "condition": "used",
                "seller_type": "retail",
                "price": Decimal("22100"),
                "currency": "RUB",
                "region": "test-region",
                "availability": "active",
                "fetched_at": AT,
                "published_at": AT - timedelta(hours=1),
                "method": "automatic",
                "provenance": "real",
                "parser_version": "test-parser-1",
                "permission_revision": "test-permission-1",
                **changes,
            }
        )

    return make


@pytest.fixture
def sample(offer):
    return [offer(index) for index in range(10)]


@pytest.fixture
def rules():
    def make(**changes):
        return PricingRules.model_validate(
            {
                "version": "synthetic-test-1",
                "status": "APPROVED",
                "approval_ref": "synthetic-test-approval",
                "effective_at": AT - timedelta(days=1),
                "bands": [{"id": "general", "buy_min_percent": "54", "buy_max_percent": "75"}],
                "required_checks": ["battery"],
                **changes,
            }
        )

    return make


@pytest.fixture
def diagnostics():
    def make(**changes):
        return DiagnosticResult.model_validate(
            {
                "snapshot_id": "synthetic-diagnostics",
                "device": {"manufacturer": "Google", "model": "Pixel 8", "storage_gb": 128},
                "measured_at": AT,
                "checks": {"battery": "PASS"},
                "condition": "used",
                "grade": "B",
                **changes,
            }
        )

    return make


@pytest.fixture
def engine(registry, rules):
    return MarketPriceEngine(registry, RulesService(rules()))

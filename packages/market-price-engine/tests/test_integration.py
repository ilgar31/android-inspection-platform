import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from jsonschema import validate
from pydantic import ValidationError

from market_price_engine import DiagnosticResult, Offer, PricingRules
from market_price_engine.adapters.feeds import FeedMapping
from market_price_engine.cli import main
from market_price_engine.providers import Page


def test_cli_import_real_path_simulated_only_in_test(
    grant,
    rules,
    query,
    diagnostics,
    tmp_path,
    capsys,
):
    now = datetime.now(UTC)
    records = [
        {
            "id": str(i),
            "title": "Pixel 8 128 GB",
            "model": "Pixel 8",
            "storage": "128",
            "price": "22100",
            "url": f"https://example.test/{i}",
            "published": now.isoformat(),
        }
        for i in range(10)
    ]
    mapping = FeedMapping(
        source_id="test-source",
        permission_revision="test-permission-1",
        parser_version="test-parser",
        format="json",
        observed_at=now,
        records_path="offers",
        fields={
            "external_id": "id",
            "title": "title",
            "model": "model",
            "storage_gb": "storage",
            "price": "price",
            "url": "url",
            "published_at": "published",
        },
        constants={
            "manufacturer": "Google",
            "condition": "used",
            "seller_type": "retail",
            "currency": "RUB",
            "region": "test",
            "availability": "active",
            "origin_id": "test-shop",
        },
    )
    config = {
        "feed": {"offers": records},
        "mapping": mapping.model_dump(mode="json"),
        "grants": {
            "grants": [
                grant(
                    valid_from=now - timedelta(days=1), valid_until=now + timedelta(days=1)
                ).model_dump(mode="json")
            ]
        },
        "rules": rules(effective_at=now - timedelta(days=1)).model_dump(mode="json"),
        "query": query.model_dump(mode="json"),
        "diagnostics": diagnostics(measured_at=now).model_dump(mode="json"),
    }
    args = ["import"]
    for name, value in config.items():
        path = tmp_path / (name + ".json")
        path.write_text(json.dumps(value), encoding="utf-8")
        args.extend(["--" + name, str(path)])
    assert main(args) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["market"]["manual_import"]
    assert result["quote"]["lower"] == "11900"
    assert result["quote"]["upper"] == "16500"
    assert result["quote"]["market_snapshot_id"] != result["market"]["snapshot_id"]
    assert result["quote"]["input_market_snapshot_id"] == result["market"]["snapshot_id"]


def test_schema_files_match_models_and_serialized_data(
    engine, sample, query, rules, diagnostics, at
):
    root = Path(__file__).parents[1] / "src" / "market_price_engine" / "schemas"
    for filename, model, item in (
        ("market-offer-v2.schema.json", Offer, sample[0]),
        (
            "market-snapshot-v1.schema.json",
            type(engine.analyze(query, sample, at=at)),
            engine.analyze(query, sample, at=at),
        ),
        ("pricing-rules-v1.schema.json", PricingRules, rules()),
        ("price-diagnostics-v1.schema.json", DiagnosticResult, diagnostics()),
    ):
        schema = json.loads((root / filename).read_text(encoding="utf-8"))
        assert schema == model.model_json_schema()
        validate(item.model_dump(mode="json"), schema)


def test_identity_conflict_aliases_and_old_source_update(engine, offer, query, sample, at):
    collision = engine.analyze(query, [offer(), offer(price="22200")], at=at)
    assert collision.exclusions == {"IDENTITY_CONFLICT": 2}
    engine.aliases = {"pixel8": "Pixel 8"}
    result = engine.analyze(query, [offer(model="pixel8", title="Google Pixel8 128 GB")], at=at)
    assert result.statistics.count == 1
    aged = [x.model_copy(update={"updated_at": at - timedelta(days=4)}) for x in sample]
    snapshot = engine.analyze(query, aged, at=at)
    assert snapshot.freshness == "stale" and snapshot.market_price is None
    assert (
        engine.analyze(
            query, [offer(origin_id=None, origin_offer_id=None)] * 10, at=at
        ).market_price
        is None
    )


def test_scope_edge_bands_and_precision(engine, query, sample, diagnostics, rules, at):
    market = engine.analyze(query, sample, at=at)
    profile = rules(
        bands=[
            {"id": "below", "upper": "22100", "buy_min_percent": "40", "buy_max_percent": "50"},
            {
                "id": "at",
                "lower": "22100",
                "buy_min_percent": "50.12345678",
                "buy_max_percent": "75.98765432",
            },
        ],
        condition_factors={"used": {"factor": "0.98765432", "groups": ["condition"]}},
    )
    engine.rules.update(profile)
    result = engine.quote(market, diagnostics(), at=at)
    assert result.band_id == "at" and result.lower <= result.upper
    assert result.lower_explanation.before_rounding.as_tuple().exponent < -8
    with pytest.raises(ValidationError):
        rules(required_checks=[])
    with pytest.raises(ValidationError):
        rules(blocking_checks=["frp"])


def test_diagnostic_binding_and_blocking_check(engine, query, sample, diagnostics, rules, at):
    market = engine.analyze(query, sample, at=at)
    diag = diagnostics(device={"manufacturer": "Google", "model": "Pixel 8", "storage_gb": 256})
    assert "DIAGNOSTIC_DEVICE_MISMATCH" in engine.quote(market, diag, at=at).reasons
    engine.rules.update(rules(required_checks=["battery", "frp"], blocking_checks=["frp"]))
    result = engine.quote(market, diagnostics(checks={"battery": "PASS", "frp": "FAIL"}), at=at)
    assert result.market_price == 22100 and result.lower is None
    assert "CRITICAL_DIAGNOSTIC_CHECK" in result.reasons


def test_malformed_provider_and_error_redaction(engine, query, sample, at):
    class Provider:
        source_id = "test-source"
        calls = 0

        def fetch_page(self, query, cursor, at):
            self.calls += 1
            return Page(offers=tuple(sample), next_cursor="same", errors=("SECRET",))

    provider = Provider()
    result = engine.collect(query, [provider], at=at)
    assert result.market_price is None and provider.calls == 1
    assert "SECRET" not in result.model_dump_json()
    assert result.failures == ("PROVIDER_ERROR",)

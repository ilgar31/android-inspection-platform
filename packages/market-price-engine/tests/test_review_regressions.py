"""Synthetic counterexamples found by reading the actual implementation during review."""

from datetime import timedelta
from decimal import localcontext

import pytest
from pydantic import ValidationError

from market_price_engine import Page
from market_price_engine.adapters.feeds import FeedMapping, parse_feed
from market_price_engine.admission import GrantFile


def test_quote_must_not_repeatedly_trim_or_promote_iqr_sample(
    engine, query, offer, diagnostics, at
):
    prices = [100] * 8 + [200, 200, 300, 10000]
    market = engine.analyze(query, [offer(i, price=p) for i, p in enumerate(prices)], at=at)
    assert market.market_price is None  # high dispersion after first IQR pass
    result = engine.quote(market, diagnostics(), at=at)
    assert result.market_price is None
    assert result.market_snapshot.statistics == market.statistics
    assert result.market_snapshot.exclusions == market.exclusions


def test_failed_refresh_invalidates_previously_issued_snapshot(
    engine, query, sample, diagnostics, at
):
    class Provider:
        source_id = "test-source"
        failed = False

        def fetch_page(self, query, cursor, at):
            if self.failed:
                raise OSError("private details")
            return Page(offers=tuple(sample))

    provider = Provider()
    issued = engine.collect(query, [provider], at=at)
    assert issued.market_price is not None
    provider.failed = True
    engine.collect(query, [provider], at=at + timedelta(seconds=1))
    assert engine.quote(issued, diagnostics(), at=at + timedelta(seconds=2)).lower is None


def test_decimal_context_does_not_change_quote(engine, query, sample, diagnostics, rules, at):
    engine.rules.update(
        rules(
            condition_factors={
                "used": {"factor": "0.98765432", "groups": ["condition"]},
            }
        )
    )
    market = engine.analyze(query, sample, at=at)
    expected = engine.quote(market, diagnostics(), at=at)
    with localcontext() as context:
        context.prec = 3
        actual = engine.quote(market, diagnostics(), at=at)
    assert actual.lower_explanation == expected.lower_explanation


def test_blank_device_identity_cannot_pass_validation(query):
    with pytest.raises(ValidationError):
        type(query)(manufacturer=" ", model=" ", storage_gb=128)


def test_duplicate_permission_record_is_ambiguous(grant):
    with pytest.raises(ValidationError):
        GrantFile(grants=(grant(status="REVOKED"), grant()))


def test_manual_import_requires_observation_date(at):
    mapping = FeedMapping(
        source_id="test-source",
        permission_revision="test-permission-1",
        parser_version="test-parser",
        format="json",
        records_path="offers",
        fields={"title": "title", "price": "price"},
    )
    page = parse_feed(
        b'{"offers":[{"title":"Pixel 8 128 GB","price":"100"}]}',
        mapping,
        method="manual_import",
        at=at,
    )
    assert not page.complete and not page.offers


def test_reimport_does_not_refresh_manual_observation(at):
    import json

    mapping = FeedMapping(
        source_id="test-source",
        permission_revision="test-permission-1",
        parser_version="test-parser",
        format="json",
        records_path="offers",
        fields={"title": "title", "fetched_at": "observed"},
    )
    data = json.dumps(
        {"offers": [{"title": "Pixel 8 128 GB", "observed": at.isoformat()}]}
    ).encode()
    first = parse_feed(data, mapping, method="manual_import", at=at)
    second = parse_feed(data, mapping, method="manual_import", at=at + timedelta(days=4))
    assert first.offers[0].fetched_at == second.offers[0].fetched_at == at


@pytest.mark.parametrize("data", [b"price,price\n100,200\n", b"price,title\n100,Pixel,extra\n"])
def test_ambiguous_csv_is_not_silently_overwritten(data, at):
    from market_price_engine.adapters.feeds import FeedError

    mapping = FeedMapping(
        source_id="test-source",
        permission_revision="test-permission-1",
        parser_version="test-parser",
        format="csv",
        fields={},
        observed_at=at,
    )
    with pytest.raises(FeedError):
        parse_feed(data, mapping, method="manual_import", at=at)


def test_old_snapshot_without_raw_evidence_requires_refresh(engine, query, sample, diagnostics, at):
    old = engine.analyze(query, sample, at=at).model_copy(update={"evidence_offers": None})
    result = engine.quote(old, diagnostics(), at=at)
    assert result.lower is None
    assert "INCOMPLETE_SNAPSHOT_EVIDENCE" in result.market_snapshot.failures


def test_tcp_connect_budget_is_not_reused_for_tls(monkeypatch):
    from market_price_engine.adapters import transport as module
    from market_price_engine.adapters.transport import TransportError

    clock = [0.0]

    class Socket:
        closed = False

        def close(self):
            self.closed = True

    sock = Socket()

    def connect(address, timeout):
        clock[0] = 9.0
        return sock

    monkeypatch.setattr(module.time, "monotonic", lambda: clock[0])
    connection = module._PinnedHTTPS("example.test", "8.8.8.8", 8)
    monkeypatch.setattr(module.socket, "create_connection", connect)
    with pytest.raises(TransportError, match="RESPONSE_TIMEOUT"):
        connection.connect()
    assert sock.closed


def test_json_duplicate_price_is_not_silently_overwritten(at):
    from market_price_engine.adapters.feeds import FeedError

    mapping = FeedMapping(
        source_id="test-source",
        permission_revision="test-permission-1",
        parser_version="test-parser",
        format="json",
        fields={},
    )
    with pytest.raises(FeedError, match="MALFORMED_FEED"):
        parse_feed(
            b'{"offers":[{"price":"100","price":"200"}]}', mapping, method="automatic", at=at
        )

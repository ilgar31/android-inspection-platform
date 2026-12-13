"""All prices, URLs and responses here are SYNTHETIC, not market observations."""

import io
import json
import urllib.error
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from email.message import Message
from pathlib import Path

import pytest
from pydantic import ValidationError

from research.market_sources.__main__ import load, main
from research.market_sources.audit import collection_decision, inspect_source
from research.market_sources.offers import Offer, normalize, parse_price, rejection, summarize
from research.market_sources.report import build_report, write_json, write_report
from research.market_sources.transport import Observation, PolicyClient, robots_allowed

AT = datetime(2026, 12, 8, 12, tzinfo=UTC)
VARIANT = {"manufacturer": "Google", "model": "Pixel 8", "storage_gb": 128}


def offer(**changes):
    data = dict(
        source="synthetic",
        external_id="test-1",
        url="https://example.test/offer/1",
        original_title="Google Pixel 8 8/128 GB б/у",
        manufacturer="Google",
        model="Pixel 8",
        storage_gb=128,
        condition="used",
        price=Decimal("20000"),
        currency="RUB",
        region="synthetic city",
        seller_type="private",
        published_at=None,
        fetched_at=AT,
    )
    data.update(changes)
    return Offer(**data)


@pytest.mark.parametrize(
    "text,expected",
    [
        ("20 000 ₽", "20000"),
        ("20\u202f000,50 руб.", "20000.50"),
        ("20000.5 RUB", "20000.5"),
        (None, None),
        ("0", None),
        ("от 20000", None),
        ("2000/мес", None),
        ("-20000", None),
        ("20 000 - 25 000", None),
        ("NaN", None),
        ("Infinity", None),
    ],
)
def test_price_parser(text, expected):
    value = parse_price(text)
    assert value == (Decimal(expected) if expected is not None else None)


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"original_title": "Чехол для Google Pixel 8 128 GB"}, "ACCESSORY"),
        ({"original_title": "Дисплей Pixel 8 128 GB"}, "PART"),
        ({"original_title": "Pixel 8 128 GB реплика"}, "COPY"),
        ({"original_title": "Pixel 8 128 GB на разбор"}, "FOR_PARTS"),
        ({"original_title": "Pixel 8 128 GB 2000 в месяц"}, "PAYMENT"),
        ({"original_title": "Google Pixel 8 Pro 128 GB"}, "WRONG_OR_AMBIGUOUS_MODEL"),
        ({"model": "Pixel 8a"}, "WRONG_MODEL"),
        ({"manufacturer": "Samsung"}, "WRONG_MANUFACTURER"),
        ({"storage_gb": None, "original_title": "Pixel 8"}, "UNKNOWN_STORAGE"),
        ({"storage_gb": 256, "original_title": "Pixel 8 256 GB"}, "WRONG_STORAGE"),
        ({"original_title": "Pixel 8 256 GB"}, "STORAGE_CONFLICT"),
        ({"condition": "unknown"}, "UNKNOWN_CONDITION"),
        ({"original_title": "Pixel 8 128 GB разбитый"}, "CONDITION_CONFLICT"),
        ({"price": None}, "UNKNOWN_OR_NON_RUB_PRICE"),
        ({"currency": "USD"}, "UNKNOWN_OR_NON_RUB_PRICE"),
        ({"seller_type": "unknown"}, "UNKNOWN_SELLER_TYPE"),
        ({"url": None, "external_id": None}, "NO_STABLE_KEY"),
    ],
)
def test_filter_reasons(changes, reason):
    assert rejection(offer(**changes), VARIANT) == reason


def test_exact_normalization_and_nulls():
    raw = offer(manufacturer=None, model=None, storage_gb=None).model_dump()
    raw["price"] = "20 000,50 ₽"
    normalized, reason = normalize(raw, VARIANT)
    assert reason is None
    assert normalized.model == "Pixel 8"
    assert normalized.storage_gb == 128
    assert normalized.price == Decimal("20000.50")
    serialized = normalized.model_dump(mode="json")
    assert serialized["published_at"] is None
    assert serialized["price"] == "20000.50"


def test_ram_is_not_storage():
    assert (
        rejection(offer(storage_gb=None, original_title="Pixel 8 8 GB RAM"), VARIANT)
        == "UNKNOWN_STORAGE"
    )


def test_unknown_condition_not_inferred_from_absence_of_new():
    result, reason = normalize(offer(condition="unknown").model_dump(), VARIANT)
    assert result is None and reason == "UNKNOWN_CONDITION"


@pytest.mark.parametrize(
    "changes",
    [
        {"price": 1.2},
        {"price": True},
        {"price": "NaN"},
        {"price": "Infinity"},
        {"storage_gb": True},
        {"fetched_at": AT.replace(tzinfo=None)},
        {"url": "https://example.test/item?token=private"},
        {"url": "https://:password@example.test/item"},
        {"original_title": "Pixel 8 +7 (999) 123-45-67"},
    ],
)
def test_contract_rejects_bad_values(changes):
    with pytest.raises(ValidationError):
        offer(**changes)


def test_dedup_latest_snapshot_keeps_history_input_and_seller_segments():
    old = offer(price=10000, fetched_at=AT - timedelta(days=1))
    new = offer(price=20000)
    retail = offer(source="retail-test", seller_type="retail", price=30000)
    summary = summarize([old, new, retail], VARIANT, at=AT)
    assert summary["exclusions"] == {"DUPLICATE": 1}
    assert len(summary["segments"]) == 2
    assert {x["median"] for x in summary["segments"]} == {"20000", "30000"}
    assert old.price == 10000
    assert all(x["independent_source_count"] is None for x in summary["segments"])


def test_condition_segments_and_small_sample_not_price_filtered():
    values = [
        offer(external_id=str(i), condition=condition, price=price)
        for i, (condition, price) in enumerate(
            [
                ("used", 100),
                ("used", 100000),
                ("new", 40000),
                ("refurbished", 30000),
                ("defective", 5000),
            ]
        )
    ]
    result = summarize(values, VARIANT, at=AT)
    assert len(result["segments"]) == 4
    used = next(x for x in result["segments"] if x["condition"] == "used")
    assert used["filtered_count"] == 2 and used["iqr_outliers"] == 0
    assert used["median"] == "50050"


@pytest.mark.parametrize("condition,reason", [("used", "CONDITION_CONFLICT"), ("defective", None)])
def test_rebooting_phone_cannot_be_normalized_as_healthy_used(condition, reason):
    # Discovery found this defect phrase in a public title. This record, URL and
    # price remain synthetic; it is not an ingested listing or market evidence.
    raw = offer(
        original_title="Pixel 8 8/128GB (Периодически перезагружается) - Б/У",
        condition=condition,
    ).model_dump()
    normalized, actual_reason = normalize(raw, VARIANT)
    assert actual_reason == reason
    assert (normalized is None) == (reason is not None)


def test_rebooting_phone_is_quarantined_without_changing_healthy_median():
    title = "Pixel 8 128 GB периодически перезагружается б/у"
    values = [
        offer(external_id="healthy", price=20000),
        offer(external_id="mislabeled", original_title=title, price=1000),
        offer(external_id="defective", original_title=title, condition="defective", price=1000),
    ]
    result = summarize(values, VARIANT, at=AT)
    assert result["exclusions"] == {"CONDITION_CONFLICT": 1}
    segments = {segment["condition"]: segment for segment in result["segments"]}
    assert segments["used"]["filtered_count"] == 1
    assert segments["used"]["median"] == "20000"
    assert segments["defective"]["filtered_count"] == 1
    assert segments["defective"]["median"] == "1000"


def test_iqr_and_publication_age_unknown():
    values = [offer(external_id=str(i), price=10000 if i < 10 else 1000000) for i in range(11)]
    result = summarize(values, VARIANT, at=AT)["segments"][0]
    assert result["iqr_outliers"] == 1 and result["filtered_count"] == 10
    assert result["unknown_publication_date_count"] == 10
    assert result["median"] == "10000"


@pytest.mark.parametrize(
    "rules,path,allowed",
    [
        ("User-agent: *\nDisallow: /api*", "/api/v1", False),
        ("User-agent: *\nDisallow: /*?", "/catalog?q=test", False),
        ("User-agent: *\nDisallow: /\nAllow: /legal/", "/legal/terms", True),
        ("User-agent: *\nDisallow: /item$", "/items", True),
        ("User-agent: *\nAllow: /\nUser-agent: GPTBot\nDisallow: /", "/catalog", False),
        ("User-agent: *\nDisallow:", "/catalog", True),
    ],
)
def test_robots_rules(rules, path, allowed):
    assert robots_allowed(rules, path) is allowed


class Response(io.BytesIO):
    status = 200

    def __init__(self, value):
        super().__init__(value)
        self.headers = Message()
        self.headers["Content-Type"] = "text/plain; charset=utf-8"


class Opener:
    def __init__(self, response):
        self.response = response
        self.calls = []

    def open(self, request, timeout):
        self.calls.append(request)
        if isinstance(self.response, Exception):
            raise self.response
        return Response(self.response)


def test_transport_real_shape_no_body_stored():
    opener = Opener(b"User-agent: *\nAllow: /")
    observation, body = PolicyClient({"example.test"}, opener=opener).fetch(
        "https://example.test/robots.txt"
    )
    assert observation.outcome == "RECEIVED" and body
    assert observation.sha256 and observation.elapsed_ms is not None
    assert "text" not in observation.json()
    assert "ResearchBot" in opener.calls[0].get_header("User-agent")


@pytest.mark.parametrize("status", [401, 403, 429])
def test_transport_stops_without_retry(status):
    headers = Message()
    headers["Retry-After"] = "120"
    opener = Opener(
        urllib.error.HTTPError("https://example.test/robots.txt", status, "denied", headers, None)
    )
    client = PolicyClient({"example.test"}, opener=opener)
    first, _ = client.fetch("https://example.test/robots.txt")
    second, _ = client.fetch("https://example.test/legal")
    assert first.outcome == "ACCESS_STOPPED" and first.retry_after == "120"
    assert second.outcome == "NOT_REQUESTED" and len(opener.calls) == 1


def test_transport_timeout_is_error_not_empty_market():
    client = PolicyClient({"example.test"}, opener=Opener(TimeoutError()))
    item, body = client.fetch("https://example.test/robots.txt")
    assert item.outcome == "NETWORK_ERROR" and body is None


def test_transport_size_and_captcha_stop():
    large = PolicyClient({"example.test"}, opener=Opener(b"x" * 10))
    assert large.fetch("https://example.test/robots.txt", limit=5)[0].outcome == "BODY_LIMIT"
    opener = Opener(b"<title>Captcha</title>")
    client = PolicyClient({"example.test"}, opener=opener)
    assert client.fetch("https://example.test/robots.txt")[0].outcome == "CHALLENGE"
    assert client.fetch("https://example.test/legal")[0].outcome == "NOT_REQUESTED"
    assert len(opener.calls) == 1


@pytest.mark.parametrize(
    "url",
    [
        "http://example.test/",
        "https://localhost/",
        "https://example.test:444/",
        "https://user:pass@example.test/",
    ],
)
def test_transport_rejects_unapproved_urls(url):
    opener = Opener(b"test")
    assert PolicyClient({"example.test"}, opener=opener).fetch(url)[0].outcome == "NOT_REQUESTED"
    assert not opener.calls


def test_no_source_is_silently_admitted_and_50_queries_not_50_observations():
    sources = load("sources.json")
    variants = load("variants.json")
    assert len(sources) == 11 and len(variants) == 50
    assert len({(x["manufacturer"], x["model"], x["storage_gb"]) for x in variants}) == 50
    assert any(x["model"] == "Pixel 8" and x["storage_gb"] == 128 for x in variants)
    assert len(load("pilot.json")) == 15
    assert all(collection_decision(x)[0] == "BLOCKED" for x in sources)
    assert collection_decision({"decision": "ENABLED"})[0] == "BLOCKED"


def test_even_permission_does_not_claim_unverified_adapter():
    assert collection_decision(
        dict(
            decision="ENABLED",
            permission_evidence="test",
            free_access_evidence="test",
            retention_terms="test",
        )
    ) == ("UNSUPPORTED", "NO_VERIFIED_LIVE_ADAPTER")


def test_blocked_audit_produces_null_metrics_not_zero(tmp_path):
    source = load("sources.json")[0]

    class Client:
        delay = 5

        def fetch(self, url, **kwargs):
            return Observation(url, AT.isoformat(), "NETWORK_ERROR"), None

    result = inspect_source(source, Client())
    assert result["received_offer_count"] is None
    assert result["normalization_status"] == "NOT_RUN"
    audit = {"completed_at": AT.isoformat(), "sources": [result]}
    report = build_report(audit, load("variants.json"))
    assert all(
        x["median"] is None and x["received_count"] is None for x in report["configurations"]
    )
    write_report(tmp_path, report)
    assert json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))["coverage"] is None
    with pytest.raises(FileExistsError):
        write_json(tmp_path / "results.json", {})


def test_cli_collect_never_requests_network(monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network must not run")

    monkeypatch.setattr(PolicyClient, "fetch", forbidden)
    assert main(["collect", "--source", "avrora"]) == 2
    assert json.loads(capsys.readouterr().out)["status"] == "BLOCKED"


@pytest.mark.parametrize(
    "title,reason",
    [
        ("Google Pixel 8 128 GB case", "ACCESSORY"),
        ("Google Pixel 8 128 GB от 2000", "PRICE_FROM"),
        ("Samsung Galaxy S23 128 GB", "TITLE_MODEL_CONFLICT"),
        ("Google Pixel 8 Plus 128 GB", "WRONG_OR_AMBIGUOUS_MODEL"),
    ],
)
def test_title_conflicts_and_price_basis(title, reason):
    assert rejection(offer(original_title=title), VARIANT) == reason


def test_storage_without_gb_and_future_clock():
    value = offer(original_title="Google Pixel 8 8/128", storage_gb=None)
    assert rejection(value, VARIANT) is None
    assert summarize([value], VARIANT, at=AT - timedelta(seconds=1))["exclusions"] == {
        "FUTURE_FETCH_TIMESTAMP": 1,
    }


def test_redirect_is_not_followed():
    from research.market_sources.transport import NoRedirect

    assert NoRedirect().redirect_request(None, None, 302, "", {}, "https://elsewhere.test/") is None
    opener = Opener(urllib.error.HTTPError("https://example.test/", 302, "", Message(), None))
    item, body = PolicyClient({"example.test"}, opener=opener).fetch("https://example.test/")
    assert item.outcome == "REDIRECT_STOPPED" and body is None and len(opener.calls) == 1


@pytest.mark.parametrize(
    "rules,expected",
    [
        ("User-agent: *\nDisallow: /", "ROBOTS_DISALLOW"),
        ("User-agent: *\nAllow: /\nCrawl-delay: 600", "ROBOTS_DELAY_EXCEEDS_AUDIT_BUDGET"),
        ("User-agent: *\nAllow: /\nCrawl-delay: invalid", "ROBOTS_DELAY_EXCEEDS_AUDIT_BUDGET"),
        ("<html>not robots</html>", "ROBOTS_UNVERIFIED"),
    ],
)
def test_audit_does_not_read_disallowed_or_unverified_paths(rules, expected):
    source = dict(load("sources.json")[0], policy_urls=["https://www.avito.ru/legal/"])

    class Client:
        delay = 5

        def __init__(self):
            self.calls = []

        def fetch(self, url, **kwargs):
            self.calls.append(url)
            return Observation(url, AT.isoformat(), "RECEIVED"), rules

    client = Client()
    result = inspect_source(source, client)
    assert len(client.calls) == 1
    assert result["observations"][1]["detail"] == expected
    assert client.delay == 5


def test_research_not_packaged_or_imported_by_diagnostics():
    root = Path(__file__).resolve().parents[3]
    for folder in [root / "apps/desktop-bench/src", root / "packages/contracts/src"]:
        assert not any(
            "research.market_sources" in p.read_text(encoding="utf-8") for p in folder.rglob("*.py")
        )

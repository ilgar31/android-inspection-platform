import json
from datetime import timedelta
from pathlib import Path

import pytest

from market_price_engine.adapters.feeds import (
    FeedError,
    FeedMapping,
    FeedProvider,
    import_file,
    parse_feed,
)
from market_price_engine.adapters.transport import Endpoint, TransportError
from market_price_engine.cli import main


def mapping(format="json", **changes):
    return FeedMapping.model_validate(
        {
            "source_id": "test-source",
            "permission_revision": "test-permission-1",
            "parser_version": "test-parser",
            "format": format,
            "records_path": "offers",
            "fields": {
                "external_id": "id",
                "url": "url",
                "title": "title",
                "model": "model",
                "storage_gb": "storage",
                "price": "price",
                "published_at": "published_at",
                "condition": "condition",
            },
            "constants": {
                "manufacturer": "Google",
                "currency": "RUB",
                "seller_type": "retail",
                "availability": "active",
                "origin_id": "test-shop",
                "region": "test",
            },
            **changes,
        }
    )


def record(at, index=1):
    return {
        "id": str(index),
        "url": f"https://example.test/{index}",
        "title": "Google Pixel 8 128 GB",
        "model": "Pixel 8",
        "storage": "128",
        "price": "22 100,50 RUB",
        "condition": "used",
        "published_at": (at - timedelta(hours=1)).isoformat(),
    }


@pytest.mark.parametrize("format", ["json", "csv", "xml", "yml"])
def test_all_formats(at, format):
    import csv
    import io
    from xml.sax.saxutils import escape

    item = record(at)
    if format == "json":
        data = json.dumps({"offers": [item]}).encode()
        config = mapping(observed_at=at)
    elif format == "csv":
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=item)
        writer.writeheader()
        writer.writerow(item)
        data = stream.getvalue().encode()
        config = mapping("csv", observed_at=at)
    else:
        body = "".join(f"<{key}>{escape(value)}</{key}>" for key, value in item.items())
        data = (
            "<yml_catalog><shop><offers><offer>" + body + "</offer></offers></shop></yml_catalog>"
        ).encode()
        config = mapping(format, records_path="shop.offers.offer", observed_at=at)
    page = parse_feed(data, config, method="manual_import", at=at)
    assert page.complete and len(page.offers) == 1
    assert str(page.offers[0].price) == "22100.50"
    assert page.offers[0].method == "manual_import"


@pytest.mark.parametrize(
    "data,format",
    [
        (b'{"offers": [', "json"),
        (b'{"offers": NaN}', "json"),
        (b"<root><bad></root>", "xml"),
        (b'<!DOCTYPE x [<!ENTITY x SYSTEM "file:///secret">]><root/>', "xml"),
        ("<root/>".encode("utf-16"), "xml"),
        (b"\x1f\x8bcompressed", "xml"),
        (("<a>" * 40 + "</a>" * 40).encode(), "xml"),
        (b'{"provenance":"synthetic","offers":[]}', "json"),
    ],
)
def test_malformed_and_prohibited(data, format, at):
    with pytest.raises(FeedError):
        parse_feed(data, mapping(format), method="automatic", at=at)


def test_size_records_and_partial(at):
    with pytest.raises(FeedError):
        parse_feed(b" " * 100, mapping(max_bytes=50), method="automatic", at=at)
    with pytest.raises(FeedError):
        parse_feed(
            json.dumps({"offers": [record(at)] * 2}).encode(),
            mapping(max_records=1),
            method="automatic",
            at=at,
        )
    data = json.dumps({"offers": [record(at), {**record(at), "price": "от 100"}]}).encode()
    page = parse_feed(data, mapping(), method="automatic", at=at)
    assert len(page.offers) == 1 and not page.complete and page.rejected_records == 1


def test_import_and_admission(at, tmp_path, registry, grant):
    path = tmp_path / "real-input.json"
    path.write_text(json.dumps({"offers": [record(at)]}), encoding="utf-8")
    page = import_file(path, mapping(observed_at=at), registry, at=at)
    assert page.offers[0].method == "manual_import"
    registry.set(grant(status="REVOKED"))
    with pytest.raises(FeedError, match="SOURCE_NOT_APPROVED"):
        import_file(path, mapping(), registry, at=at)


def test_network_provider_gate_errors_and_no_follow(at, query, registry, grant):
    class Transport:
        calls = 0

        def get(self, endpoint):
            self.calls += 1
            raise TransportError("NETWORK_ERROR")

    transport = Transport()
    endpoint = Endpoint(
        url="https://example.test/feed?token=SECRET",
        allowed_host="example.test",
        allowed_path="/feed",
    )
    provider = FeedProvider(mapping(), endpoint, registry, transport)
    assert provider.fetch_page(query, None, at).errors == ("NETWORK_ERROR",)
    assert provider.discover_variants().status == "UNSUPPORTED"
    registry.set(grant(status="BLOCKED"))
    assert provider.fetch_page(query, None, at).errors == ("SOURCE_NOT_APPROVED",)
    assert transport.calls == 1
    assert "SECRET" not in repr(endpoint)


def test_xml_attributes_params_and_values(at):
    config = mapping(
        "yml",
        records_path="shop.offers.offer",
        fields={
            "external_id": "@id",
            "url": "url",
            "title": "name",
            "model": "model",
            "storage_gb": "param:Память",
            "price": "price",
            "condition": "condition",
        },
        values={"condition": {"Б/У": "used"}},
    )
    data = (
        '<yml_catalog><shop><offers><offer id="123"><url>https://example.test/1</url>'
        '<name>Pixel 8 128 GB</name><model>Pixel 8</model><param name="Память">128</param>'
        "<price>22100</price><condition>Б/У</condition></offer></offers></shop></yml_catalog>"
    )
    page = parse_feed(data.encode(), config, method="automatic", at=at)
    assert page.offers[0].condition == "used" and page.offers[0].storage_gb == 128


def test_synthetic_fixture_rejected(at):
    fixture = Path(__file__).parent / "fixtures" / "synthetic.json"
    with pytest.raises(FeedError, match="SYNTHETIC_PROHIBITED"):
        parse_feed(fixture.read_bytes(), mapping(), method="manual_import", at=at)


def test_cli_valid_rules_and_redacted_errors(rules, tmp_path, capsys):
    path = tmp_path / "rules.json"
    path.write_text(rules(status="DRAFT", approval_ref=None).model_dump_json())
    assert main(["validate-rules", "--rules", str(path)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "DRAFT"
    path.write_text('{"private_url": "https://example.test/?token=SECRET"}')
    assert main(["validate-rules", "--rules", str(path)]) == 2
    assert "SECRET" not in capsys.readouterr().out
    assert main(["schema", "offer"]) == 0
    assert json.loads(capsys.readouterr().out)["title"] == "Offer"

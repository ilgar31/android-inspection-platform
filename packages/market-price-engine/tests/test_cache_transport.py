from datetime import timedelta

import pytest

from market_price_engine import Page, TemporaryCache
from market_price_engine.adapters import transport as module
from market_price_engine.adapters.transport import (
    Endpoint,
    NetworkLimits,
    SafeTransport,
    TransportError,
)


def test_cache_ttl_capacity_and_copy(engine, query, sample, at):
    snapshot = engine.analyze(query, sample, at=at)
    cache = TemporaryCache(ttl_seconds=60, max_entries=1)
    cache.put("one", snapshot, at)
    cache.get("one", at).snapshot.exclusions["tampered"] = 1
    assert cache.get("one", at).snapshot.exclusions == {}
    cache.put("two", snapshot, at)
    assert cache.get("one", at) is None
    assert cache.get("two", at + timedelta(seconds=60)) is None


def test_collect_failed_refresh_and_revocation(engine, query, sample, registry, grant, at):
    class Provider:
        source_id = "test-source"
        error = False

        def fetch_page(self, query, cursor, at):
            if self.error:
                raise OSError("https://private.test/?token=SECRET")
            return Page(offers=tuple(sample))

    provider = Provider()
    good = engine.collect(query, [provider], at=at)
    assert good.market_price == 22100
    provider.error = True
    failed = engine.collect(query, [provider], at=at + timedelta(seconds=1))
    assert failed.market_price is None and failed.observed_median == 22100
    assert failed.failures == ("PROVIDER_ERROR",)
    assert "SECRET" not in failed.model_dump_json()
    cached = engine.cached(query, ["test-source"], at=at + timedelta(seconds=2))
    assert cached.market_price is None and cached.observed_median == 22100
    registry.set(grant(status="REVOKED"))
    assert engine.cached(query, ["test-source"], at=at + timedelta(seconds=3)) is None
    assert engine.cache.get(engine._key(query, ["test-source"]), at) is None


def test_pagination_budget_and_cycles(engine, query, sample, at):
    class Provider:
        source_id = "test-source"
        calls = 0

        def fetch_page(self, query, cursor, at):
            self.calls += 1
            return Page(offers=tuple(sample), next_cursor=str(self.calls))

    provider = Provider()
    result = engine.collect(query, [provider], at=at, max_pages=2)
    assert provider.calls == 2 and result.market_price is None
    assert "PAGE_BUDGET_EXHAUSTED" in result.failures
    result = engine.collect(query, [provider], at=at, max_offers=1)
    assert "OFFER_BUDGET_EXHAUSTED" in result.failures
    assert engine.collect(query, [], at=at).market_price is None
    with pytest.raises(ValueError):
        engine.collect(query, [provider, provider], at=at)


@pytest.mark.parametrize(
    "url",
    [
        "http://example.test/feed",
        "https://evil.test/feed",
        "https://example.test/other",
        "https://user:SECRET@example.test/feed",
        "https://example.test:444/feed",
        "https://example.test/feed#secret",
    ],
)
def test_endpoint_allowlist(url):
    with pytest.raises(TransportError, match="ENDPOINT_NOT_ALLOWED"):
        Endpoint(url=url, allowed_host="example.test", allowed_path="/feed").parts()


class Response:
    def __init__(self, status=200, body=b"{}", headers=None):
        self.status, self.body, self.headers = status, body, headers or {}

    def getheader(self, key, default=None):
        return self.headers.get(key, default)

    def read1(self, count):
        value, self.body = self.body[:count], self.body[count:]
        return value


@pytest.fixture
def fake_network(monkeypatch):
    calls = []

    class Connection:
        sock = None
        response = Response()

        def __init__(self, host, ip, timeout):
            calls.append((host, ip))

        def request(self, method, path, headers):
            assert method == "GET" and headers["Accept-Encoding"] == "identity"

        def getresponse(self):
            return self.response

        def close(self):
            pass

    monkeypatch.setattr(
        module,
        "_resolve",
        lambda host, timeout: [
            (None, None, None, None, ("8.8.8.8", 443)),
        ],
    )
    monkeypatch.setattr(module, "_PinnedHTTPS", Connection)
    return Connection, calls


@pytest.mark.parametrize(
    "response,reason",
    [
        (Response(301), "REDIRECT_STOPPED"),
        (Response(401), "ACCESS_STOPPED"),
        (Response(403), "ACCESS_STOPPED"),
        (Response(429), "ACCESS_STOPPED"),
        (Response(500), "HTTP_ERROR"),
        (Response(headers={"Content-Encoding": "gzip"}), "ENCODING_NOT_SUPPORTED"),
        (Response(headers={"Content-Length": "1000"}), "RESPONSE_TOO_LARGE_OR_INVALID_LENGTH"),
        (Response(body=b"123456"), "RESPONSE_TOO_LARGE"),
        (Response(body=b"1", headers={"Content-Length": "2"}), "INCOMPLETE_RESPONSE"),
        (Response(body=b"<html captcha>"), "CHALLENGE_OR_HTML"),
    ],
)
def test_transport_errors_and_budgets(fake_network, response, reason):
    connection, calls = fake_network
    connection.response = response
    client = SafeTransport(
        NetworkLimits(
            max_bytes=20 if reason == "CHALLENGE_OR_HTML" else 5, max_requests=1, interval_seconds=0
        )
    )
    endpoint = Endpoint(
        url="https://example.test/feed?token=SECRET",
        allowed_host="example.test",
        allowed_path="/feed",
    )
    with pytest.raises(TransportError, match=reason) as error:
        client.get(endpoint)
    assert "SECRET" not in str(error.value) and len(calls) == 1
    with pytest.raises(TransportError):
        client.get(endpoint)
    assert len(calls) == 1  # no retry or follow-up request


def test_private_dns_and_network_redaction(fake_network, monkeypatch):
    connection, calls = fake_network
    endpoint = Endpoint(
        url="https://example.test/feed?token=SECRET",
        allowed_host="example.test",
        allowed_path="/feed",
    )
    monkeypatch.setattr(
        module,
        "_resolve",
        lambda host, timeout: [
            (None, None, None, None, ("127.0.0.1", 443)),
        ],
    )
    with pytest.raises(TransportError, match="NON_PUBLIC_ADDRESS"):
        SafeTransport().get(endpoint)
    assert calls == []
    monkeypatch.setattr(
        module,
        "_resolve",
        lambda host, timeout: [
            (None, None, None, None, ("8.8.8.8", 443)),
        ],
    )

    def fail(*args, **kwargs):
        raise OSError("https://example.test/feed?token=SECRET")

    monkeypatch.setattr(connection, "request", fail)
    with pytest.raises(TransportError, match="NETWORK_ERROR") as error:
        SafeTransport().get(endpoint)
    assert "SECRET" not in str(error.value)


def test_success_identity_bytes(fake_network):
    connection, _ = fake_network
    connection.response = Response(body=b'{"offers":[]}')
    endpoint = Endpoint(
        url="https://example.test/feed", allowed_host="example.test", allowed_path="/feed"
    )
    assert SafeTransport(NetworkLimits(interval_seconds=0)).get(endpoint) == b'{"offers":[]}'

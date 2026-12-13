"""HTTPS only, public IP pinning, exact routes, identity encoding and no redirects/retries."""

import http.client
import ipaddress
import socket
import ssl
import time
from queue import Empty, Queue
from threading import Thread, Timer
from urllib.parse import urlsplit

from pydantic import Field, SecretStr

from ..models import Model


class TransportError(Exception):
    """Contains only an enumerated reason code, never a URL, response or socket exception."""

    CODES = frozenset(
        {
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
        }
    )

    def __init__(self, code):
        super().__init__(code if code in self.CODES else "NETWORK_ERROR")


def _resolve(host: str, timeout: float):
    result = Queue(maxsize=1)

    def resolve():
        try:
            result.put(socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM))
        except OSError:
            result.put(None)

    # DNS API has no timeout argument. A bounded daemon worker lets the caller stop waiting.
    Thread(target=resolve, daemon=True).start()
    try:
        addresses = result.get(timeout=timeout)
    except Empty:
        raise TransportError("RESPONSE_TIMEOUT") from None
    if addresses is None:
        raise TransportError("NETWORK_ERROR")
    return addresses


class NetworkLimits(Model):
    timeout_seconds: int = Field(default=8, strict=True, ge=1, le=60)
    max_bytes: int = Field(default=1048576, strict=True, ge=1, le=16777216)
    max_requests: int = Field(default=4, strict=True, ge=1, le=100)
    interval_seconds: int = Field(default=5, strict=True, ge=0, le=60)


class Endpoint(Model):
    url: SecretStr
    allowed_host: str
    allowed_path: SecretStr

    def parts(self):
        try:
            parsed = urlsplit(self.url.get_secret_value())
            if (
                parsed.scheme != "https"
                or parsed.hostname != self.allowed_host
                or parsed.path != self.allowed_path.get_secret_value()
                or parsed.username
                or parsed.password
                or parsed.fragment
                or parsed.port not in (None, 443)
            ):
                raise ValueError
            return parsed
        except ValueError:
            raise TransportError("ENDPOINT_NOT_ALLOWED") from None


class _PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self, host, ip, timeout):
        super().__init__(host, timeout=timeout, context=ssl.create_default_context())
        self.ip = ip
        self.active_socket = None
        self.deadline = time.monotonic() + timeout

    def connect(self):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise TransportError("RESPONSE_TIMEOUT")
        sock = socket.create_connection((self.ip, 443), timeout=remaining)
        try:
            remaining = self.deadline - time.monotonic()
            if remaining <= 0:
                raise TransportError("RESPONSE_TIMEOUT")
            sock.settimeout(remaining)
            self.sock = self._context.wrap_socket(
                sock,
                server_hostname=self.host,
                do_handshake_on_connect=False,
            )
            self.active_socket = self.sock
            self.sock.do_handshake()
        except BaseException:
            sock.close()
            raise


class SafeTransport:
    def __init__(self, limits: NetworkLimits | None = None):
        self.limits = limits or NetworkLimits()
        self.requests = 0
        self.stopped = False
        self._last_request: float | None = None

    def get(self, endpoint: Endpoint) -> bytes:
        parsed = endpoint.parts()
        if self.stopped:
            raise TransportError("TRANSPORT_STOPPED")
        if self.requests >= self.limits.max_requests:
            raise TransportError("REQUEST_BUDGET_EXHAUSTED")
        self.requests += 1
        if self._last_request is not None:
            delay = self.limits.interval_seconds - (time.monotonic() - self._last_request)
            if delay > 0:
                time.sleep(delay)
        self._last_request = time.monotonic()
        connection = None
        watchdog = None
        try:
            # Resolve once, reject every private/local result, pin the selected address.
            deadline = time.monotonic() + self.limits.timeout_seconds
            addresses = _resolve(parsed.hostname, self.limits.timeout_seconds)
            ips = {entry[4][0] for entry in addresses}
            if not ips or any(not ipaddress.ip_address(ip).is_global for ip in ips):
                raise TransportError("NON_PUBLIC_ADDRESS")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TransportError("RESPONSE_TIMEOUT")
            connection = _PinnedHTTPS(parsed.hostname, sorted(ips)[0], remaining)

            def stop_socket():
                active = getattr(connection, "active_socket", None) or connection.sock
                if active:
                    try:
                        active.shutdown(socket.SHUT_RDWR)
                        active.close()
                    except OSError:
                        pass

            watchdog = Timer(remaining, stop_socket)
            watchdog.daemon = True
            watchdog.start()
            path = parsed.path + ("?" + parsed.query if parsed.query else "")
            connection.request(
                "GET",
                path,
                headers={
                    "Accept-Encoding": "identity",
                    "User-Agent": "AndroidInspectionPrices/0.1",
                    "Accept": "application/xml, application/json, text/csv, text/xml",
                },
            )
            response = connection.getresponse()
            if response.status in (401, 403, 429):
                self.stopped = True
                raise TransportError("ACCESS_STOPPED")
            if 300 <= response.status < 400:
                raise TransportError("REDIRECT_STOPPED")
            if response.status != 200:
                raise TransportError("HTTP_ERROR")
            if response.getheader("Content-Encoding", "identity").lower() != "identity":
                raise TransportError("ENCODING_NOT_SUPPORTED")
            length = response.getheader("Content-Length")
            if length and (not length.isdecimal() or int(length) > self.limits.max_bytes):
                raise TransportError("RESPONSE_TOO_LARGE_OR_INVALID_LENGTH")
            data = bytearray()
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TransportError("RESPONSE_TIMEOUT")
                active = getattr(connection, "active_socket", None) or connection.sock
                if active:
                    active.settimeout(remaining)
                chunk = response.read1(min(65536, self.limits.max_bytes + 1 - len(data)))
                if not chunk:
                    break
                data.extend(chunk)
                if len(data) > self.limits.max_bytes:
                    raise TransportError("RESPONSE_TOO_LARGE")
            if time.monotonic() > deadline:
                raise TransportError("RESPONSE_TIMEOUT")
            if length and len(data) != int(length):
                raise TransportError("INCOMPLETE_RESPONSE")
            preview = bytes(data[:1024]).lower()
            if any(marker in preview for marker in (b"captcha", b"just a moment", b"<html")):
                self.stopped = True
                raise TransportError("CHALLENGE_OR_HTML")
            return bytes(data)
        except TransportError:
            raise
        except (OSError, ValueError, http.client.HTTPException):
            raise TransportError("NETWORK_ERROR") from None
        finally:
            if watchdog:
                watchdog.cancel()
            if connection:
                connection.close()

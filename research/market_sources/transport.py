"""Bounded, identifiable policy inspection. No cookies, proxy rotation or retries."""

import hashlib
import re
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit

USER_AGENT = "AndroidInspectionResearchBot/0.1 (MVP-02 permission audit)"


def now() -> str:
    return datetime.now(UTC).isoformat()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass
class Observation:
    url: str
    checked_at: str
    outcome: str
    http_status: int | None = None
    content_type: str | None = None
    bytes_read: int | None = None
    sha256: str | None = None
    elapsed_ms: int | None = None
    retry_after: str | None = None
    detail: str | None = None

    def json(self) -> dict:
        return asdict(self)


class PolicyClient:
    """Only configured HTTPS hosts; one attempt, 5s spacing, stop on a challenge."""

    def __init__(self, hosts: set[str], *, timeout=8, delay=5, opener=None):
        self.hosts = hosts
        self.timeout = timeout
        self.delay = delay
        self.opener = opener or urllib.request.build_opener(
            urllib.request.ProxyHandler({}), NoRedirect()
        )
        self.last_request: dict[str, float] = {}
        self.stopped: set[str] = set()

    def fetch(self, url: str, *, limit=262144) -> tuple[Observation, str | None]:
        parsed = urlsplit(url)
        observation = Observation(url, now(), "NOT_REQUESTED")
        if (
            parsed.scheme != "https"
            or parsed.hostname not in self.hosts
            or parsed.username
            or parsed.password
            or parsed.port not in (None, 443)
            or parsed.fragment
        ):
            observation.detail = "URL_NOT_ALLOWLISTED"
            return observation, None
        host = parsed.hostname
        if host in self.stopped:
            observation.detail = "HOST_STOPPED_FOR_THIS_RUN"
            return observation, None
        elapsed = time.monotonic() - self.last_request.get(host, 0)
        if elapsed < self.delay:
            time.sleep(self.delay - elapsed)
        started = time.monotonic()
        self.last_request[host] = started
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                observation.http_status = response.status
                observation.content_type = response.headers.get_content_type()
                data = response.read(limit + 1)
                observation.bytes_read = len(data)
                if len(data) > limit:
                    observation.outcome = "BODY_LIMIT"
                    return observation, None
                observation.sha256 = hashlib.sha256(data).hexdigest()
                text = data.decode(response.headers.get_content_charset() or "utf-8", "replace")
                title = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
                challenge_text = (title.group(1) if title else text[:500]).casefold()
                if any(
                    word in challenge_text
                    for word in ("captcha", "just a moment", "доступ ограничен", "access denied")
                ):
                    observation.outcome = "CHALLENGE"
                    self.stopped.add(host)
                    return observation, None
                observation.outcome = "RECEIVED"
                return observation, text
        except urllib.error.HTTPError as error:
            observation.http_status = error.code
            observation.retry_after = error.headers.get("Retry-After")
            observation.outcome = "REDIRECT_STOPPED" if 300 <= error.code < 400 else "HTTP_ERROR"
            if error.code in (401, 403, 429):
                observation.outcome = "ACCESS_STOPPED"
                self.stopped.add(host)
            error.close()
        except (TimeoutError, urllib.error.URLError, OSError) as error:
            observation.outcome = "NETWORK_ERROR"
            # Exception messages may contain URLs or local paths: retain only the type.
            observation.detail = type(error).__name__
        finally:
            observation.elapsed_ms = round((time.monotonic() - started) * 1000)
        return observation, None


def robots_allowed(text: str, path: str, agent="AndroidInspectionResearchBot") -> bool:
    """Longest-rule match incl. * and $. Also honor explicit GPTBot restrictions."""
    groups: list[tuple[list[str], list[tuple[str, str]]]] = []
    agents: list[str] = []
    rules: list[tuple[str, str]] = []
    for raw in [*text.splitlines(), "User-agent: __END__"]:
        line = raw.split("#", 1)[0].strip()
        key, sep, value = line.partition(":")
        if not sep:
            continue
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            if rules:
                groups.append((agents, rules))
                agents, rules = [], []
            agents.append(value.lower())
        elif key in ("allow", "disallow") and agents:
            rules.append((key, value))

    def allowed_for(name):
        matching = [(a, r) for a, r in groups if any(x != "*" and x in name.lower() for x in a)]
        if not matching:
            matching = [(a, r) for a, r in groups if "*" in a]
        matches = []
        for _, group_rules in matching:
            for kind, pattern in group_rules:
                if not pattern:
                    continue
                anchored = pattern.endswith("$")
                pattern = pattern.removesuffix("$")
                regex = "^" + re.escape(pattern).replace(r"\*", ".*") + ("$" if anchored else "")
                if re.search(regex, path):
                    matches.append((len(pattern.replace("*", "")), kind == "allow"))
        return max(matches, default=(0, True))[1]

    return allowed_for(agent) and allowed_for("GPTBot")

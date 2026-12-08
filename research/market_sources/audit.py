"""Real policy probes, with no extraction of offers before documented permission."""

import json
from urllib.parse import urlsplit

from . import VERSION
from .transport import PolicyClient, now, robots_allowed


def collection_decision(source: dict) -> tuple[str, str]:
    if source["decision"] != "ENABLED":
        return "BLOCKED", "SOURCE_NOT_ENABLED"
    if source.get("permission_evidence") is None or source.get("free_access_evidence") is None:
        return "BLOCKED", "DOCUMENTED_PERMISSION_AND_ZERO_COST_REQUIRED"
    if source.get("retention_terms") is None:
        return "BLOCKED", "RETENTION_TERMS_UNKNOWN"
    # No live adapter has been validated. Do not turn a future permission edit into a collector.
    return "UNSUPPORTED", "NO_VERIFIED_LIVE_ADAPTER"


def inspect_source(source: dict, client: PolicyClient) -> dict:
    records = []
    observation, robots = client.fetch(source["robots_url"], limit=65536)
    records.append({"purpose": "robots_policy", **observation.json()})
    robots_valid = (
        robots is not None
        and "<html" not in robots.lower()
        and any(line.lower().startswith("user-agent:") for line in robots.splitlines())
    )
    rules = None
    required_delay = client.delay
    if robots_valid:
        rules = [
            line.strip()
            for line in robots.splitlines()
            if line.lower().startswith(("user-agent:", "allow:", "disallow:", "crawl-delay:"))
        ]
        delays = []
        for line in robots.splitlines():
            key, _, value = line.partition(":")
            if key.strip().lower() == "crawl-delay":
                try:
                    delays.append(float(value.strip()))
                except ValueError:
                    delays.append(float("inf"))
        if delays:
            required_delay = max(client.delay, max(delays))
    for url in source.get("policy_urls", []):
        path = urlsplit(url).path or "/"
        if robots_valid and robots_allowed(robots, path) and required_delay <= 60:
            previous_delay = client.delay
            client.delay = required_delay
            try:
                item, _ = client.fetch(url)
            finally:
                client.delay = previous_delay
            records.append({"purpose": "terms_or_official_api_docs", **item.json()})
        else:
            records.append(
                {
                    "purpose": "terms_or_official_api_docs",
                    "url": url,
                    "checked_at": now(),
                    "outcome": "NOT_REQUESTED",
                    "detail": (
                        "ROBOTS_DELAY_EXCEEDS_AUDIT_BUDGET"
                        if robots_valid and required_delay > 60
                        else "ROBOTS_DISALLOW"
                        if robots_valid
                        else "ROBOTS_UNVERIFIED"
                    ),
                }
            )
    status, reason = collection_decision(source)
    return {
        "source": source["id"],
        "decision": source["decision"],
        "decision_reason": source["reason"],
        "observations": records,
        "robots_rules": rules,
        "catalog_path_allowed_by_robots": (
            robots_allowed(robots, urlsplit(source["catalog_url"]).path or "/")
            if robots_valid
            else None
        ),
        "collection_status": status,
        "collection_reason": reason,
        "offers_request_status": "NOT_REQUESTED",
        "received_offer_count": None,
        "normalized_offer_count": None,
        "available_offer_count": None,
        "sample_complete": None,
        "normalization_status": "NOT_RUN",
        "limitation": "No documented free automated access; no offers requested or stored.",
    }


def run_audit(sources: list[dict], *, client=None) -> dict:
    hosts = {
        urlsplit(url).hostname
        for source in sources
        for url in [source["robots_url"], *source.get("policy_urls", [])]
    }
    client = client or PolicyClient(hosts)
    started = now()
    results = []
    for source in sources:
        print(json.dumps({"auditing": source["id"]}), flush=True)
        results.append(inspect_source(source, client))
    return {
        "schema_version": "market-source-audit/1",
        "tool_version": VERSION,
        "started_at": started,
        "completed_at": now(),
        "mode": "REAL_HTTP_POLICY_AUDIT_NO_OFFER_COLLECTION",
        "sources": results,
    }

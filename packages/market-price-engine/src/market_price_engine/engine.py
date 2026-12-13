import hashlib
import json
from datetime import UTC, datetime

from .admission import AdmissionRegistry
from .cache import TemporaryCache
from .models import DiagnosticResult, MarketSnapshot, Offer, QualityPolicy, Query
from .pricing import RulesService, calculate
from .providers import Page, PriceProvider
from .quality import build_snapshot


class MarketPriceEngine:
    def __init__(
        self,
        registry: AdmissionRegistry,
        rules: RulesService,
        *,
        policy: QualityPolicy | None = None,
        cache: TemporaryCache | None = None,
        aliases: dict[str, str] | None = None,
    ):
        self.registry = registry
        self.rules = rules
        self.policy = policy or QualityPolicy()
        self.cache = cache or TemporaryCache()
        self.aliases = dict(aliases or {})

    def analyze(
        self,
        query: Query,
        offers: list[Offer],
        *,
        at: datetime | None = None,
        complete=True,
        failures=(),
    ) -> MarketSnapshot:
        return build_snapshot(
            offers,
            query,
            self.registry,
            self.policy,
            at or datetime.now(UTC),
            complete=complete,
            failures=failures,
            aliases=self.aliases,
        )

    def quote(
        self,
        market: MarketSnapshot,
        diagnostics: DiagnosticResult | None,
        *,
        at: datetime | None = None,
    ):
        at = at or datetime.now(UTC)
        failures = list(market.failures)
        if market.evidence_offers is None:
            failures.append("INCOMPLETE_SNAPSHOT_EVIDENCE")
        if market.collection_key:
            entry = self.cache.get(market.collection_key, at)
            if entry is None:
                failures.append("COLLECTION_STATE_UNAVAILABLE")
            elif entry.last_errors:
                failures.append("LATEST_COLLECTION_FAILED")
            elif entry.stored_at > market.calculated_at:
                failures.append("COLLECTION_SUPERSEDED")
        # Re-evaluate the evidence, never trust a persisted/caller-edited market_price.
        current = self.analyze(
            market.query,
            list(market.evidence_offers if market.evidence_offers is not None else market.offers),
            at=at,
            complete=market.complete,
            failures=tuple(sorted(set(failures))),
        )
        result = calculate(current, diagnostics, self.rules.current(), at=at)
        return result.model_copy(update={"input_market_snapshot_id": market.snapshot_id})

    def _key(self, query: Query, source_ids) -> str:
        data = {
            "query": query.model_dump(mode="json"),
            "sources": sorted(set(source_ids)),
            "policy": self.policy.model_dump(mode="json"),
            "aliases": self.aliases,
            "algorithm": "market-engine/1.1",
        }
        return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()

    def cached(self, query: Query, source_ids, *, at: datetime | None = None):
        at = at or datetime.now(UTC)
        key = self._key(query, source_ids)
        entry = self.cache.get(key, at)
        if entry is None:
            return None
        evidence = entry.snapshot.evidence_offers or entry.snapshot.offers
        if any(self.registry.offer_reason(x, at) for x in evidence):
            self.cache.discard(key)
            return None
        current = self.analyze(
            query,
            list(evidence),
            at=at,
            complete=entry.snapshot.complete and not entry.last_errors,
            failures=entry.last_errors or entry.snapshot.failures,
        )
        return current.model_copy(update={"collection_key": key})

    def collect(
        self,
        query: Query,
        providers: list[PriceProvider],
        *,
        at: datetime | None = None,
        max_pages=4,
        max_offers=10000,
    ):
        if not 1 <= max_pages <= 100 or not 1 <= max_offers <= 100000:
            raise ValueError("INVALID_COLLECTION_BUDGET")
        fixed_time = at is not None
        at = at or datetime.now(UTC)
        ids = [x.source_id for x in providers]
        if len(set(ids)) != len(ids):
            raise ValueError("DUPLICATE_PROVIDER")
        key = self._key(query, ids)
        errors, offers = [], []
        complete = bool(providers)
        for provider in providers:
            reason = self.registry.reason(provider.source_id, "automatic", at)
            if reason:
                errors.append(reason)
                complete = False
                continue
            cursor, seen = None, set()
            for _ in range(max_pages):
                try:
                    page = Page.model_validate(provider.fetch_page(query, cursor, at).model_dump())
                except Exception:
                    # Third-party errors may contain credentials. Never include their text.
                    errors.append("PROVIDER_ERROR")
                    complete = False
                    break
                if any(
                    x.source_id != provider.source_id or x.method != "automatic"
                    for x in page.offers
                ):
                    errors.append("PROVIDER_PROVENANCE_MISMATCH")
                    complete = False
                    break
                remaining = max_offers - len(offers)
                offers.extend(page.offers[:remaining])
                if len(page.offers) > remaining:
                    errors.append("OFFER_BUDGET_EXHAUSTED")
                    complete = False
                    break
                errors.extend(page.errors)
                if page.rejected_records and not page.errors:
                    errors.append("INVALID_RECORDS")
                    complete = False
                complete = complete and page.complete and not page.errors
                if page.next_cursor is None:
                    break
                if page.next_cursor in seen:
                    errors.append("REPEATED_CURSOR")
                    complete = False
                    break
                seen.add(page.next_cursor)
                cursor = page.next_cursor
            else:
                errors.append("PAGE_BUDGET_EXHAUSTED")
                complete = False
        if not providers:
            errors.append("NO_PROVIDERS")
        if not fixed_time:
            at = datetime.now(UTC)
        previous = self.cache.get(key, at)
        if errors and not offers and previous:
            offers = list(previous.snapshot.evidence_offers or previous.snapshot.offers)
        snapshot = self.analyze(
            query, offers, at=at, complete=complete, failures=tuple(sorted(set(errors)))
        )
        snapshot = snapshot.model_copy(update={"collection_key": key})
        if complete and snapshot.market_price is not None:
            self.cache.put(key, snapshot, at)
        elif previous:
            self.cache.failed_attempt(key, at, tuple(sorted(set(errors))) or ("UNUSABLE_UPDATE",))
        return snapshot

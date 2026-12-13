"""Bounded process-memory cache; no persistent stock database or offline workflow."""

from collections import OrderedDict
from datetime import datetime
from threading import RLock

from .models import MarketSnapshot, Model


class CacheEntry(Model):
    snapshot: MarketSnapshot
    stored_at: datetime
    last_attempt_at: datetime
    last_errors: tuple[str, ...] = ()


class TemporaryCache:
    def __init__(self, *, ttl_seconds=900, max_entries=128):
        if ttl_seconds <= 0 or max_entries <= 0:
            raise ValueError("INVALID_CACHE_LIMIT")
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._entries: OrderedDict[str, CacheEntry] = OrderedDict()
        self._lock = RLock()

    def get(self, key: str, at: datetime) -> CacheEntry | None:
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            age = (at - entry.stored_at).total_seconds()
            if age < 0 or age >= self.ttl_seconds:
                del self._entries[key]
                return None
            self._entries.move_to_end(key)
            return entry.model_copy(deep=True)

    def put(self, key: str, snapshot: MarketSnapshot, at: datetime):
        with self._lock:
            self._entries[key] = CacheEntry(
                snapshot=snapshot.model_copy(deep=True), stored_at=at, last_attempt_at=at
            )
            self._entries.move_to_end(key)
            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)

    def failed_attempt(self, key: str, at: datetime, errors: tuple[str, ...]):
        with self._lock:
            entry = self._entries.get(key)
            if entry:
                self._entries[key] = entry.model_copy(
                    update={
                        "last_attempt_at": at,
                        "last_errors": errors,
                    }
                )

    def discard(self, key: str):
        with self._lock:
            self._entries.pop(key, None)

    def clear(self):
        with self._lock:
            self._entries.clear()

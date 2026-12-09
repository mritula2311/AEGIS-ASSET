"""Thread-safe backend caching layer replacing Streamlit's st.cache_data."""
from __future__ import annotations

import threading
import time
from typing import Any, Callable, TypeVar

T = TypeVar("T")


class TTLCache:
    def __init__(self, ttl_seconds: float = 300.0, max_items: int = 32):
        self.ttl_seconds = ttl_seconds
        self.max_items = max_items
        self._lock = threading.Lock()
        self._store: dict[str, tuple[float, Any]] = {}

    def get_or_set(self, key: str, loader: Callable[[], T]) -> T:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is not None and (now - entry[0]) <= self.ttl_seconds:
                return entry[1]
        val = loader()
        with self._lock:
            if len(self._store) >= self.max_items:
                oldest_key = min(self._store, key=lambda k: self._store[k][0])
                self._store.pop(oldest_key, None)
            self._store[key] = (now, val)
        return val

    def invalidate(self, prefix: str | None = None) -> None:
        with self._lock:
            if prefix is None:
                self._store.clear()
            else:
                for k in list(self._store):
                    if k.startswith(prefix):
                        self._store.pop(k, None)


BACKEND_CACHE = TTLCache(ttl_seconds=600.0, max_items=48)


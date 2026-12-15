"""Minimal in-memory fixed-window rate limiter for P0.

Production deployment should replace this with a Redis-backed limiter shared
across API replicas. The interface is intentionally small.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict


class InMemoryRateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hits: dict[str, list[float]] = defaultdict(list)

    def allow(self, key: str, limit: int, window_seconds: int = 60) -> bool:
        if limit <= 0:
            return True
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            entries = [ts for ts in self._hits[key] if ts > cutoff]
            if len(entries) >= limit:
                self._hits[key] = entries
                return False
            entries.append(now)
            self._hits[key] = entries
            return True

    def reset(self, key: str | None = None) -> None:
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)


login_rate_limiter = InMemoryRateLimiter()

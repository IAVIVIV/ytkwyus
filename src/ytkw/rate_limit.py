from __future__ import annotations
from dataclasses import dataclass
from time import time
from collections import deque

@dataclass
class SlidingWindowLimiter:
    limit_per_minute: int
    _hits: dict[str, deque[float]]

    def __init__(self, limit_per_minute: int):
        self.limit_per_minute = max(1, int(limit_per_minute))
        self._hits = {}

    def allow(self, key: str) -> bool:
        now = time()
        q = self._hits.get(key)
        if q is None:
            q = deque()
            self._hits[key] = q

        # drop older than 60s
        cutoff = now - 60.0
        while q and q[0] < cutoff:
            q.popleft()

        if len(q) >= self.limit_per_minute:
            return False
        q.append(now)
        return True

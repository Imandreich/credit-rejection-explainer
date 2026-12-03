from __future__ import annotations

import math
import time
from collections import deque

from .config import settings


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque] = {}
        self._purge_after = 0.0

    def check(self, *keys: str) -> int | None:
        if settings.EVAL_MODE and settings.USE_MOCKS:
            return None
        now = time.monotonic()
        window = settings.RATE_LIMIT_WINDOW_SEC
        cutoff = now - window
        if now >= self._purge_after:
            self._hits = {key: hits for key, hits in self._hits.items() if hits and hits[-1] > cutoff}
            self._purge_after = now + window
        queues = [self._hits.get(key, deque()) for key in keys]
        for hits in queues:
            while hits and hits[0] <= cutoff:
                hits.popleft()
            if len(hits) >= settings.RATE_LIMIT_MAX:
                return max(1, math.ceil(window - (now - hits[0])))
        for key, hits in zip(keys, queues):
            hits.append(now)
            self._hits[key] = hits
        return None


limiter = RateLimiter()

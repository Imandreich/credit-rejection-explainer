from __future__ import annotations

import time
from collections import defaultdict, deque

from .config import settings


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque] = defaultdict(deque)

    def check(self, key: str) -> int | None:
        """Вернёт Retry-After (сек) при превышении, иначе None."""
        if settings.EVAL_MODE:
            return None
        now = time.monotonic()
        dq = self._hits[key]
        while dq and now - dq[0] > settings.RATE_LIMIT_WINDOW_SEC:
            dq.popleft()
        if len(dq) >= settings.RATE_LIMIT_MAX:
            return int(settings.RATE_LIMIT_WINDOW_SEC - (now - dq[0])) + 1
        dq.append(now)
        return None


limiter = RateLimiter()
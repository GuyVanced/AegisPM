"""In-process sliding-window rate limiter for auth and API protection."""

from __future__ import annotations

import time
from collections import defaultdict, deque

from aegispm.shared.errors import AegisError


class SlidingWindowLimiter:
    def __init__(self, max_requests: int, window_seconds: int) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        q = self._hits[key]
        while q and q[0] <= cutoff:
            q.popleft()
        if len(q) >= self.max_requests:
            raise AegisError(
                status=429,
                title="Too many requests",
                detail=f"Rate limit exceeded. Retry after {self.window_seconds} seconds.",
                error_code="RATE_LIMIT_EXCEEDED",
            )
        q.append(now)

    def reset(self) -> None:
        self._hits.clear()


login_ip_limiter = SlidingWindowLimiter(max_requests=20, window_seconds=900)

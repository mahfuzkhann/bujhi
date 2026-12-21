"""Simple per-IP sliding-window rate limiter (in memory)."""
from __future__ import annotations

import math
import threading
import time
from collections import deque
from typing import Callable

from fastapi import HTTPException, Request

from app import config


class RateLimiter:
    """Allow at most `max_requests` per `window_seconds` for each client id."""

    def __init__(
        self,
        max_requests: int = config.RATE_LIMIT_MAX_REQUESTS,
        window_seconds: float = config.RATE_LIMIT_WINDOW_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._calls_since_cleanup = 0

    def check(self, client_id: str) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        now = self._clock()
        with self._lock:
            self._calls_since_cleanup += 1
            if self._calls_since_cleanup >= 500:
                self._cleanup(now)
                self._calls_since_cleanup = 0

            hits = self._hits.setdefault(client_id, deque())
            cutoff = now - self.window_seconds
            while hits and hits[0] <= cutoff:
                hits.popleft()

            if len(hits) >= self.max_requests:
                retry_after = max(1, math.ceil(hits[0] + self.window_seconds - now))
                return False, retry_after

            hits.append(now)
            return True, 0

    def _cleanup(self, now: float) -> None:
        """Forget clients with no recent requests so memory cannot grow forever."""
        cutoff = now - self.window_seconds
        stale = [cid for cid, hits in self._hits.items() if not hits or hits[-1] <= cutoff]
        for cid in stale:
            del self._hits[cid]


def client_id(request: Request) -> str:
    """Identify the caller by IP address.

    Behind a trusted reverse proxy (Hugging Face Spaces, Render) every request
    appears to come from the proxy, so the real address is in X-Forwarded-For.
    That header is only trusted when TRUST_PROXY_HEADERS=true because anyone
    can send it directly.
    """
    if config.trust_proxy_headers():
        first = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        if first:
            return first[:64]
    return request.client.host if request.client else "unknown"


def enforce_rate_limit(request: Request) -> None:
    """FastAPI dependency: raise HTTP 429 when the caller is over the limit."""
    limiter: RateLimiter = request.app.state.limiter
    allowed, retry_after = limiter.check(client_id(request))
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Too many requests. Please wait {retry_after} seconds and try again.",
            headers={"Retry-After": str(retry_after)},
        )
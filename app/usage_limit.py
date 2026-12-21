"""Server-wide cap on live Gemini requests, to protect the API bill.

The budget is shared by EVERYONE using this running server: once `limit`
live answers have been delivered, Bujhi stops calling Gemini and shows saved
examples instead. The counter lives in memory only, so it starts again from 0
whenever the server restarts (see the README for what that means on hosting
platforms that restart or sleep).

What uses up the budget: one live diagnosis or one live hint request that
actually reached Gemini and produced a usable answer. Cached answers, saved
examples and failed requests do not use it up.
"""
from __future__ import annotations

import threading


class LiveBudget:
    """Thread-safe counter: reserve a slot before a call, refund it if the call fails."""

    def __init__(self, limit: int) -> None:
        if limit < 0:
            raise ValueError("limit must be 0 or more")
        self._limit = limit
        self._used = 0
        self._lock = threading.Lock()

    def try_reserve(self) -> bool:
        """Take one slot. Returns False (and takes nothing) when the budget is empty."""
        with self._lock:
            if self._used >= self._limit:
                return False
            self._used += 1
            return True

    def refund(self) -> None:
        """Give one slot back (used when a reserved call produced no usable answer)."""
        with self._lock:
            if self._used > 0:
                self._used -= 1

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return {"limit": self._limit, "used": self._used, "remaining": self._limit - self._used}
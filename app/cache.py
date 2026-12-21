"""Small in-memory cache. Never written to disk, so it disappears on restart.

Keys are tuples built with make_key(). A single Gemini result is reused when
the same question, answer text and language are submitted again.
"""
from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Any

from app.config import CACHE_MAX_ENTRIES


def normalize_text(text: str) -> str:
    """Collapse whitespace so 'a  b' and 'a b ' share one cache entry."""
    return " ".join(text.split())


def make_key(*parts: Any) -> tuple:
    return tuple(normalize_text(part) if isinstance(part, str) else part for part in parts)


class AnswerCache:
    """Thread-safe LRU cache with a fixed maximum size."""

    def __init__(self, max_entries: int = CACHE_MAX_ENTRIES) -> None:
        self._max_entries = max_entries
        self._data: OrderedDict[tuple, Any] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: tuple) -> Any | None:
        with self._lock:
            if key not in self._data:
                return None
            self._data.move_to_end(key)
            return self._data[key]

    def set(self, key: tuple, value: Any) -> None:
        with self._lock:
            self._data[key] = value
            self._data.move_to_end(key)
            while len(self._data) > self._max_entries:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._data)


# Shared instances used by the application.
DIAGNOSIS_CACHE = AnswerCache()
HINT_CACHE = AnswerCache()
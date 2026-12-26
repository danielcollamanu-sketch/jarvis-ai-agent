from __future__ import annotations

import hashlib
import logging
import math
import threading
import time
from collections import OrderedDict
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger("jarvis.embeddings")


class EmbeddingService:
    """Local embeddings with bounded thread-safe LRU cache and lexical fallback.

    The cache key includes the model and normalized text hash. It avoids repeating
    expensive Ollama embedding calls for identical queries while bounding RAM use.
    Remote providers remain blocked unless the configuration explicitly allows them.
    """

    def __init__(self, client: Any, model: str = "nomic-embed-text",
                 dimension: int = 768, enabled: bool = True,
                 base_url: str = "http://127.0.0.1:11434/v1", require_local: bool = True,
                 cache_size: int = 512, cache_ttl_seconds: int = 3600) -> None:
        self.client = client
        self.model = str(model)[:120]
        self.dimension = max(1, min(int(dimension), 4096))
        self.require_local = bool(require_local)
        try:
            self.cache_size = max(0, min(int(cache_size), 10000))
        except (TypeError, ValueError, OverflowError):
            self.cache_size = 512
        try:
            self.cache_ttl_seconds = max(30, min(int(cache_ttl_seconds), 86400 * 30))
        except (TypeError, ValueError, OverflowError):
            self.cache_ttl_seconds = 3600
        self._cache: OrderedDict[str, tuple[float, tuple[float, ...]]] = OrderedDict()
        self._cache_lock = threading.RLock()
        self._inflight: dict[str, threading.Event] = {}
        self._cache_hits = 0
        self._cache_misses = 0
        self._cache_evictions = 0
        self.last_error: str | None = None
        parsed = urlparse(str(base_url))
        is_local = parsed.hostname in {"127.0.0.1", "localhost", "::1"}
        self.enabled = bool(enabled and client is not None and (is_local or not self.require_local))
        if enabled and client is not None and self.require_local and not is_local:
            self.last_error = "remote_provider_blocked_by_local_only_policy"

    @staticmethod
    def _normalize(text: str) -> str:
        return " ".join(str(text).strip().split())

    def _cache_key(self, text: str) -> str:
        digest = self.hash_text(text)
        return f"{self.model}:{digest}"

    def _cache_put(self, key: str, vector: list[float]) -> None:
        if not self.cache_size:
            return
        with self._cache_lock:
            self._cache[key] = (time.monotonic(), tuple(vector))
            self._cache.move_to_end(key)
            while len(self._cache) > self.cache_size:
                self._cache.popitem(last=False)
                self._cache_evictions += 1

    def embed(self, text: str) -> list[float] | None:
        normalized = self._normalize(text) if isinstance(text, str) else ""
        if not self.enabled or not normalized:
            return None
        # Embeddings are whitespace-insensitive for this cache only; source text is unchanged.
        key = self._cache_key(normalized)
        owner = False
        event: threading.Event | None = None
        now = time.monotonic()
        with self._cache_lock:
            cached = self._cache.get(key) if self.cache_size else None
            if cached is not None:
                created, vector = cached
                if now - created <= self.cache_ttl_seconds:
                    self._cache.move_to_end(key)
                    self._cache_hits += 1
                    return list(vector)
                self._cache.pop(key, None)
            event = self._inflight.get(key)
            if event is None:
                event = threading.Event()
                self._inflight[key] = event
                self._cache_misses += 1
                owner = True
        if not owner:
            # Single-flight: simultaneous requests for the same text share one provider call.
            if event is not None and event.wait(timeout=120):
                with self._cache_lock:
                    cached = self._cache.get(key) if self.cache_size else None
                    if cached is not None and time.monotonic() - cached[0] <= self.cache_ttl_seconds:
                        self._cache.move_to_end(key)
                        self._cache_hits += 1
                        return list(cached[1])
            return None
        try:
            response = self.client.embeddings.create(model=self.model, input=normalized[:8000])
            data = getattr(response, "data", None) or []
            if not data:
                raise ValueError("empty_embedding_response")
            vector = [float(value) for value in data[0].embedding]
            if not 1 <= len(vector) <= 4096 or any(not math.isfinite(v) for v in vector):
                raise ValueError("invalid_embedding_vector")
            self.dimension = len(vector)
            self._cache_put(key, vector)
            self.last_error = None
            return vector
        except Exception as exc:
            self.last_error = type(exc).__name__
            logger.debug("Embedding no disponible: %s", type(exc).__name__)
            return None
        finally:
            with self._cache_lock:
                pending = self._inflight.pop(key, None)
                if pending is not None:
                    pending.set()

    def cache_stats(self) -> dict[str, int | float]:
        with self._cache_lock:
            total = self._cache_hits + self._cache_misses
            return {
                "entries": len(self._cache), "max_entries": self.cache_size,
                "hits": self._cache_hits, "misses": self._cache_misses,
                "evictions": self._cache_evictions,
                "hit_rate": round(self._cache_hits / total, 3) if total else 0.0,
            }

    def clear_cache(self) -> int:
        with self._cache_lock:
            size = len(self._cache)
            self._cache.clear()
            return size

    @staticmethod
    def hash_text(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()

    @staticmethod
    def cosine(a: list[float], b: list[float]) -> float:
        if not a or not b or len(a) != len(b):
            return 0.0
        if any(not math.isfinite(float(x)) for x in (*a, *b)):
            return 0.0
        dot = sum(x * y for x, y in zip(a, b))
        na = sum(x * x for x in a)
        nb = sum(y * y for y in b)
        if na <= 0.0 or nb <= 0.0:
            return 0.0
        score = dot / (math.sqrt(na) * math.sqrt(nb))
        return max(-1.0, min(1.0, score))

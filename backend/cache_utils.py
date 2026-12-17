"""Bounded O(1) TTL/LRU caching, per-IP rate limiting, and personal cookie sanitization.

All data structures have strict upper bounds on both entry count and memory footprint so
low-RAM hosts (e.g. 2 vCPU / 2 GiB VPS without swap) cannot suffer unbounded memory growth
under public traffic.
"""

from __future__ import annotations

from collections import OrderedDict, deque
import hashlib
from http.cookies import SimpleCookie
import json
import threading
import time
from typing import Any


class BoundedTTLCache:
    """Thread-safe O(1) LRU + TTL cache with strict entry-count and byte-size budgets.

    Time complexity:
        - get / set / delete: O(1) amortized (OrderedDict hash table + doubly-linked list)
        - purge_expired: O(K) where K is number of expired items at head/scanned
    Space complexity:
        - Strictly bounded by O(min(max_entries, max_total_bytes)).
    """

    def __init__(
        self,
        *,
        max_entries: int = 64,
        max_total_bytes: int = 8 * 1024 * 1024,
        default_ttl_s: float = 120.0,
    ) -> None:
        self.max_entries = max(1, int(max_entries))
        self.max_total_bytes = max(1024, int(max_total_bytes))
        self.default_ttl_s = max(1.0, float(default_ttl_s))
        # key -> (expires_at_monotonic, byte_size, payload_json_bytes)
        # Storing compact serialized JSON bytes guarantees:
        # 1. Exact byte accounting (no hidden Python object graph bloat)
        # 2. Zero shared-mutation bugs between callers (each get returns a fresh object)
        # 3. Smaller RAM footprint than nested Python dicts for large 1,500-song lists
        self._store: OrderedDict[str, tuple[float, int, bytes]] = OrderedDict()
        self._total_bytes = 0
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0

    def get(self, key: str, *, now: float | None = None) -> Any | None:
        ts = time.monotonic() if now is None else float(now)
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self.misses += 1
                return None
            expires_at, size, raw = entry
            if expires_at <= ts:
                self._store.pop(key, None)
                self._total_bytes -= size
                self.misses += 1
                return None
            self._store.move_to_end(key)
            self.hits += 1
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception:
            self.delete(key)
            return None

    def set(self, key: str, value: Any, *, ttl_s: float | None = None, now: float | None = None) -> bool:
        try:
            raw = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError):
            return False
        size = len(raw)
        # Never cache a single pathological entry larger than half the total cache budget.
        if size > self.max_total_bytes // 2:
            return False
        ttl = self.default_ttl_s if ttl_s is None else max(1.0, float(ttl_s))
        ts = time.monotonic() if now is None else float(now)
        expires_at = ts + ttl

        with self._lock:
            old = self._store.pop(key, None)
            if old is not None:
                self._total_bytes -= old[1]

            # Evict oldest LRU entries until within both entry count and byte budgets (O(1) per eviction).
            while self._store and (
                len(self._store) >= self.max_entries or (self._total_bytes + size) > self.max_total_bytes
            ):
                _, (_, ev_size, _) = self._store.popitem(last=False)
                self._total_bytes -= ev_size

            self._store[key] = (expires_at, size, raw)
            self._total_bytes += size
            return True

    def delete(self, key: str) -> None:
        with self._lock:
            old = self._store.pop(key, None)
            if old is not None:
                self._total_bytes -= old[1]

    def clear(self) -> None:
        with self._lock:
            self._store.clear()
            self._total_bytes = 0

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {
                "entries": len(self._store),
                "total_bytes": self._total_bytes,
                "max_entries": self.max_entries,
                "max_total_bytes": self.max_total_bytes,
                "hits": self.hits,
                "misses": self.misses,
            }


def hash_cache_secret(secret: str) -> str:
    """Return a short non-reversible digest so raw user cookies never sit in cache keys."""
    if not secret:
        return "anon"
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()[:20]


class SlidingWindowRateLimiter:
    """Bounded O(1)-amortized per-key sliding-window rate limiter.

    Space complexity: O(max_keys * max_requests), strictly bounded via LRU eviction.
    Time complexity: O(1) amortized per check (each timestamp pushed once and popped once).
    """

    def __init__(
        self,
        *,
        max_requests: int = 12,
        window_s: float = 60.0,
        max_keys: int = 512,
    ) -> None:
        self.max_requests = max(1, int(max_requests))
        self.window_s = max(1.0, float(window_s))
        self.max_keys = max(16, int(max_keys))
        self._buckets: OrderedDict[str, deque[float]] = OrderedDict()
        self._lock = threading.Lock()

    def allow(self, key: str, *, now: float | None = None) -> tuple[bool, float]:
        """Return (allowed, retry_after_seconds)."""
        ts = time.monotonic() if now is None else float(now)
        cutoff = ts - self.window_s
        k = (key or "unknown").strip() or "unknown"

        with self._lock:
            bucket = self._buckets.get(k)
            if bucket is None:
                while len(self._buckets) >= self.max_keys:
                    self._buckets.popitem(last=False)
                bucket = deque()
                self._buckets[k] = bucket
            else:
                self._buckets.move_to_end(k)

            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self.max_requests:
                retry_after = max(1.0, (bucket[0] + self.window_s) - ts)
                return False, retry_after

            bucket.append(ts)
            return True, 0.0

    def clear(self) -> None:
        with self._lock:
            self._buckets.clear()


_COOKIE_ALLOWLISTS: dict[str, frozenset[str]] = {
    "netease": frozenset({"MUSIC_U", "__csrf", "NMTID"}),
    "qqmusic": frozenset(
        {
            "uin",
            "p_uin",
            "wxuin",
            "qqmusic_uin",
            "qm_keyst",
            "qqmusic_key",
            "p_skey",
            "skey",
            "login_type",
            "tmeLoginType",
            "wxopenid",
            "euin",
            "psrf_qqopenid",
            "psrf_qqaccess_token",
            "psrf_qqrefresh_token",
            "psrf_musickey_createtime",
        }
    ),
    "bilibili": frozenset(
        {
            "SESSDATA",
            "bili_jct",
            "DedeUserID",
            "DedeUserID__ckMd5",
            "buvid3",
            "buvid4",
            "sid",
        }
    ),
}


def sanitize_personal_cookie(platform: str, raw_cookie: str, *, max_length: int = 4096) -> str:
    """Normalize and prune a pasted/received personal cookie to minimal allowlisted fields.

    Reduces HTTP header overhead and minimizes exposure of unrelated third-party cookies.
    Falls back to cleaned raw string only if SimpleCookie cannot parse any allowlisted keys
    (so non-standard user inputs still produce accurate validation error messages).
    """
    cleaned = str(raw_cookie or "").strip()
    if cleaned.lower().startswith("cookie:"):
        cleaned = cleaned.split(":", 1)[1].strip()
    cleaned = cleaned.replace("\r", "").replace("\n", "").strip()
    if not cleaned:
        return ""

    allow = _COOKIE_ALLOWLISTS.get(platform.lower())
    if not allow:
        return cleaned[:max_length]

    jar = SimpleCookie()
    try:
        jar.load(cleaned)
    except Exception:
        # Fallback lightweight split parser for cookies containing characters SimpleCookie dislikes
        pairs: dict[str, str] = {}
        for segment in cleaned.split(";"):
            part = segment.strip()
            if "=" not in part:
                continue
            k, v = part.split("=", 1)
            k = k.strip()
            v = v.strip()
            if k in allow and v:
                pairs[k] = v
        if pairs:
            return "; ".join(f"{k}={v}" for k, v in pairs.items())[:max_length]
        return cleaned[:max_length]

    kept: dict[str, str] = {}
    for k, morsel in jar.items():
        val = str(morsel.value or "").strip()
        if k in allow and val:
            kept[k] = val

    # Some browsers include values containing commas/quotes that SimpleCookie stops before.
    if not kept:
        for segment in cleaned.split(";"):
            part = segment.strip()
            if "=" not in part:
                continue
            k, v = part.split("=", 1)
            k = k.strip()
            v = v.strip()
            if k in allow and v:
                kept[k] = v

    if not kept:
        return cleaned[:max_length]
    return "; ".join(f"{k}={v}" for k, v in kept.items())[:max_length]

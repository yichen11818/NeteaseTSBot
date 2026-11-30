"""Bilibili WBI request signing.

The web endpoints under ``/x/*/wbi/*`` expect ``wts`` and ``w_rid`` query
parameters. ``w_rid`` is an MD5 over the sorted query string plus a per-session
mixin key derived from the two keys published by ``/x/web-interface/nav``.

See https://github.com/SocialSisterYi/bilibili-API-collect/blob/master/docs/misc/sign/wbi.md
"""

from __future__ import annotations

import hashlib
import threading
import time
import urllib.parse
from dataclasses import dataclass
from typing import Mapping

import httpx

_NAV_URL = "https://api.bilibili.com/x/web-interface/nav"
_WBI_KEY_CACHE_TTL_S = 30.0
# After a failed nav call stop retrying for a while; playback should not hammer
# Bilibili once the exit IP is rate limited (403) or the response is not JSON.
_WBI_FAILURE_TTL_S = 60.0
_REQUEST_TIMEOUT_S = 10.0

# Position table used to shuffle img_key + sub_key into the 32 char mixin key.
_MIXIN_KEY_ENC_TAB = (
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
    27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
    37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
    22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52,
)

# WBI strips these five characters from every value before hashing.
_FORBIDDEN_CHARS = "!'()*"


@dataclass(frozen=True)
class WbiKeys:
    img_key: str
    sub_key: str


_cache_lock = threading.Lock()
_cache: tuple[float, WbiKeys] | None = None
_failure_lock = threading.Lock()
_failure: tuple[float, Exception] | None = None


def _key_from_url(value: object) -> str:
    name = str(value or "").strip().rsplit("/", 1)[-1]
    return name.split(".", 1)[0]


def mixin_key(img_key: str, sub_key: str) -> str:
    raw = f"{img_key}{sub_key}"
    if len(raw) < len(_MIXIN_KEY_ENC_TAB):
        raise ValueError("wbi keys are incomplete")
    return "".join(raw[index] for index in _MIXIN_KEY_ENC_TAB)[:32]


def _sanitize(value: object) -> str:
    return "".join(ch for ch in str(value) if ch not in _FORBIDDEN_CHARS)


def sign_params(
    params: Mapping[str, object],
    keys: WbiKeys,
    *,
    timestamp: int | None = None,
) -> dict[str, object]:
    """Return a copy of ``params`` with ``wts`` and ``w_rid`` added."""
    signed: dict[str, object] = {
        key: _sanitize(value)
        for key, value in params.items()
        if key not in {"w_rid", "wts"}
    }
    signed["wts"] = int(time.time() if timestamp is None else timestamp)
    query = urllib.parse.urlencode(sorted(signed.items()))
    signed["w_rid"] = hashlib.md5(
        f"{query}{mixin_key(keys.img_key, keys.sub_key)}".encode("utf-8")
    ).hexdigest()
    return signed


def remember_wbi_keys(img_url: object, sub_url: object) -> WbiKeys | None:
    """Store keys returned by an existing nav call so the next signature is free."""
    img_key = _key_from_url(img_url)
    sub_key = _key_from_url(sub_url)
    if not img_key or not sub_key:
        return None
    keys = WbiKeys(img_key=img_key, sub_key=sub_key)
    with _cache_lock:
        global _cache
        _cache = (time.time(), keys)
    return keys


def clear_wbi_key_cache() -> None:
    global _cache, _failure
    with _cache_lock:
        _cache = None
    with _failure_lock:
        _failure = None


def _recent_failure() -> Exception | None:
    with _failure_lock:
        if _failure is None:
            return None
        until, exc = _failure
        if until > time.time():
            return exc
    return None


def _record_failure(exc: Exception) -> None:
    global _failure
    with _failure_lock:
        _failure = (time.time() + _WBI_FAILURE_TTL_S, exc)


def get_wbi_keys(
    *,
    headers: Mapping[str, str] | None = None,
    cookies: Mapping[str, str] | None = None,
    force: bool = False,
) -> WbiKeys:
    """Fetch and cache the WBI keys (30s, matching yt-dlp's session cache)."""
    now = time.time()
    with _cache_lock:
        cached = _cache
    if cached is not None and not force and cached[0] + _WBI_KEY_CACHE_TTL_S > now:
        return cached[1]

    if not force:
        recent = _recent_failure()
        if recent is not None:
            raise recent

    try:
        with httpx.Client(
            timeout=_REQUEST_TIMEOUT_S,
            follow_redirects=True,
            headers=dict(headers or {}),
            cookies=dict(cookies or {}),
        ) as client:
            response = client.get(_NAV_URL)
            response.raise_for_status()
            content_type = (response.headers.get("content-type") or "").lower()
            if "json" not in content_type:
                # A 403 risk-control page lands here; raise a readable error
                # instead of a JSON decode failure.
                raise ValueError(
                    f"bilibili nav returned non-json response (HTTP {response.status_code})"
                )
            payload = response.json()
    except Exception as exc:
        _record_failure(exc)
        raise

    if not isinstance(payload, dict):
        error = ValueError("bilibili nav returned invalid payload")
        _record_failure(error)
        raise error
    data = payload.get("data")
    if not isinstance(data, dict):
        error = ValueError("bilibili nav returned invalid data")
        _record_failure(error)
        raise error
    wbi_img = data.get("wbi_img")
    if not isinstance(wbi_img, dict):
        error = ValueError("bilibili nav returned no wbi_img")
        _record_failure(error)
        raise error

    keys = remember_wbi_keys(wbi_img.get("img_url"), wbi_img.get("sub_url"))
    if keys is None:
        error = ValueError("bilibili nav returned incomplete wbi_img")
        _record_failure(error)
        raise error
    return keys

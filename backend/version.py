from __future__ import annotations

import math
import os
from pathlib import Path
import struct
import time
from typing import Any
import wave

import httpx

APP_VERSION = "1.4.3"
GITHUB_RELEASES_API_URL = "https://api.github.com/repos/yichen11818/NeteaseTSBot/releases/latest"
GITHUB_RELEASES_WEB_URL = "https://github.com/yichen11818/NeteaseTSBot/releases"
_VERSION_CACHE_TTL_S = 6 * 3600
_MAX_RELEASE_NOTES_CHARS = 6000

_version_cache: tuple[float, dict[str, Any]] | None = None


def detect_deployment_mode() -> str:
    """Detect the current deployment packaging mode for tailored upgrade hints."""
    mgr_mode = str(os.getenv("TSBOT_MANAGER_MODE") or "").strip().lower()
    if mgr_mode in {"aio", "portable"}:
        return mgr_mode
    if os.getenv("TSBOT_PORTABLE_MODE") or os.getenv("TSBOT_PORT_REMAPS"):
        return "portable"
    if Path("/.dockerenv").is_file() or os.getenv("TSBOT_IN_DOCKER"):
        if Path("/etc/nginx/conf.d/default.conf").is_file() or Path("/app/docker/aio-entrypoint.py").is_file():
            if os.getenv("TSBOT_ENABLE_NCM_API") is not None or Path("/usr/local/bin/voice-service").is_file():
                return "aio"
        return "docker"
    return "source"


def parse_semver_tuple(raw: str) -> tuple[int, int, int] | None:
    cleaned = (raw or "").strip().lstrip("vV")
    if not cleaned:
        return None
    main = cleaned.split("-", 1)[0].split("+", 1)[0]
    parts = main.split(".")
    if len(parts) < 2 or len(parts) > 3:
        return None
    try:
        nums = [int(p) for p in parts]
    except ValueError:
        return None
    while len(nums) < 3:
        nums.append(0)
    return (nums[0], nums[1], nums[2])


def is_newer_version(latest: str, current: str = APP_VERSION) -> bool:
    a = parse_semver_tuple(latest)
    b = parse_semver_tuple(current)
    if a is None or b is None:
        return False
    return a > b


def _summarize_release_notes(raw: str) -> str:
    text = (raw or "").replace("\r\n", "\n").strip()
    if len(text) <= _MAX_RELEASE_NOTES_CHARS:
        return text
    return text[:_MAX_RELEASE_NOTES_CHARS].rstrip() + "\n..."


def _extract_release_assets(raw_assets: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_assets, list):
        return []
    out: list[dict[str, Any]] = []
    for item in raw_assets[:12]:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        url = str(item.get("browser_download_url") or "").strip()
        if not name or not url:
            continue
        try:
            size = int(item.get("size") or 0)
        except (TypeError, ValueError):
            size = 0
        out.append({"name": name, "size": max(0, size), "download_url": url})
    return out


async def check_latest_release(*, force: bool = False, timeout: float = 4.0) -> dict[str, Any]:
    """Query GitHub Releases API with a 6-hour in-memory cache and offline fallback."""
    global _version_cache
    now = time.time()
    mode = detect_deployment_mode()
    if not force and _version_cache is not None and (now - _version_cache[0]) < _VERSION_CACHE_TTL_S:
        cached = dict(_version_cache[1])
        cached["deployment_mode"] = mode
        return cached

    fallback: dict[str, Any] = {
        "current_version": APP_VERSION,
        "latest_version": "",
        "update_available": False,
        "release_url": GITHUB_RELEASES_WEB_URL,
        "release_name": "",
        "release_notes": "",
        "published_at": "",
        "prerelease": False,
        "assets": [],
        "deployment_mode": mode,
        "checked_at": int(now),
        "reachable": False,
    }
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            resp = await client.get(
                GITHUB_RELEASES_API_URL,
                headers={"Accept": "application/vnd.github+json", "User-Agent": f"NeteaseTSBot/{APP_VERSION}"},
            )
            resp.raise_for_status()
            data = resp.json()
            if not isinstance(data, dict):
                return fallback
            tag = str(data.get("tag_name") or "").strip()
            latest_clean = tag.lstrip("vV")
            html_url = str(data.get("html_url") or GITHUB_RELEASES_WEB_URL).strip()
            name = str(data.get("name") or tag).strip()
            result = {
                "current_version": APP_VERSION,
                "latest_version": latest_clean,
                "update_available": is_newer_version(latest_clean, APP_VERSION),
                "release_url": html_url,
                "release_name": name,
                "release_notes": _summarize_release_notes(str(data.get("body") or "")),
                "published_at": str(data.get("published_at") or "").strip(),
                "prerelease": bool(data.get("prerelease", False)),
                "assets": _extract_release_assets(data.get("assets")),
                "deployment_mode": mode,
                "checked_at": int(now),
                "reachable": True,
            }
            _version_cache = (now, result)
            return dict(result)
    except Exception:
        # Cache negative result briefly (5 min) to avoid blocking offline admins repeatedly.
        _version_cache = (now - _VERSION_CACHE_TTL_S + 300, fallback)
        return fallback


def ensure_test_tone_wav(target_path: Path) -> Path:
    """Generate a pleasant 3-second 48kHz stereo chime WAV file (A-major arpeggio) using stdlib only."""
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if target_path.is_file() and target_path.stat().st_size > 4096:
        return target_path

    sample_rate = 48000
    duration_s = 3.0
    total_frames = int(sample_rate * duration_s)

    # Pleasant A-major triad arpeggio: A4 (440 Hz), C#5 (554.37 Hz), E5 (659.25 Hz)
    notes = [
        (0.0, 0.95, 440.0),
        (0.85, 1.85, 554.365),
        (1.75, 2.95, 659.255),
    ]
    pcm = bytearray(total_frames * 4)  # stereo 16-bit signed LE
    for i in range(total_frames):
        t = i / sample_rate
        val = 0.0
        for start, end, freq in notes:
            if start <= t <= end:
                rel = t - start
                span = end - start
                env = min(1.0, rel / 0.04) * min(1.0, (span - rel) / 0.18)
                val += env * (0.28 * math.sin(2.0 * math.pi * freq * t) + 0.08 * math.sin(4.0 * math.pi * freq * t))
        sample = max(-32767, min(32767, int(val * 32767.0)))
        struct.pack_into("<hh", pcm, i * 4, sample, sample)

    tmp = target_path.with_suffix(".wav.tmp")
    with wave.open(str(tmp), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm)
    tmp.replace(target_path)
    return target_path

from __future__ import annotations

import math
from pathlib import Path
import struct
import time
from typing import Any
import wave

import httpx

APP_VERSION = "1.4.2"
GITHUB_RELEASES_API_URL = "https://api.github.com/repos/yichen11818/NeteaseTSBot/releases/latest"
GITHUB_RELEASES_WEB_URL = "https://github.com/yichen11818/NeteaseTSBot/releases"
_VERSION_CACHE_TTL_S = 6 * 3600

_version_cache: tuple[float, dict[str, Any]] | None = None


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


async def check_latest_release(*, force: bool = False, timeout: float = 3.0) -> dict[str, Any]:
    """Query GitHub Releases API with a 6-hour in-memory cache and offline fallback."""
    global _version_cache
    now = time.time()
    if not force and _version_cache is not None and (now - _version_cache[0]) < _VERSION_CACHE_TTL_S:
        return dict(_version_cache[1])

    fallback: dict[str, Any] = {
        "current_version": APP_VERSION,
        "latest_version": "",
        "update_available": False,
        "release_url": GITHUB_RELEASES_WEB_URL,
        "release_name": "",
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
    # Pleasant 3-note ascending chime: A4 (440Hz), C#5 (554.37Hz), E5 (659.25Hz), then warm chord
    notes = (
        (0.0, 0.9, 440.0),
        (0.45, 1.35, 554.37),
        (0.9, 2.85, 659.25),
        (1.2, 2.9, 880.0),
    )

    tmp_path = target_path.with_suffix(".wav.tmp")
    frames = bytearray(total_frames * 4)  # 16-bit stereo = 4 bytes/frame
    pack_into = struct.pack_into
    two_pi = 2.0 * math.pi

    for i in range(total_frames):
        t = i / sample_rate
        val = 0.0
        for start, end, freq in notes:
            if start <= t <= end:
                local_t = t - start
                note_len = end - start
                attack = min(1.0, local_t / 0.03)
                release = min(1.0, (end - t) / min(0.35, note_len * 0.5))
                env = attack * release
                val += 0.16 * env * (
                    math.sin(two_pi * freq * t) + 0.25 * math.sin(two_pi * freq * 2.0 * t)
                )
        # Gentle stereo shimmer
        left = max(-0.9, min(0.9, val * (0.95 + 0.05 * math.sin(two_pi * 1.5 * t))))
        right = max(-0.9, min(0.9, val * (0.95 - 0.05 * math.sin(two_pi * 1.5 * t))))
        pack_into("<hh", frames, i * 4, int(left * 32767), int(right * 32767))

    with wave.open(str(tmp_path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(frames)

    tmp_path.replace(target_path)
    return target_path

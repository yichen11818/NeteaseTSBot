"""Endless Radio / Autoplay Mode controller for NeteaseTSBot.

When enabled (`backend.radio_enabled = True`, default OFF) and the queue becomes empty
after a track finishes naturally, automatically picks a next NetEase track from one of:
- `personal_fm`: NetEase Personal FM (requires NetEase account cookie)
- `similar_song`: Similar songs via `/simi/song` seeded from the last played track
- `playlist`: Specified fallback NetEase playlist ID or URL

Includes anti-repeat windowing, bounded playlist caching, automatic fallbacks between
sources, and consecutive-failure circuit breaking so radio mode never spins forever.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import random
import re
import time
from typing import Any, Protocol


RADIO_MODES: tuple[str, ...] = ("personal_fm", "similar_song", "playlist")
_PLAYLIST_CACHE_TTL_S = 15 * 60.0
_PLAYLIST_URL_ID_RE = re.compile(r"(?:[?&#/]id=|playlist/)(\d+)", re.IGNORECASE)
_DIGITS_ONLY_RE = re.compile(r"^\d{4,}$")


class NeteaseRadioClient(Protocol):
    async def personal_fm(self, cookie: str) -> dict[str, Any]: ...
    async def simi_song(self, song_id: str, cookie: str | None = None) -> dict[str, Any]: ...
    async def playlist_detail(self, playlist_id: str, cookie: str | None = None) -> dict[str, Any]: ...
    async def search(self, keywords: str, limit: int = 20, offset: int = 0, type_: int = 1) -> dict[str, Any]: ...


@dataclass(frozen=True)
class RadioTrack:
    song_id: str
    title: str
    artist: str = ""
    album: str = ""
    duration_ms: int | None = None
    cover_url: str = ""


@dataclass(frozen=True)
class RadioPickResult:
    track: RadioTrack
    source_mode: str
    seed_info: str = ""


def parse_netease_playlist_id(raw: str | None) -> str | None:
    text = str(raw or "").strip()
    if not text:
        return None
    if _DIGITS_ONLY_RE.match(text):
        return text
    match = _PLAYLIST_URL_ID_RE.search(text)
    if match:
        return match.group(1)
    return None


def _coerce_duration_ms(raw: Any) -> int | None:
    try:
        val = int(raw)
        return val if val > 0 else None
    except (TypeError, ValueError):
        return None


def extract_radio_tracks(raw_songs: Any) -> list[RadioTrack]:
    """Normalize track objects from /personal_fm, /simi/song, and /playlist/detail."""
    if not isinstance(raw_songs, list):
        return []
    out: list[RadioTrack] = []
    seen: set[str] = set()
    for item in raw_songs:
        if not isinstance(item, dict):
            continue
        raw_id = item.get("id")
        if raw_id is None:
            continue
        song_id = str(raw_id).strip()
        if not song_id or not song_id.isdigit() or song_id in seen:
            continue
        seen.add(song_id)

        title = str(item.get("name") or "").strip() or song_id
        artists_raw = item.get("artists") or item.get("ar") or []
        artist_names: list[str] = []
        if isinstance(artists_raw, list):
            for ar in artists_raw:
                if isinstance(ar, dict):
                    nm = str(ar.get("name") or "").strip()
                    if nm:
                        artist_names.append(nm)
        artist = " / ".join(artist_names)

        album_obj = item.get("album") or item.get("al") or {}
        album = ""
        cover_url = ""
        if isinstance(album_obj, dict):
            album = str(album_obj.get("name") or "").strip()
            cover_url = str(album_obj.get("picUrl") or album_obj.get("blurPicUrl") or "").strip()
            if cover_url.startswith("http://"):
                cover_url = "https://" + cover_url[len("http://"):]

        duration_ms = _coerce_duration_ms(item.get("duration") or item.get("dt"))
        out.append(
            RadioTrack(
                song_id=song_id,
                title=title,
                artist=artist,
                album=album,
                duration_ms=duration_ms,
                cover_url=cover_url,
            )
        )
    return out


class RadioController:
    def __init__(self, *, rng: random.Random | None = None) -> None:
        self._rng = rng or random.Random()
        self._recent_ids: deque[str] = deque(maxlen=200)
        self._playlist_cache: dict[str, tuple[float, list[RadioTrack]]] = {}
        self.last_track_id: str = ""
        self.last_title: str = ""
        self.last_artist: str = ""
        self.last_picked_mode: str = ""
        self.last_picked_title: str = ""
        self.last_error: str = ""
        self.last_triggered_at: float = 0.0
        self.consecutive_failures: int = 0

    def record_played(self, track_id: str, title: str = "", artist: str = "") -> None:
        tid = str(track_id or "").strip()
        if tid:
            self.last_track_id = tid
        if title:
            self.last_title = str(title).strip()
        if artist:
            self.last_artist = str(artist).strip()
        if tid.startswith("netease:"):
            sid = tid.split(":", 1)[1].strip()
            if sid:
                self._recent_ids.append(sid)

    def mark_picked(self, song_id: str, *, mode: str, title: str) -> None:
        sid = str(song_id or "").strip()
        if sid:
            self._recent_ids.append(sid)
        self.last_picked_mode = mode
        self.last_picked_title = title
        self.last_error = ""
        self.last_triggered_at = time.time()
        self.consecutive_failures = 0

    def mark_failure(self, message: str) -> None:
        self.last_error = str(message or "").strip()
        self.consecutive_failures += 1

    def can_auto_trigger(self, *, now: float | None = None, min_interval_s: float = 3.0) -> bool:
        if self.consecutive_failures >= 3:
            return False
        ts = time.time() if now is None else float(now)
        if self.last_triggered_at > 0 and (ts - self.last_triggered_at) < max(0.0, float(min_interval_s)):
            return False
        return True

    def reset_failures(self) -> None:
        self.consecutive_failures = 0
        self.last_error = ""

    def clear_playlist_cache(self) -> None:
        self._playlist_cache.clear()

    def _recent_set(self, avoid_repeat_count: int, extra_recent: list[str] | None = None) -> set[str]:
        window = max(0, min(200, int(avoid_repeat_count)))
        if window == 0:
            return set()
        combined: list[str] = []
        if extra_recent:
            for raw in extra_recent:
                s = str(raw or "").strip()
                if s.startswith("netease:"):
                    s = s.split(":", 1)[1].strip()
                if s:
                    combined.append(s)
        combined.extend(self._recent_ids)
        return set(combined[-window:])

    async def _fetch_personal_fm(
        self,
        netease: NeteaseRadioClient,
        cookie: str | None,
        recent: set[str],
        limit: int,
    ) -> list[RadioPickResult]:
        if not cookie:
            return []
        try:
            raw = await netease.personal_fm(cookie=cookie)
        except Exception:
            return []
        tracks = extract_radio_tracks(raw.get("data") if isinstance(raw, dict) else [])
        fresh = [t for t in tracks if t.song_id not in recent] or tracks
        return [RadioPickResult(track=t, source_mode="personal_fm") for t in fresh[:limit]]

    async def _resolve_seed_song_id(
        self,
        netease: NeteaseRadioClient,
        *,
        seed_track_id: str,
        seed_title: str,
        seed_artist: str,
    ) -> tuple[str | None, str]:
        tid = str(seed_track_id or "").strip()
        if tid.startswith("netease:"):
            sid = tid.split(":", 1)[1].strip()
            if sid.isdigit():
                return sid, seed_title or sid
        query = f"{seed_title} {seed_artist}".strip()
        if not query:
            return None, ""
        try:
            raw = await netease.search(keywords=query, limit=1)
        except Exception:
            return None, ""
        songs = ((raw.get("result") or {}).get("songs") or []) if isinstance(raw, dict) else []
        extracted = extract_radio_tracks(songs)
        if extracted:
            return extracted[0].song_id, extracted[0].title
        return None, ""

    async def _fetch_similar_songs(
        self,
        netease: NeteaseRadioClient,
        cookie: str | None,
        recent: set[str],
        limit: int,
        *,
        seed_track_id: str,
        seed_title: str,
        seed_artist: str,
    ) -> list[RadioPickResult]:
        seed_id, seed_label = await self._resolve_seed_song_id(
            netease,
            seed_track_id=seed_track_id,
            seed_title=seed_title,
            seed_artist=seed_artist,
        )
        if not seed_id:
            return []
        try:
            raw = await netease.simi_song(seed_id, cookie=cookie)
        except Exception:
            return []
        tracks = extract_radio_tracks(raw.get("songs") if isinstance(raw, dict) else [])
        if not tracks:
            return []
        blocked = set(recent) | {seed_id}
        fresh = [t for t in tracks if t.song_id not in blocked]
        pool = fresh if fresh else [t for t in tracks if t.song_id != seed_id] or tracks
        shuffled = list(pool)
        self._rng.shuffle(shuffled)
        return [
            RadioPickResult(track=t, source_mode="similar_song", seed_info=seed_label)
            for t in shuffled[:limit]
        ]

    async def _fetch_fallback_playlist(
        self,
        netease: NeteaseRadioClient,
        cookie: str | None,
        fallback_playlist: str,
        recent: set[str],
        limit: int,
    ) -> list[RadioPickResult]:
        pid = parse_netease_playlist_id(fallback_playlist)
        if not pid:
            return []
        now = time.monotonic()
        cached = self._playlist_cache.get(pid)
        tracks: list[RadioTrack] | None = None
        if cached and (now - cached[0]) < _PLAYLIST_CACHE_TTL_S and cached[1]:
            tracks = cached[1]
        if tracks is None:
            try:
                raw = await netease.playlist_detail(pid, cookie=cookie)
            except Exception:
                return []
            pl = raw.get("playlist") if isinstance(raw, dict) else None
            raw_tracks = pl.get("tracks") if isinstance(pl, dict) else []
            tracks = extract_radio_tracks(raw_tracks)
            if tracks:
                self._playlist_cache[pid] = (now, tracks)
        if not tracks:
            return []
        fresh = [t for t in tracks if t.song_id not in recent]
        pool = fresh if fresh else list(tracks)
        shuffled = list(pool)
        self._rng.shuffle(shuffled)
        return [
            RadioPickResult(track=t, source_mode="playlist", seed_info=pid)
            for t in shuffled[:limit]
        ]

    async def pick_candidates(
        self,
        *,
        mode: str,
        fallback_playlist: str,
        avoid_repeat_count: int,
        netease: NeteaseRadioClient,
        cookie: str | None,
        seed_track_id: str = "",
        seed_title: str = "",
        seed_artist: str = "",
        extra_recent_track_ids: list[str] | None = None,
        limit: int = 5,
    ) -> list[RadioPickResult]:
        normalized_mode = str(mode or "similar_song").strip().lower()
        if normalized_mode not in RADIO_MODES:
            normalized_mode = "similar_song"

        eff_track_id = seed_track_id or self.last_track_id
        eff_title = seed_title or self.last_title
        eff_artist = seed_artist or self.last_artist
        recent = self._recent_set(avoid_repeat_count, extra_recent_track_ids)

        if normalized_mode == "personal_fm":
            picks = await self._fetch_personal_fm(netease, cookie, recent, limit)
            if picks:
                return picks
            if fallback_playlist:
                return await self._fetch_fallback_playlist(netease, cookie, fallback_playlist, recent, limit)
            return []

        if normalized_mode == "similar_song":
            picks = await self._fetch_similar_songs(
                netease,
                cookie,
                recent,
                limit,
                seed_track_id=eff_track_id,
                seed_title=eff_title,
                seed_artist=eff_artist,
            )
            if picks:
                return picks
            picks = await self._fetch_personal_fm(netease, cookie, recent, limit)
            if picks:
                return picks
            if fallback_playlist:
                return await self._fetch_fallback_playlist(netease, cookie, fallback_playlist, recent, limit)
            return []

        # playlist mode
        picks = await self._fetch_fallback_playlist(netease, cookie, fallback_playlist, recent, limit)
        if picks:
            return picks
        return await self._fetch_personal_fm(netease, cookie, recent, limit)

    def status_payload(self, *, enabled: bool, mode: str, fallback_playlist: str) -> dict[str, Any]:
        return {
            "enabled": bool(enabled),
            "mode": str(mode or "similar_song"),
            "fallback_playlist_configured": bool(parse_netease_playlist_id(fallback_playlist)),
            "last_source": self.last_picked_mode,
            "last_title": self.last_picked_title,
            "last_error": self.last_error,
            "last_triggered_at": int(self.last_triggered_at) if self.last_triggered_at else None,
            "consecutive_failures": self.consecutive_failures,
        }

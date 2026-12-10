from __future__ import annotations

import asyncio
from dataclasses import dataclass
import html
import json
import re
from typing import Any, Awaitable, Callable
from urllib.parse import quote, urlparse

import httpx

from .universal_sources import UniversalSourceError, validate_http_url

SPOTIFY_CANONICAL_HOSTS = frozenset({"open.spotify.com", "play.spotify.com"})
SPOTIFY_SHORT_HOSTS = frozenset({"spotify.link", "spoti.fi"})
VALID_SPOTIFY_TARGETS = ("auto", "ytdlp", "netease", "qqmusic", "kugou")

_SPOTIFY_PATH_RE = re.compile(
    r"^/(?:intl-[a-z]{2}(?:-[a-z]{2})?/)?(?:embed/)?(track|playlist|album)/([0-9A-Za-z]{16,32})/?$",
    re.IGNORECASE,
)
_SPOTIFY_URI_RE = re.compile(
    r"^spotify:(track|playlist|album):([0-9A-Za-z]{16,32})$",
    re.IGNORECASE,
)
_NEXT_DATA_RE = re.compile(
    r'<script[^>]+id=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)
_OG_TITLE_RE = re.compile(
    r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
    re.IGNORECASE,
)
_OG_DESC_RE = re.compile(
    r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\']([^"\']+)["\']',
    re.IGNORECASE,
)
_OG_IMAGE_RE = re.compile(
    r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
    re.IGNORECASE,
)
_HTTP_URL_RE = re.compile(r"https?://[A-Za-z0-9\-._~:/?#@!$&'*+,;=%]+", re.IGNORECASE)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


class SpotifyBridgeError(Exception):
    def __init__(self, message: str, *, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class SpotifyRef:
    kind: str  # "track" | "playlist" | "album"
    item_id: str

    @property
    def canonical_url(self) -> str:
        return f"https://open.spotify.com/{self.kind}/{self.item_id}"

    @property
    def embed_url(self) -> str:
        return f"https://open.spotify.com/embed/{self.kind}/{self.item_id}"


@dataclass(frozen=True)
class SpotifyTrack:
    title: str
    artist: str = ""
    duration_ms: int | None = None
    artwork_url: str = ""
    spotify_id: str = ""

    @property
    def search_query(self) -> str:
        if self.artist:
            return f"{self.title} {self.artist}".strip()
        return self.title.strip()


@dataclass(frozen=True)
class SpotifyCollection:
    kind: str  # "track" | "playlist" | "album"
    item_id: str
    title: str
    tracks: list[SpotifyTrack]
    resolved_url: str = ""


def parse_spotify_ref(raw: str) -> SpotifyRef | None:
    text = (raw or "").strip()
    if not text:
        return None

    uri_match = _SPOTIFY_URI_RE.fullmatch(text)
    if uri_match:
        return SpotifyRef(kind=uri_match.group(1).lower(), item_id=uri_match.group(2))

    candidates = [m.group(0).rstrip(".,;:") for m in _HTTP_URL_RE.finditer(text)]
    for url in candidates:
        parsed = urlparse(url)
        if parsed.scheme.lower() not in {"http", "https"}:
            continue
        if parsed.username is not None or parsed.password is not None:
            continue
        try:
            port = parsed.port
        except ValueError:
            continue
        if port not in (None, 80, 443):
            continue
        host = (parsed.hostname or "").strip().lower().rstrip(".")
        if host not in SPOTIFY_CANONICAL_HOSTS:
            continue
        path_match = _SPOTIFY_PATH_RE.fullmatch(parsed.path or "")
        if path_match:
            return SpotifyRef(kind=path_match.group(1).lower(), item_id=path_match.group(2))
    return None


def _clean_text(raw: Any) -> str:
    text = html.unescape(str(raw or ""))
    # Spotify embed subtitles often use non-breaking spaces around commas.
    return re.sub(r"\s+", " ", text.replace("\u00a0", " ")).strip()


def _extract_cover_url(entity: dict[str, Any]) -> str:
    for path in (
        ("visualIdentity", "image"),
        ("coverArt", "sources"),
    ):
        node: Any = entity
        for key in path:
            node = node.get(key) if isinstance(node, dict) else None
        if isinstance(node, list) and node:
            for item in node:
                if isinstance(item, dict):
                    url = str(item.get("url") or "").strip()
                    if url.startswith(("http://", "https://")):
                        return url
    return ""


def _coerce_duration_ms(raw: Any) -> int | None:
    try:
        val = int(raw)
        return val if val > 0 else None
    except (TypeError, ValueError):
        return None


def parse_spotify_embed_html(page_html: str, ref: SpotifyRef, *, max_tracks: int = 50) -> SpotifyCollection | None:
    """Extract track/playlist/album metadata from Spotify's public embed HTML."""
    cap = max(1, min(int(max_tracks or 50), 100))
    match = _NEXT_DATA_RE.search(page_html or "")
    if match:
        try:
            payload = json.loads(match.group(1))
        except (ValueError, json.JSONDecodeError):
            payload = None
        if isinstance(payload, dict):
            entity = (
                ((payload.get("props") or {}).get("pageProps") or {})
                .get("state", {})
                .get("data", {})
                .get("entity")
            )
            if isinstance(entity, dict):
                collection_title = _clean_text(entity.get("name") or entity.get("title") or "")
                cover_url = _extract_cover_url(entity)

                if ref.kind == "track":
                    artists_raw = entity.get("artists") or []
                    artists = [
                        _clean_text(a.get("name"))
                        for a in artists_raw
                        if isinstance(a, dict) and _clean_text(a.get("name"))
                    ]
                    artist_str = ", ".join(artists) or _clean_text(entity.get("subtitle") or "")
                    title = collection_title or _clean_text(entity.get("title") or "")
                    if title:
                        track = SpotifyTrack(
                            title=title,
                            artist=artist_str,
                            duration_ms=_coerce_duration_ms(entity.get("duration")),
                            artwork_url=cover_url,
                            spotify_id=ref.item_id,
                        )
                        return SpotifyCollection(
                            kind="track",
                            item_id=ref.item_id,
                            title=title,
                            tracks=[track],
                            resolved_url=ref.canonical_url,
                        )
                else:
                    track_list = entity.get("trackList")
                    if not isinstance(track_list, list):
                        track_list = ((entity.get("tracks") or {}).get("items")) if isinstance(entity.get("tracks"), dict) else []
                    tracks: list[SpotifyTrack] = []
                    for entry in (track_list or []):
                        if len(tracks) >= cap:
                            break
                        if not isinstance(entry, dict):
                            continue
                        # Handle both embed trackList items and nested track objects.
                        node = entry.get("track") if isinstance(entry.get("track"), dict) else entry
                        title = _clean_text(node.get("title") or node.get("name") or "")
                        if not title:
                            continue
                        artist_str = _clean_text(node.get("subtitle") or "")
                        if not artist_str and isinstance(node.get("artists"), list):
                            artist_str = ", ".join(
                                _clean_text(a.get("name"))
                                for a in node["artists"]
                                if isinstance(a, dict) and _clean_text(a.get("name"))
                            )
                        uri = str(node.get("uri") or "")
                        tid = uri.rsplit(":", 1)[-1] if ":" in uri else str(node.get("uid") or "")
                        tracks.append(
                            SpotifyTrack(
                                title=title,
                                artist=artist_str,
                                duration_ms=_coerce_duration_ms(node.get("duration") or node.get("duration_ms")),
                                artwork_url=cover_url,
                                spotify_id=tid,
                            )
                        )
                    if tracks:
                        return SpotifyCollection(
                            kind=ref.kind,
                            item_id=ref.item_id,
                            title=collection_title or ref.item_id,
                            tracks=tracks,
                            resolved_url=ref.canonical_url,
                        )

    # Lightweight OpenGraph fallback for single tracks if __NEXT_DATA__ schema changes.
    if ref.kind == "track":
        og_title_m = _OG_TITLE_RE.search(page_html or "")
        if og_title_m:
            title = _clean_text(og_title_m.group(1))
            artist = ""
            og_desc_m = _OG_DESC_RE.search(page_html or "")
            if og_desc_m:
                desc = _clean_text(og_desc_m.group(1))
                # Typical format: "Artist · Song · 2023" or "Listen to X on Spotify. Artist · Song · ..."
                if "·" in desc:
                    artist = desc.split("·", 1)[0].strip()
                    if artist.lower().startswith("listen to "):
                        artist = ""
            og_img_m = _OG_IMAGE_RE.search(page_html or "")
            cover = _clean_text(og_img_m.group(1)) if og_img_m else ""
            if title:
                return SpotifyCollection(
                    kind="track",
                    item_id=ref.item_id,
                    title=title,
                    tracks=[SpotifyTrack(title=title, artist=artist, artwork_url=cover, spotify_id=ref.item_id)],
                    resolved_url=ref.canonical_url,
                )
    return None


TextFetcher = Callable[[str], Awaitable[tuple[int, str]]]


async def _default_text_fetch(url: str) -> tuple[int, str]:
    await asyncio.to_thread(validate_http_url, url, allow_private=False, resolve_dns=True)
    async with httpx.AsyncClient(timeout=10.0, follow_redirects=False, trust_env=False) as client:
        resp = await client.get(url, headers=_HEADERS)
        return resp.status_code, resp.text


async def fetch_spotify_metadata(
    ref: SpotifyRef,
    *,
    max_tracks: int = 50,
    fetcher: TextFetcher | None = None,
) -> SpotifyCollection:
    """Fetch public Spotify track/playlist/album metadata without any API credentials."""
    fetch = fetcher or _default_text_fetch
    try:
        status, body = await fetch(ref.embed_url)
    except UniversalSourceError as exc:
        raise SpotifyBridgeError(str(exc), status_code=exc.status_code) from exc
    except Exception as exc:
        raise SpotifyBridgeError(f"无法连接 Spotify 获取曲目信息: {type(exc).__name__}", status_code=502) from exc

    if 200 <= status < 300 and body:
        parsed = parse_spotify_embed_html(body, ref, max_tracks=max_tracks)
        if parsed is not None:
            return parsed

    # Fallback to Spotify's public oEmbed endpoint for single tracks.
    if ref.kind == "track":
        oembed_url = f"https://open.spotify.com/oembed?url={quote(ref.canonical_url, safe='')}"
        try:
            o_status, o_body = await fetch(oembed_url)
            if 200 <= o_status < 300 and o_body:
                data = json.loads(o_body)
                if isinstance(data, dict):
                    title = _clean_text(data.get("title") or "")
                    thumb = _clean_text(data.get("thumbnail_url") or "")
                    if title:
                        return SpotifyCollection(
                            kind="track",
                            item_id=ref.item_id,
                            title=title,
                            tracks=[SpotifyTrack(title=title, artwork_url=thumb, spotify_id=ref.item_id)],
                            resolved_url=ref.canonical_url,
                        )
        except Exception:
            pass

    raise SpotifyBridgeError("未能从 Spotify 链接提取曲目信息（链接可能无效或为私密歌单）", status_code=404)

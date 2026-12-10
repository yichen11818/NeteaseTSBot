from __future__ import annotations

import asyncio
from dataclasses import dataclass
import re
from typing import Awaitable, Callable
from urllib.parse import parse_qs, urljoin, urlparse

import httpx

from .spotify_bridge import parse_spotify_ref
from .universal_sources import UniversalSourceError, validate_http_url

_URL_BBCODE_RE = re.compile(r"\[/?url(?:=[^\]]*)?\]", re.IGNORECASE)
_DISCORD_ANGLE_URL_RE = re.compile(r"<(https?://[^>\s]+)>", re.IGNORECASE)
_HTTP_URL_TOKEN_RE = re.compile(r"https?://[A-Za-z0-9\-._~:/?#@!$&'*+,;=%]+", re.IGNORECASE)
_ID_PREFIX_RE = re.compile(r"^id(:\s*|\s+)(\S+)$", re.IGNORECASE)
_SONG_ID_TOKEN_RE = re.compile(r"^(?:\d+|BV[0-9A-Za-z]{8,12}|[0-9A-Za-z_-]{11,}|[0-9a-fA-F]{32}(?:\|\d+\|\d+)?)$", re.IGNORECASE)
_SELECTION_RE = re.compile(r"^#\s*(\d+)$")
_BV_RE = re.compile(r"BV[0-9A-Za-z]{8,12}")
_NETEASE_COLLECTION_RE = re.compile(r"(?:playlist|album|artist|toplist|djradio)", re.IGNORECASE)
_NETEASE_SONG_ID_RE = re.compile(r"(?:[?&#/]id=(\d+)|/song/(\d+))", re.IGNORECASE)
_NETEASE_PLAYLIST_ID_RE = re.compile(r"(?:[?&#/]id=(\d+)|/playlist/(\d+))", re.IGNORECASE)
_QQ_SONG_MID_RE = re.compile(r"(?:songDetail/([0-9A-Za-z]+)|[?&]songmid=([0-9A-Za-z]+))", re.IGNORECASE)
_QQ_PLAYLIST_ID_RE = re.compile(r"(?:/playlist/(\d+)|[?&](?:id|disstid)=(\d+))", re.IGNORECASE)
_YT_PLAYLIST_RE = re.compile(r"[?&]list=([\w-]+)")
_YT_VIDEO_ID_RE = re.compile(r"^[0-9A-Za-z_-]{11}$")
_YOUTUBE_HOSTS = frozenset({
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
})
_KUGOU_HASH_RE = re.compile(r"(?:[?&]hash=|/song/#hash=)([0-9a-fA-F]{32})", re.IGNORECASE)

_ALLOWED_SHORT_HOSTS = frozenset({
    "163cn.tv",
    "163cn.link",
    "b23.tv",
    "c.y.qq.com",
    "c6.y.qq.com",
    "i.y.qq.com",
    "spotify.link",
    "spoti.fi",
})
_ALLOWED_KUGOU_SHORT_HOST_RE = re.compile(r"^t\d*\.kugou\.com$", re.IGNORECASE)

_SHORT_LINK_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^https?://163cn\.(?:tv|link)/[0-9A-Za-z_-]+(?:[?#].*)?$", re.IGNORECASE),
    re.compile(r"^https?://(?:c|c6|i)\.y\.qq\.com/base/fcgi-bin/u\?__=[0-9A-Za-z_-]+(?:&.*)?$", re.IGNORECASE),
    re.compile(r"^https?://b23\.tv/[0-9A-Za-z_-]+(?:[?#].*)?$", re.IGNORECASE),
    re.compile(r"^https?://t\d*\.kugou\.com/[0-9A-Za-z_-]+(?:[?#].*)?$", re.IGNORECASE),
    re.compile(r"^https?://(?:spotify\.link|spoti\.fi)/[0-9A-Za-z_-]+(?:[?#].*)?$", re.IGNORECASE),
)


@dataclass(frozen=True)
class SongRef:
    song_id: str
    platform: str | None  # "netease" | "qqmusic" | "bilibili" | "kugou" | "youtube" | None
    page: int | None = None


@dataclass(frozen=True)
class PlaylistRef:
    playlist_id: str
    platform: str  # "netease" | "qqmusic" | "youtube"


@dataclass(frozen=True)
class ResolvedShare:
    kind: str  # "song" | "playlist"
    platform: str | None
    item_id: str
    resolved_url: str = ""
    page: int | None = None


def strip_url_wrappers(text: str) -> str:
    cleaned = _URL_BBCODE_RE.sub(" ", text or "")
    cleaned = _DISCORD_ANGLE_URL_RE.sub(r"\1", cleaned)
    return cleaned.strip()


def split_chat_chunks(text: str, max_bytes: int = 900) -> list[str]:
    """Split chat text into UTF-8 byte-safe chunks (under TS ~1024-byte cap)."""
    if not text:
        return []
    limit = max(32, int(max_bytes))
    chunks: list[str] = []
    current = ""

    def flush() -> None:
        nonlocal current
        if current:
            chunks.append(current)
            current = ""

    for raw_line in text.split("\n"):
        if len(raw_line.encode("utf-8")) > limit:
            pieces = _hard_split_by_utf8_bytes(raw_line, limit)
        else:
            pieces = [raw_line]
        for piece in pieces:
            candidate = piece if not current else f"{current}\n{piece}"
            if len(candidate.encode("utf-8")) <= limit:
                current = candidate
            else:
                flush()
                current = piece
    flush()
    return chunks


def _hard_split_by_utf8_bytes(line: str, max_bytes: int) -> list[str]:
    pieces: list[str] = []
    buf: list[str] = []
    size = 0
    for ch in line:
        ch_size = len(ch.encode("utf-8"))
        if size + ch_size > max_bytes and buf:
            pieces.append("".join(buf))
            buf = []
            size = 0
        buf.append(ch)
        size += ch_size
    if buf:
        pieces.append("".join(buf))
    return pieces


def parse_selection_index(raw: str) -> int | None:
    match = _SELECTION_RE.match((raw or "").strip())
    if not match:
        return None
    n = int(match.group(1))
    return n if n > 0 else None


def _extract_http_urls(text: str) -> list[str]:
    urls: list[str] = []
    for match in _HTTP_URL_TOKEN_RE.finditer(text or ""):
        token = match.group(0).rstrip(".,;:")
        if token:
            urls.append(token)
    return urls


def _is_allowed_short_link_url(url: str) -> bool:
    text = (url or "").strip()
    if not text or any(ch.isspace() or ord(ch) < 32 for ch in text):
        return False
    parsed = urlparse(text)
    if parsed.scheme.lower() not in {"http", "https"}:
        return False
    if parsed.username is not None or parsed.password is not None:
        return False
    try:
        port = parsed.port
    except ValueError:
        return False
    if port not in (None, 80, 443):
        return False
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        return False
    return host in _ALLOWED_SHORT_HOSTS or bool(_ALLOWED_KUGOU_SHORT_HOST_RE.fullmatch(host))


def _parse_youtube_video_id(url: str) -> str | None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if host in {"youtu.be", "www.youtu.be"}:
        seg = (parsed.path or "").strip("/").split("/", 1)[0]
        if _YT_VIDEO_ID_RE.fullmatch(seg):
            return seg
        return None
    if host in {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}:
        qs = parse_qs(parsed.query)
        v_vals = qs.get("v") or []
        if v_vals and _YT_VIDEO_ID_RE.fullmatch(v_vals[0].strip()):
            return v_vals[0].strip()
        parts = [p for p in (parsed.path or "").split("/") if p]
        if len(parts) >= 2 and parts[0].lower() in {"shorts", "embed", "live"}:
            if _YT_VIDEO_ID_RE.fullmatch(parts[1]):
                return parts[1]
    return None


def _extract_platform_url(text: str, platform: str | None) -> str:
    urls = _extract_http_urls(text)
    if not urls:
        return ""
    if platform == "youtube":
        for u in urls:
            host = (urlparse(u).hostname or "").strip().lower().rstrip(".")
            if host in _YOUTUBE_HOSTS:
                return u
    elif platform == "netease":
        for u in urls:
            host = (urlparse(u).hostname or "").strip().lower().rstrip(".")
            if host == "music.163.com" or host.endswith(".music.163.com"):
                return u
    elif platform == "qqmusic":
        for u in urls:
            host = (urlparse(u).hostname or "").strip().lower().rstrip(".")
            if host == "y.qq.com" or host.endswith(".y.qq.com"):
                return u
    elif platform == "bilibili":
        for u in urls:
            host = (urlparse(u).hostname or "").strip().lower().rstrip(".")
            if host in {"bilibili.com", "www.bilibili.com", "m.bilibili.com", "b23.tv"} or host.endswith(".bilibili.com"):
                return u
    elif platform == "kugou":
        for u in urls:
            host = (urlparse(u).hostname or "").strip().lower().rstrip(".")
            if host == "kugou.com" or host.endswith(".kugou.com"):
                return u
    elif platform == "spotify":
        for u in urls:
            host = (urlparse(u).hostname or "").strip().lower().rstrip(".")
            if host in {"open.spotify.com", "play.spotify.com"}:
                return u
    return urls[0]


def parse_song_ref(raw: str) -> SongRef | None:
    q = strip_url_wrappers(raw)
    if not q:
        return None

    id_match = _ID_PREFIX_RE.match(q)
    if id_match:
        sep, token = id_match.group(1), id_match.group(2).rstrip(".,;)]")
        if sep.startswith(":") or _SONG_ID_TOKEN_RE.match(token):
            return SongRef(song_id=token, platform=None)

    bv = _BV_RE.search(q)
    if bv and (re.fullmatch(r"BV[0-9A-Za-z]{8,12}", q) or re.search(r"bilibili\.com|b23\.tv", q, re.IGNORECASE)):
        page: int | None = None
        suffix = q[bv.end():]
        qs_match = re.match(r"^/?\?([^#\s\[\]]*)", suffix)
        if qs_match:
            p_vals = parse_qs(qs_match.group(1)).get("p") or []
            if p_vals and p_vals[0].isdigit():
                page = max(1, int(p_vals[0]))
        return SongRef(song_id=bv.group(0), platform="bilibili", page=page)

    if re.search(r"music\.163\.com", q, re.IGNORECASE) and not _NETEASE_COLLECTION_RE.search(q):
        m = _NETEASE_SONG_ID_RE.search(q)
        if m:
            return SongRef(song_id=m.group(1) or m.group(2), platform="netease")

    if re.search(r"y\.qq\.com", q, re.IGNORECASE):
        m = _QQ_SONG_MID_RE.search(q)
        if m:
            return SongRef(song_id=m.group(1) or m.group(2), platform="qqmusic")

    if re.search(r"kugou\.com", q, re.IGNORECASE):
        m = _KUGOU_HASH_RE.search(q)
        if m:
            return SongRef(song_id=m.group(1).lower(), platform="kugou")

    for u in _extract_http_urls(q):
        yt_vid = _parse_youtube_video_id(u)
        if yt_vid:
            return SongRef(song_id=yt_vid, platform="youtube")

    sp = parse_spotify_ref(q)
    if sp and sp.kind == "track":
        return SongRef(song_id=sp.item_id, platform="spotify")

    return None


def parse_playlist_ref(raw: str) -> PlaylistRef | None:
    q = strip_url_wrappers(raw)
    if not q:
        return None

    if re.search(r"music\.163\.com", q, re.IGNORECASE) and re.search(r"playlist", q, re.IGNORECASE):
        m = _NETEASE_PLAYLIST_ID_RE.search(q)
        if m:
            return PlaylistRef(playlist_id=m.group(1) or m.group(2), platform="netease")

    if re.search(r"y\.qq\.com", q, re.IGNORECASE) and re.search(r"playlist|disstid|taoge", q, re.IGNORECASE):
        m = _QQ_PLAYLIST_ID_RE.search(q)
        if m:
            return PlaylistRef(playlist_id=m.group(1) or m.group(2), platform="qqmusic")

    for u in _extract_http_urls(q):
        host = (urlparse(u).hostname or "").strip().lower().rstrip(".")
        if host in _YOUTUBE_HOSTS:
            m = _YT_PLAYLIST_RE.search(u)
            if m:
                return PlaylistRef(playlist_id=m.group(1), platform="youtube")

    sp = parse_spotify_ref(q)
    if sp and sp.kind in {"playlist", "album"}:
        return PlaylistRef(playlist_id=f"{sp.kind}:{sp.item_id}", platform="spotify")

    return None


def find_share_short_link(raw: str) -> str | None:
    q = strip_url_wrappers(raw)
    for token in _extract_http_urls(q):
        if not _is_allowed_short_link_url(token):
            continue
        for pattern in _SHORT_LINK_PATTERNS:
            if pattern.fullmatch(token):
                return token
    return None


RedirectFetcher = Callable[[str], Awaitable[tuple[int, str | None]]]


async def _default_redirect_fetch(url: str) -> tuple[int, str | None]:
    async with httpx.AsyncClient(timeout=5.0, follow_redirects=False, trust_env=False) as client:
        res = await client.get(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
                )
            },
        )
        return res.status_code, res.headers.get("location")


async def resolve_share_short_link(
    url: str,
    *,
    fetcher: RedirectFetcher | None = None,
    max_hops: int = 2,
) -> str | None:
    """Resolve whitelisted share short links via limited redirect hops (SSRF-safe)."""
    current = strip_url_wrappers(url)
    if not _is_allowed_short_link_url(current):
        return None
    fetch = fetcher or _default_redirect_fetch
    resolved: str | None = None
    for _ in range(max(1, max_hops)):
        if not _is_allowed_short_link_url(current):
            break
        try:
            await asyncio.to_thread(validate_http_url, current, allow_private=False, resolve_dns=True)
        except UniversalSourceError:
            return None
        try:
            status, location = await fetch(current)
        except Exception:
            break
        if status < 300 or status >= 400 or not location:
            break
        target = urljoin(current, location.strip())
        try:
            target = await asyncio.to_thread(validate_http_url, target, allow_private=False, resolve_dns=True)
        except UniversalSourceError:
            return None
        resolved = target
        current = target
        if not _is_allowed_short_link_url(target):
            break
    return resolved


async def resolve_share_text(
    raw: str,
    *,
    fetcher: RedirectFetcher | None = None,
) -> ResolvedShare | None:
    """Resolve app share copy, short links, or direct platform links into song/playlist refs."""
    text = strip_url_wrappers(raw)
    if not text:
        return None

    candidate = text
    resolved_url = ""
    short_link = find_share_short_link(text)
    if short_link:
        expanded = await resolve_share_short_link(short_link, fetcher=fetcher)
        if expanded:
            candidate = expanded
            resolved_url = expanded

    playlist = parse_playlist_ref(candidate)
    if playlist:
        clean_url = resolved_url or _extract_platform_url(candidate, playlist.platform)
        if not clean_url and playlist.platform == "spotify" and ":" in playlist.playlist_id:
            sp_kind, sp_id = playlist.playlist_id.split(":", 1)
            clean_url = f"https://open.spotify.com/{sp_kind}/{sp_id}"
        return ResolvedShare(
            kind="playlist",
            platform=playlist.platform,
            item_id=playlist.playlist_id,
            resolved_url=clean_url,
        )

    song = parse_song_ref(candidate)
    if song:
        clean_url = resolved_url or _extract_platform_url(candidate, song.platform)
        if not clean_url and song.platform == "youtube":
            clean_url = f"https://www.youtube.com/watch?v={song.song_id}"
        elif not clean_url and song.platform == "spotify":
            clean_url = f"https://open.spotify.com/track/{song.song_id}"
        return ResolvedShare(
            kind="song",
            platform=song.platform,
            item_id=song.song_id,
            resolved_url=clean_url,
            page=song.page,
        )

    return None

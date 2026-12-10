from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Awaitable, Callable
from urllib.parse import parse_qs, urljoin, urlparse

import httpx

_URL_BBCODE_RE = re.compile(r"\[/?url(?:=[^\]]*)?\]", re.IGNORECASE)
_DISCORD_ANGLE_URL_RE = re.compile(r"<(https?://[^>\s]+)>", re.IGNORECASE)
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
_KUGOU_HASH_RE = re.compile(r"(?:[?&]hash=|/song/#hash=)([0-9a-fA-F]{32})", re.IGNORECASE)

_SHORT_LINK_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"https?://163cn\.(?:tv|link)/[0-9A-Za-z_-]+", re.IGNORECASE),
    re.compile(r"https?://c\d*\.y\.qq\.com/base/fcgi-bin/u\?__=[0-9A-Za-z_-]+", re.IGNORECASE),
    re.compile(r"https?://b23\.tv/[0-9A-Za-z_-]+", re.IGNORECASE),
    re.compile(r"https?://t\d*\.kugou\.com/[0-9A-Za-z_-]+", re.IGNORECASE),
)


@dataclass(frozen=True)
class SongRef:
    song_id: str
    platform: str | None  # "netease" | "qqmusic" | "bilibili" | "kugou" | None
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

    if re.search(r"youtube\.com|youtu\.be", q, re.IGNORECASE):
        m = _YT_PLAYLIST_RE.search(q)
        if m:
            return PlaylistRef(playlist_id=m.group(1), platform="youtube")

    return None


def find_share_short_link(raw: str) -> str | None:
    q = strip_url_wrappers(raw)
    for pattern in _SHORT_LINK_PATTERNS:
        m = pattern.search(q)
        if m:
            return m.group(0)
    return None


RedirectFetcher = Callable[[str], Awaitable[tuple[int, str | None]]]


async def _default_redirect_fetch(url: str) -> tuple[int, str | None]:
    async with httpx.AsyncClient(timeout=5.0, follow_redirects=False) as client:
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
    if not find_share_short_link(url):
        return None
    fetch = fetcher or _default_redirect_fetch
    current = url
    resolved: str | None = None
    for _ in range(max(1, max_hops)):
        try:
            status, location = await fetch(current)
        except Exception:
            break
        if status < 300 or status >= 400 or not location:
            break
        target = urljoin(current, location)
        parsed = urlparse(target)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
            break
        resolved = target
        current = target
        if not find_share_short_link(target):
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
        return ResolvedShare(
            kind="playlist",
            platform=playlist.platform,
            item_id=playlist.playlist_id,
            resolved_url=resolved_url or candidate,
        )

    song = parse_song_ref(candidate)
    if song:
        return ResolvedShare(
            kind="song",
            platform=song.platform,
            item_id=song.song_id,
            resolved_url=resolved_url or candidate,
            page=song.page,
        )

    return None

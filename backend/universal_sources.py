from __future__ import annotations

from dataclasses import dataclass
import hashlib
import ipaddress
import os
from pathlib import Path
import re
import socket
import subprocess
from typing import Any
from urllib.parse import unquote, urlparse

from .bilibili_cache import prune_audio_cache


LOCAL_AUDIO_EXTENSIONS: frozenset[str] = frozenset({
    ".mp3",
    ".flac",
    ".wav",
    ".ogg",
    ".opus",
    ".m4a",
    ".aac",
    ".wma",
    ".webm",
    ".alac",
    ".mka",
})

_SIDECAR_LRC_MAX_BYTES = 512 * 1024
_TRACK_NUM_PREFIX_RE = re.compile(r"^\s*\d{1,3}\s*[-._、)\]]\s+")
_TS_URL_BBCODE_RE = re.compile(r"^\s*\[url(?:=[^\]]+)?\](.*?)\[/url\]\s*$", re.IGNORECASE)
_YTDLP_CACHE_PREFIX = "ytdlp-ref|"
_BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa")
_CACHE_PART_SUFFIXES = (".part", ".ytdl", ".temp", ".tmp")


class UniversalSourceError(ValueError):
    """Domain validation or resolution error for universal audio sources."""

    def __init__(self, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def strip_chat_url(raw: str) -> str:
    """Strip TeamSpeak [URL]...[/URL] or Discord <https://...> wrappers."""
    text = (raw or "").strip()
    if not text:
        return ""
    match = _TS_URL_BBCODE_RE.match(text)
    if match:
        text = match.group(1).strip()
    if len(text) >= 2 and text.startswith("<") and text.endswith(">"):
        text = text[1:-1].strip()
    return text


def is_http_url(raw: str) -> bool:
    text = strip_chat_url(raw)
    parsed = urlparse(text)
    return parsed.scheme.lower() in {"http", "https"} and bool(parsed.netloc)


def _is_disallowed_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip_obj, ipaddress.IPv6Address) and ip_obj.ipv4_mapped is not None:
        ip_obj = ip_obj.ipv4_mapped
    return bool(
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_http_url(
    raw_url: str,
    *,
    allow_private: bool = False,
    resolve_dns: bool = True,
) -> str:
    """Validate an http(s) URL and guard against SSRF to private/loopback hosts."""
    url = strip_chat_url(raw_url)
    if not url:
        raise UniversalSourceError("URL cannot be empty")
    if any(ch.isspace() or ord(ch) < 32 for ch in url):
        raise UniversalSourceError("URL contains invalid whitespace or control characters")
    if len(url) > 4096:
        raise UniversalSourceError("URL is too long")

    try:
        parsed = urlparse(url)
    except ValueError as exc:
        raise UniversalSourceError("无效的 URL 格式") from exc
    scheme = parsed.scheme.lower()
    if scheme not in {"http", "https"}:
        raise UniversalSourceError("Only http:// and https:// URLs are supported")
    hostname = (parsed.hostname or "").strip().lower().rstrip(".")
    if not hostname:
        raise UniversalSourceError("URL is missing a valid hostname")
    try:
        port = parsed.port
    except (OSError, ValueError) as exc:
        raise UniversalSourceError("无效的 URL 端口") from exc

    if not allow_private:
        if hostname == "localhost" or hostname.endswith(_BLOCKED_HOST_SUFFIXES):
            raise UniversalSourceError("Private or localhost URLs are blocked by policy", status_code=403)
        try:
            ip_literal = ipaddress.ip_address(hostname)
        except ValueError:
            ip_literal = None
        if ip_literal is not None:
            if _is_disallowed_ip(ip_literal):
                raise UniversalSourceError("Private, loopback, or link-local IP URLs are blocked", status_code=403)
        elif resolve_dns:
            try:
                infos = socket.getaddrinfo(hostname, port or (443 if scheme == "https" else 80), type=socket.SOCK_STREAM)
            except OSError:
                infos = []
            for info in infos:
                addr = info[4][0]
                try:
                    resolved_ip = ipaddress.ip_address(addr)
                except ValueError:
                    continue
                if _is_disallowed_ip(resolved_ip):
                    raise UniversalSourceError(
                        f"Host '{hostname}' resolves to a private or loopback address and is blocked",
                        status_code=403,
                    )
    return url


def _short_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def make_url_track_id(url: str) -> str:
    return f"url:{_short_hash(url)}"


def make_local_track_id(rel_posix: str) -> str:
    return f"local:{_short_hash(rel_posix)}"


def make_ytdlp_track_id(canonical_url: str) -> str:
    return f"ytdlp:{_short_hash(canonical_url)}"


def encode_ytdlp_source(webpage_url: str, cached_path: str = "") -> str:
    clean_url = (webpage_url or "").strip()
    clean_cache = (cached_path or "").strip()
    if not clean_cache:
        return clean_url
    return f"{_YTDLP_CACHE_PREFIX}{clean_url}|{clean_cache}"


def split_ytdlp_source(raw_source: str) -> tuple[str, str]:
    text = (raw_source or "").strip()
    if text.startswith(_YTDLP_CACHE_PREFIX):
        rest = text[len(_YTDLP_CACHE_PREFIX):]
        webpage_url, _, cached_path = rest.partition("|")
        return webpage_url.strip(), cached_path.strip()
    return text, ""


def infer_title_from_url(url: str) -> str:
    parsed = urlparse(url)
    path = unquote(parsed.path or "").strip("/")
    if path:
        segment = path.rsplit("/", 1)[-1].strip()
        if segment:
            stem = Path(segment).stem.strip()
            if stem and stem.lower() not in {"stream", "play", "live", "listen", "index", "playlist", "audio"}:
                return stem[:180]
            return f"{parsed.hostname or 'Stream'} / {segment}"[:180]
    return (parsed.hostname or "Direct Stream")[:180]


def build_direct_url_track(
    raw_url: str,
    *,
    title: str = "",
    artist: str = "",
    album: str = "",
    cover_url: str = "",
    allow_private: bool = False,
    resolve_dns: bool = True,
) -> dict[str, Any]:
    url = validate_http_url(raw_url, allow_private=allow_private, resolve_dns=resolve_dns)
    parsed = urlparse(url)
    resolved_title = (title or "").strip()[:255] or infer_title_from_url(url)
    resolved_artist = (artist or "").strip()[:255] or (parsed.hostname or "Direct URL")
    resolved_album = (album or "").strip()[:255] or "Direct Stream"
    return {
        "track_id": make_url_track_id(url),
        "source": "url",
        "title": resolved_title,
        "artist": resolved_artist,
        "album": resolved_album,
        "duration_ms": None,
        "cover_url": (cover_url or "").strip(),
        "source_url": url,
        "webpage_url": url,
    }


def resolve_local_root(configured_dir: str, repo_root: Path) -> Path:
    raw = (configured_dir or "./music").strip() or "./music"
    candidate = Path(raw)
    if not candidate.is_absolute():
        candidate = repo_root / candidate
    return candidate.resolve(strict=False)


def _has_hidden_segment(rel_parts: tuple[str, ...]) -> bool:
    return any(part.startswith(".") for part in rel_parts if part)


def resolve_safe_local_path(root: Path, rel_path: str) -> tuple[Path, str]:
    """Resolve a user-supplied relative path strictly inside the local audio root."""
    root_resolved = root.resolve(strict=False)
    normalized = (rel_path or "").replace("\\", "/").strip()
    if not normalized:
        return root_resolved, ""
    if normalized.startswith("/") or ":" in normalized.split("/", 1)[0]:
        raise UniversalSourceError("Absolute paths are not allowed", status_code=403)
    cleaned = normalized.strip("/")
    if not cleaned:
        return root_resolved, ""
    parts = tuple(p for p in cleaned.split("/") if p)
    if any(p in {".", ".."} for p in parts):
        raise UniversalSourceError("Path traversal is not allowed", status_code=403)
    if _has_hidden_segment(parts):
        raise UniversalSourceError("Hidden files and directories are not accessible", status_code=403)

    joined = root_resolved.joinpath(*parts)
    try:
        resolved = joined.resolve(strict=True)
    except FileNotFoundError as exc:
        raise UniversalSourceError("Local path not found", status_code=404) from exc
    except OSError as exc:
        raise UniversalSourceError(f"Cannot access local path: {exc}", status_code=400) from exc

    try:
        rel_actual = resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise UniversalSourceError("Path escapes configured local music directory", status_code=403) from exc

    if _has_hidden_segment(rel_actual.parts):
        raise UniversalSourceError("Hidden files and directories are not accessible", status_code=403)
    return resolved, rel_actual.as_posix()


def parse_audio_filename(path: Path, root: Path) -> tuple[str, str, str]:
    """Infer (title, artist, album) from a local audio file path."""
    stem = _TRACK_NUM_PREFIX_RE.sub("", path.stem).strip() or path.stem
    artist = ""
    title = stem
    if " - " in stem:
        left, right = stem.split(" - ", 1)
        if left.strip() and right.strip():
            artist = left.strip()
            title = right.strip()
    album = "Local"
    try:
        rel = path.resolve(strict=False).relative_to(root.resolve(strict=False))
        if len(rel.parts) >= 2:
            album = rel.parts[-2]
    except ValueError:
        pass
    return title[:255], artist[:255], album[:255]


def read_local_duration_ms(path: Path) -> int | None:
    """Optionally probe duration in ms with ffprobe when available."""
    try:
        proc = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if proc.returncode != 0:
            return None
        seconds = float((proc.stdout or "").strip())
        if seconds > 0:
            return int(round(seconds * 1000))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    return None


def read_sidecar_lrc(audio_path: Path, root: Path) -> str:
    """Read an adjacent .lrc file strictly inside root if present."""
    root_resolved = root.resolve(strict=False)
    lrc_candidate = audio_path.with_suffix(".lrc")
    try:
        resolved = lrc_candidate.resolve(strict=True)
        resolved.relative_to(root_resolved)
        if not resolved.is_file() or resolved.stat().st_size > _SIDECAR_LRC_MAX_BYTES:
            return ""
        raw = resolved.read_bytes()
    except (OSError, ValueError):
        return ""
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return ""


def _build_local_item(path: Path, rel_posix: str, root: Path, *, probe_duration: bool = False) -> dict[str, Any]:
    title, artist, album = parse_audio_filename(path, root)
    try:
        size_bytes = path.stat().st_size
    except OSError:
        size_bytes = 0
    has_lrc = path.with_suffix(".lrc").is_file()
    return {
        "track_id": make_local_track_id(rel_posix),
        "source": "local",
        "path": rel_posix,
        "filename": path.name,
        "ext": path.suffix.lower().lstrip("."),
        "size_bytes": size_bytes,
        "title": title,
        "artist": artist,
        "album": album,
        "duration_ms": read_local_duration_ms(path) if probe_duration else None,
        "has_lyrics": has_lrc,
        "cover_url": "",
        "source_url": str(path),
    }


def list_local_audio(
    root: Path,
    *,
    subdir: str = "",
    query: str = "",
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    root_resolved = root.resolve(strict=False)
    bounded_limit = max(1, min(int(limit or 100), 200))
    bounded_offset = max(0, int(offset or 0))
    if not root_resolved.exists() or not root_resolved.is_dir():
        return {
            "exists": False,
            "root": str(root_resolved),
            "subdir": "",
            "parent": "",
            "directories": [],
            "items": [],
            "total": 0,
            "has_more": False,
        }

    target_dir, clean_subdir = resolve_safe_local_path(root_resolved, subdir)
    if not target_dir.is_dir():
        raise UniversalSourceError("Requested local path is not a directory", status_code=400)

    q = (query or "").strip().lower()
    directories: list[dict[str, str]] = []
    matched_files: list[tuple[Path, str]] = []

    if q:
        for dirpath, dirnames, filenames in os.walk(target_dir, followlinks=False):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
            for fname in sorted(filenames):
                if fname.startswith("."):
                    continue
                fp = Path(dirpath) / fname
                if fp.suffix.lower() not in LOCAL_AUDIO_EXTENSIONS:
                    continue
                try:
                    resolved_fp = fp.resolve(strict=True)
                    rel_posix = resolved_fp.relative_to(root_resolved).as_posix()
                except (OSError, ValueError):
                    continue
                if q in rel_posix.lower() or q in fname.lower():
                    matched_files.append((resolved_fp, rel_posix))
    else:
        try:
            entries = sorted(target_dir.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError as exc:
            raise UniversalSourceError(f"Failed to list directory: {exc}", status_code=500) from exc
        for entry in entries:
            if entry.name.startswith("."):
                continue
            try:
                resolved_entry = entry.resolve(strict=True)
                rel_posix = resolved_entry.relative_to(root_resolved).as_posix()
            except (OSError, ValueError):
                continue
            if resolved_entry.is_dir():
                directories.append({"name": entry.name, "path": rel_posix})
            elif resolved_entry.is_file() and resolved_entry.suffix.lower() in LOCAL_AUDIO_EXTENSIONS:
                matched_files.append((resolved_entry, rel_posix))

    total = len(matched_files)
    page = matched_files[bounded_offset : bounded_offset + bounded_limit]
    items = [_build_local_item(fp, rel, root_resolved) for fp, rel in page]
    parent = clean_subdir.rsplit("/", 1)[0] if "/" in clean_subdir else ""
    return {
        "exists": True,
        "root": str(root_resolved),
        "subdir": clean_subdir,
        "parent": parent if clean_subdir else "",
        "directories": directories,
        "items": items,
        "total": total,
        "has_more": (bounded_offset + bounded_limit) < total,
    }


def collect_local_tracks(
    root: Path,
    rel_path: str,
    *,
    recursive: bool = False,
    max_items: int = 100,
) -> list[dict[str, Any]]:
    root_resolved = root.resolve(strict=False)
    if not root_resolved.exists() or not root_resolved.is_dir():
        raise UniversalSourceError("Local music directory does not exist", status_code=404)
    target, clean_rel = resolve_safe_local_path(root_resolved, rel_path)
    cap = max(1, min(int(max_items or 100), 200))

    if target.is_file():
        if target.suffix.lower() not in LOCAL_AUDIO_EXTENSIONS:
            raise UniversalSourceError("Unsupported audio file extension", status_code=400)
        return [_build_local_item(target, clean_rel, root_resolved, probe_duration=True)]

    found: list[dict[str, Any]] = []
    if recursive:
        for dirpath, dirnames, filenames in os.walk(target, followlinks=False):
            dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
            for fname in sorted(filenames):
                if fname.startswith("."):
                    continue
                fp = Path(dirpath) / fname
                if fp.suffix.lower() not in LOCAL_AUDIO_EXTENSIONS:
                    continue
                try:
                    rfp = fp.resolve(strict=True)
                    rel = rfp.relative_to(root_resolved).as_posix()
                except (OSError, ValueError):
                    continue
                found.append(_build_local_item(rfp, rel, root_resolved))
                if len(found) >= cap:
                    return found
    else:
        for entry in sorted(target.iterdir(), key=lambda p: p.name.lower()):
            if entry.name.startswith(".") or not entry.is_file():
                continue
            if entry.suffix.lower() not in LOCAL_AUDIO_EXTENSIONS:
                continue
            try:
                rfp = entry.resolve(strict=True)
                rel = rfp.relative_to(root_resolved).as_posix()
            except (OSError, ValueError):
                continue
            found.append(_build_local_item(rfp, rel, root_resolved))
            if len(found) >= cap:
                break
    return found


def resolve_local_playback_path(root: Path, stored_source: str) -> Path:
    """Re-verify a queued local track still sits safely inside the local music root."""
    root_resolved = root.resolve(strict=False)
    candidate_raw = (stored_source or "").strip()
    if not candidate_raw:
        raise UniversalSourceError("Missing local file path", status_code=400)
    candidate = Path(candidate_raw)
    if not candidate.is_absolute():
        resolved, _ = resolve_safe_local_path(root_resolved, candidate_raw)
    else:
        try:
            resolved = candidate.resolve(strict=True)
            rel = resolved.relative_to(root_resolved)
        except FileNotFoundError as exc:
            raise UniversalSourceError("Local audio file no longer exists", status_code=404) from exc
        except (OSError, ValueError) as exc:
            raise UniversalSourceError("Local audio file escapes configured music directory", status_code=403) from exc
        if _has_hidden_segment(rel.parts):
            raise UniversalSourceError("Hidden audio file is blocked", status_code=403)
    if not resolved.is_file() or resolved.suffix.lower() not in LOCAL_AUDIO_EXTENSIONS:
        raise UniversalSourceError("Invalid local audio file", status_code=400)
    return resolved


def _import_yt_dlp(override: Any = None) -> Any:
    if override is not None:
        return override
    try:
        import yt_dlp  # type: ignore
    except ImportError as exc:
        raise UniversalSourceError("yt-dlp is not installed on the backend", status_code=503) from exc
    return yt_dlp


def _pick_thumbnail(entry: dict[str, Any]) -> str:
    thumb = str(entry.get("thumbnail") or "").strip()
    if thumb:
        return thumb
    thumbs = entry.get("thumbnails")
    if isinstance(thumbs, list) and thumbs:
        for candidate in reversed(thumbs):
            if isinstance(candidate, dict) and candidate.get("url"):
                return str(candidate["url"]).strip()
    return ""


def _canonical_entry_url(entry: dict[str, Any], fallback_url: str = "") -> str:
    for key in ("webpage_url", "original_url", "url"):
        val = str(entry.get(key) or "").strip()
        if val.startswith(("http://", "https://")):
            return val
    ie = str(entry.get("ie_key") or entry.get("extractor_key") or entry.get("extractor") or "").lower()
    vid = str(entry.get("id") or "").strip()
    if vid and "youtube" in ie:
        return f"https://www.youtube.com/watch?v={vid}"
    return fallback_url.strip()


def _normalize_ytdlp_entry(entry: dict[str, Any], *, fallback_url: str = "") -> dict[str, Any] | None:
    if not isinstance(entry, dict):
        return None
    webpage_url = _canonical_entry_url(entry, fallback_url=fallback_url)
    if not webpage_url or not webpage_url.startswith(("http://", "https://")):
        return None
    title = str(entry.get("title") or entry.get("fulltitle") or entry.get("id") or infer_title_from_url(webpage_url)).strip()
    if title in {"[Deleted video]", "[Private video]"}:
        return None
    artist = str(
        entry.get("artist")
        or entry.get("creator")
        or entry.get("uploader")
        or entry.get("channel")
        or ""
    ).strip()
    extractor = str(entry.get("extractor_key") or entry.get("ie_key") or entry.get("extractor") or "yt-dlp").strip()
    album = str(entry.get("album") or entry.get("playlist_title") or extractor).strip()
    raw_duration = entry.get("duration")
    duration_ms: int | None = None
    try:
        if raw_duration is not None and float(raw_duration) > 0:
            duration_ms = int(round(float(raw_duration) * 1000))
    except (TypeError, ValueError):
        duration_ms = None
    is_live = bool(entry.get("is_live") or entry.get("live_status") == "is_live")
    return {
        "track_id": make_ytdlp_track_id(webpage_url),
        "source": "ytdlp",
        "video_id": str(entry.get("id") or "").strip(),
        "extractor": extractor,
        "title": title[:255],
        "artist": artist[:255],
        "album": album[:255],
        "duration_ms": duration_ms,
        "is_live": is_live,
        "view_count": entry.get("view_count"),
        "cover_url": _pick_thumbnail(entry),
        "webpage_url": webpage_url,
        "source_url": webpage_url,
    }


def _base_ytdlp_options(*, cookies_file: str = "", proxy: str = "") -> dict[str, Any]:
    opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "socket_timeout": 20,
        "retries": 2,
        "fragment_retries": 2,
    }
    cf = (cookies_file or "").strip()
    if cf and Path(cf).is_file():
        opts["cookiefile"] = cf
    px = (proxy or "").strip()
    if px:
        opts["proxy"] = px
    return opts


def search_ytdlp(
    query: str,
    *,
    limit: int = 15,
    cookies_file: str = "",
    proxy: str = "",
    yt_dlp_module: Any = None,
) -> list[dict[str, Any]]:
    text = (query or "").strip()
    if not text:
        return []
    bounded = max(1, min(int(limit or 15), 30))
    yt_dlp = _import_yt_dlp(yt_dlp_module)
    opts = {
        **_base_ytdlp_options(cookies_file=cookies_file, proxy=proxy),
        "extract_flat": "in_playlist",
        "skip_download": True,
        "noplaylist": True,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(f"ytsearch{bounded}:{text}", download=False)
    except Exception as exc:
        raise UniversalSourceError(f"yt-dlp search failed: {exc}", status_code=502) from exc

    entries = (info or {}).get("entries") or []
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for entry in entries:
        norm = _normalize_ytdlp_entry(entry)
        if not norm:
            continue
        if norm["track_id"] in seen:
            continue
        seen.add(norm["track_id"])
        results.append(norm)
    return results


def resolve_ytdlp_url(
    raw_url: str,
    *,
    allow_playlist: bool = False,
    max_playlist_items: int = 50,
    max_duration_minutes: int = 180,
    allow_private: bool = False,
    resolve_dns: bool = True,
    cookies_file: str = "",
    proxy: str = "",
    yt_dlp_module: Any = None,
) -> dict[str, Any]:
    url = validate_http_url(raw_url, allow_private=allow_private, resolve_dns=resolve_dns)
    cap = max(1, min(int(max_playlist_items or 50), 200))
    max_ms = int(max_duration_minutes or 0) * 60_000
    yt_dlp = _import_yt_dlp(yt_dlp_module)
    opts = {
        **_base_ytdlp_options(cookies_file=cookies_file, proxy=proxy),
        "extract_flat": "in_playlist" if allow_playlist else False,
        "skip_download": True,
        "noplaylist": not allow_playlist,
        "playlistend": cap + 20 if allow_playlist else 1,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:
        raise UniversalSourceError(f"yt-dlp resolve failed: {exc}", status_code=502) from exc

    if not isinstance(info, dict):
        raise UniversalSourceError("yt-dlp returned empty metadata", status_code=404)

    raw_entries = info.get("entries")
    is_playlist = raw_entries is not None
    playlist_title = str(info.get("title") or "").strip() if is_playlist else ""
    candidates = list(raw_entries) if is_playlist else [info]
    items: list[dict[str, Any]] = []
    skipped = 0
    truncated = False
    for entry in candidates:
        if len(items) >= cap:
            truncated = True
            break
        norm = _normalize_ytdlp_entry(entry, fallback_url="" if is_playlist else url)
        if not norm:
            skipped += 1
            continue
        if max_ms > 0 and norm["duration_ms"] and not norm["is_live"] and norm["duration_ms"] > max_ms:
            skipped += 1
            continue
        items.append(norm)

    if not items:
        raise UniversalSourceError("No playable audio items matched (unavailable or exceeded max duration)", status_code=404)

    return {
        "is_playlist": is_playlist and len(items) > 1,
        "playlist_title": playlist_title,
        "items": items,
        "skipped": skipped,
        "truncated": truncated,
    }


def _find_cached_ytdlp_audio(cache_dir: Path, key: str) -> Path | None:
    if not cache_dir.is_dir():
        return None
    for entry in cache_dir.iterdir():
        if not entry.is_file():
            continue
        if entry.stem != key:
            continue
        if entry.name.endswith(_CACHE_PART_SUFFIXES):
            continue
        try:
            if entry.stat().st_size > 0:
                return entry
        except OSError:
            continue
    return None


VALID_SPONSORBLOCK_CATEGORIES: tuple[str, ...] = (
    "sponsor",
    "selfpromo",
    "interaction",
    "intro",
    "outro",
    "preview",
    "music_offtopic",
    "filler",
)
_SPONSORBLOCK_CATEGORY_SET = frozenset(VALID_SPONSORBLOCK_CATEGORIES)
_YOUTUBE_HOSTS = frozenset({
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtu.be",
    "www.youtu.be",
})


def parse_sponsorblock_categories(raw: str | None) -> list[str]:
    """Return deduplicated, sorted valid SponsorBlock categories."""
    if not raw:
        return []
    cats: set[str] = set()
    for part in re.split(r"[\s,;]+", str(raw).strip().lower()):
        if part in _SPONSORBLOCK_CATEGORY_SET:
            cats.add(part)
    return sorted(cats)


def is_youtube_url(url: str) -> bool:
    parsed = urlparse((url or "").strip())
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    return host in _YOUTUBE_HOSTS


@dataclass(frozen=True)
class YtdlpPlaybackResult:
    playback_target: str
    cached_path: str
    webpage_url: str
    metadata: dict[str, Any] | None


def resolve_ytdlp_playback(
    raw_source: str,
    *,
    cache_dir: Path,
    max_duration_minutes: int = 180,
    cache_ttl_hours: int = 72,
    cache_max_mb: int = 2048,
    allow_private: bool = False,
    resolve_dns: bool = True,
    cookies_file: str = "",
    proxy: str = "",
    sponsorblock_enabled: bool = False,
    sponsorblock_categories: str = "",
    protected_paths: set[Path] | None = None,
    yt_dlp_module: Any = None,
) -> YtdlpPlaybackResult:
    webpage_url, prev_cache = split_ytdlp_source(raw_source)
    url = validate_http_url(webpage_url, allow_private=allow_private, resolve_dns=resolve_dns)
    sb_cats = parse_sponsorblock_categories(sponsorblock_categories) if (sponsorblock_enabled and is_youtube_url(url)) else []
    base_cache_key = _short_hash(url)
    cache_key = f"{base_cache_key}_sb_{_short_hash(','.join(sb_cats))[:8]}" if sb_cats else base_cache_key
    cache_dir.mkdir(parents=True, exist_ok=True)

    prune_audio_cache(
        cache_dir,
        max_bytes=max(0, int(cache_max_mb or 0)) * 1024 * 1024,
        ttl_seconds=max(0, int(cache_ttl_hours or 0)) * 3600,
        protected_paths=protected_paths,
    )

    if prev_cache and not sb_cats:
        prev_path = Path(prev_cache)
        try:
            resolved_prev = prev_path.resolve(strict=True)
            resolved_prev.relative_to(cache_dir.resolve(strict=False))
            if resolved_prev.is_file() and resolved_prev.stat().st_size > 0 and resolved_prev.stem == cache_key:
                return YtdlpPlaybackResult(
                    playback_target=str(resolved_prev),
                    cached_path=str(resolved_prev),
                    webpage_url=url,
                    metadata=None,
                )
        except (OSError, ValueError):
            pass

    existing = _find_cached_ytdlp_audio(cache_dir, cache_key)
    if existing is not None:
        return YtdlpPlaybackResult(
            playback_target=str(existing),
            cached_path=str(existing),
            webpage_url=url,
            metadata=None,
        )

    yt_dlp = _import_yt_dlp(yt_dlp_module)
    probe_opts = {
        **_base_ytdlp_options(cookies_file=cookies_file, proxy=proxy),
        "format": "bestaudio/best",
        "noplaylist": True,
        "skip_download": True,
    }
    try:
        with yt_dlp.YoutubeDL(probe_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:
        raise UniversalSourceError(f"yt-dlp failed to probe audio: {exc}", status_code=502) from exc

    if not isinstance(info, dict):
        raise UniversalSourceError("yt-dlp returned empty info", status_code=404)
    if info.get("entries"):
        first = next((e for e in info["entries"] if isinstance(e, dict)), None)
        if first is None:
            raise UniversalSourceError("Playlist contains no playable entry", status_code=404)
        info = first

    norm = _normalize_ytdlp_entry(info, fallback_url=url)
    max_ms = int(max_duration_minutes or 0) * 60_000
    is_live = bool(info.get("is_live") or info.get("live_status") == "is_live")

    if is_live:
        stream_url = str(info.get("url") or "").strip()
        if not stream_url:
            raise UniversalSourceError("Live stream URL could not be extracted", status_code=502)
        stream_url = validate_http_url(stream_url, allow_private=allow_private, resolve_dns=resolve_dns)
        return YtdlpPlaybackResult(
            playback_target=stream_url,
            cached_path="",
            webpage_url=url,
            metadata=norm,
        )

    if max_ms > 0 and norm and norm["duration_ms"] and norm["duration_ms"] > max_ms:
        raise UniversalSourceError(
            f"Track exceeds configured max duration ({max_duration_minutes} min)",
            status_code=400,
        )

    outtmpl = str(cache_dir / f"{cache_key}.%(ext)s")
    base_dl_opts = {
        **_base_ytdlp_options(cookies_file=cookies_file, proxy=proxy),
        "format": "bestaudio/best",
        "noplaylist": True,
        "outtmpl": outtmpl,
        "overwrites": False,
        "continuedl": True,
        "restrictfilenames": True,
    }
    dl_opts = dict(base_dl_opts)
    if sb_cats:
        dl_opts["postprocessors"] = [
            {"key": "SponsorBlock", "categories": sb_cats},
            {"key": "ModifyChapters", "remove_sponsor_segments": sb_cats},
        ]

    dl_info: Any = None
    try:
        with yt_dlp.YoutubeDL(dl_opts) as ydl:
            dl_info = ydl.extract_info(url, download=True)
    except Exception as exc:
        if sb_cats:
            # Graceful fallback: if SponsorBlock API or ModifyChapters fails, retry clean download.
            fallback_opts = {
                **base_dl_opts,
                "outtmpl": str(cache_dir / f"{base_cache_key}.%(ext)s"),
            }
            try:
                with yt_dlp.YoutubeDL(fallback_opts) as ydl:
                    dl_info = ydl.extract_info(url, download=True)
                cache_key = base_cache_key
            except Exception as exc2:
                raise UniversalSourceError(f"yt-dlp download failed: {exc2}", status_code=502) from exc2
        else:
            raise UniversalSourceError(f"yt-dlp download failed: {exc}", status_code=502) from exc

    downloaded = _find_cached_ytdlp_audio(cache_dir, cache_key)
    if downloaded is None and isinstance(dl_info, dict):
        requested = dl_info.get("requested_downloads") or []
        for req in requested:
            fp = Path(str((req or {}).get("filepath") or ""))
            if fp.is_file() and fp.stat().st_size > 0:
                downloaded = fp
                break
    if downloaded is None:
        raise UniversalSourceError("Failed to locate downloaded yt-dlp audio file", status_code=500)

    prune_audio_cache(
        cache_dir,
        max_bytes=max(0, int(cache_max_mb or 0)) * 1024 * 1024,
        ttl_seconds=max(0, int(cache_ttl_hours or 0)) * 3600,
        protected_paths=(protected_paths or set()) | {downloaded},
    )
    return YtdlpPlaybackResult(
        playback_target=str(downloaded),
        cached_path=str(downloaded),
        webpage_url=url,
        metadata=_normalize_ytdlp_entry(dl_info, fallback_url=url) if isinstance(dl_info, dict) else norm,
    )


def materialize_ytdlp_cookies(cookies_text: str, explicit_file: str, target_path: Path) -> str:
    """Return a cookies file path, writing encrypted admin cookies text with 0600 perms."""
    text = (cookies_text or "").strip()
    if text:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = target_path.with_suffix(".tmp")
        tmp.write_text(text + "\n", encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(target_path)
        return str(target_path)
    if target_path.exists():
        try:
            target_path.unlink()
        except OSError:
            pass
    return (explicit_file or "").strip()

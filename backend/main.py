from __future__ import annotations

import asyncio
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import hashlib
from html import unescape
import json
import math
import os
import random
import re
import tempfile
import threading
import time
from typing import Any
import unicodedata
import uuid
from pathlib import Path
from urllib.parse import urlparse, urlsplit

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .bilibili_cache import prune_audio_cache
from .bilibili_parts import part_metadata, part_ref, read_parts, requested_page
from .bilibili_errors import BilibiliPlaybackError, bilibili_fallback_error, bilibili_playback_error
from .bilibili_collections import (
    CollectionItem,
    CollectionPreview,
    CollectionRef,
    UserBilibiliCollection,
    canonical_collection_url,
    fetch_collection,
    fetch_user_collected_folders,
    fetch_user_created_folders,
    parse_collection_url,
    season_ref_from_view,
)
from .backup import (
    BackupError,
    MAX_BACKUP_ARCHIVE_BYTES,
    create_single_backup_bytes,
    inspect_backup_bytes,
    restore_single_backup_bytes,
)
from .diagnostics import (
    build_sanitized_diagnostics_report,
    run_diagnostics,
    sanitize_connection_error,
)
from .radio import RadioController
from .version import APP_VERSION, check_latest_release, ensure_test_tone_wav
from .bilibili_auth import (
    close_all_bilibili_qr_sessions,
    cookie_string_to_dict,
    fetch_bilibili_subtitle_candidates_via_playwright,
    is_playwright_runtime_available,
    poll_bilibili_qr_login_session,
    reset_playwright_runtime_cache,
    start_bilibili_qr_login_session,
)
from .playwright_setup import (
    install_state as playwright_install_state,
    start_install as start_playwright_install,
    status_payload as playwright_status_payload,
)
from .bilibili_wbi import get_wbi_keys, remember_wbi_keys, sign_params
from .bootstrap import (
    DEFAULT_NETEASE_API_BASES,
    _can_resolve_host,
    ensure_persisted_cookie_key,
    probe_docker_ncm_api,
    should_attempt_ncm_auto_wire,
)
from .crypto import decrypt_text, encrypt_text
from .db import create_db_and_tables, get_database_url, get_session, get_sqlite_db_path, new_session
from .models import AdminCredential, AppSetting, HistoryItem, QueueItem, SavedQueue, Secret, beijing_now
from .queue_order import QueueOrderRequest, item_rank, move_item_next, ordered_queue_items, persist_queue_order, queue_rank
from .auth import (
    clear_session_cookie,
    constant_time_eq,
    create_session,
    get_admin_session,
    initialize_admin,
    invalidate_sessions,
    remove_initial_password_file,
    require_admin,
    require_csrf,
    set_session_cookie,
    verify_password,
    hash_password,
)
from .runtime_config import (
    DEFINITION_BY_KEY,
    apply_backend_settings,
    get_value as get_runtime_setting_value,
    initialize_runtime_settings,
    settings_payload,
    update_settings,
    voice_config_revision,
    write_voice_config,
)
from .managed_assets import ASSET_BY_KEY, asset_path, asset_payload, delete_asset, detect_image_type, save_asset, MAX_IMAGE_BYTES
from .netease import NeteaseClient
from .netease_likes import fetch_likes
from .netease_lyrics import parse_netease_lyric_payload
from .netease_errors import LEGACY_AUTO_BITRATE, is_risk_response, risk_response_or_raise
from .netease_cookie import extract_netease_auth_cookie, has_netease_auth_cookie
from .cache_utils import (
    BoundedTTLCache,
    SlidingWindowRateLimiter,
    hash_cache_secret,
    sanitize_personal_cookie,
)
from .qqmusic import QQMusicClient, close_qqmusic_http_pool
from .qqmusic_login import QQMusicCookieSetRequest, create_qqmusic_login_router
from .qqmusic_session import (
    AUTH_REJECTED_CODES,
    QQCredential,
    QQManagedSession,
    QQOAuthRefreshClient,
    parse_qq_credential,
)
from .saved_queues import (
    SavedQueueError,
    delete_saved_queue,
    extract_saved_queue_items,
    find_saved_queue,
    list_saved_queues,
    save_current_queue,
)
from .upload_media import (
    UploadMediaError,
    UploadMediaManager,
    extract_upload_id,
    is_supported_upload_extension,
    safe_upload_filename,
)
from .chat_commands import (
    VALID_FX_PRESETS,
    build_command_catalog,
    format_dynamic_help,
    is_command_enabled,
    normalize_command_overrides,
    normalize_fx_preset,
    parse_chat_message,
    validate_command_overrides,
)
from .spotify_bridge import (
    SpotifyBridgeError,
    SpotifyCollection,
    SpotifyRef,
    SpotifyTrack,
    fetch_spotify_metadata,
    parse_spotify_ref,
)
from .song_ref import (
    find_share_short_link,
    parse_playlist_ref,
    parse_selection_index,
    parse_song_ref,
    resolve_share_text,
    split_chat_chunks,
)
from .ts_avatar import prepare_dynamic_cover_avatar
from .jellyfin import (
    ALLOWED_IMAGE_CONTENT_TYPES,
    JellyfinClient,
    JellyfinConfig,
    JellyfinError,
    MAX_IMAGE_PROXY_BYTES,
    describe_jellyfin_error,
    has_api_key_param,
    validate_jellyfin_id,
)
from .kugou import KugouClient, KugouError
from .voice_client import VoiceClient, VoiceStatus
from .music_quality import NETEASE_QUALITIES
from .queue_quality import QQMUSIC_QUALITIES, encode_qqmusic_source, qqmusic_queue_quality, strip_qqmusic_source
from .config import settings
from .logger import logger
from .playback_recovery import RecoveryPolicy
from .universal_sources import (
    UniversalSourceError,
    build_direct_url_track,
    collect_local_tracks,
    encode_ytdlp_source,
    is_http_url,
    list_local_audio,
    materialize_ytdlp_cookies,
    read_sidecar_lrc,
    resolve_local_playback_path,
    resolve_local_root,
    resolve_ytdlp_playback,
    resolve_ytdlp_url,
    search_ytdlp,
    split_ytdlp_source,
    strip_chat_url,
    validate_http_url,
)

class _SafeGZipMiddleware:
    """GZip text/JSON responses >= 1 KiB while bypassing SSE streams and already-compressed binaries."""

    _BYPASS_EXACT = frozenset({"/events", "/admin/backup/export"})
    _BYPASS_PREFIXES = ("/assets/", "/jellyfin/image/")

    def __init__(self, app_asgi: Any, minimum_size: int = 1024) -> None:
        self.app = app_asgi
        self._gzip = GZipMiddleware(app_asgi, minimum_size=minimum_size)

    @classmethod
    def _should_bypass(cls, path: str) -> bool:
        norm = path.rstrip("/") or "/"
        if norm in cls._BYPASS_EXACT or norm.endswith("/events") or norm.endswith("/admin/backup/export"):
            return True
        for prefix in cls._BYPASS_PREFIXES:
            if norm.startswith(prefix) or f"/api{prefix}" in norm:
                return True
        return False

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope.get("type") == "http":
            path = str(scope.get("path") or "")
            if self._should_bypass(path):
                await self.app(scope, receive, send)
                return
        await self._gzip(scope, receive, send)


app = FastAPI(title="tsbot-backend")
_levels_task: asyncio.Task | None = None

app.add_middleware(_SafeGZipMiddleware, minimum_size=1024)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["*"],
)

# Bounded O(1) caches and per-IP rate limiter for personal library / auth endpoints.
_personal_library_cache = BoundedTTLCache(
    max_entries=64,
    max_total_bytes=8 * 1024 * 1024,
    default_ttl_s=120.0,
)
_netease_unblock_ref_cache = BoundedTTLCache(
    max_entries=512,
    max_total_bytes=256 * 1024,
    default_ttl_s=1800.0,
)
_personal_auth_limiter = SlidingWindowRateLimiter(
    max_requests=15,
    window_s=60.0,
    max_keys=512,
)


def _client_ip_for_rate_limit(request: Request) -> str:
    forwarded = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    if forwarded:
        return forwarded
    return (request.client.host if request.client else "unknown") or "unknown"


def _enforce_personal_auth_rate_limit(request: Request, action: str) -> None:
    key = f"{action}:{_client_ip_for_rate_limit(request)}"
    allowed, retry_after = _personal_auth_limiter.allow(key)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"操作过于频繁，请 {int(retry_after) + 1} 秒后再试",
            headers={"Retry-After": str(int(retry_after) + 1)},
        )


def _set_no_store_headers(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store, private"
    response.headers["Pragma"] = "no-cache"

netease = NeteaseClient()
radio_controller = RadioController()
_radio_autoplay_lock = asyncio.Lock()
qqmusic = QQMusicClient()
voice = VoiceClient()
jellyfin = JellyfinClient()
kugou = KugouClient()
upload_media = UploadMediaManager()
qq_oauth_client = QQOAuthRefreshClient()
_startup_resume_task: asyncio.Task | None = None
_dynamic_avatar_task: asyncio.Task | None = None
_backend_started_at: float = time.monotonic()
_sse_subscribers: set[asyncio.Queue[tuple[str, str]]] = set()
_MAX_SSE_SUBSCRIBERS = 64
_sleep_timer_mode: str = "off"  # "off" | "after_track" | "minutes"
_sleep_timer_ends_at_mono: float | None = None
_sleep_timer_ends_at_iso: str | None = None
_sleep_timer_task: asyncio.Task | None = None
_TS_SEARCH_RESULTS_TTL_S = 600.0
_ts_search_results: dict[str, tuple[float, list[dict[str, Any]]]] = {}


def _persist_qq_managed_session_state(state: dict[str, Any]) -> None:
    session = new_session()
    try:
        cookie = str(state.get("cookie") or "").strip()
        credential = state.get("credential")
        if cookie or credential:
            _set_secret(session, "qqmusic_managed_session", json.dumps(state, ensure_ascii=False))
        else:
            _delete_secret(session, "qqmusic_managed_session")
        if cookie:
            _set_secret(session, "qqmusic_cookie", cookie)
        else:
            # Clearing/expiring the managed session must not leave the previous
            # cookie secret behind, or the next startup would silently revive it.
            _delete_secret(session, "qqmusic_cookie")
    finally:
        session.close()


def _apply_qq_managed_cookie(cookie: str) -> None:
    qqmusic.set_cookie(cookie)


qq_managed_session = QQManagedSession(
    refresh_client=qq_oauth_client,
    on_persist=_persist_qq_managed_session_state,
    on_cookie_applied=_apply_qq_managed_cookie,
    auto_renew_enabled=bool(settings.qqmusic_auto_renew_enabled),
)


def _sync_provider_runtime_configs() -> None:
    jellyfin.configure(
        JellyfinConfig(
            enabled=bool(settings.jellyfin_enabled),
            server_url=str(settings.jellyfin_url or ""),
            auth_mode=str(settings.jellyfin_auth_mode or "apikey"),
            api_key=str(settings.jellyfin_api_key or ""),
            user_id=str(settings.jellyfin_user_id or ""),
            username=str(settings.jellyfin_username or ""),
            password=str(settings.jellyfin_password or ""),
            quality=str(settings.jellyfin_quality or "direct"),
        )
    )
    kugou.set_quality(str(settings.kugou_default_quality or "320"))
    qq_managed_session.set_auto_renew_enabled(bool(settings.qqmusic_auto_renew_enabled))
    netease.set_random_cn_ip(bool(settings.netease_random_cn_ip))


def _load_persisted_provider_sessions() -> None:
    session = new_session()
    try:
        managed_raw = _get_secret_or_none(session, "qqmusic_managed_session")
        fallback_qq = _get_secret_or_none(session, "qqmusic_cookie") or ""
        parsed_managed: dict[str, Any] | None = None
        if managed_raw:
            try:
                candidate = json.loads(managed_raw)
                if isinstance(candidate, dict):
                    parsed_managed = candidate
            except (TypeError, ValueError, json.JSONDecodeError):
                parsed_managed = None
        qq_managed_session.load_state(parsed_managed, fallback_cookie=fallback_qq)
        # When a managed record exists it is authoritative, even when its cookie is
        # empty (cleared/expired); only legacy installs without a record fall back.
        active_qq_cookie = qq_managed_session.export_state().get("cookie") or ""
        if active_qq_cookie:
            qqmusic.set_cookie(str(active_qq_cookie))

        kg_cookie = _get_secret_or_none(session, "kugou_cookie") or ""
        if kg_cookie:
            kugou.set_cookie(kg_cookie)
    finally:
        session.close()


def _int_setting(val: object, default: int) -> int:
    if val is None or val == "":
        return default
    try:
        return int(val)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def _is_abs_or_rooted_path(raw: str) -> bool:
    s = (raw or "").strip()
    if not s:
        return False
    if s.startswith(("/", "\\")):
        return True
    if len(s) >= 2 and s[1] == ":" and s[0].isalpha():
        return True
    return Path(s).is_absolute()


def _is_local_cache_or_fs_path(raw: str) -> bool:
    s = (raw or "").strip()
    if not s:
        return False
    low = s.replace("\\", "/").lower()
    if low.startswith(("http://", "https://")):
        return False
    if _is_abs_or_rooted_path(s):
        return True
    return "bilibili_audio" in low or "ytdlp_audio" in low or "temp_media" in low


def _sanitize_local_source_url(raw: str, local_root: Path) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    if not _is_abs_or_rooted_path(s):
        parts = [p for p in s.replace("\\", "/").split("/") if p and p != "."]
        if not parts:
            return ""
        if any(p == ".." for p in parts):
            return Path(s).name
        return "/".join(parts)
    try:
        return Path(s).resolve(strict=False).relative_to(local_root.resolve(strict=False)).as_posix()
    except ValueError:
        return Path(s).name


def _active_queue_track_ids(session: Session | None = None) -> set[str]:
    owns = session is None
    db = session or new_session()
    try:
        active = {str(tid) for tid in db.scalars(select(QueueItem.track_id)).all() if tid}
    finally:
        if owns:
            db.close()
    if _current_track_id:
        active.add(str(_current_track_id))
    return active


def _cleanup_unreferenced_uploads(
    *,
    force_track_ids: set[str] | list[str] | None = None,
    session: Session | None = None,
) -> None:
    try:
        active = _active_queue_track_ids(session)
        forced = set(force_track_ids) if force_track_ids is not None else None
        upload_media.cleanup_unreferenced(active, force_track_ids=forced)
    except Exception as exc:
        logger.debug("upload media cleanup skipped: %s", type(exc).__name__)


async def _auto_resume_queue_worker() -> None:
    """When auto_resume_queue_on_startup is enabled, start the saved queue once voice & TS are ready."""
    for _ in range(30):
        if not settings.auto_resume_queue_on_startup:
            return
        try:
            st = await voice.get_status()
            state_str = str(getattr(st, "state", "") or "").strip().upper()
            if state_str in {"STATE_PLAYING", "STATE_PAUSED", "STATE_BUFFERING"}:
                return
            ts_connected = getattr(st, "teamspeak_connected", None)
            if state_str == "STATE_IDLE" and ts_connected is True:
                async with _playback_lock:
                    if _current_queue_item_id is not None or _pending_play_request_generation:
                        return
                session = new_session()
                try:
                    first = session.execute(select(QueueItem).order_by(queue_rank).limit(1)).scalars().first()
                    first_id = int(first.id) if first is not None else None
                finally:
                    session.close()
                if first_id is not None:
                    async with _playback_lock:
                        if _current_queue_item_id is not None or _pending_play_request_generation:
                            return
                    logger.info("Auto-resuming playback from queue item #%s on startup", first_id)
                    await _continue_auto_play(
                        None,
                        repeat_finished=False,
                        preferred_item_id=first_id,
                        requested_by="startup_resume",
                    )
                return
        except asyncio.CancelledError:
            return
        except Exception:
            pass
        try:
            await asyncio.sleep(2.0)
        except asyncio.CancelledError:
            return

REPO_ROOT = Path(__file__).resolve().parent.parent
BILIBILI_AUDIO_DIR = REPO_ROOT / "tmp" / "bilibili_audio"
YTDLP_AUDIO_DIR = REPO_ROOT / "tmp" / "ytdlp_audio"
YTDLP_COOKIES_TMP = REPO_ROOT / "tmp" / "ytdlp_cookies.txt"
_ytdlp_download_locks: dict[str, asyncio.Lock] = {}
SECONDS_PER_HOUR = 3600
SECONDS_PER_MINUTE = 60
BYTES_PER_MIB = 1024 * 1024
_BILIBILI_VIDEO_ID_RE = re.compile(r"(BV[0-9A-Za-z]+|av\d+)", re.IGNORECASE)
_BILIBILI_TAG_RE = re.compile(r"<[^>]+>")
_BILIBILI_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")
_BILIBILI_LATIN_CHAR_RE = re.compile(r"[A-Za-z]")
_BILIBILI_DEFAULT_HEADERS = {
    "user-agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/123.0.0.0 Safari/537.36"
    ),
    "referer": "https://www.bilibili.com/",
    "accept": "application/json, text/plain, */*",
}
_bilibili_download_locks: dict[str, asyncio.Lock] = {}
_BILIBILI_VIEW_SUMMARY_CACHE_TTL_S = 600.0
_BILIBILI_VIEW_SUMMARY_CONCURRENCY = 6
_bilibili_view_summary_cache: dict[str, tuple[float, dict[str, object]]] = {}
_bilibili_view_summary_semaphore = asyncio.Semaphore(_BILIBILI_VIEW_SUMMARY_CONCURRENCY)
_BILIBILI_SUBTITLE_CACHE_TTL_S = 1800.0
_bilibili_subtitle_cache: dict[str, tuple[float, list[LyricLine]]] = {}
# The Chromium subtitle fallback is opt-in: with an admin cookie the player
# API already returns AI tracks, so the browser path stays disabled by default.
_BILIBILI_PLAYWRIGHT_FALLBACK_KEY = "bilibili.playwright_fallback_enabled"
_bilibili_playwright_fallback_enabled = False
_NETEASE_QUALITY_LEVELS = (
    "standard",
    "higher",
    "exhigh",
    "lossless",
    "hires",
    "jyeffect",
    "sky",
    "dolby",
    "jymaster",
    "vivid",
)
_NETEASE_QUEUE_META_PREFIX = "__netease_level__:"

# Standalone fallback for the AIO/Portable Bot Manager capability probe.
# In AIO and Portable deployments, the gateway/nginx handles /api/manager/*
# before requests reach this backend, so this route is only hit in standalone
# (systemd / multi-container Compose / Vite preview) setups.
@app.get("/manager/capabilities")
def manager_capabilities_fallback() -> dict[str, Any]:
    return {"enabled": False, "mode": "standalone", "bot_count": 1, "max_bots": 1}


def _normalize_request_path(path: str) -> str:
    normalized = (path or "/").rstrip("/")
    return normalized or "/"


def _split_env_multiline(value: str | None) -> list[str]:
    raw = str(value or "").strip()
    if not raw:
        return []
    return [line.strip() for line in raw.replace("\\n", "\n").splitlines() if line.strip()]


def _get_request_api_token(request: Request) -> str:
    auth = (request.headers.get("authorization") or "").strip()
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return (request.headers.get("x-api-token") or "").strip()


def _path_requires_api_token(path: str) -> bool:
    if not settings.get_api_tokens():
        return False

    normalized = _normalize_request_path(path)
    return normalized == "/external" or normalized.startswith("/external/")


def _check_api_token(request: Request) -> str | None:
    tokens = settings.get_api_tokens()
    if not tokens:
        return None

    provided = _get_request_api_token(request)
    if not provided:
        return "missing api token"
    if any(constant_time_eq(provided, token) for token in tokens):
        return None
    return "invalid api token"


@app.middleware("http")
async def api_token_middleware(request: Request, call_next):
    if request.method == "OPTIONS" or not _path_requires_api_token(request.url.path):
        return await call_next(request)

    error = _check_api_token(request)
    if error is not None:
        return JSONResponse(
            status_code=401,
            content={"detail": error},
            headers={"WWW-Authenticate": "Bearer"},
        )
    return await call_next(request)

_chat_task: asyncio.Task[None] | None = None
_bilibili_chat_tasks: set[asyncio.Task] = set()
_jellyfin_report_tasks: set[asyncio.Task[Any]] = set()
_BILIBILI_CHAT_MAX_PENDING = 4


def _fire_jellyfin_report(coro: Any) -> asyncio.Task[Any] | None:
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        if hasattr(coro, "close"):
            coro.close()
        return None

    async def _runner() -> None:
        try:
            await coro
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.debug("Jellyfin background report skipped: %s", type(exc).__name__)

    task = loop.create_task(_runner())
    _jellyfin_report_tasks.add(task)
    task.add_done_callback(_jellyfin_report_tasks.discard)
    return task
_auto_play_retry_task: asyncio.Task[None] | None = None
_recovery_wait = asyncio.sleep
_recovery_state: dict[str, object] | None = None
_deferred_queue_item_ids: set[int] = set()

_current_queue_item_id: int | None = None
_current_track_id: str = ""
_pending_queue_item_id: int | None = None
_pending_play_request_generation: int | None = None
_current_source_url: str = ""
_playback_lock = asyncio.Lock()
_play_request_generation: int = 0
_play_started_at: float | None = None
_paused_at: float | None = None
_auto_paused_by_voice: bool = False
_paused_total_s: float = 0.0
_last_taken_elapsed_s: float | None = None
_last_taken_duration_ms: int = 0
_current_duration_ms: int = 0
_current_artist: str | None = None
_current_album: str | None = None
_current_artwork_url: str | None = None
_voice_unavailable_last_log: float = 0.0

_shuffle_enabled: bool = False
_repeat_mode: str = "once"  # "none", "once", "all", "one"
_shuffle_queue: list[int] = []
_current_shuffle_index: int = -1

_recent_ts_chats: deque[dict] = deque(maxlen=100)
_TS_PLAYLIST_RESULTS_TTL_S = 300.0
_ts_playlist_results: dict[str, tuple[float, list[dict[str, str]]]] = {}

_main_loop: asyncio.AbstractEventLoop | None = None
_ts_desc_task: asyncio.Task[None] | None = None
_ts_desc_requested: bool = False
_ts_desc_last_sent_at: float = 0.0


class SearchResponse(BaseModel):
    raw: dict


class AddQueueRequest(BaseModel):
    track_id: str
    title: str
    artist: str = ""
    source_url: str


class ResolveYtdlpRequest(BaseModel):
    url: str
    allow_playlist: bool = False
    limit: int | None = None


class AddYtdlpQueueRequest(BaseModel):
    url: str
    title: str = ""
    artist: str = ""
    album: str = ""
    duration_ms: int | None = None
    cover_url: str = ""
    allow_playlist: bool = False
    limit: int | None = None
    play_now: bool = False


class AddDirectUrlQueueRequest(BaseModel):
    url: str
    title: str = ""
    artist: str = ""
    album: str = ""
    cover_url: str = ""
    play_now: bool = False


class AddLocalQueueRequest(BaseModel):
    path: str
    recursive: bool = False
    limit: int = 100
    play_now: bool = False


class AddNeteaseQueueRequest(BaseModel):
    model_config = {"extra": "forbid"}
    song_id: str
    title: str
    artist: str = ""
    album: str = ""
    duration_ms: int | None = None
    cover_url: str = ""
    level: str | None = None
    play_now: bool = False


class AddQQMusicQueueRequest(BaseModel):
    model_config = {"extra": "forbid"}
    song_mid: str
    title: str
    artist: str = ""
    play_now: bool = False
    quality: str | None = None
    album_mid: str = ""
    duration_ms: int | None = None


class AddBilibiliQueueRequest(BaseModel):
    video_id: str
    include_all_pages: bool = False
    title: str
    artist: str = ""
    album: str = ""
    duration_ms: int | None = None
    cover_url: str = ""
    play_now: bool = False


class BilibiliPlaywrightToggleRequest(BaseModel):
    enabled: bool


class AddBilibiliCollectionRequest(BaseModel):
    url: str = ""
    kind: str = ""  # "fav" | "season", optional when `url` is recognisable
    collection_id: int | None = None
    mid: int | None = None
    limit: int = 100
    play_now: bool = False


class AddQQMusicPlaylistRequest(BaseModel):
    playlist_id: str
    play_first: bool = False


class VolumeUpdateRequest(BaseModel):
    volume_percent: int


class AudioFxUpdateRequest(BaseModel):
    pan: float | None = None
    width: float | None = None
    swap_lr: bool | None = None
    bass_db: float | None = None
    reverb_mix: float | None = None
    preset: str | None = None


class AdminCookieSetRequest(BaseModel):
    cookie: str


class TSClientDescriptionRequest(BaseModel):
    description: str


class ExternalPlayerActionRequest(BaseModel):
    action: str


class ExternalQueueRequest(BaseModel):
    source: str = "netease"
    keywords: str = ""
    song_id: str = ""
    song_mid: str = ""
    video_id: str = ""
    title: str = ""
    artist: str = ""
    album: str = ""
    album_mid: str = ""
    duration_ms: int | None = None
    cover_url: str = ""
    level: str | None = None
    quality: str | None = None
    play_now: bool = False


class AdminLoginRequest(BaseModel):
    username: str = "admin"
    password: str


class AdminPasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str


class SettingsUpdateRequest(BaseModel):
    values: dict[str, object | None]
    apply: bool = True


_login_attempts: dict[str, tuple[int, float]] = {}


def _login_rate_limit_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _check_login_rate_limit(request: Request) -> None:
    key = _login_rate_limit_key(request)
    failures, blocked_until = _login_attempts.get(key, (0, 0.0))
    if blocked_until > time.monotonic():
        retry = max(1, int(blocked_until - time.monotonic()))
        raise HTTPException(status_code=429, detail=f"登录尝试过多，请 {retry} 秒后重试")
    if blocked_until:
        _login_attempts[key] = (failures, 0.0)


def _record_login_failure(request: Request) -> None:
    key = _login_rate_limit_key(request)
    failures, _ = _login_attempts.get(key, (0, 0.0))
    failures += 1
    delay = min(60, 2 ** max(0, failures - 3)) if failures >= 3 else 0
    _login_attempts[key] = (failures, time.monotonic() + delay if delay else 0.0)


def _broadcast_sse(event_type: str, data: dict[str, Any] | None = None) -> None:
    """Broadcast a lightweight SSE event to connected Web consoles (thread-safe)."""
    if not _sse_subscribers:
        return
    payload = json.dumps({"ts": int(time.time() * 1000), **(data or {})}, ensure_ascii=False)

    def _enqueue_all() -> None:
        dead: list[asyncio.Queue[tuple[str, str]]] = []
        for q in list(_sse_subscribers):
            try:
                if q.full():
                    try:
                        q.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                q.put_nowait((event_type, payload))
            except Exception:
                dead.append(q)
        for q in dead:
            _sse_subscribers.discard(q)

    try:
        asyncio.get_running_loop()
        _enqueue_all()
    except RuntimeError:
        if _main_loop is not None and not _main_loop.is_closed():
            try:
                _main_loop.call_soon_threadsafe(_enqueue_all)
            except RuntimeError:
                pass


def _sleep_timer_payload() -> dict[str, Any]:
    global _sleep_timer_mode, _sleep_timer_ends_at_mono, _sleep_timer_ends_at_iso
    if _sleep_timer_mode == "after_track":
        return {
            "active": True,
            "mode": "after_track",
            "remaining_seconds": 0,
            "ends_at": None,
        }
    if _sleep_timer_mode == "minutes" and _sleep_timer_ends_at_mono is not None:
        rem = max(0, int(round(_sleep_timer_ends_at_mono - time.monotonic())))
        return {
            "active": True,
            "mode": "minutes",
            "remaining_seconds": rem,
            "ends_at": _sleep_timer_ends_at_iso,
        }
    return {
        "active": False,
        "mode": "off",
        "remaining_seconds": 0,
        "ends_at": None,
    }


def _cancel_sleep_timer(*, broadcast: bool = True) -> None:
    global _sleep_timer_mode, _sleep_timer_ends_at_mono, _sleep_timer_ends_at_iso, _sleep_timer_task
    task = _sleep_timer_task
    _sleep_timer_task = None
    if task is not None and not task.done() and task is not asyncio.current_task():
        task.cancel()
    was_active = _sleep_timer_mode != "off"
    _sleep_timer_mode = "off"
    _sleep_timer_ends_at_mono = None
    _sleep_timer_ends_at_iso = None
    if broadcast and was_active:
        _broadcast_sse("status", {"reason": "sleep_timer_cleared"})


def _require_source_enabled(enabled: bool, label: str) -> None:
    if not enabled:
        raise HTTPException(status_code=403, detail=f"{label}音源未启用（可在 Web 设置中开启）")


async def _reconcile_levels_service() -> None:
    global _levels_task
    prev = _levels_task
    _levels_task = None
    if prev is not None and not prev.done():
        prev.cancel()
        try:
            await prev
        except (asyncio.CancelledError, Exception):
            pass
    if settings.levels_enabled:
        from .levels import LevelService
        try:
            _levels_task = asyncio.create_task(LevelService(settings).run())
        except Exception as exc:
            logger.error("Level service configuration failed: %s", type(exc).__name__)


def _schedule_dynamic_cover_avatar(
    *,
    track_id: str,
    cover_url: str,
    request_generation: int | None,
) -> None:
    global _dynamic_avatar_task
    if not (settings.ts3_avatar_enabled and settings.ts3_dynamic_cover_avatar):
        return
    if _dynamic_avatar_task is not None and not _dynamic_avatar_task.done():
        _dynamic_avatar_task.cancel()

    async def _worker() -> None:
        try:
            path = await prepare_dynamic_cover_avatar(
                track_id=track_id,
                cover_url=cover_url,
                voice_config_file=str(settings.voice_config_file or "./logs/voice-service.json"),
                repo_root=REPO_ROOT,
                jellyfin_client=jellyfin,
            )
            if request_generation is not None and not await _is_play_request_current(request_generation):
                return
            await voice.set_avatar(str(path) if path is not None else "")
        except asyncio.CancelledError:
            return
        except Exception as exc:
            logger.debug("dynamic cover avatar update skipped: %s", type(exc).__name__)

    try:
        _dynamic_avatar_task = asyncio.create_task(_worker())
    except RuntimeError:
        pass


def _schedule_restore_static_avatar() -> None:
    global _dynamic_avatar_task
    if not settings.ts3_dynamic_cover_avatar:
        return
    if _dynamic_avatar_task is not None and not _dynamic_avatar_task.done():
        _dynamic_avatar_task.cancel()

    async def _worker() -> None:
        try:
            await voice.set_avatar("")
        except asyncio.CancelledError:
            return
        except Exception:
            pass

    try:
        _dynamic_avatar_task = asyncio.create_task(_worker())
    except RuntimeError:
        pass


_ncm_autowire_task: asyncio.Task[None] | None = None


async def _auto_wire_ncm_api_worker() -> None:
    """Auto-wire ``http://ncm-api:3000/`` when Compose ``--profile netease`` is active."""
    delays = (0.0, 1.5, 1.5, 2.0, 2.0, 3.0, 3.0, 3.0)
    for idx, delay in enumerate(delays):
        if delay > 0:
            try:
                await asyncio.sleep(delay)
            except asyncio.CancelledError:
                return
        if not should_attempt_ncm_auto_wire():
            return
        if not await asyncio.to_thread(_can_resolve_host, "ncm-api", 3000):
            # No `ncm-api` container on this network; stop immediately.
            return
        detected = await probe_docker_ncm_api(timeout=2.0)
        if not detected:
            continue
        session = new_session()
        try:
            row = session.get(AppSetting, "backend.netease_api_base")
            if row is not None:
                try:
                    current_val = str(json.loads(row.value) or "").strip().rstrip("/")
                except Exception:
                    current_val = ""
                if current_val not in DEFAULT_NETEASE_API_BASES:
                    return
                row.value = json.dumps(detected, ensure_ascii=False)
            else:
                session.add(AppSetting(key="backend.netease_api_base", value=json.dumps(detected, ensure_ascii=False)))
            session.commit()
        except Exception as exc:
            logger.debug("ncm-api auto-wire DB persist skipped: %s", exc)
            return
        finally:
            session.close()
        settings.netease_api_base = detected
        netease._base = detected.rstrip("/")
        logger.info("Auto-wired bundled NetEase Cloud Music API at %s", detected)
        return


@app.on_event("startup")
async def _startup() -> None:
    global _levels_task
    global _chat_task
    global _main_loop
    global _ncm_autowire_task
    create_db_and_tables()
    _load_bilibili_playwright_fallback_flag()

    bootstrap_session = new_session()
    try:
        ensure_persisted_cookie_key(bootstrap_session)
        initialize_admin(bootstrap_session)
        initialize_runtime_settings(bootstrap_session)
    finally:
        bootstrap_session.close()

    await _reconcile_levels_service()

    netease._base = settings.netease_api_base.rstrip("/")
    _sync_provider_runtime_configs()
    _load_persisted_provider_sessions()

    _main_loop = asyncio.get_running_loop()
    if should_attempt_ncm_auto_wire() and get_sqlite_db_path() != ":memory:":
        if _ncm_autowire_task is None or _ncm_autowire_task.done():
            _ncm_autowire_task = asyncio.create_task(_auto_wire_ncm_api_worker())
    qq_managed_session.start()
    session = new_session()
    try:
        row = session.get(Secret, "voice_volume")
        if row and row.value:
            try:
                await voice.set_volume(int(row.value))
            except Exception:
                pass
    finally:
        session.close()

    _schedule_ts_description_update()

    if _chat_task is None or _chat_task.done():
        _chat_task = asyncio.create_task(_chat_command_worker())

    global _startup_resume_task
    if settings.auto_resume_queue_on_startup and (_startup_resume_task is None or _startup_resume_task.done()):
        _startup_resume_task = asyncio.create_task(_auto_resume_queue_worker())


@app.on_event("shutdown")
async def _shutdown() -> None:
    global _levels_task, _startup_resume_task, _dynamic_avatar_task, _ncm_autowire_task
    qq_managed_session.stop()
    _cancel_sleep_timer(broadcast=False)
    if _ncm_autowire_task is not None:
        _ncm_autowire_task.cancel()
        _ncm_autowire_task = None
    if _dynamic_avatar_task is not None:
        _dynamic_avatar_task.cancel()
        _dynamic_avatar_task = None
    if _startup_resume_task is not None:
        _startup_resume_task.cancel()
        _startup_resume_task = None
    pos_s = await _current_playback_elapsed_s()
    try:
        await asyncio.wait_for(jellyfin.report_track_stop(position_s=pos_s), timeout=3.0)
    except (asyncio.TimeoutError, Exception):
        pass
    pending_jf = list(_jellyfin_report_tasks)
    for task in pending_jf:
        task.cancel()
    if pending_jf:
        await asyncio.gather(*pending_jf, return_exceptions=True)
    _jellyfin_report_tasks.clear()
    if _levels_task is not None:
        _levels_task.cancel()
        try:
            await _levels_task
        except asyncio.CancelledError:
            pass
        _levels_task = None
    global _chat_task
    if _chat_task is not None:
        _chat_task.cancel()
        _chat_task = None
    pending = list(_bilibili_chat_tasks)
    if pending:
        await _invalidate_play_requests()
    for task in pending:
        task.cancel()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)
    _bilibili_chat_tasks.clear()
    retry_task = _cancel_auto_play_retry()
    if retry_task is not None:
        await asyncio.gather(retry_task, return_exceptions=True)
    await close_all_bilibili_qr_sessions()
    await close_qqmusic_http_pool()
    await voice.close()


async def _set_now_playing_queue_item(
    item_id: int | None,
    source_url: str = "",
    *,
    track_id: str = "",
    duration_ms: int | None = None,
    artist: str = "",
    album: str = "",
    artwork_url: str = "",
) -> None:
    global _current_queue_item_id, _current_track_id, _current_source_url, _play_started_at, _paused_at, _auto_paused_by_voice, _paused_total_s, _current_duration_ms
    global _current_artist, _current_album, _current_artwork_url
    async with _playback_lock:
        _current_queue_item_id = item_id
        _current_track_id = (track_id or "").strip() if item_id is not None else ""
        _current_source_url = (source_url or "").strip()
        _auto_paused_by_voice = False

        if item_id is None:
            _play_started_at = None
            _paused_at = None
            _paused_total_s = 0.0
            _current_duration_ms = 0
            _current_artist = ""
            _current_album = ""
            _current_artwork_url = ""
        else:
            _play_started_at = time.monotonic()
            _paused_at = None
            _paused_total_s = 0.0
            _current_duration_ms = int(duration_ms or 0)
            _current_artist = (artist or "").strip()
            _current_album = (album or "").strip()
            _current_artwork_url = (artwork_url or "").strip()

    _schedule_ts_description_update()


async def _current_playback_elapsed_s() -> float | None:
    async with _playback_lock:
        if _play_started_at is None:
            return None
        pos = _resolve_playback_position_s(
            now_s=time.monotonic(),
            started_at=_play_started_at,
            paused_at=_paused_at,
            paused_total_s=_paused_total_s,
        )
        if _current_duration_ms > 0:
            pos = min(pos, _current_duration_ms / 1000.0)
        return pos


async def _build_ts_description(*, queue_preview: int = 5) -> str:
    # Snapshot playback state under lock
    async with _playback_lock:
        cur_id = _current_queue_item_id
        paused = _play_started_at is not None and _paused_at is not None

    lines: list[str] = []
    title_lines = _split_env_multiline(settings.voice_description_title)
    intro_lines = _split_env_multiline(settings.voice_description_intro)
    if title_lines:
        lines.extend(title_lines)
        lines.append("")

    session = new_session()
    try:
        if cur_id:
            cur = session.get(QueueItem, int(cur_id))
            if cur:
                t = (cur.title or "").strip()
                a = (cur.artist or "").strip()
                state = "暂停" if paused else "正在播放"
                if a:
                    lines.append(f"{state}: {t} - {a}")
                else:
                    lines.append(f"{state}: {t}")
            else:
                lines.append("正在播放: (未知)")

            q = (
                select(QueueItem)
                .where(queue_rank >= (cur.sort_rank if cur and cur.sort_rank is not None else int(cur_id)))
                .order_by(queue_rank)
                .limit(int(queue_preview))
            )
            rows = session.execute(q).scalars().all()
        else:
            lines.append("状态: 空闲")
            q = select(QueueItem).order_by(queue_rank).limit(int(queue_preview))
            rows = session.execute(q).scalars().all()

        if rows:
            lines.append("队列:")
            for i, r in enumerate(rows, 1):
                t = (r.title or "").strip()
                a = (r.artist or "").strip()
                if a:
                    lines.append(f"{i}. {t} - {a}")
                else:
                    lines.append(f"{i}. {t}")
        else:
            lines.append("队列: 空")
    finally:
        session.close()

    if intro_lines:
        lines.append("")
        lines.extend(intro_lines)

    desc = "\n".join(lines).strip()
    if len(desc) > 700:
        desc = desc[:700]
    return desc


def _schedule_ts_description_update() -> None:
    global _ts_desc_task, _ts_desc_requested
    _broadcast_sse("queue")
    if not settings.ts_description_sync_enabled:
        return

    _ts_desc_requested = True

    def _ensure_task() -> None:
        global _ts_desc_task
        if _ts_desc_task is None or _ts_desc_task.done():
            _ts_desc_task = asyncio.create_task(_ts_desc_worker())

    try:
        asyncio.get_running_loop()
        _ensure_task()
    except RuntimeError:
        # Called from a threadpool (sync FastAPI endpoints).
        if _main_loop is not None:
            _main_loop.call_soon_threadsafe(_ensure_task)


async def _ts_desc_worker() -> None:
    global _ts_desc_requested, _ts_desc_last_sent_at

    # Debounce bursts into one update.
    while _ts_desc_requested:
        _ts_desc_requested = False
        await asyncio.sleep(0.8)
        if _ts_desc_requested:
            continue

        # Rate limit: avoid spamming TS3 with clientupdate.
        now = time.time()
        if now - _ts_desc_last_sent_at < 3.0:
            await asyncio.sleep(3.0 - (now - _ts_desc_last_sent_at))

        try:
            desc = await _build_ts_description(queue_preview=5)
            await voice.set_client_description(desc)
            _ts_desc_last_sent_at = time.time()
        except Exception:
            pass


async def _take_now_playing_if_match(*, source_url: str) -> int | None:
    """If current playing source_url matches, clear it and return queue item id."""
    global _current_queue_item_id, _current_track_id, _current_source_url, _play_started_at, _paused_at, _auto_paused_by_voice, _paused_total_s, _current_duration_ms
    global _current_artist, _current_album, _current_artwork_url, _last_taken_elapsed_s, _last_taken_duration_ms
    src = (source_url or "").strip()
    async with _playback_lock:
        if _paused_at is not None and not _auto_paused_by_voice:
            return None
        if not _current_queue_item_id:
            return None
        if not _current_source_url:
            return None
        if src != _current_source_url:
            return None
        elapsed_s: float | None = None
        if _play_started_at is not None:
            elapsed_s = _resolve_playback_position_s(
                now_s=time.monotonic(),
                started_at=_play_started_at,
                paused_at=_paused_at,
                paused_total_s=_paused_total_s,
            )
            if _current_duration_ms > 0:
                elapsed_s = min(elapsed_s, _current_duration_ms / 1000.0)
        _last_taken_elapsed_s = elapsed_s
        _last_taken_duration_ms = int(_current_duration_ms or 0)
        item_id = _current_queue_item_id
        _current_queue_item_id = None
        _current_track_id = ""
        _current_source_url = ""
        _play_started_at = None
        _paused_at = None
        _auto_paused_by_voice = False
        _paused_total_s = 0.0
        _current_duration_ms = 0
        _current_artist = ""
        _current_album = ""
        _current_artwork_url = ""
        return item_id


def _cancel_auto_play_retry() -> asyncio.Task[None] | None:
    global _auto_play_retry_task, _recovery_state
    task = _auto_play_retry_task
    if task is not None and task is not asyncio.current_task():
        _auto_play_retry_task = None
        _recovery_state = None
        task.cancel()
        return task
    return None


def _recovery_status_payload() -> dict:
    active = _auto_play_retry_task is not None and not _auto_play_retry_task.done()
    return {**(_recovery_state or {}), "pending": True} if active else {"pending": False}


def _recovery_target_item_id() -> int | None:
    value = (_recovery_state or {}).get("target_id") if _recovery_status_payload()["pending"] else None
    return int(value) if isinstance(value, int) else None



async def _begin_play_request(item_id: int | None = None) -> int:
    global _play_request_generation, _pending_queue_item_id, _pending_play_request_generation
    _cancel_auto_play_retry()
    async with _playback_lock:
        _play_request_generation += 1
        _pending_queue_item_id = item_id
        _pending_play_request_generation = _play_request_generation
        return _play_request_generation



async def _invalidate_play_requests() -> int:
    global _play_request_generation, _pending_queue_item_id, _pending_play_request_generation
    _cancel_auto_play_retry()
    async with _playback_lock:
        _play_request_generation += 1
        _pending_queue_item_id = None
        _pending_play_request_generation = None
        return _play_request_generation



async def _is_play_request_current(request_generation: int) -> bool:
    async with _playback_lock:
        return request_generation == _play_request_generation


async def _clear_pending_play_request(*, request_generation: int) -> bool:
    global _pending_queue_item_id, _pending_play_request_generation
    async with _playback_lock:
        if _pending_play_request_generation != request_generation:
            return False
        _pending_queue_item_id = None
        _pending_play_request_generation = None
        return True


def _get_bilibili_duration_limit_ms() -> int | None:
    limit_minutes = int(getattr(settings, "bilibili_max_duration_minutes", 0) or 0)
    if limit_minutes <= 0:
        return None
    return limit_minutes * 60 * 1000


def _ensure_bilibili_duration_allowed(duration_ms: int | None, *, video_id: str, title: str = "") -> None:
    limit_ms = _get_bilibili_duration_limit_ms()
    resolved_duration_ms = _coerce_positive_int(duration_ms)
    if limit_ms is None or resolved_duration_ms is None or resolved_duration_ms <= limit_ms:
        return

    actual_minutes = math.ceil(resolved_duration_ms / 60000)
    limit_minutes = math.ceil(limit_ms / 60000)
    label = (title or video_id).strip() or video_id
    raise HTTPException(
        status_code=400,
        detail=f"B站视频时长过长，已拒绝播放: {label} ({actual_minutes} 分钟，超过 {limit_minutes} 分钟上限)",
    )


async def _mark_playback_paused(*, auto: bool = False) -> None:
    global _paused_at, _auto_paused_by_voice
    async with _playback_lock:
        if _play_started_at is None:
            return
        if auto:
            _auto_paused_by_voice = True
        else:
            _auto_paused_by_voice = False
        if _paused_at is not None:
            return
        _paused_at = time.monotonic()

    _schedule_ts_description_update()


async def _mark_playback_resumed() -> None:
    global _paused_at, _auto_paused_by_voice, _paused_total_s
    async with _playback_lock:
        _auto_paused_by_voice = False
        if _play_started_at is None:
            return
        if _paused_at is None:
            return
        _paused_total_s += max(0.0, time.monotonic() - _paused_at)
        _paused_at = None

    _schedule_ts_description_update()


async def _mark_playback_seeked(position_s: float) -> None:
    global _play_started_at, _paused_at, _paused_total_s
    target = max(0.0, float(position_s))
    now = time.monotonic()
    async with _playback_lock:
        if _current_queue_item_id is None or not _current_source_url:
            return
        _play_started_at = now - target
        _paused_total_s = 0.0
        if _paused_at is not None:
            _paused_at = now

    _schedule_ts_description_update()


def _resolve_playback_position_s(*, now_s: float, started_at: float, paused_at: float | None, paused_total_s: float) -> float:
    if paused_at is not None:
        pos = paused_at - started_at - paused_total_s
    else:
        pos = now_s - started_at - paused_total_s
    return max(0.0, pos)


async def _hydrate_bilibili_track_metadata(
    *,
    video_id: str,
    title: str,
    artist: str = "",
    album: str = "",
    artwork_url: str = "",
    duration_ms: int | None = None,
) -> tuple[int | None, str, str, str]:
    resolved_duration_ms = _coerce_positive_int(duration_ms)
    resolved_artist = (artist or "").strip()
    resolved_album = (album or "").strip()
    resolved_artwork_url = (artwork_url or "").strip()

    if (
        resolved_duration_ms is None
        or not resolved_artist
        or not resolved_album
        or not resolved_artwork_url
    ):
        metadata = await _extract_bilibili_video_info(video_id)
        if resolved_duration_ms is None:
            resolved_duration_ms = _coerce_positive_int((metadata or {}).get("duration_ms"))
        if not resolved_artist:
            resolved_artist = str((metadata or {}).get("artist") or "").strip()
        if not resolved_album:
            resolved_album = str((metadata or {}).get("album") or "").strip()
        if not resolved_artwork_url:
            resolved_artwork_url = str((metadata or {}).get("artwork_url") or "").strip()

    _ensure_bilibili_duration_allowed(resolved_duration_ms, video_id=video_id, title=title)
    return resolved_duration_ms, resolved_artist, resolved_album, resolved_artwork_url


async def _play_queue_item_internal(item_id: int, *, requested_by: str) -> bool:
    if requested_by != "auto":
        _rapid_finish_timestamps.clear()
    session = new_session()
    play_request_generation: int | None = None
    try:
        item = session.get(QueueItem, item_id)
        if not item:
            return False
        play_request_generation = await _begin_play_request(int(item.id))

        notice = ""
        duration_ms: int | None = item.duration
        artist = str(item.artist or "")
        album = str(item.album or "")
        artwork_url = str(item.cover_url or "")
        source_url = str(item.source_url or "")
        playback_source_url = source_url
        if item.track_id.startswith("netease:"):
            cookie = _get_admin_cookie(session)
            song_id = item.track_id.split(":", 1)[1]
            quality_level = _extract_netease_queue_level(source_url)
            playback_source_url, _trial, notice, duration_ms, artist, album, artwork_url = await _resolve_netease_playback_payload(
                song_id=song_id,
                cookie=cookie,
                title=str(item.title or ""),
                artist=artist,
                album=album,
                artwork_url=artwork_url,
                duration_ms=duration_ms,
                quality_level=quality_level,
            )

            if not await _is_play_request_current(play_request_generation):
                return True

            item.source_url = _encode_netease_queue_source(quality_level, playback_source_url)
            item.album = album
            item.duration = duration_ms
            item.cover_url = artwork_url
            if artist:
                item.artist = artist

            session.add(item)
            session.commit()
        elif item.track_id.startswith("bilibili:"):
            video_id = item.track_id.split(":", 1)[1]
            duration_ms, artist, album, artwork_url = await _hydrate_bilibili_track_metadata(
                video_id=video_id,
                title=str(item.title or ""),
                artist=artist,
                album=album,
                artwork_url=artwork_url,
                duration_ms=duration_ms,
            )

            if not await _is_play_request_current(play_request_generation):
                return True

            playback_source_url, duration_ms, artist, album, artwork_url = await _resolve_bilibili_playback_payload(
                video_id=video_id,
                artist=artist,
                album=album,
                artwork_url=artwork_url,
                duration_ms=duration_ms,
            )

            if not await _is_play_request_current(play_request_generation):
                return True

            item.source_url = playback_source_url
            item.album = album
            item.duration = duration_ms
            item.cover_url = artwork_url
            if artist:
                item.artist = artist

            session.add(item)
            session.commit()
        elif item.track_id.startswith("qqmusic:"):
            cookie = _get_admin_qqmusic_cookie(session)
            qqmusic.set_cookie(cookie)
            # QQ playback links expire. Refresh on every play/repeat, keeping
            # the quality encoded by the filename of existing queue entries.
            quality = qqmusic_queue_quality(source_url)
            playback_source_url = await qqmusic.get_music_url_simple(item.track_id.split(":", 1)[1], quality)
            if not await _is_play_request_current(play_request_generation):
                return True
            if not playback_source_url:
                raise HTTPException(status_code=404, detail="无法获取 QQ 音乐播放链接")
            item.source_url = encode_qqmusic_source(quality, playback_source_url)
            session.commit()
        elif item.track_id.startswith("ytdlp:"):
            try:
                resolved = await _resolve_ytdlp_playback_async(source_url)
            except UniversalSourceError as exc:
                raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
            if not await _is_play_request_current(play_request_generation):
                return True
            playback_source_url = resolved.playback_target
            meta = resolved.metadata or {}
            if meta.get("duration_ms") and not duration_ms:
                duration_ms = _coerce_positive_int(meta.get("duration_ms"))
            if meta.get("artist") and not artist:
                artist = str(meta["artist"])
            if meta.get("album") and not album:
                album = str(meta["album"])
            if meta.get("cover_url") and not artwork_url:
                artwork_url = str(meta["cover_url"])
            item.source_url = encode_ytdlp_source(resolved.webpage_url, resolved.cached_path)
            item.album = album
            item.duration = duration_ms
            item.cover_url = artwork_url
            if artist:
                item.artist = artist
            session.add(item)
            session.commit()
        elif item.track_id.startswith("local:"):
            try:
                local_root = resolve_local_root(settings.local_music_dir, REPO_ROOT)
                local_path = resolve_local_playback_path(local_root, source_url)
            except UniversalSourceError as exc:
                raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
            playback_source_url = str(local_path)
            item.source_url = playback_source_url
        elif item.track_id.startswith("url:"):
            try:
                playback_source_url = await asyncio.to_thread(
                    validate_http_url,
                    source_url,
                    allow_private=bool(settings.direct_url_allow_private),
                )
            except UniversalSourceError as exc:
                raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
            item.source_url = playback_source_url
        elif item.track_id.startswith("upload:"):
            uid = extract_upload_id(item.track_id)
            rec = upload_media.get_record(uid) if uid else None
            if not rec:
                raise HTTPException(status_code=404, detail="临时上传音频文件不存在或已清理")
            playback_source_url = str(rec["file_path"])
            item.source_url = ""
            session.commit()
            upload_media.mark_played(item.track_id)
        elif item.track_id.startswith("jellyfin:"):
            if not jellyfin.enabled:
                raise HTTPException(status_code=400, detail="Jellyfin 音源未启用")
            jf_item_id = item.track_id.split(":", 1)[1]
            try:
                playback_source_url = await jellyfin.get_song_url(jf_item_id)
            except JellyfinError as exc:
                raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
            except Exception as exc:
                raise HTTPException(status_code=502, detail=describe_jellyfin_error(exc)) from exc
            if not await _is_play_request_current(play_request_generation):
                return True
            item.source_url = ""
            session.commit()
        elif item.track_id.startswith("kugou:"):
            if not settings.kugou_enabled:
                raise HTTPException(status_code=400, detail="酷狗音乐音源未启用")
            kg_song_id = item.track_id.split(":", 1)[1]
            try:
                playback_source_url = await kugou.get_song_url(kg_song_id)
            except KugouError as exc:
                raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
            except Exception as exc:
                raise HTTPException(status_code=502, detail=f"酷狗播放链接获取失败: {exc}") from exc
            if not await _is_play_request_current(play_request_generation):
                return True
            item.source_url = playback_source_url
            session.commit()
        else:
            try:
                playback_source_url = await asyncio.to_thread(
                    validate_http_url,
                    playback_source_url,
                    allow_private=bool(settings.direct_url_allow_private),
                )
            except UniversalSourceError as exc:
                raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
            item.source_url = playback_source_url

        await _start_resolved_queue_item(
            session, item, source_url=playback_source_url, requested_by=requested_by,
            notice=notice, request_generation=play_request_generation,
        )
        return True
    finally:
        if play_request_generation is not None:
            await _clear_pending_play_request(request_generation=play_request_generation)
        session.close()


async def _start_resolved_queue_item(
    session: Session, item: QueueItem, *, source_url: str, requested_by: str,
    request_generation: int, notice: str = "",
) -> None:
    global _pending_queue_item_id
    async with _playback_lock:
        if request_generation != _play_request_generation:
            return
        _pending_queue_item_id = int(item.id)
    if _shuffle_enabled:
        _sync_shuffle_queue(session, cursor_id=int(item.id))
    prev_pos_s = await _current_playback_elapsed_s()
    await _set_now_playing_queue_item(
        int(item.id), source_url, track_id=str(item.track_id or ""), duration_ms=item.duration,
        artist=str(item.artist or ""), album=str(item.album or ""), artwork_url=str(item.cover_url or ""),
    )
    if not await _is_play_request_current(request_generation):
        return
    try:
        source_tag = str(item.track_id or "").split(":", 1)[0] if ":" in str(item.track_id or "") else "netease"
        duration_s = float(item.duration) / 1000.0 if (item.duration and int(item.duration) > 0) else 0.0
        effective_notice = notice if settings.chat_announce_enabled else ""
        await voice.play(
            source_url=source_url,
            title=item.title,
            requested_by=requested_by,
            notice=effective_notice,
            artist=str(item.artist or ""),
            album=str(item.album or ""),
            artwork_url=str(item.cover_url or ""),
            duration_s=duration_s,
            source=source_tag,
        )
    except Exception:
        if await _is_play_request_current(request_generation):
            await _take_now_playing_if_match(source_url=source_url)
        raise
    if not await _is_play_request_current(request_generation):
        return
    _schedule_dynamic_cover_avatar(
        track_id=str(item.track_id or ""),
        cover_url=str(item.cover_url or ""),
        request_generation=request_generation,
    )
    _broadcast_sse("status", {"reason": "play", "track_id": int(item.id)})
    if item.track_id.startswith("jellyfin:"):
        _fire_jellyfin_report(jellyfin.report_track_start(item.track_id.split(":", 1)[1], prev_position_s=prev_pos_s))
    else:
        _fire_jellyfin_report(jellyfin.report_track_stop(position_s=prev_pos_s))
    history_source_url = source_url
    if item.track_id.startswith(("jellyfin:", "upload:")) or has_api_key_param(source_url):
        history_source_url = ""
    elif item.track_id.startswith("ytdlp:"):
        webpage_url, _ = split_ytdlp_source(str(item.source_url or ""))
        history_source_url = "" if _is_local_cache_or_fs_path(webpage_url) else webpage_url
    elif item.track_id.startswith("bilibili:") and _is_local_cache_or_fs_path(source_url):
        history_source_url = ""
    elif item.track_id.startswith("local:"):
        local_root = resolve_local_root(settings.local_music_dir, REPO_ROOT)
        history_source_url = _sanitize_local_source_url(str(source_url or ""), local_root)
    session.add(HistoryItem(
        track_id=item.track_id, title=item.title, artist=item.artist, album=item.album,
        duration=item.duration, cover_url=item.cover_url, source_url=history_source_url, requested_by=requested_by,
    ))
    session.commit()
    radio_controller.record_played(str(item.track_id or ""), str(item.title or ""), str(item.artist or ""))
    radio_controller.reset_failures()


async def _delete_queue_item(item_id: int) -> int | None:
    global _shuffle_queue, _current_shuffle_index
    _deferred_queue_item_ids.discard(item_id)

    removed_track_id: str | None = None
    session = new_session()
    try:
        row = session.get(QueueItem, item_id)
        removed_rank = None if row is None else (row.id if row.sort_rank is None else row.sort_rank)
        if row is not None:
            removed_track_id = str(row.track_id or "")
            session.delete(row)
            session.commit()
            
            # Update shuffle queue if item was in it
            if _shuffle_enabled and item_id in _shuffle_queue:
                removed_index = _shuffle_queue.index(item_id)
                _shuffle_queue.remove(item_id)
                
                # Adjust current shuffle index if necessary
                if removed_index <= _current_shuffle_index:
                    # The next item shifts into the removed item's slot. A
                    # current index of -1 makes auto-play select that slot.
                    _current_shuffle_index = max(-1, _current_shuffle_index - 1)
    finally:
        session.close()

    if removed_track_id and removed_track_id.startswith("upload:"):
        _cleanup_unreferenced_uploads(force_track_ids={removed_track_id})
    _schedule_ts_description_update()
    if removed_rank is not None:
        _broadcast_sse("queue", {"reason": "removed", "item_id": item_id})
    return removed_rank



async def _clear_queue_internal(session: Session) -> dict:
    global _shuffle_queue, _current_shuffle_index

    removed_count = int(session.execute(select(func.count(QueueItem.id))).scalar() or 0)
    session.execute(delete(QueueItem))
    session.commit()

    _shuffle_queue = []
    _current_shuffle_index = -1
    _deferred_queue_item_ids.clear()
    pos_s = await _current_playback_elapsed_s()
    await _invalidate_play_requests()
    await _set_now_playing_queue_item(None)
    _fire_jellyfin_report(jellyfin.report_track_stop(position_s=pos_s))

    playback_stopped = False
    try:
        await voice.stop()
        playback_stopped = True
    except Exception:
        pass

    try:
        known_uploads = {str(item["track_id"]) for item in upload_media.list_items() if item.get("track_id")}
        if known_uploads:
            upload_media.cleanup_unreferenced(set(), force_track_ids=known_uploads)
    except Exception:
        pass
    _schedule_ts_description_update()
    return {"ok": True, "removed_count": removed_count, "playback_stopped": playback_stopped}



# Alias for backward compatibility
_remove_queue_item_internal = _delete_queue_item


def _sync_shuffle_queue(session: Session, *, cursor_id: int | None = None) -> None:
    global _current_shuffle_index, _shuffle_queue

    queued_ids = list(session.execute(select(QueueItem.id).order_by(queue_rank)).scalars())
    queued_id_set = set(queued_ids)
    old_index = _shuffle_queue.index(cursor_id) if cursor_id in _shuffle_queue else _current_shuffle_index
    surviving_prefix = [item_id for item_id in _shuffle_queue[:old_index + 1] if item_id in queued_id_set]
    _shuffle_queue[:] = [item_id for item_id in _shuffle_queue if item_id in queued_id_set]
    _current_shuffle_index = len(surviving_prefix) - 1
    missing_ids = [item_id for item_id in queued_ids if item_id not in _shuffle_queue]
    random.shuffle(missing_ids)
    _shuffle_queue.extend(missing_ids)
    if cursor_id in _shuffle_queue:
        _current_shuffle_index = _shuffle_queue.index(cursor_id)


def _select_next_queue_item(session: Session, *, cursor_id: int | None, removed_rank: int | None = None) -> int | None:
    if _shuffle_enabled:
        _sync_shuffle_queue(session, cursor_id=cursor_id)
        if not _shuffle_queue:
            return None
        next_index = _current_shuffle_index + 1
        if next_index >= len(_shuffle_queue):
            # In consuming modes the current entry has already been removed.
            # All remaining shuffled entries still need to be played once.
            if _repeat_mode == "all" or cursor_id not in _shuffle_queue:
                next_index = 0
            else:
                return None
        return _shuffle_queue[next_index]

    query = select(QueueItem.id).order_by(queue_rank).limit(1)
    rank = removed_rank
    if cursor_id is not None and rank is None:
        rank = item_rank(session, cursor_id)
    item_id = session.scalar(query.where(queue_rank > rank) if rank is not None else query)
    if item_id is None and _repeat_mode == "all":
        item_id = session.execute(query).scalar()
    return item_id


@dataclass
class _QueueRecovery:
    removed_cursor: tuple[int, int] | None = None
    preferred_item_id: int | None = None
    failed_item_id: int | None = None
    excluded_ids: set[int] = field(default_factory=set)
    requested_by: str = "auto"
    superseded: bool = False



async def _auto_play_next_from_queue(
    *, start_after_id: int | None = None, requested_by: str = "auto",
    recovery: _QueueRecovery | None = None,
) -> bool:
    if recovery is None:
        recovery = _QueueRecovery(requested_by=requested_by)
    requested_by = recovery.requested_by
    cursor_id = start_after_id if start_after_id is not None else _current_queue_item_id
    attempted_ids: set[int] = set()
    wrapped = False
    while True:
        if recovery is not None and recovery.preferred_item_id is not None:
            item_id = recovery.preferred_item_id
        else:
            with new_session() as session:
                removed = recovery.removed_cursor
                rank = removed[1] if removed and removed[0] == cursor_id else None
                item_id = _select_next_queue_item(session, cursor_id=cursor_id, removed_rank=rank)
        if item_id is None:
            # A retained failed entry may be before the normal consuming cursor.
            if _deferred_queue_item_ids and not wrapped:
                cursor_id, wrapped = None, True
                continue
            return False
        if item_id in attempted_ids:
            return False
        attempted_ids.add(item_id)
        if recovery is not None and item_id in recovery.excluded_ids:
            recovery.preferred_item_id = None
            cursor_id = item_id
            continue
        generation_before_play = _play_request_generation
        try:
            if await _play_queue_item_internal(item_id, requested_by=requested_by):
                return True
        except (HTTPException, httpx.HTTPError) as exc:
            if _play_request_generation != generation_before_play + 1:
                if recovery is not None:
                    recovery.superseded = True
                return False
            if not isinstance(exc, HTTPException) or exc.status_code not in (402, 403, 404, 410):
                if recovery is not None:
                    recovery.failed_item_id = item_id
                    recovery.preferred_item_id = item_id
                raise
            removed_rank = await _delete_queue_item(item_id)
            if removed_rank is not None:
                recovery.removed_cursor = (item_id, removed_rank)
            if settings.chat_announce_enabled:
                try:
                    await voice.send_notice(f"歌曲不可播放，已跳过并删除: #{item_id}", target_mode=2)
                except Exception:
                    pass
            if _play_request_generation != generation_before_play + 1:
                if recovery is not None:
                    recovery.superseded = True
                return False
        if recovery is not None:
            recovery.preferred_item_id = None
        cursor_id = item_id



def _serialize_queue_item(row: QueueItem) -> dict:
    track_id = str(row.track_id or "")
    source_url = _strip_netease_queue_meta(row.source_url) if track_id.startswith("netease:") else str(row.source_url or "")
    if track_id.startswith("qqmusic:"):
        source_url = strip_qqmusic_source(str(row.source_url or ""))
    track_ref = _build_track_reference(track_id)
    if track_id.startswith("ytdlp:") or source_url.startswith("ytdlp-ref|"):
        webpage_url, _ = split_ytdlp_source(str(row.source_url or ""))
        if _is_local_cache_or_fs_path(webpage_url):
            source_url = ""
        else:
            source_url = webpage_url
            if webpage_url:
                track_ref["webpage_url"] = webpage_url
    elif track_id.startswith("bilibili:"):
        if _is_local_cache_or_fs_path(source_url):
            source_url = ""
    elif track_id.startswith("url:") and source_url:
        track_ref["webpage_url"] = source_url
    elif track_id.startswith("local:"):
        local_root = resolve_local_root(settings.local_music_dir, REPO_ROOT)
        source_url = _sanitize_local_source_url(str(row.source_url or ""), local_root)
    if track_id.startswith(("jellyfin:", "upload:")) or has_api_key_param(str(source_url or "")):
        source_url = ""
        track_ref.pop("webpage_url", None)
    return {
        "id": row.id,
        "track_id": row.track_id,
        **track_ref,
        "title": row.title,
        "artist": row.artist,
        "album": row.album,
        "duration": row.duration / 1000.0 if row.duration else None,
        "artwork": row.cover_url,
        "source_url": source_url,
    }


def _build_track_reference(track_id: str) -> dict[str, object]:
    raw = str(track_id or "").strip()
    if not raw:
        return {"source": "unknown"}

    source, _, suffix = raw.partition(":")
    source = source.strip().lower() or "unknown"
    suffix = suffix.strip()

    payload: dict[str, object] = {"source": source}
    if source == "netease" and suffix:
        payload["song_id"] = suffix
    elif source == "qqmusic" and suffix:
        payload["song_mid"] = suffix
    elif source == "bilibili":
        part = part_ref(suffix)
        if part:
            return {**payload, "video_id": part.video, "page": part.page, "cid": part.cid, "webpage_url": part.url}
        video_id = _extract_bilibili_video_id(suffix or raw)
        if video_id:
            payload["video_id"] = video_id
            payload["webpage_url"] = _build_bilibili_video_url(video_id)
    return payload


def _serialize_history_item(row: HistoryItem) -> dict:
    track_id = str(row.track_id or "")
    source_url = str(row.source_url or "")
    track_ref = _build_track_reference(track_id)
    if track_id.startswith("ytdlp:") or source_url.startswith("ytdlp-ref|"):
        webpage_url, _ = split_ytdlp_source(source_url)
        if _is_local_cache_or_fs_path(webpage_url):
            source_url = ""
        else:
            source_url = webpage_url
            if webpage_url:
                track_ref["webpage_url"] = webpage_url
    elif track_id.startswith("bilibili:"):
        if _is_local_cache_or_fs_path(source_url):
            source_url = ""
    elif track_id.startswith("url:") and source_url:
        track_ref["webpage_url"] = source_url
    elif track_id.startswith("local:"):
        local_root = resolve_local_root(settings.local_music_dir, REPO_ROOT)
        source_url = _sanitize_local_source_url(source_url, local_root)
    if track_id.startswith(("jellyfin:", "upload:")) or has_api_key_param(source_url):
        source_url = ""
        track_ref.pop("webpage_url", None)
    return {
        "id": row.id,
        "played_at": row.played_at.isoformat(),
        "track_id": row.track_id,
        **track_ref,
        "title": row.title,
        "artist": row.artist,
        "album": row.album,
        "duration": row.duration / 1000.0 if row.duration else None,
        "artwork": row.cover_url,
        "source_url": source_url,
        "requested_by": row.requested_by,
    }


def _coerce_positive_int(value: object) -> int | None:
    try:
        parsed = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return parsed if parsed > 0 else None


def _coerce_non_negative_int(value: object) -> int | None:
    try:
        parsed = int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return parsed if parsed >= 0 else None


def _normalize_netease_quality_level(value: object, *, default: str = "auto", strict: bool = False) -> str:
    raw = str(value or "").strip().lower()
    if not raw:
        return default

    aliases = {
        "auto": "auto",
        "max": "auto",
        "highest": "auto",
        "standard": "standard",
        "higher": "higher",
        "exhigh": "exhigh",
        "lossless": "lossless",
        "hires": "hires",
        "hi-res": "hires",
        "jyeffect": "jyeffect",
        "sky": "sky",
        "dolby": "dolby",
        "jymaster": "jymaster",
        "master": "jymaster",
        "vivid": "vivid",
    }
    normalized = aliases.get(raw)
    if normalized is not None:
        return normalized

    if strict:
        supported = ", ".join(("auto",) + _NETEASE_QUALITY_LEVELS)
        raise HTTPException(status_code=400, detail=f"invalid netease level, supported: {supported}")
    return default


def _resolve_enqueue_quality(provider: str, value: str | None) -> str:
    if value is None:
        value = settings.netease_default_quality if provider == "netease" else settings.qqmusic_default_quality
    raw = str(value).strip().lower()
    if provider == "netease" and raw:
        return _normalize_netease_quality_level(raw, strict=True)
    if provider == "qqmusic" and raw in QQMUSIC_QUALITIES:
        return raw
    raise HTTPException(status_code=400, detail=f"invalid {provider} requested quality")


def _validate_quality_fields(provider: str, level: str | None, quality: str | None) -> None:
    if (provider != "netease" and level is not None) or (provider != "qqmusic" and quality is not None):
        raise HTTPException(status_code=400, detail="quality field does not match the requested source")


def _resolve_netease_request_level(level: str) -> str:
    normalized = _normalize_netease_quality_level(level, strict=True)
    if normalized == "auto":
        return "jymaster"
    return normalized


def _encode_netease_queue_source(level: str, source_url: str = "") -> str:
    normalized = _normalize_netease_quality_level(level, strict=False)
    resolved_source_url = str(source_url or "").strip()
    if normalized == "auto":
        return resolved_source_url
    if resolved_source_url:
        return f"{_NETEASE_QUEUE_META_PREFIX}{normalized}|{resolved_source_url}"
    return f"{_NETEASE_QUEUE_META_PREFIX}{normalized}"


def _encode_netease_queue_meta(level: str, source_url: str = "") -> str:
    # Keep the older helper name working while all call sites converge.
    return _encode_netease_queue_source(level, source_url)


def _extract_netease_queue_level(source_url: object) -> str:
    raw = str(source_url or "").strip()
    if raw.startswith(_NETEASE_QUEUE_META_PREFIX):
        level_raw, _, _rest = raw[len(_NETEASE_QUEUE_META_PREFIX) :].partition("|")
        return _normalize_netease_quality_level(level_raw, strict=False)
    return "auto"


def _strip_netease_queue_meta(source_url: object) -> str:
    raw = str(source_url or "").strip()
    if not raw.startswith(_NETEASE_QUEUE_META_PREFIX):
        return raw
    _level, sep, rest = raw[len(_NETEASE_QUEUE_META_PREFIX) :].partition("|")
    return rest.strip() if sep else ""


def _is_netease_queue_meta(source_url: object) -> bool:
    raw = str(source_url or "").strip()
    return raw.startswith(_NETEASE_QUEUE_META_PREFIX)


def _extract_netease_artist_names(song: dict) -> str:
    artists = (song.get("ar") or song.get("artists") or [])
    if not isinstance(artists, list):
        return ""
    names = [str((artist or {}).get("name") or "").strip() for artist in artists if isinstance(artist, dict)]
    return ", ".join([name for name in names if name])


def _extract_netease_album_fields(song: dict) -> tuple[str, str]:
    album = song.get("al") or song.get("album") or {}
    if isinstance(album, dict):
        return (
            str(album.get("name") or "").strip(),
            str(album.get("picUrl") or album.get("pic_url") or "").strip(),
        )
    if isinstance(album, str):
        return album.strip(), ""
    return "", ""


def _normalize_netease_song(song: dict) -> dict | None:
    song_id = str(song.get("id") or "").strip()
    if not song_id:
        return None

    album_name, artwork_url = _extract_netease_album_fields(song)
    duration_ms = _coerce_positive_int(song.get("dt") or song.get("duration"))
    return {
        "source": "netease",
        "track_id": f"netease:{song_id}",
        "song_id": song_id,
        "title": str(song.get("name") or song_id).strip(),
        "artist": _extract_netease_artist_names(song),
        "album": album_name,
        "duration_ms": duration_ms,
        "artwork_url": artwork_url,
    }


def _normalize_netease_search_items(data: dict) -> list[dict]:
    songs = (((data or {}).get("result") or {}).get("songs") or [])
    if not isinstance(songs, list):
        return []

    items: list[dict] = []
    for song in songs:
        if not isinstance(song, dict):
            continue
        normalized = _normalize_netease_song(song)
        if normalized is not None:
            items.append(normalized)
    return items


def _extract_qqmusic_artist_names(song: dict) -> str:
    artists = (song.get("singer") or song.get("artists") or [])
    if not isinstance(artists, list):
        return ""
    names = [str((artist or {}).get("name") or "").strip() for artist in artists if isinstance(artist, dict)]
    return ", ".join([name for name in names if name])


def _normalize_qqmusic_song(song: dict) -> dict | None:
    song_mid = str(song.get("mid") or song.get("songmid") or "").strip()
    if not song_mid:
        return None

    album = song.get("album") if isinstance(song.get("album"), dict) else {}
    album_mid = str((album or {}).get("mid") or song.get("albummid") or "").strip()
    album_name = str((album or {}).get("name") or song.get("albumname") or "").strip()
    interval = _coerce_positive_int(song.get("interval"))
    duration_ms = interval * 1000 if interval is not None else None
    artwork_url = qqmusic.get_song_cover_image(album_mid) if album_mid else ""

    return {
        "source": "qqmusic",
        "track_id": f"qqmusic:{song_mid}",
        "song_mid": song_mid,
        "title": str(song.get("name") or song.get("songname") or song.get("title") or song_mid).strip(),
        "artist": _extract_qqmusic_artist_names(song),
        "album": album_name,
        "album_mid": album_mid,
        "duration_ms": duration_ms,
        "artwork_url": artwork_url,
    }


def _normalize_qqmusic_search_items(songs: list[dict]) -> list[dict]:
    items: list[dict] = []
    for song in songs:
        if not isinstance(song, dict):
            continue
        normalized = _normalize_qqmusic_song(song)
        if normalized is not None:
            items.append(normalized)
    return items


def _get_bilibili_download_lock(video_id: str) -> asyncio.Lock:
    lock = _bilibili_download_locks.get(video_id)
    if lock is None:
        lock = asyncio.Lock()
        _bilibili_download_locks[video_id] = lock
    return lock


def _clean_bilibili_text(value: object) -> str:
    text = unescape(str(value or "")).strip()
    if not text:
        return ""
    text = _BILIBILI_TAG_RE.sub("", text)
    return " ".join(text.split())


def _normalize_bilibili_artwork_url(value: object) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    if raw.startswith("//"):
        return f"https:{raw}"
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw
    return f"https://{raw.lstrip('/')}"


def _normalize_bilibili_subtitle_url(value: object) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    if raw.startswith("//"):
        return f"https:{raw}"
    if raw.startswith("http://"):
        return f"https://{raw[len('http://'):]}"
    if raw.startswith("https://"):
        return raw
    return f"https://{raw.lstrip('/')}"


def _count_bilibili_cjk_chars(value: str) -> int:
    return len(_BILIBILI_CJK_CHAR_RE.findall(value or ""))


def _count_bilibili_latin_chars(value: str) -> int:
    return len(_BILIBILI_LATIN_CHAR_RE.findall(value or ""))


def _infer_bilibili_subtitle_preference(*values: object) -> str:
    text = " ".join(_clean_bilibili_text(value) for value in values if str(value or "").strip())
    if not text:
        return "neutral"

    latin_count = _count_bilibili_latin_chars(text)
    cjk_count = _count_bilibili_cjk_chars(text)

    if latin_count >= max(6, cjk_count * 2):
        return "english"
    if cjk_count >= max(2, latin_count):
        return "chinese"
    return "neutral"


def _classify_bilibili_subtitle_language(meta: dict) -> str:
    tokens = " ".join(
        str(meta.get(key) or "").strip()
        for key in ("lan", "lan_doc", "lang", "language")
    )
    lower_tokens = tokens.lower()

    if any(token in tokens for token in ("中英", "双语", "双語")) or "bilingual" in lower_tokens:
        return "bilingual"
    if any(token in tokens for token in ("英文", "英语", "英語")):
        return "english"
    if any(token in tokens for token in ("中文", "汉语", "漢語", "普通话", "普通話", "国语", "國語")):
        return "chinese"
    if re.search(r"(^|[^a-z])en([^a-z]|$)", lower_tokens) or "english" in lower_tokens:
        return "english"
    if re.search(r"(^|[^a-z])(zh|cn|cmn)([^a-z]|$)", lower_tokens) or "chinese" in lower_tokens:
        return "chinese"
    return "unknown"


def _classify_bilibili_subtitle_content_language(lines: list[LyricLine]) -> str:
    if not lines:
        return "unknown"

    sample = " ".join(line.text for line in lines[:12]).strip()
    if not sample:
        return "unknown"

    latin_count = _count_bilibili_latin_chars(sample)
    cjk_count = _count_bilibili_cjk_chars(sample)

    if latin_count >= max(8, cjk_count * 2):
        return "english"
    if cjk_count >= max(4, latin_count * 2):
        return "chinese"
    if latin_count > 0 and cjk_count > 0:
        return "mixed"
    return "unknown"


def _score_bilibili_subtitle_candidate(candidate: dict, preference: str) -> float:
    score = 0.0
    language_hint = str(candidate.get("language_hint") or "unknown")
    content_language = str(candidate.get("content_language") or "unknown")
    is_auto = bool(candidate.get("is_auto"))
    line_count = _coerce_non_negative_int(candidate.get("line_count")) or 0
    order_index = _coerce_non_negative_int(candidate.get("order_index")) or 0

    if preference == "english":
        if language_hint == "english":
            score += 70
        elif language_hint == "bilingual":
            score += 35
        elif language_hint == "chinese":
            score -= 25

        if content_language == "english":
            score += 120
        elif content_language == "mixed":
            score += 30
        elif content_language == "chinese":
            score -= 50
    elif preference == "chinese":
        if language_hint == "chinese":
            score += 70
        elif language_hint == "bilingual":
            score += 30
        elif language_hint == "english":
            score -= 15

        if content_language == "chinese":
            score += 100
        elif content_language == "mixed":
            score += 25
        elif content_language == "english":
            score -= 25
    else:
        if content_language in {"english", "chinese"}:
            score += 20
        elif content_language == "mixed":
            score += 10
        if language_hint in {"english", "chinese", "bilingual"}:
            score += 10

    if is_auto:
        score -= 3
    else:
        score += 6

    score += min(line_count, 240) / 40.0
    score -= order_index * 0.1
    return score


def _parse_bilibili_subtitle_body_to_lines(body: list[dict]) -> list[LyricLine]:
    lyrics: list[LyricLine] = []
    for entry in body:
        if not isinstance(entry, dict):
            continue

        text = _clean_bilibili_text(
            str(entry.get("content") or entry.get("subtitle") or entry.get("text") or "").replace("\n", " / ")
        )
        if not text:
            continue

        raw_time = entry.get("from")
        if raw_time is None:
            raw_time = entry.get("start")

        try:
            time_s = float(raw_time)
        except (TypeError, ValueError):
            continue

        if not math.isfinite(time_s) or time_s < 0:
            continue

        if lyrics and abs(lyrics[-1].time - time_s) < 0.001 and lyrics[-1].text == text:
            continue

        lyrics.append(LyricLine(time=time_s, text=text))

    lyrics.sort(key=lambda line: line.time)
    return lyrics


def _parse_bilibili_duration_ms(value: object) -> int | None:
    if isinstance(value, (int, float)):
        seconds = int(float(value))
        return seconds * 1000 if seconds > 0 else None

    raw = str(value or "").strip()
    if not raw:
        return None
    if raw.isdigit():
        seconds = int(raw)
        return seconds * 1000 if seconds > 0 else None

    parts = raw.split(":")
    try:
        numbers = [int(part) for part in parts]
    except ValueError:
        return None
    if not numbers:
        return None

    seconds = 0
    for number in numbers:
        seconds = seconds * 60 + number
    return seconds * 1000 if seconds > 0 else None


def _extract_bilibili_video_id(value: object) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    match = _BILIBILI_VIDEO_ID_RE.search(raw)
    if not match:
        return ""
    token = match.group(1)
    if token.lower().startswith("bv"):
        return f"BV{token[2:]}"
    if token.lower().startswith("av"):
        return token.lower()
    return token


def _build_bilibili_video_url(video_id: str) -> str:
    raw = (video_id or "").strip()
    part = part_ref(raw)
    if part:
        return part.url
    if raw.startswith("http://") or raw.startswith("https://"):
        return raw
    if raw.isdigit():
        raw = f"av{raw}"
    if raw.lower().startswith("av"):
        return f"https://www.bilibili.com/video/{raw.lower()}"
    if raw.lower().startswith("bv"):
        raw = f"BV{raw[2:]}"
    return f"https://www.bilibili.com/video/{raw}"


def _normalize_bilibili_search_item(item: dict) -> dict | None:
    video_id = _extract_bilibili_video_id(item.get("bvid") or item.get("arcurl") or item.get("aid"))
    if not video_id:
        return None

    aid = _coerce_positive_int(item.get("aid") or item.get("id"))
    normalized = {
        "source": "bilibili",
        "track_id": f"bilibili:{video_id}",
        "video_id": video_id,
        "title": _clean_bilibili_text(item.get("title")) or video_id,
        "artist": _clean_bilibili_text(item.get("author") or item.get("up_name") or ""),
        "album": _clean_bilibili_text(item.get("typename") or ""),
        "description": _clean_bilibili_text(item.get("description") or item.get("desc") or ""),
        "duration_ms": _parse_bilibili_duration_ms(item.get("duration")),
        "artwork_url": _normalize_bilibili_artwork_url(item.get("pic") or item.get("thumbnail")),
        "likes": _coerce_non_negative_int(item.get("like")),
        "favorites": _coerce_non_negative_int(item.get("favorites")),
        "coins": _coerce_non_negative_int(item.get("coins")),
        "webpage_url": _build_bilibili_video_url(video_id),
    }
    if aid is not None:
        normalized["id"] = aid
    return normalized


def _normalize_bilibili_search_items(items: list[dict]) -> list[dict]:
    normalized_items: list[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        normalized = _normalize_bilibili_search_item(item)
        if normalized is not None:
            normalized_items.append(normalized)
    return normalized_items


def _normalize_bilibili_video_info(info: dict, *, fallback_video_id: str = "") -> dict | None:
    if not isinstance(info, dict):
        return None

    video_id = _extract_bilibili_video_id(
        info.get("bvid")
        or info.get("webpage_url")
        or info.get("original_url")
        or fallback_video_id
        or info.get("id")
    )
    if not video_id:
        return None

    categories = info.get("categories") or []
    category = ""
    if isinstance(categories, list) and categories:
        category = _clean_bilibili_text(categories[0])

    return {
        "source": "bilibili",
        "track_id": f"bilibili:{video_id}",
        "video_id": video_id,
        "title": _clean_bilibili_text(info.get("title")) or video_id,
        "artist": _clean_bilibili_text(
            info.get("uploader") or info.get("channel") or info.get("artist") or info.get("creator") or ""
        ),
        "album": category,
        "duration_ms": _parse_bilibili_duration_ms(info.get("duration")),
        "artwork_url": _normalize_bilibili_artwork_url(info.get("thumbnail")),
        "webpage_url": str(info.get("webpage_url") or _build_bilibili_video_url(video_id)).strip(),
    }


def _build_bilibili_api_params(video_id: str) -> dict[str, object]:
    normalized_video_id = _extract_bilibili_video_id(video_id)
    if not normalized_video_id:
        raise HTTPException(status_code=400, detail="invalid bilibili video_id")

    if normalized_video_id.lower().startswith("av"):
        aid = _coerce_positive_int(normalized_video_id[2:])
        if aid is None:
            raise HTTPException(status_code=400, detail="invalid bilibili aid")
        return {"aid": aid}
    return {"bvid": normalized_video_id}


def _build_bilibili_request_cookies(cookie: str | None = None) -> dict[str, str]:
    cookies = cookie_string_to_dict(str(cookie or "").strip())
    if not cookies.get("buvid3"):
        cookies["buvid3"] = f"{uuid.uuid4()}infoc"
    return cookies


_bilibili_wbi_warning_lock = threading.Lock()
_bilibili_wbi_warning_at = 0.0


def _log_bilibili_wbi_failure(path: str, exc: Exception) -> None:
    """Rate-limit the warning: one per minute, debug for the rest."""
    global _bilibili_wbi_warning_at
    now = time.time()
    with _bilibili_wbi_warning_lock:
        should_warn = now - _bilibili_wbi_warning_at > 60.0
        if should_warn:
            _bilibili_wbi_warning_at = now
    if should_warn:
        logger.warning("bilibili wbi key fetch failed for %s: %s", path, exc)
    else:
        logger.debug("bilibili wbi key fetch failed for %s: %s", path, exc)


def _request_bilibili_api_sync(
    path: str,
    params: dict[str, object],
    *,
    referer: str = "https://www.bilibili.com/",
    cookie: str | None = None,
    sign: bool | None = None,
) -> dict:
    headers = dict(_BILIBILI_DEFAULT_HEADERS)
    headers["referer"] = referer
    cookies = _build_bilibili_request_cookies(cookie)

    if sign is None:
        sign = "/wbi/" in path
    if sign:
        try:
            keys = get_wbi_keys(headers=headers, cookies=cookies)
        except Exception as exc:
            # Signing is best effort: unsigned requests still work for some
            # endpoints and are better than failing the whole playback.
            _log_bilibili_wbi_failure(path, exc)
        else:
            params = sign_params(params, keys)

    try:
        with httpx.Client(timeout=20.0, follow_redirects=True, headers=headers, cookies=cookies) as client:
            resp = client.get(f"https://api.bilibili.com{path}", params=params)
            resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise bilibili_playback_error(exc, detail=f"bilibili api request failed: path={path}") from exc

    try:
        payload = resp.json()
    except ValueError as exc:
        raise BilibiliPlaybackError(detail=f"bilibili api returned invalid json: path={path}") from exc

    if int(payload.get("code") or 0) != 0:
        raise BilibiliPlaybackError(detail=f"bilibili api failed: path={path} code={payload.get('code')}")

    data = payload.get("data")
    if not isinstance(data, dict):
        raise BilibiliPlaybackError(detail=f"bilibili api returned invalid data: path={path}")
    return data


def _fetch_bilibili_view_sync(video_id: str, *, cookie: str | None = None) -> dict:
    params = _build_bilibili_api_params(video_id)
    return _request_bilibili_api_sync(
        "/x/web-interface/wbi/view",
        params,
        referer=_build_bilibili_video_url(video_id),
        cookie=cookie,
    )


def _fetch_bilibili_nav_sync(cookie: str | None = None) -> dict:
    headers = dict(_BILIBILI_DEFAULT_HEADERS)
    headers["referer"] = "https://www.bilibili.com/"
    cookies = _build_bilibili_request_cookies(cookie)
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True, headers=headers, cookies=cookies) as client:
            resp = client.get("https://api.bilibili.com/x/web-interface/nav")
            resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"bilibili nav request failed: {exc}") from exc

    try:
        payload = resp.json()
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="bilibili nav returned invalid json") from exc

    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        raise HTTPException(status_code=502, detail="bilibili nav returned invalid data")
    wbi_img = data.get("wbi_img")
    if isinstance(wbi_img, dict):
        remember_wbi_keys(wbi_img.get("img_url"), wbi_img.get("sub_url"))
    return data


_BILIBILI_COOKIE_PROBE_TTL_S = 120.0
_bilibili_cookie_probe_cache: dict[str, tuple[float, dict[str, object]]] = {}


def _bilibili_cookie_cache_key(cookie: str) -> str:
    return hashlib.sha256(cookie.encode("utf-8")).hexdigest()[:16]


def _request_bilibili_cookie_probe(cookie: str) -> dict[str, object]:
    """Ask nav whether the cookie still belongs to a logged-in account."""
    headers = dict(_BILIBILI_DEFAULT_HEADERS)
    headers["referer"] = "https://www.bilibili.com/"
    cookies = _build_bilibili_request_cookies(cookie)
    checked_at = int(time.time())
    try:
        with httpx.Client(timeout=10.0, follow_redirects=True, headers=headers, cookies=cookies) as client:
            resp = client.get("https://api.bilibili.com/x/web-interface/nav")
            resp.raise_for_status()
            payload = resp.json()
    except Exception as exc:
        logger.warning("bilibili cookie probe failed: %s", exc)
        return {"valid": False, "reason": "network_error", "checked_at": checked_at}

    if not isinstance(payload, dict):
        return {"valid": False, "reason": "invalid_response", "checked_at": checked_at}

    code = int(payload.get("code") or 0)
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    valid = code == 0 and bool(data.get("isLogin"))
    level_info = data.get("level_info") if isinstance(data.get("level_info"), dict) else {}
    return {
        "valid": valid,
        "reason": "" if valid else ("not_logged_in" if code in (0, -101) else f"code={code}"),
        "mid": data.get("mid"),
        "uname": data.get("uname") or "",
        "level": level_info.get("current_level"),
        "vip_status": int(data.get("vipStatus") or 0),
        "vip_due_date": int(data.get("vipDueDate") or 0),
        "checked_at": checked_at,
    }


def _probe_bilibili_cookie_status(cookie: str, *, force: bool = False) -> dict[str, object]:
    normalized = str(cookie or "").strip()
    if not normalized:
        return {"valid": False, "reason": "cookie_empty", "checked_at": int(time.time())}
    key = _bilibili_cookie_cache_key(normalized)
    now = time.time()
    if not force:
        cached = _bilibili_cookie_probe_cache.get(key)
        if cached is not None and cached[0] > now:
            return dict(cached[1])
    result = _request_bilibili_cookie_probe(normalized)
    _bilibili_cookie_probe_cache[key] = (now + _BILIBILI_COOKIE_PROBE_TTL_S, result)
    return dict(result)


def _resolve_bilibili_primary_cid(view_data: dict) -> int | None:
    cid = _coerce_positive_int(view_data.get("cid"))
    if cid is not None:
        return cid

    pages = view_data.get("pages") or []
    if isinstance(pages, list):
        for page in pages:
            if not isinstance(page, dict):
                continue
            cid = _coerce_positive_int(page.get("cid"))
            if cid is not None:
                return cid
    return None


def _normalize_bilibili_view_data(view_data: dict, *, fallback_video_id: str = "") -> dict | None:
    if not isinstance(view_data, dict):
        return None

    video_id = _extract_bilibili_video_id(view_data.get("bvid") or fallback_video_id)
    if not video_id:
        aid = _coerce_positive_int(view_data.get("aid"))
        if aid is not None:
            video_id = f"av{aid}"
    if not video_id:
        return None

    pages = view_data.get("pages") or []
    first_page = pages[0] if isinstance(pages, list) and pages and isinstance(pages[0], dict) else {}
    page_duration_s = _coerce_positive_int(first_page.get("duration"))
    total_duration_s = _coerce_positive_int(view_data.get("duration"))
    duration_ms = page_duration_s * 1000 if page_duration_s is not None else (
        total_duration_s * 1000 if total_duration_s is not None else None
    )

    owner = view_data.get("owner") if isinstance(view_data.get("owner"), dict) else {}
    category = _clean_bilibili_text(
        view_data.get("tname")
        or view_data.get("tname_v2")
        or view_data.get("parent_tname")
        or ""
    )

    return {
        "source": "bilibili",
        "track_id": f"bilibili:{video_id}",
        "video_id": video_id,
        "title": _clean_bilibili_text(view_data.get("title")) or video_id,
        "artist": _clean_bilibili_text((owner or {}).get("name") or ""),
        "album": category,
        "duration_ms": duration_ms,
        "artwork_url": _normalize_bilibili_artwork_url(view_data.get("pic")),
        "webpage_url": _build_bilibili_video_url(video_id),
    }


def _normalize_bilibili_view_summary(view_data: dict, *, fallback_video_id: str = "") -> dict | None:
    if not isinstance(view_data, dict):
        return None

    video_id = _extract_bilibili_video_id(view_data.get("bvid") or fallback_video_id)
    if not video_id:
        aid = _coerce_positive_int(view_data.get("aid"))
        if aid is not None:
            video_id = f"av{aid}"
    if not video_id:
        return None

    stat = view_data.get("stat") if isinstance(view_data.get("stat"), dict) else {}
    pages = view_data.get("pages") if isinstance(view_data.get("pages"), list) else []
    first_page = pages[0] if pages and isinstance(pages[0], dict) else {}
    page_duration_s = _coerce_positive_int(first_page.get("duration"))

    ugc = view_data.get("ugc_season") if isinstance(view_data.get("ugc_season"), dict) else {}
    season_id = _coerce_positive_int(ugc.get("id"))
    season_episodes = 0
    for section in ugc.get("sections") or []:
        if isinstance(section, dict):
            season_episodes += len(section.get("episodes") or [])

    return {
        "video_id": video_id,
        "description": _clean_bilibili_text(view_data.get("desc") or ""),
        "page_count": len(pages) if isinstance(view_data.get("pages"), list) else None,
        "page_duration_ms": page_duration_s * 1000 if page_duration_s else None,
        "season_id": season_id,
        "season_title": _clean_bilibili_text(ugc.get("title") or "") if season_id else "",
        "season_ep_count": season_episodes if season_id else None,
        "likes": _coerce_non_negative_int(stat.get("like")),
        "favorites": _coerce_non_negative_int(stat.get("favorite")),
        "coins": _coerce_non_negative_int(stat.get("coin")),
    }


async def _fetch_bilibili_view_summary(video_id: str) -> dict | None:
    normalized_video_id = _extract_bilibili_video_id(video_id)
    if not normalized_video_id:
        return None

    now = time.time()
    cached = _bilibili_view_summary_cache.get(normalized_video_id)
    if cached is not None and cached[0] > now:
        return dict(cached[1])

    async with _bilibili_view_summary_semaphore:
        now = time.time()
        cached = _bilibili_view_summary_cache.get(normalized_video_id)
        if cached is not None and cached[0] > now:
            return dict(cached[1])

        try:
            view_data = await asyncio.to_thread(_fetch_bilibili_view_sync, normalized_video_id)
            summary = _normalize_bilibili_view_summary(view_data, fallback_video_id=normalized_video_id)
        except HTTPException as exc:
            logger.warning("failed to fetch bilibili view summary for %s: %s", normalized_video_id, exc.detail)
            return None
        except Exception as exc:
            logger.warning("failed to fetch bilibili view summary for %s: %s", normalized_video_id, exc)
            return None

        if summary is None:
            return None

        _bilibili_view_summary_cache[normalized_video_id] = (
            time.time() + _BILIBILI_VIEW_SUMMARY_CACHE_TTL_S,
            dict(summary),
        )
        return summary


async def _enrich_bilibili_search_item(item: dict) -> dict:
    if not isinstance(item, dict):
        return item

    summary = await _fetch_bilibili_view_summary(str(item.get("video_id") or ""))
    if summary is None:
        return item

    enriched = dict(item)
    if summary.get("description"):
        enriched["description"] = summary["description"]
    for key in (
        "likes",
        "favorites",
        "coins",
        "page_count",
        "season_id",
        "season_title",
        "season_ep_count",
    ):
        value = summary.get(key)
        if value is not None:
            enriched[key] = value
    return enriched


async def _enrich_bilibili_search_items(items: list[dict]) -> list[dict]:
    if not items:
        return []
    return list(await asyncio.gather(*(_enrich_bilibili_search_item(item) for item in items)))


def _fetch_bilibili_playurl_sync(
    video_id: str,
    cid: int,
    *,
    dash: bool = False,
    cookie: str | None = None,
) -> dict:
    params = _build_bilibili_api_params(video_id)
    params.update({
        "cid": int(cid),
        "qn": 127,
        "fnver": 0,
        # 4048 = DASH + HDR + 4K + Dolby audio + Dolby vision + 8K + AV1.
        # Privilege bits the account does not own are ignored by the server.
        "fnval": 4048 if dash else 0,
        "fourk": 1,
    })
    return _request_bilibili_api_sync(
        "/x/player/playurl",
        params,
        referer=_build_bilibili_video_url(video_id),
        cookie=cookie,
        sign=False,
    )


def _fetch_bilibili_web_view_sync(video_id: str, *, cookie: str | None = None) -> dict:
    params = _build_bilibili_api_params(video_id)
    return _request_bilibili_api_sync(
        "/x/web-interface/view",
        params,
        referer=_build_bilibili_video_url(video_id),
        cookie=cookie,
    )


def _extract_bilibili_subtitle_catalog(player_data: dict) -> list[dict]:
    subtitle_data = player_data.get("subtitle") if isinstance(player_data.get("subtitle"), dict) else {}
    raw_subtitles = subtitle_data.get("subtitles") or subtitle_data.get("list") or []
    if not isinstance(raw_subtitles, list):
        return []

    subtitles: list[dict] = []
    for index, raw_subtitle in enumerate(raw_subtitles):
        if not isinstance(raw_subtitle, dict):
            continue

        subtitle_url = _normalize_bilibili_subtitle_url(
            raw_subtitle.get("subtitle_url") or raw_subtitle.get("url") or ""
        )
        if not subtitle_url:
            continue

        lan = str(raw_subtitle.get("lan") or "").strip()
        lan_doc = str(raw_subtitle.get("lan_doc") or raw_subtitle.get("lang") or "").strip()
        lowered_label = f"{lan} {lan_doc}".lower()
        subtitles.append(
            {
                "subtitle_url": subtitle_url,
                "lan": lan,
                "lan_doc": lan_doc,
                "order_index": index,
                "is_auto": lan.lower().startswith("ai-")
                or "自动" in lan_doc
                or "auto" in lowered_label,
            }
        )
    return subtitles


def _fetch_bilibili_player_subtitle_catalog_sync(
    video_id: str,
    *,
    aid: int,
    cid: int,
    cookie: str | None = None,
) -> list[dict]:
    referer = _build_bilibili_video_url(video_id)
    params = {"aid": int(aid), "cid": int(cid)}
    last_exc: HTTPException | None = None
    saw_success = False

    for path in ("/x/player/wbi/v2", "/x/player/v2"):
        try:
            player_data = _request_bilibili_api_sync(path, params, referer=referer, cookie=cookie)
        except HTTPException as exc:
            last_exc = exc
            logger.warning("failed to fetch bilibili subtitle catalog for %s via %s: %s", video_id, path, exc.detail)
            continue

        saw_success = True
        subtitles = _extract_bilibili_subtitle_catalog(player_data)
        if subtitles:
            return subtitles

    if not saw_success and last_exc is not None:
        raise last_exc
    return []


def _fetch_bilibili_danmaku_subtitle_catalog_sync(
    video_id: str,
    *,
    aid: int,
    cid: int,
    cookie: str | None = None,
) -> list[dict]:
    """Read the subtitle catalog from the danmaku view endpoint.

    ``/x/player/v2`` and ``/x/player/wbi/v2`` hide AI tracks behind a login
    gate and return an empty list anonymously. ``/x/v2/dm/view`` exposes the
    same ``data.subtitle.subtitles`` structure without that gate, so it is the
    anonymous fallback when the player catalog comes back empty.
    """
    referer = _build_bilibili_video_url(video_id)
    params = {"aid": int(aid), "oid": int(cid), "type": 1}
    try:
        data = _request_bilibili_api_sync(
            "/x/v2/dm/view",
            params,
            referer=referer,
            cookie=cookie,
            sign=False,
        )
    except HTTPException as exc:
        logger.info("bilibili dm/view subtitle catalog failed for %s: %s", video_id, exc.detail)
        return []
    return _extract_bilibili_subtitle_catalog(data)


def _fetch_bilibili_subtitle_catalog_sync(video_id: str, *, cookie: str | None = None) -> list[dict]:
    part = part_ref(video_id)
    normalized_video_id = _extract_bilibili_video_id(video_id)
    if not normalized_video_id:
        raise HTTPException(status_code=400, detail="invalid bilibili video_id")

    try:
        view_data = _fetch_bilibili_web_view_sync(normalized_video_id, cookie=cookie)
    except HTTPException:
        view_data = _fetch_bilibili_view_sync(normalized_video_id, cookie=cookie)

    aid = _coerce_positive_int(view_data.get("aid"))
    if aid is None and normalized_video_id.lower().startswith("av"):
        aid = _coerce_positive_int(normalized_video_id[2:])
    cid = part.cid if part else _resolve_bilibili_primary_cid(view_data)
    if aid is None or cid is None:
        return []

    subtitles = _fetch_bilibili_player_subtitle_catalog_sync(
        normalized_video_id, aid=aid, cid=cid, cookie=cookie
    )
    if subtitles:
        return subtitles
    return _fetch_bilibili_danmaku_subtitle_catalog_sync(
        normalized_video_id, aid=aid, cid=cid, cookie=cookie
    )


def _fetch_bilibili_subtitle_body_sync(subtitle_url: str, *, video_id: str, cookie: str | None = None) -> list[dict]:
    url = _normalize_bilibili_subtitle_url(subtitle_url)
    if not url:
        return []

    headers = dict(_BILIBILI_DEFAULT_HEADERS)
    headers["referer"] = _build_bilibili_video_url(video_id)
    cookies = _build_bilibili_request_cookies(cookie)
    try:
        with httpx.Client(timeout=20.0, follow_redirects=True, headers=headers, cookies=cookies) as client:
            resp = client.get(url)
            resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"bilibili subtitle request failed: {exc}") from exc

    try:
        payload = resp.json()
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="bilibili subtitle returned invalid json") from exc

    body = payload.get("body") if isinstance(payload, dict) else None
    if not isinstance(body, list):
        return []
    return [entry for entry in body if isinstance(entry, dict)]


def _resolve_bilibili_lyrics_from_candidates_sync(
    video_id: str,
    subtitles: list[dict],
    *,
    title: str = "",
    artist: str = "",
    cookie: str | None = None,
) -> list[LyricLine]:
    if not subtitles:
        return []

    preference = _infer_bilibili_subtitle_preference(title, artist)
    candidates: list[dict] = []
    for subtitle in subtitles:
        body = subtitle.get("body") if isinstance(subtitle.get("body"), list) else None
        if body is None:
            try:
                body = _fetch_bilibili_subtitle_body_sync(
                    str(subtitle.get("subtitle_url") or ""),
                    video_id=video_id,
                    cookie=cookie,
                )
            except HTTPException as exc:
                logger.warning(
                    "failed to fetch bilibili subtitle for %s (%s): %s",
                    video_id,
                    subtitle.get("lan") or subtitle.get("lan_doc") or "unknown",
                    exc.detail,
                )
                continue

        lyrics = _parse_bilibili_subtitle_body_to_lines(body)
        if not lyrics:
            continue

        candidate = dict(subtitle)
        candidate["lyrics"] = lyrics
        candidate["line_count"] = len(lyrics)
        candidate["language_hint"] = _classify_bilibili_subtitle_language(candidate)
        candidate["content_language"] = _classify_bilibili_subtitle_content_language(lyrics)
        candidate["score"] = _score_bilibili_subtitle_candidate(candidate, preference)
        candidates.append(candidate)

    if not candidates:
        return []

    clean_title = _clean_bilibili_text(title)
    title_latin_count = _count_bilibili_latin_chars(clean_title)
    title_cjk_count = _count_bilibili_cjk_chars(clean_title)
    if title_latin_count >= 4:
        for candidate in candidates:
            if candidate.get("content_language") == "english":
                candidate["score"] = float(candidate.get("score") or 0.0) + 25.0
            elif candidate.get("language_hint") == "english":
                candidate["score"] = float(candidate.get("score") or 0.0) + 10.0
            elif candidate.get("content_language") == "chinese" and title_latin_count > title_cjk_count:
                candidate["score"] = float(candidate.get("score") or 0.0) - 10.0

    candidates.sort(
        key=lambda candidate: (
            float(candidate.get("score") or 0.0),
            len(candidate.get("lyrics") or []),
            -int(candidate.get("order_index") or 0),
        ),
        reverse=True,
    )
    return list(candidates[0].get("lyrics") or [])


def _fetch_bilibili_lyrics_sync(video_id: str, *, title: str = "", artist: str = "") -> list[LyricLine]:
    part = part_ref(video_id)
    normalized_video_id = part.key if part else _extract_bilibili_video_id(video_id)
    if not normalized_video_id:
        raise HTTPException(status_code=400, detail="invalid bilibili video_id")

    subtitles = _fetch_bilibili_subtitle_catalog_sync(normalized_video_id)
    lyrics = _resolve_bilibili_lyrics_from_candidates_sync(
        normalized_video_id,
        subtitles,
        title=title,
        artist=artist,
    )
    if lyrics:
        return lyrics

    admin_cookie = _get_admin_bilibili_cookie_or_none()
    if admin_cookie:
        auth_subtitles = _fetch_bilibili_subtitle_catalog_sync(normalized_video_id, cookie=admin_cookie)
        lyrics = _resolve_bilibili_lyrics_from_candidates_sync(
            normalized_video_id,
            auth_subtitles,
            title=title,
            artist=artist,
            cookie=admin_cookie,
        )
        if lyrics:
            return lyrics

        if part:
            return []
        if not _bilibili_playwright_fallback_enabled:
            return []
        playwright_candidates = asyncio.run(
            fetch_bilibili_subtitle_candidates_via_playwright(normalized_video_id, admin_cookie)
        )
        lyrics = _resolve_bilibili_lyrics_from_candidates_sync(
            normalized_video_id,
            playwright_candidates,
            title=title,
            artist=artist,
            cookie=admin_cookie,
        )
        if lyrics:
            return lyrics

    return []


async def _fetch_bilibili_lyrics(video_id: str, *, title: str = "", artist: str = "") -> list[LyricLine]:
    part = part_ref(video_id)
    normalized_video_id = part.key if part else _extract_bilibili_video_id(video_id)
    if not normalized_video_id:
        return []

    preference = _infer_bilibili_subtitle_preference(title, artist)
    admin_cookie = _get_admin_bilibili_cookie_or_none()
    auth_scope = "anon"
    if admin_cookie:
        auth_scope = hashlib.sha256(admin_cookie.encode("utf-8")).hexdigest()[:10]
    cache_key = f"{normalized_video_id}|{preference}|{auth_scope}"
    cached = _bilibili_subtitle_cache.get(cache_key)
    now = time.time()
    if cached is not None and cached[0] > now:
        return list(cached[1])

    try:
        lyrics = await asyncio.to_thread(
            _fetch_bilibili_lyrics_sync,
            normalized_video_id,
            title=title,
            artist=artist,
        )
    except HTTPException as exc:
        logger.warning("failed to resolve bilibili lyrics for %s: %s", normalized_video_id, exc.detail)
        return []
    except Exception as exc:
        logger.warning("failed to resolve bilibili lyrics for %s: %s", normalized_video_id, exc)
        return []

    _bilibili_subtitle_cache[cache_key] = (time.time() + _BILIBILI_SUBTITLE_CACHE_TTL_S, list(lyrics))
    return lyrics


def _bilibili_audio_suffix(stream: dict) -> str:
    probe = (
        f"{stream.get('codecs') or ''} "
        f"{stream.get('mimeType') or stream.get('mime_type') or ''}"
    ).lower()
    return ".flac" if "flac" in probe else ".m4s"


_BILIBILI_AUDIO_QUALITY_RANK = {30251: 5, 30250: 4, 30280: 3, 30232: 2, 30216: 1}


def _select_bilibili_audio_stream(dash: object) -> tuple[str, str]:
    """Pick the highest quality audio track from a DASH playurl payload.

    Bilibili returns ``dash.audio`` with ids 30216 (64K), 30232 (132K),
    30280 (192K), 30250 (Dolby) and 30251 (Hi-Res FLAC). The ids are not
    ordered by quality, so rank them explicitly instead of sorting by id.
    """
    if not isinstance(dash, dict):
        return "", ""
    audios = dash.get("audio")
    if not isinstance(audios, list):
        return "", ""

    streams = [item for item in audios if isinstance(item, dict)]
    streams.sort(
        key=lambda item: (
            _BILIBILI_AUDIO_QUALITY_RANK.get(_coerce_positive_int(item.get("id")) or 0, 0),
            _coerce_positive_int(item.get("bandwidth")) or 0,
            _coerce_positive_int(item.get("id")) or 0,
        ),
        reverse=True,
    )
    for stream in streams:
        url = str(stream.get("baseUrl") or stream.get("base_url") or "").strip()
        if not url:
            backups = stream.get("backupUrl") or stream.get("backup_url") or []
            if isinstance(backups, list):
                url = next(
                    (str(item).strip() for item in backups if str(item or "").strip()),
                    "",
                )
        if url:
            return url, _bilibili_audio_suffix(stream)
    return "", ""


def _extract_bilibili_playurl_download_target(playurl_data: dict) -> tuple[str, str]:
    url, suffix = _select_bilibili_audio_stream(playurl_data.get("dash"))
    if url:
        return url, suffix

    durl = playurl_data.get("durl") or []
    if isinstance(durl, list) and durl:
        first = durl[0] if isinstance(durl[0], dict) else {}
        url = str((first or {}).get("url") or "").strip()
        if url:
            return url, ".mp4"
        backup_urls = (first or {}).get("backup_url") or []
        if isinstance(backup_urls, list) and backup_urls:
            backup = str(backup_urls[0] or "").strip()
            if backup:
                return backup, ".mp4"

    return "", ""


def _fetch_bilibili_search_payload_sync(params: dict[str, object]) -> tuple[dict, str]:
    """Query the WBI search endpoint and fall back to the legacy one."""
    last_error: Exception | None = None
    for path, sign in (
        ("/x/web-interface/wbi/search/type", True),
        ("/x/web-interface/search/type", False),
    ):
        try:
            data = _request_bilibili_api_sync(
                path,
                params,
                referer="https://search.bilibili.com/",
                sign=sign,
            )
        except Exception as exc:
            last_error = exc
            logger.info("bilibili search endpoint %s failed: %s", path, exc)
            continue

        # The risk-control path answers code=0 with only ``v_voucher`` and no
        # result list; treat that as a failure so the legacy endpoint is tried.
        if not isinstance(data.get("result"), list) and data.get("numResults") is None:
            last_error = BilibiliPlaybackError(
                detail=f"bilibili search endpoint {path} returned no result list"
            )
            logger.info("bilibili search endpoint %s returned a risk-control payload", path)
            continue

        return data, path

    if last_error is not None:
        raise HTTPException(status_code=502, detail=f"bilibili search failed: {last_error}")
    raise HTTPException(status_code=502, detail="bilibili search failed")


async def _bilibili_search_videos(*, keywords: str, limit: int = 20, page: int = 1) -> dict:
    query = (keywords or "").strip()
    if not query:
        raise HTTPException(status_code=400, detail="keywords is empty")

    page = max(1, int(page))
    limit = max(1, min(int(limit), 50))
    params = {
        "Search_key": query,
        "keyword": query,
        "page": page,
        "page_size": limit,
        "context": "",
        "duration": 0,
        "tids_2": "",
        "__refresh__": "true",
        "search_type": "video",
        "tids": 0,
        "highlight": 1,
    }

    data, endpoint = await asyncio.to_thread(_fetch_bilibili_search_payload_sync, params)
    logger.debug("bilibili search served by %s", endpoint)

    raw_items = data.get("result") or []
    items = _normalize_bilibili_search_items(raw_items if isinstance(raw_items, list) else [])
    items = await _enrich_bilibili_search_items(items)
    total = _coerce_positive_int(data.get("numResults"))
    num_pages = _coerce_positive_int(data.get("numPages"))
    return {
        "source": "bilibili",
        "keywords": query,
        "page": page,
        "limit": limit,
        "total": total,
        "pages": num_pages,
        "has_more": page < num_pages if num_pages is not None else len(items) == limit,
        "items": items,
    }


def _get_yt_dlp_module():
    try:
        import yt_dlp  # type: ignore[import-not-found]
    except ImportError as exc:
        raise HTTPException(status_code=500, detail="yt-dlp is not installed on backend") from exc
    return yt_dlp


def _find_cached_bilibili_audio(video_id: str) -> str:
    if not BILIBILI_AUDIO_DIR.exists():
        return ""

    requested_paths = set(BILIBILI_AUDIO_DIR.glob(f"{video_id}.*"))
    active_paths: set[Path] = set()
    if _current_source_url:
        try:
            active_paths.add(Path(_current_source_url))
        except (TypeError, ValueError):
            pass
    prune_result = prune_audio_cache(
        BILIBILI_AUDIO_DIR,
        max_bytes=settings.bilibili_audio_cache_max_mb * BYTES_PER_MIB,
        ttl_seconds=settings.bilibili_audio_cache_ttl_hours * SECONDS_PER_HOUR,
        partial_ttl_seconds=settings.bilibili_audio_partial_ttl_minutes * SECONDS_PER_MINUTE,
        protected_paths=active_paths,
        size_protected_paths=requested_paths,
    )
    if prune_result.removed_files:
        logger.info(
            "pruned %s Bilibili audio cache files (%s bytes)",
            prune_result.removed_files,
            prune_result.removed_bytes,
        )

    candidates: list[Path] = []
    for path in BILIBILI_AUDIO_DIR.glob(f"{video_id}.*"):
        if not path.is_file():
            continue
        if path.name.endswith(".part"):
            continue
        candidates.append(path)
    extension_priority = {
        ".m4a": 0,
        ".m4s": 1,
        ".aac": 2,
        ".mp3": 3,
        ".ogg": 4,
        ".opus": 5,
        ".wav": 6,
        ".flac": 7,
        ".mp4": 20,
        ".mkv": 21,
        ".webm": 22,
    }
    candidates.sort(key=lambda path: (extension_priority.get(path.suffix.lower(), 100), path.name))
    if not candidates:
        return ""
    selected = candidates[0]
    try:
        selected.touch()
    except OSError:
        pass
    return str(selected.resolve())


def _bilibili_page_entries(video_id: str) -> list[dict]:
    view = _fetch_bilibili_view_sync(video_id)
    base = _normalize_bilibili_view_data(view, fallback_video_id=video_id)
    if not base:
        raise BilibiliPlaybackError(detail="B 站未返回有效的视频信息")
    return [part_metadata(base, part) for part in read_parts(base['video_id'], view.get('pages'))]


def _bilibili_selected_page(video_id: str) -> dict:
    reference = part_ref(video_id)
    page = reference.page if reference else requested_page(video_id)
    entries = _bilibili_page_entries(_extract_bilibili_video_id(video_id))
    for entry in entries:
        part = part_ref(entry['part_key'])
        if (reference and part.cid == reference.cid) or (not reference and part.page == page):
            return entry
    raise HTTPException(404, 'B 站视频没有所选分集')


def _extract_bilibili_video_info_sync(video_id: str) -> dict:
    if part_ref(video_id) or requested_page(video_id) is not None:
        return _bilibili_selected_page(video_id)
    normalized_video_id = _extract_bilibili_video_id(video_id)
    if not normalized_video_id:
        raise HTTPException(status_code=400, detail="invalid bilibili video_id")

    api_error: Exception | None = None
    try:
        view_data = _fetch_bilibili_view_sync(normalized_video_id)
        normalized = _normalize_bilibili_view_data(view_data, fallback_video_id=normalized_video_id)
        if normalized is not None:
            return normalized
    except Exception as exc:
        api_error = exc

    yt_dlp = _get_yt_dlp_module()
    url = _build_bilibili_video_url(normalized_video_id)
    options = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "http_headers": _BILIBILI_DEFAULT_HEADERS,
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:
        raise bilibili_fallback_error(api_error, exc) from exc
    normalized = _normalize_bilibili_video_info(info, fallback_video_id=normalized_video_id)
    if normalized is None:
        if api_error is not None:
            raise BilibiliPlaybackError(detail="failed to parse bilibili metadata via api and yt-dlp fallback")
        raise BilibiliPlaybackError(detail="failed to parse bilibili metadata")
    return normalized


async def _extract_bilibili_video_info(video_id: str) -> dict:
    normalized_video_id = _extract_bilibili_video_id(video_id)
    if not normalized_video_id:
        raise HTTPException(status_code=400, detail="invalid bilibili video_id")

    try:
        normalized = await asyncio.to_thread(_extract_bilibili_video_info_sync, video_id)
    except HTTPException:
        raise
    except Exception as exc:
        raise bilibili_playback_error(exc, detail="failed to resolve bilibili video") from exc

    if not isinstance(normalized, dict):
        raise BilibiliPlaybackError(detail="failed to parse bilibili video metadata")
    return normalized


def _download_bilibili_cid(video_id: str, cid: int, cache_key: str) -> str:
    # A logged-in admin unlocks the 192K / Dolby / Hi-Res audio tracks; fall
    # back to the anonymous request when the cookie is absent or rejected.
    playurl_cookies: list[str | None] = [None]
    try:
        admin_cookie = _get_admin_bilibili_cookie_or_none()
    except Exception as exc:
        # The download runs in a worker thread; a session backend bound to
        # another thread must not break anonymous playback.
        logger.debug("failed to read admin bilibili cookie: %s", exc)
        admin_cookie = None
    if admin_cookie:
        playurl_cookies.insert(0, admin_cookie)

    download_url = ""
    suffix = ""
    last_playurl_error: Exception | None = None
    for playurl_cookie in playurl_cookies:
        try:
            playurl = _fetch_bilibili_playurl_sync(video_id, cid, dash=True, cookie=playurl_cookie)
            download_url, suffix = _extract_bilibili_playurl_download_target(playurl)
        except Exception as exc:
            last_playurl_error = exc
            continue
        if download_url:
            break

    if not download_url:
        if last_playurl_error is not None:
            raise last_playurl_error
        raise BilibiliPlaybackError(detail="bilibili playurl returned no downloadable media url")

    output = BILIBILI_AUDIO_DIR / f"{cache_key}{suffix}"
    partial = output.with_name(f"{output.name}.part")
    headers = {**_BILIBILI_DEFAULT_HEADERS, "referer": _build_bilibili_video_url(video_id)}
    with httpx.Client(timeout=60.0, follow_redirects=True, headers=headers) as client:
        with client.stream("GET", download_url) as response:
            response.raise_for_status()
            with partial.open("wb") as output_file:
                for chunk in response.iter_bytes():
                    output_file.write(chunk)
    os.replace(partial, output)
    return str(output.resolve())


def _download_bilibili_audio_sync(video_id: str) -> tuple[str, dict | None]:
    normalized_video_id = _extract_bilibili_video_id(video_id)
    if not normalized_video_id:
        raise HTTPException(status_code=400, detail="invalid bilibili video_id")

    BILIBILI_AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    part = part_ref(video_id)
    if part:
        metadata = _bilibili_selected_page(part.key)
        return _download_bilibili_cid(part.video, part.cid, part.key), metadata

    api_error: Exception | None = None
    try:
        view_data = _fetch_bilibili_view_sync(normalized_video_id)
        metadata = _normalize_bilibili_view_data(view_data, fallback_video_id=normalized_video_id)
        cid = _resolve_bilibili_primary_cid(view_data)
        if cid is None:
            raise BilibiliPlaybackError(detail="bilibili view api returned no cid")

        return _download_bilibili_cid(normalized_video_id, cid, normalized_video_id), metadata
    except Exception as exc:
        api_error = exc

    yt_dlp = _get_yt_dlp_module()
    outtmpl = str(BILIBILI_AUDIO_DIR / f"{normalized_video_id}.%(ext)s")
    url = _build_bilibili_video_url(normalized_video_id)
    options = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "format": "bestaudio/best",
        "outtmpl": outtmpl,
        "overwrites": False,
        "continuedl": True,
        "retries": 2,
        "fragment_retries": 2,
        "http_headers": _BILIBILI_DEFAULT_HEADERS,
    }
    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(url, download=True)
    except Exception as exc:
        raise bilibili_fallback_error(api_error, exc) from exc

    filepath = _find_cached_bilibili_audio(normalized_video_id)
    normalized = _normalize_bilibili_video_info(info, fallback_video_id=normalized_video_id)
    return filepath, normalized


async def _download_bilibili_audio(video_id: str) -> tuple[str, dict | None]:
    part = part_ref(video_id)
    normalized_video_id = part.key if part else _extract_bilibili_video_id(video_id)
    if not normalized_video_id:
        raise HTTPException(status_code=400, detail="invalid bilibili video_id")

    lock = _get_bilibili_download_lock(normalized_video_id)
    async with lock:
        cached_path = _find_cached_bilibili_audio(normalized_video_id)
        if cached_path:
            return cached_path, None

        try:
            filepath, metadata = await asyncio.to_thread(_download_bilibili_audio_sync, normalized_video_id)
        except HTTPException:
            raise
        except Exception as exc:
            raise bilibili_playback_error(exc, detail="failed to download bilibili audio") from exc

        if not filepath:
            raise BilibiliPlaybackError(detail="failed to locate downloaded bilibili audio")
        return filepath, metadata


async def _resolve_bilibili_playback_payload(
    *,
    video_id: str,
    artist: str = "",
    album: str = "",
    artwork_url: str = "",
    duration_ms: int | None = None,
) -> tuple[str, int | None, str, str, str]:
    normalized_video_id = _extract_bilibili_video_id(video_id)
    if not normalized_video_id:
        raise HTTPException(status_code=400, detail="invalid bilibili video_id")

    local_path, metadata = await _download_bilibili_audio(video_id)
    needs_metadata = not artist or not album or not artwork_url or duration_ms is None
    if metadata is None and needs_metadata:
        metadata = await _extract_bilibili_video_info(video_id)

    resolved_duration_ms = _coerce_positive_int(duration_ms)
    if resolved_duration_ms is None and metadata is not None:
        resolved_duration_ms = _coerce_positive_int(metadata.get("duration_ms"))

    resolved_artist = (artist or str((metadata or {}).get("artist") or "")).strip()
    resolved_album = (album or str((metadata or {}).get("album") or "")).strip()
    resolved_artwork_url = (artwork_url or str((metadata or {}).get("artwork_url") or "")).strip()
    return local_path, resolved_duration_ms, resolved_artist, resolved_album, resolved_artwork_url


@app.get("/voice/status")
async def voice_status() -> dict:
    global _voice_unavailable_last_log, _paused_at, _auto_paused_by_voice, _paused_total_s
    async with _playback_lock:
        gen_before = _play_request_generation
        qid_before = _current_queue_item_id

    voice_connected = True
    try:
        st = await voice.get_status()
    except Exception as exc:
        voice_connected = False
        now = time.monotonic()
        if now - _voice_unavailable_last_log >= 30:
            logger.warning("voice-service 暂时不可用（%s），状态接口将返回离线状态", type(exc).__name__)
            _voice_unavailable_last_log = now
        st = VoiceStatus(
            state="STATE_ERROR",
            now_playing_title="",
            now_playing_source_url="",
            volume_percent=100,
            config_revision="",
        )

    state_map = {
        "STATE_IDLE": "idle",
        "STATE_PLAYING": "playing",
        "STATE_PAUSED": "paused",
        "STATE_BUFFERING": "buffering",
        "STATE_ERROR": "error",
        "STATE_UNSPECIFIED": "idle",
    }
    state = state_map.get(str(st.state or "").strip().upper(), "idle")
    raw_source_url = (st.now_playing_source_url or "").strip()

    state_changed_desc = False
    async with _playback_lock:
        qid = _current_queue_item_id
        active_track_id = _current_track_id
        started_at = _play_started_at
        paused_at = _paused_at
        auto_paused = _auto_paused_by_voice
        paused_total_s = _paused_total_s
        duration_ms = _current_duration_ms
        cached_artist = _current_artist
        cached_album = _current_album
        cached_artwork_url = _current_artwork_url

        same_track_context = (
            _play_request_generation == gen_before
            and _current_queue_item_id == qid_before
        )
        if voice_connected and same_track_context and qid is not None and started_at is not None:
            if state == "paused" and paused_at is None:
                _paused_at = time.monotonic()
                paused_at = _paused_at
                state_changed_desc = True
            elif state == "playing" and paused_at is not None:
                _paused_total_s += max(0.0, time.monotonic() - paused_at)
                _paused_at = None
                _auto_paused_by_voice = False
                paused_at = None
                paused_total_s = _paused_total_s
                state_changed_desc = True
            elif state == "idle" and paused_at is not None and (auto_paused or not raw_source_url):
                _paused_total_s += max(0.0, time.monotonic() - paused_at)
                _paused_at = None
                _auto_paused_by_voice = False
                paused_at = None
                paused_total_s = _paused_total_s
                state_changed_desc = True

    if state_changed_desc:
        _schedule_ts_description_update()

    # If backend has no notion of current track, treat as idle.
    if qid is None:
        state = "idle"

    current_time_s = 0.0
    if started_at is not None and qid is not None:
        current_time_s = _resolve_playback_position_s(
            now_s=time.monotonic(),
            started_at=started_at,
            paused_at=paused_at,
            paused_total_s=paused_total_s,
        )
        if paused_at is not None:
            state = "paused"

    if duration_ms > 0:
        current_time_s = min(current_time_s, duration_ms / 1000.0)

    now_playing_artist = (cached_artist or "").strip()
    now_playing_album = (cached_album or "").strip()
    artwork_url = (cached_artwork_url or "").strip()
    if qid is not None and (not now_playing_artist or not active_track_id):
        session = new_session()
        try:
            row = session.get(QueueItem, int(qid))
            if row is not None:
                if not now_playing_artist:
                    now_playing_artist = str(row.artist or "")
                if not active_track_id:
                    active_track_id = str(row.track_id or "")
        finally:
            session.close()

    public_source_url = str(st.now_playing_source_url or "") if qid is not None else ""
    if public_source_url:
        if public_source_url.startswith("ytdlp-ref|"):
            wp_url, _ = split_ytdlp_source(public_source_url)
            public_source_url = "" if _is_local_cache_or_fs_path(wp_url) else wp_url
    if public_source_url:
        is_inside_internal_dir = False
        for internal_dir in (upload_media.root_dir, BILIBILI_AUDIO_DIR, YTDLP_AUDIO_DIR):
            dir_resolved = internal_dir.resolve(strict=False)
            try:
                if Path(public_source_url).resolve(strict=False).is_relative_to(dir_resolved):
                    is_inside_internal_dir = True
                    break
            except Exception:
                if public_source_url.startswith(str(dir_resolved)):
                    is_inside_internal_dir = True
                    break
        if (
            active_track_id.startswith(("jellyfin:", "upload:"))
            or has_api_key_param(public_source_url)
            or is_inside_internal_dir
            or (active_track_id.startswith(("bilibili:", "ytdlp:")) and _is_local_cache_or_fs_path(public_source_url))
            or ("bilibili_audio" in public_source_url.replace("\\", "/").lower() or "ytdlp_audio" in public_source_url.replace("\\", "/").lower())
        ):
            public_source_url = ""
        elif active_track_id.startswith("local:"):
            local_root = resolve_local_root(settings.local_music_dir, REPO_ROOT)
            public_source_url = _sanitize_local_source_url(public_source_url, local_root)

    return {
        "state": state,
        "now_playing_title": st.now_playing_title if qid is not None else "",
        "now_playing_source_url": public_source_url,
        "now_playing_artist": now_playing_artist,
        "now_playing_album": now_playing_album,
        "artwork_url": artwork_url,
        "track_id": qid,
        "source_track_id": active_track_id if qid is not None else "",
        "current_time": current_time_s,
        "duration": (duration_ms / 1000.0) if duration_ms > 0 else 0.0,
        "volume_percent": st.volume_percent,
        "is_shuffled": _shuffle_enabled,
        "repeat_mode": _repeat_mode,
        "voice_connected": voice_connected,
        "recovery_pending": _auto_play_retry_task is not None and not _auto_play_retry_task.done(),
        "recovery": _recovery_status_payload(),
        "voice_config_revision": st.config_revision,
        "teamspeak_connected": getattr(st, "teamspeak_connected", None),
        "voice_connection_error": (
            ""
            if getattr(st, "teamspeak_connected", None) is True
            else sanitize_connection_error(str(getattr(st, "connection_error", "") or ""))
        ),
        "sleep_timer": _sleep_timer_payload(),
        "radio": radio_controller.status_payload(
            enabled=bool(settings.radio_enabled),
            mode=str(settings.radio_mode or "similar_song"),
            fallback_playlist=str(settings.radio_fallback_playlist or ""),
        ),
    }


@app.get("/events")
async def sse_events(request: Request) -> StreamingResponse:
    if len(_sse_subscribers) >= _MAX_SSE_SUBSCRIBERS:
        raise HTTPException(status_code=503, detail="too many realtime event listeners")
    queue: asyncio.Queue[tuple[str, str]] = asyncio.Queue(maxsize=32)
    _sse_subscribers.add(queue)

    async def event_generator():
        try:
            yield f"event: hello\ndata: {json.dumps({'ok': True})}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    ev_type, payload = await asyncio.wait_for(queue.get(), timeout=20.0)
                    yield f"event: {ev_type}\ndata: {payload}\n\n"
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        except asyncio.CancelledError:
            return
        finally:
            _sse_subscribers.discard(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


class SleepTimerUpdateRequest(BaseModel):
    mode: str  # "off" | "after_track" | "minutes"
    minutes: int | None = None


@app.get("/voice/sleep-timer")
async def get_sleep_timer() -> dict:
    return {"ok": True, **_sleep_timer_payload()}


@app.put("/voice/sleep-timer")
async def put_sleep_timer(req: SleepTimerUpdateRequest) -> dict:
    global _sleep_timer_mode, _sleep_timer_ends_at_mono, _sleep_timer_ends_at_iso, _sleep_timer_task
    mode = str(req.mode or "").strip().lower()
    if mode not in {"off", "after_track", "minutes"}:
        raise HTTPException(status_code=400, detail="invalid sleep timer mode (use off, after_track, or minutes)")

    _cancel_sleep_timer(broadcast=False)

    if mode == "after_track":
        _sleep_timer_mode = "after_track"
        _broadcast_sse("status", {"reason": "sleep_timer_set", "mode": "after_track"})
        return {"ok": True, **_sleep_timer_payload()}

    if mode == "minutes":
        if req.minutes is None or int(req.minutes) < 1 or int(req.minutes) > 720:
            raise HTTPException(status_code=400, detail="minutes must be between 1 and 720")
        mins = int(req.minutes)
        delay_s = mins * 60
        _sleep_timer_mode = "minutes"
        _sleep_timer_ends_at_mono = time.monotonic() + delay_s
        _sleep_timer_ends_at_iso = (datetime.now(timezone.utc) + timedelta(seconds=delay_s)).isoformat()

        async def _sleep_worker(seconds: int) -> None:
            try:
                await asyncio.sleep(seconds)
                _cancel_sleep_timer(broadcast=False)
                await voice_stop()
                _broadcast_sse("status", {"reason": "sleep_timer_triggered"})
            except asyncio.CancelledError:
                return
            except Exception as exc:
                logger.warning("sleep timer stop failed: %s", exc)

        _sleep_timer_task = asyncio.create_task(_sleep_worker(delay_s))
        _broadcast_sse("status", {"reason": "sleep_timer_set", "mode": "minutes", "minutes": mins})
        return {"ok": True, **_sleep_timer_payload()}

    _broadcast_sse("status", {"reason": "sleep_timer_cleared"})
    return {"ok": True, **_sleep_timer_payload()}


@app.delete("/voice/sleep-timer")
async def delete_sleep_timer() -> dict:
    _cancel_sleep_timer(broadcast=True)
    return {"ok": True, **_sleep_timer_payload()}


@app.put("/voice/volume")
async def set_voice_volume(
    req: VolumeUpdateRequest,
    session: Session = Depends(get_session),
) -> dict:
    v = int(req.volume_percent)
    if v < 0:
        v = 0
    if v > 200:
        v = 200

    await voice.set_volume(v)

    row = session.get(Secret, "voice_volume")
    if not row:
        row = Secret(key="voice_volume", value=str(v))
        session.add(row)
    else:
        row.value = str(v)
    session.commit()
    _broadcast_sse("status", {"reason": "volume", "volume_percent": v})
    return {"ok": True, "volume_percent": v}


@app.get("/voice/fx")
async def get_voice_fx() -> dict:
    fx = await voice.get_audio_fx()
    return {
        "pan": fx.pan,
        "width": fx.width,
        "swap_lr": fx.swap_lr,
        "bass_db": fx.bass_db,
        "reverb_mix": fx.reverb_mix,
        "preset": str(getattr(fx, "preset", "") or "none"),
    }


@app.put("/voice/fx")
async def set_voice_fx(req: AudioFxUpdateRequest, request: Request) -> dict:
    if settings.audio_fx_admin_only:
        _require_admin_token(request)
    preset_norm: str | None = None
    if req.preset is not None:
        preset_norm = normalize_fx_preset(req.preset)
        if preset_norm is None:
            raise HTTPException(
                status_code=400,
                detail=f"不支持的音效预设，可选: {', '.join(VALID_FX_PRESETS)}",
            )
    await voice.set_audio_fx(
        pan=req.pan,
        width=req.width,
        swap_lr=req.swap_lr,
        bass_db=req.bass_db,
        reverb_mix=req.reverb_mix,
        preset=preset_norm,
    )
    fx = await voice.get_audio_fx()
    _broadcast_sse("fx", {"preset": str(getattr(fx, "preset", "") or "none")})
    return {
        "ok": True,
        "pan": fx.pan,
        "width": fx.width,
        "swap_lr": fx.swap_lr,
        "bass_db": fx.bass_db,
        "reverb_mix": fx.reverb_mix,
        "preset": str(getattr(fx, "preset", "") or "none"),
    }


@app.post("/voice/play")
async def voice_play() -> dict:
    st = await voice.get_status()
    cur = str(st.state or "").strip().upper()
    async with _playback_lock:
        has_pending_request = _pending_play_request_generation is not None
        current_item_id = _current_queue_item_id
    if has_pending_request:
        return {"ok": True, "action": "pending"}
    if _recovery_status_payload()["pending"]:
        return {"ok": True, "action": "recovery_pending"}
    if cur in ("STATE_IDLE", "STATE_ERROR") or current_item_id is None:
        await _continue_auto_play(None, repeat_finished=False,
            preferred_item_id=current_item_id, report_initial_error=True, requested_by="play")
        return {"ok": True, "action": "play_next"}
    if cur == "STATE_PAUSED":
        await voice.resume()
        await _mark_playback_resumed()
        _broadcast_sse("status", {"reason": "resume"})
        return {"ok": True, "action": "resume"}
    return {"ok": True, "action": "noop"}



@app.post("/voice/pause")
async def voice_pause() -> dict:
    global _paused_at, _auto_paused_by_voice
    async with _playback_lock:
        previous_paused_at = _paused_at
        previous_auto_paused = _auto_paused_by_voice
        item_id = _current_queue_item_id
    await _mark_playback_paused(auto=False)
    generation = await _invalidate_play_requests()
    try:
        await voice.pause()
    except Exception:
        async with _playback_lock:
            if generation == _play_request_generation and item_id == _current_queue_item_id:
                _paused_at = previous_paused_at
                _auto_paused_by_voice = previous_auto_paused
        raise
    _broadcast_sse("status", {"reason": "pause"})
    return {"ok": True}


@app.post("/voice/stop")
async def voice_stop() -> dict:
    _rapid_finish_timestamps.clear()
    radio_controller.reset_failures()
    retry_task = _auto_play_retry_task
    generation = await _invalidate_play_requests()
    if retry_task is not None and retry_task is not asyncio.current_task():
        await asyncio.gather(retry_task, return_exceptions=True)
    if not await _is_play_request_current(generation):
        return {"ok": True, "action": "superseded"}
    pos_s = await _current_playback_elapsed_s()
    await _set_now_playing_queue_item(None)
    _fire_jellyfin_report(jellyfin.report_track_stop(position_s=pos_s))
    await voice.stop()
    _schedule_restore_static_avatar()
    _cleanup_unreferenced_uploads()
    _broadcast_sse("status", {"reason": "stop"})
    return {"ok": True}



def _should_remove_played_item() -> bool:
    if _repeat_mode == "none":
        return True
    return bool(settings.remove_played_from_queue) and _repeat_mode not in ("all", "one")


@app.post("/voice/next")
async def voice_next() -> dict:
    async with _playback_lock:
        active_item_id = _pending_queue_item_id or _current_queue_item_id or _recovery_target_item_id()
    pos_s = await _current_playback_elapsed_s()
    request_generation = await _invalidate_play_requests()
    removed_rank = None
    if active_item_id and _should_remove_played_item():
        removed_rank = await _remove_queue_item_internal(active_item_id)
    await _set_now_playing_queue_item(None)
    _fire_jellyfin_report(jellyfin.report_track_stop(position_s=pos_s))
    await voice.skip()
    if not await _is_play_request_current(request_generation):
        return {"ok": True, "action": "superseded"}
    await _continue_auto_play(active_item_id, repeat_finished=False, report_initial_error=True, requested_by="next", removed_rank=removed_rank)
    return {"ok": True, "action": "next"}



@app.post("/voice/skip")
async def voice_skip() -> dict:
    """Skip current song: remove from queue and play next"""
    # Get current playing item to remove it
    current_item_id = None
    pending_item_id = None
    async with _playback_lock:
        current_item_id = _current_queue_item_id
        pending_item_id = _pending_queue_item_id

    active_item_id = pending_item_id or current_item_id or _recovery_target_item_id()
    pos_s = await _current_playback_elapsed_s()
    request_generation = await _invalidate_play_requests()
    
    if active_item_id:
        # Remove current song from queue
        removed_rank = await _remove_queue_item_internal(active_item_id)
        
        # Stop current playback
        await _set_now_playing_queue_item(None)
        _fire_jellyfin_report(jellyfin.report_track_stop(position_s=pos_s))
        await voice.skip()
        if not await _is_play_request_current(request_generation):
            return {"ok": True, "action": "superseded"}
        
        # Auto play next song
        await _continue_auto_play(active_item_id, repeat_finished=False, report_initial_error=True, removed_rank=removed_rank)
        return {"ok": True, "action": "skipped_and_next", "removed_track_id": active_item_id}
    else:
        return {"ok": True, "action": "no_current_track", "message": "当前没有正在播放的歌曲"}



@app.post("/voice/previous")
async def voice_previous() -> dict:
    global _current_shuffle_index, _shuffle_queue
    
    async with _playback_lock:
        cursor_item_id = _pending_queue_item_id or _current_queue_item_id
    if cursor_item_id is None:
        return {"ok": True, "message": "No previous track available"}
    if _shuffle_enabled:
        with new_session() as session:
            _sync_shuffle_queue(session, cursor_id=cursor_item_id)
        if not _shuffle_queue:
            return {"ok": True, "message": "No previous track available"}
        # Handle shuffled previous
        prev_index = _current_shuffle_index - (1 if cursor_item_id in _shuffle_queue else 0)
        
        if prev_index < 0:
            if _repeat_mode == "all":
                prev_index = len(_shuffle_queue) - 1
            else:
                return {"ok": True, "message": "Beginning of shuffled queue"}
        
        item_id = _shuffle_queue[prev_index]
        _current_shuffle_index = prev_index
        
        await _play_queue_item_internal(item_id, requested_by="previous")
        return {"ok": True, "action": "play_shuffled_previous"}
    else:
        # Handle regular previous
        session = new_session()
        try:
            if cursor_item_id:
                prev = session.execute(
                    select(QueueItem)
                    .where(queue_rank < (item_rank(session, cursor_item_id) or cursor_item_id))
                    .order_by(queue_rank.desc())
                    .limit(1)
                ).scalars().first()
                
                if prev:
                    await _play_queue_item_internal(int(prev.id), requested_by="previous")
                    return {"ok": True, "action": "play_previous"}
                elif _repeat_mode == "all":
                    # Go to last track
                    last = session.execute(
                        select(QueueItem)
                        .order_by(queue_rank.desc())
                        .limit(1)
                    ).scalars().first()
                    
                    if last:
                        await _play_queue_item_internal(int(last.id), requested_by="previous")
                        return {"ok": True, "action": "play_last"}
        finally:
            session.close()
        
        return {"ok": True, "message": "No previous track available"}


class SeekRequest(BaseModel):
    time: float


class LyricWord(BaseModel):
    start: float
    duration: float
    text: str


class LyricLine(BaseModel):
    time: float
    text: str
    end_time: float | None = None
    trans: str | None = None
    romaji: str | None = None
    words: list[LyricWord] | None = None


class LyricsResponse(BaseModel):
    lyrics: list[LyricLine]


@app.post("/voice/seek")
async def voice_seek(req: SeekRequest) -> dict:
    if not math.isfinite(req.time):
        raise HTTPException(status_code=400, detail="invalid seek time")

    async with _playback_lock:
        has_track = _current_queue_item_id is not None and bool(_current_source_url)
        duration_ms = int(_current_duration_ms or 0)

    if not has_track:
        raise HTTPException(status_code=400, detail="当前没有正在播放的歌曲")

    target_time_s = max(0.0, float(req.time))
    if duration_ms > 0:
        target_time_s = min(target_time_s, duration_ms / 1000.0)

    try:
        await voice.seek(target_time_s)
    except RuntimeError as e:
        detail = str(e) or "seek failed"
        if "no active playback" in detail.lower():
            raise HTTPException(status_code=409, detail=detail)
        raise HTTPException(status_code=500, detail=detail)

    await _mark_playback_seeked(target_time_s)
    return {"ok": True, "time": target_time_s}


class ShuffleRequest(BaseModel):
    enabled: bool


async def _set_shuffle_enabled(enabled: bool) -> dict:
    global _shuffle_enabled, _shuffle_queue, _current_shuffle_index

    _shuffle_enabled = bool(enabled)

    if _shuffle_enabled:
        session = new_session()
        try:
            queue_items = session.execute(select(QueueItem).order_by(queue_rank)).scalars().all()
            _shuffle_queue = [int(item.id) for item in queue_items]
            random.shuffle(_shuffle_queue)

            if _current_queue_item_id:
                try:
                    _current_shuffle_index = _shuffle_queue.index(_current_queue_item_id)
                except ValueError:
                    _current_shuffle_index = -1
            else:
                _current_shuffle_index = -1
        finally:
            session.close()
    else:
        _shuffle_queue = []
        _current_shuffle_index = -1

    _schedule_ts_description_update()
    return {"ok": True, "enabled": _shuffle_enabled}


@app.post("/voice/shuffle")
async def voice_shuffle(req: ShuffleRequest) -> dict:
    return await _set_shuffle_enabled(req.enabled)


class RepeatRequest(BaseModel):
    mode: str  # "none", "once", "all", "one"


@app.post("/voice/repeat")
async def voice_repeat(req: RepeatRequest) -> dict:
    global _repeat_mode
    
    if req.mode in ["none", "once", "all", "one"]:
        _repeat_mode = req.mode
    else:
        _repeat_mode = "none"
    
    _schedule_ts_description_update()
    return {"ok": True, "mode": _repeat_mode}


def _mirror_netease_song_fields(song: dict) -> dict:
    """Ensure NetEase song dicts carry both /cloudsearch (ar/al/dt) and legacy (artists/album/duration) keys."""
    if not isinstance(song, dict):
        return song
    ar = song.get("ar") or song.get("artists")
    if isinstance(ar, list) and ar:
        if not song.get("ar"):
            song["ar"] = ar
        if not song.get("artists"):
            song["artists"] = ar

    al = song.get("al")
    album = song.get("album")
    if isinstance(al, dict) and not isinstance(album, dict):
        song["album"] = dict(al)
    elif isinstance(album, dict) and not isinstance(al, dict):
        song["al"] = dict(album)
    elif isinstance(al, dict) and isinstance(album, dict):
        pic = al.get("picUrl") or al.get("pic_url") or album.get("picUrl") or album.get("pic_url")
        name = al.get("name") or album.get("name")
        if pic:
            if not al.get("picUrl"):
                al["picUrl"] = pic
            if not album.get("picUrl"):
                album["picUrl"] = pic
        if name:
            if not al.get("name"):
                al["name"] = name
            if not album.get("name"):
                album["name"] = name

    dt = song.get("dt") or song.get("duration")
    if dt is not None:
        if not song.get("dt"):
            song["dt"] = dt
        if not song.get("duration"):
            song["duration"] = dt
    return song


@app.get("/search", response_model=SearchResponse)
async def search(keywords: str, limit: int = 20, offset: int = 0) -> SearchResponse:
    _require_source_enabled(settings.netease_enabled, "网易云音乐")
    data = await netease.search(keywords=keywords, limit=limit, offset=offset)
    try:
        songs = (((data or {}).get("result") or {}).get("songs") or [])
        if isinstance(songs, list) and songs:
            missing_ids: list[str] = []
            for s in songs:
                if not isinstance(s, dict):
                    continue
                _mirror_netease_song_fields(s)
                sid = str(s.get("id") or "").strip()
                if not sid:
                    continue
                al = s.get("al") if isinstance(s.get("al"), dict) else {}
                has_pic = bool(al.get("picUrl") or al.get("pic_url"))
                has_ar = bool(s.get("ar"))
                if not has_pic or not has_ar:
                    missing_ids.append(sid)

            if missing_ids:
                detail = await netease.song_detail(song_id=",".join(missing_ids))
                dsongs = (detail or {}).get("songs") or []
                by_id: dict[str, dict] = {}
                if isinstance(dsongs, list):
                    for d in dsongs:
                        if not isinstance(d, dict):
                            continue
                        sid = str(d.get("id") or "").strip()
                        if sid:
                            by_id[sid] = d

                for s in songs:
                    if not isinstance(s, dict):
                        continue
                    sid = str(s.get("id") or "").strip()
                    if not sid:
                        continue
                    d = by_id.get(sid)
                    if not d:
                        continue

                    al = d.get("al") or {}
                    if isinstance(al, dict):
                        pic = al.get("picUrl") or al.get("pic_url")
                        name = al.get("name")
                        if pic:
                            album = s.get("album")
                            if isinstance(album, dict):
                                if not album.get("picUrl"):
                                    album["picUrl"] = pic
                                if name and not album.get("name"):
                                    album["name"] = name
                            else:
                                s["album"] = {"picUrl": pic, "name": name or ""}

                            al2 = s.get("al")
                            if isinstance(al2, dict):
                                if not al2.get("picUrl"):
                                    al2["picUrl"] = pic
                                if name and not al2.get("name"):
                                    al2["name"] = name
                            else:
                                s["al"] = {"picUrl": pic, "name": name or ""}
                        elif name:
                            album = s.get("album")
                            if isinstance(album, dict) and not album.get("name"):
                                album["name"] = name
                            al2 = s.get("al")
                            if isinstance(al2, dict) and not al2.get("name"):
                                al2["name"] = name

                    ar = d.get("ar") or []
                    if isinstance(ar, list) and ar:
                        if not s.get("ar"):
                            s["ar"] = ar
                        if not s.get("artists"):
                            s["artists"] = ar
    except Exception:
        pass
    return SearchResponse(raw=data)


def _parse_lrc_to_lines(lrc: str) -> list[LyricLine]:
    lines: list[LyricLine] = []
    for raw in (lrc or "").splitlines():
        s = raw.strip()
        if not s:
            continue
        if not s.startswith("["):
            continue
        parts = s.split("]")
        if len(parts) < 2:
            continue
        text = "]".join(parts[1:]).strip()
        for tag in parts[:-1]:
            t = tag.lstrip("[").strip()
            if not t:
                continue
            if ":" not in t:
                continue
            mm, rest = t.split(":", 1)
            try:
                minutes = int(mm)
            except ValueError:
                continue
            try:
                seconds = float(rest)
            except ValueError:
                continue
            ts = minutes * 60.0 + seconds
            lines.append(LyricLine(time=ts, text=text))
    lines.sort(key=lambda x: x.time)
    return lines


@app.get("/lyrics/{queue_item_id}", response_model=LyricsResponse, response_model_exclude_none=True)
async def lyrics(queue_item_id: int) -> LyricsResponse:
    session = new_session()
    try:
        item = session.get(QueueItem, queue_item_id)
        if not item:
            raise HTTPException(status_code=404, detail="not found")
        track_id = str(item.track_id or "")
        title = str(item.title or "")
        artist = str(item.artist or "")
    finally:
        session.close()

    if track_id.startswith("netease:"):
        # 网易云音乐歌词（优先 /lyric/new 解析逐字 yrc + 翻译 + 罗马音，自动回退普通 LRC）
        song_id = track_id.split(":", 1)[1]
        cookie = None
        try:
            # Prefer admin cookie to reduce rate limit / restricted lyrics.
            session2 = new_session()
            try:
                cookie = _get_admin_cookie(session2)
            finally:
                session2.close()
        except Exception:
            cookie = None

        data = await netease.lyric_new(song_id=song_id, cookie=cookie)
        parsed = parse_netease_lyric_payload(data)
        return LyricsResponse(lyrics=[LyricLine(**row) for row in parsed])
    
    elif track_id.startswith("qqmusic:"):
        # QQ 音乐歌词
        song_mid = track_id.split(":", 1)[1]
        try:
            # 设置 QQ 音乐 admin cookie
            session2 = new_session()
            try:
                cookie = _get_admin_qqmusic_cookie(session2)
                qqmusic.set_cookie(cookie)
            finally:
                session2.close()
            
            # 获取 QQ 音乐歌词
            data = await qqmusic.get_song_lyric(song_mid)
            lrc = data.get("lyric", "") if data else ""
            return LyricsResponse(lyrics=_parse_lrc_to_lines(str(lrc)))
        except Exception:
            return LyricsResponse(lyrics=[])

    elif track_id.startswith("bilibili:"):
        video_id = track_id.split(":", 1)[1]
        if not video_id:
            return LyricsResponse(lyrics=[])
        lyrics = await _fetch_bilibili_lyrics(video_id, title=title, artist=artist)
        return LyricsResponse(lyrics=lyrics)

    elif track_id.startswith("local:"):
        session2 = new_session()
        try:
            row = session2.get(QueueItem, queue_item_id)
            stored = str(row.source_url or "") if row else ""
        finally:
            session2.close()
        if not stored:
            return LyricsResponse(lyrics=[])
        try:
            local_root = resolve_local_root(settings.local_music_dir, REPO_ROOT)
            local_path = resolve_local_playback_path(local_root, stored)
            lrc_text = read_sidecar_lrc(local_path, local_root)
        except UniversalSourceError:
            return LyricsResponse(lyrics=[])
        return LyricsResponse(lyrics=_parse_lrc_to_lines(lrc_text))

    elif track_id.startswith("jellyfin:"):
        if not jellyfin.enabled:
            return LyricsResponse(lyrics=[])
        jf_id = track_id.split(":", 1)[1]
        try:
            lrc_text = await jellyfin.get_lyrics_lrc(jf_id)
        except Exception:
            return LyricsResponse(lyrics=[])
        return LyricsResponse(lyrics=_parse_lrc_to_lines(lrc_text))

    elif track_id.startswith("kugou:"):
        if not settings.kugou_enabled:
            return LyricsResponse(lyrics=[])
        kg_id = track_id.split(":", 1)[1]
        try:
            lrc_text = await kugou.get_lyrics_lrc(kg_id)
        except Exception:
            return LyricsResponse(lyrics=[])
        return LyricsResponse(lyrics=_parse_lrc_to_lines(lrc_text))

    else:
        return LyricsResponse(lyrics=[])


@app.get("/playlist/detail")
async def playlist_detail(id: str, request: Request) -> dict:
    cookie = request.headers.get("x-netease-cookie")
    return await netease.playlist_detail(playlist_id=id, cookie=cookie)


@app.get("/netease/qr/key")
async def netease_qr_key(request: Request, response: Response) -> dict:
    _enforce_personal_auth_rate_limit(request, "netease_qr_key")
    _set_no_store_headers(response)
    return await netease.qr_key()


@app.get("/netease/qr/create")
async def netease_qr_create(key: str, response: Response) -> dict:
    _set_no_store_headers(response)
    return await netease.qr_create(key)


@app.get("/netease/qr/check")
async def netease_qr_check(key: str, response: Response) -> dict:
    _set_no_store_headers(response)
    return await netease.qr_check(key)


def _extract_netease_song_url_item(data: dict) -> dict:
    code = (data or {}).get("code")
    if code not in (None, 200):
        raise HTTPException(status_code=502, detail=f"netease api error: code={code}")

    items = (data or {}).get("data") or []
    if not items:
        raise HTTPException(status_code=502, detail="netease api error: empty data")

    return (items[0] or {}) if isinstance(items, list) else {}


def _resolve_netease_song_url(data: dict) -> str:
    it = _extract_netease_song_url_item(data)
    url = (it or {}).get("url") or ""
    if url:
        return url

    item_code = (it or {}).get("code")
    if item_code not in (None, 200):
        if item_code == 404:
            raise HTTPException(status_code=404, detail="netease track not found (song removed/unavailable)")
        if item_code == -110:
            raise HTTPException(status_code=503, detail="netease temporarily unavailable (code=-110), please retry")
        raise HTTPException(status_code=403, detail=f"netease track unavailable: code={item_code}")

    fee = (it or {}).get("fee")
    payed = (it or {}).get("payed")
    level = (it or {}).get("level")

    if fee in (1, 4) or level == "vip" or (isinstance(payed, int) and payed > 0):
        raise HTTPException(status_code=402, detail="netease track requires VIP/paid account")

    raise HTTPException(status_code=403, detail="netease track not playable (no copyright/region restricted)")


def _resolve_netease_song_url_level(data: dict) -> str:
    item = _extract_netease_song_url_item(data)
    return str((item or {}).get("level") or "").strip()


def _resolve_netease_song_url_br(data: dict) -> int | None:
    item = _extract_netease_song_url_item(data)
    return _coerce_positive_int((item or {}).get("br"))


def _resolve_netease_duration_ms(detail: dict) -> int | None:
    songs = (detail or {}).get("songs") or []
    if not songs or not isinstance(songs, list):
        return None
    dt = (songs[0] or {}).get("dt")
    if isinstance(dt, int) and dt > 0:
        return dt
    return None


def _resolve_netease_album_and_artwork(detail: dict) -> tuple[str, str]:
    songs = (detail or {}).get("songs") or []
    if not songs or not isinstance(songs, list):
        return "", ""
    s0 = songs[0] or {}
    al = s0.get("al") or {}
    if not isinstance(al, dict):
        return "", ""
    album = str(al.get("name") or "")
    artwork_url = str(al.get("picUrl") or al.get("pic_url") or "")
    return album, artwork_url


def _cookie_fingerprint(cookie: str) -> dict:
    c = (cookie or "").encode("utf-8")
    h = hashlib.sha256(c).hexdigest()
    return {
        "len": len(c),
        "sha256": h,
    }


def _cookie_key_fingerprint() -> dict:
    k = (settings.cookie_key or "").encode("utf-8")
    return {
        "len": len(k),
        "sha256": hashlib.sha256(k).hexdigest(),
    }


async def _netease_notice_if_trial(song_id: str, cookie: str) -> str:
    notice, _dt, _artist, _album, _artwork = await _netease_notice_and_duration(song_id, cookie)
    return notice


async def _netease_notice_and_duration(song_id: str, cookie: str) -> tuple[str, int | None, str, str, str]:
    detail = await netease.song_detail(song_id=song_id, cookie=cookie)
    dt = _resolve_netease_duration_ms(detail)
    meta = _extract_song_meta_from_detail(detail, song_id)
    artist = ""
    if meta is not None:
        _title, artist = meta
    album, artwork_url = _resolve_netease_album_and_artwork(detail)
    if dt is not None and dt <= 30_000:
        return "该曲为试听版(≤30秒)，可能需要会员", dt, artist, album, artwork_url
    return "", dt, artist, album, artwork_url


def _netease_notice_for_duration(duration_ms: int | None) -> str:
    if duration_ms is None:
        return ""
    if int(duration_ms) <= 0:
        return ""
    if int(duration_ms) <= 30_000:
        return "该曲为试听版(≤30秒)，可能需要会员"
    return ""


async def _request_netease_song_url(*, song_id: str, cookie: str, quality_level: str) -> dict:
    """Auto quality tries standard, then legacy bitrate only for risk control."""
    normalized = _normalize_netease_quality_level(quality_level, strict=True)
    requested_level = _resolve_netease_request_level(normalized)
    levels = (requested_level, "standard") if normalized == "auto" else (requested_level,)
    for index, level in enumerate(levels):
        try:
            data = await netease.song_url_v1(song_id=song_id, cookie=cookie, level=level)
        except httpx.HTTPStatusError as exc:
            data = risk_response_or_raise(exc)
        if not is_risk_response(data):
            return data
        if index + 1 < len(levels):
            logger.warning("网易云高音质请求被风控拒绝 (code=-460)，自动音质回退 standard 一次")
    if normalized == "auto":
        logger.warning("网易云按音质接口持续被风控，尝试旧接口按码率取流")
        try:
            legacy = await netease.song_url(song_id=song_id, cookie=cookie, br=LEGACY_AUTO_BITRATE)
        except httpx.HTTPStatusError as exc:
            legacy = risk_response_or_raise(exc)
        if not isinstance(legacy, dict):
            raise HTTPException(status_code=502, detail="网易云音乐接口返回无效的数据格式")
        if not is_risk_response(legacy):
            return legacy
    raise HTTPException(
        status_code=503,
        detail="网易云暂时拒绝播放请求 (code=-460)：网络环境风险，请稍后重试或选择标准音质",
    )


def _is_netease_free_trial_item(item: dict | None) -> bool:
    if not isinstance(item, dict):
        return False
    info = item.get("freeTrialInfo")
    if not isinstance(info, dict):
        return False
    if not info:
        return False
    end = info.get("end")
    start = info.get("start")
    if isinstance(end, (int, float)) and end > 0:
        return True
    if isinstance(start, (int, float)) and start >= 0 and end is not None:
        return True
    return len(info) > 0


def _extract_unblock_match_url(payload: object) -> str:
    if not isinstance(payload, dict):
        return ""
    if payload.get("code") not in (None, 200):
        return ""
    proxy_url = payload.get("proxyUrl")
    if isinstance(proxy_url, str) and proxy_url.strip().lower().startswith(("http://", "https://")):
        return proxy_url.strip()
    raw_data = payload.get("data")
    if isinstance(raw_data, str) and raw_data.strip().lower().startswith(("http://", "https://")):
        return raw_data.strip()
    if isinstance(raw_data, dict):
        nested = raw_data.get("proxyUrl") or raw_data.get("url")
        if isinstance(nested, str) and nested.strip().lower().startswith(("http://", "https://")):
            return nested.strip()
    if isinstance(raw_data, list) and raw_data and isinstance(raw_data[0], dict):
        nested = raw_data[0].get("proxyUrl") or raw_data[0].get("url")
        if isinstance(nested, str) and nested.strip().lower().startswith(("http://", "https://")):
            return nested.strip()
    return ""


_CROSS_SOURCE_BRACKET_RE = re.compile(r"[\(\[（【《][^()\[\]（）【】《》]*[\)\]）】》]")
_CROSS_SOURCE_NON_WORD_RE = re.compile(r"[^\w\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]+", re.UNICODE)
_CROSS_SOURCE_ARTIST_SPLIT_RE = re.compile(r"[,/&、;；×]|(?:\s+(?:feat\.?|ft\.?|with|x)\s+)", re.IGNORECASE)
_CROSS_SOURCE_HARD_REJECT_TAGS = ("伴奏", "纯音乐", "消音", "karaoke", "instrumental", "dj版", "铃声", "片段")
_CROSS_SOURCE_SOFT_PENALTY_TAGS = ("翻唱", "cover", "live", "现场", "remix")


def _normalize_cross_source_text(text: str) -> str:
    normalized = unicodedata.normalize("NFKC", str(text or "")).lower().strip()
    return _CROSS_SOURCE_NON_WORD_RE.sub("", normalized)


def _strip_cross_source_brackets(text: str) -> str:
    return _CROSS_SOURCE_BRACKET_RE.sub(" ", unicodedata.normalize("NFKC", str(text or ""))).strip()


def _split_cross_source_artists(artist: str) -> list[str]:
    raw = unicodedata.normalize("NFKC", str(artist or "")).strip()
    if not raw:
        return []
    tokens: list[str] = []
    for part in _CROSS_SOURCE_ARTIST_SPLIT_RE.split(raw):
        norm = _normalize_cross_source_text(part)
        if norm and norm not in tokens:
            tokens.append(norm)
    return tokens


def _score_cross_source_match(
    target_title: str,
    target_artist: str,
    cand_title: str,
    cand_artist: str,
) -> int:
    norm_target = _normalize_cross_source_text(target_title)
    norm_cand = _normalize_cross_source_text(cand_title)
    if not norm_target or not norm_cand:
        return -1

    raw_target_low = unicodedata.normalize("NFKC", str(target_title or "")).lower()
    raw_cand_low = unicodedata.normalize("NFKC", str(cand_title or "")).lower()
    for tag in _CROSS_SOURCE_HARD_REJECT_TAGS:
        if tag in raw_cand_low and tag not in raw_target_low:
            return -1
    if re.search(r"\bdj\b", raw_cand_low) and not re.search(r"\bdj\b", raw_target_low):
        return -1

    stripped_target = _normalize_cross_source_text(_strip_cross_source_brackets(target_title))
    stripped_cand = _normalize_cross_source_text(_strip_cross_source_brackets(cand_title))

    title_score = -1
    if norm_target == norm_cand:
        title_score = 100
    elif stripped_target and stripped_target == stripped_cand:
        title_score = 85
    else:
        shorter, longer = (
            (stripped_target or norm_target, stripped_cand or norm_cand)
            if len(stripped_target or norm_target) <= len(stripped_cand or norm_cand)
            else (stripped_cand or norm_cand, stripped_target or norm_target)
        )
        if len(shorter) >= 2 and shorter in longer and (len(shorter) / max(len(longer), 1)) >= 0.55:
            title_score = 60

    if title_score < 0:
        return -1

    penalty = 0
    for tag in _CROSS_SOURCE_SOFT_PENALTY_TAGS:
        if tag in raw_cand_low and tag not in raw_target_low:
            penalty += 25
            break

    target_artists = _split_cross_source_artists(target_artist)
    cand_artists = _split_cross_source_artists(cand_artist)
    artist_bonus = 0
    if target_artists:
        if cand_artists:
            overlap = 0
            for ta in target_artists:
                for ca in cand_artists:
                    if ta == ca or (len(ta) >= 2 and len(ca) >= 2 and (ta in ca or ca in ta)):
                        overlap += 1
                        break
            if overlap == len(target_artists):
                artist_bonus = 80
            elif overlap > 0:
                artist_bonus = 60
            elif title_score == 100 and len(norm_target) >= 2 and penalty == 0:
                artist_bonus = -30
            else:
                artist_bonus = -50
        elif title_score < 85:
            artist_bonus = -30
    elif title_score < 85:
        return -1

    score = title_score + artist_bonus - penalty
    return score if score >= 70 else -1


def _get_admin_qqmusic_cookie_or_none() -> str:
    try:
        with new_session() as session:
            row = session.get(Secret, "qqmusic_cookie")
            if not row or not row.value:
                return ""
            return decrypt_text(row.value)
    except Exception:
        return ""


def _resolve_cross_source_unblock_order() -> list[str]:
    raw = str(settings.netease_unblock_sources or "").strip().lower()
    order: list[str] = []
    if raw:
        for token in (part.strip() for part in raw.split(",")):
            if token in ("qq", "qqmusic") and "qqmusic" not in order:
                order.append("qqmusic")
            elif token == "kugou" and "kugou" not in order:
                order.append("kugou")
    for default_src in ("qqmusic", "kugou"):
        if default_src not in order:
            order.append(default_src)
    return order


async def _fetch_cross_source_url(source: str, ref_id: str) -> str:
    if source == "qqmusic" and settings.qqmusic_enabled:
        admin_qq_cookie = _get_admin_qqmusic_cookie_or_none()
        client = _new_user_qqmusic_client(admin_qq_cookie)
        quality = _resolve_enqueue_quality("qqmusic", None)
        if quality not in QQMUSIC_QUALITIES:
            quality = "320"
        url = await client.get_music_url_simple(ref_id, quality=quality)
        if isinstance(url, str) and url.strip().lower().startswith(("http://", "https://")):
            return url.strip()
        return ""
    if source == "kugou" and settings.kugou_enabled:
        quality = str(settings.kugou_default_quality or "320").strip() or "320"
        url = await kugou.get_song_url(ref_id, quality=quality)
        if isinstance(url, str) and url.strip().lower().startswith(("http://", "https://")):
            return url.strip()
        return ""
    return ""


async def _try_cross_source_netease_unblock(
    *,
    song_id: str,
    cookie: str,
    title: str = "",
    artist: str = "",
    verify_detail_on_404: bool = False,
) -> str:
    if not (settings.qqmusic_enabled or settings.kugou_enabled):
        return ""

    resolved_title = str(title or "").strip()
    resolved_artist = str(artist or "").strip()

    # For 404 (or when caller did not provide a title), verify the song actually exists
    # in NetEase's catalog via /song/detail so we unblock real greyed-out tracks while
    # letting bogus/corrupted legacy bookmark IDs propagate 404 and self-heal on Web.
    if verify_detail_on_404 or not resolved_title:
        try:
            detail = await netease.song_detail(song_id=song_id, cookie=cookie)
        except Exception as exc:
            logger.debug("内置跨源解灰查询网易云详情失败: song_id=%s err=%s", song_id, type(exc).__name__)
            detail = None
        songs_list = (detail or {}).get("songs") if isinstance(detail, dict) else None
        if isinstance(songs_list, list) and songs_list and isinstance(songs_list[0], dict):
            detail_title = str(songs_list[0].get("name") or "").strip()
            detail_artist = _extract_netease_artist_names(songs_list[0])
            if detail_title:
                resolved_title = detail_title
            if detail_artist:
                resolved_artist = detail_artist
        elif verify_detail_on_404:
            # NetEase catalog itself has no track for this song_id (e.g. stale/corrupted ID).
            return ""

    if not resolved_title or resolved_title == str(song_id).strip():
        return ""

    cache_key = f"{song_id}|{_normalize_cross_source_text(resolved_title)}|{_normalize_cross_source_text(resolved_artist)}"
    cached = _netease_unblock_ref_cache.get(cache_key)
    if isinstance(cached, dict) and cached.get("source") and cached.get("ref_id"):
        cached_source = str(cached["source"])
        cached_ref = str(cached["ref_id"])
        try:
            cached_url = await _fetch_cross_source_url(cached_source, cached_ref)
            if cached_url:
                logger.info(
                    "网易云曲目 %s (%s) 命中跨源解灰缓存 (%s:%s)",
                    song_id,
                    resolved_title,
                    cached_source,
                    cached_ref,
                )
                return cached_url
        except Exception as exc:
            logger.debug("跨源解灰缓存取流失败，回退重搜: %s:%s err=%s", cached_source, cached_ref, type(exc).__name__)
        _netease_unblock_ref_cache.delete(cache_key)

    query = f"{resolved_title} {resolved_artist}".strip()
    for src in _resolve_cross_source_unblock_order():
        if src == "qqmusic" and settings.qqmusic_enabled:
            try:
                admin_qq_cookie = _get_admin_qqmusic_cookie_or_none()
                client = _new_user_qqmusic_client(admin_qq_cookie)
                hits = await client.search_songs_simple(query, limit=6)
                scored: list[tuple[int, str]] = []
                for item in hits or []:
                    if not isinstance(item, dict):
                        continue
                    mid = str(item.get("mid") or item.get("songmid") or "").strip()
                    if not mid:
                        continue
                    cand_title = str(item.get("name") or item.get("title") or "").strip()
                    singers = item.get("singer") or []
                    cand_artist = ", ".join(
                        str(s.get("name") or "").strip()
                        for s in singers
                        if isinstance(s, dict) and str(s.get("name") or "").strip()
                    )
                    score = _score_cross_source_match(resolved_title, resolved_artist, cand_title, cand_artist)
                    if score >= 70:
                        scored.append((score, mid))
                scored.sort(key=lambda pair: pair[0], reverse=True)
                quality = _resolve_enqueue_quality("qqmusic", None)
                if quality not in QQMUSIC_QUALITIES:
                    quality = "320"
                for _score, mid in scored[:3]:
                    try:
                        cand_url = await client.get_music_url_simple(mid, quality=quality)
                    except Exception:
                        continue
                    if isinstance(cand_url, str) and cand_url.strip().lower().startswith(("http://", "https://")):
                        _netease_unblock_ref_cache.set(cache_key, {"source": "qqmusic", "ref_id": mid})
                        logger.info(
                            "网易云曲目 %s (%s) 已通过内置 QQ 音乐解灰匹配到音频链接 (mid=%s)",
                            song_id,
                            resolved_title,
                            mid,
                        )
                        return cand_url.strip()
            except Exception as exc:
                logger.debug("内置 QQ 音乐解灰搜索失败: song_id=%s err=%s", song_id, type(exc).__name__)

        if src == "kugou" and settings.kugou_enabled:
            try:
                kres = await kugou.search(query, limit=6)
                hits = (kres or {}).get("songs") or []
                scored_kg: list[tuple[int, str]] = []
                for item in hits:
                    if not isinstance(item, dict):
                        continue
                    kg_id = str(item.get("id") or "").strip()
                    if not kg_id:
                        continue
                    cand_title = str(item.get("name") or "").strip()
                    cand_artist = str(item.get("artist") or "").strip()
                    score = _score_cross_source_match(resolved_title, resolved_artist, cand_title, cand_artist)
                    if score >= 70:
                        scored_kg.append((score, kg_id))
                scored_kg.sort(key=lambda pair: pair[0], reverse=True)
                kg_quality = str(settings.kugou_default_quality or "320").strip() or "320"
                for _score, kg_id in scored_kg[:3]:
                    try:
                        cand_url = await kugou.get_song_url(kg_id, quality=kg_quality)
                    except Exception:
                        continue
                    if isinstance(cand_url, str) and cand_url.strip().lower().startswith(("http://", "https://")):
                        _netease_unblock_ref_cache.set(cache_key, {"source": "kugou", "ref_id": kg_id})
                        logger.info(
                            "网易云曲目 %s (%s) 已通过内置酷狗音乐解灰匹配到音频链接 (id=%s)",
                            song_id,
                            resolved_title,
                            kg_id,
                        )
                        return cand_url.strip()
            except Exception as exc:
                logger.debug("内置酷狗音乐解灰搜索失败: song_id=%s err=%s", song_id, type(exc).__name__)

    return ""


async def _try_netease_unblock_url(
    song_id: str,
    cookie: str,
    *,
    title: str = "",
    artist: str = "",
    verify_detail_on_404: bool = False,
) -> str:
    if not settings.netease_unblock_enabled:
        return ""
    try:
        matched = await netease.song_url_match(
            song_id=song_id,
            sources=settings.netease_unblock_sources,
            cookie=cookie,
        )
    except Exception as exc:
        logger.warning("网易云解灰请求 (/song/url/match) 失败: song_id=%s err=%s", song_id, type(exc).__name__)
        matched = None
    url = _extract_unblock_match_url(matched)
    if url:
        logger.info("网易云曲目 %s 已通过 /song/url/match 匹配到完整音频链接", song_id)
        return url
    return await _try_cross_source_netease_unblock(
        song_id=song_id,
        cookie=cookie,
        title=title,
        artist=artist,
        verify_detail_on_404=verify_detail_on_404,
    )


async def _resolve_netease_url_with_fallback(
    *,
    song_id: str,
    cookie: str,
    data: dict,
    title: str = "",
    artist: str = "",
) -> tuple[str, bool, bool, dict]:
    """Resolve playable NetEase URL, applying optional /song/url/match + built-in cross-source unblock and 128k trial fallback.

    Returns (url, is_trial, is_unblocked, effective_data).
    """
    item: dict | None = None
    try:
        item = _extract_netease_song_url_item(data)
    except HTTPException:
        item = None

    try:
        url = _resolve_netease_song_url(data)
    except HTTPException as e:
        if e.status_code in (402, 403, 404) and settings.netease_unblock_enabled:
            matched_url = await _try_netease_unblock_url(
                song_id,
                cookie,
                title=title,
                artist=artist,
                verify_detail_on_404=(e.status_code == 404),
            )
            if matched_url:
                return matched_url, False, True, data
        if e.status_code == 402:
            trial_data = await netease.song_url(song_id=song_id, cookie=cookie, br=128000)
            trial_url = _resolve_netease_song_url(trial_data)
            return trial_url, True, False, trial_data
        raise

    if _is_netease_free_trial_item(item):
        if settings.netease_unblock_enabled:
            matched_url = await _try_netease_unblock_url(
                song_id,
                cookie,
                title=title,
                artist=artist,
                verify_detail_on_404=False,
            )
            if matched_url:
                return matched_url, False, True, data
        return url, True, False, data

    return url, False, False, data


async def _resolve_netease_playback_payload(
    *,
    song_id: str,
    cookie: str,
    title: str = "",
    artist: str = "",
    album: str = "",
    artwork_url: str = "",
    duration_ms: int | None = None,
    quality_level: str = "auto",
) -> tuple[str, bool, str, int | None, str, str, str]:
    resolved_title = (title or "").strip()
    resolved_artist = (artist or "").strip()
    resolved_album = (album or "").strip()
    resolved_artwork_url = (artwork_url or "").strip()
    resolved_duration_ms = int(duration_ms) if duration_ms is not None and int(duration_ms) > 0 else None
    notice = _netease_notice_for_duration(resolved_duration_ms)

    if resolved_duration_ms is None or not resolved_artist or not resolved_album or not resolved_artwork_url:
        detail_notice, detail_duration_ms, detail_artist, detail_album, detail_artwork_url = await _netease_notice_and_duration(song_id, cookie)
        if resolved_duration_ms is None:
            resolved_duration_ms = detail_duration_ms
        if detail_artist and not resolved_artist:
            resolved_artist = detail_artist
        if detail_album and not resolved_album:
            resolved_album = detail_album
        if detail_artwork_url and not resolved_artwork_url:
            resolved_artwork_url = detail_artwork_url
        if detail_notice:
            notice = detail_notice
        elif not notice:
            notice = _netease_notice_for_duration(resolved_duration_ms)

    data = await _request_netease_song_url(song_id=song_id, cookie=cookie, quality_level=quality_level)
    url, trial, unblocked, _effective = await _resolve_netease_url_with_fallback(
        song_id=song_id,
        cookie=cookie,
        data=data,
        title=resolved_title,
        artist=resolved_artist,
    )
    if unblocked:
        notice = ""
    elif trial and not notice:
        notice = "该曲为试听版(≤30秒)，可能需要会员"

    return url, trial, notice, resolved_duration_ms, resolved_artist, resolved_album, resolved_artwork_url


@app.get("/netease/song/url")
async def song_url(id: str, level: str = "auto", session: Session = Depends(get_session)) -> dict:
    cookie = _get_admin_cookie(session)
    data = await _request_netease_song_url(song_id=id, cookie=cookie, quality_level=level)
    url, trial, unblocked, effective = await _resolve_netease_url_with_fallback(
        song_id=id,
        cookie=cookie,
        data=data,
    )
    return {
        "url": url,
        "trial": trial,
        "unblocked": unblocked,
        "requested_level": _normalize_netease_quality_level(level, strict=True),
        "level": _resolve_netease_song_url_level(effective),
        "br": _resolve_netease_song_url_br(effective),
    }



def _get_netease_cookie_from_header(request: Request) -> str:
    c = (request.headers.get("x-netease-cookie") or "").strip()
    if not c:
        raise HTTPException(status_code=400, detail="netease cookie not set")
    if c.lower().startswith("cookie:"):
        c = c.split(":", 1)[1].strip()
    c = c.replace("\r", "").replace("\n", "")

    parts: list[str] = []
    banned = {"max-age", "expires", "path", "domain", "samesite"}
    for raw in c.split(";"):
        s = raw.strip()
        if not s:
            continue
        low = s.lower()
        if low in ("secure", "httponly"):
            continue
        if "=" not in s:
            continue
        k, v = s.split("=", 1)
        k = k.strip()
        v = v.strip()
        if not k or not v:
            continue
        if k.lower() in banned:
            continue
        parts.append(f"{k}={v}")

    return "; ".join(parts) if parts else c


def _get_admin_cookie(session: Session) -> str:
    row = session.get(Secret, "netease_cookie")
    if not row:
        raise HTTPException(status_code=400, detail="admin netease cookie not set")
    try:
        cookie = decrypt_text(row.value).strip()
    except Exception:
        raise HTTPException(status_code=500, detail="failed to decrypt admin netease cookie")
    if not has_netease_auth_cookie(cookie):
        raise HTTPException(status_code=400, detail="admin netease cookie not set")
    return cookie


def _get_admin_qqmusic_cookie(session: Session) -> str:
    row = session.get(Secret, "qqmusic_cookie")
    if not row:
        raise HTTPException(status_code=400, detail="admin qqmusic cookie not set")
    try:
        return decrypt_text(row.value)
    except Exception:
        raise HTTPException(status_code=500, detail="failed to decrypt admin qqmusic cookie")


def _get_admin_bilibili_cookie(session: Session) -> str:
    row = session.get(Secret, "bilibili_cookie")
    if not row:
        raise HTTPException(status_code=400, detail="admin bilibili cookie not set")
    try:
        return decrypt_text(row.value)
    except Exception:
        raise HTTPException(status_code=500, detail="failed to decrypt admin bilibili cookie")


def _require_admin_token(request: Request) -> None:
    session = new_session()
    try:
        _, admin_session = require_admin(request, session)
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            require_csrf(request, admin_session)
    finally:
        session.close()


def _format_help() -> str:
    return format_dynamic_help(
        prefix=str(settings.chat_command_prefix or ""),
        require_prefix=bool(settings.chat_command_require_prefix),
        overrides=normalize_command_overrides(settings.chat_command_overrides),
    )


def _try_parse_song_id(s: str) -> str | None:
    t = (s or "").strip()
    if t.isdigit():
        return t
    return None


def _extract_song_meta_from_search_first(raw: dict) -> tuple[str, str, str] | None:
    songs = (((raw or {}).get("result") or {}).get("songs") or [])
    if not songs or not isinstance(songs, list):
        return None
    s0 = songs[0] or {}
    sid = str(s0.get("id") or "")
    if not sid:
        return None
    title = str(s0.get("name") or "")
    artist = _extract_netease_artist_names(s0)
    return sid, title, artist


def _extract_song_meta_from_detail(detail: dict, song_id: str) -> tuple[str, str] | None:
    songs = (detail or {}).get("songs") or []
    if not songs or not isinstance(songs, list):
        return None
    s0 = songs[0] or {}
    title = str(s0.get("name") or song_id)
    artist = _extract_netease_artist_names(s0)
    return title, artist


def _extract_playlist_search_items(raw: dict) -> list[dict[str, str]]:
    playlists = (((raw or {}).get("result") or {}).get("playlists") or [])
    if not isinstance(playlists, list):
        return []

    items: list[dict[str, str]] = []
    for playlist in playlists:
        if not isinstance(playlist, dict):
            continue
        playlist_id = str(playlist.get("id") or "").strip()
        if not playlist_id:
            continue
        creator = playlist.get("creator") or {}
        creator_name = (
            str(creator.get("nickname") or "").strip()
            if isinstance(creator, dict)
            else str(creator).strip()
        ) or str(playlist.get("creatorName") or "").strip()
        track_count = str(playlist.get("trackCount") or playlist.get("track_count") or "").strip()
        items.append(
            {
                "id": playlist_id,
                "name": str(playlist.get("name") or playlist_id).strip(),
                "creator": creator_name,
                "track_count": track_count,
            }
        )
    return items


def _extract_playlist_tracks(detail: dict) -> tuple[str, list[dict]]:
    playlist = (detail or {}).get("playlist") or {}
    if not isinstance(playlist, dict):
        return "", []
    name = str(playlist.get("name") or "").strip()
    tracks = playlist.get("tracks") or []
    if not isinstance(tracks, list):
        return name, []
    return name, [track for track in tracks if isinstance(track, dict)]


async def _load_netease_playlist_tracks(
    detail: dict,
    *,
    cookie: str | None = None,
) -> tuple[str, list[dict]]:
    """Return playlist tracks, filling in trackIds when the API omits tracks."""
    name, tracks = _extract_playlist_tracks(detail)
    playlist = (detail or {}).get("playlist") or {}
    if not isinstance(playlist, dict):
        return name, tracks
    raw_ids = playlist.get("trackIds") or playlist.get("track_ids") or []
    if not isinstance(raw_ids, list):
        return name, tracks
    ids = [
        str((entry or {}).get("id") or "").strip()
        for entry in raw_ids
        if isinstance(entry, dict) and str((entry or {}).get("id") or "").strip()
    ]
    if not ids or len(ids) <= len(tracks):
        return name, tracks

    chunks = [ids[index : index + 200] for index in range(0, len(ids), 200)]
    results = await asyncio.gather(
        *[netease.song_detail(song_id=",".join(chunk), cookie=cookie) for chunk in chunks],
        return_exceptions=True,
    )
    resolved: list[dict] = []
    for result in results:
        if isinstance(result, Exception):
            continue
        if not isinstance(result, dict):
            continue
        songs = (result or {}).get("songs") or []
        if isinstance(songs, list):
            resolved.extend(song for song in songs if isinstance(song, dict))
    return name, resolved or tracks


def _ts_playlist_result_key(*, invoker_unique_id: str, invoker_name: str) -> str:
    unique_id = (invoker_unique_id or "").strip()
    if unique_id:
        return f"uid:{unique_id}"
    name = (invoker_name or "").strip()
    return f"name:{name or '__anonymous__'}"


def _remember_ts_playlist_results(key: str, playlists: list[dict[str, str]]) -> None:
    now = time.monotonic()
    expired_keys = [
        stored_key
        for stored_key, (expires_at, _items) in _ts_playlist_results.items()
        if expires_at <= now
    ]
    for expired_key in expired_keys:
        _ts_playlist_results.pop(expired_key, None)
    _ts_playlist_results[key] = (now + _TS_PLAYLIST_RESULTS_TTL_S, playlists)


def _get_ts_playlist_results(key: str) -> list[dict[str, str]]:
    stored = _ts_playlist_results.get(key)
    if stored is None:
        return []
    expires_at, playlists = stored
    if expires_at <= time.monotonic():
        _ts_playlist_results.pop(key, None)
        return []
    return playlists


def _remember_ts_search_results(key: str, results: list[dict[str, Any]]) -> None:
    now = time.monotonic()
    for stored_key, (expires_at, _items) in list(_ts_search_results.items()):
        if expires_at <= now:
            _ts_search_results.pop(stored_key, None)
    _ts_search_results[key] = (now + _TS_SEARCH_RESULTS_TTL_S, results)


def _get_ts_search_results(key: str) -> list[dict[str, Any]]:
    stored = _ts_search_results.get(key)
    if stored is None:
        return []
    expires_at, items = stored
    if expires_at <= time.monotonic():
        _ts_search_results.pop(key, None)
        return []
    return items


async def _recover_failed_enqueue(
    session: Session, *, item: QueueItem | None, fallback: QueueItem,
    request_generation: int | None, requested_by: str, error: Exception,
) -> None:
    if request_generation is None or not await _is_play_request_current(request_generation):
        return
    if item is None:
        item = fallback
        session.add(item)
        session.commit()
        _schedule_ts_description_update()
    await _clear_pending_play_request(request_generation=request_generation)
    if await _is_play_request_current(request_generation):
        await _continue_auto_play(None, repeat_finished=False, preferred_item_id=int(item.id),
            initial_failure=error, requested_by=requested_by)


async def _enqueue_netease_song(
    *,
    song_id: str,
    title: str,
    artist: str,
    play_now: bool,
    requested_by: str,
    album: str = "",
    duration_ms: int | None = None,
    artwork_url: str = "",
    quality_level: str | None = None,
) -> tuple[int, bool]:
    item: QueueItem | None = None
    session = new_session()
    play_request_generation: int | None = None
    try:
        normalized_level = _resolve_enqueue_quality("netease", quality_level)
        if not play_now:
            item = QueueItem(
                track_id=f"netease:{song_id}",
                title=title,
                artist=artist,
                album=album,
                duration=duration_ms,
                cover_url=artwork_url,
                source_url=_encode_netease_queue_meta(normalized_level),
            )
            session.add(item)
            session.commit()
            _schedule_ts_description_update()
            return int(item.id), False

        play_request_generation = await _begin_play_request()
        cookie = _get_admin_cookie(session)
        url, trial, notice, resolved_duration_ms, resolved_artist, resolved_album, resolved_artwork_url = await _resolve_netease_playback_payload(
            song_id=song_id,
            cookie=cookie,
            title=title,
            artist=artist,
            album=album,
            artwork_url=artwork_url,
            duration_ms=duration_ms,
            quality_level=normalized_level,
        )
        if not await _is_play_request_current(play_request_generation):
            raise HTTPException(status_code=409, detail="playback request was superseded by a newer command")

        final_artist = resolved_artist or artist

        item = QueueItem(
            track_id=f"netease:{song_id}",
            title=title,
            artist=final_artist,
            album=resolved_album,
            duration=resolved_duration_ms,
            cover_url=resolved_artwork_url,
            source_url=_encode_netease_queue_source(normalized_level, url),
        )
        session.add(item)
        session.commit()

        _schedule_ts_description_update()

        await _start_resolved_queue_item(
            session, item, source_url=url, requested_by=requested_by,
            notice=notice, request_generation=play_request_generation,
        )

        return int(item.id), trial
    except (HTTPException, httpx.HTTPError) as exc:
        if _is_transient_playback_error(exc):
            await _recover_failed_enqueue(session, item=item, fallback=QueueItem(track_id=f"netease:{song_id}", title=title, artist=artist, album=album,
                    duration=duration_ms, cover_url=artwork_url, source_url=_encode_netease_queue_meta(normalized_level)),
                request_generation=play_request_generation, requested_by=requested_by, error=exc)
        raise
    finally:
        if play_request_generation is not None:
            await _clear_pending_play_request(request_generation=play_request_generation)
        session.close()



async def _enqueue_qqmusic_song(
    *,
    song_mid: str,
    title: str,
    artist: str,
    play_now: bool,
    requested_by: str,
    quality: str | None = None,
    album_mid: str = "",
    duration_ms: int | None = None,
    defer_stream: bool = False,
) -> tuple[int, bool]:
    """Enqueue a QQ Music song"""
    quality = _resolve_enqueue_quality("qqmusic", quality)
    session = new_session()
    play_request_generation: int | None = None
    item: QueueItem | None = None
    try:
        quality = quality if quality in QQMUSIC_QUALITIES else "320"
        if play_now:
            play_request_generation = await _begin_play_request()
        # Use admin QQ Music cookie (server-side), like netease.
        cookie = _get_admin_qqmusic_cookie(session)
        qqmusic.set_cookie(cookie)

        # Get music URL from QQ Music
        url = ""
        if play_now or not defer_stream:
            url = await qqmusic.get_music_url_simple(song_mid, quality)
        if play_request_generation is not None and not await _is_play_request_current(play_request_generation):
            raise HTTPException(status_code=409, detail="playback request was superseded by a newer command")
        if not url and (play_now or not defer_stream):
            raise HTTPException(status_code=404, detail="无法获取 QQ 音乐播放链接，可能需要 VIP 会员或该歌曲不可用")
        
        # Get song cover using album MID
        album_cover_url = qqmusic.get_song_cover_image(album_mid) if album_mid else ""
        resolved_duration_ms = int(duration_ms) if duration_ms is not None and int(duration_ms) > 0 else 0
        
        # Create queue item
        item = QueueItem(
            track_id=f"qqmusic:{song_mid}",
            title=title,
            artist=artist,
            album="",  # QQ Music doesn't provide album info in basic API
            duration=resolved_duration_ms,
            cover_url=album_cover_url,
            source_url=encode_qqmusic_source(quality, url),
        )
        session.add(item)
        session.commit()

        _schedule_ts_description_update()

        if play_now:
            await _start_resolved_queue_item(
                session, item, source_url=url, requested_by=requested_by,
                request_generation=play_request_generation,
            )

        return int(item.id), False  # QQ Music doesn't have trial mode
    except (HTTPException, httpx.HTTPError) as exc:
        if _is_transient_playback_error(exc):
            await _recover_failed_enqueue(session, item=item, fallback=QueueItem(track_id=f"qqmusic:{song_mid}", title=title, artist=artist, album="",
                    duration=duration_ms, cover_url=qqmusic.get_song_cover_image(album_mid) if album_mid else "",
                    source_url=encode_qqmusic_source(quality)),
                request_generation=play_request_generation, requested_by=requested_by, error=exc)
        raise
    finally:
        if play_request_generation is not None:
            await _clear_pending_play_request(request_generation=play_request_generation)
        session.close()


async def _enqueue_bilibili_song(
    *,
    video_id: str,
    title: str,
    artist: str,
    play_now: bool,
    requested_by: str,
    album: str = "",
    duration_ms: int | None = None,
    artwork_url: str = "",
    request_generation: int | None = None,
) -> tuple[int, bool]:
    session = new_session()
    play_request_generation = request_generation if play_now else None
    item: QueueItem | None = None
    try:
        normalized_video_id = _extract_bilibili_video_id(video_id)
        if not normalized_video_id:
            raise HTTPException(status_code=400, detail="video_id is empty")

        part = part_ref(video_id)
        if part:
            normalized_video_id = part.key
        elif requested_page(video_id) is not None:
            if play_now and play_request_generation is None:
                play_request_generation = await _begin_play_request()
            entry = await _extract_bilibili_video_info(video_id)
            normalized_video_id, title = entry['part_key'], entry['title']
            duration_ms, artist = entry['duration_ms'], entry['artist']
            album, artwork_url = entry['album'], entry['artwork_url']
        else:
            if not play_now and _coerce_positive_int(duration_ms) is None:
                entry = await _extract_bilibili_video_info(normalized_video_id)
                duration_ms = _coerce_positive_int((entry or {}).get("duration_ms"))

        _ensure_bilibili_duration_allowed(duration_ms, video_id=normalized_video_id, title=title)

        if not play_now:
            item = QueueItem(
                track_id=f"bilibili:{normalized_video_id}",
                title=title,
                artist=artist,
                album=album,
                duration=duration_ms,
                cover_url=artwork_url,
                source_url="",
            )
            session.add(item)
            session.commit()
            _schedule_ts_description_update()
            return int(item.id), False

        if play_request_generation is None:
            play_request_generation = await _begin_play_request()
        if not await _is_play_request_current(play_request_generation):
            raise HTTPException(status_code=409, detail="bilibili playback request was superseded by a newer command")
        duration_ms, artist, album, artwork_url = await _hydrate_bilibili_track_metadata(
            video_id=normalized_video_id,
            title=title,
            artist=artist,
            album=album,
            artwork_url=artwork_url,
            duration_ms=duration_ms,
        )

        if not await _is_play_request_current(play_request_generation):
            raise HTTPException(status_code=409, detail="bilibili playback request was superseded by a newer command")

        source_url, resolved_duration_ms, resolved_artist, resolved_album, resolved_artwork_url = await _resolve_bilibili_playback_payload(
            video_id=normalized_video_id,
            artist=artist,
            album=album,
            artwork_url=artwork_url,
            duration_ms=duration_ms,
        )

        if not await _is_play_request_current(play_request_generation):
            raise HTTPException(status_code=409, detail="bilibili playback request was superseded by a newer command")

        final_artist = resolved_artist or artist

        item = QueueItem(
            track_id=f"bilibili:{normalized_video_id}",
            title=title,
            artist=final_artist,
            album=resolved_album,
            duration=resolved_duration_ms,
            cover_url=resolved_artwork_url,
            source_url=source_url,
        )
        session.add(item)
        session.commit()

        _schedule_ts_description_update()

        await _start_resolved_queue_item(
            session, item, source_url=source_url, requested_by=requested_by,
            request_generation=play_request_generation,
        )

        return int(item.id), False
    except (HTTPException, httpx.HTTPError) as exc:
        if _is_transient_playback_error(exc) and (requested_page(video_id) is None or part_ref(normalized_video_id)):
            await _recover_failed_enqueue(session, item=item, fallback=QueueItem(
                track_id=f"bilibili:{normalized_video_id}", title=title, artist=artist, album=album,
                duration=duration_ms, cover_url=artwork_url, source_url=""),
                request_generation=play_request_generation, requested_by=requested_by, error=exc)
        raise
    finally:
        if play_request_generation is not None:
            await _clear_pending_play_request(request_generation=play_request_generation)
        session.close()


def _parse_bilibili_chat_video_id(arg: str) -> str:
    value = arg.strip()
    # TeamSpeak clients may wrap pasted links in URL markup.
    markup = re.fullmatch(r"\[url(?:=([^\]]+))?\](.*?)\[/url\]", value, re.IGNORECASE)
    if markup:
        value = markup.group(1) or markup.group(2)
    if re.fullmatch(r"BV[0-9A-Za-z]{10}", value):
        return value
    try:
        url = urlsplit(value)
        if (url.scheme in {"http", "https"} and url.hostname in
                {"bilibili.com", "www.bilibili.com", "m.bilibili.com"}
                and not url.username and not url.password and url.port in {None, 80, 443}):
            match = re.fullmatch(r"/video/(BV[0-9A-Za-z]{10})/?", url.path)
            if match:
                page = requested_page(value)
                # p=1 is the default page; keep the plain id so chat commands
                # and old callers see the same value as before.
                return f'{match[1]}?p={page}' if page is not None and page > 1 else match[1]
    except (ValueError, HTTPException):
        pass
    return ""


async def _run_bilibili_chat_request(video_id: str, *, play_now: bool,
                                      invoker_name: str, target_mode: int,
                                      request_generation: int | None) -> None:
    async def reply(text: str) -> None:
        await voice.send_notice(text[:700], target_mode=target_mode)

    try:
        metadata = await _extract_bilibili_video_info(video_id)
        if request_generation is not None and not await _is_play_request_current(request_generation):
            raise HTTPException(status_code=409, detail="bilibili chat request was superseded")
        item_id, _ = await _enqueue_bilibili_song(
            video_id=metadata.get('part_key') or video_id, title=str(metadata.get("title") or video_id),
            artist=str(metadata.get("artist") or ""), album=str(metadata.get("album") or ""),
            duration_ms=_coerce_positive_int(metadata.get("duration_ms")),
            artwork_url=str(metadata.get("artwork_url") or ""),
            play_now=play_now, requested_by=invoker_name,
            request_generation=request_generation,
        )
    except HTTPException as exc:
        if exc.status_code == 409:
            text = "B站播放请求已被新的播放或停止指令替代。"
        elif exc.status_code in {401, 402, 403, 404}:
            text = "B站视频不可访问，可能已下架、需要登录或存在地区限制，请换一个视频。"
        elif exc.status_code == 400:
            text = "B站视频无法点播，请检查 BV 号及视频时长限制。"
        else:
            text = "B站音频解析或加载失败，请稍后重试或换一个视频。"
        await reply(text)
        return
    except Exception as exc:
        logger.warning("Bilibili chat request failed: %s", type(exc).__name__)
        await reply("B站音频解析或播放失败，请稍后重试或换一个视频。")
        return
    finally:
        if request_generation is not None:
            await _clear_pending_play_request(request_generation=request_generation)
    action = "已开始播放" if play_now else "已加入队列"
    await reply(f"B站{action}: #{item_id} {metadata.get('title') or video_id}")


def _finish_bilibili_chat_task(task: asyncio.Task) -> None:
    _bilibili_chat_tasks.discard(task)
    if not task.cancelled() and task.exception() is not None:
        logger.warning("Bilibili chat task failed: %s", type(task.exception()).__name__)


async def _start_chat_bilibili_playback(first_id: int) -> None:
    """Start the first queued item, superseding whatever is playing."""
    request_generation = await _begin_play_request(int(first_id))
    await _clear_pending_play_request(request_generation=request_generation)
    if await _is_play_request_current(request_generation):
        await _continue_auto_play(
            None,
            repeat_finished=False,
            preferred_item_id=int(first_id),
            report_initial_error=True,
            requested_by="chat",
        )


async def _handle_bilibili_collection_chat(cmd: str, arg: str, reply) -> None:
    """Queue a whole favourite folder or UGC season from a chat command."""
    raw = (arg or "").strip()
    if not raw:
        await reply(
            "用法: 合集 <合集链接或合集内视频链接>；收藏夹 <收藏夹链接或 media_id>。"
        )
        return

    ref = parse_collection_url(raw)
    if ref is None and cmd == "bilibili_fav" and raw.isdigit():
        ref = CollectionRef("fav", int(raw))
    if ref is None:
        video_id = _extract_bilibili_video_id(raw)
        if video_id:
            try:
                view = await asyncio.to_thread(_fetch_bilibili_view_sync, video_id)
            except HTTPException:
                view = {}
            pages = view.get("pages") if isinstance(view.get("pages"), list) else []
            if len(pages) > 1:
                try:
                    result = await _enqueue_bilibili_pages(
                        AddBilibiliQueueRequest(
                            video_id=video_id,
                            include_all_pages=True,
                            title=str(view.get("title") or video_id),
                            cover_url="",
                        )
                    )
                except HTTPException as exc:
                    await reply(f"加入分P失败: {exc.detail}")
                    return
                message = f"已加入 {result['count']} 个分P"
                if result.get("skipped"):
                    message += f"，跳过 {result['skipped']} 个超长视频"
                try:
                    await _start_chat_bilibili_playback(int(result["id"]))
                except HTTPException as exc:
                    await reply(message + f"，但开始播放失败: {exc.detail}")
                    return
                except Exception as exc:
                    logger.warning("bilibili page playback failed: %s", exc)
                    await reply(message + "，但开始播放失败。")
                    return
                await reply(message + "，已开始播放。")
                return
            ref = season_ref_from_view(view)
    if ref is None:
        await reply("没有识别出收藏夹或合集，请粘贴 B 站收藏夹 / 合集链接。")
        return

    cookie = _get_admin_bilibili_cookie_or_none()
    try:
        preview = await asyncio.to_thread(
            fetch_collection, ref, limit=100, cookie=cookie
        )
    except HTTPException as exc:
        await reply(f"读取{'收藏夹' if ref.kind == 'fav' else '合集'}失败: {exc.detail}")
        return
    except Exception as exc:
        logger.warning("bilibili collection chat lookup failed: %s", exc)
        await reply("读取收藏夹或合集失败，请稍后重试。")
        return

    if not preview.items:
        await reply("这个收藏夹或合集里没有可播放的视频。")
        return

    try:
        ids, skipped = await asyncio.to_thread(_insert_bilibili_collection_rows, preview)
    except HTTPException as exc:
        await reply(str(exc.detail))
        return

    label = "收藏夹" if preview.kind == "fav" else "合集"
    message = f"已加入{label}「{preview.title}」 {len(ids)} 个视频"
    if skipped:
        message += f"，跳过 {skipped} 个超长视频"
    try:
        await _start_chat_bilibili_playback(ids[0])
    except HTTPException as exc:
        await reply(message + f"，但开始播放失败: {exc.detail}")
        return
    except Exception as exc:
        logger.warning("bilibili collection playback failed: %s", exc)
        await reply(message + "，但开始播放失败。")
        return
    await reply(message + "，已开始播放。")


async def _bridge_spotify_track(
    track: SpotifyTrack,
    *,
    play_now: bool,
    requested_by: str,
) -> tuple[int, str, str, str] | None:
    """Resolve one Spotify track through configured backend provider(s) and enqueue it."""
    query = track.search_query
    if not query:
        return None
    target = str(settings.spotify_bridge_target or "auto").strip().lower()
    if target == "auto":
        providers = ["ytdlp", "netease", "qqmusic", "kugou"]
    else:
        providers = [target]

    for prov in providers:
        try:
            if prov == "ytdlp":
                if not settings.ytdlp_enabled:
                    continue
                found = await asyncio.to_thread(
                    search_ytdlp,
                    query,
                    limit=1,
                    cookies_file=_active_ytdlp_cookies_file(),
                    proxy=str(settings.ytdlp_proxy or ""),
                )
                if not found:
                    continue
                chosen = dict(found[0])
                if not chosen.get("cover_url") and track.artwork_url:
                    chosen["cover_url"] = track.artwork_url
                ids = await asyncio.to_thread(_insert_universal_queue_rows, [chosen])
                if not ids:
                    continue
                if play_now:
                    await _continue_auto_play(
                        None,
                        repeat_finished=False,
                        preferred_item_id=ids[0],
                        report_initial_error=True,
                        requested_by=requested_by,
                    )
                return ids[0], str(chosen.get("title") or track.title), str(chosen.get("artist") or track.artist), "ytdlp"

            if prov == "netease":
                if not settings.netease_enabled:
                    continue
                raw = await netease.search(keywords=query, limit=1)
                meta = _extract_song_meta_from_search_first(raw)
                if meta is None:
                    continue
                sid, title, artist = meta
                qid, _ = await _enqueue_netease_song(
                    song_id=sid,
                    title=title or track.title,
                    artist=artist or track.artist,
                    play_now=play_now,
                    requested_by=requested_by,
                    duration_ms=track.duration_ms,
                    artwork_url=track.artwork_url,
                )
                return qid, title or track.title, artist or track.artist, "netease"

            if prov == "qqmusic":
                if not settings.qqmusic_enabled:
                    continue
                res = await qqmusic.search_songs(query, limit=1, page=1)
                songs = res.get("songs") or []
                if not songs:
                    continue
                s0 = songs[0] or {}
                mid = str(s0.get("mid") or s0.get("songmid") or "").strip()
                if not mid:
                    continue
                title = str(s0.get("name") or s0.get("title") or track.title).strip()
                artist = ", ".join(
                    str(a.get("name") or "")
                    for a in (s0.get("singer") or [])
                    if isinstance(a, dict) and a.get("name")
                ) or track.artist
                album_mid = str((s0.get("album") or {}).get("mid") or "") if isinstance(s0.get("album"), dict) else ""
                qid, _ = await _enqueue_qqmusic_song(
                    song_mid=mid,
                    title=title,
                    artist=artist,
                    play_now=play_now,
                    requested_by=requested_by,
                    album_mid=album_mid,
                    duration_ms=track.duration_ms,
                    defer_stream=not play_now,
                )
                return qid, title, artist, "qqmusic"

            if prov == "kugou":
                if not settings.kugou_enabled:
                    continue
                res = await kugou.search(query, limit=1, page=1)
                songs = res.get("songs") or []
                if not songs:
                    continue
                s0 = songs[0]
                qid = await _enqueue_kugou_song(
                    song_id=s0["id"],
                    title=s0["name"] or track.title,
                    artist=s0["artist"] or track.artist,
                    album=s0.get("album") or "",
                    duration_ms=s0.get("duration_ms") or track.duration_ms,
                    cover_url=s0.get("cover_url") or track.artwork_url,
                    play_now=play_now,
                    requested_by=requested_by,
                )
                return qid, s0["name"] or track.title, s0["artist"] or track.artist, "kugou"
        except Exception as exc:
            logger.debug("spotify bridge provider %s failed for %r: %s", prov, query, exc)
            continue
    return None


async def _enqueue_spotify_ref(
    ref: SpotifyRef,
    *,
    play_now: bool,
    requested_by: str,
) -> dict[str, Any]:
    if not settings.spotify_bridge_enabled:
        raise HTTPException(status_code=403, detail="Spotify 链接桥接功能未启用（可在 Web 设置 → 通用音源 中开启）")
    max_items = int(settings.ytdlp_max_playlist_items or 50)
    try:
        collection: SpotifyCollection = await fetch_spotify_metadata(ref, max_tracks=max_items)
    except SpotifyBridgeError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    added = 0
    failed = 0
    first_queue_id: int | None = None
    first_title = collection.title
    first_artist = ""
    matched_provider = ""

    for track in collection.tracks:
        bridged = await _bridge_spotify_track(
            track,
            play_now=bool(play_now and added == 0),
            requested_by=requested_by,
        )
        if bridged is None:
            failed += 1
            continue
        qid, title, artist, prov = bridged
        if first_queue_id is None:
            first_queue_id = qid
            first_title = title
            first_artist = artist
            matched_provider = prov
        added += 1

    if added == 0:
        raise HTTPException(status_code=404, detail="Spotify 曲目未能在当前可用音源中匹配到可播放版本")

    if not play_now:
        await _auto_start_if_idle(requested_by=requested_by)

    return {
        "kind": collection.kind,
        "title": collection.title,
        "added": added,
        "failed": failed,
        "queue_id": first_queue_id,
        "first_title": first_title,
        "first_artist": first_artist,
        "matched_provider": matched_provider,
    }


async def _handle_internal_ui_action(
    action: str,
    *,
    invoker_name: str,
    reply,
) -> None:
    global _repeat_mode
    act = (action or "").strip().lower()
    if act == "toggle_pause":
        st = await voice.get_status()
        cur = str(getattr(st, "state", "") or "").strip().upper()
        if cur == "STATE_PAUSED":
            await voice.resume()
            await _mark_playback_resumed()
        elif cur in ("STATE_PLAYING", "STATE_BUFFERING"):
            await voice_pause()
        else:
            await voice_play()
        return
    if act == "next":
        await voice_skip()
        return
    if act == "toggle_shuffle":
        new_val = not _shuffle_enabled
        await _set_shuffle_enabled(new_val)
        await reply(f"🔀 已切换为{'随机播放' if new_val else '顺序播放'}")
        return
    if act == "cycle_repeat":
        order = ("once", "all", "one", "none")
        idx = order.index(_repeat_mode) if _repeat_mode in order else 0
        _repeat_mode = order[(idx + 1) % len(order)]
        labels = {"once": "播完停止", "all": "列表循环", "one": "单曲循环", "none": "播完移出"}
        await reply(f"🔁 循环模式已切换为：{labels.get(_repeat_mode, _repeat_mode)}")
        return
    if act in ("vol_down", "vol_up"):
        st = await voice.get_status()
        cur_v = int(getattr(st, "volume_percent", 100) or 100)
        delta = -10 if act == "vol_down" else 10
        new_v = max(0, min(200, cur_v + delta))
        await voice.set_volume(new_v)
        session = new_session()
        try:
            row = session.get(Secret, "voice_volume")
            if not row:
                session.add(Secret(key="voice_volume", value=str(new_v)))
            else:
                row.value = str(new_v)
            session.commit()
        finally:
            session.close()
        return
    if act == "stop":
        await voice_stop()
        return
    if act == "queue":
        session = new_session()
        try:
            total = int(session.execute(select(func.count(QueueItem.id))).scalar() or 0)
            rows = session.execute(select(QueueItem).order_by(queue_rank).limit(8)).scalars().all()
            if not rows:
                await reply("📜 播放队列为空")
                return
            lines = [f"#{r.id} {r.title} - {r.artist}".strip(" -") for r in rows]
            await reply(f"📜 队列（前 {len(lines)} / 共 {total} 首）：\n" + "\n".join(lines))
        finally:
            session.close()
        return


async def _handle_chat_command(
    invoker_name: str,
    message: str,
    *,
    target_mode: int = 2,
    invoker_unique_id: str = "",
) -> None:
    raw = (message or "")
    msg = raw.strip()
    if not msg:
        return

    is_internal_ui = int(target_mode) == 4
    reply_target_mode = 2 if is_internal_ui else int(target_mode)

    async def reply(text: str) -> None:
        t = (text or "").strip()
        if not t:
            return
        for chunk in split_chat_chunks(t, max_bytes=900):
            await voice.send_notice(chunk, target_mode=reply_target_mode)

    overrides = normalize_command_overrides(settings.chat_command_overrides)

    if is_internal_ui:
        if msg.startswith("ui:"):
            try:
                await _handle_internal_ui_action(msg[3:], invoker_name=invoker_name, reply=reply)
            except Exception as exc:
                logger.warning("internal ui action %s failed: %s", msg, exc)
            return
        if msg.startswith("cmd:"):
            rest = msg[4:].strip()
            if not rest:
                return
            parts = rest.split(None, 1)
            cmd = parts[0].strip().lower()
            arg = parts[1].strip() if len(parts) > 1 else ""
            if not is_command_enabled(cmd, overrides):
                await reply(f"指令 `{cmd}` 已在 Web 设置中禁用")
                return
        else:
            return
    else:
        cmd, arg = parse_chat_message(
            msg,
            prefix=str(settings.chat_command_prefix or ""),
            require_prefix=bool(settings.chat_command_require_prefix),
            overrides=overrides,
        )
        if not cmd:
            return

    invoker_key = _ts_playlist_result_key(
        invoker_unique_id=invoker_unique_id,
        invoker_name=invoker_name,
    )

    try:
        if cmd in {"save_queue", "load_queue", "list_saved_queues"}:
            if not settings.saved_queues_enabled:
                await reply("已存队列功能未启用（可在 Web 设置 → 队列与上传 中开启）")
                return
            if cmd == "list_saved_queues":
                session = new_session()
                try:
                    items = list_saved_queues(session)
                finally:
                    session.close()
                if not items:
                    await reply("暂无已保存的队列清单，使用 !save <名称> 保存当前队列")
                    return
                lines = [f"{i}. {q['name']}（{q['item_count']} 首）" for i, q in enumerate(items, start=1)]
                await reply("已保存队列清单（使用 !load <名称> 替换加载，!load -a <名称> 追加）：\n" + "\n".join(lines))
                return
            if cmd == "save_queue":
                if not arg:
                    await reply("用法: !save <清单名称>")
                    return
                session = new_session()
                try:
                    saved = save_current_queue(session, name=arg, overwrite=True)
                except SavedQueueError as exc:
                    await reply(str(exc))
                    return
                finally:
                    session.close()
                extra = f"（已跳过 {saved['skipped_uploads']} 首临时上传文件）" if saved.get("skipped_uploads") else ""
                await reply(f"已保存队列「{saved['name']}」（共 {saved['item_count']} 首）{extra}")
                return
            if cmd == "load_queue":
                append_mode = False
                load_target = arg.strip()
                if load_target.startswith("-a ") or load_target.startswith("--append "):
                    append_mode = True
                    load_target = load_target.split(None, 1)[1].strip()
                if not load_target:
                    await reply("用法: !load [-a] <清单名称>")
                    return
                result = await _load_saved_queue_internal(
                    name=load_target,
                    mode="append" if append_mode else "replace",
                    auto_play=True,
                    requested_by=invoker_name or "chat",
                )
                action_label = "追加" if append_mode else "替换加载"
                await reply(f"已{action_label}队列「{result['name']}」（{result['loaded_count']} 首）")
                return

        if cmd in {"kugou_play", "kugou_add"}:
            if not settings.kugou_enabled:
                await reply("酷狗音乐音源未启用")
                return
            if not arg:
                await reply("用法: kg <关键词>（立即播放）；kgadd <关键词>（加入队列）")
                return
            res = await kugou.search(arg, limit=1, page=1)
            songs = res.get("songs") or []
            if not songs:
                await reply(f"酷狗未找到相关歌曲: {arg}")
                return
            s0 = songs[0]
            item_id = await _enqueue_kugou_song(
                song_id=s0["id"],
                title=s0["name"],
                artist=s0["artist"],
                album=s0["album"],
                duration_ms=s0.get("duration_ms"),
                cover_url=s0.get("cover_url") or "",
                play_now=(cmd == "kugou_play"),
                requested_by=invoker_name or "chat",
            )
            label = f"{s0['name']} - {s0['artist']}".strip(" -")
            await reply(f"{'正在播放' if cmd == 'kugou_play' else '已加入队列'}[酷狗]: #{item_id} {label}")
            return

        if cmd in {"jellyfin_play", "jellyfin_add"}:
            if not jellyfin.enabled:
                await reply("Jellyfin 音乐库未启用（可在 Web 设置 → Jellyfin 音乐库 中配置开启）")
                return
            if not arg:
                await reply("用法: jf <关键词>（立即播放）；jfadd <关键词>（加入队列）")
                return
            res = await jellyfin.search(arg, limit=1, offset=0)
            songs = res.get("songs") or []
            if not songs:
                await reply(f"Jellyfin 未找到相关歌曲: {arg}")
                return
            s0 = songs[0]
            item_id = await _enqueue_jellyfin_song(
                item_id=s0["id"],
                title=s0["name"],
                artist=s0["artist"],
                album=s0["album"],
                duration_ms=s0.get("duration_ms"),
                cover_url=s0.get("cover_url") or "",
                play_now=(cmd == "jellyfin_play"),
                requested_by=invoker_name or "chat",
            )
            label = f"{s0['name']} - {s0['artist']}".strip(" -")
            await reply(f"{'正在播放' if cmd == 'jellyfin_play' else '已加入队列'}[Jellyfin]: #{item_id} {label}")
            return

        if cmd in {"bilibili_season", "bilibili_fav"}:
            _require_source_enabled(settings.bilibili_enabled, "B站")
            await _handle_bilibili_collection_chat(cmd, arg, reply)
            return

        if cmd in {"ytdlp_play", "ytdlp_add"}:
            _require_source_enabled(settings.ytdlp_enabled, "yt-dlp")
            query_or_url = strip_chat_url(arg)
            if not query_or_url:
                await reply("用法: yt <关键词或链接>（立即播放）；ytadd <关键词或链接>（加入队列）。")
                return
            play_now = cmd == "ytdlp_play"
            try:
                cookies_path = _active_ytdlp_cookies_file()
                if is_http_url(query_or_url):
                    resolved = await asyncio.to_thread(
                        resolve_ytdlp_url,
                        query_or_url,
                        allow_playlist=False,
                        max_playlist_items=1,
                        max_duration_minutes=_int_setting(settings.ytdlp_max_duration_minutes, 180),
                        allow_private=bool(settings.direct_url_allow_private),
                        cookies_file=cookies_path,
                        proxy=str(settings.ytdlp_proxy or ""),
                    )
                    track = resolved["items"][0]
                else:
                    found = await asyncio.to_thread(
                        search_ytdlp,
                        query_or_url,
                        limit=1,
                        cookies_file=cookies_path,
                        proxy=str(settings.ytdlp_proxy or ""),
                    )
                    if not found:
                        await reply(f"yt-dlp 未找到匹配内容: {query_or_url}")
                        return
                    track = found[0]
                ids = _insert_universal_queue_rows([track])
                if play_now:
                    await _continue_auto_play(
                        None,
                        repeat_finished=False,
                        preferred_item_id=ids[0],
                        report_initial_error=True,
                        requested_by=invoker_name or "chat",
                    )
                    await reply(f"正在播放: {track['title']}")
                else:
                    await reply(f"已加入队列: {track['title']}")
            except (UniversalSourceError, HTTPException) as exc:
                detail = exc.detail if isinstance(exc, HTTPException) else str(exc)
                await reply(f"yt-dlp 点播失败: {detail}")
            return

        if cmd in {"url_play", "url_add"}:
            _require_source_enabled(settings.direct_url_enabled, "直链/电台")
            raw_url = strip_chat_url(arg)
            if not raw_url:
                await reply("用法: 直链|url <http(s)音频链接>（立即播放）；urladd <链接>（加入队列）。")
                return
            try:
                track = await asyncio.to_thread(
                    build_direct_url_track,
                    raw_url,
                    allow_private=bool(settings.direct_url_allow_private),
                )
                ids = _insert_universal_queue_rows([track])
                if cmd == "url_play":
                    await _continue_auto_play(
                        None,
                        repeat_finished=False,
                        preferred_item_id=ids[0],
                        report_initial_error=True,
                        requested_by=invoker_name or "chat",
                    )
                    await reply(f"正在播放直链: {track['title']}")
                else:
                    await reply(f"已加入队列（直链）: {track['title']}")
            except (UniversalSourceError, HTTPException) as exc:
                detail = exc.detail if isinstance(exc, HTTPException) else str(exc)
                await reply(f"直链点播失败: {detail}")
            return

        if cmd in {"local_play", "local_add"}:
            _require_source_enabled(settings.local_music_enabled, "本地音频")
            if not arg:
                await reply("用法: 本地|local <文件名关键词>（立即播放）；localadd <关键词>（加入队列）。")
                return
            try:
                local_root = resolve_local_root(settings.local_music_dir, REPO_ROOT)
                listing = await asyncio.to_thread(list_local_audio, local_root, query=arg, limit=1)
                if not listing["exists"]:
                    await reply("本地音频目录尚未创建或未挂载。")
                    return
                if not listing["items"]:
                    await reply(f"本地音频未找到: {arg}")
                    return
                track = listing["items"][0]
                ids = _insert_universal_queue_rows([track])
                if cmd == "local_play":
                    await _continue_auto_play(
                        None,
                        repeat_finished=False,
                        preferred_item_id=ids[0],
                        report_initial_error=True,
                        requested_by=invoker_name or "chat",
                    )
                    await reply(f"正在播放本地音频: {track['title']}")
                else:
                    await reply(f"已加入队列（本地）: {track['title']}")
            except (UniversalSourceError, HTTPException) as exc:
                detail = exc.detail if isinstance(exc, HTTPException) else str(exc)
                await reply(f"本地音频点播失败: {detail}")
            return

        if cmd in {"bilibili_play", "bilibili_add"}:
            _require_source_enabled(settings.bilibili_enabled, "B站")
            video_id = _parse_bilibili_chat_video_id(arg)
            if not video_id:
                await reply("用法: b站 <BV号或完整B站视频链接>（立即播放）；点播b站 <BV号或链接>（加入队列）。BV号应为 BV 加 10 位字母或数字。")
                return
            if len(_bilibili_chat_tasks) >= _BILIBILI_CHAT_MAX_PENDING:
                await reply("B站点播任务较多，请稍后再试。")
                return
            play_now = cmd == "bilibili_play"
            # Reserve ordering before the background metadata lookup can yield
            # to a newer chat/Web play or stop command.
            request_generation = await _begin_play_request() if play_now else None
            task = asyncio.create_task(_run_bilibili_chat_request(
                video_id, play_now=play_now,
                invoker_name=invoker_name, target_mode=reply_target_mode,
                request_generation=request_generation,
            ))
            _bilibili_chat_tasks.add(task)
            task.add_done_callback(_finish_bilibili_chat_task)
            return
        if cmd in ("help", "h"):
            await reply(_format_help())
            return

        if cmd in ("now", "np", "status"):
            st = await voice.get_status()
            session = new_session()
            try:
                q_total = int(session.execute(select(func.count(QueueItem.id))).scalar() or 0)
            finally:
                session.close()
            title = (st.now_playing_title or "").strip()
            if title:
                await reply(f"当前: {title}\n状态: {st.state} / 音量: {st.volume_percent} / 队列: {q_total}")
            else:
                await reply(f"当前: (空闲)\n状态: {st.state} / 音量: {st.volume_percent} / 队列: {q_total}")
            return

        if cmd == "queue":
            session = new_session()
            try:
                total = int(session.execute(select(func.count(QueueItem.id))).scalar() or 0)
                rows = session.execute(select(QueueItem).order_by(queue_rank).limit(5)).scalars().all()
                if not rows:
                    await reply("队列为空")
                    return
                lines = [f"#{r.id} {r.title} - {r.artist}".strip(" -") for r in rows]
                await reply(f"队列(前{len(lines)}/共{total}):\n" + "\n".join(lines))
                return
            finally:
                session.close()

        if cmd == "clear":
            session = new_session()
            try:
                result = await _clear_queue_internal(session)
            finally:
                session.close()
            await reply(f"已清空播放队列（{result['removed_count']} 首）")
            return

        if cmd in ("random", "order"):
            requested_mode = arg.strip().lower()
            if cmd == "random" and requested_mode in ("off", "0", "false", "关", "关闭"):
                enabled = False
            elif cmd == "order" and requested_mode in ("random", "on", "1", "true", "开"):
                enabled = True
            else:
                enabled = cmd == "random"
            await _set_shuffle_enabled(enabled)
            mode = "随机播放" if enabled else "顺序播放"
            if enabled:
                try:
                    st = await voice.get_status()
                    cur = str(getattr(st, "state", "") or "").strip().upper()
                    if cur == "STATE_IDLE" and not _recovery_status_payload()["pending"]:
                        await _continue_auto_play(None, repeat_finished=False)
                except Exception:
                    pass
            await reply(f"已切换为{mode}")
            return

        selected_playlist: dict[str, str] | None = None
        if cmd == "playlist" and arg[:3].lower() == "id:":
            playlist_id = arg[3:].strip()
            if not re.fullmatch(r"[0-9]+", playlist_id) or not playlist_id.lstrip("0"):
                await reply("歌单 ID 必须为正整数，用法: playlist id:<ID>")
                return
            selected_playlist = {"id": playlist_id.lstrip("0"), "name": ""}
        elif cmd == "playlist":
            if not arg:
                await reply("用法: playlist <歌单关键词|id:ID|歌单链接/分享文案>")
                return
            resolved_pl = await resolve_share_text(arg)
            if resolved_pl and resolved_pl.kind == "playlist":
                if resolved_pl.platform == "netease":
                    _require_source_enabled(settings.netease_enabled, "网易云音乐")
                    selected_playlist = {"id": resolved_pl.item_id, "name": ""}
                elif resolved_pl.platform == "qqmusic":
                    _require_source_enabled(settings.qqmusic_enabled, "QQ 音乐")
                    qq_tracks = await _enqueue_qq_playlist_by_id(resolved_pl.item_id, requested_by=invoker_name or "chat")
                    await reply(_qq_playlist_import_notice(qq_tracks))
                    return
                elif resolved_pl.platform == "spotify":
                    sp_kind, sp_id = resolved_pl.item_id.split(":", 1) if ":" in resolved_pl.item_id else ("playlist", resolved_pl.item_id)
                    sp_res = await _enqueue_spotify_ref(
                        SpotifyRef(kind=sp_kind, item_id=sp_id),
                        play_now=False,
                        requested_by=invoker_name or "chat",
                    )
                    suffix = f"（{sp_res['failed']} 首未匹配）" if sp_res.get("failed") else ""
                    await reply(f"已桥接 Spotify 歌单《{sp_res['title']}》，加入 {sp_res['added']} 首{suffix}")
                    return
                elif resolved_pl.platform == "youtube":
                    _require_source_enabled(settings.ytdlp_enabled, "yt-dlp")
                    resolved_yt = await asyncio.to_thread(
                        resolve_ytdlp_url,
                        resolved_pl.resolved_url,
                        allow_playlist=True,
                        max_playlist_items=int(settings.ytdlp_max_playlist_items or 50),
                        max_duration_minutes=_int_setting(settings.ytdlp_max_duration_minutes, 180),
                        allow_private=bool(settings.direct_url_allow_private),
                        cookies_file=_active_ytdlp_cookies_file(),
                        proxy=str(settings.ytdlp_proxy or ""),
                    )
                    ids = _insert_universal_queue_rows(resolved_yt["items"])
                    await _auto_start_if_idle(requested_by=invoker_name or "chat")
                    await reply(f"已从 YouTube 歌单加入 {len(ids)} 首曲目")
                    return
            if selected_playlist is None:
                raw = await netease.search(keywords=arg, limit=5, type_=1000)
                playlists = _extract_playlist_search_items(raw)
                if not playlists:
                    await reply("没有找到网易云歌单")
                    return
                _remember_ts_playlist_results(invoker_key, playlists)
                lines: list[str] = []
                for index, playlist in enumerate(playlists, start=1):
                    detail = f"{playlist['name']}"
                    creator = playlist.get("creator") or ""
                    track_count = playlist.get("track_count") or ""
                    suffix = ""
                    if creator:
                        suffix += f" - {creator}"
                    if track_count:
                        suffix += f" ({track_count}首)"
                    lines.append(f"{index}. {detail}{suffix} [id={playlist['id']}]")
                await reply("网易云歌单搜索结果（使用 select <编号> 加入队列）：\n" + "\n".join(lines))
                return

        if cmd == "select":
            if not arg:
                await reply("用法: select <歌单编号>")
                return
            playlists = _get_ts_playlist_results(invoker_key)
            selection_token = arg.split()[0].strip()
            try:
                selection = int(selection_token)
            except ValueError:
                selection = -1
            if 1 <= selection <= len(playlists):
                selected_playlist = playlists[selection - 1]
            else:
                selected_playlist = next(
                    (playlist for playlist in playlists if playlist.get("id") == selection_token),
                    None,
                )
            if selected_playlist is None:
                await reply("歌单编号无效，请先使用 playlist 搜索")
                return

        if selected_playlist is not None:
            playlist_id = selected_playlist["id"]

            cookie = _get_admin_cookie_or_none()
            detail = await netease.playlist_detail(playlist_id=playlist_id, cookie=cookie)
            playlist_name, tracks = await _load_netease_playlist_tracks(detail, cookie=cookie)
            if not tracks:
                await reply("歌单为空，或网易云未返回可用歌曲")
                return

            added = 0
            failed = 0
            for track in tracks:
                normalized = _normalize_netease_song(track)
                if normalized is None:
                    failed += 1
                    continue
                try:
                    await _enqueue_netease_song(
                        song_id=str(normalized["song_id"]),
                        title=str(normalized["title"]),
                        artist=str(normalized["artist"]),
                        play_now=False,
                        requested_by=invoker_name,
                        album=str(normalized.get("album") or ""),
                        duration_ms=normalized.get("duration_ms"),
                        artwork_url=str(normalized.get("artwork_url") or ""),
                    )
                    added += 1
                except Exception:
                    failed += 1

            auto_started = False
            if added:
                try:
                    st = await voice.get_status()
                    cur = str(getattr(st, "state", "") or "").strip().upper()
                    if cur == "STATE_IDLE" and not _recovery_status_payload()["pending"]:
                        await _continue_auto_play(None, repeat_finished=False)
                        auto_started = _current_queue_item_id is not None
                except Exception:
                    pass
            label = playlist_name or selected_playlist.get("name") or playlist_id
            status = f"已从歌单《{label}》加入 {added} 首歌曲"
            if failed:
                status += f"，{failed} 首失败"
            if auto_started:
                status += "，已开始播放"
            await reply(status)
            return

        if cmd == "pause":
            await voice_pause()
            await reply("已暂停")
            return

        if cmd in ("resume", "continue"):
            await voice.resume()
            await _mark_playback_resumed()
            await reply("已恢复")
            return

        if cmd == "stop":
            await voice_stop()
            await reply("已停止")
            return

        if cmd == "skip":
            result = await voice_skip()
            if result["action"] == "skipped_and_next":
                await reply("已跳过当前歌曲并播放下一首")
            else:
                await reply("当前没有正在播放的歌曲")
            return

        if cmd in ("vol", "volume"):
            if not arg:
                await reply("用法: vol <0-200>")
                return
            try:
                v = int(arg)
            except ValueError:
                await reply("用法: vol <0-200>")
                return
            v = max(0, min(200, v))
            await voice.set_volume(v)
            session = new_session()
            try:
                row = session.get(Secret, "voice_volume")
                if not row:
                    row = Secret(key="voice_volume", value=str(v))
                    session.add(row)
                else:
                    row.value = str(v)
                session.commit()
            finally:
                session.close()
            await reply(f"音量已设置为 {v}")
            return

        if cmd == "fx":
            preset_list_hint = "/".join(VALID_FX_PRESETS)
            if not arg:
                fx = await voice.get_audio_fx()
                await reply(
                    f"音效: preset={fx.preset} pan={fx.pan:.2f} width={fx.width:.2f} swap_lr={int(fx.swap_lr)} bass_db={fx.bass_db:.1f} reverb_mix={fx.reverb_mix:.2f}\n"
                    f"用法: fx preset <{preset_list_hint}> | fx pan <-1..1> | fx width <0..3> | fx swap <on|off> | fx bass <0..18> | fx reverb <0..1> | fx reset"
                )
                return

            parts = [p for p in arg.split() if p]
            sub = (parts[0] if parts else "").strip().lower()

            if sub == "reset":
                await voice.set_audio_fx(pan=0.0, width=1.0, swap_lr=False, bass_db=0.0, reverb_mix=0.0, preset="none")
                fx = await voice.get_audio_fx()
                await reply(
                    f"已重置音效: preset={fx.preset} pan={fx.pan:.2f} width={fx.width:.2f} swap_lr={int(fx.swap_lr)} bass_db={fx.bass_db:.1f} reverb_mix={fx.reverb_mix:.2f}"
                )
                return

            direct_preset = normalize_fx_preset(sub) if len(parts) == 1 else None
            if direct_preset is not None:
                await voice.set_audio_fx(preset=direct_preset)
                fx = await voice.get_audio_fx()
                await reply(f"音效预设已切换为: {fx.preset}")
                return

            if len(parts) < 2:
                await reply(f"用法: fx preset <{preset_list_hint}> | fx pan <-1..1> | fx width <0..3> | fx swap <on|off> | fx bass <0..18> | fx reverb <0..1> | fx reset")
                return

            val = parts[1].strip().lower()
            if sub == "preset":
                chosen_preset = normalize_fx_preset(val)
                if chosen_preset is None:
                    await reply(f"不支持的预设「{val}」，可选: {preset_list_hint}")
                    return
                await voice.set_audio_fx(preset=chosen_preset)
            elif sub == "pan":
                try:
                    p = float(val)
                except ValueError:
                    await reply("用法: fx pan <-1..1>")
                    return
                await voice.set_audio_fx(pan=max(-1.0, min(1.0, p)))
            elif sub == "width":
                try:
                    w = float(val)
                except ValueError:
                    await reply("用法: fx width <0..3>")
                    return
                await voice.set_audio_fx(width=max(0.0, min(3.0, w)))
            elif sub == "swap":
                on = val in ("1", "true", "on", "yes", "y", "开")
                off = val in ("0", "false", "off", "no", "n", "关")
                if not (on or off):
                    await reply("用法: fx swap <on|off>")
                    return
                await voice.set_audio_fx(swap_lr=bool(on))
            elif sub == "bass":
                try:
                    b = float(val)
                except ValueError:
                    await reply("用法: fx bass <0..18>")
                    return
                await voice.set_audio_fx(bass_db=max(0.0, min(18.0, b)))
            elif sub == "reverb":
                try:
                    m = float(val)
                except ValueError:
                    await reply("用法: fx reverb <0..1>")
                    return
                await voice.set_audio_fx(reverb_mix=max(0.0, min(1.0, m)))
            else:
                await reply(f"用法: fx preset <{preset_list_hint}> | fx pan <-1..1> | fx width <0..3> | fx swap <on|off> | fx bass <0..18> | fx reverb <0..1> | fx reset")
                return

            fx = await voice.get_audio_fx()
            await reply(
                f"音效已更新: preset={fx.preset} pan={fx.pan:.2f} width={fx.width:.2f} swap_lr={int(fx.swap_lr)} bass_db={fx.bass_db:.1f} reverb_mix={fx.reverb_mix:.2f}"
            )
            return

        if cmd == "desc":
            if not arg:
                await reply("用法: desc <内容>")
                return
            await voice.set_client_description(arg)
            await reply("简介已更新")
            return

        if cmd == "search":
            if not arg:
                await reply("用法: search [-n|-q|-k|-j] <关键词>")
                return
            search_platform = "netease"
            search_query = arg.strip()
            flag_map = {"-n": "netease", "-q": "qqmusic", "-k": "kugou", "-j": "jellyfin"}
            parts = search_query.split(None, 1)
            if len(parts) == 2 and parts[0].lower() in flag_map:
                search_platform = flag_map[parts[0].lower()]
                search_query = parts[1].strip()
            if not search_query:
                await reply("用法: search [-n|-q|-k|-j] <关键词>")
                return

            remembered: list[dict[str, Any]] = []
            lines: list[str] = []
            if search_platform == "qqmusic":
                _require_source_enabled(settings.qqmusic_enabled, "QQ 音乐")
                res = await qqmusic.search_songs(search_query, limit=5, page=1)
                for i, s in enumerate((res.get("songs") or [])[:5], start=1):
                    mid = str(s.get("mid") or s.get("songmid") or "")
                    title = str(s.get("name") or s.get("title") or "")
                    artist = ", ".join(str(a.get("name") or "") for a in (s.get("singer") or []) if isinstance(a, dict) and a.get("name"))
                    if not mid:
                        continue
                    remembered.append({"platform": "qqmusic", "id": mid, "title": title, "artist": artist})
                    lines.append(f"#{i} [QQ] {title} - {artist} [id={mid}]".strip())
            elif search_platform == "kugou":
                if not settings.kugou_enabled:
                    await reply("酷狗音乐音源未启用")
                    return
                res = await kugou.search(search_query, limit=5, page=1)
                for i, s in enumerate((res.get("songs") or [])[:5], start=1):
                    remembered.append({"platform": "kugou", "id": s["id"], "title": s["name"], "artist": s["artist"], "album": s["album"], "duration_ms": s.get("duration_ms"), "cover_url": s.get("cover_url") or ""})
                    lines.append(f"#{i} [酷狗] {s['name']} - {s['artist']}".strip())
            elif search_platform == "jellyfin":
                if not jellyfin.enabled:
                    await reply("Jellyfin 音乐库未启用")
                    return
                res = await jellyfin.search(search_query, limit=5, offset=0)
                for i, s in enumerate((res.get("songs") or [])[:5], start=1):
                    remembered.append({"platform": "jellyfin", "id": s["id"], "title": s["name"], "artist": s["artist"], "album": s["album"], "duration_ms": s.get("duration_ms"), "cover_url": s.get("cover_url") or ""})
                    lines.append(f"#{i} [Jellyfin] {s['name']} - {s['artist']}".strip())
            else:
                _require_source_enabled(settings.netease_enabled, "网易云音乐")
                raw = await netease.search(keywords=search_query, limit=5)
                songs = (((raw or {}).get("result") or {}).get("songs") or [])
                for i, s in enumerate(songs[:5], start=1):
                    sid = str((s or {}).get("id") or "")
                    title = str((s or {}).get("name") or "")
                    artist = _extract_netease_artist_names(s or {}) if isinstance(s, dict) else ""
                    if not sid:
                        continue
                    remembered.append({"platform": "netease", "id": sid, "title": title, "artist": artist})
                    lines.append(f"#{i} {title} - {artist} [id={sid}]".strip())

            if not remembered:
                await reply("没有找到结果")
                return
            _remember_ts_search_results(invoker_key, remembered)
            await reply("搜索结果（可用 play #序号 或 add #序号 精确点歌）：\n" + "\n".join(lines))
            return

        if cmd == "play" and not arg:
            session = new_session()
            first_item_id: int | None = None
            first_title = ""
            first_artist = ""
            try:
                first_item = session.execute(
                    select(QueueItem).order_by(queue_rank).limit(1)
                ).scalars().first()
                if first_item is not None:
                    first_item_id = int(first_item.id)
                    first_title = str(first_item.title or "").strip()
                    first_artist = str(first_item.artist or "").strip()
            finally:
                session.close()

            if first_item_id is None:
                await reply("播放队列为空")
                return
            await _continue_auto_play(None, repeat_finished=False,
                preferred_item_id=first_item_id, report_initial_error=True, requested_by=invoker_name or "ts")
            label = f"{first_title} - {first_artist}".strip(" -")
            await reply(f"已播放队列第一首: {label}")
            return

        if cmd in ("add", "play"):
            if not arg:
                await reply(f"用法: {cmd} <#序号|ID|分享文案/短链|关键词>")
                return

            play_now = cmd == "play"
            sel_idx = parse_selection_index(arg)
            if sel_idx is not None:
                cached_results = _get_ts_search_results(invoker_key)
                if not (1 <= sel_idx <= len(cached_results)):
                    await reply("序号无效，请先使用 search 搜索歌曲")
                    return
                chosen = cached_results[sel_idx - 1]
                plat = chosen["platform"]
                if plat == "qqmusic":
                    item_id, _ = await _enqueue_qqmusic_song(
                        song_mid=str(chosen["id"]),
                        title=str(chosen.get("title") or chosen["id"]),
                        artist=str(chosen.get("artist") or ""),
                        play_now=play_now,
                        requested_by=invoker_name or "chat",
                    )
                    await reply(f"{'立即播放' if play_now else '已加入队列'}[QQ]: #{item_id} {chosen.get('title')} - {chosen.get('artist')}".strip(" -"))
                    return
                if plat == "kugou":
                    item_id = await _enqueue_kugou_song(
                        song_id=str(chosen["id"]),
                        title=str(chosen.get("title") or chosen["id"]),
                        artist=str(chosen.get("artist") or ""),
                        album=str(chosen.get("album") or ""),
                        duration_ms=chosen.get("duration_ms"),
                        cover_url=str(chosen.get("cover_url") or ""),
                        play_now=play_now,
                        requested_by=invoker_name or "chat",
                    )
                    await reply(f"{'立即播放' if play_now else '已加入队列'}[酷狗]: #{item_id} {chosen.get('title')} - {chosen.get('artist')}".strip(" -"))
                    return
                if plat == "jellyfin":
                    item_id = await _enqueue_jellyfin_song(
                        item_id=str(chosen["id"]),
                        title=str(chosen.get("title") or chosen["id"]),
                        artist=str(chosen.get("artist") or ""),
                        album=str(chosen.get("album") or ""),
                        duration_ms=chosen.get("duration_ms"),
                        cover_url=str(chosen.get("cover_url") or ""),
                        play_now=play_now,
                        requested_by=invoker_name or "chat",
                    )
                    await reply(f"{'立即播放' if play_now else '已加入队列'}[Jellyfin]: #{item_id} {chosen.get('title')} - {chosen.get('artist')}".strip(" -"))
                    return
                song_id = str(chosen["id"])
                title = str(chosen.get("title") or song_id)
                artist = str(chosen.get("artist") or "")
            else:
                resolved_share = await resolve_share_text(arg)
                if resolved_share is not None:
                    _share_checks = {
                        None: (settings.netease_enabled, "网易云音乐"),
                        "netease": (settings.netease_enabled, "网易云音乐"),
                        "qqmusic": (settings.qqmusic_enabled, "QQ 音乐"),
                        "bilibili": (settings.bilibili_enabled, "B站"),
                        "kugou": (settings.kugou_enabled, "酷狗音乐"),
                        "youtube": (settings.ytdlp_enabled, "yt-dlp"),
                        "spotify": (settings.spotify_bridge_enabled, "Spotify 桥接"),
                    }
                    if resolved_share.platform in _share_checks:
                        _enabled_flag, _plat_label = _share_checks[resolved_share.platform]
                        _require_source_enabled(_enabled_flag, _plat_label)
                    if resolved_share.kind == "playlist":
                        if resolved_share.platform == "netease":
                            cookie = _get_admin_cookie_or_none()
                            detail = await netease.playlist_detail(playlist_id=resolved_share.item_id, cookie=cookie)
                            pl_name, tracks = await _load_netease_playlist_tracks(detail, cookie=cookie)
                            added = 0
                            for tr in tracks:
                                norm = _normalize_netease_song(tr)
                                if not norm:
                                    continue
                                try:
                                    await _enqueue_netease_song(
                                        song_id=str(norm["song_id"]),
                                        title=str(norm["title"]),
                                        artist=str(norm["artist"]),
                                        play_now=bool(play_now and added == 0),
                                        requested_by=invoker_name or "chat",
                                        album=str(norm.get("album") or ""),
                                        duration_ms=norm.get("duration_ms"),
                                        artwork_url=str(norm.get("artwork_url") or ""),
                                    )
                                    added += 1
                                except Exception:
                                    continue
                            await reply(f"已识别网易云分享歌单《{pl_name or resolved_share.item_id}》，加入 {added} 首")
                            return
                        if resolved_share.platform == "qqmusic":
                            qq_res = await _enqueue_qq_playlist_by_id(resolved_share.item_id, requested_by=invoker_name or "chat", play_first=play_now)
                            await reply(_qq_playlist_import_notice(qq_res))
                            return
                        if resolved_share.platform == "spotify":
                            sp_kind, sp_id = resolved_share.item_id.split(":", 1) if ":" in resolved_share.item_id else ("playlist", resolved_share.item_id)
                            sp_res = await _enqueue_spotify_ref(
                                SpotifyRef(kind=sp_kind, item_id=sp_id),
                                play_now=play_now,
                                requested_by=invoker_name or "chat",
                            )
                            suffix = f"（{sp_res['failed']} 首未匹配）" if sp_res.get("failed") else ""
                            await reply(f"已桥接 Spotify 歌单《{sp_res['title']}》，加入 {sp_res['added']} 首{suffix}")
                            return
                        if resolved_share.platform == "youtube":
                            target_url = resolved_share.resolved_url
                            try:
                                resolved_yt = await asyncio.to_thread(
                                    resolve_ytdlp_url,
                                    target_url,
                                    allow_playlist=True,
                                    max_playlist_items=int(settings.ytdlp_max_playlist_items or 50),
                                    max_duration_minutes=_int_setting(settings.ytdlp_max_duration_minutes, 180),
                                    allow_private=bool(settings.direct_url_allow_private),
                                    cookies_file=_active_ytdlp_cookies_file(),
                                    proxy=str(settings.ytdlp_proxy or ""),
                                )
                            except UniversalSourceError as exc:
                                raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
                            ids = await asyncio.to_thread(_insert_universal_queue_rows, resolved_yt["items"])
                            if ids and play_now:
                                await _continue_auto_play(
                                    None,
                                    repeat_finished=False,
                                    preferred_item_id=ids[0],
                                    report_initial_error=True,
                                    requested_by=invoker_name or "chat",
                                )
                            elif ids:
                                await _auto_start_if_idle(requested_by=invoker_name or "chat")
                            pl_title = str(resolved_yt.get("playlist_title") or resolved_share.item_id)
                            await reply(f"已识别 YouTube 播放列表《{pl_title}》，加入 {len(ids)} 首")
                            return
                    elif resolved_share.kind == "song":
                        if resolved_share.platform == "qqmusic":
                            item_id, _ = await _enqueue_qqmusic_song(
                                song_mid=resolved_share.item_id,
                                title=resolved_share.item_id,
                                artist="",
                                play_now=play_now,
                                requested_by=invoker_name or "chat",
                            )
                            await reply(f"{'立即播放' if play_now else '已加入队列'}[QQ分享]: #{item_id} {resolved_share.item_id}")
                            return
                        if resolved_share.platform == "bilibili":
                            vid = resolved_share.item_id
                            if resolved_share.page and resolved_share.page > 1:
                                vid = f"{vid}?p={resolved_share.page}"
                            item_id, _ = await _enqueue_bilibili_song(
                                video_id=vid,
                                title=vid,
                                artist="",
                                play_now=play_now,
                                requested_by=invoker_name or "chat",
                            )
                            await reply(f"{'立即播放' if play_now else '已加入队列'}[B站分享]: #{item_id} {vid}")
                            return
                        if resolved_share.platform == "kugou" and settings.kugou_enabled:
                            item_id = await _enqueue_kugou_song(
                                song_id=resolved_share.item_id,
                                title=resolved_share.item_id,
                                artist="",
                                play_now=play_now,
                                requested_by=invoker_name or "chat",
                            )
                            await reply(f"{'立即播放' if play_now else '已加入队列'}[酷狗分享]: #{item_id}")
                            return
                        if resolved_share.platform == "spotify":
                            sp_res = await _enqueue_spotify_ref(
                                SpotifyRef(kind="track", item_id=resolved_share.item_id),
                                play_now=play_now,
                                requested_by=invoker_name or "chat",
                            )
                            label = f"{sp_res['first_title']} - {sp_res['first_artist']}".strip(" -")
                            await reply(f"{'立即播放' if play_now else '已加入队列'}[Spotify→{sp_res['matched_provider']}]: #{sp_res['queue_id']} {label}")
                            return
                        if resolved_share.platform == "youtube":
                            target_url = resolved_share.resolved_url or f"https://www.youtube.com/watch?v={resolved_share.item_id}"
                            try:
                                resolved_yt = await asyncio.to_thread(
                                    resolve_ytdlp_url,
                                    target_url,
                                    allow_playlist=False,
                                    max_playlist_items=1,
                                    max_duration_minutes=_int_setting(settings.ytdlp_max_duration_minutes, 180),
                                    allow_private=bool(settings.direct_url_allow_private),
                                    cookies_file=_active_ytdlp_cookies_file(),
                                    proxy=str(settings.ytdlp_proxy or ""),
                                )
                            except UniversalSourceError as exc:
                                raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
                            ids = await asyncio.to_thread(_insert_universal_queue_rows, resolved_yt["items"])
                            if ids and play_now:
                                await _continue_auto_play(
                                    None,
                                    repeat_finished=False,
                                    preferred_item_id=ids[0],
                                    report_initial_error=True,
                                    requested_by=invoker_name or "chat",
                                )
                            elif ids:
                                await _auto_start_if_idle(requested_by=invoker_name or "chat")
                            first_item = resolved_yt["items"][0] if resolved_yt["items"] else {}
                            label = str(first_item.get("title") or resolved_share.item_id)
                            await reply(f"{'立即播放' if play_now else '已加入队列'}[YouTube]: #{ids[0]} {label}")
                            return
                        if resolved_share.platform in (None, "netease") and resolved_share.item_id.isdigit():
                            arg = resolved_share.item_id

                song_id = _try_parse_song_id(arg)
                title = ""
                artist = ""
                _require_source_enabled(settings.netease_enabled, "网易云音乐")

                if song_id is None:
                    raw = await netease.search(keywords=arg, limit=1)
                    meta = _extract_song_meta_from_search_first(raw)
                    if meta is None:
                        await reply("没有找到结果")
                        return
                    song_id, title, artist = meta
                else:
                    # Use admin cookie for detail lookup.
                    session = new_session()
                    try:
                        cookie = _get_admin_cookie(session)
                    finally:
                        session.close()
                    detail = await netease.song_detail(song_id=song_id, cookie=cookie)
                    meta2 = _extract_song_meta_from_detail(detail, song_id)
                    if meta2 is not None:
                        title, artist = meta2
                    else:
                        title = song_id

            item_id, trial = await _enqueue_netease_song(
                song_id=song_id,
                title=title,
                artist=artist,
                play_now=(cmd == "play"),
                requested_by=invoker_name,
            )
            song_label = f"{title} - {artist}".strip(" -")
            extra = ""
            if trial:
                extra = "(试听)"
            if cmd == "play":
                await reply(f"立即播放: #{item_id} {song_label} {extra}\n点歌: {invoker_name}")
                return

            auto_started = False
            try:
                st = await voice.get_status()
                cur = str(getattr(st, "state", "") or "").strip().upper()
                if cur == "STATE_IDLE" and not _recovery_status_payload()["pending"]:
                    await _continue_auto_play(None, repeat_finished=False)
                    auto_started = _current_queue_item_id is not None
            except Exception as e:
                await reply(f"已加入队列: #{item_id} {song_label} {extra}\n点歌: {invoker_name}\n自动播放失败: {e}")
                return

            if auto_started:
                await reply(f"已加入队列并开始播放: #{item_id} {song_label} {extra}\n点歌: {invoker_name}")
            else:
                await reply(f"已加入队列: #{item_id} {song_label} {extra}\n点歌: {invoker_name}")

            return

        await reply("unknown command, try !help")
    except HTTPException as e:
        detail = str(getattr(e, "detail", "") or "").strip()
        if e.status_code == 404:
            if detail and _BILIBILI_CJK_CHAR_RE.search(detail):
                await reply(detail)
            else:
                await reply("加载失败：歌曲不存在/已下架（无版权或资源不可用）")
            return
        if e.status_code == 402:
            await reply("加载失败：需要 VIP/付费账号（已尝试试听/降码率，如仍失败请换歌）")
            return
        if e.status_code == 403:
            if detail and "未启用" in detail:
                await reply(detail)
            else:
                await reply("加载失败：无版权/地区限制/不可播放")
            return
        if detail:
            await reply(f"error: {e.status_code}: {detail}")
        else:
            await reply(f"error: {e.status_code}")
    except Exception as e:
        await reply(f"error: {e}")


_rapid_finish_timestamps: deque[float] = deque(maxlen=5)
_RAPID_FINISH_WINDOW_S = 15.0
_RAPID_FINISH_THRESHOLD_S = 2.0
_RAPID_FINISH_LIMIT = 3


def _record_rapid_finish_if_needed(elapsed_s: float | None, *, duration_ms: int = 0) -> bool:
    """Return True when repeated sub-2s track finishes should trip the autoplay circuit breaker."""
    now = time.monotonic()
    while _rapid_finish_timestamps and (now - _rapid_finish_timestamps[0]) > _RAPID_FINISH_WINDOW_S:
        _rapid_finish_timestamps.popleft()
    if (
        elapsed_s is not None
        and elapsed_s < _RAPID_FINISH_THRESHOLD_S
        and (duration_ms >= 10_000 or settings.radio_enabled)
    ):
        _rapid_finish_timestamps.append(now)
        return len(_rapid_finish_timestamps) >= _RAPID_FINISH_LIMIT
    if elapsed_s is None or elapsed_s >= 5.0:
        _rapid_finish_timestamps.clear()
    return False


async def _trigger_radio_autoplay(*, force: bool = False) -> dict[str, Any] | None:
    if not force and not settings.radio_enabled:
        return None
    if not settings.netease_enabled:
        msg = "网易云音乐音源已停用，无法启动电台自动续播"
        radio_controller.mark_failure(msg)
        if force:
            raise HTTPException(status_code=400, detail=msg)
        return None
    if not force and not radio_controller.can_auto_trigger():
        return None
    if not force:
        try:
            st = await voice.get_status()
        except Exception:
            radio_controller.mark_failure("语音服务暂不可用，暂停电台自动续播")
            return None
        if getattr(st, "teamspeak_connected", None) is False:
            msg = "语音机器人未连接到服务器，暂停电台自动续播"
            radio_controller.mark_failure(msg)
            logger.warning("%s", msg)
            return None

    async with _radio_autoplay_lock:
        async with _playback_lock:
            gen_before = _play_request_generation
            if not force and (_current_queue_item_id is not None or _pending_play_request_generation is not None):
                return None

        avoid_n = max(0, min(200, int(getattr(settings, "radio_avoid_repeat_count", 30) or 0)))
        session = new_session()
        try:
            cookie = _get_admin_cookie(session)
            recent_rows = (
                session.execute(
                    select(HistoryItem.track_id, HistoryItem.title, HistoryItem.artist)
                    .order_by(HistoryItem.id.desc())
                    .limit(max(5, avoid_n))
                ).all()
            )
        finally:
            session.close()

        extra_recent = [str(row[0] or "") for row in reversed(recent_rows) if row[0]]
        seed_track_id = radio_controller.last_track_id or (str(recent_rows[0][0] or "") if recent_rows else "")
        seed_title = radio_controller.last_title or (str(recent_rows[0][1] or "") if recent_rows else "")
        seed_artist = radio_controller.last_artist or (str(recent_rows[0][2] or "") if recent_rows else "")

        mode = str(getattr(settings, "radio_mode", "similar_song") or "similar_song")
        fallback_playlist = str(getattr(settings, "radio_fallback_playlist", "") or "")
        candidates = await radio_controller.pick_candidates(
            mode=mode,
            fallback_playlist=fallback_playlist,
            avoid_repeat_count=avoid_n,
            netease=netease,
            cookie=cookie,
            seed_track_id=seed_track_id,
            seed_title=seed_title,
            seed_artist=seed_artist,
            extra_recent_track_ids=extra_recent,
            limit=5,
        )
        if not candidates:
            msg = (
                "未能获取到电台候选歌曲：请确认网易云 API 可访问，并检查是否已登录网易云账号（私人 FM）或配置了兜底歌单 ID。"
            )
            radio_controller.mark_failure(msg)
            logger.warning("永不断歌电台模式未找到候选曲目（mode=%s）", mode)
            if force:
                raise HTTPException(status_code=400, detail=msg)
            return None

        last_err = ""
        for pick in candidates[:3]:
            if not force:
                async with _playback_lock:
                    if _play_request_generation != gen_before or _current_queue_item_id is not None:
                        return None
            try:
                item_id, trial = await _enqueue_netease_song(
                    song_id=pick.track.song_id,
                    title=pick.track.title,
                    artist=pick.track.artist,
                    album=pick.track.album,
                    duration_ms=pick.track.duration_ms,
                    artwork_url=pick.track.cover_url,
                    play_now=True,
                    requested_by=f"radio:{pick.source_mode}",
                )
            except HTTPException as exc:
                last_err = str(exc.detail or exc)
                if exc.status_code in (402, 403, 404, 410):
                    continue
                if exc.status_code == 409:
                    return None
                radio_controller.mark_failure(last_err)
                if force:
                    raise
                return None
            except Exception as exc:
                last_err = f"{type(exc).__name__}: {exc}"
                radio_controller.mark_failure(last_err)
                if force:
                    raise HTTPException(status_code=502, detail=f"电台续播失败：{last_err}") from exc
                return None

            radio_controller.mark_picked(
                pick.track.song_id,
                mode=pick.source_mode,
                title=pick.track.title,
            )
            mode_label = {
                "personal_fm": "私人 FM",
                "similar_song": "相似歌曲",
                "playlist": "兜底歌单",
            }.get(pick.source_mode, pick.source_mode)
            song_label = f"{pick.track.title} - {pick.track.artist}".strip(" -")
            if settings.chat_announce_enabled:
                try:
                    await voice.send_notice(f"📻 电台自动续播（{mode_label}）: {song_label}", target_mode=2)
                except Exception:
                    pass
            _broadcast_sse("queue", {"reason": "radio_autoplay", "item_id": item_id})
            return {
                "ok": True,
                "item_id": item_id,
                "trial": trial,
                "source_mode": pick.source_mode,
                "title": pick.track.title,
                "artist": pick.track.artist,
                "song_id": pick.track.song_id,
            }

        msg = last_err or "电台候选歌曲均不可播放（可能需要 VIP 或无版权），已跳过本轮"
        radio_controller.mark_failure(msg)
        if force:
            raise HTTPException(status_code=400, detail=msg)
        return None


async def _handle_playback_finished(source_url: str) -> None:
    global _last_taken_elapsed_s, _last_taken_duration_ms
    item_id = await _take_now_playing_if_match(source_url=source_url)
    if item_id is None:
        return
    elapsed_s = _last_taken_elapsed_s
    duration_ms = _last_taken_duration_ms
    _last_taken_elapsed_s = None
    _last_taken_duration_ms = 0
    _fire_jellyfin_report(jellyfin.report_track_stop(position_s=elapsed_s))
    async with _playback_lock:
        has_pending_request = _pending_play_request_generation is not None
        has_recovery = _auto_play_retry_task is not None and not _auto_play_retry_task.done()
    if has_pending_request or has_recovery:
        if _should_remove_played_item():
            await _delete_queue_item(item_id)
        _cleanup_unreferenced_uploads()
        return
    if _sleep_timer_mode == "after_track":
        _cancel_sleep_timer(broadcast=False)
        if _should_remove_played_item():
            await _delete_queue_item(item_id)
        _schedule_restore_static_avatar()
        _cleanup_unreferenced_uploads()
        _broadcast_sse("status", {"reason": "sleep_timer_after_track"})
        return
    if _record_rapid_finish_if_needed(elapsed_s, duration_ms=duration_ms):
        logger.warning(
            "检测到 %.0f 秒内连续 %d 次极短播放结束（<%.1fs），已暂停自动续播与电台以防止循环闪烁",
            _RAPID_FINISH_WINDOW_S,
            _RAPID_FINISH_LIMIT,
            _RAPID_FINISH_THRESHOLD_S,
        )
        radio_controller.mark_failure("检测到连续异常秒退（可能未连接语音服务器），已暂停电台自动续播")
        if _should_remove_played_item():
            await _delete_queue_item(item_id)
        _schedule_restore_static_avatar()
        _broadcast_sse("status", {"reason": "rapid_finish_guard"})
        _cleanup_unreferenced_uploads()
        return
    await _continue_auto_play(item_id, repeat_finished=True)
    async with _playback_lock:
        still_idle = _current_queue_item_id is None and _pending_play_request_generation is None
        recovery_now = _auto_play_retry_task is not None and not _auto_play_retry_task.done()
    if still_idle and not recovery_now and settings.radio_enabled:
        await _trigger_radio_autoplay(force=False)
        async with _playback_lock:
            still_idle = _current_queue_item_id is None and _pending_play_request_generation is None
    if still_idle:
        _schedule_restore_static_avatar()
    _broadcast_sse("status", {"reason": "finished"})
    _cleanup_unreferenced_uploads()



async def _auto_play_continuation_attempt(
    item_id: int | None, *, repeat_finished: bool, recovery: _QueueRecovery,
) -> bool:
    if repeat_finished and _repeat_mode == "one" and item_id not in recovery.excluded_ids:
        generation_before_play = _play_request_generation
        try:
            if await _play_queue_item_internal(item_id, requested_by="auto"):
                return True
        except (HTTPException, httpx.HTTPError) as exc:
            if _play_request_generation != generation_before_play + 1:
                recovery.superseded = True
                return False
            if not isinstance(exc, HTTPException) or exc.status_code not in (402, 403, 404, 410):
                recovery.failed_item_id = item_id
                recovery.preferred_item_id = item_id
                raise
    if repeat_finished and (_should_remove_played_item() or (_repeat_mode == "one" and item_id not in recovery.excluded_ids)):
        rank = await _delete_queue_item(item_id)
        if rank is not None:
            recovery.removed_cursor = (item_id, rank)
    return await _auto_play_next_from_queue(start_after_id=item_id, recovery=recovery)



def _playback_recovery_reason(exc: Exception | None) -> str | None:
    if isinstance(exc, BilibiliPlaybackError):
        return exc.recovery_reason
    if isinstance(exc, httpx.TimeoutException):
        return "network_timeout"
    if isinstance(exc, (httpx.UnsupportedProtocol, httpx.LocalProtocolError)):
        return None
    if isinstance(exc, httpx.RequestError):
        return "network_error"
    status = exc.status_code if isinstance(exc, HTTPException) else (
        exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None)
    if status == 429:
        return "rate_limited"
    if status in (502, 503, 504):
        return "upstream_unavailable"
    if isinstance(exc, httpx.HTTPStatusError) and status == 400:
        try:
            data = exc.response.json()
        except ValueError:
            return None
        if isinstance(data, dict) and str(data.get("code")) == "-460":
            return "upstream_risk"
    return None


def _is_transient_playback_error(exc: Exception) -> bool:
    return _playback_recovery_reason(exc) is not None



async def _continue_auto_play(
    item_id: int | None, *, repeat_finished: bool, preferred_item_id: int | None = None,
    report_initial_error: bool = False, initial_failure: Exception | None = None,
    requested_by: str = "auto", removed_rank: int | None = None,
) -> None:
    global _auto_play_retry_task, _recovery_state
    policy = RecoveryPolicy.snapshot(settings)
    recovery = _QueueRecovery(preferred_item_id=preferred_item_id, requested_by=requested_by)
    if item_id is not None and removed_rank is not None:
        recovery.removed_cursor = (item_id, removed_rank)
    initial_error: Exception | None = initial_failure
    if initial_failure is not None:
        recovery.failed_item_id = preferred_item_id
    try:
        if initial_failure is None:
            if preferred_item_id is not None and report_initial_error:
                # Explicit selection must report its own first failure. Automatic
                # traversal may remove unavailable entries and choose another.
                recovery.failed_item_id = preferred_item_id
                generation_before_play = _play_request_generation
                try:
                    played = await _play_queue_item_internal(preferred_item_id, requested_by=requested_by)
                except (HTTPException, httpx.HTTPError) as exc:
                    if _play_request_generation != generation_before_play + 1:
                        raise HTTPException(status_code=409, detail="playback request was superseded by a newer command") from exc
                    raise
                if not played:
                    raise HTTPException(status_code=404, detail="queue item not found")
                return
            else:
                if await _auto_play_continuation_attempt(item_id, repeat_finished=repeat_finished, recovery=recovery):
                    return
                if recovery.superseded or not recovery.excluded_ids:
                    return
    except (HTTPException, httpx.HTTPError) as exc:
        if not _is_transient_playback_error(exc):
            raise
        initial_error = exc

    if not policy.enabled or not settings.playback_recovery_enabled:
        if report_initial_error and initial_error is not None:
            raise initial_error
        logger.warning("播放源暂时不可用，自动恢复已关闭，队列保留")
        return

    generation = _play_request_generation
    allowed_current_item_id = _current_queue_item_id
    _cancel_auto_play_retry()
    _recovery_state = {
        "target_id": recovery.failed_item_id, "attempt": 0, "retry_count": policy.retry_count,
        "next_retry_at": None, "phase": "starting",
        "last_reason": _playback_recovery_reason(initial_error),
    }

    async def retry() -> None:
        global _auto_play_retry_task, _recovery_state
        nonlocal generation
        cursor_id, repeat_current = item_id, repeat_finished
        failures: dict[int, int] = {}
        failed_tracks = 0
        pending_error = initial_error
        try:
            while True:
                reset_pass = False
                cooldown = False
                failed_id = recovery.failed_item_id
                if pending_error is not None and failed_id is not None:
                    failures[failed_id] = failures.get(failed_id, 0) + 1
                    count = failures[failed_id]
                    if count <= policy.retry_count:
                        delay = policy.retry_delay(count)
                        logger.warning("歌曲 #%s 暂时失败，%.0f 秒后重试 (%d/%d)", failed_id, delay, count, policy.retry_count)
                    elif policy.exhausted_action == "WAIT":
                        delay = policy.cooldown_seconds
                        cooldown = True
                        failures[failed_id] = 0
                    else:
                        recovery.excluded_ids.add(failed_id)
                        _deferred_queue_item_ids.add(failed_id)
                        recovery.preferred_item_id = None
                        cursor_id, repeat_current = failed_id, False
                        failed_tracks += 1
                        logger.warning("歌曲 #%s 连续失败，本轮暂时跳过，队列条目保留", failed_id)
                        cooldown = failed_tracks >= policy.failed_tracks_before_cooldown
                        delay = policy.cooldown_seconds if cooldown else 0
                        if cooldown:
                            with new_session() as session:
                                remaining = session.execute(select(QueueItem.id).where(
                                    QueueItem.id.not_in(recovery.excluded_ids)).limit(1)).scalar()
                            reset_pass = remaining is None
                else:
                    delay = policy.cooldown_seconds
                    reset_pass = True
                    cooldown = True
                if cooldown:
                    logger.warning("播放暂时不可用，保留队列进入冷却，%.0f 秒后再试", delay)
                _recovery_state = {
                    "target_id": failed_id, "attempt": min(failures.get(failed_id, 0), policy.retry_count),
                    "retry_count": policy.retry_count, "next_retry_at": time.time() + delay,
                    "phase": "cooldown" if cooldown else "retry",
                    "last_reason": _playback_recovery_reason(pending_error) or "upstream_unavailable",
                }
                await _recovery_wait(delay)
                if not settings.playback_recovery_enabled:
                    return
                async with _playback_lock:
                    if generation != _play_request_generation or (
                        _current_queue_item_id is not None and _current_queue_item_id != allowed_current_item_id
                    ) or _pending_play_request_generation is not None:
                        return
                if cooldown:
                    failed_tracks = 0
                if reset_pass:
                    recovery.excluded_ids.clear()
                    recovery.preferred_item_id = None
                    failures.clear()
                    cursor_id, repeat_current = None, False
                recovery.failed_item_id = None
                try:
                    if await _auto_play_continuation_attempt(cursor_id, repeat_finished=repeat_current, recovery=recovery):
                        return
                    if recovery.superseded or not recovery.excluded_ids:
                        return
                    # Permanent failures also create play requests while walking
                    # the queue. Keep our own intent increments for the next pass.
                    generation = _play_request_generation
                    pending_error = None
                except (HTTPException, httpx.HTTPError) as exc:
                    if not _is_transient_playback_error(exc):
                        logger.warning("自动续播恢复遇到不可重试错误 (%s)，队列已保留", type(exc).__name__)
                        return
                    generation = _play_request_generation
                    pending_error = exc
        finally:
            if _auto_play_retry_task is asyncio.current_task():
                _auto_play_retry_task = None
                _recovery_state = None

    _auto_play_retry_task = asyncio.create_task(retry())
    if report_initial_error and initial_error is not None:
        raise initial_error




async def _handle_playback_error(source_url: str) -> None:
    global _last_taken_elapsed_s
    item_id = await _take_now_playing_if_match(source_url=source_url)
    if item_id is None:
        return
    elapsed_s = _last_taken_elapsed_s
    _last_taken_elapsed_s = None
    _fire_jellyfin_report(jellyfin.report_track_stop(position_s=elapsed_s))
    request_generation = _play_request_generation
    removed_rank = await _delete_queue_item(item_id)
    if settings.chat_announce_enabled:
        try:
            await voice.send_notice(f"播放失败，已跳过并删除: #{item_id}\n将播放下一首", target_mode=2)
        except Exception:
            pass
    async with _playback_lock:
        has_pending_request = _pending_play_request_generation is not None
        has_current_track = _current_queue_item_id is not None
        has_recovery = _auto_play_retry_task is not None and not _auto_play_retry_task.done()
    if not has_pending_request and not has_current_track and not has_recovery and await _is_play_request_current(request_generation):
        await _continue_auto_play(item_id, repeat_finished=False, removed_rank=removed_rank)



async def _chat_command_worker() -> None:
    retry_delay = 1.0
    while True:
        try:
            async for ev in voice.subscribe_events(include_chat=True, include_playback=True, include_log=True):
                retry_delay = 1.0
                try:
                    if not hasattr(ev, "WhichOneof"):
                        continue
                    kind = ev.WhichOneof("payload")

                    if kind == "log":
                        log_msg = str(getattr(ev.log, "message", "") or "")
                        if log_msg.startswith("auto_paused:"):
                            await _mark_playback_paused(auto=True)
                        elif log_msg.startswith("auto_resumed:"):
                            await _mark_playback_resumed()
                        continue

                    if kind == "chat":
                        chat = ev.chat
                        try:
                            logger.info(
                                "ts3 chat event: target_mode=%s invoker=%s msg=%s",
                                int(getattr(chat, "target_mode", 0) or 0),
                                str(getattr(chat, "invoker_name", "") or ""),
                                str(getattr(chat, "message", "") or ""),
                            )
                        except Exception:
                            pass
                        await _handle_chat_command(
                            str(getattr(chat, "invoker_name", "")),
                            str(getattr(chat, "message", "")),
                            target_mode=int(getattr(chat, "target_mode", 2) or 2),
                            invoker_unique_id=str(getattr(chat, "invoker_unique_id", "") or ""),
                        )
                        continue

                    if kind == "playback":
                        pb = ev.playback
                        ty = int(getattr(pb, "type", 0) or 0)
                        src = str(getattr(pb, "source_url", "") or "")
                        # PlaybackEvent.Type: STARTED=1, FINISHED=2, ERROR=3
                        if ty == 2:
                            await _handle_playback_finished(src)
                        if ty == 3:
                            await _handle_playback_error(src)
                        continue
                except Exception:
                    logger.exception("chat worker: failed to handle event")
                    continue
        except asyncio.CancelledError:
            return
        except Exception as exc:
            logger.warning(
                "voice 事件订阅暂时中断（%s），%.0f 秒后重连",
                type(exc).__name__,
                retry_delay,
            )
            await asyncio.sleep(retry_delay)
            retry_delay = min(30.0, retry_delay * 2)


def _set_secret(session: Session, key: str, plaintext: str) -> None:
    row = session.get(Secret, key)
    enc = encrypt_text(plaintext)
    if not row:
        row = Secret(key=key, value=enc)
        session.add(row)
    else:
        row.value = enc
    session.commit()


def _get_secret_or_none(session: Session, key: str) -> str | None:
    row = session.get(Secret, key)
    if not row or not row.value:
        return None
    try:
        return decrypt_text(row.value)
    except Exception:
        return None


def _delete_secret(session: Session, key: str) -> None:
    row = session.get(Secret, key)
    if row is not None:
        session.delete(row)
        session.commit()


def _public_features_payload() -> dict[str, Any]:
    return {
        "saved_queues_enabled": bool(settings.saved_queues_enabled),
        "auto_resume_queue_on_startup": bool(settings.auto_resume_queue_on_startup),
        "remove_played_from_queue": bool(settings.remove_played_from_queue),
        "radio_enabled": bool(settings.radio_enabled),
        "radio_mode": str(settings.radio_mode or "similar_song"),
        "upload_media_enabled": bool(settings.upload_media_enabled),
        "upload_media_max_mb": int(settings.upload_media_max_mb or 200),
        "netease_enabled": bool(settings.netease_enabled),
        "qqmusic_enabled": bool(settings.qqmusic_enabled),
        "bilibili_enabled": bool(settings.bilibili_enabled),
        "ytdlp_enabled": bool(settings.ytdlp_enabled),
        "direct_url_enabled": bool(settings.direct_url_enabled),
        "local_music_enabled": bool(settings.local_music_enabled),
        "jellyfin_enabled": bool(jellyfin.enabled),
        "kugou_enabled": bool(settings.kugou_enabled),
        "qqmusic_configured": bool(qqmusic.get_cookie()),
        "qqmusic_auto_renew_enabled": bool(settings.qqmusic_auto_renew_enabled),
        "spotify_bridge_enabled": bool(settings.spotify_bridge_enabled),
        "ytdlp_sponsorblock_enabled": bool(settings.ytdlp_sponsorblock_enabled),
        "levels_enabled": bool(settings.levels_enabled),
        "chat_announce_enabled": bool(settings.chat_announce_enabled),
        "ts_description_sync_enabled": bool(settings.ts_description_sync_enabled),
        "ts3_avatar_enabled": bool(settings.ts3_avatar_enabled),
        "ts3_dynamic_cover_avatar": bool(settings.ts3_dynamic_cover_avatar),
        "bot_locale": str(settings.bot_locale or "zh-CN"),
    }


@app.get("/features")
def public_features() -> dict[str, Any]:
    return _public_features_payload()


@app.get("/config/public")
def public_config() -> dict:
    icon = ASSET_BY_KEY["web-app-icon"]
    return {
        "app_name": settings.web_app_name,
        "app_icon": icon.public_path if asset_path(icon).is_file() else "",
        "log_level": settings.web_log_level,
        "audio_fx_admin_only": bool(settings.audio_fx_admin_only),
        "features": _public_features_payload(),
        "music_quality": {
            "netease": {"default": _resolve_enqueue_quality("netease", None), "options": list(NETEASE_QUALITIES)},
            "qqmusic": {"default": _resolve_enqueue_quality("qqmusic", None), "options": list(QQMUSIC_QUALITIES)},
            "kugou": {"default": kugou.get_quality(), "options": ["128", "320", "flac", "high"]},
            "jellyfin": {"default": str(settings.jellyfin_quality or "direct"), "options": ["direct", "320", "192", "128"]},
        },
    }


@app.get("/assets/{asset_key}")
def managed_asset_file(asset_key: str) -> FileResponse:
    asset = ASSET_BY_KEY.get(asset_key)
    if asset is None or not asset.public_path:
        raise HTTPException(status_code=404, detail="未知图片资源")
    path = asset_path(asset)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="尚未上传图片")
    media_type = detect_image_type(path.read_bytes()) or "application/octet-stream"
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "no-cache"})


@app.get("/auth/status")
def auth_status(request: Request, session: Session = Depends(get_session)) -> dict:
    credential = session.get(AdminCredential, 1)
    payload = {
        "initialized": credential is not None,
        "authenticated": False,
        "must_change_password": False,
        "username": "",
        "csrf_token": "",
    }
    if credential is None:
        return payload
    try:
        credential, admin_session = get_admin_session(request, session)
    except HTTPException:
        return payload
    payload.update({
        "authenticated": True,
        "must_change_password": credential.must_change_password,
        "username": credential.username,
        "csrf_token": admin_session.csrf_token,
    })
    return payload


@app.post("/auth/login")
def auth_login(
    req: AdminLoginRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
) -> dict:
    _check_login_rate_limit(request)
    credential = session.get(AdminCredential, 1)
    username_ok = credential is not None and constant_time_eq(req.username.strip(), credential.username)
    password_ok = credential is not None and verify_password(req.password, credential.password_hash)
    if not username_ok or not password_ok or credential is None:
        _record_login_failure(request)
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    _login_attempts.pop(_login_rate_limit_key(request), None)
    raw_token, admin_session = create_session(session, credential)
    set_session_cookie(response, raw_token, request)
    return {
        "authenticated": True,
        "must_change_password": credential.must_change_password,
        "username": credential.username,
        "csrf_token": admin_session.csrf_token,
    }


@app.post("/auth/change-password")
def auth_change_password(
    req: AdminPasswordChangeRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
) -> dict:
    credential, admin_session = require_admin(request, session, allow_password_change=True)
    require_csrf(request, admin_session)
    if not verify_password(req.current_password, credential.password_hash):
        raise HTTPException(status_code=400, detail="当前密码错误")
    new_password = req.new_password
    if len(new_password) < 10:
        raise HTTPException(status_code=422, detail="新密码至少需要 10 个字符")
    if constant_time_eq(req.current_password, new_password):
        raise HTTPException(status_code=422, detail="新密码不能与当前密码相同")
    credential.password_hash = hash_password(new_password)
    credential.must_change_password = False
    credential.password_version += 1
    session.commit()
    invalidate_sessions(session)
    raw_token, new_session_row = create_session(session, credential)
    set_session_cookie(response, raw_token, request)
    remove_initial_password_file()
    return {
        "authenticated": True,
        "must_change_password": False,
        "username": credential.username,
        "csrf_token": new_session_row.csrf_token,
    }


@app.post("/auth/logout")
def auth_logout(request: Request, response: Response, session: Session = Depends(get_session)) -> dict:
    _, admin_session = require_admin(request, session, allow_password_change=True)
    require_csrf(request, admin_session)
    session.delete(admin_session)
    session.commit()
    clear_session_cookie(response)
    return {"ok": True}


@app.get("/admin/settings")
def admin_settings(request: Request, session: Session = Depends(get_session)) -> dict:
    require_admin(request, session)
    return settings_payload(session)


@app.get("/admin/diagnostics")
async def admin_diagnostics(request: Request, session: Session = Depends(get_session)) -> dict:
    require_admin(request, session)
    return await run_diagnostics(session, voice)


@app.get("/admin/diagnostics/report")
async def admin_diagnostics_report(request: Request, session: Session = Depends(get_session)) -> dict:
    require_admin(request, session)
    return await build_sanitized_diagnostics_report(session, voice)


@app.post("/admin/diagnostics/test-tone")
async def admin_diagnostics_test_tone(request: Request, session: Session = Depends(get_session)) -> dict:
    _, admin_session = require_admin(request, session)
    require_csrf(request, admin_session)
    try:
        st = await asyncio.wait_for(voice.get_status(), timeout=3.0)
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="Voice 服务当前不可达，请先确认语音服务运行正常后再试音。",
        ) from exc
    if getattr(st, "teamspeak_connected", None) is False:
        clean_err = sanitize_connection_error(str(getattr(st, "connection_error", "") or ""))
        detail_msg = "语音服务尚未连接到 TeamSpeak / Discord 频道，请先保存并应用语音连接配置。"
        if clean_err:
            detail_msg = f"{detail_msg}（最近连接报错：{clean_err}）"
        raise HTTPException(
            status_code=400,
            detail=detail_msg,
        )
    wav_path = await asyncio.to_thread(ensure_test_tone_wav, REPO_ROOT / "tmp" / "tsbot_test_tone.wav")
    try:
        await asyncio.wait_for(
            voice.play(
                str(wav_path),
                title="TSBot 3s Test Tone",
                requested_by="admin_test_tone",
                artist="System Diagnostics",
                duration_s=3.0,
                source="system",
            ),
            timeout=5.0,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"发送测试音失败：{type(exc).__name__}",
        ) from exc
    return {"ok": True, "duration_s": 3.0, "title": "TSBot 3s Test Tone"}


@app.get("/admin/version")
async def admin_version(
    request: Request,
    force: bool = False,
    session: Session = Depends(get_session),
) -> dict:
    require_admin(request, session)
    return await check_latest_release(force=force)


@app.post("/admin/radio/test")
async def admin_radio_test(
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    _, admin_session = require_admin(request, session)
    require_csrf(request, admin_session)
    res = await _trigger_radio_autoplay(force=True)
    return res or {"ok": False}


def _resolve_active_sqlite_path() -> Path:
    raw = get_sqlite_db_path()
    if not raw:
        raise HTTPException(status_code=400, detail="当前数据库不是 SQLite，暂不支持内建文件级备份导出")
    p = Path(raw)
    if not p.is_absolute():
        p = (REPO_ROOT / p).resolve()
    return p


def _resolve_active_logs_dir() -> Path:
    cfg_raw = Path(settings.voice_config_file or "./logs/voice-service.json")
    if not cfg_raw.is_absolute():
        cfg_raw = (REPO_ROOT / cfg_raw).resolve()
    return cfg_raw.parent


async def _read_bounded_backup_body(request: Request) -> bytes:
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        total += len(chunk)
        if total > MAX_BACKUP_ARCHIVE_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"备份文件过大，超过上限 {MAX_BACKUP_ARCHIVE_BYTES // (1024 * 1024)} MiB",
            )
        chunks.append(chunk)
    return b"".join(chunks)


@app.get("/admin/backup/export")
async def admin_backup_export(
    request: Request,
    include_secrets: bool = True,
    session: Session = Depends(get_session),
) -> Response:
    require_admin(request, session)
    db_path = _resolve_active_sqlite_path()
    logs_dir = _resolve_active_logs_dir()
    driver = str(get_runtime_setting_value(session, DEFINITION_BY_KEY["voice.driver"]) or "teamspeak")
    bot_name = str(settings.web_app_name or "主机器人")
    try:
        zip_bytes, _manifest = await asyncio.to_thread(
            create_single_backup_bytes,
            db_path=db_path,
            logs_dir=logs_dir,
            include_secrets=include_secrets,
            bot_name=bot_name,
            driver=driver,
        )
    except BackupError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    suffix = "full" if include_secrets else "sanitized"
    filename = f"tsbot-backup-{suffix}-{stamp}.zip"
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@app.post("/admin/backup/inspect")
async def admin_backup_inspect(
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    _, admin_session = require_admin(request, session)
    require_csrf(request, admin_session)
    raw = await _read_bounded_backup_body(request)
    try:
        info = await asyncio.to_thread(inspect_backup_bytes, raw)
    except BackupError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    info.pop("_entries", None)
    return info


@app.post("/admin/backup/restore")
async def admin_backup_restore(
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    _, admin_session = require_admin(request, session)
    require_csrf(request, admin_session)
    raw = await _read_bounded_backup_body(request)
    db_path = _resolve_active_sqlite_path()
    logs_dir = _resolve_active_logs_dir()
    try:
        result = await asyncio.to_thread(
            restore_single_backup_bytes,
            raw,
            db_path=db_path,
            logs_dir=logs_dir,
        )
    except BackupError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    with new_session() as fresh:
        try:
            apply_backend_settings(fresh)
            write_voice_config(fresh, force_restart=True)
            netease._base = settings.netease_api_base.rstrip("/")
            _sync_provider_runtime_configs()
            radio_controller.reset_failures()
            radio_controller.clear_playlist_cache()
        except Exception as exc:
            result.setdefault("warnings", []).append(
                f"配置已写入数据库，但部分加密项即时重载失败（{type(exc).__name__}），请核对加密密钥后重启服务。"
            )
    _broadcast_sse("features")
    return result


@app.put("/admin/settings")
async def admin_update_settings(
    req: SettingsUpdateRequest,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    _, admin_session = require_admin(request, session)
    require_csrf(request, admin_session)
    effects = update_settings(session, req.values, apply=req.apply)
    if req.apply:
        if not settings.playback_recovery_enabled:
            retry_task = _cancel_auto_play_retry()
            if retry_task is not None:
                await asyncio.gather(retry_task, return_exceptions=True)
        netease._base = settings.netease_api_base.rstrip("/")
        _sync_provider_runtime_configs()
        if "backend.voice_grpc_addr" in req.values:
            await voice.close()
        if "voice" in effects and (not req.values or any(key.startswith("voice.description_") for key in req.values)):
            _schedule_ts_description_update()
        if not req.values or any(key.startswith("backend.levels_") for key in req.values):
            await _reconcile_levels_service()
        if not req.values or any(key.startswith("backend.radio_") for key in req.values):
            radio_controller.reset_failures()
            radio_controller.clear_playlist_cache()
        if "voice.ts3_dynamic_cover_avatar" in req.values and not settings.ts3_dynamic_cover_avatar:
            try:
                await voice.set_avatar("")
            except Exception:
                pass
        _broadcast_sse("features")
    return {
        "ok": True,
        "voice_restart_requested": req.apply and "voice" in effects,
        "voice_config_revision": voice_config_revision() if req.apply and "voice" in effects else "",
        "backend_restart_required": req.apply and "backend" in effects,
        **settings_payload(session),
    }


class AdminCommandsUpdateRequest(BaseModel):
    prefix: str | None = None
    require_prefix: bool | None = None
    discord_prefix: str | None = None
    commands: dict[str, Any] | None = None
    reset: bool = False


def _commands_catalog_for_session(session: Session) -> dict[str, Any]:
    prefix = str(get_runtime_setting_value(session, DEFINITION_BY_KEY["backend.chat_command_prefix"]) or "")
    require_prefix = bool(get_runtime_setting_value(session, DEFINITION_BY_KEY["backend.chat_command_require_prefix"]))
    discord_prefix = str(get_runtime_setting_value(session, DEFINITION_BY_KEY["voice.discord_command_prefix"]) or "")
    raw_overrides = get_runtime_setting_value(session, DEFINITION_BY_KEY["backend.chat_command_overrides"])
    overrides = normalize_command_overrides(raw_overrides)
    return build_command_catalog(
        overrides,
        prefix=prefix,
        require_prefix=require_prefix,
        discord_prefix=discord_prefix,
    )


@app.get("/admin/commands")
def admin_get_commands(request: Request, session: Session = Depends(get_session)) -> dict:
    require_admin(request, session)
    return _commands_catalog_for_session(session)


@app.put("/admin/commands")
def admin_update_commands(
    req: AdminCommandsUpdateRequest,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    _, admin_session = require_admin(request, session)
    require_csrf(request, admin_session)

    updates: dict[str, Any] = {}
    if req.reset:
        updates["backend.chat_command_prefix"] = ""
        updates["backend.chat_command_require_prefix"] = False
        updates["backend.chat_command_overrides"] = "{}"
        updates["voice.discord_command_prefix"] = (
            str(req.discord_prefix).strip() if req.discord_prefix is not None else "!"
        )
    else:
        if req.prefix is not None:
            updates["backend.chat_command_prefix"] = str(req.prefix).strip()
        if req.require_prefix is not None:
            updates["backend.chat_command_require_prefix"] = bool(req.require_prefix)
        if req.discord_prefix is not None:
            updates["voice.discord_command_prefix"] = str(req.discord_prefix).strip()
        if req.commands is not None:
            try:
                validated = validate_command_overrides(req.commands)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            updates["backend.chat_command_overrides"] = json.dumps(validated, ensure_ascii=False)

    effects: set[str] = set()
    if updates:
        effects = update_settings(session, updates, apply=True)

    return {
        "ok": True,
        "restart_required": sorted(e for e in effects if e != "none"),
        "voice_restart_requested": "voice" in effects,
        **_commands_catalog_for_session(session),
    }


async def _read_managed_asset(request: Request) -> bytes:
    content_length = request.headers.get("content-length", "").strip()
    if content_length:
        try:
            if int(content_length) > MAX_IMAGE_BYTES:
                raise HTTPException(status_code=413, detail="图片不能超过 5 MiB")
        except ValueError:
            raise HTTPException(status_code=400, detail="无效的 Content-Length") from None
    content = bytearray()
    async for chunk in request.stream():
        content.extend(chunk)
        if len(content) > MAX_IMAGE_BYTES:
            raise HTTPException(status_code=413, detail="图片不能超过 5 MiB")
    return bytes(content)


@app.put("/admin/assets/{asset_key}")
async def admin_upload_asset(
    asset_key: str,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    _, admin_session = require_admin(request, session)
    require_csrf(request, admin_session)
    asset = ASSET_BY_KEY.get(asset_key)
    if asset is None:
        raise HTTPException(status_code=404, detail="未知图片配置")
    content = await _read_managed_asset(request)
    try:
        save_asset(asset, content)
    except ValueError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except OSError as exc:
        logger.error("无法写入固定图片目录 %s: %s", asset_path(asset).parent, exc)
        raise HTTPException(status_code=500, detail="无法写入固定图片目录，请检查数据目录权限") from exc
    revision = write_voice_config(session, force_restart=True) if asset.restart == "voice" else ""
    return {
        "ok": True,
        "voice_restart_requested": asset.restart == "voice",
        "voice_config_revision": revision,
        "asset": asset_payload(asset),
    }


@app.delete("/admin/assets/{asset_key}")
def admin_delete_asset(
    asset_key: str,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    _, admin_session = require_admin(request, session)
    require_csrf(request, admin_session)
    asset = ASSET_BY_KEY.get(asset_key)
    if asset is None:
        raise HTTPException(status_code=404, detail="未知图片配置")
    changed = delete_asset(asset)
    revision = write_voice_config(session, force_restart=True) if changed and asset.restart == "voice" else ""
    return {
        "ok": True,
        "voice_restart_requested": changed and asset.restart == "voice",
        "voice_config_revision": revision,
        "asset": asset_payload(asset),
    }


@app.get("/admin/status")
def admin_status(request: Request, session: Session = Depends(get_session)) -> dict:
    _require_admin_token(request)
    row = session.get(Secret, "netease_cookie")
    if not row or not row.value:
        return {"admin_cookie_set": False}
    try:
        cookie = decrypt_text(row.value).strip()
    except Exception:
        cookie = ""
    return {"admin_cookie_set": has_netease_auth_cookie(cookie)}


@app.get("/admin/account")
async def admin_account(request: Request, session: Session = Depends(get_session)) -> dict:
    _require_admin_token(request)
    cookie = _get_admin_cookie(session)
    data = await netease.user_account(cookie=cookie)
    profile = (data or {}).get("profile") or {}
    account = (data or {}).get("account") or {}
    return {
        "user_id": profile.get("userId") or account.get("id"),
        "nickname": profile.get("nickname") or "",
        "vip_type": profile.get("vipType"),
    }


@app.post("/admin/ts/description")
async def admin_ts_description(req: TSClientDescriptionRequest, request: Request) -> dict:
    _require_admin_token(request)
    desc = (req.description or "").strip()
    if len(desc) > 700:
        raise HTTPException(status_code=400, detail="description too long")
    await voice.set_client_description(desc)
    return {"ok": True}


@app.get("/admin/debug/cookie")
async def admin_debug_cookie(request: Request, session: Session = Depends(get_session)) -> dict:
    _require_admin_token(request)
    cookie = _get_admin_cookie(session)
    return {"fingerprint": _cookie_fingerprint(cookie)}


@app.get("/admin/debug/config")
async def admin_debug_config(request: Request) -> dict:
    _require_admin_token(request)
    return {
        "cookie_key_fingerprint": _cookie_key_fingerprint(),
        "netease_api_base": settings.netease_api_base,
    }


@app.get("/admin/debug/runtime")
async def admin_debug_runtime(request: Request) -> dict:
    _require_admin_token(request)
    sqlite_db_path = get_sqlite_db_path()
    return {
        "cwd": os.getcwd(),
        "sqlite_db_path": str(Path(sqlite_db_path).resolve()) if sqlite_db_path else None,
        "database_url": get_database_url(),
    }


@app.get("/admin/debug/song_url")
async def admin_debug_song_url(request: Request, id: str, level: str = "auto", session: Session = Depends(get_session)) -> dict:
    _require_admin_token(request)
    cookie = _get_admin_cookie(session)

    detail = await netease.song_detail(song_id=id, cookie=cookie)
    dt = _resolve_netease_duration_ms(detail)

    requested_level = _normalize_netease_quality_level(level, strict=True)
    data = await _request_netease_song_url(song_id=id, cookie=cookie, quality_level=requested_level)
    url, trial, unblocked, effective = await _resolve_netease_url_with_fallback(
        song_id=id,
        cookie=cookie,
        data=data,
    )

    it = _extract_netease_song_url_item(effective)

    return {
        "song_id": id,
        "trial": trial,
        "unblocked": unblocked,
        "duration_ms": dt,
        "url": url,
        "requested_level": requested_level,
        "song_url_item": {
            "code": it.get("code"),
            "fee": it.get("fee"),
            "payed": it.get("payed"),
            "level": it.get("level"),
            "br": it.get("br"),
        },
        "cookie_fingerprint": _cookie_fingerprint(cookie),
    }


@app.post("/admin/cookie")
def admin_set_cookie(
    req: AdminCookieSetRequest,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    _require_admin_token(request)
    c = (req.cookie or "").strip()
    if not c:
        raise HTTPException(status_code=400, detail="cookie is empty")
    if c.lower().startswith("cookie:"):
        c = c.split(":", 1)[1].strip()
    c = c.replace("\r", "").replace("\n", "")
    if not has_netease_auth_cookie(c):
        raise HTTPException(status_code=400, detail="cookie does not contain a usable netease auth token")
    _set_secret(session, "netease_cookie", c)
    return {"ok": True, "admin_cookie_set": True}


@app.get("/admin/qr/key")
async def admin_qr_key(request: Request) -> dict:
    _require_admin_token(request)
    return await netease.qr_key()


@app.get("/admin/qr/create")
async def admin_qr_create(key: str, request: Request) -> dict:
    _require_admin_token(request)
    return await netease.qr_create(key)


@app.get("/admin/qr/check")
async def admin_qr_check(key: str, request: Request, session: Session = Depends(get_session)) -> dict:
    _require_admin_token(request)
    data = await netease.qr_check(key)
    code = (data or {}).get("code")
    if code == 803:
        cookie = extract_netease_auth_cookie(str((data or {}).get("cookie") or ""))
        if not cookie:
            return {
                "code": code,
                "message": "authorized but no usable authentication cookie was returned",
                "admin_cookie_set": False,
            }
        _set_secret(session, "netease_cookie", cookie)
        return {"code": code, "message": "authorized", "admin_cookie_set": True}
    if code == 800:
        return {"code": code, "message": "expired", "admin_cookie_set": False}
    if code == 802:
        return {"code": code, "message": "scanned", "admin_cookie_set": False}
    if code == 801:
        return {"code": code, "message": "waiting", "admin_cookie_set": False}
    return {"code": code, "message": "unknown", "admin_cookie_set": False, "raw": data}


@app.get("/netease/account")
async def netease_account(request: Request) -> dict:
    cookie = _get_netease_cookie_from_header(request)
    return await netease.user_account(cookie=cookie)


@app.get("/netease/likelist")
async def netease_likelist(request: Request, offset: int = 0, limit: int = 0) -> dict:
    return await fetch_likes(
        netease, cookie=_get_netease_cookie_from_header(request), offset=offset, limit=limit,
    )


@app.get("/netease/likes")
async def netease_likes(request: Request, offset: int = 0, limit: int = 0) -> dict:
    """Alias for likelist to match frontend expectations"""
    return await netease_likelist(request, offset=offset, limit=limit)


def _normalize_netease_playlist_entry(
    raw: Any,
    *,
    owner_uid: str | None = None,
) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    pid = raw.get("id")
    if pid is None or str(pid).strip() == "":
        return None
    creator_raw = raw.get("creator") if isinstance(raw.get("creator"), dict) else {}
    creator_uid = creator_raw.get("userId")
    creator_uid_str = str(creator_uid).strip() if creator_uid is not None else ""
    creator: dict[str, Any] = {}
    if creator_uid_str:
        creator["userId"] = creator_uid
    nickname = str(creator_raw.get("nickname") or "").strip()
    if nickname:
        creator["nickname"] = nickname
    avatar_url = str(creator_raw.get("avatarUrl") or "").strip()
    if avatar_url:
        creator["avatarUrl"] = avatar_url

    try:
        track_count = max(0, int(raw.get("trackCount") or 0))
    except (TypeError, ValueError):
        track_count = 0
    try:
        play_count = max(0, int(raw.get("playCount") or 0))
    except (TypeError, ValueError):
        play_count = 0
    try:
        special_type = int(raw.get("specialType") or 0)
    except (TypeError, ValueError):
        special_type = 0
    try:
        privacy = int(raw.get("privacy") or 0)
    except (TypeError, ValueError):
        privacy = 0

    entry: dict[str, Any] = {
        "id": pid,
        "name": str(raw.get("name") or "").strip() or str(pid),
        "coverImgUrl": str(raw.get("coverImgUrl") or raw.get("picUrl") or "").strip(),
        "trackCount": track_count,
        "playCount": play_count,
        "description": str(raw.get("description") or "").strip(),
        "tags": [str(tag).strip() for tag in (raw.get("tags") or []) if str(tag).strip()]
        if isinstance(raw.get("tags"), list)
        else [],
        "creator": creator,
        "subscribed": bool(raw.get("subscribed")),
        "specialType": special_type,
        "privacy": privacy,
    }
    if owner_uid is not None:
        is_collected = bool(raw.get("subscribed")) or (bool(creator_uid_str) and creator_uid_str != owner_uid)
        entry["is_liked"] = special_type == 5 and not is_collected
        entry["category"] = "collected" if is_collected else "created"
    return entry


@app.get("/netease/playlists")
async def netease_playlists(request: Request, response: Response) -> dict:
    """获取当前浏览器个人网易云账号的歌单（自建与收藏，严格按请求头隔离）"""
    _require_source_enabled(settings.netease_enabled, "网易云音乐")
    response.headers["Cache-Control"] = "no-store, private"
    cookie = _get_netease_cookie_from_header(request)
    account = await netease.user_account(cookie=cookie)
    profile = (account or {}).get("profile") or {}
    uid = profile.get("userId")
    if not uid:
        raise HTTPException(status_code=400, detail="unable to determine uid from cookie")
    uid_str = str(uid)
    nickname = str(profile.get("nickname") or "").strip()

    page_size = 100
    max_pages = 5
    offset = 0
    seen_ids: set[str] = set()
    all_playlists: list[dict[str, Any]] = []
    has_more = False

    for _ in range(max_pages):
        data = await netease.user_playlist(uid=uid_str, cookie=cookie, limit=page_size, offset=offset)
        batch = data.get("playlist") if isinstance(data, dict) else None
        if not isinstance(batch, list) or not batch:
            has_more = False
            break
        added_this_page = 0
        for item in batch:
            normalized = _normalize_netease_playlist_entry(item, owner_uid=uid_str)
            if not normalized:
                continue
            pid_key = str(normalized["id"])
            if pid_key in seen_ids:
                continue
            seen_ids.add(pid_key)
            all_playlists.append(normalized)
            added_this_page += 1
        has_more = bool(data.get("more")) and added_this_page > 0 and len(batch) >= page_size
        if not has_more:
            break
        offset += len(batch)

    created = [p for p in all_playlists if p.get("category") == "created"]
    collected = [p for p in all_playlists if p.get("category") == "collected"]
    return {
        "code": 200,
        "uid": uid_str,
        "nickname": nickname,
        "playlist": all_playlists,
        "created": created,
        "collected": collected,
        "total": len(all_playlists),
        "has_more": has_more,
    }


@app.post("/queue/netease")
async def add_queue_netease(req: AddNeteaseQueueRequest) -> dict:
    _require_source_enabled(settings.netease_enabled, "网易云音乐")
    try:
        item_id, trial = await _enqueue_netease_song(
            song_id=req.song_id,
            title=req.title,
            artist=req.artist,
            play_now=req.play_now,
            requested_by="web",
            album=req.album,
            duration_ms=req.duration_ms,
            artwork_url=req.cover_url,
            quality_level=req.level,
        )
        return {"ok": True, "id": item_id, "trial": trial}
    except HTTPException as exc:
        logger.warning(
            "Failed to enqueue netease song_id=%s title=%r: HTTP %s %s",
            req.song_id,
            req.title,
            exc.status_code,
            exc.detail,
        )
        raise
    except Exception as e:
        logger.error(f"Failed to enqueue netease song {req.song_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/queue/qqmusic")
async def add_queue_qqmusic(req: AddQQMusicQueueRequest) -> dict:
    _require_source_enabled(settings.qqmusic_enabled, "QQ 音乐")
    try:
        item_id, trial = await _enqueue_qqmusic_song(
            song_mid=req.song_mid,
            title=req.title,
            artist=req.artist,
            play_now=req.play_now,
            requested_by="web",
            quality=req.quality,
            album_mid=req.album_mid,
            duration_ms=req.duration_ms,
        )
        return {"ok": True, "id": item_id, "trial": trial}
    except HTTPException as exc:
        logger.warning(
            "Failed to enqueue qqmusic song_mid=%s title=%r: HTTP %s %s",
            req.song_mid,
            req.title,
            exc.status_code,
            exc.detail,
        )
        raise
    except Exception as e:
        logger.error(f"Failed to enqueue qqmusic song {req.song_mid}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


async def _enqueue_bilibili_pages(req: AddBilibiliQueueRequest) -> dict:
    video = _extract_bilibili_video_id(req.video_id)
    if not video or requested_page(req.video_id) is not None or part_ref(req.video_id):
        raise HTTPException(400, '批量入队需要完整视频标识，不支持指定分集')
    entries = await asyncio.to_thread(_bilibili_page_entries, video)
    items = []
    for entry in entries:
        _ensure_bilibili_duration_allowed(entry['duration_ms'], video_id=video, title=entry['title'])
        items.append(QueueItem(track_id=entry['track_id'], title=entry['title'], artist=entry['artist'],
                               album=entry['album'], duration=entry['duration_ms'], cover_url=entry['artwork_url'], source_url=''))
    with new_session() as session, session.begin():
        session.add_all(items)
        session.flush()
        ids = [item.id for item in items]
    _schedule_ts_description_update()
    return {'ok': True, 'id': ids[0], 'ids': ids, 'count': len(ids), 'trial': False}


def _multi_page_collection_preview(view_data: dict, video_id: str, *, limit: int):
    """Expand a multi-page video into one item per page."""
    base = _normalize_bilibili_view_data(view_data, fallback_video_id=video_id)
    if base is None:
        return None
    parts = read_parts(base["video_id"], view_data.get("pages"))
    items: list[CollectionItem] = []
    for part in parts[:limit]:
        metadata = part_metadata(base, part)
        items.append(
            CollectionItem(
                bvid=base["video_id"],
                title=str(metadata.get("title") or part.name),
                duration_ms=part.duration_ms,
                artwork_url=str(base.get("artwork_url") or ""),
                artist=str(base.get("artist") or ""),
                track_id=str(metadata.get("track_id") or ""),
            )
        )
    if not items:
        return None
    return CollectionPreview(
        "pages",
        0,
        None,
        str(base.get("title") or video_id),
        len(parts),
        items,
        len(parts) > len(items),
        cover=str(base.get("artwork_url") or ""),
        creator=str(base.get("artist") or ""),
        description=str(view_data.get("desc") or "").strip(),
    )


def _resolve_bilibili_collection_ref(req: AddBilibiliCollectionRequest):
    ref = parse_collection_url(req.url)
    if ref is not None:
        return ref
    if req.collection_id and req.kind in {"fav", "season"}:
        return CollectionRef(req.kind, req.collection_id, req.mid)
    video_id = _extract_bilibili_video_id(req.url)
    if video_id:
        try:
            view = _fetch_bilibili_view_sync(video_id)
        except HTTPException:
            view = {}
        pages = view.get("pages") if isinstance(view.get("pages"), list) else []
        if len(pages) > 1:
            preview = _multi_page_collection_preview(view, video_id, limit=200)
            if preview is not None:
                return preview
        ref = season_ref_from_view(view)
        if ref is not None:
            return ref
    raise HTTPException(status_code=400, detail="无法识别收藏夹或合集链接")


def _get_user_bilibili_cookie_from_header(request: Request) -> str:
    return sanitize_personal_cookie("bilibili", request.headers.get("X-Bilibili-Cookie") or "")


def _get_user_qqmusic_cookie_from_header(request: Request) -> str:
    return sanitize_personal_cookie("qqmusic", request.headers.get("X-QQMusic-Cookie") or "")


def _get_user_qqmusic_session_from_header(request: Request) -> str:
    raw = (request.headers.get("X-QQMusic-Session") or "").strip()
    return raw.replace("\r", "").replace("\n", "")[:8192]


async def _resolve_and_fetch_bilibili_collection(
    req: AddBilibiliCollectionRequest, *, limit: int, cookie_override: str = ""
):
    cookie = cookie_override.strip() or _get_admin_bilibili_cookie_or_none()

    def work():
        resolved = _resolve_bilibili_collection_ref(req)
        if isinstance(resolved, CollectionPreview):
            return resolved
        return fetch_collection(resolved, limit=limit, cookie=cookie)

    return await asyncio.to_thread(work)


def _bilibili_collection_payload(preview) -> dict:
    first_bvid = preview.items[0].bvid if preview.items else ""
    url = canonical_collection_url(preview.kind, preview.id, preview.mid, video_id=first_bvid)
    cover = str(getattr(preview, "cover", "") or "")
    if not cover and preview.items:
        cover = str(preview.items[0].artwork_url or "")
    return {
        "kind": preview.kind,
        "id": preview.id,
        "mid": preview.mid,
        "title": preview.title,
        "total": preview.total,
        "truncated": preview.truncated,
        "cover": cover,
        "creator": str(getattr(preview, "creator", "") or ""),
        "description": str(getattr(preview, "description", "") or ""),
        "url": url,
        "items": [
            {
                "video_id": item.bvid,
                "track_id": item.track_id or f"bilibili:{item.bvid}",
                "title": item.title,
                "duration_ms": item.duration_ms,
                "artwork_url": item.artwork_url,
                "artist": item.artist,
            }
            for item in preview.items
        ],
    }


def _serialize_user_bilibili_collection(item: UserBilibiliCollection) -> dict[str, Any]:
    return {
        "kind": item.kind,
        "id": item.id,
        "mid": item.mid,
        "title": item.title,
        "cover": item.cover,
        "media_count": item.media_count,
        "creator": item.creator,
        "category": item.category,
        "attr": item.attr,
        "intro": item.intro,
        "url": item.url,
    }


@app.get("/bilibili/user/collections")
async def bilibili_user_collections(
    request: Request,
    response: Response,
    mid: int | None = None,
    refresh: bool = False,
) -> dict:
    """读取用户个人 B 站收藏夹与合集（仅使用请求头 X-Bilibili-Cookie 或显式 UID，不读取后台共用 Cookie）"""
    _require_source_enabled(settings.bilibili_enabled, "B站")
    _set_no_store_headers(response)
    cookie = _get_user_bilibili_cookie_from_header(request) or None
    req_mid = mid if (mid is not None and mid > 0) else None
    cache_key = f"bili:cols:{req_mid or 'self'}:{hash_cache_secret(cookie or '')}"

    if not refresh:
        cached = _personal_library_cache.get(cache_key)
        if cached is not None:
            return cached

    target_mid = req_mid
    uname = ""
    logged_in = False

    if cookie:
        try:
            nav = await asyncio.to_thread(_fetch_bilibili_nav_sync, cookie)
            if bool(nav.get("isLogin")):
                logged_in = True
                nav_mid = _coerce_positive_int(nav.get("mid"))
                if target_mid is None:
                    target_mid = nav_mid
                    uname = str(nav.get("uname") or "").strip()
                elif nav_mid == target_mid:
                    uname = str(nav.get("uname") or "").strip()
        except Exception as exc:
            logger.warning("bilibili nav lookup failed while listing user collections: %s", exc)

    if target_mid is None:
        return {
            "logged_in": False,
            "mid": None,
            "uname": "",
            "created": [],
            "collected": [],
        }

    def _load_created() -> tuple[list[UserBilibiliCollection], str]:
        try:
            return (
                fetch_user_created_folders(
                    target_mid,
                    cookie=cookie,
                    default_creator=uname,
                ),
                "",
            )
        except HTTPException as exc:
            return [], str(exc.detail or "获取创建的收藏夹失败")

    def _load_collected() -> tuple[list[UserBilibiliCollection], str]:
        try:
            return fetch_user_collected_folders(target_mid, cookie=cookie), ""
        except HTTPException as exc:
            return [], str(exc.detail or "获取收藏的收藏夹/合集失败")

    # Fetch created folders and collected folders/seasons concurrently to cut latency ~40-50%.
    (created, created_err), (collected, collected_err) = await asyncio.gather(
        asyncio.to_thread(_load_created),
        asyncio.to_thread(_load_collected),
    )

    if not created and not collected and created_err and collected_err:
        raise HTTPException(status_code=502, detail=created_err)

    payload = {
        "logged_in": logged_in,
        "mid": target_mid,
        "uname": uname,
        "created": [_serialize_user_bilibili_collection(item) for item in created],
        "collected": [_serialize_user_bilibili_collection(item) for item in collected],
        "warnings": [msg for msg in (created_err, collected_err) if msg],
    }
    if not payload["warnings"]:
        _personal_library_cache.set(cache_key, payload, ttl_s=120.0)
    return payload


@app.post("/bilibili/user/qr/start")
async def bilibili_user_qr_start(request: Request, response: Response) -> dict:
    """启动用户个人 B 站扫码登录（仅返回 Cookie 给当前浏览器，不写入后台共用账号）"""
    _require_source_enabled(settings.bilibili_enabled, "B站")
    _enforce_personal_auth_rate_limit(request, "bili_qr_start")
    _set_no_store_headers(response)
    try:
        return await start_bilibili_qr_login_session(scope="user")
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/bilibili/user/qr/check")
async def bilibili_user_qr_check(session_id: str, response: Response) -> dict:
    """轮询用户个人 B 站扫码登录状态；成功后直接返回个人 Cookie 给当前浏览器"""
    _require_source_enabled(settings.bilibili_enabled, "B站")
    _set_no_store_headers(response)
    try:
        result = await poll_bilibili_qr_login_session(session_id, expected_scope="user")
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if result.get("status") == "authorized":
        cookie = sanitize_personal_cookie("bilibili", str(result.get("cookie") or ""))
        if cookie:
            try:
                nav = await asyncio.to_thread(_fetch_bilibili_nav_sync, cookie)
            except Exception as exc:
                logger.warning("failed to fetch bilibili account after user qr auth: %s", exc)
                nav = {}
            return {
                "status": "authorized",
                "code": result.get("code"),
                "message": result.get("message") or "登录成功",
                "cookie": cookie,
                "mid": nav.get("mid"),
                "uname": nav.get("uname") or "",
            }
        return {
            "status": "authorized",
            "code": result.get("code"),
            "message": "扫码已确认，但未拿到完整登录 Cookie，请重试一次",
            "cookie": "",
        }

    return {
        "status": result.get("status"),
        "code": result.get("code"),
        "message": result.get("message"),
    }


@app.post("/bilibili/user/cookie/validate")
async def bilibili_user_cookie_validate(
    req: AdminCookieSetRequest,
    request: Request,
    response: Response,
) -> dict:
    """校验用户个人 B 站 Cookie（仅校验并返回账号信息，不落服务器库）"""
    _require_source_enabled(settings.bilibili_enabled, "B站")
    _enforce_personal_auth_rate_limit(request, "bili_cookie_validate")
    _set_no_store_headers(response)
    cookie = sanitize_personal_cookie("bilibili", req.cookie or "")
    if not cookie:
        raise HTTPException(status_code=400, detail="Cookie 不能为空")
    nav = await asyncio.to_thread(_fetch_bilibili_nav_sync, cookie)
    if not bool(nav.get("isLogin")):
        raise HTTPException(status_code=400, detail="B 站 Cookie 未登录或已失效，请检查 SESSDATA")
    return {
        "ok": True,
        "cookie": cookie,
        "mid": nav.get("mid"),
        "uname": nav.get("uname") or "",
    }


@app.get("/bilibili/video/pages")
async def bilibili_video_pages(video_id: str) -> dict:
    _require_source_enabled(settings.bilibili_enabled, "B站")
    normalized = _extract_bilibili_video_id(video_id)
    if not normalized:
        raise HTTPException(status_code=400, detail="invalid bilibili video_id")
    entries = await asyncio.to_thread(_bilibili_page_entries, normalized)
    pages = []
    for entry in entries:
        reference = part_ref(entry["part_key"])
        pages.append(
            {
                "page": reference.page if reference else None,
                "track_id": entry["track_id"],
                "part_name": entry.get("part_name") or "",
                "title": entry["title"],
                "duration_ms": entry["duration_ms"],
            }
        )
    return {"video_id": normalized, "count": len(pages), "pages": pages}


@app.get("/bilibili/collections/resolve")
async def bilibili_collection_resolve(
    request: Request,
    url: str = "",
    kind: str = "",
    collection_id: int | None = None,
    mid: int | None = None,
    limit: int = 12,
) -> dict:
    _require_source_enabled(settings.bilibili_enabled, "B站")
    limit = max(1, min(int(limit or 12), 200))
    req = AddBilibiliCollectionRequest(
        url=url,
        kind=kind,
        collection_id=collection_id,
        mid=mid,
        limit=limit,
    )
    user_cookie = _get_user_bilibili_cookie_from_header(request)
    preview = await _resolve_and_fetch_bilibili_collection(req, limit=limit, cookie_override=user_cookie)
    return _bilibili_collection_payload(preview)


def _insert_bilibili_collection_rows(preview) -> tuple[list[int], int]:
    """Insert collection rows, skipping videos over the duration limit."""
    rows: list[QueueItem] = []
    skipped = 0
    for item in preview.items:
        try:
            _ensure_bilibili_duration_allowed(
                item.duration_ms, video_id=item.bvid, title=item.title
            )
        except HTTPException:
            skipped += 1
            continue
        rows.append(
            QueueItem(
                track_id=item.track_id or f"bilibili:{item.bvid}",
                title=item.title,
                artist=item.artist,
                album=preview.title,
                duration=item.duration_ms,
                cover_url=item.artwork_url,
                source_url="",
            )
        )
    if not rows:
        raise HTTPException(status_code=400, detail="收藏夹或合集的视频都超过了时长限制")
    with new_session() as session, session.begin():
        session.add_all(rows)
        session.flush()
        ids = [int(row.id) for row in rows]
    _schedule_ts_description_update()
    return ids, skipped


@app.post("/queue/bilibili/collection")
async def add_queue_bilibili_collection(req: AddBilibiliCollectionRequest, request: Request) -> dict:
    _require_source_enabled(settings.bilibili_enabled, "B站")
    limit = max(1, min(int(req.limit or 100), 200))
    user_cookie = _get_user_bilibili_cookie_from_header(request)
    preview = await _resolve_and_fetch_bilibili_collection(req, limit=limit, cookie_override=user_cookie)
    if not preview.items:
        raise HTTPException(status_code=404, detail="收藏夹或合集没有可播放视频")

    ids, skipped = await asyncio.to_thread(_insert_bilibili_collection_rows, preview)
    logger.info(
        "queued %s videos from bilibili %s %s", len(ids), preview.kind, preview.id
    )
    if req.play_now and ids:
        await _continue_auto_play(
            None,
            repeat_finished=False,
            preferred_item_id=int(ids[0]),
            requested_by="web",
        )
    else:
        await _auto_start_if_idle(requested_by="web")
    return {
        "ok": True,
        "kind": preview.kind,
        "collection_id": preview.id,
        "title": preview.title,
        "total": preview.total,
        "truncated": preview.truncated,
        "count": len(ids),
        "skipped": skipped,
        "ids": ids,
        "id": ids[0],
    }


@app.post("/queue/bilibili")
async def add_queue_bilibili(req: AddBilibiliQueueRequest) -> dict:
    _require_source_enabled(settings.bilibili_enabled, "B站")
    try:
        if req.include_all_pages:
            result = await _enqueue_bilibili_pages(req)
            if req.play_now and result.get("id"):
                await _continue_auto_play(
                    None,
                    repeat_finished=False,
                    preferred_item_id=int(result["id"]),
                    report_initial_error=True,
                    requested_by="web",
                )
            return result
        item_id, trial = await _enqueue_bilibili_song(
            video_id=req.video_id,
            title=req.title,
            artist=req.artist,
            play_now=req.play_now,
            requested_by="web",
            album=req.album,
            duration_ms=req.duration_ms,
            artwork_url=req.cover_url,
        )
        return {"ok": True, "id": item_id, "trial": trial}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to enqueue bilibili video {req.video_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


def _active_ytdlp_cookies_file() -> str:
    return materialize_ytdlp_cookies(
        str(settings.ytdlp_cookies or ""),
        str(settings.ytdlp_cookies_file or ""),
        YTDLP_COOKIES_TMP,
    )


def _get_ytdlp_download_lock(key: str) -> asyncio.Lock:
    lock = _ytdlp_download_locks.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _ytdlp_download_locks[key] = lock
    return lock


async def _resolve_ytdlp_playback_async(raw_source: str):
    webpage_url, _ = split_ytdlp_source(raw_source)
    lock = _get_ytdlp_download_lock(webpage_url or raw_source)
    protected: set[Path] = set()
    if _current_source_url:
        try:
            protected.add(Path(_current_source_url))
        except (TypeError, ValueError):
            pass
    async with lock:
        cookies_path = _active_ytdlp_cookies_file()
        return await asyncio.to_thread(
            resolve_ytdlp_playback,
            raw_source,
            cache_dir=YTDLP_AUDIO_DIR,
            max_duration_minutes=_int_setting(settings.ytdlp_max_duration_minutes, 180),
            cache_ttl_hours=_int_setting(settings.ytdlp_audio_cache_ttl_hours, 72),
            cache_max_mb=_int_setting(settings.ytdlp_audio_cache_max_mb, 2048),
            allow_private=bool(settings.direct_url_allow_private),
            cookies_file=cookies_path,
            proxy=str(settings.ytdlp_proxy or ""),
            sponsorblock_enabled=bool(settings.ytdlp_sponsorblock_enabled),
            sponsorblock_categories=str(settings.ytdlp_sponsorblock_categories or ""),
            protected_paths=protected,
        )


def _insert_universal_queue_rows(items: list[dict]) -> list[int]:
    rows = [
        QueueItem(
            track_id=str(it["track_id"])[:64],
            title=str(it.get("title") or "Untitled")[:255],
            artist=str(it.get("artist") or "")[:255],
            album=str(it.get("album") or "")[:255],
            duration=_coerce_positive_int(it.get("duration_ms")),
            cover_url=str(it.get("cover_url") or ""),
            source_url=str(it.get("source_url") or ""),
        )
        for it in items
    ]
    with new_session() as session, session.begin():
        session.add_all(rows)
        session.flush()
        ids = [int(row.id) for row in rows]
    _schedule_ts_description_update()
    return ids


@app.get("/sources/ytdlp/search")
async def sources_ytdlp_search(keywords: str, limit: int = 15) -> dict:
    _require_source_enabled(settings.ytdlp_enabled, "yt-dlp")
    try:
        items = await asyncio.to_thread(
            search_ytdlp,
            keywords,
            limit=limit,
            cookies_file=_active_ytdlp_cookies_file(),
            proxy=str(settings.ytdlp_proxy or ""),
        )
        return {"ok": True, "items": items, "count": len(items)}
    except UniversalSourceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.post("/sources/ytdlp/resolve")
async def sources_ytdlp_resolve(req: ResolveYtdlpRequest) -> dict:
    _require_source_enabled(settings.ytdlp_enabled, "yt-dlp")
    try:
        cap = int(req.limit or settings.ytdlp_max_playlist_items or 50)
        result = await asyncio.to_thread(
            resolve_ytdlp_url,
            req.url,
            allow_playlist=req.allow_playlist,
            max_playlist_items=cap,
            max_duration_minutes=_int_setting(settings.ytdlp_max_duration_minutes, 180),
            allow_private=bool(settings.direct_url_allow_private),
            cookies_file=_active_ytdlp_cookies_file(),
            proxy=str(settings.ytdlp_proxy or ""),
        )
        return {"ok": True, **result}
    except UniversalSourceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.post("/queue/ytdlp")
async def add_queue_ytdlp(req: AddYtdlpQueueRequest) -> dict:
    _require_source_enabled(settings.ytdlp_enabled, "yt-dlp")
    try:
        clean_url = await asyncio.to_thread(
            validate_http_url,
            req.url,
            allow_private=bool(settings.direct_url_allow_private),
        )
        if req.allow_playlist or not req.title.strip():
            cap = int(req.limit or settings.ytdlp_max_playlist_items or 50)
            resolved = await asyncio.to_thread(
                resolve_ytdlp_url,
                clean_url,
                allow_playlist=req.allow_playlist,
                max_playlist_items=cap,
                max_duration_minutes=_int_setting(settings.ytdlp_max_duration_minutes, 180),
                allow_private=bool(settings.direct_url_allow_private),
                cookies_file=_active_ytdlp_cookies_file(),
                proxy=str(settings.ytdlp_proxy or ""),
            )
            items = resolved["items"]
            skipped = resolved["skipped"]
            truncated = resolved["truncated"]
            playlist_title = resolved["playlist_title"]
        else:
            from .universal_sources import make_ytdlp_track_id
            items = [
                {
                    "track_id": make_ytdlp_track_id(clean_url),
                    "title": req.title.strip(),
                    "artist": req.artist.strip(),
                    "album": req.album.strip() or "yt-dlp",
                    "duration_ms": req.duration_ms,
                    "cover_url": req.cover_url.strip(),
                    "source_url": clean_url,
                }
            ]
            skipped = 0
            truncated = False
            playlist_title = ""
        ids = await asyncio.to_thread(_insert_universal_queue_rows, items)
        if req.play_now and ids:
            await _continue_auto_play(
                None,
                repeat_finished=False,
                preferred_item_id=ids[0],
                report_initial_error=True,
                requested_by="web",
            )
        return {
            "ok": True,
            "id": ids[0],
            "ids": ids,
            "count": len(ids),
            "skipped": skipped,
            "truncated": truncated,
            "playlist_title": playlist_title,
        }
    except UniversalSourceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.post("/queue/url")
async def add_queue_direct_url(req: AddDirectUrlQueueRequest) -> dict:
    _require_source_enabled(settings.direct_url_enabled, "直链/电台")
    try:
        track = await asyncio.to_thread(
            build_direct_url_track,
            req.url,
            title=req.title,
            artist=req.artist,
            album=req.album,
            cover_url=req.cover_url,
            allow_private=bool(settings.direct_url_allow_private),
        )
        ids = await asyncio.to_thread(_insert_universal_queue_rows, [track])
        if req.play_now and ids:
            await _continue_auto_play(
                None,
                repeat_finished=False,
                preferred_item_id=ids[0],
                report_initial_error=True,
                requested_by="web",
            )
        return {"ok": True, "id": ids[0], "title": track["title"], "source": "url"}
    except UniversalSourceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.get("/sources/local")
async def sources_local_list(dir: str = "", q: str = "", limit: int = 100, offset: int = 0) -> dict:
    _require_source_enabled(settings.local_music_enabled, "本地音频")
    try:
        local_root = resolve_local_root(settings.local_music_dir, REPO_ROOT)
        result = await asyncio.to_thread(list_local_audio, local_root, subdir=dir, query=q, limit=limit, offset=offset)
        # Do not expose full internal host directory path in unauthenticated listing response.
        return {"ok": True, **{k: v for k, v in result.items() if k != "root"}, "items": [
            {k: v for k, v in it.items() if k != "source_url"} for it in result["items"]
        ]}
    except UniversalSourceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.post("/queue/local")
async def add_queue_local(req: AddLocalQueueRequest) -> dict:
    _require_source_enabled(settings.local_music_enabled, "本地音频")
    try:
        local_root = resolve_local_root(settings.local_music_dir, REPO_ROOT)
        items = await asyncio.to_thread(
            collect_local_tracks,
            local_root,
            req.path,
            recursive=req.recursive,
            max_items=req.limit,
        )
        if not items:
            raise HTTPException(status_code=404, detail="指定目录中没有支持的音频文件")
        ids = await asyncio.to_thread(_insert_universal_queue_rows, items)
        if req.play_now and ids:
            await _continue_auto_play(
                None,
                repeat_finished=False,
                preferred_item_id=ids[0],
                report_initial_error=True,
                requested_by="web",
            )
        return {"ok": True, "id": ids[0], "ids": ids, "count": len(ids), "source": "local"}
    except UniversalSourceError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc


@app.get("/queue")
def get_queue(session: Session = Depends(get_session)) -> list[dict]:
    rows = session.execute(select(QueueItem).order_by(queue_rank)).scalars().all()
    return [_serialize_queue_item(row) for row in rows]


@app.post("/queue/reorder")
def reorder_queue(req: QueueOrderRequest, session: Session = Depends(get_session)) -> dict:
    persist_queue_order(session, req.track_ids)
    _schedule_ts_description_update()
    return {"ok": True}


@app.post("/queue/deduplicate")
def deduplicate_queue(session: Session = Depends(get_session)) -> dict:
    rows = session.execute(select(QueueItem).order_by(queue_rank)).scalars().all()
    if not rows:
        return {"ok": True, "removed": 0, "remaining": 0}
    keep_current_id = _current_queue_item_id
    # If currently playing track is in the queue, mark its track_id as owned by that row first.
    seen_track_ids: set[str] = set()
    to_delete: list[QueueItem] = []
    if keep_current_id is not None:
        for r in rows:
            if int(r.id) == int(keep_current_id):
                tid = str(r.track_id or "").strip()
                if tid:
                    seen_track_ids.add(tid)
                break
    for r in rows:
        if keep_current_id is not None and int(r.id) == int(keep_current_id):
            continue
        tid = str(r.track_id or "").strip()
        key = tid or f"title:{(r.title or '').strip().lower()}|{(r.artist or '').strip().lower()}"
        if key in seen_track_ids:
            to_delete.append(r)
        else:
            seen_track_ids.add(key)
    for r in to_delete:
        session.delete(r)
    if to_delete:
        session.commit()
        _cleanup_unreferenced_uploads()
        _schedule_ts_description_update()
    remaining = len(rows) - len(to_delete)
    return {"ok": True, "removed": len(to_delete), "remaining": remaining}


@app.post("/queue/shuffle-order")
def shuffle_queue_order(session: Session = Depends(get_session)) -> dict:
    rows = session.execute(select(QueueItem).order_by(queue_rank)).scalars().all()
    if len(rows) <= 1:
        return {"ok": True, "count": len(rows)}
    keep_current_id = _current_queue_item_id
    head_ids: list[int] = []
    rest_ids: list[int] = []
    for r in rows:
        rid = int(r.id)
        if keep_current_id is not None and rid == int(keep_current_id):
            head_ids.append(rid)
        else:
            rest_ids.append(rid)
    random.shuffle(rest_ids)
    new_order = head_ids + rest_ids
    persist_queue_order(session, new_order)
    _schedule_ts_description_update()
    return {"ok": True, "count": len(new_order)}


@app.delete("/queue")
async def clear_queue(session: Session = Depends(get_session)) -> dict:
    return await _clear_queue_internal(session)


@app.post("/queue")
async def add_queue(req: AddQueueRequest, session: Session = Depends(get_session)) -> dict:
    clean_source_url = (req.source_url or "").strip()
    if clean_source_url:
        try:
            clean_source_url = await asyncio.to_thread(
                validate_http_url,
                clean_source_url,
                allow_private=bool(settings.direct_url_allow_private),
            )
        except UniversalSourceError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    item = QueueItem(
        track_id=req.track_id,
        title=req.title,
        artist=req.artist,
        source_url=clean_source_url,
    )
    session.add(item)
    session.commit()
    return {"ok": True, "id": item.id}


@app.delete("/queue/{item_id}")
def delete_queue_item(item_id: int, session: Session = Depends(get_session)) -> dict:
    global _shuffle_queue, _current_shuffle_index

    item = session.get(QueueItem, item_id)
    if not item:
        raise HTTPException(status_code=404, detail="not found")
    removed_track_id = str(item.track_id or "")
    session.delete(item)
    session.commit()

    if _shuffle_enabled and item_id in _shuffle_queue:
        removed_index = _shuffle_queue.index(item_id)
        _shuffle_queue.remove(item_id)
        if removed_index <= _current_shuffle_index:
            _current_shuffle_index = max(-1, _current_shuffle_index - 1)

    if removed_track_id.startswith("upload:"):
        _cleanup_unreferenced_uploads(force_track_ids={removed_track_id}, session=session)

    _schedule_ts_description_update()
    return {"ok": True}


@app.post("/queue/{item_id}/play")
async def play_queue_item(item_id: int, session: Session = Depends(get_session)) -> dict:
    if session.get(QueueItem, item_id) is None:
        raise HTTPException(status_code=404, detail="queue item not found")
    await _continue_auto_play(None, repeat_finished=False,
        preferred_item_id=item_id, report_initial_error=True, requested_by="web")

    _schedule_ts_description_update()
    return {"ok": True}



@app.get("/history")
def history(session: Session = Depends(get_session)) -> list[dict]:
    rows = session.execute(select(HistoryItem).order_by(HistoryItem.id.desc()).limit(200)).scalars().all()
    return [_serialize_history_item(row) for row in rows]


@app.get("/history/stats")
def history_stats(days: int = 30, session: Session = Depends(get_session)) -> dict:
    clamped_days = max(0, min(int(days or 0), 3650))
    stmt = select(HistoryItem)
    if clamped_days > 0:
        cutoff = beijing_now() - timedelta(days=clamped_days)
        stmt = stmt.where(HistoryItem.played_at >= cutoff)
    rows = session.execute(stmt.order_by(HistoryItem.id.desc()).limit(5000)).scalars().all()

    total_plays = len(rows)
    total_duration_ms = 0
    track_counts: Counter[str] = Counter()
    track_meta: dict[str, dict[str, Any]] = {}
    requester_counts: Counter[str] = Counter()
    source_counts: Counter[str] = Counter()
    hourly: Counter[int] = Counter()
    daily: Counter[str] = Counter()

    for r in rows:
        tid = str(r.track_id or "").strip()
        src = tid.split(":", 1)[0] if ":" in tid else "netease"
        key = tid or f"{r.title}|{r.artist}"
        track_counts[key] += 1
        if key not in track_meta:
            cover = str(r.cover_url or "")
            if tid.startswith("jellyfin:"):
                jf_id = tid.split(":", 1)[1].strip()
                cover = f"/jellyfin/image/{jf_id}" if jf_id else ""
            track_meta[key] = {
                "track_id": tid,
                "title": str(r.title or ""),
                "artist": str(r.artist or ""),
                "cover_url": cover,
                "source": src,
            }
        if r.duration and int(r.duration) > 0:
            total_duration_ms += int(r.duration)
        req_by = str(r.requested_by or "").strip() or "web"
        requester_counts[req_by] += 1
        source_counts[src] += 1
        if r.played_at is not None:
            hourly[int(r.played_at.hour)] += 1
            daily[r.played_at.strftime("%Y-%m-%d")] += 1

    top_tracks = [
        {**track_meta[k], "plays": cnt}
        for k, cnt in track_counts.most_common(10)
    ]
    top_requesters = [
        {"name": name, "plays": cnt}
        for name, cnt in requester_counts.most_common(10)
    ]
    source_breakdown = [
        {"source": src, "plays": cnt}
        for src, cnt in source_counts.most_common()
    ]
    hourly_activity = [{"hour": h, "plays": hourly.get(h, 0)} for h in range(24)]

    today = beijing_now().date()
    trend_days = min(clamped_days, 14) if clamped_days > 0 else 14
    daily_trend = []
    for offset in range(trend_days - 1, -1, -1):
        d_str = (today - timedelta(days=offset)).strftime("%Y-%m-%d")
        daily_trend.append({"date": d_str, "plays": daily.get(d_str, 0)})

    return {
        "days": clamped_days,
        "total_plays": total_plays,
        "unique_tracks": len(track_counts),
        "total_duration_seconds": total_duration_ms // 1000,
        "top_tracks": top_tracks,
        "top_requesters": top_requesters,
        "source_breakdown": source_breakdown,
        "hourly_activity": hourly_activity,
        "daily_trend": daily_trend,
    }


def _scan_dir_usage(directory: Path) -> tuple[int, int]:
    total_bytes = 0
    file_count = 0
    if not directory.is_dir():
        return 0, 0
    for entry in directory.iterdir():
        try:
            if entry.is_file():
                total_bytes += int(entry.stat().st_size)
                file_count += 1
        except OSError:
            continue
    return total_bytes, file_count


async def _admin_cache_payload(session: Session) -> dict[str, Any]:
    bili_bytes, bili_files = await asyncio.to_thread(_scan_dir_usage, BILIBILI_AUDIO_DIR)
    yt_bytes, yt_files = await asyncio.to_thread(_scan_dir_usage, YTDLP_AUDIO_DIR)
    up_bytes, up_files = await asyncio.to_thread(_scan_dir_usage, upload_media.root_dir)
    q_count = int(session.execute(select(func.count(QueueItem.id))).scalar() or 0)
    voice_driver = str(get_runtime_setting_value(session, DEFINITION_BY_KEY["voice.driver"]) or "teamspeak")
    voice_connected = False
    voice_state = "offline"
    try:
        st = await voice.get_status()
        voice_connected = True
        voice_state = str(getattr(st, "state", "") or "STATE_IDLE")
    except Exception:
        pass
    return {
        "caches": {
            "bilibili": {
                "bytes": bili_bytes,
                "files": bili_files,
                "max_mb": _int_setting(settings.bilibili_audio_cache_max_mb, 2048),
                "ttl_hours": _int_setting(settings.bilibili_audio_cache_ttl_hours, 72),
            },
            "ytdlp": {
                "bytes": yt_bytes,
                "files": yt_files,
                "max_mb": _int_setting(settings.ytdlp_audio_cache_max_mb, 2048),
                "ttl_hours": _int_setting(settings.ytdlp_audio_cache_ttl_hours, 72),
            },
            "uploads": {
                "bytes": up_bytes,
                "files": up_files,
                "max_mb": _int_setting(settings.upload_media_max_mb, 200),
            },
        },
        "total_bytes": bili_bytes + yt_bytes + up_bytes,
        "total_files": bili_files + yt_files + up_files,
        "runtime": {
            "uptime_seconds": max(0, int(time.monotonic() - _backend_started_at)),
            "voice_driver": voice_driver,
            "voice_connected": voice_connected,
            "voice_state": voice_state,
            "queue_count": q_count,
            "sse_clients": len(_sse_subscribers),
        },
    }


class ClearCacheRequest(BaseModel):
    target: str = "all"  # "bilibili" | "ytdlp" | "uploads" | "all"


@app.get("/admin/cache")
async def admin_get_cache(request: Request, session: Session = Depends(get_session)) -> dict:
    require_admin(request, session)
    return await _admin_cache_payload(session)


@app.post("/admin/cache/clear")
async def admin_clear_cache(
    req: ClearCacheRequest,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    _, admin_session = require_admin(request, session)
    require_csrf(request, admin_session)
    target = str(req.target or "all").strip().lower()
    if target not in {"bilibili", "ytdlp", "uploads", "all"}:
        raise HTTPException(status_code=400, detail="invalid cache target")

    protected_paths: set[Path] = set()
    if _current_source_url:
        try:
            protected_paths.add(Path(_current_source_url).resolve(strict=False))
        except (TypeError, ValueError, OSError):
            pass

    def _clear_dir(directory: Path, *, active_upload_ids: set[str] | None = None) -> tuple[int, int]:
        cleared_files = 0
        cleared_bytes = 0
        if not directory.is_dir():
            return 0, 0
        for entry in list(directory.iterdir()):
            try:
                if not entry.is_file():
                    continue
                resolved = entry.resolve(strict=False)
                if resolved in protected_paths:
                    continue
                if active_upload_ids is not None:
                    if any(uid and entry.name.startswith(uid) for uid in active_upload_ids):
                        continue
                sz = int(entry.stat().st_size)
                entry.unlink(missing_ok=True)
                cleared_files += 1
                cleared_bytes += sz
            except OSError:
                continue
        return cleared_files, cleared_bytes

    total_cleared_files = 0
    total_cleared_bytes = 0
    if target in {"bilibili", "all"}:
        f, b = await asyncio.to_thread(_clear_dir, BILIBILI_AUDIO_DIR)
        total_cleared_files += f
        total_cleared_bytes += b
    if target in {"ytdlp", "all"}:
        f, b = await asyncio.to_thread(_clear_dir, YTDLP_AUDIO_DIR)
        total_cleared_files += f
        total_cleared_bytes += b
    if target in {"uploads", "all"}:
        active_tids = _active_queue_track_ids(session)
        active_upload_ids = {
            extract_upload_id(tid) for tid in active_tids if tid.startswith("upload:") and extract_upload_id(tid)
        }
        f, b = await asyncio.to_thread(_clear_dir, upload_media.root_dir, active_upload_ids=active_upload_ids)
        total_cleared_files += f
        total_cleared_bytes += b

    return {
        "ok": True,
        "cleared_files": total_cleared_files,
        "cleared_bytes": total_cleared_bytes,
        **(await _admin_cache_payload(session)),
    }


async def _replay_history_item(
    hist_item: HistoryItem,
    *,
    play_now: bool,
    requested_by: str,
    level: str | None = None,
    quality: str | None = None,
) -> dict:
    track_id = str(hist_item.track_id or "").strip()
    if not track_id:
        raise HTTPException(status_code=400, detail="history track_id is empty")

    _validate_quality_fields(track_id.split(":", 1)[0], level, quality)

    if track_id.startswith("netease:"):
        song_id = track_id.split(":", 1)[1].strip()
        if not song_id:
            raise HTTPException(status_code=400, detail="netease song_id is empty")

        item_id, trial = await _enqueue_netease_song(
            song_id=song_id,
            title=hist_item.title,
            artist=hist_item.artist,
            play_now=play_now,
            requested_by=requested_by,
            album=hist_item.album,
            duration_ms=hist_item.duration,
            artwork_url=hist_item.cover_url,
            quality_level=level,
        )
        return {
            "ok": True,
            "source": "netease",
            "queue_id": item_id,
            "trial": trial,
            "play_now": play_now,
            "message": f"{'Playing' if play_now else 'Added to queue'}: {hist_item.title}",
            "track": {
                "source": "netease",
                "track_id": f"netease:{song_id}",
                "song_id": song_id,
            },
        }

    if track_id.startswith("bilibili:"):
        video_id = track_id.split(':', 1)[1]
        if not video_id:
            raise HTTPException(status_code=400, detail="bilibili video_id is empty")

        item_id, trial = await _enqueue_bilibili_song(
            video_id=video_id,
            title=hist_item.title,
            artist=str(hist_item.artist or ""),
            play_now=play_now,
            requested_by=requested_by,
            album=str(hist_item.album or ""),
            duration_ms=hist_item.duration,
            artwork_url=str(hist_item.cover_url or ""),
        )
        return {
            "ok": True,
            "source": "bilibili",
            "queue_id": item_id,
            "trial": trial,
            "play_now": play_now,
            "message": f"{'Playing' if play_now else 'Added to queue'}: {hist_item.title}",
            "track": {
                "source": "bilibili",
                "track_id": f"bilibili:{video_id}",
                **_build_track_reference(track_id),
            },
        }

    if track_id.startswith("qqmusic:"):
        song_mid = track_id.split(":", 1)[1].strip()
        if not song_mid:
            raise HTTPException(status_code=400, detail="qqmusic song_mid is empty")

        item_id, trial = await _enqueue_qqmusic_song(
            song_mid=song_mid,
            title=hist_item.title,
            artist=str(hist_item.artist or ""),
            play_now=play_now,
            requested_by=requested_by,
            quality=quality,
            album_mid="",
            duration_ms=hist_item.duration,
        )
        return {
            "ok": True,
            "source": "qqmusic",
            "queue_id": item_id,
            "trial": trial,
            "play_now": play_now,
            "message": f"{'Playing' if play_now else 'Added to queue'}: {hist_item.title}",
            "track": {
                "source": "qqmusic",
                "track_id": f"qqmusic:{song_mid}",
                "song_mid": song_mid,
            },
        }

    if track_id.startswith("kugou:"):
        kg_song_id = track_id.split(":", 1)[1].strip()
        if not kg_song_id:
            raise HTTPException(status_code=400, detail="kugou song_id is empty")
        item_id = await _enqueue_kugou_song(
            song_id=kg_song_id,
            title=hist_item.title,
            artist=str(hist_item.artist or ""),
            album=str(hist_item.album or ""),
            duration_ms=hist_item.duration,
            cover_url=str(hist_item.cover_url or ""),
            play_now=play_now,
            requested_by=requested_by,
        )
        return {
            "ok": True,
            "source": "kugou",
            "queue_id": item_id,
            "trial": False,
            "play_now": play_now,
            "message": f"{'Playing' if play_now else 'Added to queue'}: {hist_item.title}",
            "track": {
                "source": "kugou",
                "track_id": f"kugou:{kg_song_id}",
            },
        }

    if track_id.startswith("jellyfin:"):
        jf_item_id = track_id.split(":", 1)[1].strip()
        if not jf_item_id:
            raise HTTPException(status_code=400, detail="jellyfin item_id is empty")
        item_id = await _enqueue_jellyfin_song(
            item_id=jf_item_id,
            title=hist_item.title,
            artist=str(hist_item.artist or ""),
            album=str(hist_item.album or ""),
            duration_ms=hist_item.duration,
            cover_url=str(hist_item.cover_url or ""),
            play_now=play_now,
            requested_by=requested_by,
        )
        return {
            "ok": True,
            "source": "jellyfin",
            "queue_id": item_id,
            "trial": False,
            "play_now": play_now,
            "message": f"{'Playing' if play_now else 'Added to queue'}: {hist_item.title}",
            "track": {
                "source": "jellyfin",
                "track_id": f"jellyfin:{jf_item_id}",
            },
        }

    if track_id.startswith("ytdlp:"):
        webpage_url, _ = split_ytdlp_source(str(hist_item.source_url or ""))
        try:
            clean_url = await asyncio.to_thread(
                validate_http_url,
                webpage_url,
                allow_private=bool(settings.direct_url_allow_private),
            )
        except UniversalSourceError as exc:
            raise HTTPException(status_code=exc.status_code, detail=f"无法重播 yt-dlp 历史曲目: {exc}") from exc
        ids = await asyncio.to_thread(
            _insert_universal_queue_rows,
            [{
                "track_id": track_id,
                "title": str(hist_item.title or clean_url),
                "artist": str(hist_item.artist or ""),
                "album": str(hist_item.album or "yt-dlp"),
                "duration_ms": hist_item.duration,
                "cover_url": str(hist_item.cover_url or ""),
                "source_url": clean_url,
            }],
        )
        qid = ids[0]
        if play_now:
            await _continue_auto_play(
                None,
                repeat_finished=False,
                preferred_item_id=qid,
                report_initial_error=True,
                requested_by=requested_by,
            )
        else:
            await _auto_start_if_idle(requested_by=requested_by)
        return {
            "ok": True,
            "source": "ytdlp",
            "queue_id": qid,
            "trial": False,
            "play_now": play_now,
            "message": f"{'Playing' if play_now else 'Added to queue'}: {hist_item.title}",
            "track": {
                "source": "ytdlp",
                "track_id": track_id,
                "webpage_url": clean_url,
            },
        }

    if track_id.startswith("url:"):
        try:
            track = await asyncio.to_thread(
                build_direct_url_track,
                str(hist_item.source_url or ""),
                title=str(hist_item.title or ""),
                artist=str(hist_item.artist or ""),
                album=str(hist_item.album or ""),
                cover_url=str(hist_item.cover_url or ""),
                allow_private=bool(settings.direct_url_allow_private),
            )
        except UniversalSourceError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
        ids = await asyncio.to_thread(_insert_universal_queue_rows, [track])
        qid = ids[0]
        if play_now:
            await _continue_auto_play(
                None,
                repeat_finished=False,
                preferred_item_id=qid,
                report_initial_error=True,
                requested_by=requested_by,
            )
        else:
            await _auto_start_if_idle(requested_by=requested_by)
        return {
            "ok": True,
            "source": "url",
            "queue_id": qid,
            "trial": False,
            "play_now": play_now,
            "message": f"{'Playing' if play_now else 'Added to queue'}: {hist_item.title}",
            "track": {
                "source": "url",
                "track_id": track["track_id"],
                "webpage_url": track["source_url"],
            },
        }

    if track_id.startswith("local:"):
        try:
            local_root = resolve_local_root(settings.local_music_dir, REPO_ROOT)
            local_path = resolve_local_playback_path(local_root, str(hist_item.source_url or ""))
        except UniversalSourceError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
        ids = await asyncio.to_thread(
            _insert_universal_queue_rows,
            [{
                "track_id": track_id,
                "title": str(hist_item.title or local_path.stem),
                "artist": str(hist_item.artist or ""),
                "album": str(hist_item.album or "Local"),
                "duration_ms": hist_item.duration,
                "cover_url": str(hist_item.cover_url or ""),
                "source_url": str(local_path),
            }],
        )
        qid = ids[0]
        if play_now:
            await _continue_auto_play(
                None,
                repeat_finished=False,
                preferred_item_id=qid,
                report_initial_error=True,
                requested_by=requested_by,
            )
        else:
            await _auto_start_if_idle(requested_by=requested_by)
        return {
            "ok": True,
            "source": "local",
            "queue_id": qid,
            "trial": False,
            "play_now": play_now,
            "message": f"{'Playing' if play_now else 'Added to queue'}: {hist_item.title}",
            "track": {
                "source": "local",
                "track_id": track_id,
            },
        }

    if track_id.startswith("upload:"):
        raise HTTPException(
            status_code=400,
            detail="临时上传音频不支持从历史记录重播，请重新上传文件",
        )

    raise HTTPException(status_code=400, detail=f"unsupported history source: {track_id}")


@app.post("/history/{history_id}/replay")
async def replay_from_history(
    history_id: int,
    play_now: bool = True,
    level: str | None = None,
    quality: str | None = None,
    session: Session = Depends(get_session)
) -> dict:
    """Replay a track from history using its track_id to get a fresh playable source"""
    hist_item = session.get(HistoryItem, history_id)
    if not hist_item:
        raise HTTPException(status_code=404, detail="History item not found")

    try:
        return await _replay_history_item(hist_item, play_now=play_now, requested_by="web_history", level=level, quality=quality)
    except HTTPException as e:
        if e.status_code in (402, 403):
            raise HTTPException(
                status_code=e.status_code,
                detail=f"Cannot replay '{hist_item.title}': {e.detail}"
            )
        raise


@app.get("/external/status", tags=["External API"])
async def external_status(session: Session = Depends(get_session)) -> dict:
    status = await voice_status()
    queue_items = get_queue(session=session)
    status["queue_length"] = len(queue_items)
    status["queue_preview"] = queue_items[:10]
    return status


@app.post("/external/player/action", tags=["External API"])
async def external_player_action(req: ExternalPlayerActionRequest) -> dict:
    action_aliases = {
        "resume": "play",
        "continue": "play",
        "switch": "next",
    }
    action = action_aliases.get((req.action or "").strip().lower(), (req.action or "").strip().lower())
    if action == "play":
        return await voice_play()
    if action == "pause":
        return await voice_pause()
    if action == "stop":
        return await voice_stop()
    if action == "next":
        return await voice_next()
    if action == "previous":
        return await voice_previous()
    if action == "skip":
        return await voice_skip()
    raise HTTPException(status_code=400, detail="unsupported action")


@app.put("/external/player/volume", tags=["External API"])
async def external_set_player_volume(
    req: VolumeUpdateRequest,
    session: Session = Depends(get_session),
) -> dict:
    return await set_voice_volume(req, session=session)


@app.post("/external/player/shuffle", tags=["External API"])
async def external_set_player_shuffle(req: ShuffleRequest) -> dict:
    return await voice_shuffle(req)


@app.post("/external/player/repeat", tags=["External API"])
async def external_set_player_repeat(req: RepeatRequest) -> dict:
    return await voice_repeat(req)


@app.get("/external/search", tags=["External API"])
async def external_search(
    keywords: str,
    source: str = "netease",
    limit: int = 20,
    page: int = 1,
) -> dict:
    query = (keywords or "").strip()
    if not query:
        raise HTTPException(status_code=400, detail="keywords is empty")

    provider = (source or "netease").strip().lower()
    page = max(1, int(page))
    limit = max(1, min(int(limit), 50))

    if provider == "bilibili":
        return await _bilibili_search_videos(keywords=query, limit=limit, page=page)

    if provider == "qqmusic":
        songs = await qqmusic.search_songs_simple(query, limit=limit, page=page)
        items = _normalize_qqmusic_search_items(songs)
        return {
            "source": provider,
            "keywords": query,
            "page": page,
            "limit": limit,
            "has_more": len(items) == limit,
            "items": items,
        }

    if provider != "netease":
        raise HTTPException(status_code=400, detail="unsupported source")

    offset = (page - 1) * limit
    result = await search(keywords=query, limit=limit, offset=offset)
    raw = result.raw
    total = _coerce_positive_int((((raw or {}).get("result") or {}).get("songCount")))
    items = _normalize_netease_search_items(raw)
    return {
        "source": provider,
        "keywords": query,
        "page": page,
        "limit": limit,
        "total": total,
        "has_more": (offset + len(items)) < total if total is not None else len(items) == limit,
        "items": items,
    }


@app.post("/external/queue", tags=["External API"])
async def external_add_queue(req: ExternalQueueRequest) -> dict:
    provider = (req.source or "netease").strip().lower()
    _validate_quality_fields(provider, req.level, req.quality)
    keywords = (req.keywords or "").strip()
    play_now = bool(req.play_now)

    if provider == "netease":
        song_id = (req.song_id or "").strip()
        title = (req.title or "").strip()
        artist = (req.artist or "").strip()
        album = (req.album or "").strip()
        cover_url = (req.cover_url or "").strip()
        duration_ms = req.duration_ms
        level = _resolve_enqueue_quality("netease", req.level)

        if not song_id:
            if not keywords:
                raise HTTPException(status_code=400, detail="song_id or keywords is required for netease")
            result = await search(keywords=keywords, limit=1, offset=0)
            items = _normalize_netease_search_items(result.raw)
            if not items:
                raise HTTPException(status_code=404, detail="netease song not found")
            first = items[0]
            song_id = str(first.get("song_id") or "").strip()
            title = title or str(first.get("title") or song_id).strip()
            artist = artist or str(first.get("artist") or "").strip()
            album = album or str(first.get("album") or "").strip()
            cover_url = cover_url or str(first.get("artwork_url") or "").strip()
            duration_ms = duration_ms if duration_ms is not None else _coerce_positive_int(first.get("duration_ms"))

        if song_id and (not title or not artist or not album or not cover_url or duration_ms is None):
            detail = await netease.song_detail(song_id=song_id)
            songs = (detail or {}).get("songs") or []
            if isinstance(songs, list) and songs and isinstance(songs[0], dict):
                normalized = _normalize_netease_song(songs[0])
                if normalized is not None:
                    title = title or str(normalized.get("title") or song_id).strip()
                    artist = artist or str(normalized.get("artist") or "").strip()
                    album = album or str(normalized.get("album") or "").strip()
                    cover_url = cover_url or str(normalized.get("artwork_url") or "").strip()
                    duration_ms = duration_ms if duration_ms is not None else _coerce_positive_int(normalized.get("duration_ms"))

        if not song_id:
            raise HTTPException(status_code=400, detail="song_id is empty")

        item_id, trial = await _enqueue_netease_song(
            song_id=song_id,
            title=title or song_id,
            artist=artist,
            play_now=play_now,
            requested_by="external_api",
            album=album,
            duration_ms=duration_ms,
            artwork_url=cover_url,
            quality_level=level,
        )
        return {
            "ok": True,
            "source": provider,
            "queue_id": item_id,
            "trial": trial,
            "play_now": play_now,
            "track": {
                "source": provider,
                "track_id": f"netease:{song_id}",
                "song_id": song_id,
                "title": title or song_id,
                "artist": artist,
                "album": album,
                "duration_ms": duration_ms,
                "artwork_url": cover_url,
                "level": level,
            },
        }

    if provider == "bilibili":
        video_id = _extract_bilibili_video_id(req.video_id)
        title = (req.title or "").strip()
        artist = (req.artist or "").strip()
        album = (req.album or "").strip()
        duration_ms = req.duration_ms
        cover_url = (req.cover_url or "").strip()

        if not video_id:
            if not keywords:
                raise HTTPException(status_code=400, detail="video_id or keywords is required for bilibili")
            result = await _bilibili_search_videos(keywords=keywords, limit=1, page=1)
            items = result.get("items") or []
            if not items:
                raise HTTPException(status_code=404, detail="bilibili video not found")
            first = items[0]
            video_id = _extract_bilibili_video_id(first.get("video_id"))
            title = title or str(first.get("title") or video_id).strip()
            artist = artist or str(first.get("artist") or "").strip()
            album = album or str(first.get("album") or "").strip()
            cover_url = cover_url or str(first.get("artwork_url") or "").strip()
            duration_ms = duration_ms if duration_ms is not None else _coerce_positive_int(first.get("duration_ms"))

        if video_id and (not title or not artist or not album or not cover_url or duration_ms is None):
            metadata = await _extract_bilibili_video_info(video_id)
            title = title or str(metadata.get("title") or video_id).strip()
            artist = artist or str(metadata.get("artist") or "").strip()
            album = album or str(metadata.get("album") or "").strip()
            cover_url = cover_url or str(metadata.get("artwork_url") or "").strip()
            duration_ms = duration_ms if duration_ms is not None else _coerce_positive_int(metadata.get("duration_ms"))

        if not video_id:
            raise HTTPException(status_code=400, detail="video_id is empty")

        item_id, trial = await _enqueue_bilibili_song(
            video_id=video_id,
            title=title or video_id,
            artist=artist,
            play_now=play_now,
            requested_by="external_api",
            album=album,
            duration_ms=duration_ms,
            artwork_url=cover_url,
        )
        return {
            "ok": True,
            "source": provider,
            "queue_id": item_id,
            "trial": trial,
            "play_now": play_now,
            "track": {
                "source": provider,
                "track_id": f"bilibili:{video_id}",
                "video_id": video_id,
                "title": title or video_id,
                "artist": artist,
                "album": album,
                "duration_ms": duration_ms,
                "artwork_url": cover_url,
                "webpage_url": _build_bilibili_video_url(video_id),
            },
        }

    if provider == "qqmusic":
        song_mid = (req.song_mid or "").strip()
        title = (req.title or "").strip()
        artist = (req.artist or "").strip()
        album = (req.album or "").strip()
        album_mid = (req.album_mid or "").strip()
        duration_ms = req.duration_ms
        quality = _resolve_enqueue_quality("qqmusic", req.quality)
        cover_url = (req.cover_url or "").strip()

        if not song_mid:
            if not keywords:
                raise HTTPException(status_code=400, detail="song_mid or keywords is required for qqmusic")
            songs = await qqmusic.search_songs_simple(keywords, limit=1, page=1)
            items = _normalize_qqmusic_search_items(songs)
            if not items:
                raise HTTPException(status_code=404, detail="qqmusic song not found")
            first = items[0]
            song_mid = str(first.get("song_mid") or "").strip()
            title = title or str(first.get("title") or song_mid).strip()
            artist = artist or str(first.get("artist") or "").strip()
            album = album or str(first.get("album") or "").strip()
            album_mid = album_mid or str(first.get("album_mid") or "").strip()
            cover_url = cover_url or str(first.get("artwork_url") or "").strip()
            duration_ms = duration_ms if duration_ms is not None else _coerce_positive_int(first.get("duration_ms"))

        if not song_mid:
            raise HTTPException(status_code=400, detail="song_mid is empty")
        if not title:
            raise HTTPException(status_code=400, detail="title is required for qqmusic")
        if not cover_url and album_mid:
            cover_url = qqmusic.get_song_cover_image(album_mid)

        item_id, trial = await _enqueue_qqmusic_song(
            song_mid=song_mid,
            title=title,
            artist=artist,
            play_now=play_now,
            requested_by="external_api",
            quality=quality,
            album_mid=album_mid,
            duration_ms=duration_ms,
        )
        return {
            "ok": True,
            "source": provider,
            "queue_id": item_id,
            "trial": trial,
            "play_now": play_now,
            "track": {
                "source": provider,
                "track_id": f"qqmusic:{song_mid}",
                "song_mid": song_mid,
                "title": title,
                "artist": artist,
                "album": album,
                "album_mid": album_mid,
                "duration_ms": duration_ms,
                "artwork_url": cover_url,
                "quality": quality,
            },
        }

    raise HTTPException(status_code=400, detail="unsupported source")


@app.get("/external/queue", tags=["External API"])
def external_get_queue(session: Session = Depends(get_session)) -> dict:
    items = get_queue(session=session)
    return {"count": len(items), "items": items}


@app.delete("/external/queue", tags=["External API"])
async def external_clear_queue(session: Session = Depends(get_session)) -> dict:
    return await clear_queue(session=session)


@app.delete("/external/queue/{item_id}", tags=["External API"])
def external_delete_queue_item(item_id: int, session: Session = Depends(get_session)) -> dict:
    return delete_queue_item(item_id=item_id, session=session)


@app.post("/external/queue/{item_id}/play", tags=["External API"])
async def external_play_queue_item(item_id: int, session: Session = Depends(get_session)) -> dict:
    return await play_queue_item(item_id=item_id, session=session)


@app.get("/external/history", tags=["External API"])
def external_history(session: Session = Depends(get_session)) -> dict:
    items = history(session=session)
    return {"count": len(items), "items": items}


@app.post("/external/history/{history_id}/replay", tags=["External API"])
async def external_replay_history(
    history_id: int,
    play_now: bool = True,
    level: str | None = None,
    quality: str | None = None,
    session: Session = Depends(get_session),
) -> dict:
    hist_item = session.get(HistoryItem, history_id)
    if not hist_item:
        raise HTTPException(status_code=404, detail="History item not found")
    return await _replay_history_item(hist_item, play_now=play_now, requested_by="external_history", level=level, quality=quality)


# 网易云音乐扩展功能 API

@app.get("/netease/search/suggest")
async def netease_search_suggest(keywords: str) -> dict:
    """搜索建议"""
    try:
        result = await netease.search_suggest(keywords)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/netease/search/hot")
async def netease_search_hot() -> dict:
    """热搜列表"""
    try:
        result = await netease.search_hot()
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/netease/search/default")
async def netease_search_default() -> dict:
    """默认搜索关键词"""
    try:
        result = await netease.search_default()
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/netease/playlist/categories")
async def netease_playlist_categories() -> dict:
    """歌单分类"""
    try:
        result = await netease.playlist_catlist()
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/netease/playlist/hot")
async def netease_playlist_hot_categories() -> dict:
    """热门歌单分类"""
    try:
        result = await netease.playlist_hot()
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/netease/playlist/top")
async def netease_top_playlists(cat: str = "全部", limit: int = 50, offset: int = 0) -> dict:
    """网友精选歌单"""
    try:
        result = await netease.top_playlist(cat=cat, limit=limit, offset=offset)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/netease/playlist/highquality")
async def netease_highquality_playlists(cat: str = "全部", limit: int = 20) -> dict:
    """精品歌单"""
    try:
        result = await netease.top_playlist_highquality(cat=cat, limit=limit)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/netease/playlist/search")
async def netease_search_playlists(
    keywords: str = "",
    limit: int = 30,
    offset: int = 0,
) -> dict:
    """按关键词搜索网易云歌单（type=1000，优先 /cloudsearch 自动回退 /search）"""
    _require_source_enabled(settings.netease_enabled, "网易云音乐")
    kw = (keywords or "").strip()
    if not kw:
        raise HTTPException(status_code=400, detail="keywords is required")
    safe_limit = max(1, min(int(limit), 50))
    safe_offset = max(0, int(offset))
    try:
        raw = await netease.search(keywords=kw, limit=safe_limit, offset=safe_offset, type_=1000)
        res_block = raw.get("result") if isinstance(raw, dict) and isinstance(raw.get("result"), dict) else {}
        raw_list = res_block.get("playlists") if isinstance(res_block.get("playlists"), list) else []
        playlists: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in raw_list:
            normalized = _normalize_netease_playlist_entry(item)
            if not normalized:
                continue
            pid_key = str(normalized["id"])
            if pid_key in seen:
                continue
            seen.add(pid_key)
            playlists.append(normalized)
        try:
            total = max(len(playlists), int(res_block.get("playlistCount") or 0))
        except (TypeError, ValueError):
            total = len(playlists)
        raw_has_more = res_block.get("hasMore")
        if isinstance(raw_has_more, bool):
            has_more = raw_has_more and len(playlists) > 0
        else:
            has_more = len(playlists) > 0 and (safe_offset + len(playlists) < total)
        return {
            "playlists": playlists,
            "total": total,
            "offset": safe_offset,
            "limit": safe_limit,
            "has_more": has_more,
            "result": {
                "playlists": playlists,
                "playlistCount": total,
            },
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/netease/playlist/{playlist_id}/detail")
async def netease_playlist_detail(playlist_id: str, request: Request, response: Response) -> dict:
    """歌单详情（优先使用个人 X-Netease-Cookie 访问自建/私密歌单，无头时回退管理员 Cookie）"""
    _require_source_enabled(settings.netease_enabled, "网易云音乐")
    try:
        has_personal = bool((request.headers.get("x-netease-cookie") or "").strip())
        cookie = _resolve_netease_discovery_cookie(request)
        if has_personal:
            response.headers["Cache-Control"] = "no-store, private"
        result = await netease.playlist_detail(playlist_id, cookie=cookie)
        return result
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/netease/song/{song_id}/lyric")
async def netease_song_lyric(song_id: str) -> dict:
    """获取歌词（优先 /lyric/new 返回 yrc 逐字歌词，旧版自动回退 /lyric）"""
    try:
        cookie = _get_admin_cookie_or_none()
        result = await netease.lyric_new(song_id, cookie=cookie)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/netease/recommend/playlists")
async def netease_recommend_playlists(limit: int = 30) -> dict:
    """推荐歌单"""
    try:
        cookie = _get_admin_cookie_or_none()
        result = await netease.personalized(limit=limit, cookie=cookie)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def _resolve_netease_discovery_cookie(request: Request) -> str | None:
    if (request.headers.get("x-netease-cookie") or "").strip():
        try:
            return _get_netease_cookie_from_header(request)
        except HTTPException:
            return None
    return _get_admin_cookie_or_none()


@app.get("/netease/toplist")
async def netease_toplist(limit: int = 12) -> dict:
    """网易云官方排行榜"""
    _require_source_enabled(settings.netease_enabled, "网易云音乐")
    try:
        raw = await netease.toplist()
        items = (raw or {}).get("list") or []
        result: list[dict] = []
        if isinstance(items, list):
            for entry in items[: max(1, min(limit, 50))]:
                if not isinstance(entry, dict):
                    continue
                pid = entry.get("id")
                if not pid:
                    continue
                result.append(
                    {
                        "id": str(pid),
                        "name": str(entry.get("name") or pid),
                        "coverImgUrl": str(entry.get("coverImgUrl") or ""),
                        "updateFrequency": str(entry.get("updateFrequency") or ""),
                        "description": str(entry.get("description") or ""),
                        "playCount": int(entry.get("playCount") or 0),
                        "trackCount": int(entry.get("trackCount") or 0),
                    }
                )
        return {"list": result}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/netease/recommend/songs")
async def netease_recommend_songs(request: Request) -> dict:
    """网易云每日推荐歌曲（需登录网易云账号 Cookie）"""
    _require_source_enabled(settings.netease_enabled, "网易云音乐")
    cookie = _resolve_netease_discovery_cookie(request)
    if not cookie:
        return {"requires_login": True, "songs": []}
    try:
        raw = await netease.recommend_songs(cookie=cookie)
        code = (raw or {}).get("code")
        if code in (301, 302, 401):
            return {"requires_login": True, "songs": []}
        data_block = (raw or {}).get("data")
        daily = (data_block.get("dailySongs") if isinstance(data_block, dict) else None) or (raw or {}).get("recommend") or []
        songs = [_mirror_netease_song_fields(dict(s)) for s in daily if isinstance(s, dict) and s.get("id")]
        return {"requires_login": False, "songs": songs}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/netease/personal-fm")
async def netease_personal_fm(request: Request) -> dict:
    """网易云私人 FM 推荐曲目（需登录网易云账号 Cookie）"""
    _require_source_enabled(settings.netease_enabled, "网易云音乐")
    cookie = _resolve_netease_discovery_cookie(request)
    if not cookie:
        return {"requires_login": True, "songs": []}
    try:
        raw = await netease.personal_fm(cookie=cookie)
        code = (raw or {}).get("code")
        if code in (301, 302, 401):
            return {"requires_login": True, "songs": []}
        fm_items = (raw or {}).get("data") or []
        songs = [_mirror_netease_song_fields(dict(s)) for s in fm_items if isinstance(s, dict) and s.get("id")]
        return {"requires_login": False, "songs": songs}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


def _get_admin_cookie_or_none() -> str | None:
    """获取管理员Cookie，如果不存在则返回None"""
    try:
        session = new_session()
        try:
            return _get_admin_cookie(session)
        finally:
            session.close()
    except HTTPException:
        return None


def _get_admin_bilibili_cookie_or_none() -> str | None:
    try:
        session = new_session()
        try:
            return _get_admin_bilibili_cookie(session)
        finally:
            session.close()
    except HTTPException:
        return None


def _load_bilibili_playwright_fallback_flag() -> bool:
    global _bilibili_playwright_fallback_enabled
    session = new_session()
    try:
        row = session.get(AppSetting, _BILIBILI_PLAYWRIGHT_FALLBACK_KEY)
        _bilibili_playwright_fallback_enabled = bool(row is not None and row.value == "1")
    except Exception as exc:
        logger.warning("failed to load bilibili playwright fallback flag: %s", exc)
        _bilibili_playwright_fallback_enabled = False
    finally:
        session.close()
    return _bilibili_playwright_fallback_enabled


def _set_bilibili_playwright_fallback_flag(session: Session, enabled: bool) -> None:
    global _bilibili_playwright_fallback_enabled
    row = session.get(AppSetting, _BILIBILI_PLAYWRIGHT_FALLBACK_KEY)
    value = "1" if enabled else "0"
    if row is None:
        session.add(AppSetting(key=_BILIBILI_PLAYWRIGHT_FALLBACK_KEY, value=value))
    else:
        row.value = value
    session.commit()
    _bilibili_playwright_fallback_enabled = enabled


# QQ 音乐 API 端点

@app.get("/bilibili/search/videos")
async def bilibili_search_videos(keywords: str, limit: int = 20, page: int = 1) -> dict:
    _require_source_enabled(settings.bilibili_enabled, "B站")
    try:
        return await _bilibili_search_videos(keywords=keywords, limit=limit, page=page)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/qqmusic/search")
async def qqmusic_search(keywords: str, search_type: int = 0, limit: int = 50, page: int = 1) -> dict:
    """QQ音乐搜索"""
    _require_source_enabled(settings.qqmusic_enabled, "QQ 音乐")
    try:
        result = await qqmusic.search_with_keyword(keywords, search_type, limit, page)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/qqmusic/search/songs")
async def qqmusic_search_songs(keywords: str, limit: int = 50, page: int = 1) -> dict:
    """QQ音乐搜索歌曲（简化版）"""
    _require_source_enabled(settings.qqmusic_enabled, "QQ 音乐")
    try:
        songs = await qqmusic.search_songs_simple(keywords, limit, page)
        return {"songs": songs}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/qqmusic/song/{song_mid}/url")
async def qqmusic_song_url(song_mid: str, quality: str = "320") -> dict:
    """获取QQ音乐播放URL"""
    try:
        data = await qqmusic.get_music_url(song_mid, quality)
        return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/qqmusic/song/{song_mid}/lyric")
async def qqmusic_song_lyric(song_mid: str, parse: bool = False) -> dict:
    """获取QQ音乐歌词"""
    try:
        if parse:
            data = await qqmusic.get_song_lyric(song_mid)
            parsed = qqmusic.parse_lyric(data)
            return {"lyric": parsed}
        else:
            lyric = await qqmusic.get_song_lyric_simple(song_mid)
            return {"lyric": lyric}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/qqmusic/playlist/{playlist_id}")
async def qqmusic_playlist_detail(playlist_id: str) -> dict:
    """获取QQ音乐歌单详情"""
    try:
        data = await qqmusic.get_song_list(playlist_id)
        return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/qqmusic/playlist/{playlist_id}/songs")
async def qqmusic_playlist_songs(playlist_id: str) -> dict:
    """获取QQ音乐歌单歌曲列表（简化版）"""
    try:
        songs = await qqmusic.get_song_list_simple(playlist_id)
        return {"songs": songs}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/qqmusic/playlist/{playlist_id}/name")
async def qqmusic_playlist_name(playlist_id: str) -> dict:
    """获取QQ音乐歌单名称"""
    try:
        name = await qqmusic.get_song_list_name_simple(playlist_id)
        return {"name": name}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/qqmusic/album/{album_mid}")
async def qqmusic_album_detail(album_mid: str) -> dict:
    """获取QQ音乐专辑详情"""
    try:
        data = await qqmusic.get_album_song_list(album_mid)
        return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/qqmusic/album/{album_mid}/name")
async def qqmusic_album_name(album_mid: str) -> dict:
    """获取QQ音乐专辑名称"""
    try:
        data = await qqmusic.get_album_name(album_mid)
        return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/qqmusic/singer/{singer_mid}")
async def qqmusic_singer_info(singer_mid: str) -> dict:
    """获取QQ音乐歌手信息"""
    try:
        data = await qqmusic.get_singer_info(singer_mid)
        return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/qqmusic/mv/{vid}")
async def qqmusic_mv_info(vid: str) -> dict:
    """获取QQ音乐MV信息"""
    try:
        data = await qqmusic.get_mv_info(vid)
        return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/qqmusic/album/{album_mid}/cover")
async def qqmusic_album_cover(album_mid: str) -> dict:
    """获取QQ音乐专辑封面URL"""
    try:
        cover_url = qqmusic.get_album_cover_image(album_mid)
        return {"cover_url": cover_url}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class QQMusicQRConfirmRequest(BaseModel):
    auth_url: str


@app.get("/admin/qqmusic/status")
async def admin_qqmusic_status(request: Request, session: Session = Depends(get_session)) -> dict:
    _require_admin_token(request)
    row = session.get(Secret, "qqmusic_cookie")
    return {
        "admin_cookie_set": bool(row and row.value),
        "session": qq_managed_session.status_payload(uin=qqmusic.get_uin()),
    }


@app.post("/admin/qqmusic/cookie")
async def admin_qqmusic_set_cookie(
    req: QQMusicCookieSetRequest,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    _require_admin_token(request)
    c = (req.cookie or "").strip()
    if not c:
        raise HTTPException(status_code=400, detail="cookie is empty")
    if c.lower().startswith("cookie:"):
        c = c.split(":", 1)[1].strip()
    c = c.replace("\r", "").replace("\n", "")
    _set_secret(session, "qqmusic_cookie", c)
    _delete_secret(session, "qqmusic_managed_session")
    qqmusic.set_cookie(c)
    qq_managed_session.apply_manual_cookie(c, persist=False, notify_cookie=False)
    return {
        "ok": True,
        "admin_cookie_set": True,
        "uin": qqmusic.get_uin(),
        "session": qq_managed_session.status_payload(uin=qqmusic.get_uin()),
    }


@app.post("/admin/qqmusic/qr/confirm")
async def admin_qqmusic_qr_confirm(
    req: QQMusicQRConfirmRequest,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    """管理员扫码成功后确认登录，优先换取可自动续期凭据并保存最终 cookies"""
    _require_admin_token(request)
    raw_res: dict[str, Any] = {}
    credential = None
    try:
        credential = await qq_oauth_client.authorize_from_redirect(req.auth_url)
    except Exception as exc:
        logger.debug("QQ OAuth credential exchange fallback: %s", type(exc).__name__)
    if credential is not None:
        c = qq_managed_session.apply_credential(credential)
        raw_res = {"ok": True, "mode": "managed_oauth", "uin": str(credential.musicid)}
        logger.info("QQ Music managed OAuth credential saved (auto-renew capable)")
    else:
        raw_res = await qqmusic.confirm_qr_login(req.auth_url)
        c = (qqmusic.get_cookie() or "").strip()
        if c:
            _set_secret(session, "qqmusic_cookie", c)
            _delete_secret(session, "qqmusic_managed_session")
            qq_managed_session.apply_manual_cookie(c, persist=False, notify_cookie=False)
            logger.info("QQ Music QR login cookie saved (cookie-only fallback)")
        else:
            logger.warning("QQ Music QR confirmation returned no cookie")
    ok = bool(c)
    return {
        "ok": ok,
        "admin_cookie_set": ok,
        "message": "" if ok else "扫码确认后未能换取登录凭据，请重试",
        "uin": qqmusic.get_uin(),
        "session": qq_managed_session.status_payload(uin=qqmusic.get_uin()),
        "raw": raw_res,
    }


@app.post("/admin/qqmusic/refresh")
async def admin_qqmusic_refresh(request: Request) -> dict:
    _require_admin_token(request)
    if qq_managed_session.status_payload().get("has_renewal_material"):
        return await qq_managed_session.refresh_now()
    res = await qqmusic.refresh_login()
    return {
        "ok": bool(res.get("success")),
        "result": "cookie_only",
        "message": str(res.get("message") or ""),
        "session": qq_managed_session.status_payload(uin=qqmusic.get_uin()),
    }


@app.get("/admin/bilibili/status")
async def admin_bilibili_status(request: Request, session: Session = Depends(get_session)) -> dict:
    _require_admin_token(request)
    row = session.get(Secret, "bilibili_cookie")
    playwright = await asyncio.to_thread(playwright_status_payload)
    return {
        "admin_cookie_set": bool(row and row.value),
        "playwright_available": await is_playwright_runtime_available(),
        "playwright_dependency_installed": playwright["playwright_dependency_installed"],
        "playwright_browser_installed": playwright["playwright_browser_installed"],
        "playwright_fallback_enabled": _bilibili_playwright_fallback_enabled,
        "playwright_install_state": playwright["playwright_install_state"],
        "playwright_install_running": playwright["playwright_install_running"],
        "playwright_install_message": playwright["playwright_install_message"],
        "playwright_install_log_tail": playwright["playwright_install_log_tail"],
    }


@app.post("/admin/bilibili/playwright/install")
async def admin_bilibili_playwright_install(request: Request) -> dict:
    _require_admin_token(request)
    return await asyncio.to_thread(start_playwright_install)


@app.get("/admin/bilibili/playwright/install")
async def admin_bilibili_playwright_install_status(request: Request) -> dict:
    _require_admin_token(request)
    state = await asyncio.to_thread(playwright_install_state)
    if state.get("state") == "success":
        reset_playwright_runtime_cache()
    return state


@app.post("/admin/bilibili/playwright/toggle")
async def admin_bilibili_playwright_toggle(
    req: BilibiliPlaywrightToggleRequest,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    _require_admin_token(request)
    _set_bilibili_playwright_fallback_flag(session, req.enabled)
    return {"ok": True, "playwright_fallback_enabled": req.enabled}


@app.get("/admin/bilibili/account")
async def admin_bilibili_account(request: Request, session: Session = Depends(get_session)) -> dict:
    _require_admin_token(request)
    cookie = _get_admin_bilibili_cookie(session)
    data = await asyncio.to_thread(_fetch_bilibili_nav_sync, cookie)
    return {
        "mid": data.get("mid"),
        "uname": data.get("uname") or "",
        "level_info": data.get("level_info") or {},
        "is_login": bool(data.get("isLogin")),
    }


@app.get("/admin/bilibili/cookie/check")
async def admin_bilibili_cookie_check(
    request: Request,
    session: Session = Depends(get_session),
    force: bool = False,
) -> dict:
    _require_admin_token(request)
    cookie = _get_admin_bilibili_cookie(session)
    return await asyncio.to_thread(_probe_bilibili_cookie_status, cookie, force=force)


@app.post("/admin/bilibili/cookie")
async def admin_bilibili_set_cookie(
    req: AdminCookieSetRequest,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    _require_admin_token(request)
    c = (req.cookie or "").strip()
    if not c:
        raise HTTPException(status_code=400, detail="cookie is empty")
    if c.lower().startswith("cookie:"):
        c = c.split(":", 1)[1].strip()
    c = c.replace("\r", "").replace("\n", "")
    nav = await asyncio.to_thread(_fetch_bilibili_nav_sync, c)
    if not bool(nav.get("isLogin")):
        raise HTTPException(status_code=400, detail="bilibili cookie is not logged in")
    _set_secret(session, "bilibili_cookie", c)
    return {
        "ok": True,
        "admin_cookie_set": True,
        "mid": nav.get("mid"),
        "uname": nav.get("uname") or "",
    }


@app.post("/admin/bilibili/qr/start")
async def admin_bilibili_qr_start(request: Request) -> dict:
    _require_admin_token(request)
    try:
        return await start_bilibili_qr_login_session(scope="admin")
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/admin/bilibili/qr/check")
async def admin_bilibili_qr_check(
    session_id: str,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    _require_admin_token(request)
    try:
        result = await poll_bilibili_qr_login_session(session_id, expected_scope="admin")
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    if result.get("status") == "authorized":
        cookie = str(result.get("cookie") or "").strip()
        if cookie:
            _set_secret(session, "bilibili_cookie", cookie)
            try:
                nav = await asyncio.to_thread(_fetch_bilibili_nav_sync, cookie)
            except Exception as exc:
                logger.warning("failed to fetch bilibili account after qr auth: %s", exc)
                nav = {}
            return {
                "status": "authorized",
                "code": result.get("code"),
                "message": result.get("message"),
                "admin_cookie_set": True,
                "mid": nav.get("mid"),
                "uname": nav.get("uname") or "",
            }
        return {
            "status": "authorized",
            "code": result.get("code"),
            "message": "扫码已确认，但未拿到完整登录 Cookie，请重试一次",
            "admin_cookie_set": False,
        }

    return {
        "status": result.get("status"),
        "code": result.get("code"),
        "message": result.get("message"),
        "admin_cookie_set": False,
        "raw": result.get("raw"),
    }


def _sanitize_media_url(value: Any) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    if raw.startswith("//"):
        return f"https:{raw}"
    if raw.lower().startswith("http://"):
        return "https://" + raw[7:]
    if raw.lower().startswith("https://"):
        return raw
    return ""


def _hydrate_qqmusic_cookie(request: Request | None = None) -> str:
    """Hydrate the shared global QQ Music playback client ONLY from server admin DB cookie.

    Never mutate the shared global `qqmusic` singleton with a per-user request header.
    """
    _ = request
    session = new_session()
    try:
        cookie = _get_admin_qqmusic_cookie(session)
    finally:
        session.close()
    if cookie:
        qqmusic.set_cookie(cookie)
    return cookie


def _normalize_qqmusic_playlist_summary(
    raw: dict[str, Any],
    *,
    category: str,
    default_creator: str = "",
) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    raw_id = raw.get("tid") if category == "created" else (raw.get("dissid") or raw.get("disstid") or raw.get("tid"))
    playlist_id = _coerce_positive_int(raw_id)
    if playlist_id is None:
        return None
    dirid = int(raw.get("dirid") or 0) if str(raw.get("dirid") or "").lstrip("-").isdigit() else 0
    name = str(raw.get("diss_name") or raw.get("dissname") or raw.get("title") or "").strip()
    if not name:
        return None
    cover = _sanitize_media_url(raw.get("diss_cover") or raw.get("logo") or raw.get("picurl") or "")
    song_count = _coerce_positive_int(raw.get("song_cnt") or raw.get("songnum") or raw.get("total_song_num")) or 0
    play_count = _coerce_positive_int(raw.get("listen_num") or raw.get("listennum")) or 0
    creator_name = str(raw.get("nickname") or raw.get("creator_name") or default_creator).strip()
    is_liked = category == "created" and (dirid == 201 or name == "我喜欢")
    return {
        "id": str(playlist_id),
        "source": "qqmusic",
        "kind": "playlist",
        "name": name,
        "coverImgUrl": cover,
        "song_count": song_count,
        "trackCount": song_count,
        "playCount": play_count,
        "dirid": dirid,
        "is_liked": is_liked,
        "category": category,
        "creator": {"nickname": creator_name} if creator_name else None,
        "url": f"https://y.qq.com/n/ryqq/playlist/{playlist_id}",
    }


def _normalize_qqmusic_detail_payload(detail: dict[str, Any], playlist_id: str) -> dict[str, Any]:
    if not isinstance(detail, dict) or detail.get("code") not in (0, "0"):
        raise HTTPException(status_code=502, detail="QQ 音乐未返回歌单详情，请检查歌单是否可访问")
    cdlist = detail.get("cdlist")
    if isinstance(cdlist, list) and not cdlist:
        raise HTTPException(status_code=404, detail="QQ 音乐歌单不存在或不可访问")
    if not isinstance(cdlist, list) or not isinstance(cdlist[0], dict):
        raise HTTPException(status_code=502, detail="QQ 音乐返回了无效的歌单详情")
    cd = cdlist[0]
    raw_songs = cd.get("songlist") if isinstance(cd.get("songlist"), list) else []
    tracks: list[dict[str, Any]] = []
    for song in raw_songs:
        if not isinstance(song, dict):
            continue
        norm = _normalize_qqmusic_song(song)
        if norm is None:
            continue
        singers = [
            {"name": str(s.get("name") or "").strip()}
            for s in (song.get("singer") or [])
            if isinstance(s, dict) and str(s.get("name") or "").strip()
        ]
        if not singers and norm["artist"]:
            singers = [{"name": norm["artist"]}]
        tracks.append(
            {
                **norm,
                "id": str(song.get("songid") or norm["song_mid"]),
                "name": norm["title"],
                "ar": singers,
                "al": {
                    "name": norm["album"],
                    "picUrl": norm["artwork_url"],
                },
                "dt": norm["duration_ms"],
            }
        )

    cover = _sanitize_media_url(cd.get("logo") or "")
    if not cover and tracks:
        cover = str(tracks[0].get("artwork_url") or "")
    creator_nick = str(cd.get("nickname") or "").strip()
    creator_avatar = _sanitize_media_url(cd.get("headurl") or "")
    disstid = str(cd.get("disstid") or playlist_id).strip() or playlist_id
    return {
        "playlist": {
            "id": disstid,
            "source": "qqmusic",
            "kind": "playlist",
            "name": str(cd.get("dissname") or f"QQ 音乐歌单 {disstid}").strip(),
            "coverImgUrl": cover,
            "description": str(cd.get("desc") or "").strip(),
            "playCount": _coerce_positive_int(cd.get("visitnum")) or 0,
            "trackCount": _coerce_positive_int(cd.get("total_song_num")) or len(tracks),
            "createTime": (_coerce_positive_int(cd.get("ctime")) or 0) * 1000,
            "creator": {
                "nickname": creator_nick,
                "avatarUrl": creator_avatar,
            },
            "url": f"https://y.qq.com/n/ryqq/playlist/{disstid}",
            "tracks": tracks,
        }
    }


_USER_QQ_QR_TTL_S = 300.0
_USER_QQ_QR_MAX_SESSIONS = 32
_user_qq_qr_sessions: dict[str, tuple[float, QQMusicClient, str, str]] = {}


def _prune_user_qq_qr_sessions(now: float | None = None) -> None:
    ts = time.time() if now is None else now
    expired = [sid for sid, (created_at, _, _, _) in _user_qq_qr_sessions.items() if (ts - created_at) > _USER_QQ_QR_TTL_S]
    for sid in expired:
        _user_qq_qr_sessions.pop(sid, None)
    while len(_user_qq_qr_sessions) >= _USER_QQ_QR_MAX_SESSIONS:
        oldest = min(_user_qq_qr_sessions.items(), key=lambda item: item[1][0])[0]
        _user_qq_qr_sessions.pop(oldest, None)


def _new_user_qqmusic_client(cookie: str) -> QQMusicClient:
    client = QQMusicClient()
    if cookie:
        client.set_cookie(cookie)
    return client


class UserQQRefreshRequest(BaseModel):
    session_bundle: str = ""


def _encrypt_user_qq_session(cred: QQCredential) -> str:
    if not cred.has_renewal_material():
        return ""
    payload = json.dumps({"v": 1, "cred": cred.to_dict()}, ensure_ascii=False, separators=(",", ":"))
    return encrypt_text(payload)


def _decrypt_user_qq_session(bundle: str) -> QQCredential | None:
    raw = str(bundle or "").strip()
    if not raw:
        return None
    try:
        decoded = decrypt_text(raw)
        parsed = json.loads(decoded)
    except Exception:
        return None
    if not isinstance(parsed, dict):
        return None
    return parse_qq_credential(parsed.get("cred"))


def _qq_cookie_has_musickey(cookie: str) -> bool:
    if not cookie:
        return False
    lowered = cookie.lower()
    return ("qqmusic_key=" in lowered) or ("qm_keyst=" in lowered)


def _is_qq_created_response_ok(raw: Any) -> bool:
    if not isinstance(raw, dict):
        return False
    code = raw.get("code")
    if code not in (0, "0"):
        return False
    return True


def _is_qq_auth_error_code(code: Any) -> bool:
    try:
        ci = int(code)
    except (TypeError, ValueError):
        return True
    return ci != 0 and (ci in AUTH_REJECTED_CODES or ci in (1000, 4000, 104003))


@app.post("/qqmusic/user/qr/start")
async def qqmusic_user_qr_start(request: Request, response: Response) -> dict:
    """启动用户个人 QQ 音乐扫码登录（完全独立，不触碰服务器共享播歌账号）"""
    _require_source_enabled(settings.qqmusic_enabled, "QQ 音乐")
    _enforce_personal_auth_rate_limit(request, "qq_qr_start")
    _set_no_store_headers(response)
    _prune_user_qq_qr_sessions()
    client = QQMusicClient()
    try:
        res = await client.get_qr_key()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"获取 QQ 音乐登录二维码失败: {exc}") from exc
    session_id = uuid.uuid4().hex
    qr_key = str(res.get("qr_key") or "")
    ptqrtoken = str(res.get("ptqrtoken") or "")
    _user_qq_qr_sessions[session_id] = (time.time(), client, qr_key, ptqrtoken)
    return {
        "session_id": session_id,
        "qr_image_base64": res.get("qr_image_base64") or "",
        "qr_key": qr_key,
        "ptqrtoken": ptqrtoken,
    }


@app.get("/qqmusic/user/qr/check")
async def qqmusic_user_qr_check(session_id: str, response: Response) -> dict:
    """轮询用户个人 QQ 音乐扫码登录状态；走完整 QQ OAuth 换取 musickey 与可自动续期凭据包"""
    _require_source_enabled(settings.qqmusic_enabled, "QQ 音乐")
    _set_no_store_headers(response)
    _prune_user_qq_qr_sessions()
    entry = _user_qq_qr_sessions.get(session_id)
    if entry is None:
        raise HTTPException(status_code=404, detail="二维码会话不存在或已过期，请重新获取")
    _, client, qr_key, ptqrtoken = entry
    res = await client.check_qr_status(qr_key, ptqrtoken)
    st = str(res.get("status") or "")
    if st == "expired":
        _user_qq_qr_sessions.pop(session_id, None)
        return {"status": "expired", "message": res.get("message") or "二维码已失效"}
    if st == "success":
        # Remove immediately before awaiting OAuth exchange to prevent concurrent double-confirm races.
        popped = _user_qq_qr_sessions.pop(session_id, None)
        if popped is None:
            return {"status": "waiting", "message": "登录确认处理中，请稍候"}
        auth_url = str(res.get("auth_url") or "").strip()
        if not auth_url:
            return {"status": "error", "message": "未获取到授权链接，请重新扫码"}

        # Complete QQ OAuth2 authorize -> QQConnectLogin.LoginServer.QQLogin exchange so we receive
        # a real musickey (qqmusic_key/qm_keyst) AND renewal material (refresh_token/refresh_key).
        cred: QQCredential | None = None
        try:
            cred = await qq_oauth_client.authorize_from_redirect(auth_url)
        except Exception as exc:
            logger.warning("personal qqmusic oauth exchange failed: %s", type(exc).__name__)

        if cred is not None:
            cookie = cred.playback_cookie()
            session_bundle = _encrypt_user_qq_session(cred)
            return {
                "status": "authorized",
                "message": "登录成功",
                "cookie": cookie,
                "uin": str(cred.musicid),
                "session_bundle": session_bundle,
                "has_renewal": bool(session_bundle),
                "expires_at": cred.expiry_timestamp(),
            }

        # Fallback only if legacy confirm yields an actual qqmusic_key/qm_keyst.
        try:
            await client.confirm_qr_login(auth_url)
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"完成 QQ 音乐登录失败: {exc}") from exc
        cookie = sanitize_personal_cookie("qqmusic", client.get_cookie())
        uin = client.get_uin()
        if not cookie or not uin or not _qq_cookie_has_musickey(cookie):
            return {
                "status": "error",
                "message": "QQ 音乐 OAuth 换取 musickey 失败，请重新扫码重试",
            }
        return {
            "status": "authorized",
            "message": "登录成功",
            "cookie": cookie,
            "uin": uin,
            "session_bundle": "",
            "has_renewal": False,
            "expires_at": None,
        }
    return {"status": st or "waiting", "message": res.get("message") or ""}


@app.post("/qqmusic/user/refresh")
async def qqmusic_user_refresh(
    req: UserQQRefreshRequest,
    request: Request,
    response: Response,
) -> dict:
    """无状态刷新用户个人 QQ 音乐 musickey（使用浏览器保存的 Fernet 加密续期包，不写服务器库）"""
    _require_source_enabled(settings.qqmusic_enabled, "QQ 音乐")
    _enforce_personal_auth_rate_limit(request, "qq_user_refresh")
    _set_no_store_headers(response)
    cred = _decrypt_user_qq_session(req.session_bundle)
    if cred is None or not cred.has_renewal_material():
        return {
            "ok": False,
            "status": "reauth_required",
            "message": "缺少自动续期凭据或凭据已失效，请重新扫码登录",
        }

    status, refreshed = await qq_oauth_client.refresh(cred)
    if status == "refreshed" and refreshed is not None:
        new_cookie = refreshed.playback_cookie()
        new_bundle = _encrypt_user_qq_session(refreshed)
        return {
            "ok": True,
            "status": "refreshed",
            "cookie": new_cookie,
            "uin": str(refreshed.musicid),
            "session_bundle": new_bundle,
            "has_renewal": bool(new_bundle),
            "expires_at": refreshed.expiry_timestamp(),
            "message": "QQ 音乐个人账号 Key 已续期",
        }
    if status == "reauth_required":
        return {
            "ok": False,
            "status": "reauth_required",
            "message": "QQ 音乐个人授权已过期，请重新扫码登录",
        }
    return {
        "ok": False,
        "status": status,
        "message": "QQ 音乐暂无法续期（上游限流或网络波动），稍后将自动重试",
    }


@app.post("/qqmusic/user/cookie/validate")
async def qqmusic_user_cookie_validate(
    req: AdminCookieSetRequest,
    request: Request,
    response: Response,
) -> dict:
    """校验用户个人 QQ 音乐 Cookie（完全独立，不写入服务器配置）"""
    _require_source_enabled(settings.qqmusic_enabled, "QQ 音乐")
    _enforce_personal_auth_rate_limit(request, "qq_cookie_validate")
    _set_no_store_headers(response)
    cookie = sanitize_personal_cookie("qqmusic", req.cookie or "")
    if not cookie:
        raise HTTPException(status_code=400, detail="Cookie 不能为空")
    client = _new_user_qqmusic_client(cookie)
    uin = client.get_uin()
    if not uin:
        raise HTTPException(status_code=400, detail="QQ 音乐 Cookie 中缺少 uin / p_uin / wxuin 字段")
    try:
        created_raw = await client.get_user_playlists()
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"校验 QQ 音乐 Cookie 失败: {exc}") from exc
    if not _is_qq_created_response_ok(created_raw):
        raise HTTPException(status_code=400, detail="QQ 音乐 Cookie 无效或已过期（缺少有效 qqmusic_key/qm_keyst）")
    data = created_raw.get("data") if isinstance(created_raw.get("data"), dict) else {}
    return {
        "ok": True,
        "cookie": cookie,
        "uin": uin,
        "nickname": str(data.get("hostname") or "").strip(),
    }


@app.get("/qqmusic/likes")
async def qqmusic_likes(
    request: Request,
    response: Response,
    refresh: bool = False,
) -> dict:
    """获取用户个人 QQ 音乐「我喜欢」与自建/收藏歌单（严格使用 X-QQMusic-Cookie；支持透明自动续 Key 与 O(1) LRU 缓存）"""
    _require_source_enabled(settings.qqmusic_enabled, "QQ 音乐")
    _set_no_store_headers(response)
    user_cookie = _get_user_qqmusic_cookie_from_header(request)
    user_session_bundle = _get_user_qqmusic_session_from_header(request)

    if not user_cookie and not user_session_bundle:
        return {
            "logged_in": False,
            "uin": "",
            "nickname": "",
            "liked_playlist_id": "",
            "total": 0,
            "songs": [],
            "playlists": [],
        }

    refreshed_cookie = ""
    refreshed_bundle = ""
    refreshed_expires_at: float | None = None

    # If cookie is missing but a valid encrypted session bundle exists, try restoring/refreshing it.
    if not user_cookie and user_session_bundle:
        cred = _decrypt_user_qq_session(user_session_bundle)
        if cred is not None:
            user_cookie = cred.playback_cookie()

    cache_key = f"qq:likes:{hash_cache_secret(user_cookie)}"
    if not refresh and user_cookie:
        cached = _personal_library_cache.get(cache_key)
        if cached is not None:
            return cached

    user_client = _new_user_qqmusic_client(user_cookie)
    if not user_client.get_uin():
        return {
            "logged_in": False,
            "reauth_required": True,
            "message": "QQ 音乐 Cookie 缺少有效账号信息，请重新扫码登录",
            "uin": "",
            "nickname": "",
            "liked_playlist_id": "",
            "total": 0,
            "songs": [],
            "playlists": [],
        }

    try:
        created_raw = await user_client.get_user_playlists()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"获取 QQ 音乐歌单失败: {exc}") from exc

    # Detect expired or invalid musickey; transparently attempt ONE renewal if X-QQMusic-Session is supplied.
    if not _is_qq_created_response_ok(created_raw):
        raw_code = created_raw.get("code") if isinstance(created_raw, dict) else -1
        if user_session_bundle and _is_qq_auth_error_code(raw_code):
            cred = _decrypt_user_qq_session(user_session_bundle)
            if cred is not None and cred.has_renewal_material():
                r_status, new_cred = await qq_oauth_client.refresh(cred)
                if r_status == "refreshed" and new_cred is not None:
                    refreshed_cookie = new_cred.playback_cookie()
                    refreshed_bundle = _encrypt_user_qq_session(new_cred)
                    refreshed_expires_at = new_cred.expiry_timestamp()
                    user_cookie = refreshed_cookie
                    cache_key = f"qq:likes:{hash_cache_secret(user_cookie)}"
                    user_client = _new_user_qqmusic_client(user_cookie)
                    try:
                        created_raw = await user_client.get_user_playlists()
                    except Exception as exc:
                        raise HTTPException(status_code=502, detail=f"续期后获取 QQ 音乐歌单失败: {exc}") from exc

        if not _is_qq_created_response_ok(created_raw):
            return {
                "logged_in": False,
                "reauth_required": True,
                "message": "QQ 音乐个人登录态已失效或缺少有效 musickey，请重新扫码登录",
                "uin": "",
                "nickname": "",
                "liked_playlist_id": "",
                "total": 0,
                "songs": [],
                "playlists": [],
            }

    created_data = created_raw.get("data") if isinstance(created_raw, dict) else {}
    if not isinstance(created_data, dict):
        created_data = {}
    hostname = str(created_data.get("hostname") or "").strip()
    raw_created_list = created_data.get("disslist") if isinstance(created_data.get("disslist"), list) else []

    playlists: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    liked_summary: dict[str, Any] | None = None

    for item in raw_created_list:
        summary = _normalize_qqmusic_playlist_summary(item, category="created", default_creator=hostname)
        if not summary:
            continue
        if summary["id"] in seen_ids:
            continue
        seen_ids.add(summary["id"])
        playlists.append(summary)
        if summary["is_liked"] and liked_summary is None:
            liked_summary = summary

    liked_playlist_id = liked_summary["id"] if liked_summary else ""

    # Fetch collected playlists and liked songs concurrently (pooled keep-alive connections).
    async def _fetch_collected() -> Any:
        try:
            return await user_client.get_user_collected_playlists(sin=0, ein=100)
        except Exception as exc:
            logger.debug("QQ Music collected playlists fetch skipped: %s", exc)
            return None

    async def _fetch_liked_detail() -> Any:
        if not liked_playlist_id:
            return None
        return await user_client.get_song_list(liked_playlist_id)

    collected_raw, detail_raw = await asyncio.gather(
        _fetch_collected(),
        _fetch_liked_detail(),
        return_exceptions=True,
    )

    if isinstance(collected_raw, dict):
        collected_data = collected_raw.get("data") if isinstance(collected_raw.get("data"), dict) else {}
        cdlist = collected_data.get("cdlist") if isinstance(collected_data, dict) else []
        if isinstance(cdlist, list):
            for item in cdlist:
                summary = _normalize_qqmusic_playlist_summary(item, category="collected")
                if not summary or summary["id"] in seen_ids:
                    continue
                seen_ids.add(summary["id"])
                playlists.append(summary)

    songs: list[dict[str, Any]] = []
    total = 0

    if liked_playlist_id:
        if isinstance(detail_raw, HTTPException):
            raise detail_raw
        if isinstance(detail_raw, Exception):
            raise HTTPException(status_code=502, detail=f"获取 QQ 音乐「我喜欢」歌曲失败: {detail_raw}") from detail_raw
        if detail_raw is not None:
            normalized_detail = _normalize_qqmusic_detail_payload(detail_raw, liked_playlist_id)
            pl = normalized_detail["playlist"]
            songs = pl["tracks"]
            total = int(pl.get("trackCount") or len(songs))
            if liked_summary is not None and not liked_summary.get("coverImgUrl") and pl.get("coverImgUrl"):
                liked_summary["coverImgUrl"] = pl["coverImgUrl"]

    base_payload: dict[str, Any] = {
        "logged_in": True,
        "uin": user_client.get_uin(),
        "nickname": hostname,
        "liked_playlist_id": liked_playlist_id,
        "total": total,
        "songs": songs,
        "playlists": playlists,
    }
    _personal_library_cache.set(cache_key, base_payload, ttl_s=120.0)

    if refreshed_cookie:
        return {
            **base_payload,
            "refreshed_cookie": refreshed_cookie,
            "refreshed_session_bundle": refreshed_bundle,
            "expires_at": refreshed_expires_at,
        }
    return base_payload


@app.get("/qqmusic/playlist/{playlist_id}/detail")
async def qqmusic_playlist_detail_normalized(
    playlist_id: str,
    request: Request,
    refresh: bool = False,
) -> dict:
    """获取标准化后的 QQ 音乐歌单详情（优先使用用户个人 X-QQMusic-Cookie，不修改共享实例）"""
    _require_source_enabled(settings.qqmusic_enabled, "QQ 音乐")
    user_cookie = _get_user_qqmusic_cookie_from_header(request)
    cache_key = f"qq:pl:{playlist_id}:{hash_cache_secret(user_cookie)}"
    if not refresh:
        cached = _personal_library_cache.get(cache_key)
        if cached is not None:
            return cached

    client = _new_user_qqmusic_client(user_cookie) if user_cookie else qqmusic
    if not user_cookie:
        _hydrate_qqmusic_cookie(None)
    try:
        detail = await client.get_song_list(playlist_id)
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="QQ 音乐歌单获取失败，请稍后重试") from exc
    normalized = _normalize_qqmusic_detail_payload(detail, playlist_id)
    _personal_library_cache.set(cache_key, normalized, ttl_s=300.0)
    return normalized


@app.post("/queue/qqmusic/playlist")
async def add_queue_qqmusic_playlist(req: AddQQMusicPlaylistRequest, request: Request) -> dict:
    _require_source_enabled(settings.qqmusic_enabled, "QQ 音乐")
    pid = str(req.playlist_id or "").strip()
    if not pid:
        raise HTTPException(status_code=400, detail="playlist_id is required")
    user_cookie = _get_user_qqmusic_cookie_from_header(request)
    result = await _enqueue_qq_playlist_by_id(
        pid,
        requested_by="web",
        play_first=bool(req.play_first),
        cookie_override=user_cookie,
    )
    return {"ok": True, **result}


@app.get("/qqmusic/user/info")
async def qqmusic_user_info(request: Request, response: Response) -> dict:
    """获取用户个人 QQ 音乐信息（严格使用 X-QQMusic-Cookie，隔离后台共用账号）"""
    _require_source_enabled(settings.qqmusic_enabled, "QQ 音乐")
    _set_no_store_headers(response)
    user_cookie = _get_user_qqmusic_cookie_from_header(request)
    if not user_cookie:
        raise HTTPException(status_code=401, detail="请先在「我的喜欢」登录个人 QQ 音乐账号")
    client = _new_user_qqmusic_client(user_cookie)
    try:
        return await client.get_user_info()
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


@app.get("/qqmusic/user/playlists")
async def qqmusic_user_playlists(request: Request, response: Response) -> dict:
    """获取用户个人 QQ 音乐歌单（严格使用 X-QQMusic-Cookie，隔离后台共用账号）"""
    _require_source_enabled(settings.qqmusic_enabled, "QQ 音乐")
    _set_no_store_headers(response)
    user_cookie = _get_user_qqmusic_cookie_from_header(request)
    if not user_cookie:
        raise HTTPException(status_code=401, detail="请先在「我的喜欢」登录个人 QQ 音乐账号")
    client = _new_user_qqmusic_client(user_cookie)
    try:
        return await client.get_user_playlists()
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e))


def _persist_qq_router_cookie(cookie: str) -> None:
    session = new_session()
    try:
        _set_secret(session, "qqmusic_cookie", cookie)
        _delete_secret(session, "qqmusic_managed_session")
    finally:
        session.close()


app.include_router(
    create_qqmusic_login_router(
        qqmusic,
        _require_admin_token,
        managed_session=qq_managed_session,
        on_cookie_updated=_persist_qq_router_cookie,
    )
)


# ---------------------------------------------------------------------------
# Saved Queues, Temporary Upload Media, Share Resolution, Jellyfin & Kugou
# ---------------------------------------------------------------------------

async def _auto_start_if_idle(*, requested_by: str = "web") -> bool:
    try:
        st = await voice.get_status()
        cur = str(getattr(st, "state", "") or "").strip().upper()
        if cur == "STATE_IDLE" and not _recovery_status_payload()["pending"]:
            await _continue_auto_play(None, repeat_finished=False, requested_by=requested_by)
            return _current_queue_item_id is not None
    except Exception:
        pass
    return False


async def _enqueue_qq_playlist_by_id(
    playlist_id: str,
    *,
    requested_by: str = "web",
    play_first: bool = False,
    cookie_override: str = "",
) -> dict[str, Any]:
    if cookie_override.strip():
        fetch_client = _new_user_qqmusic_client(cookie_override.strip())
    else:
        session = new_session()
        try:
            cookie = _get_admin_qqmusic_cookie(session)
            qqmusic.set_cookie(cookie)
        finally:
            session.close()
        fetch_client = qqmusic
    try:
        detail = await fetch_client.get_song_list(playlist_id)
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=502, detail="QQ 音乐歌单获取失败，请稍后重试") from exc
    if not isinstance(detail, dict) or detail.get("code") not in (0, "0"):
        raise HTTPException(status_code=502, detail="QQ 音乐未返回歌单详情，请检查歌单是否可访问")
    cdlist = detail.get("cdlist")
    if isinstance(cdlist, list) and not cdlist:
        raise HTTPException(status_code=404, detail="QQ 音乐歌单不存在或不可访问")
    if not isinstance(cdlist, list) or not isinstance(cdlist[0], dict):
        raise HTTPException(status_code=502, detail="QQ 音乐返回了无效的歌单详情")
    playlist = cdlist[0]
    song_list = playlist.get("songlist")
    if not isinstance(song_list, list):
        raise HTTPException(status_code=502, detail="QQ 音乐返回了无效的歌单曲目列表")
    if not song_list:
        raise HTTPException(status_code=404, detail="QQ 音乐歌单没有曲目")

    added_ids: list[int] = []
    failed = 0
    for song in song_list:
        track = _normalize_qqmusic_song(song) if isinstance(song, dict) else None
        if track is None:
            failed += 1
            continue
        item_id, _ = await _enqueue_qqmusic_song(
            song_mid=track["song_mid"],
            title=track["title"],
            artist=track["artist"],
            play_now=False,
            requested_by=requested_by,
            album_mid=track["album_mid"],
            duration_ms=track["duration_ms"],
            defer_stream=True,
        )
        added_ids.append(item_id)
    if not added_ids:
        raise HTTPException(status_code=404, detail="QQ 音乐歌单中没有可加入的曲目")
    if play_first:
        try:
            await _continue_auto_play(
                None, repeat_finished=False, preferred_item_id=added_ids[0],
                report_initial_error=True, requested_by=requested_by,
            )
        except HTTPException as exc:
            if exc.status_code == 409:
                raise
            # The import succeeded even if the requested first track cannot play.
            playback_error = "歌单已入队，首曲未能立即播放"
        except httpx.HTTPError:
            playback_error = "歌单已入队，首曲暂时无法取流"
        else:
            playback_error = ""
    else:
        await _auto_start_if_idle(requested_by=requested_by)
        playback_error = ""
    title = str(playlist.get("dissname") or playlist_id).strip()
    return {"added": len(added_ids), "failed": failed, "title": title, "playback_error": playback_error}


def _qq_playlist_import_notice(result: dict[str, Any]) -> str:
    notice = f"已从 QQ 音乐歌单《{result['title']}》加入 {result['added']} 首歌曲"
    if result["failed"]:
        notice += f"，{result['failed']} 首无法加入"
    if result["playback_error"]:
        notice += f"。{result['playback_error']}"
    return notice


async def _enqueue_jellyfin_song(
    *,
    item_id: str,
    title: str,
    artist: str = "",
    album: str = "",
    duration_ms: int | None = None,
    cover_url: str = "",
    play_now: bool = False,
    requested_by: str = "web",
) -> int:
    if not jellyfin.enabled:
        raise HTTPException(status_code=400, detail="Jellyfin 音乐库未启用")
    try:
        clean_id = validate_jellyfin_id(item_id, label="item_id")
    except JellyfinError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    if not title:
        try:
            detail = await jellyfin.get_song_detail(clean_id)
        except JellyfinError as exc:
            raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=502, detail=describe_jellyfin_error(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=describe_jellyfin_error(exc)) from exc
        if detail:
            title = detail["name"]
            artist = artist or detail["artist"]
            album = album or detail["album"]
            duration_ms = duration_ms or detail.get("duration_ms")
            cover_url = cover_url or detail.get("cover_url") or ""
        else:
            title = clean_id
    session = new_session()
    try:
        row = QueueItem(
            track_id=f"jellyfin:{clean_id}",
            title=title[:255],
            artist=(artist or "")[:255],
            album=(album or "")[:255],
            duration=duration_ms,
            cover_url=cover_url or "",
            source_url="",
        )
        session.add(row)
        session.commit()
        session.refresh(row)
        qid = int(row.id)
    finally:
        session.close()
    _schedule_ts_description_update()
    if play_now:
        await _continue_auto_play(
            None,
            repeat_finished=False,
            preferred_item_id=qid,
            report_initial_error=True,
            requested_by=requested_by,
        )
    else:
        await _auto_start_if_idle(requested_by=requested_by)
    return qid


async def _enqueue_kugou_song(
    *,
    song_id: str,
    title: str,
    artist: str = "",
    album: str = "",
    duration_ms: int | None = None,
    cover_url: str = "",
    play_now: bool = False,
    requested_by: str = "web",
) -> int:
    if not settings.kugou_enabled:
        raise HTTPException(status_code=400, detail="酷狗音乐音源未启用")
    clean_id = (song_id or "").strip()
    if not clean_id:
        raise HTTPException(status_code=400, detail="song_id 不能为空")
    session = new_session()
    try:
        row = QueueItem(
            track_id=f"kugou:{clean_id}",
            title=(title or clean_id)[:255],
            artist=(artist or "")[:255],
            album=(album or "")[:255],
            duration=duration_ms,
            cover_url=cover_url or "",
            source_url="",
        )
        session.add(row)
        session.commit()
        session.refresh(row)
        qid = int(row.id)
    finally:
        session.close()
    _schedule_ts_description_update()
    if play_now:
        await _continue_auto_play(
            None,
            repeat_finished=False,
            preferred_item_id=qid,
            report_initial_error=True,
            requested_by=requested_by,
        )
    else:
        await _auto_start_if_idle(requested_by=requested_by)
    return qid


async def _load_saved_queue_internal(
    *,
    queue_id: int | None = None,
    name: str | None = None,
    mode: str = "replace",
    auto_play: bool = True,
    requested_by: str = "web",
) -> dict[str, Any]:
    if not settings.saved_queues_enabled:
        raise HTTPException(status_code=403, detail="已存队列功能未启用")
    session = new_session()
    try:
        saved = find_saved_queue(session, queue_id=queue_id, name=name)
        if saved is None:
            raise HTTPException(status_code=404, detail="未找到指定的已存队列清单")
        saved_name = str(saved.name)
        saved_id = int(saved.id)
        items = extract_saved_queue_items(saved)
        if not items:
            raise HTTPException(status_code=400, detail="该已存队列清单为空")
        if mode == "replace":
            await _clear_queue_internal(session)
        inserted_ids: list[int] = []
        for entry in items:
            row = QueueItem(
                track_id=entry["track_id"],
                title=entry["title"][:255],
                artist=entry["artist"][:255],
                album=entry["album"][:255],
                duration=entry["duration"],
                cover_url=entry["cover_url"],
                source_url=entry["source_url"],
            )
            session.add(row)
            session.flush()
            inserted_ids.append(int(row.id))
        session.commit()
    finally:
        session.close()

    _schedule_ts_description_update()
    started = False
    if auto_play and inserted_ids:
        if mode == "replace":
            try:
                await _continue_auto_play(
                    None,
                    repeat_finished=False,
                    preferred_item_id=inserted_ids[0],
                    requested_by=requested_by,
                )
                started = True
            except Exception:
                started = False
        else:
            started = await _auto_start_if_idle(requested_by=requested_by)
    return {
        "ok": True,
        "id": saved_id,
        "name": saved_name,
        "mode": mode,
        "loaded_count": len(inserted_ids),
        "started": started,
    }


class SaveQueueRequest(BaseModel):
    name: str
    description: str = ""
    overwrite: bool = True


class LoadSavedQueueRequest(BaseModel):
    mode: str = "replace"  # "replace" | "append"
    auto_play: bool = True


@app.get("/saved-queues")
def api_list_saved_queues(include_items: bool = False, session: Session = Depends(get_session)) -> dict:
    if not settings.saved_queues_enabled:
        return {"enabled": False, "items": []}
    return {"enabled": True, "items": list_saved_queues(session, include_items=include_items)}


@app.post("/saved-queues")
def api_save_current_queue(req: SaveQueueRequest, session: Session = Depends(get_session)) -> dict:
    if not settings.saved_queues_enabled:
        raise HTTPException(status_code=403, detail="已存队列功能未启用，请在设置中开启")
    try:
        saved = save_current_queue(
            session,
            name=req.name,
            description=req.description,
            overwrite=req.overwrite,
        )
    except SavedQueueError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return {"ok": True, "saved_queue": saved}


@app.post("/saved-queues/{queue_id}/load")
async def api_load_saved_queue(queue_id: int, req: LoadSavedQueueRequest) -> dict:
    mode = "append" if str(req.mode or "").strip().lower() == "append" else "replace"
    return await _load_saved_queue_internal(
        queue_id=queue_id,
        mode=mode,
        auto_play=bool(req.auto_play),
        requested_by="web",
    )


@app.delete("/saved-queues/{queue_id}")
def api_delete_saved_queue(queue_id: int, session: Session = Depends(get_session)) -> dict:
    if not settings.saved_queues_enabled:
        raise HTTPException(status_code=403, detail="已存队列功能未启用")
    if not delete_saved_queue(session, queue_id=queue_id):
        raise HTTPException(status_code=404, detail="清单不存在")
    return {"ok": True}


@app.get("/upload/media")
def api_list_uploaded_media() -> dict:
    return {
        "enabled": bool(settings.upload_media_enabled),
        "max_mb": int(settings.upload_media_max_mb or 200),
        "items": upload_media.list_items() if settings.upload_media_enabled else [],
    }


@app.post("/upload/media")
async def api_upload_media(
    request: Request,
    filename: str = "",
    action: str = "queue",
    title: str = "",
) -> dict:
    if not settings.upload_media_enabled:
        raise HTTPException(status_code=403, detail="网页上传临时播歌功能未启用，请在设置中开启")
    raw_name = (filename or request.headers.get("x-file-name") or "").strip()
    if not raw_name:
        raise HTTPException(status_code=400, detail="缺少文件名参数 filename")

    max_mb = max(5, min(2048, int(settings.upload_media_max_mb or 200)))
    max_bytes = max_mb * BYTES_PER_MIB

    safe_name = safe_upload_filename(raw_name)
    ext = Path(safe_name).suffix.lower()
    if not is_supported_upload_extension(ext):
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件格式「{ext or '未知'}」，仅支持常见音频和视频格式",
        )

    raw_content_length = (request.headers.get("content-length") or "").strip()
    if raw_content_length:
        try:
            declared_size = int(raw_content_length)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="无效的 Content-Length 请求头") from exc
        if declared_size <= 0:
            raise HTTPException(status_code=400, detail="上传的文件为空")
        if declared_size > max_bytes:
            raise HTTPException(status_code=413, detail=f"文件超出大小限制（上限 {max_mb} MiB）")

    upload_media.root_dir.mkdir(parents=True, exist_ok=True)
    fd, tmp_str = tempfile.mkstemp(prefix="tsbot_up_", dir=str(upload_media.root_dir))
    tmp_path = Path(tmp_str)
    written = 0
    fp_lock = threading.Lock()
    fp = os.fdopen(fd, "wb")
    fp_closed = False

    def _write_chunk(data: bytes) -> None:
        with fp_lock:
            if not fp.closed:
                fp.write(data)

    def _close_fp() -> None:
        nonlocal fp_closed
        with fp_lock:
            if not fp_closed:
                fp_closed = True
                try:
                    fp.close()
                except OSError:
                    pass

    def _cleanup_tmp() -> None:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass

    try:
        try:
            async for chunk in request.stream():
                if not chunk:
                    continue
                written += len(chunk)
                if written > max_bytes:
                    raise UploadMediaError(f"文件超出大小限制（上限 {max_mb} MiB）", status_code=413)
                await asyncio.to_thread(_write_chunk, chunk)
        finally:
            close_fut = asyncio.ensure_future(asyncio.to_thread(_close_fp))
            try:
                await asyncio.shield(close_fut)
            except BaseException:
                close_fut.add_done_callback(lambda _f: _cleanup_tmp())
                raise

        save_task = asyncio.ensure_future(
            asyncio.to_thread(
                upload_media.save_file,
                filename=raw_name,
                temp_path=tmp_path,
                max_bytes=max_bytes,
                title=title,
                active_track_ids=_active_queue_track_ids(),
            )
        )
        try:
            record = await asyncio.shield(save_task)
        except BaseException:
            def _cleanup_orphaned_record(done_fut: asyncio.Future) -> None:
                if done_fut.cancelled():
                    return
                try:
                    orphan = done_fut.result()
                except BaseException:
                    return
                if isinstance(orphan, dict) and orphan.get("upload_id"):
                    try:
                        upload_media.delete_upload(str(orphan["upload_id"]))
                    except Exception:
                        pass

            save_task.add_done_callback(_cleanup_orphaned_record)
            raise
    except UploadMediaError as exc:
        _cleanup_tmp()
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except HTTPException:
        _cleanup_tmp()
        raise
    except Exception as exc:
        _cleanup_tmp()
        raise HTTPException(status_code=500, detail=f"上传处理失败: {exc}") from exc
    except BaseException:
        _cleanup_tmp()
        raise

    norm_action = (action or "queue").strip().lower()
    if norm_action not in {"play", "next", "queue"}:
        norm_action = "queue"

    queued = False
    session = new_session()
    try:
        row = QueueItem(
            track_id=record["track_id"],
            title=record["title"][:255],
            artist=record["artist"][:255],
            album=record["album"][:255],
            duration=record.get("duration_ms"),
            cover_url="",
            source_url="",
        )
        session.add(row)
        session.commit()
        queued = True
        session.refresh(row)
        qid = int(row.id)
        if norm_action == "next":
            async with _playback_lock:
                cur_id = _current_queue_item_id
            move_item_next(session, qid, current_item_id=cur_id)
    except BaseException:
        if not queued and isinstance(record, dict) and record.get("upload_id"):
            try:
                upload_media.delete_upload(str(record["upload_id"]))
            except Exception:
                pass
        raise
    finally:
        session.close()

    _schedule_ts_description_update()
    if norm_action == "play":
        await _continue_auto_play(
            None,
            repeat_finished=False,
            preferred_item_id=qid,
            report_initial_error=True,
            requested_by="web_upload",
        )
    else:
        await _auto_start_if_idle(requested_by="web_upload")

    return {
        "ok": True,
        "id": qid,
        "action": norm_action,
        "upload": {
            "upload_id": record["upload_id"],
            "track_id": record["track_id"],
            "title": record["title"],
            "size": record["size"],
            "duration_ms": record.get("duration_ms"),
            "extracted_from_video": bool(record.get("extracted_from_video")),
        },
    }


@app.delete("/upload/media/{upload_id}")
def api_delete_uploaded_media(upload_id: str) -> dict:
    if not settings.upload_media_enabled:
        raise HTTPException(status_code=403, detail="网页上传临时播歌功能未启用")
    try:
        deleted = upload_media.delete_upload(upload_id, active_track_ids=_active_queue_track_ids())
    except UploadMediaError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    if not deleted:
        raise HTTPException(status_code=404, detail="上传文件不存在")
    return {"ok": True}


class ShareResolveRequest(BaseModel):
    text: str
    enqueue: bool = False
    play_now: bool = False


@app.post("/resolve/share")
async def api_resolve_share(req: ShareResolveRequest) -> dict:
    resolved = await resolve_share_text(req.text)
    if resolved is None:
        return {"matched": False}
    if resolved.kind == "song" and resolved.platform is None and not resolved.item_id.isdigit():
        return {"matched": False}
    _share_platform_gates = {
        None: (settings.netease_enabled, "网易云音乐"),
        "netease": (settings.netease_enabled, "网易云音乐"),
        "qqmusic": (settings.qqmusic_enabled, "QQ 音乐"),
        "bilibili": (settings.bilibili_enabled, "B站"),
        "kugou": (settings.kugou_enabled, "酷狗音乐"),
        "youtube": (settings.ytdlp_enabled, "yt-dlp"),
        "spotify": (settings.spotify_bridge_enabled, "Spotify 链接桥接"),
    }
    if resolved.platform in _share_platform_gates:
        _plat_enabled, _plat_name = _share_platform_gates[resolved.platform]
        if not _plat_enabled:
            if req.enqueue:
                raise HTTPException(status_code=403, detail=f"{_plat_name}功能未启用（可在 Web 设置中开启）")
            return {"matched": False}
    payload: dict[str, Any] = {
        "matched": True,
        "kind": resolved.kind,
        "platform": resolved.platform,
        "id": resolved.item_id,
        "resolved_url": resolved.resolved_url,
        "page": resolved.page,
    }
    if not req.enqueue:
        return payload

    if resolved.kind == "song":
        if resolved.platform in (None, "netease") and resolved.item_id.isdigit():
            session = new_session()
            try:
                cookie = _get_admin_cookie(session)
            finally:
                session.close()
            detail = await netease.song_detail(song_id=resolved.item_id, cookie=cookie)
            meta = _extract_song_meta_from_detail(detail, resolved.item_id)
            title, artist = meta if meta else (resolved.item_id, "")
            qid, _ = await _enqueue_netease_song(
                song_id=resolved.item_id,
                title=title,
                artist=artist,
                play_now=bool(req.play_now),
                requested_by="web_share",
            )
            payload.update({"enqueued": True, "queue_id": qid, "title": title, "artist": artist})
        elif resolved.platform == "qqmusic":
            qid, _ = await _enqueue_qqmusic_song(
                song_mid=resolved.item_id,
                title=resolved.item_id,
                artist="",
                play_now=bool(req.play_now),
                requested_by="web_share",
            )
            payload.update({"enqueued": True, "queue_id": qid})
        elif resolved.platform == "bilibili":
            vid = f"{resolved.item_id}?p={resolved.page}" if resolved.page and resolved.page > 1 else resolved.item_id
            qid, _ = await _enqueue_bilibili_song(
                video_id=vid,
                title=vid,
                artist="",
                play_now=bool(req.play_now),
                requested_by="web_share",
            )
            payload.update({"enqueued": True, "queue_id": qid})
        elif resolved.platform == "kugou":
            qid = await _enqueue_kugou_song(
                song_id=resolved.item_id,
                title=resolved.item_id,
                play_now=bool(req.play_now),
                requested_by="web_share",
            )
            payload.update({"enqueued": True, "queue_id": qid})
        elif resolved.platform == "spotify":
            sp_res = await _enqueue_spotify_ref(
                SpotifyRef(kind="track", item_id=resolved.item_id),
                play_now=bool(req.play_now),
                requested_by="web_share",
            )
            payload.update({
                "enqueued": True,
                "queue_id": sp_res["queue_id"],
                "title": sp_res["first_title"],
                "artist": sp_res["first_artist"],
                "matched_provider": sp_res["matched_provider"],
            })
        elif resolved.platform == "youtube":
            target_url = resolved.resolved_url or f"https://www.youtube.com/watch?v={resolved.item_id}"
            try:
                resolved_yt = await asyncio.to_thread(
                    resolve_ytdlp_url,
                    target_url,
                    allow_playlist=False,
                    max_playlist_items=1,
                    max_duration_minutes=_int_setting(settings.ytdlp_max_duration_minutes, 180),
                    allow_private=bool(settings.direct_url_allow_private),
                    cookies_file=_active_ytdlp_cookies_file(),
                    proxy=str(settings.ytdlp_proxy or ""),
                )
            except UniversalSourceError as exc:
                raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
            ids = await asyncio.to_thread(_insert_universal_queue_rows, resolved_yt["items"])
            if ids and req.play_now:
                await _continue_auto_play(
                    None,
                    repeat_finished=False,
                    preferred_item_id=ids[0],
                    report_initial_error=True,
                    requested_by="web_share",
                )
            elif ids:
                await _auto_start_if_idle(requested_by="web_share")
            first_item = resolved_yt["items"][0] if resolved_yt["items"] else {}
            payload.update({
                "enqueued": bool(ids),
                "queue_id": ids[0] if ids else None,
                "title": first_item.get("title", ""),
                "artist": first_item.get("artist", ""),
            })
    elif resolved.kind == "playlist":
        if resolved.platform == "netease":
            cookie = _get_admin_cookie_or_none()
            detail = await netease.playlist_detail(playlist_id=resolved.item_id, cookie=cookie)
            pl_name, tracks = await _load_netease_playlist_tracks(detail, cookie=cookie)
            added = 0
            for tr in tracks:
                norm = _normalize_netease_song(tr)
                if not norm:
                    continue
                try:
                    await _enqueue_netease_song(
                        song_id=str(norm["song_id"]),
                        title=str(norm["title"]),
                        artist=str(norm["artist"]),
                        play_now=bool(req.play_now and added == 0),
                        requested_by="web_share",
                        album=str(norm.get("album") or ""),
                        duration_ms=norm.get("duration_ms"),
                        artwork_url=str(norm.get("artwork_url") or ""),
                    )
                    added += 1
                except Exception:
                    continue
            payload.update({"enqueued": True, "added": added, "title": pl_name})
        elif resolved.platform == "qqmusic":
            res = await _enqueue_qq_playlist_by_id(resolved.item_id, requested_by="web_share", play_first=bool(req.play_now))
            payload.update(enqueued=True, **res)
        elif resolved.platform == "spotify":
            sp_kind, sp_id = resolved.item_id.split(":", 1) if ":" in resolved.item_id else ("playlist", resolved.item_id)
            sp_res = await _enqueue_spotify_ref(
                SpotifyRef(kind=sp_kind, item_id=sp_id),
                play_now=bool(req.play_now),
                requested_by="web_share",
            )
            payload.update({
                "enqueued": True,
                "added": sp_res["added"],
                "failed": sp_res["failed"],
                "title": sp_res["title"],
                "matched_provider": sp_res["matched_provider"],
            })
        elif resolved.platform == "youtube":
            try:
                resolved_yt = await asyncio.to_thread(
                    resolve_ytdlp_url,
                    resolved.resolved_url,
                    allow_playlist=True,
                    max_playlist_items=int(settings.ytdlp_max_playlist_items or 50),
                    max_duration_minutes=_int_setting(settings.ytdlp_max_duration_minutes, 180),
                    allow_private=bool(settings.direct_url_allow_private),
                    cookies_file=_active_ytdlp_cookies_file(),
                    proxy=str(settings.ytdlp_proxy or ""),
                )
            except UniversalSourceError as exc:
                raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
            ids = await asyncio.to_thread(_insert_universal_queue_rows, resolved_yt["items"])
            if ids and req.play_now:
                await _continue_auto_play(None, repeat_finished=False, preferred_item_id=ids[0], requested_by="web_share")
            elif ids:
                await _auto_start_if_idle(requested_by="web_share")
            payload.update({"enqueued": True, "added": len(ids)})
    return payload


class JellyfinTestRequest(BaseModel):
    server_url: str = ""
    auth_mode: str = ""
    api_key: str = ""
    user_id: str = ""
    username: str = ""
    password: str = ""
    quality: str = ""


class AddJellyfinQueueRequest(BaseModel):
    item_id: str
    title: str = ""
    artist: str = ""
    album: str = ""
    duration_ms: int | None = None
    cover_url: str = ""
    play_now: bool = False


class AddJellyfinCollectionRequest(BaseModel):
    kind: str  # "album" | "playlist" | "fm"
    collection_id: str = ""
    play_first: bool = False


@app.get("/jellyfin/status")
def api_jellyfin_status() -> dict:
    return {
        "enabled": bool(jellyfin.enabled),
        "configured": bool(settings.jellyfin_url),
        "quality": str(settings.jellyfin_quality or "direct"),
    }


@app.post("/admin/jellyfin/test")
async def api_admin_jellyfin_test(req: JellyfinTestRequest, request: Request) -> dict:
    _require_admin_token(request)
    saved_url = str(settings.jellyfin_url or "").strip().rstrip("/")
    req_url = (req.server_url or "").strip().rstrip("/")
    target_url = req_url or saved_url
    parsed_target = urlparse(target_url)
    if (
        not target_url
        or parsed_target.scheme.lower() not in {"http", "https"}
        or not parsed_target.netloc
    ):
        raise HTTPException(status_code=400, detail="Jellyfin 服务器地址必须以 http:// 或 https:// 开头")

    auth_mode = ((req.auth_mode or "").strip() or str(settings.jellyfin_auth_mode or "apikey")).strip().lower()
    if auth_mode not in {"apikey", "userpass"}:
        raise HTTPException(status_code=400, detail="不支持的 Jellyfin 认证方式，仅支持 apikey 或 userpass")

    same_server = bool(saved_url) and target_url.lower() == saved_url.lower()
    req_api_key = (req.api_key or "").strip()
    req_password = (req.password or "").strip()
    if not same_server:
        if auth_mode == "apikey" and not req_api_key:
            raise HTTPException(
                status_code=400,
                detail="测试新的 Jellyfin 服务器地址时，请重新填写 API Key（不会向其他地址发送已保存的密钥）",
            )
        if auth_mode == "userpass" and not req_password:
            raise HTTPException(
                status_code=400,
                detail="测试新的 Jellyfin 服务器地址时，请重新填写密码（不会向其他地址发送已保存的密码）",
            )
        api_key = req_api_key
        password = req_password
        user_id = (req.user_id or "").strip()
        username = (req.username or "").strip()
    else:
        api_key = req_api_key or str(settings.jellyfin_api_key or "")
        password = req_password or str(settings.jellyfin_password or "")
        user_id = (req.user_id or "").strip() or str(settings.jellyfin_user_id or "")
        username = (req.username or "").strip() or str(settings.jellyfin_username or "")

    quality = ((req.quality or "").strip() or str(settings.jellyfin_quality or "direct")).strip().lower()
    candidate = JellyfinConfig(
        enabled=True,
        server_url=target_url,
        auth_mode=auth_mode,
        api_key=api_key,
        user_id=user_id,
        username=username,
        password=password,
        quality=quality,
    )
    return await jellyfin.test_connection(candidate)


@app.get("/jellyfin/search")
async def api_jellyfin_search(keywords: str, limit: int = 20, offset: int = 0) -> dict:
    if not jellyfin.enabled:
        raise HTTPException(status_code=400, detail="Jellyfin 音乐库未启用")
    try:
        return await jellyfin.search(keywords, limit=max(1, min(50, limit)), offset=max(0, offset))
    except JellyfinError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=describe_jellyfin_error(exc)) from exc


@app.get("/jellyfin/library")
async def api_jellyfin_library(limit: int = 12) -> dict:
    if not jellyfin.enabled:
        raise HTTPException(status_code=400, detail="Jellyfin 音乐库未启用")
    try:
        return await jellyfin.get_library_overview(limit=max(1, min(30, limit)))
    except JellyfinError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=describe_jellyfin_error(exc)) from exc


@app.get("/jellyfin/album/{album_id}")
async def api_jellyfin_album(album_id: str) -> dict:
    if not jellyfin.enabled:
        raise HTTPException(status_code=400, detail="Jellyfin 音乐库未启用")
    try:
        return {"songs": await jellyfin.get_album_songs(album_id)}
    except JellyfinError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=describe_jellyfin_error(exc)) from exc


@app.get("/jellyfin/playlist/{playlist_id}")
async def api_jellyfin_playlist(playlist_id: str) -> dict:
    if not jellyfin.enabled:
        raise HTTPException(status_code=400, detail="Jellyfin 音乐库未启用")
    try:
        return {"songs": await jellyfin.get_playlist_songs(playlist_id)}
    except JellyfinError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=describe_jellyfin_error(exc)) from exc


@app.get("/jellyfin/fm")
async def api_jellyfin_fm(limit: int = 30) -> dict:
    if not jellyfin.enabled:
        raise HTTPException(status_code=400, detail="Jellyfin 音乐库未启用")
    try:
        return {"songs": await jellyfin.get_personal_fm(limit=max(1, min(50, limit)))}
    except JellyfinError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=describe_jellyfin_error(exc)) from exc


@app.get("/jellyfin/image/{item_id}")
async def api_jellyfin_image(item_id: str, tag: str = "") -> Response:
    if not jellyfin.enabled:
        raise HTTPException(status_code=404, detail="Jellyfin 未启用")
    try:
        data, content_type = await jellyfin.fetch_image(item_id, tag=tag)
    except JellyfinError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        status = 404 if exc.response.status_code == 404 else 502
        raise HTTPException(status_code=status, detail=describe_jellyfin_error(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=describe_jellyfin_error(exc)) from exc
    media_type = (content_type or "").split(";", 1)[0].strip().lower()
    if media_type not in ALLOWED_IMAGE_CONTENT_TYPES:
        raise HTTPException(status_code=502, detail=f"Jellyfin 返回了不受支持的图片类型: {media_type or 'unknown'}")
    if len(data) > MAX_IMAGE_PROXY_BYTES:
        raise HTTPException(status_code=502, detail="Jellyfin 图片体积超出上限")
    return Response(
        content=data,
        media_type=media_type,
        headers={
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, max-age=3600",
        },
    )


@app.get("/jellyfin/song/{item_id}/lyric")
async def api_jellyfin_lyric(item_id: str) -> dict:
    if not jellyfin.enabled:
        return {"lrc": ""}
    try:
        return {"lrc": await jellyfin.get_lyrics_lrc(item_id)}
    except JellyfinError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except Exception:
        return {"lrc": ""}


@app.post("/queue/jellyfin")
async def api_add_queue_jellyfin(req: AddJellyfinQueueRequest) -> dict:
    qid = await _enqueue_jellyfin_song(
        item_id=req.item_id,
        title=req.title,
        artist=req.artist,
        album=req.album,
        duration_ms=req.duration_ms,
        cover_url=req.cover_url,
        play_now=req.play_now,
        requested_by="web",
    )
    return {"ok": True, "id": qid}


@app.post("/queue/jellyfin/collection")
async def api_add_queue_jellyfin_collection(req: AddJellyfinCollectionRequest) -> dict:
    if not jellyfin.enabled:
        raise HTTPException(status_code=400, detail="Jellyfin 音乐库未启用")
    kind = (req.kind or "").strip().lower()
    try:
        if kind == "album":
            songs = await jellyfin.get_album_songs(req.collection_id)
        elif kind == "playlist":
            songs = await jellyfin.get_playlist_songs(req.collection_id)
        elif kind == "fm":
            songs = await jellyfin.get_personal_fm(limit=30)
        else:
            raise HTTPException(status_code=400, detail="不支持的集合类型")
    except HTTPException:
        raise
    except JellyfinError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=describe_jellyfin_error(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=describe_jellyfin_error(exc)) from exc
    added = 0
    for song in songs:
        await _enqueue_jellyfin_song(
            item_id=song["id"],
            title=song["name"],
            artist=song["artist"],
            album=song["album"],
            duration_ms=song.get("duration_ms"),
            cover_url=song.get("cover_url") or "",
            play_now=bool(req.play_first and added == 0),
            requested_by="web",
        )
        added += 1
    return {"ok": True, "added": added}


class AddKugouQueueRequest(BaseModel):
    song_id: str
    title: str = ""
    artist: str = ""
    album: str = ""
    duration_ms: int | None = None
    cover_url: str = ""
    play_now: bool = False


class KugouQRCheckRequest(BaseModel):
    key: str


@app.get("/kugou/status")
def api_kugou_status() -> dict:
    return {
        "enabled": bool(settings.kugou_enabled),
        "quality": kugou.get_quality(),
        **kugou.get_auth_status(),
    }


@app.get("/kugou/search")
async def api_kugou_search(keywords: str, limit: int = 20, page: int = 1) -> dict:
    if not settings.kugou_enabled:
        raise HTTPException(status_code=400, detail="酷狗音乐音源未启用")
    try:
        return await kugou.search(keywords, limit=max(1, min(50, limit)), page=max(1, page))
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"酷狗搜索失败: {exc}") from exc


@app.get("/kugou/playlists")
async def api_kugou_playlists() -> dict:
    if not settings.kugou_enabled:
        raise HTTPException(status_code=400, detail="酷狗音乐音源未启用")
    return {"playlists": await kugou.get_recommend_playlists()}


@app.get("/kugou/playlist/{playlist_id}")
async def api_kugou_playlist_songs(playlist_id: str) -> dict:
    if not settings.kugou_enabled:
        raise HTTPException(status_code=400, detail="酷狗音乐音源未启用")
    try:
        return {"songs": await kugou.get_playlist_songs(playlist_id)}
    except KugouError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"获取酷狗歌单失败: {exc}") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"获取酷狗歌单失败: {exc}") from exc


@app.get("/kugou/fm")
async def api_kugou_fm() -> dict:
    if not settings.kugou_enabled:
        raise HTTPException(status_code=400, detail="酷狗音乐音源未启用")
    return {"songs": await kugou.get_personal_fm()}


@app.get("/kugou/song/{song_id:path}/lyric")
async def api_kugou_lyric(song_id: str) -> dict:
    if not settings.kugou_enabled:
        return {"lrc": ""}
    return {"lrc": await kugou.get_lyrics_lrc(song_id)}


@app.post("/queue/kugou")
async def api_add_queue_kugou(req: AddKugouQueueRequest) -> dict:
    qid = await _enqueue_kugou_song(
        song_id=req.song_id,
        title=req.title,
        artist=req.artist,
        album=req.album,
        duration_ms=req.duration_ms,
        cover_url=req.cover_url,
        play_now=req.play_now,
        requested_by="web",
    )
    return {"ok": True, "id": qid}


@app.get("/admin/kugou/status")
def api_admin_kugou_status(request: Request, session: Session = Depends(get_session)) -> dict:
    _require_admin_token(request)
    row = session.get(Secret, "kugou_cookie")
    return {"admin_cookie_set": bool(row and row.value), **kugou.get_auth_status()}


@app.get("/admin/kugou/qr/key")
async def api_admin_kugou_qr_key(request: Request) -> dict:
    _require_admin_token(request)
    try:
        return await kugou.get_qr_code()
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"获取酷狗登录二维码失败: {exc}") from exc


@app.post("/admin/kugou/qr/check")
async def api_admin_kugou_qr_check(
    req: KugouQRCheckRequest,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    _require_admin_token(request)
    clean_key = (req.key or "").strip()
    if not clean_key:
        raise HTTPException(status_code=400, detail="key is empty")
    res = await kugou.check_qr_status(clean_key)
    if res.get("status") == "confirmed":
        c = kugou.get_cookie()
        if c:
            _set_secret(session, "kugou_cookie", c)
    return res


@app.post("/admin/kugou/cookie")
def api_admin_kugou_set_cookie(
    req: AdminCookieSetRequest,
    request: Request,
    session: Session = Depends(get_session),
) -> dict:
    _require_admin_token(request)
    c = (req.cookie or "").strip()
    if c.lower().startswith("cookie:"):
        c = c.split(":", 1)[1].strip()
    c = c.replace("\r", "").replace("\n", "")
    if not c:
        raise HTTPException(status_code=400, detail="cookie is empty")
    kugou.set_cookie(c)
    _set_secret(session, "kugou_cookie", kugou.get_cookie())
    return {"ok": True, "admin_cookie_set": True, **kugou.get_auth_status()}


@app.delete("/admin/kugou/cookie")
def api_admin_kugou_clear_cookie(request: Request, session: Session = Depends(get_session)) -> dict:
    _require_admin_token(request)
    kugou.set_cookie("")
    _delete_secret(session, "kugou_cookie")
    return {"ok": True, "admin_cookie_set": False, **kugou.get_auth_status()}

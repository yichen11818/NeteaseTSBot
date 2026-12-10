"""Jellyfin music library provider for TSBot.

Design inspired by ZHANGTIANYAO1/teamspeak-music-bot (MIT), adapted for TSBot's
FastAPI + httpx architecture with proxied artwork support so API keys never leak
into browser image URLs.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
import random
import re
from typing import Any
from urllib.parse import parse_qs, quote, urlencode, urlparse
import uuid

import httpx

from .logger import logger

TICKS_PER_SECOND = 10_000_000
CLIENT_NAME = "TSBot"
CLIENT_VERSION = "1.4.0"

JELLYFIN_QUALITY_LEVELS: dict[str, int] = {
    "direct": 0,
    "320": 320,
    "192": 192,
    "128": 128,
}

_JELLYFIN_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_JELLYFIN_TAG_RE = re.compile(r"^[A-Za-z0-9._-]{0,128}$")
ALLOWED_IMAGE_CONTENT_TYPES: frozenset[str] = frozenset({
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/gif",
    "image/avif",
})
MAX_IMAGE_PROXY_BYTES = 10 * 1024 * 1024  # 10 MiB


class JellyfinError(RuntimeError):
    def __init__(self, message: str, *, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


def validate_jellyfin_id(value: str, *, label: str = "item_id") -> str:
    clean = str(value or "").strip()
    if not _JELLYFIN_ID_RE.fullmatch(clean):
        raise JellyfinError(f"无效的 Jellyfin {label}", status_code=400)
    return clean


def validate_jellyfin_tag(value: str) -> str:
    clean = str(value or "").strip()
    if not _JELLYFIN_TAG_RE.fullmatch(clean):
        raise JellyfinError("无效的 Jellyfin 图片 tag", status_code=400)
    return clean


def has_api_key_param(url: str) -> bool:
    raw = str(url or "").strip()
    if not raw:
        return False
    lowered = raw.lower()
    if "api_key=" in lowered or "x-emby-token=" in lowered:
        return True
    parsed = urlparse(raw)
    qs = parse_qs(parsed.query, keep_blank_values=True)
    return any(k.lower() in {"api_key", "x-emby-token"} for k in qs)


@dataclass
class JellyfinConfig:
    enabled: bool = False
    server_url: str = ""
    auth_mode: str = "apikey"  # "apikey" | "userpass"
    api_key: str = ""
    user_id: str = ""
    username: str = ""
    password: str = ""
    quality: str = "direct"

    def normalized_url(self) -> str:
        return (self.server_url or "").strip().rstrip("/")


def ticks_to_seconds(ticks: Any) -> float:
    if isinstance(ticks, bool) or not isinstance(ticks, (int, float)):
        return 0.0
    return max(0.0, float(ticks) / TICKS_PER_SECOND)


def ticks_to_ms(ticks: Any) -> int | None:
    sec = ticks_to_seconds(ticks)
    return int(round(sec * 1000)) if sec > 0 else None


def build_proxy_cover_url(item: dict[str, Any]) -> str:
    item_id = str(item.get("Id") or "").strip()
    tags = item.get("ImageTags") if isinstance(item.get("ImageTags"), dict) else {}
    primary = str(tags.get("Primary") or "").strip()
    if item_id and primary and _JELLYFIN_ID_RE.fullmatch(item_id) and _JELLYFIN_TAG_RE.fullmatch(primary):
        return f"/api/jellyfin/image/{quote(item_id, safe='')}?tag={quote(primary, safe='')}"
    album_id = str(item.get("AlbumId") or "").strip()
    album_tag = str(item.get("AlbumPrimaryImageTag") or "").strip()
    if album_id and album_tag and _JELLYFIN_ID_RE.fullmatch(album_id) and _JELLYFIN_TAG_RE.fullmatch(album_tag):
        return f"/api/jellyfin/image/{quote(album_id, safe='')}?tag={quote(album_tag, safe='')}"
    return ""


def build_stream_url(base_url: str, token: str, item_id: str) -> str:
    clean_id = validate_jellyfin_id(item_id, label="item_id")
    qs = urlencode({"static": "true", "api_key": token})
    return f"{base_url}/Audio/{quote(clean_id, safe='')}/stream?{qs}"


def build_universal_url(
    base_url: str,
    *,
    token: str,
    user_id: str,
    device_id: str,
    item_id: str,
    kbps: int,
) -> str:
    clean_id = validate_jellyfin_id(item_id, label="item_id")
    qs = urlencode({
        "userId": user_id,
        "deviceId": device_id,
        "api_key": token,
        "maxStreamingBitrate": str(kbps * 1000),
        "container": "mp3,aac,m4a|aac,flac,webma,webm,wav,ogg",
        "transcodingContainer": "mp3",
        "transcodingProtocol": "http",
    })
    return f"{base_url}/Audio/{quote(clean_id, safe='')}/universal?{qs}"


def map_jellyfin_song(item: dict[str, Any]) -> dict[str, Any]:
    artists_raw = item.get("Artists") if isinstance(item.get("Artists"), list) else []
    artists = [str(a).strip() for a in artists_raw if str(a).strip()]
    if not artists and item.get("AlbumArtist"):
        artists = [str(item.get("AlbumArtist")).strip()]
    return {
        "id": str(item.get("Id") or ""),
        "name": str(item.get("Name") or ""),
        "artist": " / ".join(artists),
        "album": str(item.get("Album") or ""),
        "duration_ms": ticks_to_ms(item.get("RunTimeTicks")),
        "cover_url": build_proxy_cover_url(item),
        "source": "jellyfin",
    }


def map_jellyfin_album(item: dict[str, Any]) -> dict[str, Any]:
    artists_raw = item.get("Artists") if isinstance(item.get("Artists"), list) else []
    artist = str(item.get("AlbumArtist") or "").strip() or " / ".join(str(a).strip() for a in artists_raw if str(a).strip())
    return {
        "id": str(item.get("Id") or ""),
        "name": str(item.get("Name") or ""),
        "artist": artist,
        "cover_url": build_proxy_cover_url(item),
        "song_count": int(item.get("ChildCount") or item.get("SongCount") or 0),
        "source": "jellyfin",
    }


def map_jellyfin_playlist(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(item.get("Id") or ""),
        "name": str(item.get("Name") or ""),
        "description": str(item.get("Overview") or ""),
        "cover_url": build_proxy_cover_url(item),
        "song_count": int(item.get("ChildCount") or item.get("SongCount") or 0),
        "source": "jellyfin",
    }


def map_jellyfin_lyrics_to_lrc(payload: Any) -> str:
    if not isinstance(payload, dict):
        return ""
    raw_lines = payload.get("Lyrics")
    if not isinstance(raw_lines, list):
        return ""
    entries: list[tuple[float, str]] = []
    for entry in raw_lines:
        if not isinstance(entry, dict):
            continue
        text = str(entry.get("Text") or "").strip()
        if not text:
            continue
        entries.append((ticks_to_seconds(entry.get("Start")), text))
    entries.sort(key=lambda item: item[0])
    lrc_lines: list[str] = []
    for sec, text in entries:
        total_cs = int(round(sec * 100))
        mm = total_cs // 6000
        ss = (total_cs % 6000) // 100
        cs = total_cs % 100
        lrc_lines.append(f"[{mm:02d}:{ss:02d}.{cs:02d}]{text}")
    return "\n".join(lrc_lines)


def describe_jellyfin_error(exc: Exception) -> str:
    if isinstance(exc, JellyfinError):
        return str(exc)
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        if code == 401:
            return "认证失败：用户名/密码或 API Key 不正确 (401)"
        if code == 403:
            return "该账号没有访问权限 (403)"
        if code == 404:
            return "接口不存在，请确认地址指向 Jellyfin 根路径 (404)"
        return f"Jellyfin 返回 HTTP {code}"
    if isinstance(exc, httpx.TimeoutException):
        return "连接 Jellyfin 超时"
    if isinstance(exc, httpx.ConnectError):
        return "无法连接到 Jellyfin 服务器"
    return str(exc)


class JellyfinClient:
    def __init__(self) -> None:
        self._cfg = JellyfinConfig()
        self._token = ""
        self._user_id = ""
        self._device_id = str(uuid.uuid4())
        self._auth_lock = asyncio.Lock()
        self._login_lock = self._auth_lock
        self._report_lock = asyncio.Lock()
        self._current_session: dict[str, Any] | None = None

    def configure(self, cfg: JellyfinConfig) -> None:
        prev = self._cfg
        self._cfg = JellyfinConfig(
            enabled=bool(cfg.enabled),
            server_url=cfg.normalized_url(),
            auth_mode=(cfg.auth_mode or "apikey").strip().lower(),
            api_key=(cfg.api_key or "").strip(),
            user_id=(cfg.user_id or "").strip(),
            username=(cfg.username or "").strip(),
            password=(cfg.password or "").strip(),
            quality=(cfg.quality if cfg.quality in JELLYFIN_QUALITY_LEVELS else "direct"),
        )
        creds_changed = (
            prev.server_url != self._cfg.server_url
            or prev.auth_mode != self._cfg.auth_mode
            or prev.api_key != self._cfg.api_key
            or prev.user_id != self._cfg.user_id
            or prev.username != self._cfg.username
            or prev.password != self._cfg.password
        )
        if creds_changed:
            self._token = ""
            self._user_id = ""

    @property
    def enabled(self) -> bool:
        return bool(self._cfg.enabled and self._cfg.server_url)

    def _auth_header(self) -> str:
        return (
            f'MediaBrowser Client="{CLIENT_NAME}", Device="{CLIENT_NAME}", '
            f'DeviceId="{self._device_id}", Version="{CLIENT_VERSION}"'
        )

    async def _authenticate_userpass_locked(self) -> None:
        if not self._cfg.username:
            raise ValueError("Jellyfin 用户名密码模式需要配置用户名")
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.post(
                f"{self._cfg.server_url}/Users/AuthenticateByName",
                json={"Username": self._cfg.username, "Pw": self._cfg.password},
                headers={"Authorization": self._auth_header()},
            )
            res.raise_for_status()
            body = res.json()
        token = str(body.get("AccessToken") or "").strip()
        user_id = str((body.get("User") or {}).get("Id") or "").strip()
        if not token or not user_id:
            raise ValueError("Jellyfin 登录响应缺少 AccessToken 或 User.Id")
        self._token = token
        self._user_id = user_id

    async def _ensure_auth(self) -> None:
        if not self._cfg.server_url:
            raise ValueError("Jellyfin 未配置服务器地址")
        if self._cfg.auth_mode == "apikey":
            if not self._cfg.api_key or not self._cfg.user_id:
                raise ValueError("Jellyfin API Key 模式需要配置 API Key 和 User ID")
            self._token = self._cfg.api_key
            self._user_id = self._cfg.user_id
            return
        if self._token and self._user_id:
            return
        async with self._auth_lock:
            if self._token and self._user_id:
                return
            await self._authenticate_userpass_locked()

    async def _refresh_token_after_401(self, used_token: str) -> None:
        async with self._auth_lock:
            if self._token == used_token:
                self._token = ""
                self._user_id = ""
                await self._authenticate_userpass_locked()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        retried: bool = False,
    ) -> Any:
        await self._ensure_auth()
        used_token = self._token
        req_params = dict(params or {})
        if "userId" in req_params and not req_params["userId"]:
            req_params["userId"] = self._user_id
        url = f"{self._cfg.server_url}{path}"
        headers = {"X-Emby-Token": used_token}
        async with httpx.AsyncClient(timeout=12.0) as client:
            res = await client.request(method, url, params=req_params, json=json_body, headers=headers)
            if res.status_code == 401 and self._cfg.auth_mode == "userpass" and not retried:
                await self._refresh_token_after_401(used_token)
                return await self._request(method, path, params=params, json_body=json_body, retried=True)
            res.raise_for_status()
            if not res.content:
                return None
            return res.json()

    async def fetch_image(
        self,
        item_id: str,
        *,
        tag: str = "",
        max_width: int = 512,
        retried: bool = False,
    ) -> tuple[bytes, str]:
        clean_id = validate_jellyfin_id(item_id, label="item_id")
        clean_tag = validate_jellyfin_tag(tag)
        await self._ensure_auth()
        used_token = self._token
        params: dict[str, Any] = {"maxWidth": max_width}
        if clean_tag:
            params["tag"] = clean_tag
        url = f"{self._cfg.server_url}/Items/{quote(clean_id, safe='')}/Images/Primary"
        async with httpx.AsyncClient(timeout=10.0) as client:
            async with client.stream(
                "GET",
                url,
                params=params,
                headers={"X-Emby-Token": used_token},
            ) as res:
                if res.status_code == 401 and self._cfg.auth_mode == "userpass" and not retried:
                    await self._refresh_token_after_401(used_token)
                    return await self.fetch_image(clean_id, tag=clean_tag, max_width=max_width, retried=True)
                res.raise_for_status()
                raw_ct = (res.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
                if raw_ct not in ALLOWED_IMAGE_CONTENT_TYPES:
                    raise JellyfinError(
                        f"Jellyfin 返回了不受支持的图片类型: {raw_ct or 'unknown'}",
                        status_code=502,
                    )
                cl_raw = res.headers.get("content-length")
                if cl_raw:
                    try:
                        if int(cl_raw) > MAX_IMAGE_PROXY_BYTES:
                            raise JellyfinError("Jellyfin 图片体积超出上限", status_code=502)
                    except ValueError:
                        pass
                chunks: list[bytes] = []
                total = 0
                async for chunk in res.aiter_bytes():
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > MAX_IMAGE_PROXY_BYTES:
                        raise JellyfinError("Jellyfin 图片体积超出上限", status_code=502)
                    chunks.append(chunk)
                return b"".join(chunks), raw_ct

    async def test_connection(self, candidate: JellyfinConfig | None = None) -> dict[str, Any]:
        probe = JellyfinClient() if candidate is not None else self
        if candidate is not None:
            probe.configure(candidate)
        try:
            info = await probe._request("GET", "/System/Info")
            return {
                "ok": True,
                "server_name": str((info or {}).get("ServerName") or ""),
                "version": str((info or {}).get("Version") or ""),
            }
        except Exception as exc:
            return {"ok": False, "error": describe_jellyfin_error(exc)}

    async def search(self, query: str, *, limit: int = 20, offset: int = 0) -> dict[str, Any]:
        q = (query or "").strip()
        if not q:
            return {"songs": [], "albums": [], "playlists": []}
        common = {
            "searchTerm": q,
            "Recursive": "true",
            "Limit": limit,
            "StartIndex": offset,
            "userId": "",
        }
        song_res, album_res, playlist_res = await asyncio.gather(
            self._request("GET", "/Items", params={**common, "IncludeItemTypes": "Audio"}),
            self._request("GET", "/Items", params={**common, "IncludeItemTypes": "MusicAlbum", "Fields": "ChildCount"}),
            self._request("GET", "/Items", params={**common, "IncludeItemTypes": "Playlist", "Fields": "ChildCount,Overview"}),
        )
        return {
            "songs": [map_jellyfin_song(i) for i in ((song_res or {}).get("Items") or []) if isinstance(i, dict)],
            "albums": [map_jellyfin_album(i) for i in ((album_res or {}).get("Items") or []) if isinstance(i, dict)],
            "playlists": [map_jellyfin_playlist(i) for i in ((playlist_res or {}).get("Items") or []) if isinstance(i, dict)],
        }

    async def get_song_url(self, item_id: str, *, quality: str | None = None) -> str:
        clean_id = validate_jellyfin_id(item_id, label="item_id")
        await self._ensure_auth()
        level = quality if quality in JELLYFIN_QUALITY_LEVELS else self._cfg.quality
        kbps = JELLYFIN_QUALITY_LEVELS.get(level, 0)
        if kbps <= 0:
            return build_stream_url(self._cfg.server_url, self._token, clean_id)
        return build_universal_url(
            self._cfg.server_url,
            token=self._token,
            user_id=self._user_id,
            device_id=self._device_id,
            item_id=clean_id,
            kbps=kbps,
        )

    async def get_song_detail(self, item_id: str) -> dict[str, Any] | None:
        clean_id = validate_jellyfin_id(item_id, label="item_id")
        res = await self._request("GET", "/Items", params={"ids": clean_id, "userId": ""})
        items = (res or {}).get("Items") or []
        if not items or not isinstance(items[0], dict):
            return None
        return map_jellyfin_song(items[0])

    async def get_album_songs(self, album_id: str) -> list[dict[str, Any]]:
        clean_id = validate_jellyfin_id(album_id, label="album_id")
        res = await self._request(
            "GET",
            "/Items",
            params={"parentId": clean_id, "sortBy": "ParentIndexNumber,IndexNumber", "userId": ""},
        )
        return [map_jellyfin_song(i) for i in ((res or {}).get("Items") or []) if isinstance(i, dict)]

    async def get_playlist_songs(self, playlist_id: str) -> list[dict[str, Any]]:
        clean_id = validate_jellyfin_id(playlist_id, label="playlist_id")
        res = await self._request("GET", f"/Playlists/{quote(clean_id, safe='')}/Items", params={"userId": ""})
        return [map_jellyfin_song(i) for i in ((res or {}).get("Items") or []) if isinstance(i, dict)]

    async def get_lyrics_lrc(self, item_id: str) -> str:
        clean_id = validate_jellyfin_id(item_id, label="item_id")
        try:
            res = await self._request("GET", f"/Audio/{quote(clean_id, safe='')}/Lyrics")
            return map_jellyfin_lyrics_to_lrc(res)
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return ""
            raise

    async def get_library_overview(self, *, limit: int = 12) -> dict[str, Any]:
        await self._ensure_auth()
        latest_res, most_res, fav_res, pl_res = await asyncio.gather(
            self._request(
                "GET",
                f"/Users/{quote(self._user_id, safe='')}/Items/Latest",
                params={"IncludeItemTypes": "MusicAlbum", "Limit": limit, "Fields": "ChildCount"},
            ),
            self._request(
                "GET",
                "/Items",
                params={
                    "SortBy": "PlayCount",
                    "SortOrder": "Descending",
                    "IncludeItemTypes": "Audio",
                    "Recursive": "true",
                    "Filters": "IsPlayed",
                    "Limit": limit,
                    "userId": self._user_id,
                },
            ),
            self._request(
                "GET",
                "/Items",
                params={
                    "Filters": "IsFavorite",
                    "IncludeItemTypes": "Audio",
                    "Recursive": "true",
                    "SortBy": "SortName",
                    "Limit": 50,
                    "userId": self._user_id,
                },
            ),
            self._request(
                "GET",
                "/Items",
                params={
                    "IncludeItemTypes": "Playlist",
                    "Recursive": "true",
                    "Fields": "ChildCount,Overview",
                    "SortBy": "SortName",
                    "Limit": 50,
                    "userId": self._user_id,
                },
            ),
        )
        return {
            "latest_albums": [map_jellyfin_album(i) for i in (latest_res if isinstance(latest_res, list) else []) if isinstance(i, dict)],
            "most_played": [map_jellyfin_song(i) for i in ((most_res or {}).get("Items") or []) if isinstance(i, dict)],
            "favorites": [map_jellyfin_song(i) for i in ((fav_res or {}).get("Items") or []) if isinstance(i, dict)],
            "playlists": [map_jellyfin_playlist(i) for i in ((pl_res or {}).get("Items") or []) if isinstance(i, dict)],
        }

    async def get_personal_fm(self, *, limit: int = 30) -> list[dict[str, Any]]:
        await self._ensure_auth()
        seed = await self._pick_fm_seed()
        if seed and _JELLYFIN_ID_RE.fullmatch(seed):
            mix = await self._request(
                "GET",
                f"/Items/{quote(seed, safe='')}/InstantMix",
                params={"userId": self._user_id, "limit": limit},
            )
            songs = [map_jellyfin_song(i) for i in ((mix or {}).get("Items") or []) if isinstance(i, dict)]
            if songs:
                return songs
        rand_res = await self._request(
            "GET",
            "/Items",
            params={
                "IncludeItemTypes": "Audio",
                "Recursive": "true",
                "SortBy": "Random",
                "Limit": limit,
                "userId": self._user_id,
            },
        )
        return [map_jellyfin_song(i) for i in ((rand_res or {}).get("Items") or []) if isinstance(i, dict)]

    async def _pick_fm_seed(self) -> str | None:
        fav = await self._request(
            "GET",
            "/Items",
            params={
                "Filters": "IsFavorite",
                "IncludeItemTypes": "Audio",
                "Recursive": "true",
                "SortBy": "Random",
                "Limit": 1,
                "userId": self._user_id,
            },
        )
        items = (fav or {}).get("Items") or []
        if items and isinstance(items[0], dict) and items[0].get("Id"):
            return str(items[0]["Id"])

        played = await self._request(
            "GET",
            "/Items",
            params={
                "Filters": "IsPlayed",
                "IncludeItemTypes": "Audio",
                "Recursive": "true",
                "SortBy": "DatePlayed",
                "SortOrder": "Descending",
                "Limit": 20,
                "userId": self._user_id,
            },
        )
        played_items = [i for i in ((played or {}).get("Items") or []) if isinstance(i, dict) and i.get("Id")]
        if played_items:
            return str(random.choice(played_items)["Id"])

        rand_res = await self._request(
            "GET",
            "/Items",
            params={
                "IncludeItemTypes": "Audio",
                "Recursive": "true",
                "SortBy": "Random",
                "Limit": 1,
                "userId": self._user_id,
            },
        )
        rand_items = (rand_res or {}).get("Items") or []
        if rand_items and isinstance(rand_items[0], dict) and rand_items[0].get("Id"):
            return str(rand_items[0]["Id"])
        return None

    async def _report_safe(self, path: str, body: dict[str, Any]) -> None:
        if not self.enabled:
            return
        try:
            await self._request("POST", path, json_body=body)
        except Exception as exc:
            logger.debug("Jellyfin playback report skipped (%s): %s", path, type(exc).__name__)

    async def report_track_start(self, item_id: str, *, prev_position_s: float | None = None) -> None:
        async with self._report_lock:
            if self._current_session is not None:
                prev = self._current_session
                self._current_session = None
                prev_pos = prev["last_pos_s"] if prev_position_s is None else max(0.0, float(prev_position_s))
                await self._report_safe(
                    "/Sessions/Playing/Stopped",
                    {
                        "ItemId": prev["item_id"],
                        "PlaySessionId": prev["session_id"],
                        "PositionTicks": int(round(prev_pos * TICKS_PER_SECOND)),
                    },
                )
            clean_id = str(item_id or "").strip()
            if not _JELLYFIN_ID_RE.fullmatch(clean_id):
                self._current_session = None
                return
            session_id = str(uuid.uuid4())
            self._current_session = {"item_id": clean_id, "session_id": session_id, "last_pos_s": 0.0}
            await self._report_safe(
                "/Sessions/Playing",
                {
                    "ItemId": clean_id,
                    "PlaySessionId": session_id,
                    "PositionTicks": 0,
                    "CanSeek": True,
                },
            )

    async def report_track_stop(self, *, position_s: float | None = None) -> None:
        async with self._report_lock:
            if self._current_session is None:
                return
            cur = self._current_session
            self._current_session = None
            pos = cur["last_pos_s"] if position_s is None else max(0.0, float(position_s))
            await self._report_safe(
                "/Sessions/Playing/Stopped",
                {
                    "ItemId": cur["item_id"],
                    "PlaySessionId": cur["session_id"],
                    "PositionTicks": int(round(pos * TICKS_PER_SECOND)),
                },
            )

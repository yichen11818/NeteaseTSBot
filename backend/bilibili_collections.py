"""Bilibili favourite folders and UGC seasons (合集).

Both are list-shaped sources that expand into many normal videos. The
endpoints mirror what yutto uses:

* favourite folder: ``/x/v3/fav/folder/info`` + ``/x/v3/fav/resource/list``
* UGC season: ``/x/v1/medialist/info?type=8`` + ``/x/polymer/web-space/seasons_archives_list``

Neither endpoint needs WBI signing; both work anonymously. An admin cookie,
when present, is forwarded so private folders stay readable.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from http.cookiejar import CookieJar
import threading
from urllib.parse import parse_qs, urlsplit

import httpx
from fastapi import HTTPException

from .logger import logger


class _StatelessCookieJar(CookieJar):
    def set_cookie(self, cookie) -> None:  # noqa: ANN001, ARG002
        return


_ORIG_HTTPX_CLIENT = httpx.Client
_POOLED_SYNC_CLIENT_LOCK = threading.Lock()
_POOLED_SYNC_CLIENT: httpx.Client | None = None


def _get_pooled_sync_client() -> httpx.Client:
    global _POOLED_SYNC_CLIENT
    with _POOLED_SYNC_CLIENT_LOCK:
        if _POOLED_SYNC_CLIENT is None or _POOLED_SYNC_CLIENT.is_closed:
            _POOLED_SYNC_CLIENT = _ORIG_HTTPX_CLIENT(
                timeout=_REQUEST_TIMEOUT_S,
                follow_redirects=True,
                limits=httpx.Limits(max_connections=16, max_keepalive_connections=8, keepalive_expiry=30.0),
                cookies=_StatelessCookieJar(),
            )
        return _POOLED_SYNC_CLIENT

_API_ROOT = "https://api.bilibili.com"
_FAV_PAGE_SIZE = 20
_SEASON_PAGE_SIZE = 30
_MAX_ITEMS = 200
_REQUEST_TIMEOUT_S = 20.0

_HEADERS = {
    "user-agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/123.0.0.0 Safari/537.36"
    ),
    "referer": "https://www.bilibili.com/",
    "accept": "application/json, text/plain, */*",
}

# https://www.bilibili.com/list/ml3600132992?oid=...&bvid=...
_FAV_ML = re.compile(r"/list/ml([0-9]+)")
# https://space.bilibili.com/946974/favlist?fid=3600132992
_FAV_SPACE = re.compile(r"^/([0-9]+)/favlist/?$")
# https://space.bilibili.com/946974/channel/collectiondetail?sid=2046621
_SEASON_SPACE = re.compile(r"^/([0-9]+)/channel/collectiondetail/?$")


@dataclass(frozen=True)
class CollectionRef:
    kind: str  # "fav" | "season"
    id: int
    mid: int | None = None


@dataclass(frozen=True)
class CollectionItem:
    bvid: str
    title: str
    duration_ms: int | None = None
    artwork_url: str = ""
    artist: str = ""
    # Multi-page videos share one bvid; the page reference goes here.
    track_id: str = ""


@dataclass
class CollectionPreview:
    kind: str
    id: int
    mid: int | None
    title: str
    total: int
    items: list[CollectionItem] = field(default_factory=list)
    truncated: bool = False
    cover: str = ""
    creator: str = ""
    description: str = ""


@dataclass(frozen=True)
class UserBilibiliCollection:
    kind: str  # "fav" | "season"
    id: int
    mid: int | None
    title: str
    cover: str = ""
    media_count: int = 0
    creator: str = ""
    category: str = "created"  # "created" | "collected"
    attr: int = 0
    intro: str = ""
    url: str = ""


def canonical_collection_url(
    kind: str,
    collection_id: int | str,
    mid: int | None = None,
    video_id: str = "",
) -> str:
    normalized_kind = str(kind or "").strip().lower()
    if normalized_kind == "fav":
        if mid and int(mid) > 0:
            return f"https://space.bilibili.com/{int(mid)}/favlist?fid={collection_id}"
        return f"https://www.bilibili.com/list/ml{collection_id}"
    if normalized_kind == "season":
        if mid and int(mid) > 0:
            return f"https://space.bilibili.com/{int(mid)}/channel/collectiondetail?sid={collection_id}"
        return ""
    if normalized_kind == "pages" and video_id:
        return f"https://www.bilibili.com/video/{video_id}"
    return ""


def _normalize_cover_url(value: object) -> str:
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


def _positive_int(value: object) -> int | None:
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _seconds_to_ms(value: object) -> int | None:
    seconds = _positive_int(value)
    return seconds * 1000 if seconds else None


def _clean_title(value: object) -> str:
    return str(value or "").replace("<em class=\"keyword\">", "").replace("</em>", "").strip()


_TS_URL_MARKUP = re.compile(r"\[url(?:=([^\]]+))?\](.*?)\[/url\]", re.IGNORECASE)


def strip_chat_markup(value: str) -> str:
    """Unwrap TeamSpeak URL markup so links paste into chat like in the browser."""
    raw = str(value or "").strip()
    match = _TS_URL_MARKUP.fullmatch(raw)
    if match:
        return (match.group(1) or match.group(2) or "").strip()
    return raw


def parse_collection_url(value: str) -> CollectionRef | None:
    """Recognise a favourite-folder or UGC-season link.

    A plain video URL is not a collection by itself: the caller checks
    ``view.ugc_season`` for that case.
    """
    raw = strip_chat_markup(value)
    if not raw:
        return None
    if not re.match(r"^https?://", raw, re.IGNORECASE):
        raw = "https://" + raw

    try:
        parts = urlsplit(raw)
    except ValueError:
        return None
    host = (parts.hostname or "").lower()
    if host not in {"bilibili.com", "www.bilibili.com", "m.bilibili.com", "space.bilibili.com"}:
        return None

    match = _FAV_ML.search(parts.path)
    if match and host != "space.bilibili.com":
        media_id = _positive_int(match.group(1))
        return CollectionRef("fav", media_id) if media_id else None

    if host == "space.bilibili.com":
        fav = _FAV_SPACE.match(parts.path)
        if fav:
            media_id = _positive_int(parse_qs(parts.query).get("fid", [""])[0])
            mid = _positive_int(fav.group(1))
            return CollectionRef("fav", media_id, mid) if media_id else None

        season = _SEASON_SPACE.match(parts.path)
        if season:
            season_id = _positive_int(parse_qs(parts.query).get("sid", [""])[0])
            mid = _positive_int(season.group(1))
            return CollectionRef("season", season_id, mid) if season_id else None
    return None


def _request(path: str, params: dict[str, object], *, cookie: str | None = None) -> dict:
    headers = dict(_HEADERS)
    cookies = {"buvid3": f"{uuid.uuid4()}infoc"}
    if cookie:
        cookies.update(
            {
                key.strip(): value.strip()
                for key, value in (item.split("=", 1) for item in cookie.split(";") if "=" in item)
                if key.strip()
            }
        )
    try:
        if httpx.Client is _ORIG_HTTPX_CLIENT:
            req_headers = dict(headers)
            req_headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in cookies.items())
            client = _get_pooled_sync_client()
            response = client.get(f"{_API_ROOT}{path}", params=params, headers=req_headers)
            response.raise_for_status()
            payload = response.json()
        else:
            with httpx.Client(
                timeout=_REQUEST_TIMEOUT_S,
                follow_redirects=True,
                headers=headers,
                cookies=cookies,
            ) as client:
                response = client.get(f"{_API_ROOT}{path}", params=params)
                response.raise_for_status()
                payload = response.json()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"bilibili collection request failed: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=502, detail="bilibili collection returned invalid json") from exc

    if not isinstance(payload, dict):
        raise HTTPException(status_code=502, detail="bilibili collection returned invalid payload")
    code = int(payload.get("code") or 0)
    if code != 0:
        raise HTTPException(status_code=502, detail=f"bilibili collection failed: code={code}")
    data = payload.get("data")
    if not isinstance(data, dict):
        raise HTTPException(status_code=502, detail="bilibili collection returned invalid data")
    return data


def fetch_fav_preview(ref: CollectionRef, *, limit: int = _MAX_ITEMS, cookie: str | None = None) -> CollectionPreview:
    info = _request("/x/v3/fav/folder/info", {"media_id": ref.id}, cookie=cookie)
    title = _clean_title(info.get("title")) or f"收藏夹 {ref.id}"
    upper = info.get("upper") if isinstance(info.get("upper"), dict) else {}
    artist = _clean_title(upper.get("name"))

    items: list[CollectionItem] = []
    page = 1
    truncated = False
    while len(items) < limit:
        data = _request(
            "/x/v3/fav/resource/list",
            {
                "media_id": ref.id,
                "pn": page,
                "ps": _FAV_PAGE_SIZE,
                "keyword": "",
                "order": "mtime",
                "type": 0,
                "tid": 0,
                "platform": "web",
            },
            cookie=cookie,
        )
        medias = data.get("medias") or []
        if not isinstance(medias, list) or not medias:
            break
        for media in medias:
            if not isinstance(media, dict):
                continue
            # type=2 is a normal video; deleted or non-video entries have no bvid.
            if media.get("type") != 2 or not media.get("bvid"):
                continue
            items.append(
                CollectionItem(
                    bvid=str(media["bvid"]),
                    title=_clean_title(media.get("title")) or str(media["bvid"]),
                    duration_ms=_seconds_to_ms(media.get("duration")),
                    artwork_url=str(media.get("cover") or ""),
                    artist=artist or _clean_title((media.get("upper") or {}).get("name")),
                )
            )
            if len(items) >= limit:
                truncated = True
                break
        if not data.get("has_more"):
            break
        page += 1

    # media_count is the number of entries; cnt_info.collect counts how often
    # other users saved this folder, so it is not a size.
    total = (
        _positive_int(info.get("media_count"))
        or _positive_int((info.get("cnt_info") or {}).get("collect"))
        or len(items)
    )
    truncated = len(items) >= limit and total > len(items)
    owner_mid = ref.mid or _positive_int(info.get("mid")) or _positive_int(upper.get("mid"))
    cover = _normalize_cover_url(info.get("cover")) or (
        _normalize_cover_url(items[0].artwork_url) if items else ""
    )
    description = _clean_title(info.get("intro"))
    return CollectionPreview(
        "fav",
        ref.id,
        owner_mid,
        title,
        total,
        items,
        truncated,
        cover=cover,
        creator=artist,
        description=description,
    )


def fetch_season_preview(
    ref: CollectionRef, *, limit: int = _MAX_ITEMS, cookie: str | None = None
) -> CollectionPreview:
    info = _request("/x/v1/medialist/info", {"type": 8, "biz_id": ref.id}, cookie=cookie)
    title = _clean_title(info.get("title")) or f"合集 {ref.id}"
    upper = info.get("upper") if isinstance(info.get("upper"), dict) else {}
    artist = _clean_title(upper.get("name"))
    mid = ref.mid or _positive_int(info.get("mid")) or _positive_int(upper.get("mid"))
    if mid is None:
        raise HTTPException(status_code=502, detail="bilibili season has no owner mid")

    items: list[CollectionItem] = []
    page = 1
    truncated = False
    while len(items) < limit:
        data = _request(
            "/x/polymer/web-space/seasons_archives_list",
            {
                "mid": mid,
                "season_id": ref.id,
                "sort_reverse": "false",
                "page_num": page,
                "page_size": _SEASON_PAGE_SIZE,
            },
            cookie=cookie,
        )
        archives = data.get("archives") or []
        if not isinstance(archives, list) or not archives:
            break
        for archive in archives:
            if not isinstance(archive, dict) or not archive.get("bvid"):
                continue
            items.append(
                CollectionItem(
                    bvid=str(archive["bvid"]),
                    title=_clean_title(archive.get("title")) or str(archive["bvid"]),
                    duration_ms=_seconds_to_ms(archive.get("duration")),
                    artwork_url=str(archive.get("pic") or ""),
                    artist=artist,
                )
            )
            if len(items) >= limit:
                truncated = True
                break
        page_info = data.get("page") if isinstance(data.get("page"), dict) else {}
        total_pages = _positive_int(page_info.get("total"))
        if total_pages is None:
            total_pages = len(items)
        page_size = _positive_int(page_info.get("page_size")) or _SEASON_PAGE_SIZE
        if page * page_size >= total_pages:
            break
        page += 1

    total = _positive_int(info.get("media_count")) or len(items)
    truncated = len(items) >= limit and total > len(items)
    cover = _normalize_cover_url(info.get("cover")) or (
        _normalize_cover_url(items[0].artwork_url) if items else ""
    )
    description = _clean_title(info.get("intro"))
    return CollectionPreview(
        "season",
        ref.id,
        mid,
        title,
        total,
        items,
        truncated,
        cover=cover,
        creator=artist,
        description=description,
    )


def fetch_collection(ref: CollectionRef, *, limit: int = _MAX_ITEMS, cookie: str | None = None) -> CollectionPreview:
    if ref.kind == "fav":
        return fetch_fav_preview(ref, limit=limit, cookie=cookie)
    if ref.kind == "season":
        return fetch_season_preview(ref, limit=limit, cookie=cookie)
    raise HTTPException(status_code=400, detail=f"unsupported collection kind: {ref.kind}")


def season_ref_from_view(view_data: dict) -> CollectionRef | None:
    """Build a season reference from a video's ``ugc_season`` block."""
    if not isinstance(view_data, dict):
        return None
    ugc = view_data.get("ugc_season")
    if not isinstance(ugc, dict):
        return None
    season_id = _positive_int(ugc.get("id"))
    if season_id is None:
        return None
    owner = ugc.get("owner") if isinstance(ugc.get("owner"), dict) else {}
    mid = _positive_int(ugc.get("mid")) or _positive_int(owner.get("mid"))
    return CollectionRef("season", season_id, mid)


def _parse_user_collection_entry(
    raw: dict,
    *,
    category: str,
    default_mid: int | None = None,
    default_creator: str = "",
) -> UserBilibiliCollection | None:
    if not isinstance(raw, dict):
        return None
    col_id = _positive_int(raw.get("id"))
    if col_id is None:
        return None
    item_type = int(raw.get("type") or 0) if str(raw.get("type") or "").lstrip("-").isdigit() else 0
    kind = "season" if (category == "collected" and item_type == 21) else "fav"
    upper = raw.get("upper") if isinstance(raw.get("upper"), dict) else {}
    owner_mid = _positive_int(raw.get("mid")) or _positive_int(upper.get("mid")) or default_mid
    title = _clean_title(raw.get("title")) or (f"合集 {col_id}" if kind == "season" else f"收藏夹 {col_id}")
    cover = _normalize_cover_url(raw.get("cover"))
    media_count = _positive_int(raw.get("media_count")) or 0
    creator = _clean_title(upper.get("name")) or default_creator
    attr_raw = raw.get("attr")
    attr = int(attr_raw) if isinstance(attr_raw, int) else 0
    intro = _clean_title(raw.get("intro"))
    return UserBilibiliCollection(
        kind=kind,
        id=col_id,
        mid=owner_mid,
        title=title,
        cover=cover,
        media_count=media_count,
        creator=creator,
        category=category,
        attr=attr,
        intro=intro,
        url=canonical_collection_url(kind, col_id, owner_mid),
    )


def fetch_user_created_folders(
    mid: int,
    *,
    cookie: str | None = None,
    default_creator: str = "",
    max_pages: int = 5,
) -> list[UserBilibiliCollection]:
    """List favourite folders created by a Bilibili user."""
    results: list[UserBilibiliCollection] = []
    seen_ids: set[int] = set()
    page_size = 20

    try:
        for page in range(1, max(1, max_pages) + 1):
            data = _request(
                "/x/v3/fav/folder/created/list",
                {"up_mid": mid, "pn": page, "ps": page_size, "platform": "web"},
                cookie=cookie,
            )
            entries = data.get("list") or []
            if not isinstance(entries, list) or not entries:
                break
            for raw in entries:
                parsed = _parse_user_collection_entry(
                    raw, category="created", default_mid=mid, default_creator=default_creator
                )
                if parsed and parsed.id not in seen_ids:
                    seen_ids.add(parsed.id)
                    results.append(parsed)
            if not data.get("has_more"):
                break
        return results
    except HTTPException:
        pass

    data = _request("/x/v3/fav/folder/created/list-all", {"up_mid": mid}, cookie=cookie)
    entries = data.get("list") or []
    if isinstance(entries, list):
        for raw in entries:
            parsed = _parse_user_collection_entry(
                raw, category="created", default_mid=mid, default_creator=default_creator
            )
            if parsed and parsed.id not in seen_ids:
                seen_ids.add(parsed.id)
                results.append(parsed)
    return results


def fetch_user_collected_folders(
    mid: int,
    *,
    cookie: str | None = None,
    max_pages: int = 5,
) -> list[UserBilibiliCollection]:
    """List favourite folders and UGC seasons collected/subscribed by a Bilibili user."""
    results: list[UserBilibiliCollection] = []
    seen_keys: set[tuple[str, int]] = set()
    page_size = 20

    for page in range(1, max(1, max_pages) + 1):
        data = _request(
            "/x/v3/fav/folder/collected/list",
            {"up_mid": mid, "pn": page, "ps": page_size, "platform": "web"},
            cookie=cookie,
        )
        entries = data.get("list") or []
        if not isinstance(entries, list) or not entries:
            break
        for raw in entries:
            parsed = _parse_user_collection_entry(raw, category="collected")
            if not parsed:
                continue
            key = (parsed.kind, parsed.id)
            if key not in seen_keys:
                seen_keys.add(key)
                results.append(parsed)
        if not data.get("has_more"):
            break
    return results


def log_collection_failure(kind: str, ref_id: int, exc: Exception) -> None:
    logger.warning("bilibili %s %s failed: %s", kind, ref_id, exc)

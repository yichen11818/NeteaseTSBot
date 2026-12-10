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
from urllib.parse import parse_qs, urlsplit

import httpx
from fastapi import HTTPException

from .logger import logger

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
    return CollectionPreview("fav", ref.id, ref.mid, title, total, items, truncated)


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
    return CollectionPreview("season", ref.id, mid, title, total, items, truncated)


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


def log_collection_failure(kind: str, ref_id: int, exc: Exception) -> None:
    logger.warning("bilibili %s %s failed: %s", kind, ref_id, exc)

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .jellyfin import has_api_key_param
from .models import QueueItem, SavedQueue, beijing_now
from .queue_order import ordered_queue_items
from .universal_sources import resolve_local_root, split_ytdlp_source

_REPO_ROOT = Path(__file__).resolve().parent.parent


def _is_abs_or_rooted_path(raw: str) -> bool:
    s = (raw or "").strip()
    if not s:
        return False
    if s.startswith(("/", "\\")):
        return True
    if len(s) >= 2 and s[1] == ":" and s[0].isalpha():
        return True
    return Path(s).is_absolute()


def _is_local_cache_path(raw: str) -> bool:
    s = (raw or "").strip()
    if not s:
        return False
    low = s.replace("\\", "/").lower()
    if low.startswith(("http://", "https://")):
        return False
    if _is_abs_or_rooted_path(s):
        return True
    return "bilibili_audio" in low or "ytdlp_audio" in low or "temp_media" in low


def _sanitize_local_rel_path(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    if not _is_abs_or_rooted_path(s):
        parts = [p for p in s.replace("\\", "/").split("/") if p and p != "."]
        if not parts or any(p == ".." for p in parts):
            return ""
        return "/".join(parts)
    local_root = resolve_local_root(settings.local_music_dir, _REPO_ROOT)
    try:
        return Path(s).resolve(strict=False).relative_to(local_root).as_posix()
    except ValueError:
        return ""


def _sanitize_saved_source_url(track_id: str, source_url: str) -> str:
    tid = str(track_id or "").strip()
    url = str(source_url or "").strip()
    if tid.startswith("jellyfin:") or tid.startswith("upload:") or has_api_key_param(url):
        return ""
    if tid.startswith("ytdlp:") or url.startswith("ytdlp-ref|"):
        webpage_url, _ = split_ytdlp_source(url)
        if not webpage_url or _is_local_cache_path(webpage_url):
            return ""
        return webpage_url
    if tid.startswith("bilibili:"):
        if _is_local_cache_path(url):
            return ""
        return url
    if tid.startswith("local:"):
        return _sanitize_local_rel_path(url)
    if _is_local_cache_path(url):
        return ""
    return url


class SavedQueueError(ValueError):
    def __init__(self, message: str, *, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def normalize_saved_queue_name(raw: str) -> str:
    name = (raw or "").strip()
    if not name:
        raise SavedQueueError("清单名称不能为空")
    if len(name) > 128:
        raise SavedQueueError("清单名称过长（最多 128 个字符）")
    return name


def serialize_queue_rows(rows: list[QueueItem]) -> tuple[list[dict[str, Any]], int]:
    items: list[dict[str, Any]] = []
    skipped_uploads = 0
    for row in rows:
        track_id = str(row.track_id or "").strip()
        if track_id.startswith("upload:"):
            skipped_uploads += 1
            continue
        items.append({
            "track_id": track_id,
            "title": str(row.title or ""),
            "artist": str(row.artist or ""),
            "album": str(row.album or ""),
            "duration": int(row.duration) if row.duration is not None else None,
            "cover_url": str(row.cover_url or ""),
            "source_url": _sanitize_saved_source_url(track_id, str(row.source_url or "")),
        })
    return items, skipped_uploads


def extract_saved_queue_items(row: SavedQueue) -> list[dict[str, Any]]:
    try:
        parsed = json.loads(row.items_json or "[]")
    except (TypeError, ValueError, json.JSONDecodeError):
        return []
    if not isinstance(parsed, list):
        return []
    items: list[dict[str, Any]] = []
    for raw in parsed:
        if not isinstance(raw, dict):
            continue
        track_id = str(raw.get("track_id") or "").strip()
        if track_id.startswith("upload:"):
            continue
        source_url = _sanitize_saved_source_url(track_id, str(raw.get("source_url") or ""))
        title = str(raw.get("title") or "").strip()
        if not track_id and not source_url:
            continue
        duration_raw = raw.get("duration")
        duration = int(duration_raw) if isinstance(duration_raw, int) and duration_raw >= 0 else None
        items.append({
            "track_id": track_id or "url:saved",
            "title": title or track_id or "Untitled",
            "artist": str(raw.get("artist") or ""),
            "album": str(raw.get("album") or ""),
            "duration": duration,
            "cover_url": str(raw.get("cover_url") or ""),
            "source_url": source_url,
        })
    return items


def saved_queue_to_dict(row: SavedQueue, *, include_items: bool = False) -> dict[str, Any]:
    items = extract_saved_queue_items(row)
    payload: dict[str, Any] = {
        "id": int(row.id),
        "name": str(row.name),
        "description": str(row.description or ""),
        "item_count": len(items),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }
    if include_items:
        payload["items"] = items
    return payload


def list_saved_queues(session: Session, *, include_items: bool = False) -> list[dict[str, Any]]:
    rows = list(session.scalars(select(SavedQueue).order_by(SavedQueue.updated_at.desc(), SavedQueue.id.desc())).all())
    return [saved_queue_to_dict(row, include_items=include_items) for row in rows]


def find_saved_queue(
    session: Session,
    *,
    queue_id: int | None = None,
    name: str | None = None,
) -> SavedQueue | None:
    if queue_id is not None:
        return session.get(SavedQueue, int(queue_id))
    clean_name = (name or "").strip()
    if not clean_name:
        return None
    exact = session.scalar(select(SavedQueue).where(SavedQueue.name == clean_name))
    if exact is not None:
        return exact
    lowered = clean_name.lower()
    for row in session.scalars(select(SavedQueue)).all():
        if str(row.name or "").strip().lower() == lowered:
            return row
    return None


def save_current_queue(
    session: Session,
    *,
    name: str,
    description: str = "",
    overwrite: bool = True,
) -> dict[str, Any]:
    clean_name = normalize_saved_queue_name(name)
    rows = ordered_queue_items(session)
    if not rows:
        raise SavedQueueError("当前播放队列为空，无法保存")
    items, skipped_uploads = serialize_queue_rows(rows)
    if not items:
        raise SavedQueueError("当前队列仅包含临时上传文件，无法持久化保存")

    existing = find_saved_queue(session, name=clean_name)
    if existing is not None and not overwrite:
        raise SavedQueueError(f"已存在同名清单「{clean_name}」", status_code=409)

    encoded = json.dumps(items, ensure_ascii=False)
    now = beijing_now()
    if existing is not None:
        existing.name = clean_name
        existing.description = (description or "").strip()[:500]
        existing.items_json = encoded
        existing.item_count = len(items)
        existing.updated_at = now
        row = existing
    else:
        row = SavedQueue(
            name=clean_name,
            description=(description or "").strip()[:500],
            items_json=encoded,
            item_count=len(items),
            created_at=now,
            updated_at=now,
        )
        session.add(row)
    session.commit()
    session.refresh(row)
    result = saved_queue_to_dict(row, include_items=True)
    result["skipped_uploads"] = skipped_uploads
    return result


def delete_saved_queue(
    session: Session,
    *,
    queue_id: int | None = None,
    name: str | None = None,
) -> bool:
    row = find_saved_queue(session, queue_id=queue_id, name=name)
    if row is None:
        return False
    session.delete(row)
    session.commit()
    return True

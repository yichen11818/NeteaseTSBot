from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any
from urllib.parse import urljoin
import uuid

import httpx

from .managed_assets import detect_image_type
from .universal_sources import UniversalSourceError, validate_http_url

MAX_COVER_AVATAR_DOWNLOAD_BYTES = 2 * 1024 * 1024
TS3_RECOMMENDED_AVATAR_BYTES = 200 * 1024
_COVER_BASENAME = "ts3-cover-avatar"
_EXT_BY_MEDIA_TYPE = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
}


def _shared_cover_dir(voice_config_file: str, repo_root: Path) -> Path:
    cfg = Path(voice_config_file or "./logs/voice-service.json")
    if not cfg.is_absolute():
        cfg = repo_root / cfg
    return cfg.parent


def _shrink_if_possible(data: bytes, media_type: str) -> tuple[bytes, str]:
    """Best-effort resize/recompress oversized cover art for TS3 avatar size limits."""
    if len(data) <= TS3_RECOMMENDED_AVATAR_BYTES:
        return data, media_type
    try:
        from io import BytesIO
        from PIL import Image  # type: ignore

        with Image.open(BytesIO(data)) as img:
            img = img.convert("RGB")
            img.thumbnail((300, 300))
            for quality in (85, 72, 58):
                buf = BytesIO()
                img.save(buf, format="JPEG", quality=quality, optimize=True)
                out = buf.getvalue()
                if len(out) <= TS3_RECOMMENDED_AVATAR_BYTES:
                    return out, "image/jpeg"
            return out, "image/jpeg"
    except Exception:
        return data, media_type


async def _download_public_image(url: str, *, max_bytes: int = MAX_COVER_AVATAR_DOWNLOAD_BYTES) -> bytes:
    current = (url or "").strip()
    if not current:
        raise ValueError("empty cover url")

    async with httpx.AsyncClient(timeout=8.0, follow_redirects=False, trust_env=False) as client:
        for _ in range(3):
            current = await asyncio.to_thread(validate_http_url, current, allow_private=False, resolve_dns=True)
            async with client.stream(
                "GET",
                current,
                headers={"User-Agent": "Mozilla/5.0 (compatible; TSBot/1.4)"},
            ) as resp:
                if 300 <= resp.status_code < 400 and resp.headers.get("location"):
                    current = urljoin(current, resp.headers["location"].strip())
                    continue
                if resp.status_code < 200 or resp.status_code >= 300:
                    raise ValueError(f"cover http status {resp.status_code}")
                chunks: list[bytes] = []
                total = 0
                async for chunk in resp.aiter_bytes(65536):
                    total += len(chunk)
                    if total > max_bytes:
                        raise ValueError("cover image too large")
                    chunks.append(chunk)
                return b"".join(chunks)
    raise ValueError("too many redirects fetching cover")


async def prepare_dynamic_cover_avatar(
    *,
    track_id: str,
    cover_url: str,
    voice_config_file: str,
    repo_root: Path,
    jellyfin_client: Any = None,
    fetcher: Any = None,
) -> Path | None:
    """Fetch, validate, and atomically write a track's cover image into the shared voice config dir."""
    raw: bytes | None = None
    tid = (track_id or "").strip()
    if tid.startswith("jellyfin:") and jellyfin_client is not None and getattr(jellyfin_client, "enabled", False):
        item_id = tid.split(":", 1)[1].strip()
        if item_id:
            try:
                raw, _ct = await jellyfin_client.fetch_image(item_id)
            except Exception:
                return None
    else:
        url = (cover_url or "").strip()
        if not url.lower().startswith(("http://", "https://")):
            return None
        try:
            if fetcher is not None:
                raw = await fetcher(url)
            else:
                raw = await _download_public_image(url)
        except (UniversalSourceError, ValueError, httpx.HTTPError, OSError):
            return None

    if not raw or len(raw) > MAX_COVER_AVATAR_DOWNLOAD_BYTES:
        return None
    media_type = detect_image_type(raw)
    if media_type not in _EXT_BY_MEDIA_TYPE:
        return None

    final_bytes, final_type = await asyncio.to_thread(_shrink_if_possible, raw, media_type)
    ext = _EXT_BY_MEDIA_TYPE.get(final_type, ".jpg")
    out_dir = _shared_cover_dir(voice_config_file, repo_root)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / f"{_COVER_BASENAME}{ext}"
    tmp = out_dir / f".{_COVER_BASENAME}.{uuid.uuid4().hex}.tmp"
    try:
        tmp.write_bytes(final_bytes)
        tmp.replace(dest)
    finally:
        tmp.unlink(missing_ok=True)

    # Remove stale alternate-extension dynamic cover files.
    for other_ext in _EXT_BY_MEDIA_TYPE.values():
        if other_ext != ext:
            stale = out_dir / f"{_COVER_BASENAME}{other_ext}"
            stale.unlink(missing_ok=True)

    return dest

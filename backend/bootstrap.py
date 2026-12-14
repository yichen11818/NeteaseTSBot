from __future__ import annotations

import base64
import logging
import os
from pathlib import Path
import secrets
import socket
import stat
from typing import Literal

from cryptography.fernet import Fernet, InvalidToken
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_sqlite_db_path

logger = logging.getLogger(__name__)

PLACEHOLDER_COOKIE_KEYS: frozenset[str] = frozenset({
    "",
    "dev-cookie-key",
    "replace_with_a_long_random_key",
    "replace_with_a_long_random_hex_key",
    "change_me_to_a_random_string",
})

DEFAULT_NETEASE_API_BASES: frozenset[str] = frozenset({
    "",
    "http://127.0.0.1:3000",
    "http://localhost:3000",
})

NCM_API_DOCKER_URL = "http://ncm-api:3000/"

CookieKeySource = Literal["env", "auto_file", "placeholder"]
_cookie_key_source: CookieKeySource = "placeholder"
_cookie_key_file_used: str = ""


def is_placeholder_cookie_key(value: str | None) -> bool:
    return (value or "").strip() in PLACEHOLDER_COOKIE_KEYS


def _build_fernet_for_key(raw_key: str) -> Fernet:
    key = raw_key.encode("utf-8")
    if len(key) != 44:
        key = base64.urlsafe_b64encode(key.ljust(32, b"0")[:32])
    return Fernet(key)


def resolve_cookie_key_path() -> Path | None:
    """Resolve the persistent `.cookie_key` path adjacent to the data directory.

    Returns ``None`` for ephemeral in-memory SQLite databases unless
    ``TSBOT_COOKIE_KEY_FILE`` is explicitly configured, so unit tests never
    create files in the repository directory.
    """
    explicit = (os.getenv("TSBOT_COOKIE_KEY_FILE") or "").strip()
    if explicit:
        return Path(explicit)
    sqlite_path = get_sqlite_db_path()
    if sqlite_path == ":memory:":
        return None
    if sqlite_path:
        db_path = Path(sqlite_path)
        parent = db_path.parent
        if str(parent) in {"", "."}:
            return Path("./data/.cookie_key")
        return parent / ".cookie_key"
    return Path("./data/.cookie_key")


def _write_key_file(path: Path, key: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp.{os.getpid()}")
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        fd = os.open(str(tmp), flags, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(key + "\n")
    except OSError:
        tmp.write_text(key + "\n", encoding="utf-8")
    try:
        os.chmod(tmp, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass
    tmp.replace(path)
    try:
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
    except OSError:
        pass


def _has_encrypted_rows_for_key(session: Session, raw_key: str) -> bool:
    """Return True if any existing DB secret/setting decrypts with ``raw_key``."""
    if not raw_key:
        return False
    from .models import AppSetting, Secret

    fernet = _build_fernet_for_key(raw_key)
    candidates: list[str] = []
    try:
        for val in session.scalars(select(Secret.value)).all():
            if isinstance(val, str) and val.startswith("gAAAAA"):
                candidates.append(val)
        for val in session.scalars(select(AppSetting.value)).all():
            if isinstance(val, str) and val.startswith("gAAAAA"):
                candidates.append(val)
    except Exception:
        return False

    for token in candidates:
        try:
            fernet.decrypt(token.encode("utf-8"))
            return True
        except (InvalidToken, ValueError, TypeError):
            continue
    return False


def ensure_persisted_cookie_key(session: Session | None = None) -> str:
    """Ensure ``settings.cookie_key`` is a real secret, auto-generating if safe.

    Behavior:
    - If ``settings.cookie_key`` is already a non-placeholder value (from env or
      wrapper), keep it untouched (source = ``"env"``).
    - Otherwise check the resolved ``.cookie_key`` file (default:
      ``<data_dir>/.cookie_key``, matching the CasaOS convention).
      - If a valid key exists there, load it into ``settings.cookie_key``
        (source = ``"auto_file"``).
      - Else if ``session`` already contains Fernet-encrypted records readable
        with the current placeholder key, keep the placeholder key to avoid
        breaking legacy upgrades (source = ``"placeholder"``).
      - Else generate a fresh 256-bit hex key, persist it with ``0600``
        permissions, and load it into ``settings.cookie_key``.
    """
    global _cookie_key_source, _cookie_key_file_used

    current = (settings.cookie_key or "").strip()
    if not is_placeholder_cookie_key(current):
        settings.cookie_key = current
        _cookie_key_source = "env"
        _cookie_key_file_used = ""
        return current

    key_path = resolve_cookie_key_path()
    if key_path is None:
        _cookie_key_source = "placeholder"
        _cookie_key_file_used = ""
        return settings.cookie_key

    if key_path.is_file():
        try:
            stored = key_path.read_text(encoding="utf-8").strip()
        except OSError as exc:
            logger.warning("Failed to read persisted cookie key at %s: %s", key_path, exc)
            stored = ""
        if stored and not is_placeholder_cookie_key(stored):
            settings.cookie_key = stored
            _cookie_key_source = "auto_file"
            _cookie_key_file_used = str(key_path)
            return stored

    if session is not None and _has_encrypted_rows_for_key(session, current):
        logger.warning(
            "Detected existing encrypted database rows created with a placeholder TSBOT_COOKIE_KEY; "
            "keeping current key for backward compatibility."
        )
        _cookie_key_source = "placeholder"
        _cookie_key_file_used = ""
        return settings.cookie_key

    generated = secrets.token_hex(32)
    try:
        _write_key_file(key_path, generated)
    except OSError as exc:
        logger.warning("Could not persist auto-generated cookie key to %s: %s", key_path, exc)
        _cookie_key_source = "placeholder"
        _cookie_key_file_used = ""
        return settings.cookie_key

    settings.cookie_key = generated
    _cookie_key_source = "auto_file"
    _cookie_key_file_used = str(key_path)
    logger.info("Auto-generated and persisted 256-bit encryption key at %s", key_path)
    return generated


def get_cookie_key_source() -> CookieKeySource:
    if not is_placeholder_cookie_key(settings.cookie_key):
        return _cookie_key_source if _cookie_key_source != "placeholder" else "env"
    return "placeholder"


def get_cookie_key_file() -> str:
    return _cookie_key_file_used if get_cookie_key_source() == "auto_file" else ""


def _can_resolve_host(host: str, port: int) -> bool:
    try:
        socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        return True
    except OSError:
        return False


async def _is_valid_ncm_api(base_url: str, *, timeout: float = 2.0) -> bool:
    url = f"{base_url.rstrip('/')}/search/default"
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, trust_env=False) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                return False
            payload = resp.json()
            return isinstance(payload, dict) and payload.get("code") == 200 and isinstance(payload.get("data"), dict)
    except Exception:
        return False


def should_attempt_ncm_auto_wire() -> bool:
    """Return True when netease_api_base is still at its unconfigured local default."""
    if not settings.netease_enabled:
        return False
    explicit_env = (os.getenv("TSBOT_NETEASE_API_BASE") or "").strip().rstrip("/")
    if explicit_env and explicit_env not in DEFAULT_NETEASE_API_BASES:
        return False
    current = (settings.netease_api_base or "").strip().rstrip("/")
    return current in DEFAULT_NETEASE_API_BASES


async def probe_docker_ncm_api(*, timeout: float = 2.0) -> str | None:
    """Probe bundled ``http://ncm-api:3000/`` when Compose ``--profile netease`` is active.

    Returns ``NCM_API_DOCKER_URL`` if ``ncm-api`` responds with a valid NetEase API
    payload (and ``127.0.0.1:3000`` is not already serving a local API); otherwise ``None``.
    """
    if not should_attempt_ncm_auto_wire():
        return None
    if not _can_resolve_host("ncm-api", 3000):
        return None
    if await _is_valid_ncm_api("http://127.0.0.1:3000", timeout=min(timeout, 1.0)):
        return None
    if await _is_valid_ncm_api(NCM_API_DOCKER_URL, timeout=timeout):
        return NCM_API_DOCKER_URL
    return None

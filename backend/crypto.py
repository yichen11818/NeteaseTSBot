from __future__ import annotations

import base64

from cryptography.fernet import Fernet

from .bootstrap import (
    PLACEHOLDER_COOKIE_KEYS,
    ensure_persisted_cookie_key,
    get_cookie_key_file,
    get_cookie_key_source,
    is_placeholder_cookie_key,
)
from .config import settings


def _get_fernet() -> Fernet:
    key = settings.cookie_key.encode("utf-8")
    if len(key) != 44:
        key = base64.urlsafe_b64encode(key.ljust(32, b"0")[:32])
    return Fernet(key)


def encrypt_text(value: str) -> str:
    f = _get_fernet()
    return f.encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_text(value: str) -> str:
    f = _get_fernet()
    return f.decrypt(value.encode("utf-8")).decode("utf-8")


__all__ = [
    "PLACEHOLDER_COOKIE_KEYS",
    "decrypt_text",
    "encrypt_text",
    "ensure_persisted_cookie_key",
    "get_cookie_key_file",
    "get_cookie_key_source",
    "is_placeholder_cookie_key",
]

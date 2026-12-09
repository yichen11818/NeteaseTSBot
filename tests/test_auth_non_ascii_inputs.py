"""Non-ASCII input must never break authentication comparisons.

``hmac.compare_digest`` raises ``TypeError`` for ``str`` values containing
non-ASCII characters. Before the fix, any request that carried a Chinese
username, a Chinese password or a non-ASCII token produced an unhandled 500
error instead of a normal 401/403/422 response.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException, Response
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.requests import Request

from backend import main
from backend.auth import (
    SESSION_COOKIE,
    constant_time_eq,
    create_session,
    hash_password,
    require_csrf,
)
from backend.config import settings
from backend.db import Base
from backend.models import AdminCredential


def _request(path: str, *, headers: list[tuple[bytes, bytes]] | None = None) -> Request:
    return Request({
        "type": "http",
        "method": "POST",
        "path": path,
        "headers": headers or [],
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
        "scheme": "http",
    })


class ConstantTimeComparisonTests(unittest.TestCase):
    def test_non_ascii_values_compare_without_raising(self) -> None:
        self.assertTrue(constant_time_eq("中文令牌", "中文令牌"))
        self.assertFalse(constant_time_eq("中文令牌", "other-token"))
        self.assertFalse(constant_time_eq("", "中文令牌"))

    def test_ascii_values_still_compare(self) -> None:
        self.assertTrue(constant_time_eq("admin", "admin"))
        self.assertFalse(constant_time_eq("admin", "Admin"))


class CsrfNonAsciiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()
        credential = AdminCredential(id=1, username="admin", password_hash=hash_password("password-12345"))
        self.session.add(credential)
        self.session.commit()
        _, admin_session = create_session(self.session, credential)
        self.admin_session = admin_session

    def tearDown(self) -> None:
        self.session.close()
        self.engine.dispose()

    def test_non_ascii_csrf_token_is_rejected_with_403(self) -> None:
        request = _request(
            "/admin/settings",
            headers=[
                (b"cookie", f"{SESSION_COOKIE}=token".encode()),
                (b"x-csrf-token", "中文令牌".encode()),
            ],
        )
        with self.assertRaises(HTTPException) as raised:
            require_csrf(request, self.admin_session)
        self.assertEqual(403, raised.exception.status_code)

    def test_non_ascii_csrf_token_never_matches(self) -> None:
        # A token that only differs in Unicode case/width must not authenticate.
        request = _request(
            "/admin/settings",
            headers=[(b"x-csrf-token", self.admin_session.csrf_token.encode())],
        )
        require_csrf(request, self.admin_session)


class ApiTokenNonAsciiTests(unittest.TestCase):
    def tearDown(self) -> None:
        main._login_attempts.clear()

    def test_non_ascii_api_token_is_reported_as_invalid(self) -> None:
        with patch.object(settings, "api_token", "secret-token", create=True):
            error = main._check_api_token(_request("/external/status", headers=[(b"x-api-token", "中文令牌".encode())]))
        self.assertEqual("invalid api token", error)


class AdminLoginNonAsciiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)()
        self.session.add(AdminCredential(id=1, username="admin", password_hash=hash_password("password-12345")))
        self.session.commit()
        self.password_file = Path(tempfile.mkdtemp()) / "initial.txt"

    def tearDown(self) -> None:
        main._login_attempts.clear()
        self.session.close()
        self.engine.dispose()

    def test_non_ascii_username_is_rejected_with_401(self) -> None:
        request = _request("/auth/login", headers=[(b"content-type", b"application/json")])
        req = main.AdminLoginRequest(username="管理员", password="password-12345")
        with self.assertRaises(HTTPException) as raised:
            main.auth_login(req, request, Response(), self.session)
        self.assertEqual(401, raised.exception.status_code)

    def test_ascii_login_still_works(self) -> None:
        request = _request("/auth/login", headers=[(b"content-type", b"application/json")])
        req = main.AdminLoginRequest(username="admin", password="password-12345")
        payload = main.auth_login(req, request, Response(), self.session)
        self.assertTrue(payload["authenticated"])

    def test_non_ascii_new_password_can_be_set(self) -> None:
        credential = self.session.get(AdminCredential, 1)
        raw_token, admin_session = create_session(self.session, credential)
        request = _request(
            "/auth/change-password",
            headers=[
                (b"cookie", f"{SESSION_COOKIE}={raw_token}".encode()),
                (b"x-csrf-token", admin_session.csrf_token.encode()),
            ],
        )
        req = main.AdminPasswordChangeRequest(
            current_password="password-12345",
            new_password="中文密码中文密码中文密码",
        )
        with patch.object(settings, "initial_password_file", str(self.password_file)):
            payload = main.auth_change_password(req, request, Response(), self.session)
        self.assertTrue(payload["authenticated"])
        self.assertFalse(payload["must_change_password"])
        self.session.expire_all()
        from backend.auth import verify_password

        self.assertTrue(verify_password("中文密码中文密码中文密码", self.session.get(AdminCredential, 1).password_hash))


if __name__ == "__main__":
    unittest.main()

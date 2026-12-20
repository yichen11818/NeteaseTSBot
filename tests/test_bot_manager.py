from __future__ import annotations

import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from starlette.requests import Request

from backend import bot_manager
from backend.bot_manager import (
    BotManager,
    clone_admin_credential_db,
    create_manager_app,
    slugify_bot_id,
    validate_bot_id,
)


class _FakeProc:
    def __init__(self, pid: int = 12345) -> None:
        self.pid = pid
        self._code: int | None = None

    def poll(self) -> int | None:
        return self._code

    def terminate(self) -> None:
        self._code = 0

    def kill(self) -> None:
        self._code = -9

    def wait(self, timeout: float | None = None) -> int:
        if self._code is None:
            self._code = 0
        return self._code


class BotManagerUnitTests(unittest.TestCase):
    def test_validate_and_slugify_bot_ids(self):
        self.assertEqual("room-2", validate_bot_id("Room-2"))
        for bad in ("", "default", "manager", "1abc", "../evil", "a_b", "a--b"):
            with self.assertRaises(ValueError):
                validate_bot_id(bad)

        existing = {"bot", "bot-2"}
        self.assertEqual("bot-3", slugify_bot_id("中文房间", existing))
        self.assertEqual("gaming-room", slugify_bot_id("Gaming Room!", set()))

    def test_clone_admin_credential_copies_hash_without_must_change(self):
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "default.db"
            dst = Path(td) / "bot.db"
            con = sqlite3.connect(str(src))
            con.execute(
                """
                CREATE TABLE admin_credentials (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username VARCHAR(64) NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    must_change_password BOOLEAN NOT NULL DEFAULT 1,
                    created_at DATETIME,
                    updated_at DATETIME
                )
                """
            )
            con.execute(
                "INSERT INTO admin_credentials (username, password_hash, must_change_password) VALUES (?, ?, ?)",
                ("admin", "scrypt:hashed-value", 1),
            )
            con.commit()
            con.close()

            self.assertTrue(clone_admin_credential_db(src, dst))

            check = sqlite3.connect(str(dst))
            row = check.execute(
                "SELECT username, password_hash, must_change_password FROM admin_credentials WHERE username='admin'"
            ).fetchone()
            check.close()
            self.assertEqual(("admin", "scrypt:hashed-value", 0), row)


class BotManagerApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / "data").mkdir()
        (self.root / "logs").mkdir()
        (self.root / "web" / "dist" / "assets").mkdir(parents=True)
        (self.root / "web" / "dist" / "index.html").write_text("<html>SPA</html>", encoding="utf-8")
        (self.root / "web" / "dist" / "assets" / "main.js").write_text("console.log(1);", encoding="utf-8")

        self.spawned_calls: list[tuple[str, dict[str, str]]] = []
        self.auth_state = {"authenticated": True, "must_change_password": False, "csrf_token": "secret-csrf"}

        self.mgr = BotManager(
            root=self.root,
            data_dir=self.root / "data" / "bots",
            default_backend_url="http://127.0.0.1:8009",
            default_db_path=self.root / "data" / "tsbot.db",
            default_logs_dir=self.root / "logs",
            mode="portable",
            base_env={"TSBOT_ENABLE_NCM_API": "true", "TSBOT_NCM_API_PORT": "3000"},
        )

        def fake_spawn_voice(rec, env):
            self.spawned_calls.append((f"voice:{rec.id}", dict(env)))
            return _FakeProc(pid=1001)

        def fake_spawn_backend(rec, env):
            self.spawned_calls.append((f"backend:{rec.id}", dict(env)))
            return _FakeProc(pid=1002)

        patcher_v = patch.object(self.mgr, "_spawn_voice", side_effect=fake_spawn_voice)
        patcher_b = patch.object(self.mgr, "_spawn_backend", side_effect=fake_spawn_backend)
        patcher_probe = patch.object(
            self.mgr,
            "_probe_voice_status",
            AsyncMock(return_value={"teamspeak_connected": True, "state": "STATE_IDLE", "now_playing_title": ""}),
        )
        patcher_auth = patch.object(
            bot_manager,
            "_fetch_default_auth_status",
            AsyncMock(side_effect=lambda _url, _cookie: dict(self.auth_state)),
        )
        for p in (patcher_v, patcher_b, patcher_probe, patcher_auth):
            p.start()
            self.addCleanup(p.stop)

        app = create_manager_app(manager=self.mgr, serve_web=True, web_dist_dir=self.root / "web" / "dist")
        self.client = TestClient(app)

    def test_auth_and_csrf_enforced_on_manager_endpoints(self):
        # Capabilities & servers.json are public
        self.assertEqual(200, self.client.get("/api/manager/capabilities").status_code)
        self.assertEqual({"servers": []}, self.client.get("/servers.json").json())

        # Unauthenticated rejected with 401
        self.auth_state = {"authenticated": False, "must_change_password": False}
        self.assertEqual(401, self.client.get("/api/manager/bots").status_code)
        self.assertEqual(401, self.client.post("/api/manager/bots", json={"name": "Bot 2"}).status_code)

        # Authenticated without valid CSRF rejected with 403 on write
        self.auth_state = {"authenticated": True, "must_change_password": False, "csrf_token": "secret-csrf"}
        self.assertEqual(200, self.client.get("/api/manager/bots").status_code)
        self.assertEqual(403, self.client.post("/api/manager/bots", json={"name": "Bot 2"}).status_code)
        self.assertEqual(
            403,
            self.client.post(
                "/api/manager/bots",
                json={"name": "Bot 2"},
                headers={"X-CSRF-Token": "wrong"},
            ).status_code,
        )

    def test_full_bot_lifecycle_isolation_and_servers_catalog(self):
        csrf = {"X-CSRF-Token": "secret-csrf"}

        # Create a Discord bot with quick-connect secret token
        r_create = self.client.post(
            "/api/manager/bots",
            json={
                "id": "squad-2",
                "name": "开黑二号房",
                "driver": "discord",
                "auto_start": True,
                "start_now": True,
                "discord_token": "super-secret-discord-token",
            },
            headers=csrf,
        )
        self.assertEqual(200, r_create.status_code, r_create.text)
        payload = r_create.json()
        self.assertEqual("squad-2", payload["bot"]["id"])
        self.assertEqual("discord", payload["bot"]["driver"])

        # Registry persisted cleanly WITHOUT plaintext secrets
        reg_text = (self.root / "data" / "bots" / "registry.json").read_text(encoding="utf-8")
        self.assertIn("squad-2", reg_text)
        self.assertNotIn("super-secret-discord-token", reg_text)

        # Spawned child env has isolated cookie name + shared NetEase API
        backend_env = next(env for tag, env in self.spawned_calls if tag == "backend:squad-2")
        self.assertEqual("tsbot_admin_session_squad_2", backend_env["TSBOT_SESSION_COOKIE_NAME"])
        self.assertEqual("http://127.0.0.1:3000/", backend_env["TSBOT_NETEASE_API_BASE"])

        # Dynamic /servers.json now lists default + squad-2
        catalog = self.client.get("/servers.json").json()
        self.assertEqual(["default", "squad-2"], [s["id"] for s in catalog["servers"]])

        # Portable SPA route under /s/squad-2/search serves index.html
        spa = self.client.get("/s/squad-2/search")
        self.assertEqual(200, spa.status_code)
        self.assertIn("<html>SPA</html>", spa.text)

        # Rename both default and squad-2
        self.assertEqual(
            200,
            self.client.patch("/api/manager/bots/default", json={"name": "主厅"}, headers=csrf).status_code,
        )
        self.assertEqual(
            200,
            self.client.patch(
                "/api/manager/bots/squad-2",
                json={"name": "开黑房 VIP", "auto_start": False},
                headers=csrf,
            ).status_code,
        )
        self.assertEqual(
            [{"id": "default", "name": "主厅"}, {"id": "squad-2", "name": "开黑房 VIP"}],
            self.client.get("/servers.json").json()["servers"],
        )

        # Stop squad-2 -> proxy returns 503 cleanly
        self.assertEqual(200, self.client.post("/api/manager/bots/squad-2/stop", headers=csrf).status_code)
        self.assertEqual(503, self.client.get("/api/servers/squad-2/voice/status").status_code)
        self.assertEqual(404, self.client.get("/api/servers/unknown-bot/voice/status").status_code)

        # Primary default bot cannot be stopped or deleted
        self.assertEqual(400, self.client.post("/api/manager/bots/default/stop", headers=csrf).status_code)
        self.assertEqual(400, self.client.delete("/api/manager/bots/default", headers=csrf).status_code)

        # Delete squad-2 with purge_data=true removes dir & reverts /servers.json to empty
        r_del = self.client.delete("/api/manager/bots/squad-2?purge_data=true", headers=csrf)
        self.assertEqual(200, r_del.status_code)
        self.assertFalse((self.root / "data" / "bots" / "squad-2").exists())
        self.assertEqual({"servers": []}, self.client.get("/servers.json").json())


class StandaloneBackendManagerFallbackTests(unittest.TestCase):
    def test_standalone_backend_returns_disabled_capabilities_and_404_not_405(self) -> None:
        from backend.main import app as standalone_app

        client = TestClient(standalone_app)
        res = client.get("/manager/capabilities")
        self.assertEqual(200, res.status_code)
        body = res.json()
        self.assertIs(body.get("enabled"), False)
        self.assertEqual("standalone", body.get("mode"))

        # Unknown paths must return 404 (never 405 from a catch-all OPTIONS route)
        missing = client.get("/nonexistent-route-check")
        self.assertEqual(404, missing.status_code)

        # CORS preflight OPTIONS continues to be handled cleanly by CORSMiddleware
        preflight = client.options(
            "/features",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        self.assertEqual(200, preflight.status_code)


class _GzipHandler(BaseHTTPRequestHandler):
    payload = b'{"ok":true,"data":"compressed"}'
    seen_accept_encoding: str | None = None

    def do_GET(self) -> None:
        type(self).seen_accept_encoding = self.headers.get("Accept-Encoding")
        if self.path == "/events":
            body = b"event: hello\ndata: {}\n\n"
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("X-Accel-Buffering", "no")
            self.send_header("Connection", "X-Custom-Hop")
            self.send_header("X-Custom-Hop", "strip-me")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if "gzip" in (self.headers.get("Accept-Encoding") or "").lower():
            body = gzip.compress(self.payload)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(self.payload)))
            self.end_headers()
            self.wfile.write(self.payload)

    def log_message(self, format: str, *args: object) -> None:
        pass


class ProxyResponseEncodingTests(unittest.IsolatedAsyncioTestCase):
    async def test_proxy_preserves_raw_gzip_body_with_matching_header(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), _GzipHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            request = Request({
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "GET",
                "scheme": "http",
                "path": "/compressed",
                "raw_path": b"/compressed",
                "query_string": b"",
                "root_path": "",
                "headers": [(b"accept-encoding", b"gzip")],
                "client": ("127.0.0.1", 50000),
                "server": ("testserver", 80),
            })
            response = await bot_manager._proxy_http_request(
                request,
                f"http://127.0.0.1:{server.server_port}",
                "/compressed",
            )
            raw_body = b"".join([chunk async for chunk in response.body_iterator])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

        self.assertEqual("gzip", response.headers.get("content-encoding"))
        self.assertEqual(_GzipHandler.payload, gzip.decompress(raw_body))

    async def test_proxy_requests_identity_when_client_omits_accept_encoding(self) -> None:
        _GzipHandler.seen_accept_encoding = None
        server = ThreadingHTTPServer(("127.0.0.1", 0), _GzipHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            request = Request({
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "GET",
                "scheme": "http",
                "path": "/plain",
                "raw_path": b"/plain",
                "query_string": b"",
                "root_path": "",
                "headers": [],
                "client": ("127.0.0.1", 50001),
                "server": ("testserver", 80),
            })
            response = await bot_manager._proxy_http_request(
                request,
                f"http://127.0.0.1:{server.server_port}",
                "/plain",
            )
            raw_body = b"".join([chunk async for chunk in response.body_iterator])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

        self.assertEqual("identity", _GzipHandler.seen_accept_encoding)
        self.assertIsNone(response.headers.get("content-encoding"))
        self.assertEqual(_GzipHandler.payload, raw_body)

    async def test_proxy_strips_dynamic_connection_headers_and_dedupes_sse_headers(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", 0), _GzipHandler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            request = Request({
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "GET",
                "scheme": "http",
                "path": "/events",
                "raw_path": b"/events",
                "query_string": b"",
                "root_path": "",
                "headers": [],
                "client": ("127.0.0.1", 50002),
                "server": ("testserver", 80),
            })
            response = await bot_manager._proxy_http_request(
                request,
                f"http://127.0.0.1:{server.server_port}",
                "/events",
            )
            raw_body = b"".join([chunk async for chunk in response.body_iterator])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)

        self.assertEqual(b"event: hello\ndata: {}\n\n", raw_body)
        self.assertIsNone(response.headers.get("x-custom-hop"))
        self.assertEqual(["no-cache"], response.headers.getlist("cache-control"))
        self.assertEqual(["no"], response.headers.getlist("x-accel-buffering"))

    def test_safe_gzip_middleware_bypasses_sse_and_compressed_binary_endpoints(self) -> None:
        from backend.main import _SafeGZipMiddleware

        for bypass_path in (
            "/events",
            "/api/events",
            "/admin/backup/export",
            "/assets/logo",
            "/jellyfin/image/item123",
        ):
            with self.subTest(path=bypass_path):
                self.assertTrue(_SafeGZipMiddleware._should_bypass(bypass_path))

        for compress_path in ("/queue", "/netease/qr/create", "/admin/settings"):
            with self.subTest(path=compress_path):
                self.assertFalse(_SafeGZipMiddleware._should_bypass(compress_path))


if __name__ == "__main__":
    unittest.main()

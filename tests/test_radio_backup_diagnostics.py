"""Tests for Endless Radio Mode, Backup & Restore, Version Check, Diagnostics, and Portable Port Avoidance."""
from __future__ import annotations

import asyncio
import io
import json
import os
from pathlib import Path
import random
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import httpx

from backend.backup import (
    BackupError,
    create_multi_backup_bytes,
    create_single_backup_bytes,
    inspect_backup_bytes,
    restore_extra_bots_from_entries,
    restore_single_backup_bytes,
)
from backend.config import Settings
from backend.diagnostics import _netease_check, _probe_teamspeak_target, _runtime_env_checks
from backend.radio import RadioController, parse_netease_playlist_id
from backend.runtime_config import DEFINITION_BY_KEY
from backend import version as version_mod
from scripts import portable_launcher


class _FakeNetease:
    def __init__(
        self,
        *,
        fm_songs: list[dict] | None = None,
        simi_songs: list[dict] | None = None,
        playlist_songs: list[dict] | None = None,
        search_songs: list[dict] | None = None,
    ) -> None:
        self.fm_songs = fm_songs or []
        self.simi_songs = simi_songs or []
        self.playlist_songs = playlist_songs or []
        self.search_songs = search_songs or []
        self.calls: list[tuple[str, str]] = []

    async def personal_fm(self, cookie: str) -> dict:
        self.calls.append(("personal_fm", cookie))
        return {"code": 200, "data": self.fm_songs}

    async def simi_song(self, song_id: str, cookie: str | None = None) -> dict:
        self.calls.append(("simi_song", song_id))
        return {"code": 200, "songs": self.simi_songs}

    async def playlist_detail(self, playlist_id: str, cookie: str | None = None) -> dict:
        self.calls.append(("playlist_detail", playlist_id))
        return {"code": 200, "playlist": {"tracks": self.playlist_songs}}

    async def search(self, keywords: str, limit: int = 20, offset: int = 0, type_: int = 1) -> dict:
        self.calls.append(("search", keywords))
        return {"code": 200, "result": {"songs": self.search_songs}}


def _song(sid: int, name: str, artist: str = "Tester") -> dict:
    return {
        "id": sid,
        "name": name,
        "ar": [{"name": artist}],
        "al": {"name": "Album", "picUrl": f"http://img.example.com/{sid}.jpg"},
        "dt": 180000,
    }


def _create_sample_tsbot_db(db_path: Path, *, app_name: str = "DemoBot", secret_val: str = "enc-cookie") -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(
            """
            CREATE TABLE admin_credentials (
                id INTEGER PRIMARY KEY,
                username VARCHAR(64) UNIQUE,
                password_hash TEXT NOT NULL,
                must_change_password BOOLEAN NOT NULL DEFAULT 0,
                password_version INTEGER NOT NULL DEFAULT 1,
                created_at DATETIME,
                updated_at DATETIME
            );
            CREATE TABLE admin_sessions (
                id INTEGER PRIMARY KEY,
                token_hash VARCHAR(64) UNIQUE,
                csrf_token VARCHAR(64),
                password_version INTEGER,
                created_at DATETIME,
                expires_at DATETIME
            );
            CREATE TABLE secrets (
                key VARCHAR(64) PRIMARY KEY,
                value TEXT
            );
            CREATE TABLE app_settings (
                key VARCHAR(128) PRIMARY KEY,
                value TEXT,
                updated_at DATETIME
            );
            CREATE TABLE saved_queues (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name VARCHAR(128) UNIQUE,
                description TEXT,
                items_json TEXT,
                item_count INTEGER,
                created_at DATETIME,
                updated_at DATETIME
            );
            CREATE TABLE queue_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sort_rank INTEGER,
                created_at DATETIME,
                track_id VARCHAR(64),
                title VARCHAR(255),
                artist VARCHAR(255),
                album VARCHAR(255),
                duration INTEGER,
                cover_url TEXT,
                source_url TEXT
            );
            """
        )
        conn.execute(
            "INSERT INTO admin_credentials (id, username, password_hash, must_change_password, password_version) VALUES (1, 'admin', 'hash-src', 0, 1)"
        )
        conn.execute(
            "INSERT INTO admin_sessions (id, token_hash, csrf_token, password_version) VALUES (1, 'sess-1', 'csrf-1', 1)"
        )
        conn.execute("INSERT INTO secrets (key, value) VALUES ('netease_cookie', ?)", (secret_val,))
        conn.execute("INSERT INTO app_settings (key, value) VALUES ('web.app_name', ?)", (json.dumps(app_name),))
        conn.execute("INSERT INTO app_settings (key, value) VALUES ('voice.ts3_server_password', ?)", ("enc-pass",))
        conn.execute(
            "INSERT INTO saved_queues (name, description, items_json, item_count) VALUES ('晚安歌单', 'desc', '[]', 0)"
        )
        conn.execute(
            "INSERT INTO queue_items (sort_rank, track_id, title, artist, album, duration, cover_url, source_url) VALUES (1, 'netease:1001', 'Song A', 'Artist A', '', 180000, '', 'http://example.com/a.mp3')"
        )
        conn.commit()
    finally:
        conn.close()


class RadioBackupDiagnosticsTests(unittest.TestCase):
    def test_radio_defaults_disabled(self) -> None:
        cfg = Settings(_env_file=None)
        self.assertFalse(cfg.radio_enabled)
        self.assertIs(DEFINITION_BY_KEY["backend.radio_enabled"].default, False)
        self.assertEqual(DEFINITION_BY_KEY["backend.radio_mode"].default, "similar_song")

    def test_parse_netease_playlist_id(self) -> None:
        self.assertEqual(parse_netease_playlist_id("3778678"), "3778678")
        self.assertEqual(parse_netease_playlist_id("https://music.163.com/#/playlist?id=3778678"), "3778678")
        self.assertEqual(parse_netease_playlist_id("https://y.music.163.com/m/playlist?id=19723756&userid=1"), "19723756")
        self.assertIsNone(parse_netease_playlist_id("not-a-playlist"))

    def test_radio_controller_modes_and_fallbacks(self) -> None:
        ctrl = RadioController(rng=random.Random(42))
        ctrl.record_played("netease:100", "Seed Song", "Seed Artist")

        fake = _FakeNetease(simi_songs=[_song(100, "Seed Song"), _song(201, "Simi One"), _song(202, "Simi Two")])
        picks = asyncio.run(
            ctrl.pick_candidates(
                mode="similar_song",
                fallback_playlist="",
                avoid_repeat_count=30,
                netease=fake,
                cookie=None,
            )
        )
        self.assertTrue(picks)
        self.assertTrue(all(p.source_mode == "similar_song" for p in picks))
        self.assertTrue(all(p.track.song_id != "100" for p in picks))
        self.assertTrue(picks[0].track.cover_url.startswith("https://"))

        # personal_fm falls back to playlist when cookie is missing
        fake2 = _FakeNetease(playlist_songs=[_song(301, "Fallback A"), _song(302, "Fallback B")])
        picks2 = asyncio.run(
            ctrl.pick_candidates(
                mode="personal_fm",
                fallback_playlist="https://music.163.com/#/playlist?id=998877",
                avoid_repeat_count=30,
                netease=fake2,
                cookie=None,
            )
        )
        self.assertTrue(picks2)
        self.assertEqual(picks2[0].source_mode, "playlist")
        self.assertIn(("playlist_detail", "998877"), fake2.calls)

        # playlist mode reuses cache
        picks3 = asyncio.run(
            ctrl.pick_candidates(
                mode="playlist",
                fallback_playlist="998877",
                avoid_repeat_count=30,
                netease=fake2,
                cookie=None,
            )
        )
        self.assertTrue(picks3)
        self.assertEqual(fake2.calls.count(("playlist_detail", "998877")), 1)

    def test_backup_export_inspect_and_full_restore(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            src_data = tmp_path / "src" / "data"
            src_logs = tmp_path / "src" / "logs"
            src_db = src_data / "tsbot.db"
            _create_sample_tsbot_db(src_db, app_name="SourceBot")
            (src_data / ".cookie_key").write_text("my-secret-fernet-key-32-bytes-1234567890=\n", encoding="utf-8")
            src_logs.mkdir(parents=True, exist_ok=True)
            (src_logs / "identity.json").write_text('{"id":"ts-id"}', encoding="utf-8")
            (src_data / "assets").mkdir(parents=True, exist_ok=True)
            (src_data / "assets" / "avatar.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")

            zip_bytes, manifest = create_single_backup_bytes(
                db_path=src_db,
                logs_dir=src_logs,
                include_secrets=True,
                bot_name="SourceBot",
                cookie_key_file=src_data / ".cookie_key",
            )
            self.assertTrue(manifest["include_secrets"])

            inspected = inspect_backup_bytes(zip_bytes)
            self.assertTrue(inspected["valid"])
            self.assertTrue(inspected["has_cookie_key"])
            self.assertEqual(inspected["scope"], "single")

            dst_data = tmp_path / "dst" / "data"
            dst_logs = tmp_path / "dst" / "logs"
            dst_db = dst_data / "tsbot.db"
            _create_sample_tsbot_db(dst_db, app_name="TargetOld")
            result = restore_single_backup_bytes(
                zip_bytes,
                db_path=dst_db,
                logs_dir=dst_logs,
                cookie_key_file=dst_data / ".cookie_key",
            )
            self.assertTrue(result["ok"])
            self.assertTrue(Path(result["pre_restore_backup"]).is_dir())
            self.assertEqual((dst_logs / "identity.json").read_text(encoding="utf-8"), '{"id":"ts-id"}')
            self.assertTrue((dst_data / "assets" / "avatar.png").is_file())

            conn = sqlite3.connect(str(dst_db))
            try:
                app_name = json.loads(
                    conn.execute("SELECT value FROM app_settings WHERE key='web.app_name'").fetchone()[0]
                )
                self.assertEqual(app_name, "SourceBot")
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM admin_sessions").fetchone()[0], 0)
            finally:
                conn.close()

    def test_sanitized_backup_preserves_target_credentials(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            src_db = tmp_path / "src" / "tsbot.db"
            src_logs = tmp_path / "src" / "logs"
            _create_sample_tsbot_db(src_db, app_name="SharedPreset", secret_val="source-secret")
            zip_bytes, _ = create_single_backup_bytes(db_path=src_db, logs_dir=src_logs, include_secrets=False)

            inspected = inspect_backup_bytes(zip_bytes)
            self.assertFalse(inspected["include_secrets"])
            self.assertFalse(inspected["has_cookie_key"])

            dst_db = tmp_path / "dst" / "tsbot.db"
            dst_logs = tmp_path / "dst" / "logs"
            _create_sample_tsbot_db(dst_db, app_name="LocalBot", secret_val="target-keep-secret")
            res = restore_single_backup_bytes(zip_bytes, db_path=dst_db, logs_dir=dst_logs)
            self.assertTrue(res["ok"])
            self.assertFalse(res["relogin_required"])

            conn = sqlite3.connect(str(dst_db))
            try:
                self.assertEqual(
                    json.loads(conn.execute("SELECT value FROM app_settings WHERE key='web.app_name'").fetchone()[0]),
                    "SharedPreset",
                )
                self.assertEqual(
                    conn.execute("SELECT value FROM secrets WHERE key='netease_cookie'").fetchone()[0],
                    "target-keep-secret",
                )
                self.assertEqual(
                    conn.execute("SELECT password_hash FROM admin_credentials WHERE username='admin'").fetchone()[0],
                    "hash-src",
                )
            finally:
                conn.close()

    def test_multi_bot_backup_and_reject_unsafe_archives(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            root = tmp_path / "aio"
            default_db = root / "data" / "tsbot.db"
            default_logs = root / "logs"
            bots_dir = root / "data" / "bots"
            _create_sample_tsbot_db(default_db, app_name="MainBot")
            bot2_db = bots_dir / "bot-two" / "data" / "tsbot.db"
            _create_sample_tsbot_db(bot2_db, app_name="BotTwo")
            (bots_dir / "registry.json").write_text(
                json.dumps(
                    {
                        "bots": [
                            {
                                "id": "bot-two",
                                "name": "二号机",
                                "driver": "discord",
                                "backend_port": 8101,
                                "grpc_port": 50101,
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )

            zip_bytes, manifest = create_multi_backup_bytes(
                default_db_path=default_db,
                default_logs_dir=default_logs,
                default_name="主机器人",
                bots_data_dir=bots_dir,
                bot_records=[{"id": "bot-two", "name": "二号机", "driver": "discord"}],
                include_secrets=True,
            )
            self.assertEqual(manifest["scope"], "multi")
            inspected = inspect_backup_bytes(zip_bytes)
            self.assertTrue(inspected["has_extra_bots"])
            self.assertEqual(inspected["bot_count"], 2)

            target_bots = tmp_path / "target_bots"
            restored = restore_extra_bots_from_entries(
                inspected["_entries"],
                bots_data_dir=target_bots,
                include_secrets=True,
            )
            self.assertEqual(restored, ["bot-two"])
            self.assertTrue((target_bots / "registry.json").is_file())
            self.assertTrue((target_bots / "bot-two" / "data" / "tsbot.db").is_file())

            # Path traversal archive must be rejected
            bad_buf = io.BytesIO()
            with zipfile.ZipFile(bad_buf, "w") as zf:
                zf.writestr("../escape.txt", b"boom")
            with self.assertRaises(BackupError):
                inspect_backup_bytes(bad_buf.getvalue())

            # Tampered SHA-256 must be rejected
            tampered_buf = io.BytesIO()
            with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zin, zipfile.ZipFile(tampered_buf, "w") as zout:
                for info in zin.infolist():
                    data = zin.read(info)
                    if info.filename == "primary/tsbot.db":
                        data = data + b"corrupt"
                    zout.writestr(info.filename, data)
            with self.assertRaises(BackupError):
                inspect_backup_bytes(tampered_buf.getvalue())

    def test_check_latest_release_returns_notes_and_assets(self) -> None:
        version_mod._version_cache = None

        class _FakeResp:
            def raise_for_status(self) -> None:
                return None

            def json(self) -> dict:
                return {
                    "tag_name": "v9.9.9",
                    "name": "TSBot v9.9.9",
                    "html_url": "https://github.com/yichen11818/NeteaseTSBot/releases/tag/v9.9.9",
                    "body": "### Highlights\n- Endless Radio Mode\n- One-click Backup",
                    "published_at": "2026-12-16T10:00:00Z",
                    "prerelease": False,
                    "assets": [
                        {
                            "name": "tsbot-v9.9.9-windows-x64-full.zip",
                            "size": 12345678,
                            "browser_download_url": "https://example.com/full.zip",
                        }
                    ],
                }

        class _FakeClient:
            def __init__(self, *a, **kw) -> None:
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return None

            async def get(self, *a, **kw):
                return _FakeResp()

        with patch.object(version_mod.httpx, "AsyncClient", _FakeClient):
            res = asyncio.run(version_mod.check_latest_release(force=True))
        self.assertTrue(res["reachable"])
        self.assertTrue(res["update_available"])
        self.assertEqual(res["latest_version"], "9.9.9")
        self.assertIn("Endless Radio Mode", res["release_notes"])
        self.assertEqual(res["published_at"], "2026-12-16T10:00:00Z")
        self.assertEqual(len(res["assets"]), 1)
        self.assertIn(res["deployment_mode"], {"aio", "portable", "docker", "source"})

    def test_diagnostics_suggestions_and_port_remap_notice(self) -> None:
        detail, suggestions = asyncio.run(_probe_teamspeak_target("http://bad-host:9987", 9987))
        self.assertIn("格式有误", detail)
        self.assertTrue(suggestions)

        class _ErrClient:
            def __init__(self, *a, **kw) -> None:
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *a):
                return None

            async def get(self, *a, **kw):
                raise httpx.ConnectError("connection refused")

        with patch("backend.diagnostics.httpx.AsyncClient", _ErrClient):
            ncm = asyncio.run(_netease_check("http://127.0.0.1:3000"))
        self.assertEqual(ncm["status"], "warning")
        self.assertTrue(ncm.get("suggestions"))

        with patch.dict(
            os.environ,
            {"TSBOT_PORT_REMAPS": json.dumps([{"service": "Web 控制台", "preferred": 8080, "actual": 8081}], ensure_ascii=False)},
        ):
            env_checks = _runtime_env_checks()
        remap_item = next((c for c in env_checks if c["id"] == "port_remaps"), None)
        self.assertIsNotNone(remap_item)
        self.assertIn("8080 → 8081", remap_item["detail"])

    def test_portable_launcher_auto_avoids_busy_ports(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_path = Path(td)
            (tmp_path / "bin").mkdir(parents=True)
            (tmp_path / "bin" / "voice-service.exe").write_bytes(b"stub")
            (tmp_path / "runtime" / "node").mkdir(parents=True)
            (tmp_path / "runtime" / "node" / "node.exe").write_bytes(b"stub")
            ncm_entry = tmp_path / portable_launcher.NCM_API_RELATIVE_ENTRY
            ncm_entry.parent.mkdir(parents=True)
            ncm_entry.write_text("console.log('ok')\n", encoding="utf-8")

            busy_ports = {8080, 8009, 50051, 3000}
            specs, meta = portable_launcher.build_portable_services(
                tmp_path,
                env={},
                python_exe="python.exe",
                is_windows=True,
                check_ports=True,
                port_checker=lambda _h, p: p not in busy_ports,
            )
            self.assertEqual(meta["port"], "8081")
            self.assertEqual(meta["backend_port"], "8010")
            self.assertEqual(meta["grpc_addr"], "127.0.0.1:50052")
            self.assertEqual(meta["ncm_port"], "3001")
            remaps = json.loads(meta["port_remaps"])
            self.assertEqual(len(remaps), 4)

            backend_spec = next(s for s in specs if s.name == "backend")
            self.assertEqual(backend_spec.env["TSBOT_NETEASE_API_BASE"], "http://127.0.0.1:3001/")
            self.assertEqual(backend_spec.env["TSBOT_VOICE_GRPC_ADDR"], "127.0.0.1:50052")

            tips = portable_launcher.diagnose_service_exit("voice-service", 1, tmp_path, meta)
            self.assertTrue(any("voice-service" in t for t in tips))

    def test_webui_embedded_host_import_hygiene(self) -> None:
        """Guard against imports that break embedded hosts like webspeak-plugin-tsbot (no src/demo & overlay api.ts)."""
        import re

        src_root = Path(__file__).resolve().parent.parent / "web" / "src"
        offenders: list[str] = []
        for path in src_root.rglob("*"):
            if not path.is_file() or path.suffix not in {".ts", ".vue"}:
                continue
            rel = path.relative_to(src_root).as_posix()
            if rel == "api.ts" or rel.startswith("demo/") or rel.endswith(".test.ts"):
                continue
            content = path.read_text(encoding="utf-8", errors="replace")
            if re.search(r"""from\s+['"][^'"]*demo/api['"]|import\(['"][^'"]*demo/api['"]\)""", content):
                offenders.append(f"{rel}: direct demo/api import")
            if re.search(r"""import\s*\{[^}]*\bparseApiErrorMessage\b[^}]*\}\s*from\s*['"]\.\.?/api['"]""", content):
                offenders.append(f"{rel}: imports parseApiErrorMessage from api.ts instead of utils/apiError")
        self.assertEqual(offenders, [])

    def test_radio_disconnect_guard_and_rapid_finish_breaker(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch
        from backend import main as main_mod

        ctrl = RadioController(rng=random.Random(1))
        self.assertTrue(ctrl.can_auto_trigger(min_interval_s=3.0))
        ctrl.mark_picked("101", mode="similar_song", title="Song A")
        self.assertFalse(ctrl.can_auto_trigger(min_interval_s=3.0))
        ctrl.last_triggered_at -= 5.0
        self.assertTrue(ctrl.can_auto_trigger(min_interval_s=3.0))
        ctrl.mark_failure("err")
        ctrl.mark_failure("err")
        ctrl.mark_failure("err")
        self.assertFalse(ctrl.can_auto_trigger(min_interval_s=0.0))

        # Rapid-finish circuit breaker trips after 3 consecutive sub-2s finishes on real tracks,
        # ignores sub-2s finishes when duration < 10s and radio is off, and resets on >= 5s playback.
        main_mod._rapid_finish_timestamps.clear()
        with patch.object(main_mod.settings, "radio_enabled", False):
            self.assertFalse(main_mod._record_rapid_finish_if_needed(0.2, duration_ms=0))
            self.assertFalse(main_mod._record_rapid_finish_if_needed(0.2, duration_ms=0))
            self.assertFalse(main_mod._record_rapid_finish_if_needed(0.2, duration_ms=0))
            self.assertFalse(main_mod._record_rapid_finish_if_needed(0.3, duration_ms=180_000))
            self.assertFalse(main_mod._record_rapid_finish_if_needed(0.3, duration_ms=180_000))
            self.assertTrue(main_mod._record_rapid_finish_if_needed(0.3, duration_ms=180_000))
            self.assertFalse(main_mod._record_rapid_finish_if_needed(6.0, duration_ms=180_000))
            self.assertEqual(len(main_mod._rapid_finish_timestamps), 0)

        # Radio autoplay refuses when TeamSpeak is disconnected.
        main_mod.radio_controller.reset_failures()
        main_mod.radio_controller.last_triggered_at = 0.0
        with (
            patch.object(main_mod.settings, "radio_enabled", True),
            patch.object(main_mod.settings, "netease_enabled", True),
            patch.object(
                main_mod.voice,
                "get_status",
                AsyncMock(return_value=SimpleNamespace(teamspeak_connected=False)),
            ),
        ):
            res = asyncio.run(main_mod._trigger_radio_autoplay(force=False))
            self.assertIsNone(res)
            self.assertEqual(main_mod.radio_controller.consecutive_failures, 1)
            self.assertIn("未连接", main_mod.radio_controller.last_error)
        main_mod.radio_controller.reset_failures()


if __name__ == "__main__":
    unittest.main()

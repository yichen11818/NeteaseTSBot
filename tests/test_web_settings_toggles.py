from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.config import settings
from backend.main import (
    _QueueRecovery,
    _auto_play_continuation_attempt,
    _handle_chat_command,
    _handle_playback_error,
    _public_features_payload,
    _reconcile_levels_service,
    _schedule_ts_description_update,
    _should_remove_played_item,
    app,
)
from backend.models import Base
from backend.runtime_config import (
    DEFINITION_BY_KEY,
    _voice_env,
    initialize_runtime_settings,
    update_settings,
    validate_value,
)
from backend.ts_avatar import prepare_dynamic_cover_avatar

_PNG_HEADER = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
_JPEG_HEADER = b"\xff\xd8\xff\xe0" + b"\x00" * 32


class RuntimeSettingsTogglesTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.session = self.Session()
        with patch("backend.runtime_config.write_voice_config", return_value="rev-init"):
            initialize_runtime_settings(self.session)

    def tearDown(self):
        self.session.close()
        self.engine.dispose()

    def test_all_new_settings_are_registered_with_expected_defaults(self):
        expected_defaults = {
            "voice.ts3_avatar_enabled": True,
            "voice.ts3_dynamic_cover_avatar": False,
            "backend.ts_description_sync_enabled": True,
            "backend.chat_announce_enabled": True,
            "voice.discord_auto_join_enabled": True,
            "voice.discord_voice_status_enabled": True,
            "backend.netease_enabled": True,
            "backend.qqmusic_enabled": True,
            "backend.bilibili_enabled": True,
            "backend.ytdlp_enabled": True,
            "backend.direct_url_enabled": True,
            "backend.local_music_enabled": True,
            "backend.remove_played_from_queue": False,
            "backend.levels_enabled": False,
            "backend.levels_server_id": 1,
            "backend.levels_poll_seconds": 60,
            "backend.levels_thresholds": "{}",
            "backend.levels_protected_groups": "6",
        }
        for key, default in expected_defaults.items():
            self.assertIn(key, DEFINITION_BY_KEY, f"Missing setting {key}")
            self.assertEqual(default, DEFINITION_BY_KEY[key].default, f"Default mismatch for {key}")

    def test_avatar_enabled_toggle_hides_and_restores_avatar_file_without_deleting_asset(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_avatar = Path(tmp) / "teamspeak-avatar"
            fake_avatar.write_bytes(_PNG_HEADER)
            with patch("backend.runtime_config.asset_path", return_value=fake_avatar), \
                 patch("backend.runtime_config.voice_avatar_config_path", return_value=str(fake_avatar)), \
                 patch("backend.runtime_config.write_voice_config", return_value="rev-1"):
                env_on = _voice_env(self.session)
                self.assertEqual("1", env_on["TSBOT_TS3_AVATAR_ENABLED"])
                self.assertEqual(str(fake_avatar), env_on["TSBOT_TS3_AVATAR_FILE"])

                update_settings(self.session, {"voice.ts3_avatar_enabled": False}, apply=True)
                env_off = _voice_env(self.session)
                self.assertEqual("0", env_off["TSBOT_TS3_AVATAR_ENABLED"])
                self.assertEqual("", env_off["TSBOT_TS3_AVATAR_FILE"])
                # File on disk stays intact!
                self.assertTrue(fake_avatar.is_file())

                update_settings(self.session, {"voice.ts3_avatar_enabled": True}, apply=True)
                env_back = _voice_env(self.session)
                self.assertEqual(str(fake_avatar), env_back["TSBOT_TS3_AVATAR_FILE"])

    def test_levels_validation_rejects_bad_thresholds_and_group_lists(self):
        th_def = DEFINITION_BY_KEY["backend.levels_thresholds"]
        self.assertEqual('{"1": 20, "10": 21}', validate_value(th_def, '{"1": 20, "10": 21}'))
        for bad in ("not-json", "[]", '{"0": 20}', '{"-1": 20}', '{"NaN": 20}', '{"1": true}', '{"1": "20"}', '{"1": 0}'):
            with self.assertRaises(ValueError, msg=f"Should reject {bad}"):
                validate_value(th_def, bad)

        pg_def = DEFINITION_BY_KEY["backend.levels_protected_groups"]
        self.assertEqual("6, 7", validate_value(pg_def, "6, 7"))
        with self.assertRaises(ValueError):
            validate_value(pg_def, "6,admin")


class SourceAndBehaviorTogglesHttpTests(unittest.TestCase):
    def test_public_features_exposes_all_source_and_behavior_flags(self):
        with patch.object(settings, "netease_enabled", False), \
             patch.object(settings, "ytdlp_enabled", False), \
             patch.object(settings, "levels_enabled", True), \
             patch.object(settings, "chat_announce_enabled", False):
            features = _public_features_payload()
            self.assertFalse(features["netease_enabled"])
            self.assertFalse(features["ytdlp_enabled"])
            self.assertTrue(features["qqmusic_enabled"])
            self.assertTrue(features["bilibili_enabled"])
            self.assertTrue(features["direct_url_enabled"])
            self.assertTrue(features["local_music_enabled"])
            self.assertTrue(features["levels_enabled"])
            self.assertFalse(features["chat_announce_enabled"])
            self.assertIn("remove_played_from_queue", features)

    def test_disabled_sources_return_403_on_endpoints_and_share_resolve(self):
        client = TestClient(app)
        with patch.object(settings, "netease_enabled", False):
            self.assertEqual(403, client.get("/search", params={"keywords": "test"}).status_code)
            self.assertEqual(403, client.post("/queue/netease", json={"song_id": "1", "title": "t"}).status_code)
            r_prev = client.post("/resolve/share", json={"text": "https://music.163.com/#/song?id=12345", "enqueue": False})
            self.assertEqual(200, r_prev.status_code)
            self.assertFalse(r_prev.json()["matched"])
            r_enq = client.post("/resolve/share", json={"text": "https://music.163.com/#/song?id=12345", "enqueue": True})
            self.assertEqual(403, r_enq.status_code)

        with patch.object(settings, "qqmusic_enabled", False):
            self.assertEqual(403, client.get("/qqmusic/search/songs", params={"keywords": "test"}).status_code)
            self.assertEqual(403, client.post("/queue/qqmusic", json={"song_mid": "abc", "title": "t"}).status_code)

        with patch.object(settings, "bilibili_enabled", False):
            self.assertEqual(403, client.get("/bilibili/search/videos", params={"keywords": "test"}).status_code)
            self.assertEqual(403, client.post("/queue/bilibili", json={"video_id": "BV1xx411c7mD", "title": "t"}).status_code)

        with patch.object(settings, "ytdlp_enabled", False):
            self.assertEqual(403, client.get("/sources/ytdlp/search", params={"keywords": "test"}).status_code)
            self.assertEqual(403, client.post("/queue/ytdlp", json={"url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"}).status_code)

        with patch.object(settings, "direct_url_enabled", False):
            self.assertEqual(403, client.post("/queue/url", json={"url": "https://example.com/a.mp3"}).status_code)

        with patch.object(settings, "local_music_enabled", False):
            self.assertEqual(403, client.get("/sources/local").status_code)
            self.assertEqual(403, client.post("/queue/local", json={"path": "song.mp3"}).status_code)


class DynamicCoverAndBehaviorAsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_prepare_dynamic_cover_avatar_validates_and_replaces_ext(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_file = str(Path(tmp) / "logs" / "voice-service.json")

            async def fetch_png(_url: str) -> bytes:
                return _PNG_HEADER

            p1 = await prepare_dynamic_cover_avatar(
                track_id="netease:1",
                cover_url="https://p1.music.126.net/cover.png",
                voice_config_file=cfg_file,
                repo_root=Path(tmp),
                fetcher=fetch_png,
            )
            self.assertIsNotNone(p1)
            assert p1 is not None
            self.assertEqual(".png", p1.suffix)
            self.assertTrue(p1.is_file())

            async def fetch_jpg(_url: str) -> bytes:
                return _JPEG_HEADER

            p2 = await prepare_dynamic_cover_avatar(
                track_id="netease:2",
                cover_url="https://p1.music.126.net/cover.jpg",
                voice_config_file=cfg_file,
                repo_root=Path(tmp),
                fetcher=fetch_jpg,
            )
            self.assertIsNotNone(p2)
            assert p2 is not None
            self.assertEqual(".jpg", p2.suffix)
            self.assertTrue(p2.is_file())
            self.assertFalse(p1.exists(), "Stale alternate-extension cover should be cleaned up")

            # Non-image payload (SVG/HTML) is rejected cleanly
            async def fetch_svg(_url: str) -> bytes:
                return b"<svg><script>alert(1)</script></svg>"

            p_bad = await prepare_dynamic_cover_avatar(
                track_id="netease:3",
                cover_url="https://example.com/evil.svg",
                voice_config_file=cfg_file,
                repo_root=Path(tmp),
                fetcher=fetch_svg,
            )
            self.assertIsNone(p_bad)

    async def test_ts_description_sync_and_chat_announce_toggles(self):
        with patch.object(settings, "ts_description_sync_enabled", False), \
             patch("backend.main.asyncio.create_task") as mock_create:
            _schedule_ts_description_update()
            mock_create.assert_not_called()

        fake_voice = SimpleNamespace(send_notice=AsyncMock())
        with patch("backend.main.voice", fake_voice), \
             patch.object(settings, "chat_announce_enabled", False), \
             patch("backend.main._take_now_playing_if_match", AsyncMock(return_value=7)), \
             patch("backend.main._delete_queue_item", AsyncMock(return_value=0)), \
             patch("backend.main._continue_auto_play", AsyncMock()):
            await _handle_playback_error("https://audio.example/bad.mp3")
            fake_voice.send_notice.assert_not_awaited()

        # Direct chat command reply still responds even when automated broadcasts are off,
        # and disabled source gives clear message in chat.
        with patch("backend.main.voice", fake_voice), \
             patch.object(settings, "chat_announce_enabled", False), \
             patch.object(settings, "ytdlp_enabled", False):
            await _handle_chat_command("Alice", "!yt hello", target_mode=2)
            fake_voice.send_notice.assert_awaited_once()
            self.assertIn("未启用", fake_voice.send_notice.await_args.args[0])

    async def test_reconcile_levels_service_starts_and_stops_cleanly(self):
        started = MagicMock()

        class FakeLevelService:
            def __init__(self, _s):
                pass

            async def run(self):
                started()
                await __import__("asyncio").sleep(60)

        with patch.object(settings, "levels_enabled", True), \
             patch("backend.levels.LevelService", FakeLevelService):
            await _reconcile_levels_service()
            await __import__("asyncio").sleep(0)
            started.assert_called_once()

        with patch.object(settings, "levels_enabled", False):
            await _reconcile_levels_service()

    async def test_remove_played_from_queue_respects_repeat_modes(self):
        import backend.main as main_mod

        with patch.object(main_mod, "_repeat_mode", "once"):
            with patch.object(settings, "remove_played_from_queue", False):
                self.assertFalse(_should_remove_played_item())
            with patch.object(settings, "remove_played_from_queue", True):
                self.assertTrue(_should_remove_played_item())

        with patch.object(settings, "remove_played_from_queue", True):
            with patch.object(main_mod, "_repeat_mode", "all"):
                self.assertFalse(_should_remove_played_item())
            with patch.object(main_mod, "_repeat_mode", "one"):
                self.assertFalse(_should_remove_played_item())
            with patch.object(main_mod, "_repeat_mode", "none"):
                self.assertTrue(_should_remove_played_item())

        # End-to-end continuation hook deletes finished item only when enabled in non-loop mode
        delete_mock = AsyncMock(return_value=10)
        next_mock = AsyncMock(return_value=True)
        with patch.object(main_mod, "_repeat_mode", "once"), \
             patch.object(settings, "remove_played_from_queue", True), \
             patch.object(main_mod, "_delete_queue_item", delete_mock), \
             patch.object(main_mod, "_auto_play_next_from_queue", next_mock):
            rec = _QueueRecovery()
            ok = await _auto_play_continuation_attempt(42, repeat_finished=True, recovery=rec)
            self.assertTrue(ok)
            delete_mock.assert_awaited_once_with(42)
            self.assertEqual((42, 10), rec.removed_cursor)

        delete_mock.reset_mock()
        with patch.object(main_mod, "_repeat_mode", "all"), \
             patch.object(settings, "remove_played_from_queue", True), \
             patch.object(main_mod, "_delete_queue_item", delete_mock), \
             patch.object(main_mod, "_auto_play_next_from_queue", next_mock):
            rec = _QueueRecovery()
            await _auto_play_continuation_attempt(42, repeat_finished=True, recovery=rec)
            delete_mock.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()

import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from backend.chat_commands import (
    DEFAULT_COMMAND_SPECS,
    VALID_FX_PRESETS,
    build_command_catalog,
    format_dynamic_help,
    is_command_enabled,
    normalize_command_overrides,
    normalize_fx_preset,
    parse_chat_message,
    parse_prefix_list,
    validate_command_overrides,
)
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.models import Base
from backend.main import app, _handle_chat_command, get_session
from backend.runtime_config import initialize_runtime_settings
from backend.config import settings


class ChatCommandsParserTests(unittest.TestCase):
    def test_default_parsing_preserves_backward_compatibility(self):
        self.assertEqual(("play", "周杰伦"), parse_chat_message("play 周杰伦"))
        self.assertEqual(("play", "周杰伦"), parse_chat_message("!play 周杰伦"))
        self.assertEqual(("play", "周杰伦"), parse_chat_message("！播放 周杰伦"))
        self.assertEqual(("skip", ""), parse_chat_message("切歌"))
        self.assertEqual(("fx", "nightcore"), parse_chat_message("!fx nightcore"))
        self.assertEqual((None, ""), parse_chat_message("hello world"))

    def test_require_prefix_blocks_bare_messages(self):
        self.assertEqual((None, ""), parse_chat_message("play 周杰伦", require_prefix=True))
        self.assertEqual(("play", "周杰伦"), parse_chat_message("!play 周杰伦", require_prefix=True))
        self.assertEqual(("play", "周杰伦"), parse_chat_message(".play 周杰伦", prefix="!,.", require_prefix=True))
        self.assertEqual((None, ""), parse_chat_message("/play 周杰伦", prefix="!,.", require_prefix=True))

    def test_multi_prefix_matches_longest_first(self):
        self.assertEqual(["!!", "!"], parse_prefix_list("!,!!"))
        self.assertEqual(("play", "test"), parse_chat_message("!!play test", prefix="!,!!", require_prefix=True))

    def test_custom_aliases_and_disabled_command(self):
        overrides = validate_command_overrides({
            "play": {"enabled": True, "aliases": ["sing", "唱歌"]},
            "skip": {"enabled": False, "aliases": ["skip"]},
        })
        self.assertEqual(("play", "稻香"), parse_chat_message("唱歌 稻香", overrides=overrides))
        self.assertEqual((None, ""), parse_chat_message("play 稻香", overrides=overrides))
        self.assertEqual((None, ""), parse_chat_message("skip", overrides=overrides))
        self.assertFalse(is_command_enabled("skip", overrides))
        self.assertTrue(is_command_enabled("play", overrides))

    def test_duplicate_alias_collision_is_rejected(self):
        with self.assertRaises(ValueError):
            validate_command_overrides({
                "play": {"enabled": True, "aliases": ["go"]},
                "add": {"enabled": True, "aliases": ["GO"]},
            })

    def test_disabled_command_alias_does_not_collide_with_enabled_command(self):
        overrides = validate_command_overrides({
            "add": {"enabled": False, "aliases": ["add", "点歌"]},
            "play": {"enabled": True, "aliases": ["play", "点歌"]},
        })
        self.assertEqual(("play", "晴天"), parse_chat_message("点歌 晴天", overrides=overrides))

    def test_dynamic_help_reflects_custom_prefix_and_disabled_commands(self):
        overrides = validate_command_overrides({
            "play": {"enabled": True, "aliases": ["go", "唱"]},
            "fx": {"enabled": False},
        })
        help_text = format_dynamic_help(prefix=".,/", require_prefix=True, overrides=overrides)
        self.assertIn("prefix: . / / (required)", help_text)
        self.assertIn("go|唱", help_text)
        self.assertNotIn("fx|音效", help_text)

    def test_fx_preset_normalization(self):
        for preset in VALID_FX_PRESETS:
            self.assertEqual(preset, normalize_fx_preset(preset))
        self.assertEqual("nightcore", normalize_fx_preset("NC"))
        self.assertEqual("slowed_reverb", normalize_fx_preset("慢放"))
        self.assertEqual("none", normalize_fx_preset("纯净"))
        self.assertIsNone(normalize_fx_preset("unknown_fx"))


class ChatCommandsRuntimeAndApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_internal_ui_button_and_slash_dispatch(self):
        fake_voice = SimpleNamespace(
            get_status=AsyncMock(return_value=SimpleNamespace(state="STATE_PLAYING", volume_percent=80, now_playing_title="Song")),
            set_volume=AsyncMock(),
            pause=AsyncMock(),
            resume=AsyncMock(),
            send_notice=AsyncMock(),
            set_audio_fx=AsyncMock(),
            get_audio_fx=AsyncMock(return_value=SimpleNamespace(pan=0.0, width=1.0, swap_lr=False, bass_db=0.0, reverb_mix=0.0, preset="nightcore")),
        )
        with patch("backend.main.voice", fake_voice), patch.object(settings, "chat_command_overrides", "{}"), patch.object(settings, "chat_command_require_prefix", True):
            # Internal UI volume up
            await _handle_chat_command("Alice", "ui:vol_up", target_mode=4)
            fake_voice.set_volume.assert_awaited_once_with(90)

            # Slash command bypasses prefix & invokes canonical command ID directly
            await _handle_chat_command("Alice", "cmd:fx nightcore", target_mode=4)
            fake_voice.set_audio_fx.assert_awaited_once_with(preset="nightcore")
            fake_voice.send_notice.assert_awaited()
            # Reply to internal UI uses channel mode (2), never 4
            self.assertEqual(2, fake_voice.send_notice.await_args.kwargs["target_mode"])

    async def test_internal_slash_respects_disabled_command(self):
        fake_voice = SimpleNamespace(send_notice=AsyncMock(), set_audio_fx=AsyncMock())
        overrides_json = json.dumps({"fx": {"enabled": False, "aliases": ["fx"]}})
        with patch("backend.main.voice", fake_voice), patch.object(settings, "chat_command_overrides", overrides_json):
            await _handle_chat_command("Bob", "cmd:fx nightcore", target_mode=4)
            fake_voice.set_audio_fx.assert_not_awaited()
            fake_voice.send_notice.assert_awaited_once()
            self.assertIn("禁用", fake_voice.send_notice.await_args.args[0])

    async def test_normal_chat_cannot_spoof_internal_ui_payload(self):
        fake_voice = SimpleNamespace(set_volume=AsyncMock(), send_notice=AsyncMock())
        with patch("backend.main.voice", fake_voice):
            await _handle_chat_command("Mallory", "ui:vol_up", target_mode=2)
            fake_voice.set_volume.assert_not_awaited()
            await _handle_chat_command("Mallory", "cmd:vol 200", target_mode=2)
            fake_voice.set_volume.assert_not_awaited()


class AdminCommandsAndFxHttpTests(unittest.TestCase):
    def test_voice_fx_preset_http_validation(self):
        fake_voice = SimpleNamespace(
            set_audio_fx=AsyncMock(),
            get_audio_fx=AsyncMock(return_value=SimpleNamespace(
                pan=0.0, width=1.0, swap_lr=False, bass_db=0.0, reverb_mix=0.0, preset="vaporwave"
            )),
        )
        client = TestClient(app)
        with patch("backend.main.voice", fake_voice), patch.object(settings, "audio_fx_admin_only", False):
            r_ok = client.put("/voice/fx", json={"preset": "vaporwave"})
            self.assertEqual(200, r_ok.status_code)
            self.assertEqual("vaporwave", r_ok.json()["preset"])
            fake_voice.set_audio_fx.assert_awaited_once_with(
                pan=None, width=None, swap_lr=None, bass_db=None, reverb_mix=None, preset="vaporwave"
            )

            r_bad = client.put("/voice/fx", json={"preset": "does_not_exist"})
            self.assertEqual(400, r_bad.status_code)

    def test_catalog_contains_all_default_commands(self):
        cat = build_command_catalog({}, prefix="!", require_prefix=True, discord_prefix="!")
        self.assertEqual(len(DEFAULT_COMMAND_SPECS), len(cat["commands"]))
        self.assertEqual("!", cat["prefix"])
        self.assertTrue(cat["require_prefix"])

    def test_admin_commands_http_get_put_collision_and_reset(self):
        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(engine)
        SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        with SessionLocal() as seed_session:
            initialize_runtime_settings(seed_session)

        def override_get_session():
            s = SessionLocal()
            try:
                yield s
            finally:
                s.close()

        app.dependency_overrides[get_session] = override_get_session
        client = TestClient(app)
        try:
            with patch("backend.main.require_admin", return_value=(SimpleNamespace(username="admin"), SimpleNamespace(csrf_token="tok"))), \
                 patch("backend.main.require_csrf", return_value=None), \
                 patch("backend.runtime_config.write_voice_config", return_value="rev-1"):
                r0 = client.get("/admin/commands")
                self.assertEqual(200, r0.status_code)
                data0 = r0.json()
                self.assertEqual(len(DEFAULT_COMMAND_SPECS), len(data0["commands"]))

                # Reject alias collision
                r_col = client.put("/admin/commands", json={
                    "commands": {
                        "play": {"enabled": True, "aliases": ["dup"]},
                        "add": {"enabled": True, "aliases": ["DUP"]},
                    }
                })
                self.assertEqual(422, r_col.status_code)

                # Update prefix + discord_prefix + aliases + disable fx
                r1 = client.put("/admin/commands", json={
                    "prefix": "!,.",
                    "require_prefix": True,
                    "discord_prefix": ".",
                    "commands": {
                        "play": {"enabled": True, "aliases": ["sing", "点唱"]},
                        "fx": {"enabled": False, "aliases": ["fx"]},
                    },
                })
                self.assertEqual(200, r1.status_code)
                d1 = r1.json()
                self.assertTrue(d1["ok"])
                self.assertEqual("!,.", d1["prefix"])
                self.assertEqual(".", d1["discord_prefix"])
                self.assertIn("voice", d1["restart_required"])
                self.assertTrue(d1["require_prefix"])
                by_id = {c["id"]: c for c in d1["commands"]}
                self.assertEqual(["sing", "点唱"], by_id["play"]["aliases"])
                self.assertTrue(by_id["play"]["customized"])
                self.assertFalse(by_id["fx"]["enabled"])

                # Reset restores defaults including discord_prefix="!"
                r2 = client.put("/admin/commands", json={"reset": True})
                self.assertEqual(200, r2.status_code)
                d2 = r2.json()
                self.assertEqual("", d2["prefix"])
                self.assertEqual("!", d2["discord_prefix"])
                self.assertFalse(d2["require_prefix"])
                by_id2 = {c["id"]: c for c in d2["commands"]}
                self.assertTrue(by_id2["fx"]["enabled"])
                self.assertFalse(by_id2["play"]["customized"])
        finally:
            app.dependency_overrides.pop(get_session, None)
            engine.dispose()


if __name__ == "__main__":
    unittest.main()

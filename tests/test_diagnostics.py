import json
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch

from fastapi import HTTPException
import httpx

from backend import diagnostics, main


class DeploymentDiagnosticsTests(unittest.IsolatedAsyncioTestCase):
    async def test_offline_voice_is_not_reported_as_a_teamspeak_connection(self):
        voice = SimpleNamespace(get_status=AsyncMock(side_effect=RuntimeError("password=private")))
        checks = await diagnostics._voice_checks(voice, "")
        self.assertEqual("error", checks[0]["status"])
        self.assertEqual("warning", checks[1]["status"])
        self.assertNotIn("private", json.dumps(checks))

    async def test_older_voice_and_unapplied_revisions_do_not_report_ready(self):
        voice = SimpleNamespace(get_status=AsyncMock(return_value=SimpleNamespace(config_revision="old")))
        checks = await diagnostics._voice_checks(voice, "new")
        self.assertEqual("warning", next(item for item in checks if item["id"] == "teamspeak")["status"])
        self.assertEqual("warning", next(item for item in checks if item["id"] == "voice_config")["status"])

    async def test_report_requires_real_teamspeak_state_but_not_optional_netease(self):
        voice = SimpleNamespace(get_status=AsyncMock(return_value=SimpleNamespace(config_revision="current", teamspeak_connected=True)))
        with (
            patch.object(diagnostics, "settings_payload", return_value={"apply_pending": False}),
            patch.object(diagnostics, "get_value", return_value="http://music.invalid"),
            patch.object(diagnostics, "voice_config_revision", return_value="current"),
            patch.object(diagnostics, "_netease_check", AsyncMock(return_value=diagnostics._check("netease", "Music", "warning", "Unavailable", required=False))),
        ):
            result = await diagnostics.run_diagnostics(Mock(), voice)
            self.assertTrue(result["ready"])
            voice.get_status.return_value.teamspeak_connected = False
            result = await diagnostics.run_diagnostics(Mock(), voice)
            self.assertFalse(result["ready"])

    async def test_music_check_rejects_html_arbitrary_json_and_redirects(self):
        for status_code, data in [(200, {}), (200, {"code": 401, "data": {}}), (302, {"code": 200, "data": {}})]:
            client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(status_code, json=data)))
            with patch.object(diagnostics.httpx, "AsyncClient", return_value=client):
                result = await diagnostics._netease_check("http://user:private@music.invalid")
            self.assertEqual("warning", result["status"])
            self.assertNotIn("private", json.dumps(result))

    async def test_music_check_accepts_expected_api_response(self):
        client = httpx.AsyncClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"code": 200, "data": {"showKeyword": "music"}})))
        with patch.object(diagnostics.httpx, "AsyncClient", return_value=client):
            result = await diagnostics._netease_check("http://music.invalid")
        self.assertEqual("success", result["status"])

    async def test_diagnostics_requires_admin_before_probing_services(self):
        with (
            patch.object(main, "require_admin", side_effect=HTTPException(status_code=401)),
            patch.object(main, "run_diagnostics", AsyncMock()) as probe,
        ):
            with self.assertRaises(HTTPException):
                await main.admin_diagnostics(Mock(), Mock())
            probe.assert_not_awaited()

    async def test_teamspeak_banned_error_produces_targeted_ban_diagnosis(self):
        voice = SimpleNamespace(
            get_status=AsyncMock(
                return_value=SimpleNamespace(
                    config_revision="rev1",
                    teamspeak_connected=False,
                    connection_error="ts3 event error: Server refused connection: ConnectFailedBanned",
                )
            )
        )
        checks = await diagnostics._voice_checks(voice, "rev1", driver="teamspeak", ts_host="47.113.188.213", ts_port=9987)
        ts_check = next(item for item in checks if item["id"] == "teamspeak")
        self.assertEqual("error", ts_check["status"])
        self.assertIn("封禁", ts_check["detail"])
        self.assertIn("ConnectFailedBanned", ts_check["detail"])
        self.assertIn("封禁列表", ts_check["action"])
        self.assertTrue(any("封禁列表" in step for step in ts_check.get("suggestions", [])))

    async def test_teamspeak_ban_and_kick_attribution_is_preserved_and_sanitized(self):
        ban_voice = SimpleNamespace(
            get_status=AsyncMock(
                return_value=SimpleNamespace(
                    config_revision="rev1",
                    teamspeak_connected=False,
                    connection_error=(
                        "ts3 event error: Server refused connection: ConnectFailedBanned "
                        "(by=AdminAlice uid=abcDEF123= bantime=permanent reason=挂机清理 password=secret123 47.113.188.213)"
                    ),
                )
            )
        )
        ban_checks = await diagnostics._voice_checks(ban_voice, "rev1", driver="teamspeak")
        ban_check = next(item for item in ban_checks if item["id"] == "teamspeak")
        self.assertEqual("error", ban_check["status"])
        self.assertIn("封禁", ban_check["detail"])
        self.assertIn("by=AdminAlice", ban_check["detail"])
        self.assertIn("uid=abcDEF123=", ban_check["detail"])
        self.assertIn("bantime=permanent", ban_check["detail"])
        self.assertIn("reason=挂机清理", ban_check["detail"])
        self.assertNotIn("secret123", ban_check["detail"])
        self.assertNotIn("47.113.188.213", ban_check["detail"])

        kick_voice = SimpleNamespace(
            get_status=AsyncMock(
                return_value=SimpleNamespace(
                    config_revision="rev1",
                    teamspeak_connected=False,
                    connection_error="ts3 kicked from server (KickServer): by=ModBob uid=xyz987= reason=临时维护",
                )
            )
        )
        kick_checks = await diagnostics._voice_checks(kick_voice, "rev1", driver="teamspeak")
        kick_check = next(item for item in kick_checks if item["id"] == "teamspeak")
        self.assertEqual("error", kick_check["status"])
        self.assertIn("踢出", kick_check["detail"])
        self.assertIn("by=ModBob", kick_check["detail"])
        self.assertIn("uid=xyz987=", kick_check["detail"])
        self.assertIn("reason=临时维护", kick_check["detail"])

    async def test_teamspeak_common_refusal_codes_map_to_specific_guidance(self):
        cases = [
            ("ServerInvalidPassword", "服务器加入密码不正确"),
            ("ChannelInvalidPassword", "频道密码不正确"),
            ("ClientTooManyClonesConnected", "同时在线连接数达到上限"),
            ("ServerMaxClientsReached", "人数已满"),
            ("ChannelInvalidId", "目标频道无效或不存在"),
            ("ClientNicknameInUse", "昵称已被占用"),
            ("ConnectFailedSecurityLevel", "安全等级未达到服务器要求"),
        ]
        for code, expected_zh in cases:
            with self.subTest(code=code):
                voice = SimpleNamespace(
                    get_status=AsyncMock(
                        return_value=SimpleNamespace(
                            config_revision="",
                            teamspeak_connected=False,
                            connection_error=f"Server refused connection: {code}",
                        )
                    )
                )
                checks = await diagnostics._voice_checks(voice, "", driver="teamspeak")
                ts_check = next(item for item in checks if item["id"] == "teamspeak")
                self.assertEqual("error", ts_check["status"])
                self.assertIn(expected_zh, ts_check["detail"])

    async def test_unknown_connection_error_is_sanitized_and_preserves_loopback(self):
        raw = (
            "connect failed to 47.113.188.213:9987 password=supersecret "
            "Bearer abcdefghijklmnopqrstuvwxyz123456 from 127.0.0.1"
        )
        sanitized = diagnostics.sanitize_connection_error(raw)
        self.assertNotIn("47.113.188.213", sanitized)
        self.assertNotIn("supersecret", sanitized)
        self.assertNotIn("abcdefghijklmnopqrstuvwxyz123456", sanitized)
        self.assertIn("<redacted-ip>", sanitized)
        self.assertIn("127.0.0.1", sanitized)

        voice = SimpleNamespace(
            get_status=AsyncMock(
                return_value=SimpleNamespace(
                    config_revision="",
                    teamspeak_connected=False,
                    connection_error=raw,
                )
            )
        )
        checks = await diagnostics._voice_checks(voice, "", driver="teamspeak", ts_host="127.0.0.1", ts_port=9987)
        ts_check = next(item for item in checks if item["id"] == "teamspeak")
        self.assertIn("最近一次连接报错：", ts_check["detail"])
        self.assertNotIn("47.113.188.213", json.dumps(ts_check, ensure_ascii=False))
        self.assertNotIn("supersecret", json.dumps(ts_check, ensure_ascii=False))

    async def test_discord_connection_errors_map_to_specific_guidance(self):
        cases = [
            ("Discord Bot Token is not configured", "尚未填写 Discord Bot Token"),
            ("LoginFailure: Improper token has been passed.", "Bot Token 无效"),
            ("PrivilegedIntentsRequired: Shard ID None is requesting privileged intents", "Privileged Intents"),
            ("Forbidden: 403 Missing Permissions", "权限不足"),
            ("NotFound: 404 Unknown Channel", "不存在或不可见"),
            ("ClientConnectorError: Cannot connect to host discord.com:443", "无法连接到 Discord 服务器"),
        ]
        for err, expected_zh in cases:
            with self.subTest(err=err):
                voice = SimpleNamespace(
                    get_status=AsyncMock(
                        return_value=SimpleNamespace(
                            config_revision="",
                            teamspeak_connected=False,
                            connection_error=err,
                        )
                    )
                )
                checks = await diagnostics._voice_checks(voice, "", driver="discord")
                dc_check = next(item for item in checks if item["id"] == "teamspeak")
                self.assertEqual("error", dc_check["status"])
                self.assertIn(expected_zh, dc_check["detail"])

    async def test_test_tone_includes_sanitized_connection_error_when_offline(self):
        fake_voice = SimpleNamespace(
            get_status=AsyncMock(
                return_value=SimpleNamespace(
                    teamspeak_connected=False,
                    connection_error="Server refused connection: ConnectFailedBanned (47.113.188.213)",
                )
            )
        )
        with (
            patch.object(main, "require_admin", return_value=(Mock(), Mock())),
            patch.object(main, "require_csrf", return_value=None),
            patch.object(main, "voice", fake_voice),
        ):
            with self.assertRaises(HTTPException) as ctx:
                await main.admin_diagnostics_test_tone(Mock(), Mock())
        self.assertEqual(400, ctx.exception.status_code)
        self.assertIn("ConnectFailedBanned", str(ctx.exception.detail))
        self.assertNotIn("47.113.188.213", str(ctx.exception.detail))


if __name__ == "__main__":
    unittest.main()

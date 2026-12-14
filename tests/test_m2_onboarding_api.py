from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, patch
import wave

from fastapi import HTTPException

from backend import diagnostics, main, version


class M2OnboardingApiTests(unittest.IsolatedAsyncioTestCase):
    def test_ensure_test_tone_wav_generates_valid_3s_stereo_pcm(self):
        with tempfile.TemporaryDirectory() as tmp:
            wav_path = Path(tmp) / "tone.wav"
            out = version.ensure_test_tone_wav(wav_path)
            self.assertEqual(wav_path, out)
            self.assertTrue(out.is_file())
            with wave.open(str(out), "rb") as wf:
                self.assertEqual(2, wf.getnchannels())
                self.assertEqual(48000, wf.getframerate())
                self.assertEqual(2, wf.getsampwidth())
                self.assertAlmostEqual(3.0, wf.getnframes() / wf.getframerate(), places=2)

    def test_semver_comparison(self):
        self.assertTrue(version.is_newer_version("1.5.0", "1.4.1"))
        self.assertTrue(version.is_newer_version("v2.0.0", "1.4.1"))
        self.assertFalse(version.is_newer_version("1.4.1", "1.4.1"))
        self.assertFalse(version.is_newer_version("1.4.0", "1.4.1"))
        self.assertFalse(version.is_newer_version("not-a-version", "1.4.1"))

    def test_sanitize_diagnostic_text_scrubs_credentials(self):
        raw = "http://admin:s3cr3t@10.0.0.1:3000/ music_u=abcdef123 token:my-secret-token"
        cleaned = diagnostics.sanitize_diagnostic_text(raw)
        self.assertNotIn("s3cr3t", cleaned)
        self.assertNotIn("abcdef123", cleaned)
        self.assertNotIn("my-secret-token", cleaned)

    async def test_sanitized_diagnostics_report_builds_safe_markdown(self):
        voice = Mock()
        voice.get_status = AsyncMock(return_value=Mock(config_revision="r1", teamspeak_connected=True))
        with (
            patch.object(diagnostics, "settings_payload", return_value={"apply_pending": False}),
            patch.object(diagnostics, "get_value", side_effect=["http://ncm-api:3000/", "teamspeak"]),
            patch.object(diagnostics, "voice_config_revision", return_value="r1"),
            patch.object(
                diagnostics,
                "_netease_check",
                AsyncMock(return_value=diagnostics._check("netease", "网易云 API（可选）", "success", "OK", required=False)),
            ),
        ):
            report = await diagnostics.build_sanitized_diagnostics_report(Mock(), voice)
        self.assertTrue(report["ready"])
        self.assertEqual("teamspeak", report["driver"])
        self.assertIn("NeteaseTSBot Sanitized Diagnostics Report", report["markdown"])
        self.assertIn(f"`v{version.APP_VERSION}`", report["markdown"])
        self.assertIn("intentionally omitted", report["markdown"])

    async def test_test_tone_endpoint_plays_generated_wav_when_connected(self):
        voice_mock = Mock()
        voice_mock.get_status = AsyncMock(return_value=Mock(teamspeak_connected=True))
        voice_mock.play = AsyncMock()
        with (
            patch.object(main, "require_admin", return_value=(Mock(), Mock())),
            patch.object(main, "require_csrf", return_value=None),
            patch.object(main, "voice", voice_mock),
            tempfile.TemporaryDirectory() as tmp,
            patch.object(main, "REPO_ROOT", Path(tmp)),
        ):
            res = await main.admin_diagnostics_test_tone(Mock(), Mock())
        self.assertTrue(res["ok"])
        self.assertEqual(3.0, res["duration_s"])
        voice_mock.play.assert_awaited_once()
        args, kwargs = voice_mock.play.call_args
        self.assertTrue(str(args[0]).endswith("tsbot_test_tone.wav"))
        self.assertEqual("admin_test_tone", kwargs["requested_by"])

    async def test_test_tone_endpoint_rejects_when_voice_disconnected(self):
        voice_mock = Mock()
        voice_mock.get_status = AsyncMock(return_value=Mock(teamspeak_connected=False))
        voice_mock.play = AsyncMock()
        with (
            patch.object(main, "require_admin", return_value=(Mock(), Mock())),
            patch.object(main, "require_csrf", return_value=None),
            patch.object(main, "voice", voice_mock),
        ):
            with self.assertRaises(HTTPException) as ctx:
                await main.admin_diagnostics_test_tone(Mock(), Mock())
        self.assertEqual(400, ctx.exception.status_code)
        voice_mock.play.assert_not_awaited()

    async def test_version_check_offline_fallback(self):
        version._version_cache = None
        client = AsyncMock()
        client.__aenter__.return_value = client
        client.get = AsyncMock(side_effect=RuntimeError("offline"))
        with patch.object(version.httpx, "AsyncClient", return_value=client):
            res = await version.check_latest_release(force=True)
        self.assertFalse(res["reachable"])
        self.assertFalse(res["update_available"])
        self.assertEqual(version.APP_VERSION, res["current_version"])


if __name__ == "__main__":
    unittest.main()

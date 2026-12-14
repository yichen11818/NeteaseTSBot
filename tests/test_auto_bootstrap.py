from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import yaml

from backend import bootstrap
from backend.config import Settings, settings
from backend.crypto import decrypt_text, encrypt_text
from backend.db import Base
from backend.models import AppSetting, Secret


ROOT = Path(__file__).resolve().parents[1]


class AutoBootstrapTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self._orig_cookie_key = settings.cookie_key
        self._orig_netease_base = settings.netease_api_base
        self._orig_netease_enabled = settings.netease_enabled
        self._orig_source = bootstrap._cookie_key_source
        self._orig_file = bootstrap._cookie_key_file_used

    def tearDown(self) -> None:
        settings.cookie_key = self._orig_cookie_key
        settings.netease_api_base = self._orig_netease_base
        settings.netease_enabled = self._orig_netease_enabled
        bootstrap._cookie_key_source = self._orig_source
        bootstrap._cookie_key_file_used = self._orig_file

    def _memory_session(self):
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        return sessionmaker(bind=engine)()

    def test_default_netease_api_base_is_localhost(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TSBOT_NETEASE_API_BASE", None)
            fresh = Settings(_env_file=None)
            self.assertEqual("http://127.0.0.1:3000/", fresh.netease_api_base)

    def test_auto_generates_and_reloads_cookie_key_for_file_sqlite(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "data" / "tsbot.db"
            key_path = Path(tmp) / "data" / ".cookie_key"
            session = self._memory_session()
            try:
                settings.cookie_key = "replace_with_a_long_random_key"
                with patch.dict(os.environ, {"DATABASE_URL": f"sqlite:///{db_path.as_posix()}"}, clear=False):
                    os.environ.pop("TSBOT_COOKIE_KEY_FILE", None)
                    generated = bootstrap.ensure_persisted_cookie_key(session)
                    self.assertEqual(64, len(generated))
                    self.assertTrue(key_path.is_file())
                    self.assertEqual(generated, key_path.read_text(encoding="utf-8").strip())
                    self.assertEqual("auto_file", bootstrap.get_cookie_key_source())
                    self.assertEqual(generated, settings.cookie_key)

                    # Simulate process restart with placeholder env again
                    settings.cookie_key = "dev-cookie-key"
                    reloaded = bootstrap.ensure_persisted_cookie_key(session)
                    self.assertEqual(generated, reloaded)
                    self.assertEqual("auto_file", bootstrap.get_cookie_key_source())
            finally:
                session.close()

    def test_explicit_cookie_key_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            key_path = Path(tmp) / ".cookie_key"
            settings.cookie_key = "my-custom-production-secret-key"
            with patch.dict(os.environ, {"TSBOT_COOKIE_KEY_FILE": str(key_path)}, clear=False):
                resolved = bootstrap.ensure_persisted_cookie_key(None)
            self.assertEqual("my-custom-production-secret-key", resolved)
            self.assertEqual("env", bootstrap.get_cookie_key_source())
            self.assertFalse(key_path.exists())

    def test_legacy_db_with_placeholder_encrypted_secret_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            key_path = Path(tmp) / ".cookie_key"
            session = self._memory_session()
            try:
                settings.cookie_key = "dev-cookie-key"
                cipher = encrypt_text("MUSIC_U=legacy_token")
                session.add(Secret(key="netease_cookie", value=cipher))
                session.commit()

                with patch.dict(os.environ, {"TSBOT_COOKIE_KEY_FILE": str(key_path)}, clear=False):
                    kept = bootstrap.ensure_persisted_cookie_key(session)

                self.assertEqual("dev-cookie-key", kept)
                self.assertEqual("placeholder", bootstrap.get_cookie_key_source())
                self.assertFalse(key_path.exists())
                # Existing ciphertext must remain readable!
                self.assertEqual("MUSIC_U=legacy_token", decrypt_text(cipher))
            finally:
                session.close()

    def test_legacy_db_with_placeholder_encrypted_app_setting_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            key_path = Path(tmp) / ".cookie_key"
            session = self._memory_session()
            try:
                settings.cookie_key = "replace_with_a_long_random_key"
                cipher = encrypt_text('"secret-ts-password"')
                session.add(AppSetting(key="voice.ts3_server_password", value=cipher))
                session.commit()

                with patch.dict(os.environ, {"TSBOT_COOKIE_KEY_FILE": str(key_path)}, clear=False):
                    kept = bootstrap.ensure_persisted_cookie_key(session)

                self.assertEqual("replace_with_a_long_random_key", kept)
                self.assertFalse(key_path.exists())
                self.assertEqual('"secret-ts-password"', decrypt_text(cipher))
            finally:
                session.close()

    def test_in_memory_sqlite_does_not_create_key_file(self):
        settings.cookie_key = "dev-cookie-key"
        with patch.dict(os.environ, {"DATABASE_URL": "sqlite:///:memory:"}, clear=False):
            os.environ.pop("TSBOT_COOKIE_KEY_FILE", None)
            self.assertIsNone(bootstrap.resolve_cookie_key_path())
            res = bootstrap.ensure_persisted_cookie_key(None)
            self.assertEqual("dev-cookie-key", res)

    async def test_probe_docker_ncm_api_detects_bundled_service(self):
        settings.netease_enabled = True
        settings.netease_api_base = "http://127.0.0.1:3000/"
        with (
            patch.dict(os.environ, {}, clear=False),
            patch.object(bootstrap, "_can_resolve_host", return_value=True),
            patch.object(
                bootstrap,
                "_is_valid_ncm_api",
                AsyncMock(side_effect=lambda url, **kw: url.startswith("http://ncm-api:3000")),
            ),
        ):
            os.environ.pop("TSBOT_NETEASE_API_BASE", None)
            detected = await bootstrap.probe_docker_ncm_api()
        self.assertEqual("http://ncm-api:3000/", detected)

    async def test_probe_docker_ncm_api_skips_when_custom_url_configured(self):
        settings.netease_enabled = True
        settings.netease_api_base = "https://music-api.example.com/"
        with patch.object(bootstrap, "_can_resolve_host", return_value=True) as dns_mock:
            detected = await bootstrap.probe_docker_ncm_api()
        self.assertIsNone(detected)
        dns_mock.assert_not_called()

    async def test_probe_docker_ncm_api_skips_when_localhost_already_healthy(self):
        settings.netease_enabled = True
        settings.netease_api_base = "http://127.0.0.1:3000/"
        with (
            patch.dict(os.environ, {}, clear=False),
            patch.object(bootstrap, "_can_resolve_host", return_value=True),
            patch.object(bootstrap, "_is_valid_ncm_api", AsyncMock(return_value=True)),
        ):
            os.environ.pop("TSBOT_NETEASE_API_BASE", None)
            detected = await bootstrap.probe_docker_ncm_api()
        self.assertIsNone(detected)

    def test_prebuilt_compose_ncm_api_uses_enhanced_image_and_clears_proxy_env(self):
        compose = yaml.safe_load((ROOT / "docker-compose.prebuilt.yml").read_text(encoding="utf-8"))
        ncm = compose["services"]["ncm-api"]
        self.assertIn("moefurina/neteasecloudmusicapi:latest", ncm["image"])
        env = ncm["environment"]
        for var in ("http_proxy", "https_proxy", "no_proxy", "HTTP_PROXY", "HTTPS_PROXY", "NO_PROXY"):
            self.assertIn(var, env)
            self.assertEqual("", env[var])


if __name__ == "__main__":
    unittest.main()

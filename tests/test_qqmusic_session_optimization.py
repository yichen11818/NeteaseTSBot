"""QQ Music managed session resilience: merge, race guard, code parsing, persistence."""
import asyncio
import json
import unittest
from unittest.mock import AsyncMock, Mock, patch

import httpx

from backend import main
from backend.qqmusic import QQMusicClient
from backend.qqmusic_session import (
    QQCredential,
    QQManagedSession,
    QQOAuthRefreshClient,
    parse_qq_credential,
)

NOW = 1_700_000_000.0


def _transport(payload, status: int = 200):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status, json=payload)

    real_client = httpx.AsyncClient
    factory = lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs)
    return patch("backend.qqmusic_session.httpx.AsyncClient", side_effect=factory)


class CredentialMergeTests(unittest.TestCase):
    def test_same_account_keeps_refresh_key_when_response_omits_it(self):
        previous = QQCredential(
            musicid=1001,
            musickey="Q_H_L_old",
            refresh_key="rk_old",
            openid="oid",
            access_token="at",
            refresh_token="rt",
        )
        merged = parse_qq_credential({"musicid": 1001, "musickey": "Q_H_L_new"}, previous)
        self.assertIsNotNone(merged)
        self.assertEqual("Q_H_L_new", merged.musickey)
        self.assertEqual("rk_old", merged.refresh_key)
        self.assertEqual("oid", merged.openid)
        self.assertEqual("at", merged.access_token)
        self.assertEqual("rt", merged.refresh_token)

    def test_other_account_does_not_inherit_renewal_material(self):
        previous = QQCredential(
            musicid=1001,
            musickey="Q_H_L_old",
            refresh_key="rk_old",
            openid="oid",
            access_token="at",
            refresh_token="rt",
        )
        other = parse_qq_credential({"musicid": 2002, "musickey": "Q_H_L_other"}, previous)
        self.assertIsNotNone(other)
        self.assertEqual("", other.refresh_key)
        self.assertEqual("", other.openid)
        self.assertEqual("", other.access_token)
        self.assertEqual("", other.refresh_token)

    def test_rotation_uses_new_refresh_key(self):
        previous = QQCredential(musicid=1001, musickey="Q_H_L_old", refresh_key="rk_old")
        merged = parse_qq_credential(
            {"musicid": 1001, "musickey": "Q_H_L_new", "refresh_key": "rk_new"}, previous
        )
        self.assertEqual("rk_new", merged.refresh_key)


class MusicuCodeParsingTests(unittest.IsolatedAsyncioTestCase):
    async def test_string_outer_zero_with_inner_error_is_rejected(self):
        client = QQOAuthRefreshClient()
        cred = QQCredential(
            musicid=1001,
            musickey="Q_H_L_old",
            refresh_key="rk",
            openid="oid",
            access_token="at",
            refresh_token="rt",
        )
        payload = {"code": "0", "req_0": {"code": 1000, "data": {"errMsg": "not login"}}}
        with _transport(payload):
            status, next_cred = await client.refresh(cred)
        self.assertEqual("reauth_required", status)
        self.assertIsNone(next_cred)

    async def test_outer_error_is_not_hidden_by_inner_zero(self):
        client = QQOAuthRefreshClient()
        payload = {"code": 1000, "req_0": {"code": 0, "data": {"musickey": "Q_H_L_x"}}}
        with _transport(payload):
            code, _data, _cookies = await client._musicu(
                "music.login.LoginServer", "Login", {"loginMode": 2}, None
            )
        self.assertEqual(1000, code)

    async def test_malformed_json_maps_to_upstream_error(self):
        client = QQOAuthRefreshClient()
        cred = QQCredential(musicid=1001, musickey="Q_H_L_old", refresh_key="rk")

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, content=b"<html>gateway error</html>")

        real_client = httpx.AsyncClient
        factory = lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs)
        with patch("backend.qqmusic_session.httpx.AsyncClient", side_effect=factory):
            status, next_cred = await client.refresh(cred)
        self.assertEqual("upstream_error", status)
        self.assertIsNone(next_cred)

    async def test_rate_limit_status_code_is_classified(self):
        client = QQOAuthRefreshClient()
        cred = QQCredential(musicid=1001, musickey="Q_H_L_old", refresh_key="rk")
        with _transport({}, status=429):
            status, _ = await client.refresh(cred)
        self.assertEqual("rate_limited", status)

    async def test_refresh_rejects_credential_for_another_account(self):
        client = QQOAuthRefreshClient()
        cred = QQCredential(
            musicid=1001,
            musickey="Q_H_L_old",
            refresh_key="rk",
            openid="oid",
            access_token="at",
            refresh_token="rt",
        )
        payload = {
            "code": 0,
            "req_0": {"code": 0, "data": {"musicid": 2002, "musickey": "Q_H_L_other", "refresh_key": "rk2"}},
        }
        with _transport(payload):
            status, next_cred = await client.refresh(cred)
        self.assertEqual("upstream_error", status)
        self.assertIsNone(next_cred)

    async def test_refresh_success_keeps_refresh_key_when_server_omits_it(self):
        client = QQOAuthRefreshClient()
        cred = QQCredential(
            musicid=1001,
            musickey="Q_H_L_old",
            refresh_key="rk_old",
            openid="oid",
            access_token="at",
            refresh_token="rt",
        )
        payload = {
            "code": 0,
            "req_0": {
                "code": 0,
                "data": {
                    "musicid": 1001,
                    "musickey": "Q_H_L_new",
                    "musickeyCreateTime": int(NOW),
                    "keyExpiresIn": 259200,
                },
            },
        }
        with _transport(payload):
            status, next_cred = await client.refresh(cred)
        self.assertEqual("refreshed", status)
        self.assertEqual("Q_H_L_new", next_cred.musickey)
        self.assertEqual("rk_old", next_cred.refresh_key)
        self.assertEqual(int(NOW) + 259200, next_cred.expiry_timestamp())


class ManagedSessionResilienceTests(unittest.IsolatedAsyncioTestCase):
    async def test_manual_cookie_during_inflight_refresh_is_not_overwritten(self):
        started = asyncio.Event()
        release = asyncio.Event()

        class SlowClient:
            async def refresh(self, credential):
                started.set()
                await release.wait()
                return "refreshed", QQCredential(
                    musicid=credential.musicid, musickey="Q_H_L_NEW", refresh_key="rk2"
                )

        session = QQManagedSession(
            refresh_client=SlowClient(), now_fn=lambda: NOW, auto_renew_enabled=False
        )
        session.apply_credential(
            QQCredential(
                musicid=1001,
                musickey="Q_H_L_old",
                refresh_key="rk1",
                musickey_create_time=int(NOW),
                key_expires_in=259200,
            )
        )

        task = asyncio.create_task(session.refresh_now())
        await started.wait()
        session.apply_manual_cookie("uin=2002; qm_keyst=MANUAL")
        release.set()
        result = await task

        self.assertFalse(result["ok"])
        self.assertEqual("superseded", result["result"])
        self.assertIsNone(session._credential)
        self.assertEqual("uin=2002; qm_keyst=MANUAL", session._cookie)
        self.assertEqual("cookie_only", result["session"]["renewal_status"])

    async def test_scheduled_refresh_is_not_rewritten_by_stale_result(self):
        session = QQManagedSession(now_fn=lambda: NOW, auto_renew_enabled=False)
        session.apply_credential(
            QQCredential(
                musicid=1001,
                musickey="Q_H_L_old",
                refresh_key="rk1",
                musickey_create_time=int(NOW),
                key_expires_in=259200,
            )
        )
        self.assertEqual("disabled", session.status_payload()["renewal_status"])
        session.set_auto_renew_enabled(True)
        self.assertEqual("scheduled", session.status_payload()["renewal_status"])
        session.stop()

    def test_failures_and_backoff_survive_load_state(self):
        session = QQManagedSession(now_fn=lambda: NOW, auto_renew_enabled=True)
        session.load_state(
            {
                "version": 1,
                "cookie": "uin=1001; qm_keyst=Q_H_L_old",
                "credential": {
                    "musicid": 1001,
                    "musickey": "Q_H_L_old",
                    "refresh_key": "rk",
                    "musickeyCreateTime": int(NOW) - 10,
                    "keyExpiresIn": 259200,
                },
                "reauth_required": False,
                "authorized_at": NOW - 10,
                "last_refresh_at": NOW - 10,
                "last_error": "retry",
                "failures": 2,
            }
        )
        status = session.status_payload()
        self.assertEqual(2, status["failures"])
        self.assertEqual("retrying", status["renewal_status"])
        # 2nd failure → second backoff entry (1800s)
        self.assertAlmostEqual(NOW + 1800, session._next_refresh_at, delta=1)
        self.assertEqual(2, session.export_state()["failures"])

    def test_status_payload_reports_musickey_expiry(self):
        session = QQManagedSession(now_fn=lambda: NOW, auto_renew_enabled=False)
        credential = QQCredential(
            musicid=1001,
            musickey="Q_H_L_x",
            refresh_key="rk",
            musickey_create_time=int(NOW) - 200,
            key_expires_in=300,
        )
        session._credential = credential
        session._cookie = credential.playback_cookie()
        status = session.status_payload()
        self.assertFalse(status["expired"])
        self.assertTrue(status["expires_at"].startswith("2023-11-14T22:15:00"))

        session._credential = QQCredential(
            musicid=1001,
            musickey="Q_H_L_x",
            refresh_key="rk",
            musickey_create_time=int(NOW) - 400,
            key_expires_in=300,
        )
        self.assertTrue(session.status_payload()["expired"])


class QQMusicClientLoginStateTests(unittest.IsolatedAsyncioTestCase):
    async def test_login_check_uses_login_only_endpoint_and_inner_code(self):
        client = QQMusicClient()
        client.set_cookie("uin=12345; qqmusic_key=fixture-key")
        with patch.object(
            client, "_post", AsyncMock(return_value={"code": 0, "req_0": {"code": 1000}})
        ) as post:
            result = await client.refresh_login()
        self.assertFalse(result["success"])
        self.assertEqual("登录状态已失效", result["message"])
        body = json.loads(post.await_args.args[1])
        self.assertEqual("music.UserInfo.userInfoServer", body["req_0"]["module"])
        self.assertEqual("GetLoginUserInfo", body["req_0"]["method"])
        self.assertEqual("fixture-key", body["comm"]["authst"])

    async def test_login_check_success_requires_inner_zero(self):
        client = QQMusicClient()
        client.set_cookie("uin=12345; qqmusic_key=fixture-key")
        with patch.object(
            client,
            "_post",
            AsyncMock(return_value={"code": 0, "req_0": {"code": 0, "data": {"nick": "fixture"}}}),
        ):
            result = await client.refresh_login()
        self.assertTrue(result["success"])
        self.assertEqual("登录状态有效", result["message"])

    async def test_unexpected_inner_code_is_not_reported_as_logged_in(self):
        client = QQMusicClient()
        client.set_cookie("uin=12345; qqmusic_key=fixture-key")
        with patch.object(
            client, "_post", AsyncMock(return_value={"code": 0, "req_0": {"code": 500003}})
        ):
            result = await client.refresh_login()
        self.assertFalse(result["success"])


class QQManagedSessionPersistenceTests(unittest.TestCase):
    def test_persisting_empty_session_clears_both_secrets(self):
        with (
            patch.object(main, "new_session", return_value=Mock()),
            patch.object(main, "_set_secret") as set_secret,
            patch.object(main, "_delete_secret") as delete_secret,
        ):
            main._persist_qq_managed_session_state(
                {"version": 1, "cookie": "", "credential": None}
            )
        set_secret.assert_not_called()
        deleted = [call.args[1] for call in delete_secret.call_args_list]
        self.assertIn("qqmusic_managed_session", deleted)
        self.assertIn("qqmusic_cookie", deleted)

    def test_managed_record_with_empty_cookie_does_not_revive_legacy_secret(self):
        managed = QQManagedSession(auto_renew_enabled=False)
        record = {"version": 1, "cookie": "", "credential": None}

        def fake_secret(_session, name):
            if name == "qqmusic_managed_session":
                return json.dumps(record)
            if name == "qqmusic_cookie":
                return "uin=2002; qm_keyst=stale-legacy-cookie"
            return ""

        with (
            patch.object(main, "new_session", return_value=Mock()),
            patch.object(main, "_get_secret_or_none", side_effect=fake_secret),
            patch.object(main, "qq_managed_session", managed),
            patch.object(main.qqmusic, "set_cookie") as set_cookie,
        ):
            main._load_persisted_provider_sessions()
        set_cookie.assert_not_called()

    def test_legacy_cookie_still_loads_when_no_managed_record_exists(self):
        managed = QQManagedSession(auto_renew_enabled=False)

        def fake_secret(_session, name):
            if name == "qqmusic_cookie":
                return "uin=2002; qm_keyst=legacy-cookie"
            return ""

        with (
            patch.object(main, "new_session", return_value=Mock()),
            patch.object(main, "_get_secret_or_none", side_effect=fake_secret),
            patch.object(main, "qq_managed_session", managed),
            patch.object(main.qqmusic, "set_cookie") as set_cookie,
        ):
            main._load_persisted_provider_sessions()
        set_cookie.assert_called_once_with("uin=2002; qm_keyst=legacy-cookie")


if __name__ == "__main__":
    unittest.main()

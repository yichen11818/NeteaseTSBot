from __future__ import annotations

import asyncio
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
import tempfile
import threading
import time
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend import bilibili_collections, main
from backend.auth import SESSION_COOKIE, create_session
from backend.bilibili_cache import prune_audio_cache
from backend.db import Base
from backend.jellyfin import (
    JellyfinClient,
    JellyfinConfig,
    JellyfinError,
    MAX_IMAGE_PROXY_BYTES,
    build_stream_url,
    has_api_key_param,
    validate_jellyfin_id,
    validate_jellyfin_tag,
)
from backend.kugou import KugouClient, KugouError, map_kugou_playlist, map_kugou_song
from backend.models import AdminCredential, HistoryItem, QueueItem, Secret, beijing_now
from backend.qqmusic_session import QQCredential, QQManagedSession
from backend.runtime_config import _voice_env, initialize_runtime_settings, update_settings
from backend.saved_queues import extract_saved_queue_items, save_current_queue
from backend.song_ref import (
    _is_allowed_short_link_url,
    find_share_short_link,
    parse_song_ref,
    resolve_share_short_link,
    resolve_share_text,
)
from backend.universal_sources import UniversalSourceError, validate_http_url
from backend.upload_media import MediaProbe, UploadMediaError, UploadMediaManager, parse_ffmpeg_probe
from backend.voice_client import VoiceStatus
from scripts.multi_server_config import Deployment, Server
from scripts.multi_server_render import render_nginx


ROOT = Path(__file__).resolve().parents[1]


def _make_memory_sessions():
    engine = create_engine(
        "sqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    return engine, sessionmaker(bind=engine)


class JellyfinSecurityAndHardeningTests(unittest.IsolatedAsyncioTestCase):
    def test_jellyfin_id_and_tag_validation(self) -> None:
        self.assertEqual(validate_jellyfin_id("abc_123-XYZ"), "abc_123-XYZ")
        self.assertEqual(validate_jellyfin_tag("tag.1_2-3"), "tag.1_2-3")
        for bad_id in ("", "../Users", "abc/def", "abc?api_key=1", "abc def", "a" * 129):
            with self.subTest(bad_id=bad_id):
                with self.assertRaises(JellyfinError) as ctx:
                    validate_jellyfin_id(bad_id)
                self.assertEqual(ctx.exception.status_code, 400)
                with self.assertRaises(JellyfinError):
                    build_stream_url("http://jf:8096", "tok", bad_id)
        for bad_tag in ("../evil", "a/b", "a?b=1", "a" * 129):
            with self.subTest(bad_tag=bad_tag):
                with self.assertRaises(JellyfinError) as ctx:
                    validate_jellyfin_tag(bad_tag)
                self.assertEqual(ctx.exception.status_code, 400)

    async def test_jellyfin_fetch_image_rejects_svg_and_oversized_and_retries_401(self) -> None:
        client = JellyfinClient()
        client.configure(
            JellyfinConfig(
                enabled=True,
                server_url="http://jf.example:8096",
                auth_mode="userpass",
                username="alice",
                password="pw",
            )
        )
        client._token = "stale-tok"
        client._user_id = "uid-1"

        class FakeStreamResp:
            def __init__(self, status_code: int, headers: dict[str, str], chunks: list[bytes]) -> None:
                self.status_code = status_code
                self.headers = headers
                self._chunks = chunks

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            def raise_for_status(self) -> None:
                if self.status_code >= 400:
                    req = httpx.Request("GET", "http://jf.example:8096/Items/item1/Images/Primary")
                    resp = httpx.Response(self.status_code, request=req)
                    raise httpx.HTTPStatusError("err", request=req, response=resp)

            async def aiter_bytes(self):
                for c in self._chunks:
                    yield c

        # 1) Reject SVG XSS with 502
        svg_resp = FakeStreamResp(200, {"content-type": "image/svg+xml"}, [b"<svg onload=alert(1)/>"])
        fake_http = MagicMock()
        fake_http.__aenter__ = AsyncMock(return_value=fake_http)
        fake_http.__aexit__ = AsyncMock(return_value=False)
        fake_http.stream = MagicMock(return_value=svg_resp)
        with patch("backend.jellyfin.httpx.AsyncClient", return_value=fake_http):
            with self.assertRaises(JellyfinError) as ctx:
                await client.fetch_image("item1")
        self.assertEqual(ctx.exception.status_code, 502)

        # 2) Reject oversized image (> 10 MiB) with 502
        huge_resp = FakeStreamResp(
            200,
            {"content-type": "image/png"},
            [b"x" * (MAX_IMAGE_PROXY_BYTES // 2 + 1), b"y" * (MAX_IMAGE_PROXY_BYTES // 2 + 1)],
        )
        fake_http.stream = MagicMock(return_value=huge_resp)
        with patch("backend.jellyfin.httpx.AsyncClient", return_value=fake_http):
            with self.assertRaises(JellyfinError) as ctx:
                await client.fetch_image("item1")
        self.assertEqual(ctx.exception.status_code, 502)

        # 3) 401 retry in userpass mode re-authenticates once and succeeds
        responses = [
            FakeStreamResp(401, {}, []),
            FakeStreamResp(200, {"content-type": "image/png; charset=binary"}, [b"\x89PNG\r\n"]),
        ]
        fake_http.stream = MagicMock(side_effect=responses)
        auth_resp = MagicMock()
        auth_resp.raise_for_status = MagicMock()
        auth_resp.json = MagicMock(return_value={"AccessToken": "fresh-tok", "User": {"Id": "uid-1"}})
        fake_http.post = AsyncMock(return_value=auth_resp)

        with patch("backend.jellyfin.httpx.AsyncClient", return_value=fake_http):
            data, ct = await client.fetch_image("item1", tag="v1")
        self.assertEqual(data, b"\x89PNG\r\n")
        self.assertEqual(ct, "image/png")
        self.assertEqual(client._token, "fresh-tok")
        self.assertEqual(fake_http.post.await_count, 1)

    async def test_jellyfin_concurrent_401_reauthenticates_only_once(self) -> None:
        client = JellyfinClient()
        client.configure(
            JellyfinConfig(
                enabled=True,
                server_url="http://jf.example:8096",
                auth_mode="userpass",
                username="alice",
                password="pw",
            )
        )
        client._token = "expired-tok"
        client._user_id = "uid-1"

        auth_calls = 0

        async def fake_post(url, json=None, headers=None):
            nonlocal auth_calls
            auth_calls += 1
            await asyncio.sleep(0.02)
            resp = MagicMock()
            resp.raise_for_status = MagicMock()
            resp.json = MagicMock(return_value={"AccessToken": f"new-tok-{auth_calls}", "User": {"Id": "uid-1"}})
            return resp

        async def fake_request(method, url, params=None, json=None, headers=None):
            tok = (headers or {}).get("X-Emby-Token")
            resp = MagicMock()
            if tok == "expired-tok":
                resp.status_code = 401
                resp.content = b""
                return resp
            resp.status_code = 200
            resp.content = b'{"ok":true}'
            resp.raise_for_status = MagicMock()
            resp.json = MagicMock(return_value={"ok": True, "tok": tok})
            return resp

        fake_http = MagicMock()
        fake_http.__aenter__ = AsyncMock(return_value=fake_http)
        fake_http.__aexit__ = AsyncMock(return_value=False)
        fake_http.post = AsyncMock(side_effect=fake_post)
        fake_http.request = AsyncMock(side_effect=fake_request)

        with patch("backend.jellyfin.httpx.AsyncClient", return_value=fake_http):
            r1, r2, r3 = await asyncio.gather(
                client._request("GET", "/Items"),
                client._request("GET", "/Items"),
                client._request("GET", "/Items"),
            )

        self.assertEqual(auth_calls, 1)
        self.assertEqual(r1["tok"], "new-tok-1")
        self.assertEqual(r2["tok"], "new-tok-1")
        self.assertEqual(r3["tok"], "new-tok-1")

    async def test_jellyfin_api_key_and_upload_path_never_leaked_in_db_or_serializers(self) -> None:
        engine, sessions = _make_memory_sessions()
        self.addCleanup(engine.dispose)

        secret_stream_url = "http://jf.internal:8096/Audio/track123/stream?static=true&api_key=SUPER_SECRET_KEY"
        play_mock = AsyncMock()

        with ExitStack() as stack:
            stack.enter_context(patch.object(main, "new_session", sessions))
            stack.enter_context(patch.object(main.voice, "play", play_mock))
            stack.enter_context(patch.object(main.jellyfin, "get_song_url", AsyncMock(return_value=secret_stream_url)))
            stack.enter_context(patch.object(main.jellyfin, "report_track_start", AsyncMock()))
            stack.enter_context(patch.object(main.jellyfin, "report_track_stop", AsyncMock()))
            stack.enter_context(patch.object(main.jellyfin, "_cfg", JellyfinConfig(enabled=True, server_url="http://jf.internal:8096")))
            stack.enter_context(patch.object(main, "_schedule_ts_description_update", lambda: None))

            with sessions() as session:
                q_jf = QueueItem(track_id="jellyfin:track123", title="JF Song", artist="JF Artist", source_url="")
                session.add(q_jf)
                session.commit()
                jf_qid = int(q_jf.id)

            await main._play_queue_item_internal(jf_qid, requested_by="test")

            # Authenticated URL passed ONLY to voice.play(...)
            play_mock.assert_awaited_once()
            self.assertEqual(play_mock.await_args.kwargs["source_url"], secret_stream_url)

            # DB rows must NOT contain api_key
            with sessions() as session:
                db_q = session.get(QueueItem, jf_qid)
                self.assertEqual(db_q.source_url, "")
                hist = session.query(HistoryItem).first()
                self.assertIsNotNone(hist)
                self.assertEqual(hist.source_url, "")
                self.assertNotIn("SUPER_SECRET_KEY", str(hist.source_url))

                # Even if legacy rows had api_key= or upload path, serializers & saved_queues redact them
                legacy_q = QueueItem(track_id="jellyfin:old1", title="Old", artist="A", source_url=secret_stream_url)
                legacy_up = QueueItem(track_id="upload:deadbeef", title="Up", artist="本地上传", source_url="/secret/server/path/a.mp3")
                session.add_all([legacy_q, legacy_up])
                session.commit()

                self.assertEqual(main._serialize_queue_item(legacy_q)["source_url"], "")
                self.assertEqual(main._serialize_queue_item(legacy_up)["source_url"], "")

                legacy_h_jf = HistoryItem(track_id="jellyfin:old1", title="Old", artist="A", source_url=secret_stream_url, requested_by="t")
                legacy_h_up = HistoryItem(track_id="upload:deadbeef", title="Up", artist="本地上传", source_url="/secret/server/path/a.mp3", requested_by="t")
                session.add_all([legacy_h_jf, legacy_h_up])
                session.commit()
                self.assertEqual(main._serialize_history_item(legacy_h_jf)["source_url"], "")
                self.assertEqual(main._serialize_history_item(legacy_h_up)["source_url"], "")

                saved = save_current_queue(session, name="jf-clean")
                for entry in saved["items"]:
                    self.assertNotIn("SUPER_SECRET_KEY", entry["source_url"])
                    self.assertFalse(entry["track_id"].startswith("upload:"))

            # voice_status() must blank now_playing_source_url for jellyfin & api_key URLs
            fake_st = VoiceStatus(
                state="STATE_PLAYING",
                now_playing_title="JF Song",
                now_playing_source_url=secret_stream_url,
                volume_percent=100,
                teamspeak_connected=True,
            )
            with patch.object(main.voice, "get_status", AsyncMock(return_value=fake_st)):
                st_payload = await main.voice_status()
            self.assertEqual(st_payload["now_playing_source_url"], "")
            self.assertNotIn("SUPER_SECRET_KEY", str(st_payload))

            await main._set_now_playing_queue_item(None)


class SongRefSSRFAndYouTubeTests(unittest.IsolatedAsyncioTestCase):
    async def test_ssrf_short_link_bypass_rejected(self) -> None:
        bad_inputs = [
            "http://127.0.0.1:8080/evil?next=http://b23.tv/AbCd123",
            "http://163cn.tv@127.0.0.1/AbCd123",
            "http://163cn.tv.attacker.com/AbCd123",
            "http://b23.tv:8080/AbCd123",
            "http://169.254.169.254/latest/meta-data",
            "file:///etc/passwd",
        ]
        fetch_called = False

        async def should_not_fetch(url: str):
            nonlocal fetch_called
            fetch_called = True
            return 302, "https://music.163.com/song?id=1"

        for bad in bad_inputs:
            with self.subTest(bad=bad):
                self.assertFalse(_is_allowed_short_link_url(bad))
                self.assertIsNone(find_share_short_link(bad))
                self.assertIsNone(await resolve_share_short_link(bad, fetcher=should_not_fetch))
        self.assertFalse(fetch_called)

        # Redirect to private/loopback/metadata IP must be rejected
        for evil_target in (
            "http://127.0.0.1/admin",
            "http://169.254.169.254/latest/meta-data/",
            "http://localhost:8009/health",
        ):
            async def redirect_to_evil(url: str, target=evil_target):
                return 302, target

            with self.subTest(evil_target=evil_target):
                self.assertIsNone(
                    await resolve_share_short_link("http://163cn.tv/AbCd123", fetcher=redirect_to_evil)
                )

        # DNS resolving short-link host to private IP must abort before fetching
        private_dns = [(2, 1, 6, "", ("10.0.0.1", 80))]
        with patch("backend.universal_sources.socket.getaddrinfo", return_value=private_dns):
            res = await resolve_share_short_link("http://163cn.tv/AbCd123", fetcher=should_not_fetch)
        self.assertIsNone(res)
        self.assertFalse(fetch_called)

    async def test_youtube_single_video_and_clean_url_extraction(self) -> None:
        for raw, expected_id in (
            ("看这个视频 https://www.youtube.com/watch?v=dQw4w9WgXcQ 太棒了", "dQw4w9WgXcQ"),
            ("分享音乐 https://music.youtube.com/watch?v=aBcDeFgHiJk 推荐", "aBcDeFgHiJk"),
            ("短链 https://youtu.be/1234567890a?si=xyz 听听", "1234567890a"),
        ):
            with self.subTest(raw=raw):
                ref = parse_song_ref(raw)
                self.assertIsNotNone(ref)
                self.assertEqual(ref.platform, "youtube")
                self.assertEqual(ref.song_id, expected_id)

                resolved = await resolve_share_text(raw)
                self.assertIsNotNone(resolved)
                self.assertEqual(resolved.kind, "song")
                self.assertEqual(resolved.platform, "youtube")
                self.assertEqual(resolved.item_id, expected_id)
                self.assertNotIn(" ", resolved.resolved_url)
                self.assertTrue(resolved.resolved_url.startswith("https://"))

        pl_text = "推荐歌单 https://www.youtube.com/playlist?list=PL_12345_abc 欢迎收听"
        pl_res = await resolve_share_text(pl_text)
        self.assertIsNotNone(pl_res)
        self.assertEqual(pl_res.kind, "playlist")
        self.assertEqual(pl_res.platform, "youtube")
        self.assertEqual(pl_res.resolved_url, "https://www.youtube.com/playlist?list=PL_12345_abc")


class AdminEndpointsAndBugfixesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine, self.sessions = _make_memory_sessions()
        self.addCleanup(self.engine.dispose)
        with self.sessions() as session:
            cred = AdminCredential(id=1, password_hash="unused", must_change_password=False)
            session.add(cred)
            session.commit()
            self.token, row = create_session(session, cred)
            self.csrf = row.csrf_token

        self.stack = self.enterContext(ExitStack())
        self.stack.enter_context(patch.object(main, "new_session", self.sessions))
        self.stack.enter_context(patch.object(main, "_schedule_ts_description_update", lambda: None))

        def _override_session():
            db = self.sessions()
            try:
                yield db
            finally:
                db.close()

        main.app.dependency_overrides[main.get_session] = _override_session
        self.addCleanup(main.app.dependency_overrides.clear)
        self.client = TestClient(main.app)
        self.addCleanup(self.client.close)
        self.client.cookies.set(SESSION_COOKIE, self.token)
        self.headers = {"X-CSRF-Token": self.csrf}

    def test_admin_jellyfin_test_blocks_secret_exfil_and_uses_saved_auth_mode(self) -> None:
        with (
            patch.multiple(
                main.settings,
                jellyfin_url="http://saved-jf.local:8096/",
                jellyfin_auth_mode="userpass",
                jellyfin_api_key="SAVED_API_KEY",
                jellyfin_user_id="saved-uid",
                jellyfin_username="saved-user",
                jellyfin_password="SAVED_PASSWORD",
                jellyfin_quality="192",
            ),
            patch.object(main.jellyfin, "test_connection", AsyncMock(return_value={"ok": True})) as test_conn,
        ):
            # Invalid scheme rejected with 400
            r_scheme = self.client.post(
                "/admin/jellyfin/test",
                json={"server_url": "file:///etc/passwd", "api_key": "k"},
                headers=self.headers,
            )
            self.assertEqual(r_scheme.status_code, 400)
            test_conn.assert_not_awaited()

            # Different server_url without credentials must fail 400 (never exfiltrate saved secrets!)
            r_exfil = self.client.post(
                "/admin/jellyfin/test",
                json={"server_url": "http://attacker.example:8096"},
                headers=self.headers,
            )
            self.assertEqual(r_exfil.status_code, 400)
            test_conn.assert_not_awaited()

            # Empty body {} falls back to saved auth_mode="userpass", quality="192", and saved creds
            r_same = self.client.post("/admin/jellyfin/test", json={}, headers=self.headers)
            self.assertEqual(r_same.status_code, 200)
            test_conn.assert_awaited_once()
            cfg = test_conn.await_args.args[0]
            self.assertEqual(cfg.server_url, "http://saved-jf.local:8096")
            self.assertEqual(cfg.auth_mode, "userpass")
            self.assertEqual(cfg.password, "SAVED_PASSWORD")
            self.assertEqual(cfg.quality, "192")

    def test_jellyfin_image_endpoint_security_headers_and_400_on_bad_id(self) -> None:
        with patch.object(main.jellyfin, "_cfg", JellyfinConfig(enabled=True, server_url="http://jf:8096")):
            r_bad = self.client.get("/jellyfin/image/bad%20id?tag=ok")
            self.assertEqual(r_bad.status_code, 400)

            with patch.object(main.jellyfin, "fetch_image", AsyncMock(return_value=(b"<svg/>", "image/svg+xml"))):
                r_svg = self.client.get("/jellyfin/image/item1")
                self.assertEqual(r_svg.status_code, 502)

            with patch.object(main.jellyfin, "fetch_image", AsyncMock(return_value=(b"\x89PNG", "image/png"))):
                r_ok = self.client.get("/jellyfin/image/item1")
                self.assertEqual(r_ok.status_code, 200)
                self.assertEqual(r_ok.headers.get("x-content-type-options"), "nosniff")
                self.assertEqual(r_ok.headers.get("cache-control"), "private, max-age=3600")

    def test_resolve_share_id_non_numeric_and_tuple_unpacking_and_youtube(self) -> None:
        # Non-numeric id: must return matched=False
        r_bad_id = self.client.post("/resolve/share", json={"text": "id:not-a-number", "enqueue": True})
        self.assertEqual(r_bad_id.status_code, 200)
        self.assertEqual(r_bad_id.json(), {"matched": False})

        # QQ & Bilibili enqueue must unpack (id, trial) to scalar queue_id
        with (
            patch.object(main, "_enqueue_qqmusic_song", AsyncMock(return_value=(42, False))),
            patch.object(main, "_enqueue_bilibili_song", AsyncMock(return_value=(99, False))),
        ):
            r_qq = self.client.post(
                "/resolve/share",
                json={"text": "https://y.qq.com/n/ryqq/songDetail/0039MnYb0qxYhV", "enqueue": True},
            )
            self.assertEqual(r_qq.status_code, 200)
            self.assertEqual(r_qq.json()["queue_id"], 42)

            r_bili = self.client.post(
                "/resolve/share",
                json={"text": "https://www.bilibili.com/video/BV1xx411c7mD?p=2", "enqueue": True},
            )
            self.assertEqual(r_bili.status_code, 200)
            self.assertEqual(r_bili.json()["queue_id"], 99)

        # YouTube single video enqueue
        fake_yt = {
            "is_playlist": False,
            "playlist_title": "",
            "items": [{
                "track_id": "ytdlp:abc",
                "title": "Never Gonna Give You Up",
                "artist": "Rick Astley",
                "album": "YouTube",
                "duration_ms": 212000,
                "cover_url": "",
                "source_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            }],
            "skipped": 0,
            "truncated": False,
        }
        with (
            patch.object(main, "resolve_ytdlp_url", return_value=fake_yt) as mock_yt,
            patch.object(main, "_auto_start_if_idle", AsyncMock(return_value=False)),
        ):
            r_yt = self.client.post(
                "/resolve/share",
                json={"text": "分享给你 https://youtu.be/dQw4w9WgXcQ 好好听", "enqueue": True},
            )
            self.assertEqual(r_yt.status_code, 200)
            body = r_yt.json()
            self.assertTrue(body["matched"])
            self.assertTrue(body["enqueued"])
            self.assertIsInstance(body["queue_id"], int)
            # Clean URL (no spaces) passed to resolve_ytdlp_url
            self.assertEqual(mock_yt.call_args.args[0], "https://youtu.be/dQw4w9WgXcQ")

    def test_upload_media_endpoint_flag_and_delete_queue_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            mgr = UploadMediaManager(root_dir=Path(td))
            with (
                patch.object(main, "upload_media", mgr),
                patch.object(main.settings, "upload_media_enabled", False),
            ):
                r_del_disabled = self.client.delete("/upload/media/someid")
                self.assertEqual(r_del_disabled.status_code, 403)

            with (
                patch.object(main, "upload_media", mgr),
                patch.object(main.settings, "upload_media_enabled", True),
                patch.object(main.settings, "upload_media_max_mb", 5),
            ):
                # Invalid extension rejected before creating temp file
                r_bad_ext = self.client.post("/upload/media?filename=malware.exe", content=b"MZ123")
                self.assertEqual(r_bad_ext.status_code, 400)
                self.assertEqual(list(Path(td).iterdir()), [])

                # Valid upload + DELETE /queue/{id} triggers file cleanup
                with (
                    patch("backend.upload_media.probe_media_file", return_value=parse_ffmpeg_probe(
                        "Input #0, mp3, from 'a.mp3':\n  Duration: 00:00:10.00\n  Stream #0:0: Audio: mp3\n"
                    )),
                    patch.object(main, "_auto_start_if_idle", AsyncMock(return_value=False)),
                ):
                    r_up = self.client.post("/upload/media?filename=clip.mp3", content=b"ID3" + b"\x00" * 64)
                    self.assertEqual(r_up.status_code, 200)
                    qid = r_up.json()["id"]
                    uid = r_up.json()["upload"]["upload_id"]
                    rec = mgr.get_record(uid)
                    self.assertIsNotNone(rec)
                    uploaded_file = Path(rec["file_path"])
                    self.assertTrue(uploaded_file.is_file())

                    # QueueItem in DB must NOT persist internal path
                    with self.sessions() as session:
                        row = session.get(QueueItem, qid)
                        self.assertEqual(row.source_url, "")

                    r_rm = self.client.delete(f"/queue/{qid}")
                    self.assertEqual(r_rm.status_code, 200)
                    self.assertFalse(uploaded_file.exists())

    def test_kugou_cookie_prefix_qr_post_and_playlist_error_handling(self) -> None:
        with patch.object(main.settings, "kugou_enabled", True):
            # Strip Cookie: prefix
            r_ck = self.client.post(
                "/admin/kugou/cookie",
                json={"cookie": "Cookie: token=abc123; userid=42; nickname=TestUser"},
                headers=self.headers,
            )
            self.assertEqual(r_ck.status_code, 200)
            self.assertTrue(r_ck.json()["logged_in"])
            self.assertEqual(r_ck.json()["userid"], "42")

            # POST /admin/kugou/qr/check accepts JSON {"key": ...}
            with patch.object(main.kugou, "check_qr_status", AsyncMock(return_value={"status": "waiting"})) as mock_chk:
                r_qr = self.client.post("/admin/kugou/qr/check", json={"key": "qr-key-1"}, headers=self.headers)
                self.assertEqual(r_qr.status_code, 200)
                self.assertEqual(r_qr.json()["status"], "waiting")
                mock_chk.assert_awaited_once_with("qr-key-1")

            # GET /kugou/playlist/{id} maps KugouError & HTTPError cleanly
            with patch.object(main.kugou, "get_playlist_songs", AsyncMock(side_effect=KugouError("blocked", status_code=429))):
                r_err = self.client.get("/kugou/playlist/pl1")
                self.assertEqual(r_err.status_code, 429)

            with patch.object(main.kugou, "get_playlist_songs", AsyncMock(side_effect=httpx.ConnectError("down"))):
                r_502 = self.client.get("/kugou/playlist/pl1")
                self.assertEqual(r_502.status_code, 502)

    def test_qq_manual_cookie_router_and_qr_fallback_clear_managed_session(self) -> None:
        with self.sessions() as session:
            main._set_secret(session, "qqmusic_managed_session", '{"version":1,"cookie":"old"}')

        # Router cookie update deletes managed session secret
        main._persist_qq_router_cookie("uin=1; qm_keyst=manual")
        with self.sessions() as session:
            self.assertIsNone(main._get_secret_or_none(session, "qqmusic_managed_session"))

        # QR cookie-only fallback also deletes managed session secret
        with self.sessions() as session:
            main._set_secret(session, "qqmusic_managed_session", '{"version":1,"cookie":"old2"}')
        with (
            patch.object(main.qq_oauth_client, "authorize_from_redirect", AsyncMock(return_value=None)),
            patch.object(main.qqmusic, "confirm_qr_login", AsyncMock(return_value={"ok": True})),
            patch.object(main.qqmusic, "get_cookie", return_value="uin=2; qm_keyst=fallback"),
            patch.object(main.qqmusic, "get_uin", return_value="2"),
        ):
            r = self.client.post(
                "/admin/qqmusic/qr/confirm",
                json={"auth_url": "https://ptlogin2.qq.com/test"},
                headers=self.headers,
            )
            self.assertEqual(r.status_code, 200)
        with self.sessions() as session:
            self.assertIsNone(main._get_secret_or_none(session, "qqmusic_managed_session"))


class RuntimeConfigUploadKugouAndSessionUnitTests(unittest.IsolatedAsyncioTestCase):
    def test_runtime_config_serializes_integer_zero(self) -> None:
        engine, sessions = _make_memory_sessions()
        self.addCleanup(engine.dispose)
        with tempfile.TemporaryDirectory() as td:
            cfg_file = Path(td) / "voice.json"
            with patch.object(main.settings, "voice_config_file", str(cfg_file)):
                with sessions() as session:
                    initialize_runtime_settings(session)
                    update_settings(
                        session,
                        {"voice.ducking_volume_percent": 0, "voice.ducking_attack_ms": 0},
                        apply=True,
                    )
                    env_map = _voice_env(session)
                    self.assertEqual(env_map["TSBOT_VOICE_DUCKING_VOLUME_PERCENT"], "0")
                    self.assertEqual(env_map["TSBOT_VOICE_DUCKING_ATTACK_MS"], "0")

    def test_upload_media_rejects_unrecognized_non_media_and_is_thread_safe(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mgr = UploadMediaManager(root_dir=root)

            fake_mp3 = root / "notes.mp3"
            fake_mp3.write_text("just plain text, not an mp3", encoding="utf-8")
            with patch(
                "backend.upload_media.probe_media_file",
                return_value=MediaProbe(duration_ms=None, has_audio=False, audio_codec=None, recognized=False, probed=True),
            ):
                with self.assertRaises(UploadMediaError):
                    mgr.save_file(filename="notes.mp3", temp_path=fake_mp3, max_bytes=1024 * 1024)

            # Concurrent save_file calls must not corrupt index.json
            errors: list[Exception] = []
            valid_probe = parse_ffmpeg_probe("Input #0, mp3, from 'x.mp3':\n  Duration: 00:00:05.00\n  Stream #0:0: Audio: mp3\n")

            def worker(idx: int) -> None:
                try:
                    src = root / f"in_{idx}.mp3"
                    src.write_bytes(b"ID3" + bytes([idx]) * 32)
                    mgr.save_file(filename=f"song_{idx}.mp3", temp_path=src, max_bytes=1024 * 1024)
                except Exception as exc:
                    errors.append(exc)

            with patch("backend.upload_media.probe_media_file", return_value=valid_probe):
                threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join()
            self.assertEqual(errors, [])
            self.assertEqual(len(mgr.list_items()), 8)

    async def test_qq_managed_session_scheduled_runner_does_not_cancel_itself(self) -> None:
        now = [1_700_000_000.0]
        fake_client = AsyncMock()
        next_cred = QQCredential(
            musicid=1001,
            musickey="Q_H_L_NEW",
            refresh_key="rk2",
            musickey_create_time=int(now[0]),
            key_expires_in=86400,
        )
        fake_client.refresh.return_value = ("refreshed", next_cred)

        sess = QQManagedSession(
            refresh_client=fake_client,
            now_fn=lambda: now[0],
            auto_renew_enabled=True,
        )
        init_cred = QQCredential(
            musicid=1001,
            musickey="Q_H_L_OLD",
            refresh_key="rk1",
            musickey_create_time=int(now[0]) - 80000,
            key_expires_in=86400,
        )
        sess._credential = init_cred
        sess._cookie = init_cred.playback_cookie()

        # Run _scheduled_runner as self._task with minimal delay
        task = asyncio.create_task(sess._scheduled_runner(0.01))
        sess._task = task
        await task
        self.assertFalse(task.cancelled())
        self.assertEqual(sess._credential.musickey, "Q_H_L_NEW")
        self.assertIsNotNone(sess._task)
        self.assertIsNot(sess._task, task)
        sess.stop()

    async def test_kugou_nickname_encoding_and_safe_number_mappers(self) -> None:
        kg = KugouClient()
        with patch.object(
            kg,
            "_request",
            AsyncMock(return_value={"data": {"status": 4, "token": "t1", "userid": 7, "nickname": "酷狗;用户=测试"}}),
        ):
            res = await kg.check_qr_status("k1")
        self.assertEqual(res["status"], "confirmed")
        self.assertEqual(res["nickname"], "酷狗;用户=测试")
        # Stored cookie must not contain raw semicolon in nickname value
        self.assertNotIn("nickname=酷狗;用户", kg.get_cookie())

        # Reloading cookie preserves nickname cleanly
        kg2 = KugouClient()
        kg2.set_cookie(kg.get_cookie())
        self.assertEqual(kg2.get_auth_status()["nickname"], "酷狗;用户=测试")

        # Malformed numbers in mappers must not crash
        song = map_kugou_song({"hash": "a" * 32, "duration": "invalid", "songname": "S", "singername": "A"})
        self.assertIsNotNone(song)
        self.assertIsNone(song["duration_ms"])
        pl = map_kugou_playlist({"global_collection_id": "g1", "name": "P", "count": "N/A"})
        self.assertIsNotNone(pl)
        self.assertEqual(pl["song_count"], 0)


class PlaybackLifecycleHistoryAndChatTests(unittest.IsolatedAsyncioTestCase):
    async def test_history_replay_supports_all_new_sources_and_rejects_upload(self) -> None:
        engine, sessions = _make_memory_sessions()
        self.addCleanup(engine.dispose)

        with tempfile.TemporaryDirectory() as td:
            local_dir = Path(td)
            audio_file = local_dir / "track.mp3"
            audio_file.write_bytes(b"ID3" + b"\x00" * 32)

            with ExitStack() as stack:
                stack.enter_context(patch.object(main, "new_session", sessions))
                stack.enter_context(patch.object(main, "_schedule_ts_description_update", lambda: None))
                stack.enter_context(patch.object(main, "_auto_start_if_idle", AsyncMock(return_value=False)))
                stack.enter_context(patch.object(main.settings, "kugou_enabled", True))
                stack.enter_context(patch.object(main.settings, "local_music_dir", str(local_dir)))
                stack.enter_context(patch.object(main.jellyfin, "_cfg", JellyfinConfig(enabled=True, server_url="http://jf:8096")))

                r_kg = await main._replay_history_item(
                    HistoryItem(track_id="kugou:abc|1|2", title="KG", artist="A"),
                    play_now=False,
                    requested_by="history",
                )
                self.assertEqual(r_kg["source"], "kugou")

                r_jf = await main._replay_history_item(
                    HistoryItem(track_id="jellyfin:jf123", title="JF", artist="A"),
                    play_now=False,
                    requested_by="history",
                )
                self.assertEqual(r_jf["source"], "jellyfin")

                with patch("backend.universal_sources.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]):
                    r_yt = await main._replay_history_item(
                        HistoryItem(track_id="ytdlp:hash1", title="YT", artist="A", source_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
                        play_now=False,
                        requested_by="history",
                    )
                    self.assertEqual(r_yt["source"], "ytdlp")

                    r_url = await main._replay_history_item(
                        HistoryItem(track_id="url:hash2", title="Radio", artist="A", source_url="https://example.com/stream.mp3"),
                        play_now=False,
                        requested_by="history",
                    )
                    self.assertEqual(r_url["source"], "url")

                r_local = await main._replay_history_item(
                    HistoryItem(track_id="local:hash3", title="Local", artist="A", source_url="track.mp3"),
                    play_now=False,
                    requested_by="history",
                )
                self.assertEqual(r_local["source"], "local")

                with self.assertRaises(HTTPException) as ctx:
                    await main._replay_history_item(
                        HistoryItem(track_id="upload:deadbeef", title="Temp", artist="本地上传"),
                        play_now=False,
                        requested_by="history",
                    )
                self.assertEqual(ctx.exception.status_code, 400)

    async def test_chat_load_404_preserves_custom_chinese_detail_and_qq_bili_unpack(self) -> None:
        engine, sessions = _make_memory_sessions()
        self.addCleanup(engine.dispose)

        replies: list[str] = []

        async def fake_send_notice(msg: str, target_mode: int = 2):
            replies.append(msg)

        with ExitStack() as stack:
            stack.enter_context(patch.object(main, "new_session", sessions))
            stack.enter_context(patch.object(main.voice, "send_notice", AsyncMock(side_effect=fake_send_notice)))
            stack.enter_context(patch.object(main.settings, "saved_queues_enabled", True))

            await main._handle_chat_command("tester", "!load 不存在的清单")
            self.assertTrue(replies)
            self.assertIn("未找到指定的已存队列清单", replies[-1])
            self.assertNotIn("歌曲不存在/已下架", replies[-1])

            # Chat QQ & Bilibili share commands must unpack tuple IDs cleanly
            replies.clear()
            with (
                patch.object(main, "_enqueue_qqmusic_song", AsyncMock(return_value=(77, False))),
                patch.object(main, "_enqueue_bilibili_song", AsyncMock(return_value=(88, False))),
            ):
                await main._handle_chat_command("tester", "!play https://y.qq.com/n/ryqq/songDetail/0039MnYb0qxYhV")
                self.assertIn("#77", replies[-1])
                self.assertNotIn("(77,", replies[-1])

                await main._handle_chat_command("tester", "!play https://www.bilibili.com/video/BV1xx411c7mD")
                self.assertIn("#88", replies[-1])
                self.assertNotIn("(88,", replies[-1])

    async def test_auto_resume_waits_for_teamspeak_connected_and_auto_pause_finished_race(self) -> None:
        engine, sessions = _make_memory_sessions()
        self.addCleanup(engine.dispose)
        with sessions() as session:
            q = QueueItem(track_id="netease:1", title="Song 1", artist="A", source_url="")
            session.add(q)
            session.commit()
            qid = int(q.id)

        statuses = [
            VoiceStatus(state="STATE_IDLE", now_playing_title="", now_playing_source_url="", volume_percent=100, teamspeak_connected=False),
            VoiceStatus(state="STATE_IDLE", now_playing_title="", now_playing_source_url="", volume_percent=100, teamspeak_connected=True),
        ]
        continue_mock = AsyncMock()
        with (
            patch.object(main, "new_session", sessions),
            patch.object(main.settings, "auto_resume_queue_on_startup", True),
            patch.object(main.voice, "get_status", AsyncMock(side_effect=statuses)) as get_st,
            patch.object(main, "_continue_auto_play", continue_mock),
            patch.object(main, "_current_queue_item_id", None),
            patch.object(main, "_pending_play_request_generation", None),
            patch("backend.main.asyncio.sleep", AsyncMock()),
        ):
            await main._auto_resume_queue_worker()
        self.assertEqual(get_st.await_count, 2)
        continue_mock.assert_awaited_once()
        self.assertEqual(continue_mock.await_args.kwargs["preferred_item_id"], qid)

        # auto_paused + TYPE_FINISHED must not wedge playback
        await main._set_now_playing_queue_item(qid, "http://stream.example/1", duration_ms=120000)
        await main._mark_playback_paused(auto=True)
        self.assertTrue(main._auto_paused_by_voice)
        taken = await main._take_now_playing_if_match(source_url="http://stream.example/1")
        self.assertEqual(taken, qid)
        self.assertFalse(main._auto_paused_by_voice)
        self.assertIsNone(main._paused_at)

        # Manual pause still blocks _take_now_playing_if_match
        await main._set_now_playing_queue_item(qid, "http://stream.example/1", duration_ms=120000)
        await main._mark_playback_paused(auto=False)
        self.assertFalse(main._auto_paused_by_voice)
        self.assertIsNone(await main._take_now_playing_if_match(source_url="http://stream.example/1"))

        # voice_status clears stale paused_at when voice reports STATE_IDLE with empty source
        idle_st = VoiceStatus(state="STATE_IDLE", now_playing_title="", now_playing_source_url="", volume_percent=100, teamspeak_connected=True)
        with (
            patch.object(main, "new_session", sessions),
            patch.object(main.voice, "get_status", AsyncMock(return_value=idle_st)),
        ):
            st_out = await main.voice_status()
        self.assertEqual(st_out["state"], "idle")
        self.assertIsNone(main._paused_at)
        await main._set_now_playing_queue_item(None)

    async def test_jellyfin_report_track_stop_receives_elapsed_position_on_skip_and_stop(self) -> None:
        engine, sessions = _make_memory_sessions()
        self.addCleanup(engine.dispose)
        with sessions() as session:
            q = QueueItem(track_id="jellyfin:jf1", title="JF1", artist="A", source_url="")
            session.add(q)
            session.commit()
            qid = int(q.id)

        report_stop = AsyncMock()
        with (
            patch.object(main, "new_session", sessions),
            patch.object(main.jellyfin, "report_track_stop", report_stop),
            patch.object(main.voice, "skip", AsyncMock()),
            patch.object(main.voice, "stop", AsyncMock()),
            patch.object(main, "_continue_auto_play", AsyncMock()),
            patch.object(main, "_schedule_ts_description_update", lambda: None),
        ):
            await main._set_now_playing_queue_item(qid, "http://jf/Audio/jf1/stream", track_id="jellyfin:jf1", duration_ms=200000)
            main._play_started_at = time.monotonic() - 45.0
            await main.voice_next()
            if main._jellyfin_report_tasks:
                await asyncio.gather(*list(main._jellyfin_report_tasks))
            report_stop.assert_awaited_once()
            pos_arg = report_stop.await_args.kwargs["position_s"]
            self.assertIsNotNone(pos_arg)
            self.assertGreaterEqual(pos_arg, 40.0)

            report_stop.reset_mock()
            await main._set_now_playing_queue_item(qid, "http://jf/Audio/jf1/stream", track_id="jellyfin:jf1", duration_ms=200000)
            main._play_started_at = time.monotonic() - 30.0
            await main.voice_stop()
            if main._jellyfin_report_tasks:
                await asyncio.gather(*list(main._jellyfin_report_tasks))
            report_stop.assert_awaited_once()
            self.assertGreaterEqual(report_stop.await_args.kwargs["position_s"], 25.0)


class SecondPassHardeningAndBugfixesTests(unittest.IsolatedAsyncioTestCase):
    async def test_post_queue_and_fallback_playback_reject_ssrf_and_local_paths(self) -> None:
        engine, sessions = _make_memory_sessions()
        self.addCleanup(engine.dispose)

        def _override_session():
            db = sessions()
            try:
                yield db
            finally:
                db.close()

        main.app.dependency_overrides[main.get_session] = _override_session
        self.addCleanup(main.app.dependency_overrides.clear)

        bad_urls = [
            "file:///etc/passwd",
            "/etc/passwd",
            "C:\\Windows\\System32\\drivers\\etc\\hosts",
            "http://127.0.0.1:8009/health",
            "http://localhost:8009/health",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.1/internal.mp3",
        ]
        with (
            patch.object(main, "new_session", sessions),
            patch.object(main.settings, "direct_url_allow_private", False),
            patch("backend.universal_sources.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]),
        ):
            client = TestClient(main.app)
            self.addCleanup(client.close)
            for bad in bad_urls:
                with self.subTest(bad=bad):
                    r = client.post(
                        "/queue",
                        json={"track_id": "custom:1", "title": "Evil", "artist": "X", "source_url": bad},
                    )
                    self.assertEqual(r.status_code, 400)

            r_ok = client.post(
                "/queue",
                json={"track_id": "custom:ok", "title": "Ok", "artist": "A", "source_url": "https://example.com/a.mp3"},
            )
            self.assertEqual(r_ok.status_code, 200)

            r_empty = client.post(
                "/queue",
                json={"track_id": "netease:123", "title": "Empty", "artist": "A", "source_url": ""},
            )
            self.assertEqual(r_empty.status_code, 200)

            # Even if a raw QueueItem row with an unknown prefix and unsafe path exists in DB,
            # _play_queue_item_internal's else fallback must reject it before voice.play().
            play_mock = AsyncMock()
            with patch.object(main.voice, "play", play_mock):
                for bad in ("/etc/passwd", "file:///etc/passwd", "http://127.0.0.1:8009/health"):
                    with self.subTest(db_bad=bad):
                        with sessions() as session:
                            q = QueueItem(track_id="raw:evil", title="Evil", artist="X", source_url=bad)
                            session.add(q)
                            session.commit()
                            qid = int(q.id)
                        with self.assertRaises(HTTPException) as ctx:
                            await main._play_queue_item_internal(qid, requested_by="test")
                        self.assertIn(ctx.exception.status_code, (400, 403))
                play_mock.assert_not_awaited()

    async def test_auto_pause_upgrade_and_stale_voice_status_race_and_idle_clock(self) -> None:
        engine, sessions = _make_memory_sessions()
        self.addCleanup(engine.dispose)
        with sessions() as session:
            q1 = QueueItem(track_id="netease:1", title="S1", artist="A", source_url="")
            q2 = QueueItem(track_id="netease:2", title="S2", artist="A", source_url="")
            session.add_all([q1, q2])
            session.commit()
            qid1, qid2 = int(q1.id), int(q2.id)

        with (
            patch.object(main, "new_session", sessions),
            patch.object(main, "_schedule_ts_description_update", lambda: None),
        ):
            # 1) _mark_playback_paused(auto=True) upgrades _auto_paused_by_voice even when already paused
            await main._set_now_playing_queue_item(qid1, "https://example.com/1.mp3", track_id="netease:1", duration_ms=180000)
            await main._mark_playback_paused(auto=False)
            first_paused_at = main._paused_at
            self.assertIsNotNone(first_paused_at)
            self.assertFalse(main._auto_paused_by_voice)

            await main._mark_playback_paused(auto=True)
            self.assertTrue(main._auto_paused_by_voice)
            self.assertEqual(main._paused_at, first_paused_at)

            # 2) voice_status clearing _paused_at on STATE_IDLE must accumulate paused duration (no time jump)
            now = time.monotonic()
            main._play_started_at = now - 120.0
            main._paused_at = now - 100.0
            main._paused_total_s = 0.0
            idle_st = VoiceStatus(state="STATE_IDLE", now_playing_title="", now_playing_source_url="", volume_percent=100, teamspeak_connected=True)
            with patch.object(main.voice, "get_status", AsyncMock(return_value=idle_st)):
                st_out = await main.voice_status()
            self.assertIsNone(main._paused_at)
            self.assertFalse(main._auto_paused_by_voice)
            self.assertAlmostEqual(st_out["current_time"], 20.0, delta=2.0)

            # 3) Stale voice.get_status() returning STATE_PAUSED for qid1 after switching to qid2 must NOT pause qid2
            await main._set_now_playing_queue_item(qid1, "https://example.com/1.mp3", track_id="netease:1", duration_ms=180000)

            async def slow_stale_status():
                await main._begin_play_request(qid2)
                await main._set_now_playing_queue_item(qid2, "https://example.com/2.mp3", track_id="netease:2", duration_ms=180000)
                return VoiceStatus(state="STATE_PAUSED", now_playing_title="S1", now_playing_source_url="https://example.com/1.mp3", volume_percent=100, teamspeak_connected=True)

            with patch.object(main.voice, "get_status", AsyncMock(side_effect=slow_stale_status)):
                await main.voice_status()
            self.assertEqual(main._current_queue_item_id, qid2)
            self.assertIsNone(main._paused_at)
            await main._set_now_playing_queue_item(None)

    async def test_active_queue_track_ids_protects_currently_playing_upload_and_cancel_cleans_orphan(self) -> None:
        engine, sessions = _make_memory_sessions()
        self.addCleanup(engine.dispose)

        def _override_session():
            db = sessions()
            try:
                yield db
            finally:
                db.close()

        main.app.dependency_overrides[main.get_session] = _override_session
        self.addCleanup(main.app.dependency_overrides.clear)

        with tempfile.TemporaryDirectory() as td:
            mgr = UploadMediaManager(root_dir=Path(td))
            valid_probe = parse_ffmpeg_probe(
                "Input #0, mp3, from 'a.mp3':\n  Duration: 00:00:10.00\n  Stream #0:0: Audio: mp3\n"
            )
            with (
                patch.object(main, "new_session", sessions),
                patch.object(main, "upload_media", mgr),
                patch.object(main.settings, "upload_media_enabled", True),
                patch.object(main.settings, "upload_media_max_mb", 5),
                patch.object(main, "_schedule_ts_description_update", lambda: None),
                patch.object(main, "_auto_start_if_idle", AsyncMock(return_value=False)),
                patch("backend.upload_media.probe_media_file", return_value=valid_probe),
            ):
                client = TestClient(main.app)
                self.addCleanup(client.close)
                r_up = client.post("/upload/media?filename=playing.mp3", content=b"ID3" + b"\x00" * 64)
                self.assertEqual(r_up.status_code, 200)
                qid = r_up.json()["id"]
                uid = r_up.json()["upload"]["upload_id"]
                tid = r_up.json()["upload"]["track_id"]
                rec = mgr.get_record(uid)
                self.assertIsNotNone(rec)
                uploaded_file = Path(rec["file_path"])

                # Mark as currently playing
                await main._set_now_playing_queue_item(qid, str(uploaded_file), track_id=tid, duration_ms=10000)
                self.assertIn(tid, main._active_queue_track_ids())

                # Deleting from queue while playing must NOT delete the disk file
                r_rm = client.delete(f"/queue/{qid}")
                self.assertEqual(r_rm.status_code, 200)
                self.assertTrue(uploaded_file.is_file())

                # Deleting upload directly while playing must be rejected with 409
                r_del = client.delete(f"/upload/media/{uid}")
                self.assertEqual(r_del.status_code, 409)
                self.assertTrue(uploaded_file.is_file())

                await main._set_now_playing_queue_item(None)

                # Cancelling api_upload_media while save_file is running must clean up the orphaned record
                started = threading.Event()
                release = threading.Event()
                orig_save = mgr.save_file

                def slow_save_file(**kwargs):
                    started.set()
                    release.wait(timeout=5.0)
                    return orig_save(**kwargs)

                class FakeRequest:
                    headers: dict[str, str] = {}

                    async def stream(self):
                        yield b"ID3" + b"\x00" * 64

                with patch.object(mgr, "save_file", side_effect=slow_save_file):
                    task = asyncio.create_task(
                        main.api_upload_media(FakeRequest(), filename="cancel_me.mp3", action="queue")  # type: ignore[arg-type]
                    )
                    await asyncio.to_thread(started.wait, 5.0)
                    task.cancel()
                    with self.assertRaises(asyncio.CancelledError):
                        await task
                    release.set()
                    # Give threadpool + done_callback a moment to complete and delete orphan
                    for _ in range(50):
                        await asyncio.sleep(0.02)
                        if not any(it["original_name"] == "cancel_me.mp3" for it in mgr.list_items()):
                            break
                    self.assertFalse(any(it["original_name"] == "cancel_me.mp3" for it in mgr.list_items()))

    async def test_features_qqmusic_configured_and_voice_status_source_track_id(self) -> None:
        with patch.object(main.qqmusic, "get_cookie", return_value=""):
            self.assertFalse(main._public_features_payload()["qqmusic_configured"])
        with patch.object(main.qqmusic, "get_cookie", return_value="uin=12345; qm_keyst=secret"):
            payload = main._public_features_payload()
            self.assertTrue(payload["qqmusic_configured"])
            self.assertNotIn("12345", str(payload))
            self.assertNotIn("secret", str(payload))

        engine, sessions = _make_memory_sessions()
        self.addCleanup(engine.dispose)
        with (
            patch.object(main, "new_session", sessions),
            patch.object(main, "_schedule_ts_description_update", lambda: None),
        ):
            await main._set_now_playing_queue_item(7, "https://example.com/x.mp3", track_id="kugou:abc|1|2", duration_ms=100000)
            st = VoiceStatus(state="STATE_PLAYING", now_playing_title="X", now_playing_source_url="https://example.com/x.mp3", volume_percent=100, teamspeak_connected=True)
            with patch.object(main.voice, "get_status", AsyncMock(return_value=st)):
                out = await main.voice_status()
            self.assertEqual(out["track_id"], 7)
            self.assertEqual(out["source_track_id"], "kugou:abc|1|2")
            await main._set_now_playing_queue_item(None)
            with patch.object(main.voice, "get_status", AsyncMock(return_value=st)):
                idle_out = await main.voice_status()
            self.assertEqual(idle_out["source_track_id"], "")

    async def test_local_relative_path_preserved_and_cache_paths_redacted(self) -> None:
        engine, sessions = _make_memory_sessions()
        self.addCleanup(engine.dispose)
        with tempfile.TemporaryDirectory() as td:
            music_root = Path(td) / "music"
            (music_root / "OST").mkdir(parents=True)
            abs_song = music_root / "OST" / "01 - Summer.flac"
            abs_song.write_bytes(b"fLaC")

            with (
                patch.object(main, "new_session", sessions),
                patch.object(main.settings, "local_music_dir", str(music_root)),
                patch.object(main, "_schedule_ts_description_update", lambda: None),
            ):
                # Relative local: paths must preserve subdirectory in queue & history serializers
                now_dt = beijing_now()
                q_local_rel = QueueItem(id=1, track_id="local:abc", title="Summer", artist="Joe", source_url="OST/01 - Summer.flac")
                h_local_rel = HistoryItem(id=1, track_id="local:abc", title="Summer", artist="Joe", source_url="OST/01 - Summer.flac", requested_by="web", played_at=now_dt)
                self.assertEqual(main._serialize_queue_item(q_local_rel)["source_url"], "OST/01 - Summer.flac")
                self.assertEqual(main._serialize_history_item(h_local_rel)["source_url"], "OST/01 - Summer.flac")

                # Absolute local: path inside music_root resolves to relative POSIX path
                q_local_abs = QueueItem(id=2, track_id="local:abc", title="Summer", artist="Joe", source_url=str(abs_song))
                self.assertEqual(main._serialize_queue_item(q_local_abs)["source_url"], "OST/01 - Summer.flac")

                # Bilibili & yt-dlp host cache paths must be redacted in queue, history, voice_status, and saved_queues
                q_bili = QueueItem(id=3, track_id="bilibili:BV1xx411c7mD", title="Bili", artist="UP", source_url="/app/tmp/bilibili_audio/BV1xx411c7mD.m4a")
                h_bili = HistoryItem(id=2, track_id="bilibili:BV1xx411c7mD", title="Bili", artist="UP", source_url="/app/tmp/bilibili_audio/BV1xx411c7mD.m4a", requested_by="web", played_at=now_dt)
                self.assertEqual(main._serialize_queue_item(q_bili)["source_url"], "")
                self.assertEqual(main._serialize_history_item(h_bili)["source_url"], "")

                q_yt = QueueItem(id=4, track_id="ytdlp:deadbeef", title="YT", artist="Ch", source_url="ytdlp-ref|https://youtu.be/dQw4w9WgXcQ|/app/tmp/ytdlp_audio/deadbeef.webm")
                h_yt = HistoryItem(id=3, track_id="ytdlp:deadbeef", title="YT", artist="Ch", source_url="/app/tmp/ytdlp_audio/deadbeef.webm", requested_by="web", played_at=now_dt)
                self.assertEqual(main._serialize_queue_item(q_yt)["source_url"], "https://youtu.be/dQw4w9WgXcQ")
                self.assertNotIn("ytdlp_audio", str(main._serialize_queue_item(q_yt)))
                self.assertEqual(main._serialize_history_item(h_yt)["source_url"], "")

                # voice_status redacts bilibili_audio / ytdlp_audio host paths
                await main._set_now_playing_queue_item(3, "/app/tmp/bilibili_audio/BV1xx411c7mD.m4a", track_id="bilibili:BV1xx411c7mD", duration_ms=60000)
                st_bili = VoiceStatus(state="STATE_PLAYING", now_playing_title="Bili", now_playing_source_url="/app/tmp/bilibili_audio/BV1xx411c7mD.m4a", volume_percent=100, teamspeak_connected=True)
                with patch.object(main.voice, "get_status", AsyncMock(return_value=st_bili)):
                    out_bili = await main.voice_status()
                self.assertEqual(out_bili["now_playing_source_url"], "")
                await main._set_now_playing_queue_item(None)

                # saved_queues redacts bilibili/ytdlp cache paths and stores relative path for local:
                with sessions() as session:
                    session.add_all([
                        QueueItem(track_id="bilibili:BV1xx411c7mD", title="Bili", artist="UP", source_url="/app/tmp/bilibili_audio/BV1xx411c7mD.m4a"),
                        QueueItem(track_id="ytdlp:deadbeef", title="YT", artist="Ch", source_url="ytdlp-ref|https://youtu.be/dQw4w9WgXcQ|/app/tmp/ytdlp_audio/deadbeef.webm"),
                        QueueItem(track_id="local:abc", title="Summer", artist="Joe", source_url=str(abs_song)),
                    ])
                    session.commit()
                    saved = save_current_queue(session, name="redaction-check")
                    by_tid = {it["track_id"]: it["source_url"] for it in saved["items"]}
                    self.assertEqual(by_tid["bilibili:BV1xx411c7mD"], "")
                    self.assertEqual(by_tid["ytdlp:deadbeef"], "https://youtu.be/dQw4w9WgXcQ")
                    self.assertEqual(by_tid["local:abc"], "OST/01 - Summer.flac")

    async def test_jellyfin_report_lock_serialization_and_non_blocking_controls(self) -> None:
        client = JellyfinClient()
        client.configure(JellyfinConfig(enabled=True, server_url="http://jf.example:8096", api_key="k", user_id="u"))
        events: list[str] = []

        async def fake_request(method: str, path: str, *, params=None, json_body=None, retried=False):
            events.append(f"begin:{path}:{json_body.get('ItemId')}")
            await asyncio.sleep(0.02)
            events.append(f"end:{path}:{json_body.get('ItemId')}")
            return None

        with patch.object(client, "_request", side_effect=fake_request):
            t1 = asyncio.create_task(client.report_track_start("itemA"))
            await asyncio.sleep(0.005)
            t2 = asyncio.create_task(client.report_track_stop(position_s=12.0))
            await asyncio.gather(t1, t2)

        # Start must fully complete before Stop begins (strictly serialized by _report_lock)
        self.assertEqual(
            events,
            [
                "begin:/Sessions/Playing:itemA",
                "end:/Sessions/Playing:itemA",
                "begin:/Sessions/Playing/Stopped:itemA",
                "end:/Sessions/Playing/Stopped:itemA",
            ],
        )

        # Slow/hanging Jellyfin report_track_stop must NOT block voice_stop / voice_next / voice_skip
        block_ev = asyncio.Event()

        async def hanging_stop(**kwargs):
            await block_ev.wait()

        engine, sessions = _make_memory_sessions()
        self.addCleanup(engine.dispose)
        with sessions() as session:
            q = QueueItem(track_id="jellyfin:jf9", title="JF9", artist="A", source_url="")
            session.add(q)
            session.commit()
            qid = int(q.id)

        with (
            patch.object(main, "new_session", sessions),
            patch.object(main.jellyfin, "report_track_stop", side_effect=hanging_stop),
            patch.object(main.voice, "stop", AsyncMock()),
            patch.object(main.voice, "skip", AsyncMock()),
            patch.object(main, "_continue_auto_play", AsyncMock()),
            patch.object(main, "_schedule_ts_description_update", lambda: None),
        ):
            await main._set_now_playing_queue_item(qid, "http://jf/stream", track_id="jellyfin:jf9", duration_ms=100000)
            t0 = time.monotonic()
            await asyncio.wait_for(main.voice_stop(), timeout=0.5)
            self.assertLess(time.monotonic() - t0, 0.5)

            await main._set_now_playing_queue_item(qid, "http://jf/stream", track_id="jellyfin:jf9", duration_ms=100000)
            await asyncio.wait_for(main.voice_next(), timeout=0.5)

            await main._set_now_playing_queue_item(qid, "http://jf/stream", track_id="jellyfin:jf9", duration_ms=100000)
            await asyncio.wait_for(main.voice_skip(), timeout=0.5)
            block_ev.set()
            if main._jellyfin_report_tasks:
                await asyncio.gather(*list(main._jellyfin_report_tasks), return_exceptions=True)

    def test_validate_http_url_invalid_port_and_cache_ttl_protection_and_ytdlp_zero_and_cookie_strip(self) -> None:
        # 1) Invalid URL port raises UniversalSourceError (400), never unhandled ValueError
        for bad_port in ("https://example.com:99999/a.mp3", "https://example.com:notaport/a.mp3"):
            with self.subTest(bad_port=bad_port):
                with self.assertRaises(UniversalSourceError) as ctx:
                    validate_http_url(bad_port, allow_private=False, resolve_dns=True)
                self.assertEqual(ctx.exception.status_code, 400)

        # 2) prune_audio_cache skips TTL eviction for protected_paths
        with tempfile.TemporaryDirectory() as td:
            cache_dir = Path(td)
            playing = cache_dir / "BVPLAYING.m4a"
            expired = cache_dir / "BVEXPIRED.m4a"
            playing.write_bytes(b"playing")
            expired.write_bytes(b"expired")
            old_ts = time.time() - 7200
            import os as _os
            _os.utime(playing, (old_ts, old_ts))
            _os.utime(expired, (old_ts, old_ts))

            res = prune_audio_cache(cache_dir, ttl_seconds=3600, protected_paths={playing})
            self.assertEqual(res.removed_files, 1)
            self.assertTrue(playing.exists())
            self.assertFalse(expired.exists())

            # _find_cached_bilibili_audio protects _current_source_url from TTL eviction
            expired2 = cache_dir / "BVEXPIRED2.m4a"
            expired2.write_bytes(b"expired2")
            _os.utime(expired2, (old_ts, old_ts))
            with (
                patch.object(main, "BILIBILI_AUDIO_DIR", cache_dir),
                patch.object(main, "_current_source_url", str(playing)),
                patch.object(main.settings, "bilibili_audio_cache_ttl_hours", 1),
                patch.object(main.settings, "bilibili_audio_cache_max_mb", 0),
            ):
                main._find_cached_bilibili_audio("BVEXPIRED2")
            self.assertTrue(playing.exists())
            self.assertFalse(expired2.exists())

        # 3) _int_setting & _resolve_ytdlp_playback_async honor explicit 0 (unlimited) instead of defaults
        self.assertEqual(main._int_setting(0, 180), 0)
        self.assertEqual(main._int_setting(0, 72), 0)
        self.assertEqual(main._int_setting(0, 2048), 0)
        self.assertEqual(main._int_setting(None, 180), 180)
        captured_yt_kwargs: dict[str, object] = {}

        def fake_resolve_playback(raw_source, **kwargs):
            captured_yt_kwargs.update(kwargs)
            return SimpleNamespace(playback_target="", cached_path="", webpage_url=raw_source, metadata=None)

        with (
            patch.multiple(
                main.settings,
                ytdlp_max_duration_minutes=0,
                ytdlp_audio_cache_ttl_hours=0,
                ytdlp_audio_cache_max_mb=0,
            ),
            patch.object(main, "resolve_ytdlp_playback", side_effect=fake_resolve_playback),
        ):
            asyncio.run(main._resolve_ytdlp_playback_async("https://youtu.be/dQw4w9WgXcQ"))
        self.assertEqual(captured_yt_kwargs["max_duration_minutes"], 0)
        self.assertEqual(captured_yt_kwargs["cache_ttl_hours"], 0)
        self.assertEqual(captured_yt_kwargs["cache_max_mb"], 0)

        # 4) bilibili_collections._request strips whitespace from cookie keys AND values
        captured_cookies: dict[str, str] = {}

        class FakeClient:
            def __init__(self, **kwargs):
                captured_cookies.update(kwargs.get("cookies") or {})

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def get(self, url, params=None):
                resp = MagicMock()
                resp.raise_for_status = MagicMock()
                resp.json = MagicMock(return_value={"code": 0, "data": {"ok": True}})
                return resp

        with patch("backend.bilibili_collections.httpx.Client", FakeClient):
            bilibili_collections._request(
                "/x/v3/fav/folder/info",
                {"media_id": 1},
                cookie=" SESSDATA = abc123 ;  bili_jct = csrf_tok ",
            )
        self.assertEqual(captured_cookies.get("SESSDATA"), "abc123")
        self.assertEqual(captured_cookies.get("bili_jct"), "csrf_tok")
        self.assertNotIn(" bili_jct ", captured_cookies)


class DeploymentAndWorkflowFilesTests(unittest.TestCase):
    def test_deploy_configs_and_notify_workflow(self) -> None:
        dockerfile = (ROOT / "docker" / "Dockerfile.backend").read_text(encoding="utf-8")
        self.assertIn("ffmpeg", dockerfile)

        nginx_web = (ROOT / "docker" / "nginx-web.conf").read_text(encoding="utf-8")
        for token in ("client_max_body_size 2048m;", "proxy_request_buffering off;", "proxy_read_timeout 300s;", "proxy_send_timeout 300s;"):
            self.assertIn(token, nginx_web)

        multi_nginx = render_nginx(Deployment((Server("home", "主服务器"),)))
        for token in ("client_max_body_size 2048m;", "proxy_request_buffering off;", "proxy_read_timeout 300s;", "proxy_send_timeout 300s;"):
            self.assertIn(token, multi_nginx)

        wf_path = ROOT / ".github" / "workflows" / "notify-webspeak-plugin.yml"
        self.assertTrue(wf_path.is_file())
        wf_text = wf_path.read_text(encoding="utf-8")
        self.assertIn("WEBSPEAK_PLUGIN_DISPATCH_TOKEN", wf_text)
        self.assertIn("yichen11818/webspeak-plugin-tsbot", wf_text)
        self.assertIn("neteasetsbot-updated", wf_text)
        self.assertIn("web/**", wf_text)
        self.assertIn("FORCE=true", wf_text)
        self.assertIn("force: $force", wf_text)

        appstores_readme = (ROOT / "deploy" / "appstores" / "README.md").read_text(encoding="utf-8")
        self.assertIn("/app/data/.cookie_key", appstores_readme)

        casaos_compose = (ROOT / "deploy" / "appstores" / "casaos" / "tsbot" / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("TSBot v1.4.1", casaos_compose)
        self.assertNotIn("TSBot v1.4.0", casaos_compose)
        self.assertNotIn("TSBot v1.3.1", casaos_compose)
        self.assertNotIn("TSBot v1.3.0", casaos_compose)


if __name__ == "__main__":
    unittest.main()

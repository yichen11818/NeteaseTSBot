from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

import backend.main as main
from backend import bilibili_auth
from backend.bilibili_collections import CollectionItem, CollectionPreview, UserBilibiliCollection
from backend.cache_utils import BoundedTTLCache, SlidingWindowRateLimiter, hash_cache_secret, sanitize_personal_cookie
from backend.qqmusic import QQMusicClient
from backend.qqmusic_session import QQCredential


class QQAndBilibiliLikesCollectionsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(main.app)
        self._orig_qq_enabled = main.settings.qqmusic_enabled
        self._orig_bili_enabled = main.settings.bilibili_enabled
        main.settings.qqmusic_enabled = True
        main.settings.bilibili_enabled = True
        main._user_qq_qr_sessions.clear()
        main._rapid_finish_timestamps.clear()
        main._personal_library_cache.clear()
        main._personal_auth_limiter.clear()
        main.radio_controller.reset_failures()

    def tearDown(self) -> None:
        main.settings.qqmusic_enabled = self._orig_qq_enabled
        main.settings.bilibili_enabled = self._orig_bili_enabled
        main._user_qq_qr_sessions.clear()
        main._rapid_finish_timestamps.clear()
        main._personal_library_cache.clear()
        main._personal_auth_limiter.clear()
        main.radio_controller.reset_failures()

    def test_qqmusic_likes_never_uses_shared_admin_cookie(self) -> None:
        # Even if global admin qqmusic client has a cookie, /qqmusic/likes without X-QQMusic-Cookie must stay unlogged.
        orig_cookie = main.qqmusic.get_cookie()
        try:
            main.qqmusic.set_cookie("uin=999999; qqmusic_key=admin_secret")
            res = self.client.get("/qqmusic/likes")
            self.assertEqual(res.status_code, 200)
            body = res.json()
            self.assertFalse(body["logged_in"])
            self.assertEqual(body["songs"], [])
            self.assertEqual(body["playlists"], [])
        finally:
            main.qqmusic.set_cookie(orig_cookie)

    def test_qqmusic_likes_uses_personal_header_without_mutating_shared_client(self) -> None:
        created_resp = {
            "code": 0,
            "data": {
                "hostname": "Galaxy",
                "disslist": [
                    {"diss_name": "QZone背景音乐", "diss_cover": "http://y.gtimg.cn/qzone.jpg", "song_cnt": 0, "dirid": 205, "tid": 0},
                    {"diss_name": "我喜欢", "diss_cover": "?n=1", "song_cnt": 2, "listen_num": 500, "dirid": 201, "tid": 646422645},
                    {"diss_name": "KTV", "diss_cover": "http://y.gtimg.cn/ktv.jpg?n=1", "song_cnt": 24, "listen_num": 86, "dirid": 1, "tid": 9319884303},
                ],
            },
        }
        collected_resp = {
            "code": 0,
            "data": {
                "cdlist": [
                    {"dissid": 778899, "dissname": "深夜民谣", "logo": "http://y.gtimg.cn/folk.jpg", "songnum": 30, "nickname": "DJ"},
                ],
            },
        }
        liked_detail = {
            "code": 0,
            "cdlist": [
                {
                    "disstid": "646422645",
                    "dissname": "我喜欢",
                    "logo": "http://y.gtimg.cn/mediastyle/y/img/cover_love_300.jpg",
                    "nickname": "Galaxy",
                    "total_song_num": 2,
                    "songlist": [
                        {
                            "songid": 241049835,
                            "songmid": "001bVp9G4RPSY1",
                            "songname": "Soul Below",
                            "albummid": "0029RJtL4fZG6m",
                            "albumname": "Soul Below",
                            "interval": 194,
                            "singer": [{"name": "LJones"}],
                        }
                    ],
                }
            ],
        }

        orig_cookie = main.qqmusic.get_cookie()
        try:
            main.qqmusic.set_cookie("uin=888888; qqmusic_key=shared_bot")
            with (
                patch.object(QQMusicClient, "get_user_playlists", new=AsyncMock(return_value=created_resp)),
                patch.object(QQMusicClient, "get_user_collected_playlists", new=AsyncMock(return_value=collected_resp)),
                patch.object(QQMusicClient, "get_song_list", new=AsyncMock(return_value=liked_detail)),
            ):
                res = self.client.get(
                    "/qqmusic/likes",
                    headers={"X-QQMusic-Cookie": "uin=123456; qqmusic_key=personal_user"},
                )

            self.assertEqual(res.status_code, 200)
            # Global shared bot client MUST remain untouched!
            self.assertEqual(main.qqmusic.get_uin(), "888888")

            body = res.json()
            self.assertTrue(body["logged_in"])
            self.assertEqual(body["uin"], "123456")
            self.assertEqual(body["liked_playlist_id"], "646422645")
            self.assertEqual(body["total"], 2)
            self.assertEqual(len(body["songs"]), 1)
            self.assertEqual(body["songs"][0]["song_mid"], "001bVp9G4RPSY1")
            self.assertEqual(len(body["playlists"]), 3)
            liked_pl = next(p for p in body["playlists"] if p["id"] == "646422645")
            self.assertEqual(liked_pl["coverImgUrl"], "https://y.gtimg.cn/mediastyle/y/img/cover_love_300.jpg")
        finally:
            main.qqmusic.set_cookie(orig_cookie)

    def test_qqmusic_personal_qr_oauth_and_auto_renewal(self) -> None:
        with patch.object(
            QQMusicClient,
            "get_qr_key",
            new=AsyncMock(return_value={"qr_image_base64": "BASE64PNG", "qr_key": "k1", "ptqrtoken": "t1"}),
        ):
            start = self.client.post("/qqmusic/user/qr/start")
        self.assertEqual(start.status_code, 200)
        self.assertIn("no-store", start.headers.get("cache-control", ""))
        sid = start.json()["session_id"]
        self.assertTrue(sid)

        issued_cred = QQCredential(
            musicid=654321,
            musickey="Q_H_L_initial_musickey_123",
            openid="OPENID1",
            access_token="ACCESS1",
            refresh_token="REFRESH1",
            refresh_key="RKEY1",
            musickey_create_time=1797500000,
            key_expires_in=259200,
        )
        with (
            patch.object(
                QQMusicClient,
                "check_qr_status",
                new=AsyncMock(return_value={"status": "success", "auth_url": "https://ptlogin/ok?uin=654321&ptsigx=abc"}),
            ),
            patch.object(
                main.qq_oauth_client,
                "authorize_from_redirect",
                new=AsyncMock(return_value=issued_cred),
            ),
        ):
            chk = self.client.get(f"/qqmusic/user/qr/check?session_id={sid}")
        self.assertEqual(chk.status_code, 200)
        self.assertIn("no-store", chk.headers.get("cache-control", ""))
        body = chk.json()
        self.assertEqual(body["status"], "authorized")
        self.assertEqual(body["uin"], "654321")
        self.assertIn("Q_H_L_initial_musickey_123", body["cookie"])
        self.assertTrue(body["has_renewal"])
        bundle = body["session_bundle"]
        self.assertTrue(bundle)
        # Encrypted bundle must NOT expose plaintext refresh tokens.
        self.assertNotIn("REFRESH1", bundle)
        self.assertNotIn("RKEY1", bundle)

        # Explicit /qqmusic/user/refresh rotates the musickey using the encrypted bundle.
        refreshed_cred = QQCredential(
            musicid=654321,
            musickey="Q_H_L_rotated_musickey_456",
            openid="OPENID1",
            access_token="ACCESS2",
            refresh_token="REFRESH2",
            refresh_key="RKEY2",
            musickey_create_time=1797600000,
            key_expires_in=259200,
        )
        with patch.object(
            main.qq_oauth_client,
            "refresh",
            new=AsyncMock(return_value=("refreshed", refreshed_cred)),
        ):
            r = self.client.post("/qqmusic/user/refresh", json={"session_bundle": bundle})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json()["ok"])
        self.assertIn("Q_H_L_rotated_musickey_456", r.json()["cookie"])
        self.assertTrue(r.json()["session_bundle"])

        # Reactive refresh inside /qqmusic/likes when initial musickey gets code=1000.
        with (
            patch.object(
                QQMusicClient,
                "get_user_playlists",
                new=AsyncMock(
                    side_effect=[
                        {"code": 1000, "msg": "expired"},
                        {"code": 0, "data": {"hostname": "Alice", "disslist": []}},
                    ]
                ),
            ),
            patch.object(
                QQMusicClient,
                "get_user_collected_playlists",
                new=AsyncMock(return_value={"code": 0, "data": {"cdlist": []}}),
            ),
            patch.object(
                main.qq_oauth_client,
                "refresh",
                new=AsyncMock(return_value=("refreshed", refreshed_cred)),
            ),
        ):
            likes_res = self.client.get(
                "/qqmusic/likes",
                headers={
                    "X-QQMusic-Cookie": "uin=654321; qqmusic_key=expired_key",
                    "X-QQMusic-Session": bundle,
                },
            )
        self.assertEqual(likes_res.status_code, 200)
        likes_body = likes_res.json()
        self.assertTrue(likes_body["logged_in"])
        self.assertEqual(likes_body["nickname"], "Alice")
        self.assertIn("Q_H_L_rotated_musickey_456", likes_body["refreshed_cookie"])

        # Expired cookie WITHOUT renewal bundle must report reauth_required instead of fake empty logged_in=True.
        with patch.object(
            QQMusicClient,
            "get_user_playlists",
            new=AsyncMock(return_value={"code": 1000, "msg": "not logged in"}),
        ):
            expired_res = self.client.get(
                "/qqmusic/likes?refresh=1",
                headers={"X-QQMusic-Cookie": "uin=654321; qqmusic_key=dead_key"},
            )
        self.assertEqual(expired_res.status_code, 200)
        self.assertFalse(expired_res.json()["logged_in"])
        self.assertTrue(expired_res.json().get("reauth_required"))

        with patch.object(
            QQMusicClient,
            "get_user_playlists",
            new=AsyncMock(return_value={"code": 0, "data": {"hostname": "Alice", "disslist": []}}),
        ):
            val = self.client.post(
                "/qqmusic/user/cookie/validate",
                json={"cookie": "uin=654321; qqmusic_key=ok; unrelated_tracker=dropme"},
            )
        self.assertEqual(val.status_code, 200)
        self.assertEqual(val.json()["uin"], "654321")
        self.assertEqual(val.json()["nickname"], "Alice")
        self.assertNotIn("unrelated_tracker", val.json()["cookie"])

    def test_legacy_qqmusic_user_endpoints_isolated_from_shared_bot_cookie(self) -> None:
        orig_cookie = main.qqmusic.get_cookie()
        try:
            main.qqmusic.set_cookie("uin=888888; qqmusic_key=admin_vip_secret")
            # Anonymous requests must return 401 and NOT expose server admin account.
            self.assertEqual(self.client.get("/qqmusic/user/info").status_code, 401)
            self.assertEqual(self.client.get("/qqmusic/user/playlists").status_code, 401)

            # Requests with personal cookie must NOT overwrite global shared qqmusic singleton.
            with patch.object(
                QQMusicClient,
                "get_user_playlists",
                new=AsyncMock(return_value={"code": 0, "data": {"hostname": "Bob", "disslist": []}}),
            ):
                res = self.client.get(
                    "/qqmusic/user/playlists",
                    headers={"X-QQMusic-Cookie": "uin=111222; qqmusic_key=bob_key"},
                )
            self.assertEqual(res.status_code, 200)
            self.assertEqual(main.qqmusic.get_uin(), "888888")
        finally:
            main.qqmusic.set_cookie(orig_cookie)

    def test_bounded_cache_rate_limiter_cookie_sanitizer_and_bilibili_qr_scope(self) -> None:
        import asyncio

        # 1. BoundedTTLCache O(1) LRU + byte cap + TTL
        cache = BoundedTTLCache(max_entries=2, max_total_bytes=2048, default_ttl_s=60.0)
        self.assertTrue(cache.set("k1", {"v": "a"}, now=100.0))
        self.assertTrue(cache.set("k2", {"v": "b"}, now=100.0))
        # Touch k1 so k2 becomes LRU
        self.assertEqual(cache.get("k1", now=101.0), {"v": "a"})
        self.assertTrue(cache.set("k3", {"v": "c"}, now=102.0))
        self.assertIsNone(cache.get("k2", now=102.0))
        self.assertEqual(cache.get("k1", now=102.0), {"v": "a"})
        # Expired TTL
        self.assertIsNone(cache.get("k1", now=170.0))
        self.assertNotEqual(hash_cache_secret("secret_cookie"), "secret_cookie")

        # 2. SlidingWindowRateLimiter
        limiter = SlidingWindowRateLimiter(max_requests=2, window_s=10.0, max_keys=16)
        self.assertEqual(limiter.allow("ip1", now=10.0)[0], True)
        self.assertEqual(limiter.allow("ip1", now=11.0)[0], True)
        allowed, retry_after = limiter.allow("ip1", now=12.0)
        self.assertFalse(allowed)
        self.assertGreaterEqual(retry_after, 7.0)
        self.assertEqual(limiter.allow("ip1", now=21.0)[0], True)

        # 3. Minimal cookie field pruning
        pruned_bili = sanitize_personal_cookie("bilibili", "SESSDATA=s1; bili_jct=j1; _ga=junk; random_track=xyz")
        self.assertIn("SESSDATA=s1", pruned_bili)
        self.assertIn("bili_jct=j1", pruned_bili)
        self.assertNotIn("_ga", pruned_bili)
        self.assertNotIn("random_track", pruned_bili)

        # 4. Bilibili QR scope isolation (admin session cannot be polled by user scope)
        class _DummyClient:
            async def aclose(self) -> None:
                return

        async def _check_scope() -> None:
            async with bilibili_auth._qr_sessions_lock:
                bilibili_auth._qr_sessions["admin-only-sid"] = bilibili_auth._BilibiliQrSession(
                    session_id="admin-only-sid",
                    client=_DummyClient(),  # type: ignore[arg-type]
                    qrcode_key="qk",
                    qr_url="https://bili/qr",
                    scope="admin",
                )
            try:
                with self.assertRaises(KeyError):
                    await bilibili_auth.poll_bilibili_qr_login_session("admin-only-sid", expected_scope="user")
            finally:
                async with bilibili_auth._qr_sessions_lock:
                    bilibili_auth._qr_sessions.pop("admin-only-sid", None)

        asyncio.run(_check_scope())

    def test_qqmusic_playlist_detail_and_queue_endpoint(self) -> None:
        detail_resp = {
            "code": 0,
            "cdlist": [
                {
                    "disstid": "9319884303",
                    "dissname": "KTV",
                    "logo": "http://y.gtimg.cn/ktv.jpg",
                    "nickname": "Galaxy",
                    "desc": "聚会必点",
                    "visitnum": 86,
                    "total_song_num": 1,
                    "ctime": 1700000000,
                    "songlist": [
                        {
                            "songid": 1001,
                            "songmid": "001DEMO",
                            "songname": "稻香",
                            "albummid": "001ALB",
                            "albumname": "魔杰座",
                            "interval": 223,
                            "singer": [{"name": "周杰伦"}],
                        }
                    ],
                }
            ],
        }
        with (
            patch.object(QQMusicClient, "get_song_list", new=AsyncMock(return_value=detail_resp)),
        ):
            res = self.client.get(
                "/qqmusic/playlist/9319884303/detail",
                headers={"X-QQMusic-Cookie": "uin=123456; qqmusic_key=user"},
            )
        self.assertEqual(res.status_code, 200)
        pl = res.json()["playlist"]
        self.assertEqual(pl["source"], "qqmusic")
        self.assertEqual(pl["name"], "KTV")
        self.assertEqual(pl["coverImgUrl"], "https://y.gtimg.cn/ktv.jpg")
        self.assertEqual(len(pl["tracks"]), 1)

        with patch.object(
            main,
            "_enqueue_qq_playlist_by_id",
            new=AsyncMock(return_value={"added": 1, "failed": 0, "title": "KTV", "playback_error": ""}),
        ) as mock_enq:
            qres = self.client.post(
                "/queue/qqmusic/playlist",
                json={"playlist_id": "9319884303", "play_first": True},
                headers={"X-QQMusic-Cookie": "uin=123456; qqmusic_key=user"},
            )
        self.assertEqual(qres.status_code, 200)
        mock_enq.assert_awaited_once_with(
            "9319884303",
            requested_by="web",
            play_first=True,
            cookie_override="uin=123456; qqmusic_key=user",
        )

    def test_bilibili_user_collections_strictly_personal_and_qr_login(self) -> None:
        # Without X-Bilibili-Cookie and without mid, must stay unlogged even if admin cookie exists.
        with patch.object(main, "_get_admin_bilibili_cookie_or_none", return_value="SESSDATA=admin_only"):
            res = self.client.get("/bilibili/user/collections")
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.json()["logged_in"])
        self.assertIsNone(res.json()["mid"])

        created_mock = [
            UserBilibiliCollection(
                kind="fav",
                id=3600132992,
                mid=946974,
                title="默认收藏夹",
                cover="https://i0.hdslb.com/a.jpg",
                media_count=12,
                creator="PersonalUP",
                category="created",
                url="https://space.bilibili.com/946974/favlist?fid=3600132992",
            )
        ]
        collected_mock = [
            UserBilibiliCollection(
                kind="season",
                id=2046621,
                mid=111222,
                title="钢琴合集",
                cover="https://i0.hdslb.com/b.jpg",
                media_count=8,
                creator="OtherUP",
                category="collected",
                url="https://space.bilibili.com/111222/channel/collectiondetail?sid=2046621",
            )
        ]
        with (
            patch.object(main, "_fetch_bilibili_nav_sync", return_value={"isLogin": True, "mid": 946974, "uname": "PersonalUP"}),
            patch.object(main, "fetch_user_created_folders", return_value=created_mock),
            patch.object(main, "fetch_user_collected_folders", return_value=collected_mock),
        ):
            res2 = self.client.get(
                "/bilibili/user/collections",
                headers={"X-Bilibili-Cookie": "SESSDATA=personal_bili"},
            )
        self.assertEqual(res2.status_code, 200)
        body2 = res2.json()
        self.assertTrue(body2["logged_in"])
        self.assertEqual(body2["mid"], 946974)
        self.assertEqual(body2["uname"], "PersonalUP")
        self.assertEqual(len(body2["created"]), 1)
        self.assertEqual(len(body2["collected"]), 1)

        with (
            patch.object(main, "start_bilibili_qr_login_session", new=AsyncMock(return_value={"session_id": "bs1", "qr_image_base64": "PNG"})),
            patch.object(main, "poll_bilibili_qr_login_session", new=AsyncMock(return_value={"status": "authorized", "code": 0, "message": "ok", "cookie": "SESSDATA=qr_bili"})),
            patch.object(main, "_fetch_bilibili_nav_sync", return_value={"isLogin": True, "mid": 777, "uname": "BiliUser"}),
            patch.object(main, "_set_secret") as mock_set_secret,
        ):
            s = self.client.post("/bilibili/user/qr/start")
            self.assertEqual(s.status_code, 200)
            c = self.client.get("/bilibili/user/qr/check?session_id=bs1")
            self.assertEqual(c.status_code, 200)
            self.assertEqual(c.json()["cookie"], "SESSDATA=qr_bili")
            self.assertEqual(c.json()["mid"], 777)
            mock_set_secret.assert_not_called()

    def test_bilibili_collections_resolve_by_kind_and_play_now(self) -> None:
        preview = CollectionPreview(
            kind="season",
            id=2046621,
            mid=946974,
            title="治愈钢琴合集",
            total=1,
            items=[
                CollectionItem(
                    bvid="BV1xx411c7mD",
                    title="Piano Track 1",
                    duration_ms=180000,
                    artwork_url="https://i0.hdslb.com/p1.jpg",
                    artist="Pianist",
                )
            ],
            truncated=False,
            cover="https://i0.hdslb.com/cover.jpg",
            creator="Pianist",
            description="晚安曲单",
        )
        with patch.object(main, "_resolve_and_fetch_bilibili_collection", new=AsyncMock(return_value=preview)):
            res = self.client.get("/bilibili/collections/resolve?kind=season&collection_id=2046621&mid=946974&limit=50")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertEqual(body["cover"], "https://i0.hdslb.com/cover.jpg")
        self.assertEqual(body["url"], "https://space.bilibili.com/946974/channel/collectiondetail?sid=2046621")

        with (
            patch.object(main, "_resolve_and_fetch_bilibili_collection", new=AsyncMock(return_value=preview)),
            patch.object(main, "_insert_bilibili_collection_rows", return_value=([42], 0)),
            patch.object(main, "_continue_auto_play", new=AsyncMock()) as mock_play,
        ):
            qres = self.client.post(
                "/queue/bilibili/collection",
                json={"kind": "season", "collection_id": 2046621, "mid": 946974, "play_now": True},
            )
        self.assertEqual(qres.status_code, 200)
        mock_play.assert_awaited_once()
        self.assertEqual(mock_play.await_args.kwargs["preferred_item_id"], 42)

    def test_radio_refuses_autoplay_when_teamspeak_disconnected_and_rapid_finish_trips(self) -> None:
        import asyncio

        orig_radio = main.settings.radio_enabled
        orig_ne = main.settings.netease_enabled
        main.settings.radio_enabled = True
        main.settings.netease_enabled = True
        try:
            with patch.object(
                main.voice,
                "get_status",
                new=AsyncMock(return_value=SimpleNamespace(state="STATE_IDLE", teamspeak_connected=False)),
            ):
                picked = asyncio.run(main._trigger_radio_autoplay(force=False))
            self.assertIsNone(picked)
            self.assertGreaterEqual(main.radio_controller.consecutive_failures, 1)
            self.assertIn("未连接", main.radio_controller.last_error)

            # Rapid finish guard trips on the 3rd sub-2s finish within 15s
            self.assertFalse(main._record_rapid_finish_if_needed(0.3))
            self.assertFalse(main._record_rapid_finish_if_needed(0.4))
            self.assertTrue(main._record_rapid_finish_if_needed(0.2))
            # Normal 30s playback resets the guard
            self.assertFalse(main._record_rapid_finish_if_needed(30.0))
            self.assertEqual(len(main._rapid_finish_timestamps), 0)
        finally:
            main.settings.radio_enabled = orig_radio
            main.settings.netease_enabled = orig_ne


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

import backend.main as main
from backend.bilibili_collections import CollectionItem, CollectionPreview, UserBilibiliCollection
from backend.qqmusic import QQMusicClient


class QQAndBilibiliLikesCollectionsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(main.app)
        self._orig_qq_enabled = main.settings.qqmusic_enabled
        self._orig_bili_enabled = main.settings.bilibili_enabled
        main.settings.qqmusic_enabled = True
        main.settings.bilibili_enabled = True
        main._user_qq_qr_sessions.clear()
        main._rapid_finish_timestamps.clear()
        main.radio_controller.reset_failures()

    def tearDown(self) -> None:
        main.settings.qqmusic_enabled = self._orig_qq_enabled
        main.settings.bilibili_enabled = self._orig_bili_enabled
        main._user_qq_qr_sessions.clear()
        main._rapid_finish_timestamps.clear()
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

    def test_qqmusic_personal_qr_and_cookie_validate_without_admin_auth(self) -> None:
        with patch.object(
            QQMusicClient,
            "get_qr_key",
            new=AsyncMock(return_value={"qr_image_base64": "BASE64PNG", "qr_key": "k1", "ptqrtoken": "t1"}),
        ):
            start = self.client.post("/qqmusic/user/qr/start")
        self.assertEqual(start.status_code, 200)
        sid = start.json()["session_id"]
        self.assertTrue(sid)

        async def fake_confirm(self_client: QQMusicClient, _auth_url: str) -> dict:
            self_client.set_cookie("uin=654321; qqmusic_key=user_qr_key")
            return {"ok": True, "uin": "654321"}

        with (
            patch.object(
                QQMusicClient,
                "check_qr_status",
                new=AsyncMock(return_value={"status": "success", "auth_url": "https://ptlogin/ok"}),
            ),
            patch.object(QQMusicClient, "confirm_qr_login", new=fake_confirm),
        ):
            chk = self.client.get(f"/qqmusic/user/qr/check?session_id={sid}")
        self.assertEqual(chk.status_code, 200)
        self.assertEqual(chk.json()["status"], "authorized")
        self.assertEqual(chk.json()["uin"], "654321")
        self.assertIn("user_qr_key", chk.json()["cookie"])

        with patch.object(
            QQMusicClient,
            "get_user_playlists",
            new=AsyncMock(return_value={"code": 0, "data": {"hostname": "Alice", "disslist": []}}),
        ):
            val = self.client.post("/qqmusic/user/cookie/validate", json={"cookie": "uin=654321; qqmusic_key=ok"})
        self.assertEqual(val.status_code, 200)
        self.assertEqual(val.json()["uin"], "654321")
        self.assertEqual(val.json()["nickname"], "Alice")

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

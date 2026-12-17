from __future__ import annotations

import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

import backend.main as main
from backend.bilibili_collections import CollectionItem, CollectionPreview, UserBilibiliCollection


class QQAndBilibiliLikesCollectionsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(main.app)
        self._orig_qq_enabled = main.settings.qqmusic_enabled
        self._orig_bili_enabled = main.settings.bilibili_enabled
        main.settings.qqmusic_enabled = True
        main.settings.bilibili_enabled = True

    def tearDown(self) -> None:
        main.settings.qqmusic_enabled = self._orig_qq_enabled
        main.settings.bilibili_enabled = self._orig_bili_enabled

    def test_qqmusic_likes_unlogged_returns_clean_state(self) -> None:
        with (
            patch.object(main, "_hydrate_qqmusic_cookie", return_value=""),
            patch.object(main.qqmusic, "get_uin", return_value=""),
        ):
            res = self.client.get("/qqmusic/likes")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertFalse(body["logged_in"])
        self.assertEqual(body["songs"], [])
        self.assertEqual(body["playlists"], [])

    def test_qqmusic_likes_merges_created_collected_and_liked_songs(self) -> None:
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

        with (
            patch.object(main, "_hydrate_qqmusic_cookie", return_value="uin=123456; qqmusic_key=abc"),
            patch.object(main.qqmusic, "get_uin", return_value="123456"),
            patch.object(main.qqmusic, "get_user_playlists", new=AsyncMock(return_value=created_resp)),
            patch.object(main.qqmusic, "get_user_collected_playlists", new=AsyncMock(return_value=collected_resp)),
            patch.object(main.qqmusic, "get_song_list", new=AsyncMock(return_value=liked_detail)),
        ):
            res = self.client.get("/qqmusic/likes")

        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body["logged_in"])
        self.assertEqual(body["liked_playlist_id"], "646422645")
        self.assertEqual(body["total"], 2)
        self.assertEqual(len(body["songs"]), 1)
        self.assertEqual(body["songs"][0]["song_mid"], "001bVp9G4RPSY1")
        self.assertEqual(body["songs"][0]["dt"], 194000)
        self.assertEqual(body["songs"][0]["ar"], [{"name": "LJones"}])

        # tid=0 QZone entry filtered out; liked + KTV + collected = 3 playlists
        self.assertEqual(len(body["playlists"]), 3)
        liked_pl = next(p for p in body["playlists"] if p["id"] == "646422645")
        self.assertTrue(liked_pl["is_liked"])
        self.assertEqual(liked_pl["coverImgUrl"], "https://y.gtimg.cn/mediastyle/y/img/cover_love_300.jpg")
        collected_pl = next(p for p in body["playlists"] if p["id"] == "778899")
        self.assertEqual(collected_pl["category"], "collected")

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
            patch.object(main, "_hydrate_qqmusic_cookie", return_value=""),
            patch.object(main.qqmusic, "get_song_list", new=AsyncMock(return_value=detail_resp)),
        ):
            res = self.client.get("/qqmusic/playlist/9319884303/detail")
        self.assertEqual(res.status_code, 200)
        pl = res.json()["playlist"]
        self.assertEqual(pl["source"], "qqmusic")
        self.assertEqual(pl["name"], "KTV")
        self.assertEqual(pl["coverImgUrl"], "https://y.gtimg.cn/ktv.jpg")
        self.assertEqual(len(pl["tracks"]), 1)
        self.assertEqual(pl["tracks"][0]["song_mid"], "001DEMO")

        with patch.object(
            main,
            "_enqueue_qq_playlist_by_id",
            new=AsyncMock(return_value={"added": 1, "failed": 0, "title": "KTV", "playback_error": ""}),
        ) as mock_enq:
            qres = self.client.post("/queue/qqmusic/playlist", json={"playlist_id": "9319884303", "play_first": True})
        self.assertEqual(qres.status_code, 200)
        self.assertTrue(qres.json()["ok"])
        mock_enq.assert_awaited_once_with("9319884303", requested_by="web", play_first=True)

    def test_bilibili_user_collections_unlogged_and_explicit_mid(self) -> None:
        with patch.object(main, "_get_admin_bilibili_cookie_or_none", return_value=None):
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
                creator="TestUP",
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
            patch.object(main, "_get_admin_bilibili_cookie_or_none", return_value=None),
            patch.object(main, "fetch_user_created_folders", return_value=created_mock),
            patch.object(main, "fetch_user_collected_folders", return_value=collected_mock),
        ):
            res2 = self.client.get("/bilibili/user/collections?mid=946974")
        self.assertEqual(res2.status_code, 200)
        body2 = res2.json()
        self.assertEqual(body2["mid"], 946974)
        self.assertEqual(len(body2["created"]), 1)
        self.assertEqual(body2["created"][0]["kind"], "fav")
        self.assertEqual(len(body2["collected"]), 1)
        self.assertEqual(body2["collected"][0]["kind"], "season")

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
        self.assertEqual(body["creator"], "Pianist")
        self.assertEqual(body["url"], "https://space.bilibili.com/946974/channel/collectiondetail?sid=2046621")
        self.assertEqual(body["items"][0]["track_id"], "bilibili:BV1xx411c7mD")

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


if __name__ == "__main__":
    unittest.main()

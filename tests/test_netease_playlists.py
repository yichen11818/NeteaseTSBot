import unittest
from unittest.mock import patch

from fastapi import HTTPException
from starlette.requests import Request
from starlette.responses import Response

from backend import main


def _make_request(headers: dict[str, str] | None = None) -> Request:
    raw_headers = [
        (k.lower().encode("latin-1"), v.encode("latin-1"))
        for k, v in (headers or {}).items()
    ]
    return Request({"type": "http", "method": "GET", "path": "/", "headers": raw_headers})


class NeteasePlaylistApiTests(unittest.IsolatedAsyncioTestCase):
    async def test_search_playlists_normalizes_and_paginates(self):
        captured: list[tuple[str, int, int, int]] = []

        async def fake_search(*, keywords: str, limit: int = 20, offset: int = 0, type_: int = 1):
            captured.append((keywords, limit, offset, type_))
            return {
                "code": 200,
                "result": {
                    "playlistCount": 45,
                    "hasMore": True,
                    "playlists": [
                        {
                            "id": 1001,
                            "name": "二次元精选歌单",
                            "coverImgUrl": "https://p1.music.126.net/a.jpg",
                            "trackCount": 42,
                            "playCount": 123456,
                            "description": "ACG 经典",
                            "tags": ["ACG", "日语"],
                            "creator": {"userId": 88, "nickname": "KurisuNya"},
                        },
                        {
                            "id": 1001,
                            "name": "Duplicate should be deduped",
                        },
                        {
                            "id": 1002,
                            "name": "纯音乐学习歌单",
                            "picUrl": "https://p1.music.126.net/b.jpg",
                            "trackCount": 18,
                            "playCount": 8800,
                            "creator": {"userId": 99, "nickname": "StudyBot"},
                        },
                    ],
                },
            }

        with (
            patch.object(main.settings, "netease_enabled", True),
            patch.object(main.netease, "search", side_effect=fake_search),
        ):
            res = await main.netease_search_playlists(keywords="  二次元  ", limit=20, offset=10)

        self.assertEqual([("二次元", 20, 10, 1000)], captured)
        self.assertEqual(2, len(res["playlists"]))
        self.assertEqual(45, res["total"])
        self.assertTrue(res["has_more"])
        self.assertEqual(1001, res["playlists"][0]["id"])
        self.assertEqual("KurisuNya", res["playlists"][0]["creator"]["nickname"])
        self.assertEqual("https://p1.music.126.net/b.jpg", res["playlists"][1]["coverImgUrl"])
        self.assertEqual(res["playlists"], res["result"]["playlists"])

    async def test_search_playlists_rejects_blank_keywords_and_disabled_source(self):
        with patch.object(main.settings, "netease_enabled", True):
            with self.assertRaises(HTTPException) as ctx:
                await main.netease_search_playlists(keywords="   ")
            self.assertEqual(400, ctx.exception.status_code)

        with patch.object(main.settings, "netease_enabled", False):
            with self.assertRaises(HTTPException) as ctx:
                await main.netease_search_playlists(keywords="二次元")
            self.assertEqual(403, ctx.exception.status_code)

    async def test_personal_playlists_strictly_requires_header_cookie_and_splits_categories(self):
        # Without X-Netease-Cookie header, must reject even if admin cookie exists
        with (
            patch.object(main.settings, "netease_enabled", True),
            patch.object(main, "_get_admin_cookie_or_none", return_value="MUSIC_U=admin_secret"),
        ):
            with self.assertRaises(HTTPException) as ctx:
                await main.netease_playlists(_make_request(), Response())
            self.assertEqual(400, ctx.exception.status_code)

        page_calls: list[tuple[str, str, int, int]] = []

        async def fake_account(*, cookie: str):
            self.assertEqual("MUSIC_U=user_a_cookie", cookie)
            return {"profile": {"userId": 777, "nickname": "Alice"}}

        async def fake_user_playlist(*, uid: str, cookie: str, limit: int = 100, offset: int = 0):
            page_calls.append((uid, cookie, limit, offset))
            if offset == 0:
                return {
                    "more": True,
                    "playlist": [
                        {
                            "id": 5001,
                            "name": "Alice喜欢的音乐",
                            "specialType": 5,
                            "subscribed": False,
                            "trackCount": 120,
                            "playCount": 900,
                            "creator": {"userId": 777, "nickname": "Alice"},
                        },
                        {
                            "id": 5002,
                            "name": "深夜代码 BGM",
                            "specialType": 0,
                            "privacy": 10,
                            "subscribed": False,
                            "trackCount": 35,
                            "playCount": 50,
                            "creator": {"userId": 777, "nickname": "Alice"},
                        },
                        {
                            "id": 6001,
                            "name": "别人做的神仙歌单",
                            "specialType": 0,
                            "subscribed": True,
                            "trackCount": 88,
                            "playCount": 50000,
                            "creator": {"userId": 999, "nickname": "Bob"},
                        },
                    ]
                    + [
                        {
                            "id": 7000 + i,
                            "name": f"Filler {i}",
                            "subscribed": True,
                            "trackCount": 5,
                            "creator": {"userId": 999, "nickname": "Bob"},
                        }
                        for i in range(97)
                    ],
                }
            return {
                "more": False,
                "playlist": [
                    {
                        "id": 6002,
                        "name": "第二页收藏歌单",
                        "subscribed": True,
                        "trackCount": 12,
                        "creator": {"userId": 888, "nickname": "Carol"},
                    }
                ],
            }

        resp = Response()
        with (
            patch.object(main.settings, "netease_enabled", True),
            patch.object(main.netease, "user_account", side_effect=fake_account),
            patch.object(main.netease, "user_playlist", side_effect=fake_user_playlist),
        ):
            data = await main.netease_playlists(
                _make_request({"X-Netease-Cookie": "MUSIC_U=user_a_cookie"}),
                resp,
            )

        self.assertEqual("no-store, private", resp.headers.get("Cache-Control"))
        self.assertEqual("777", data["uid"])
        self.assertEqual("Alice", data["nickname"])
        self.assertEqual(2, len(page_calls))
        self.assertEqual((("777", "MUSIC_U=user_a_cookie", 100, 0)), page_calls[0])
        self.assertEqual((("777", "MUSIC_U=user_a_cookie", 100, 100)), page_calls[1])
        self.assertEqual(2, len(data["created"]))
        self.assertEqual(99, len(data["collected"]))
        self.assertEqual(101, data["total"])
        self.assertFalse(data["has_more"])
        self.assertTrue(data["created"][0]["is_liked"])
        self.assertEqual(10, data["created"][1]["privacy"])
        self.assertEqual("collected", data["collected"][0]["category"])
        self.assertEqual("第二页收藏歌单", data["collected"][-1]["name"])

    async def test_playlist_detail_prefers_personal_cookie_and_falls_back_to_admin(self):
        used_cookies: list[str | None] = []

        async def fake_detail(playlist_id: str, *, cookie: str | None = None):
            used_cookies.append(cookie)
            return {"playlist": {"id": int(playlist_id), "name": "Detail OK", "tracks": []}}

        with (
            patch.object(main.settings, "netease_enabled", True),
            patch.object(main, "_get_admin_cookie_or_none", return_value="MUSIC_U=admin_cookie"),
            patch.object(main.netease, "playlist_detail", side_effect=fake_detail),
        ):
            personal_resp = Response()
            await main.netease_playlist_detail(
                "5002",
                _make_request({"X-Netease-Cookie": "MUSIC_U=personal_cookie"}),
                personal_resp,
            )
            self.assertEqual("no-store, private", personal_resp.headers.get("Cache-Control"))

            fallback_resp = Response()
            await main.netease_playlist_detail("1001", _make_request(), fallback_resp)
            self.assertNotIn("Cache-Control", fallback_resp.headers)

        self.assertEqual(["MUSIC_U=personal_cookie", "MUSIC_U=admin_cookie"], used_cookies)


if __name__ == "__main__":
    unittest.main()

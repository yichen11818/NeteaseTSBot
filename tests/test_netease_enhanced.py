from contextlib import ExitStack
from functools import partial
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

import httpx
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from starlette.requests import Request

from backend import main
from backend.db import Base
from backend.models import QueueItem
from backend.music_quality import NETEASE_QUALITIES
from backend.netease import NeteaseClient
from backend.netease_lyrics import parse_netease_lyric_payload, parse_yrc_lines


def _make_request(headers: dict[str, str] | None = None) -> Request:
    raw_headers = [
        (k.lower().encode("latin-1"), v.encode("latin-1"))
        for k, v in (headers or {}).items()
    ]
    return Request({"type": "http", "method": "GET", "path": "/", "headers": raw_headers})


class NeteaseLyricsParserTests(unittest.TestCase):
    def test_parses_yrc_words_with_parentheses_translation_and_romaji(self):
        payload = {
            "code": 200,
            "yrc": {
                "lyric": (
                    '{"t":0,"c":[{"tx":"作词: "},{"tx":"Tester"}]}\n'
                    "[1000,2500](1000,500,0)你(1500,600,0)好(2100,1400,0)(Yeah)\n"
                    "[4000,1800](4000,900,0)Hello (4900,900,0)world\n"
                )
            },
            "ytlrc": {"lyric": "[00:01.00]Hello (Yeah)\n[00:04.00]你好世界\n"},
            "romalrc": {"lyric": "[00:01.00]ni hao (Yeah)\n"},
        }
        lines = parse_netease_lyric_payload(payload)
        self.assertEqual(3, len(lines))
        self.assertEqual("作词: Tester", lines[0]["text"])
        self.assertNotIn("words", lines[0])

        line1 = lines[1]
        self.assertEqual(1.0, line1["time"])
        self.assertEqual(3.5, line1["end_time"])
        self.assertEqual("你好(Yeah)", line1["text"])
        self.assertEqual("Hello (Yeah)", line1["trans"])
        self.assertEqual("ni hao (Yeah)", line1["romaji"])
        self.assertEqual(
            [
                {"start": 1.0, "duration": 0.5, "text": "你"},
                {"start": 1.5, "duration": 0.6, "text": "好"},
                {"start": 2.1, "duration": 1.4, "text": "(Yeah)"},
            ],
            line1["words"],
        )

        line2 = lines[2]
        self.assertEqual("Hello world", line2["text"])
        self.assertEqual("你好世界", line2["trans"])
        self.assertEqual("Hello ", line2["words"][0]["text"])
        self.assertEqual("world", line2["words"][1]["text"])

    def test_falls_back_to_lrc_with_translation_and_romaji_when_yrc_absent(self):
        payload = {
            "code": 200,
            "lrc": {"lyric": "[00:12.34]星降る夜に\n[00:18.00]君を想う\n"},
            "tlyric": {"lyric": "[00:12.34]在星落的夜晚\n"},
            "romalrc": {"lyric": "[00:12.34]hoshi furu yoru ni\n"},
        }
        lines = parse_netease_lyric_payload(payload)
        self.assertEqual(2, len(lines))
        self.assertEqual("星降る夜に", lines[0]["text"])
        self.assertEqual("在星落的夜晚", lines[0]["trans"])
        self.assertEqual("hoshi furu yoru ni", lines[0]["romaji"])
        self.assertNotIn("words", lines[0])

    def test_parse_yrc_skips_empty_lines(self):
        self.assertEqual([], parse_yrc_lines("[1000,500](1000,500,0)   \n"))


class NeteaseEnhancedFeaturesTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.requests: list[httpx.Request] = []
        self.responses: list[tuple[int, dict]] = []

        def respond(request: httpx.Request) -> httpx.Response:
            self.requests.append(request)
            status, payload = self.responses.pop(0)
            return httpx.Response(status, json=payload)

        self.client = NeteaseClient()
        self.client._base = "http://music-api.test"
        self.client.set_random_cn_ip(False)

        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(main, "netease", self.client))
        stack.enter_context(patch.object(main, "_get_admin_cookie", return_value="MUSIC_U=test-secret"))
        stack.enter_context(patch.object(main, "_get_admin_cookie_or_none", return_value="MUSIC_U=test-secret"))
        stack.enter_context(
            patch("backend.netease.httpx.AsyncClient", partial(httpx.AsyncClient, transport=httpx.MockTransport(respond)))
        )

    async def test_random_cn_ip_param_injection_and_runtime_sync(self):
        self.responses = [(200, {"code": 200}), (200, {"code": 200})]
        await self.client.search_default()
        self.assertNotIn("randomCNIP", self.requests[0].url.params)

        with patch.multiple(main.settings, netease_random_cn_ip=True):
            main._sync_provider_runtime_configs()
            await self.client.search_default()
        self.assertEqual("true", self.requests[1].url.params.get("randomCNIP"))

    async def test_unblock_recovers_grey_track_and_passes_source_priority(self):
        self.responses = [
            (200, {"code": 200, "data": [{"id": 1001, "code": 200, "url": None, "fee": 0}]}),
            (200, {"code": 200, "data": "https://unblock.example/full.mp3", "proxyUrl": "https://proxy.example/full.mp3"}),
        ]
        with patch.multiple(
            main.settings,
            netease_unblock_enabled=True,
            netease_unblock_sources="pyncmd, kuwo , kugou",
        ):
            res = await main.song_url("1001", "auto", session=None)
        self.assertEqual("https://proxy.example/full.mp3", res["url"])
        self.assertFalse(res["trial"])
        self.assertTrue(res["unblocked"])
        self.assertEqual("/song/url/match", self.requests[1].url.path)
        self.assertEqual("pyncmd,kuwo,kugou", self.requests[1].url.params.get("source"))

    async def test_unblock_upgrades_30s_vip_free_trial_to_full_track(self):
        self.responses = [
            (
                200,
                {
                    "code": 200,
                    "data": [
                        {
                            "id": 1002,
                            "code": 200,
                            "url": "https://trial.example/30s.mp3",
                            "fee": 1,
                            "freeTrialInfo": {"start": 0, "end": 30},
                            "level": "exhigh",
                            "br": 320000,
                        }
                    ],
                },
            ),
            (200, {"code": 200, "data": "https://unblock.example/full-vip.flac"}),
        ]
        with patch.multiple(main.settings, netease_unblock_enabled=True, netease_unblock_sources=""):
            res = await main.song_url("1002", "exhigh", session=None)
        self.assertEqual("https://unblock.example/full-vip.flac", res["url"])
        self.assertFalse(res["trial"])
        self.assertTrue(res["unblocked"])
        self.assertEqual("/song/url/match", self.requests[1].url.path)
        self.assertNotIn("source", self.requests[1].url.params)

    async def test_30s_free_trial_preserved_when_unblock_disabled(self):
        self.responses = [
            (
                200,
                {
                    "code": 200,
                    "data": [
                        {
                            "id": 1003,
                            "code": 200,
                            "url": "https://trial.example/30s.mp3",
                            "fee": 1,
                            "freeTrialInfo": {"start": 0, "end": 30},
                        }
                    ],
                },
            )
        ]
        with patch.multiple(main.settings, netease_unblock_enabled=False):
            res = await main.song_url("1003", "auto", session=None)
        self.assertEqual("https://trial.example/30s.mp3", res["url"])
        self.assertTrue(res["trial"])
        self.assertFalse(res["unblocked"])
        self.assertEqual(1, len(self.requests))

    async def test_cloudsearch_skips_redundant_song_detail_and_mirrors_fields(self):
        self.responses = [
            (
                200,
                {
                    "code": 200,
                    "result": {
                        "songs": [
                            {
                                "id": 555,
                                "name": "Cloud Track",
                                "ar": [{"id": 1, "name": "Artist A"}],
                                "al": {"id": 2, "name": "Album A", "picUrl": "https://img.example/a.jpg"},
                                "dt": 215000,
                                "fee": 1,
                            }
                        ]
                    },
                },
            )
        ]
        with patch.multiple(main.settings, netease_enabled=True):
            res = await main.search(keywords="Cloud Track", limit=5)
        self.assertEqual(["/cloudsearch"], [r.url.path for r in self.requests])
        song = res.raw["result"]["songs"][0]
        self.assertEqual("Album A", song["album"]["name"])
        self.assertEqual("https://img.example/a.jpg", song["album"]["picUrl"])
        self.assertEqual("Artist A", song["artists"][0]["name"])
        self.assertEqual(215000, song["duration"])
        self.assertEqual(1, song["fee"])

    async def test_cloudsearch_falls_back_to_legacy_search_on_404(self):
        self.responses = [
            (404, {"code": 404}),
            (200, {"code": 200, "result": {"songs": [{"id": 777, "name": "Legacy", "artists": [{"name": "B"}], "album": {"name": "Alb", "picUrl": "https://img.example/b.jpg"}, "duration": 180000}]}}),
        ]
        with patch.multiple(main.settings, netease_enabled=True):
            res = await main.search(keywords="Legacy", limit=5)
        self.assertEqual(["/cloudsearch", "/search"], [r.url.path for r in self.requests])
        song = res.raw["result"]["songs"][0]
        self.assertEqual("Alb", song["al"]["name"])
        self.assertEqual("B", song["ar"][0]["name"])
        self.assertEqual(180000, song["dt"])

    async def test_vivid_quality_supported_end_to_end(self):
        self.assertIn("vivid", NETEASE_QUALITIES)
        self.assertEqual("vivid", main._normalize_netease_quality_level("vivid", strict=True))
        self.responses = [
            (200, {"code": 200, "data": [{"id": 888, "code": 200, "url": "https://audio.example/vivid.mp3", "level": "vivid", "br": 999000}]})
        ]
        res = await main.song_url("888", "vivid", session=None)
        self.assertEqual("vivid", res["requested_level"])
        self.assertEqual("vivid", res["level"])
        self.assertEqual("vivid", self.requests[0].url.params.get("level"))

    async def test_lyric_new_fallback_and_lyrics_endpoint_returns_words(self):
        engine = create_engine("sqlite:///:memory:")
        self.addCleanup(engine.dispose)
        Base.metadata.create_all(engine)
        sessions = sessionmaker(bind=engine)
        with sessions() as s:
            item = QueueItem(track_id="netease:22699090", title="Demo", artist="Tester", source_url="")
            s.add(item)
            s.commit()
            qid = int(item.id)

        self.responses = [
            (
                200,
                {
                    "code": 200,
                    "yrc": {"lyric": "[1000,1000](1000,500,0)测(1500,500,0)试\n"},
                    "ytlrc": {"lyric": "[00:01.00]Test\n"},
                    "romalrc": {"lyric": "[00:01.00]ce shi\n"},
                },
            )
        ]
        with patch.object(main, "new_session", side_effect=sessions):
            resp = await main.lyrics(qid)
        self.assertEqual(["/lyric/new"], [r.url.path for r in self.requests])
        self.assertEqual(1, len(resp.lyrics))
        self.assertEqual("测试", resp.lyrics[0].text)
        self.assertEqual("Test", resp.lyrics[0].trans)
        self.assertEqual("ce shi", resp.lyrics[0].romaji)
        self.assertEqual(2, len(resp.lyrics[0].words or []))

        # Verify fallback when /lyric/new returns 404
        self.responses = [(404, {"code": 404}), (200, {"code": 200, "lrc": {"lyric": "[00:02.00]Fallback"}})]
        raw = await self.client.lyric_new("22699090")
        self.assertEqual("[00:02.00]Fallback", raw["lrc"]["lyric"])

    async def test_discovery_endpoints_toplist_daily_and_fm(self):
        self.responses = [
            (
                200,
                {
                    "code": 200,
                    "list": [
                        {
                            "id": 19723756,
                            "name": "飙升榜",
                            "coverImgUrl": "https://img.example/top.jpg",
                            "updateFrequency": "刚刚更新",
                            "description": "云音乐飙升榜",
                            "playCount": 12345,
                            "trackCount": 100,
                        }
                    ],
                },
            ),
            (
                200,
                {
                    "code": 200,
                    "data": {
                        "dailySongs": [
                            {
                                "id": 3001,
                                "name": "Daily Hit",
                                "ar": [{"name": "Singer"}],
                                "al": {"name": "Daily Alb", "picUrl": "https://img.example/d.jpg"},
                                "dt": 200000,
                                "reason": "超 80% 人播放",
                            }
                        ]
                    },
                },
            ),
            (
                200,
                {
                    "code": 200,
                    "data": [
                        {
                            "id": 4001,
                            "name": "FM Song",
                            "artists": [{"name": "FM Artist"}],
                            "album": {"name": "FM Alb", "picUrl": "https://img.example/fm.jpg"},
                            "duration": 195000,
                        }
                    ],
                },
            ),
        ]
        with patch.multiple(main.settings, netease_enabled=True):
            tl = await main.netease_toplist(limit=5)
            daily = await main.netease_recommend_songs(_make_request())
            fm = await main.netease_personal_fm(_make_request())

        self.assertEqual("19723756", tl["list"][0]["id"])
        self.assertEqual("飙升榜", tl["list"][0]["name"])
        self.assertFalse(daily["requires_login"])
        self.assertEqual("Daily Hit", daily["songs"][0]["name"])
        self.assertEqual("Daily Alb", daily["songs"][0]["album"]["name"])
        self.assertFalse(fm["requires_login"])
        self.assertEqual("FM Artist", fm["songs"][0]["ar"][0]["name"])
        self.assertEqual(195000, fm["songs"][0]["dt"])

        # Missing cookie reports requires_login cleanly without calling upstream
        with patch.multiple(main.settings, netease_enabled=True), patch.object(
            main, "_get_admin_cookie_or_none", return_value=None
        ):
            unauth_daily = await main.netease_recommend_songs(_make_request())
            unauth_fm = await main.netease_personal_fm(_make_request())
        self.assertTrue(unauth_daily["requires_login"])
        self.assertEqual([], unauth_daily["songs"])
        self.assertTrue(unauth_fm["requires_login"])

        # Respects netease_enabled toggle
        with patch.multiple(main.settings, netease_enabled=False):
            with self.assertRaises(HTTPException) as ctx:
                await main.netease_toplist()
            self.assertEqual(403, ctx.exception.status_code)

    def test_aio_entrypoint_forwards_random_cn_ip_env(self):
        import sys
        spec = importlib.util.spec_from_file_location("aio_entrypoint", Path("docker/aio-entrypoint.py"))
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        sys.modules["aio_entrypoint"] = mod
        spec.loader.exec_module(mod)
        specs = mod.build_service_specs({"TSBOT_ENABLE_NCM_API": "true", "TSBOT_NETEASE_RANDOM_CN_IP": "true"})
        ncm = next(s for s in specs if s.name == "ncm-api")
        self.assertEqual("true", ncm.env.get("ENABLE_RANDOM_CN_IP"))

    def test_score_cross_source_match_filters_instrumentals_and_mismatches(self):
        self.assertGreaterEqual(main._score_cross_source_match("晴天", "周杰伦", "晴天", "周杰伦"), 150)
        self.assertEqual(-1, main._score_cross_source_match("晴天", "周杰伦", "晴天 (伴奏)", "周杰伦"))
        self.assertEqual(-1, main._score_cross_source_match("晴天", "周杰伦", "晴天 (纯音乐)", "周杰伦"))
        self.assertEqual(-1, main._score_cross_source_match("晴天", "周杰伦", "晴天 (Live)", "翻唱歌手"))
        self.assertEqual(-1, main._score_cross_source_match("爱", "周杰伦", "爱", "路人甲"))
        studio = main._score_cross_source_match("有理想", "李荣浩", "有理想", "李荣浩")
        live = main._score_cross_source_match("有理想", "李荣浩", "有理想 (Live)", "李荣浩")
        self.assertGreater(studio, live)

    async def test_cross_source_unblock_recovers_grey_404_via_qqmusic_and_caches_ref(self):
        main._netease_unblock_ref_cache.clear()
        self.responses = [
            # First call: song_url_v1 (404), song_url_match (empty), song_detail (real NetEase track)
            (200, {"code": 200, "data": [{"id": 186016, "code": 404, "url": None, "fee": 0}]}),
            (200, {"code": 200, "data": [{"id": 186016, "code": 404, "url": None}]}),
            (200, {"code": 200, "songs": [{"id": 186016, "name": "晴天", "ar": [{"name": "周杰伦"}]}]}),
            # Second call: hits ref cache, skipping search
            (200, {"code": 200, "data": [{"id": 186016, "code": 404, "url": None, "fee": 0}]}),
            (200, {"code": 200, "data": [{"id": 186016, "code": 404, "url": None}]}),
            (200, {"code": 200, "songs": [{"id": 186016, "name": "晴天", "ar": [{"name": "周杰伦"}]}]}),
        ]

        class FakeQQClient:
            def __init__(self):
                self.search_calls = 0
                self.url_calls = []

            async def search_songs_simple(self, query: str, limit: int = 6):
                self.search_calls += 1
                return [
                    {"mid": "bad_inst", "name": "晴天 (伴奏)", "singer": [{"name": "周杰伦"}]},
                    {"mid": "0039MnYb0qxYhV", "name": "晴天", "singer": [{"name": "周杰伦"}]},
                ]

            async def get_music_url_simple(self, mid: str, quality: str = "320"):
                self.url_calls.append((mid, quality))
                if mid == "0039MnYb0qxYhV":
                    return "https://aqqmusic.tc.qq.com/M8000039MnYb0qxYhV.mp3?vkey=fresh"
                return None

        fake_qq = FakeQQClient()
        with (
            patch.multiple(
                main.settings,
                netease_unblock_enabled=True,
                netease_unblock_sources="",
                qqmusic_enabled=True,
                kugou_enabled=False,
            ),
            patch.object(main, "_get_admin_qqmusic_cookie_or_none", return_value="uin=12345; qqmusic_key=abc"),
            patch.object(main, "_new_user_qqmusic_client", return_value=fake_qq),
        ):
            res1 = await main.song_url("186016", "auto", session=None)
            res2 = await main.song_url("186016", "auto", session=None)

        self.assertEqual("https://aqqmusic.tc.qq.com/M8000039MnYb0qxYhV.mp3?vkey=fresh", res1["url"])
        self.assertTrue(res1["unblocked"])
        self.assertFalse(res1["trial"])
        self.assertEqual(res1["url"], res2["url"])
        self.assertEqual(1, fake_qq.search_calls)
        self.assertEqual(2, len(fake_qq.url_calls))
        main._netease_unblock_ref_cache.clear()

    async def test_cross_source_unblock_falls_back_to_kugou_when_qq_returns_none(self):
        main._netease_unblock_ref_cache.clear()
        self.responses = [
            (200, {"code": 200, "data": [{"id": 2001, "code": 404, "url": None, "fee": 0}]}),
            (200, {"code": 200, "data": [{"id": 2001, "code": 404, "url": None}]}),
            (200, {"code": 200, "songs": [{"id": 2001, "name": "夜曲", "ar": [{"name": "周杰伦"}]}]}),
        ]

        class EmptyQQClient:
            async def search_songs_simple(self, query: str, limit: int = 6):
                return []

            async def get_music_url_simple(self, mid: str, quality: str = "320"):
                return None

        class FakeKugou:
            async def search(self, query: str, limit: int = 6):
                return {"songs": [{"id": "kg_hash_1|1|1", "name": "夜曲", "artist": "周杰伦"}]}

            async def get_song_url(self, song_id: str, quality: str = "320"):
                return f"https://kugou.example/{song_id}.mp3"

        with (
            patch.multiple(
                main.settings,
                netease_unblock_enabled=True,
                netease_unblock_sources="",
                qqmusic_enabled=True,
                kugou_enabled=True,
            ),
            patch.object(main, "_get_admin_qqmusic_cookie_or_none", return_value=""),
            patch.object(main, "_new_user_qqmusic_client", return_value=EmptyQQClient()),
            patch.object(main, "kugou", FakeKugou()),
        ):
            res = await main.song_url("2001", "auto", session=None)

        self.assertEqual("https://kugou.example/kg_hash_1|1|1.mp3", res["url"])
        self.assertTrue(res["unblocked"])
        main._netease_unblock_ref_cache.clear()

    async def test_cross_source_unblock_does_not_mask_nonexistent_legacy_404_id(self):
        main._netease_unblock_ref_cache.clear()
        self.responses = [
            (200, {"code": 200, "data": [{"id": 42, "code": 404, "url": None, "fee": 0}]}),
            (200, {"code": 200, "data": [{"id": 42, "code": 404, "url": None}]}),
            (200, {"code": 200, "songs": []}),
        ]

        class NeverCalledQQ:
            async def search_songs_simple(self, query: str, limit: int = 6):
                raise AssertionError("QQ search must not run for nonexistent NetEase ID")

        with (
            patch.multiple(
                main.settings,
                netease_unblock_enabled=True,
                netease_unblock_sources="",
                qqmusic_enabled=True,
                kugou_enabled=False,
            ),
            patch.object(main, "_new_user_qqmusic_client", return_value=NeverCalledQQ()),
        ):
            with self.assertRaises(HTTPException) as ctx:
                await main.song_url("42", "auto", session=None)
        self.assertEqual(404, ctx.exception.status_code)

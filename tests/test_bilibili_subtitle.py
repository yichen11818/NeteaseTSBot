import unittest
from unittest.mock import patch

from backend import main

TRACKS = {
    "subtitle": {
        "subtitles": [
            {
                "lan": "ai-zh",
                "lan_doc": "中文（自动生成）",
                "subtitle_url": "//aisubtitle.hdslb.com/bfs/ai_subtitle/prod/a.json",
            },
            {
                "lan": "zh-CN",
                "lan_doc": "中文（中国）",
                "subtitle_url": "https://subtitle.bilibili.com/bfs/subtitle/b.json",
            },
        ]
    }
}


class BilibiliSubtitleCatalogTests(unittest.TestCase):
    def test_player_tracks_short_circuit_danmaku_fallback(self):
        player_tracks = [{"lan": "ai-zh", "subtitle_url": "https://example.test/a.json"}]
        with patch.object(
            main, "_fetch_bilibili_web_view_sync", return_value={"aid": 1, "cid": 2}
        ), patch.object(
            main, "_fetch_bilibili_player_subtitle_catalog_sync", return_value=player_tracks
        ), patch.object(
            main, "_fetch_bilibili_danmaku_subtitle_catalog_sync"
        ) as fallback:
            result = main._fetch_bilibili_subtitle_catalog_sync("BV1xx411c7mD", cookie="SESSDATA=a")
        self.assertEqual(player_tracks, result)
        fallback.assert_not_called()

    def test_empty_player_tracks_fall_through_to_danmaku(self):
        fallback_tracks = [{"lan": "ai-zh", "subtitle_url": "https://example.test/b.json"}]
        with patch.object(
            main, "_fetch_bilibili_web_view_sync", return_value={"aid": 1, "cid": 2}
        ), patch.object(
            main, "_fetch_bilibili_player_subtitle_catalog_sync", return_value=[]
        ), patch.object(
            main, "_fetch_bilibili_danmaku_subtitle_catalog_sync", return_value=fallback_tracks
        ) as fallback:
            result = main._fetch_bilibili_subtitle_catalog_sync("BV1xx411c7mD", cookie=None)
        self.assertEqual(fallback_tracks, result)
        fallback.assert_called_once_with("BV1xx411c7mD", aid=1, cid=2, cookie=None)

    def test_danmaku_catalog_queries_dm_view_with_aid_and_oid(self):
        with patch.object(main, "_request_bilibili_api_sync", return_value=TRACKS) as request:
            tracks = main._fetch_bilibili_danmaku_subtitle_catalog_sync(
                "BV1xx411c7mD", aid=114988823878223, cid=31553884024
            )
        self.assertEqual("/x/v2/dm/view", request.call_args.args[0])
        params = request.call_args.args[1]
        self.assertEqual(114988823878223, params["aid"])
        self.assertEqual(31553884024, params["oid"])
        self.assertEqual(1, params["type"])
        self.assertFalse(request.call_args.kwargs["sign"])

    def test_danmaku_catalog_normalizes_urls_and_flags_ai(self):
        with patch.object(main, "_request_bilibili_api_sync", return_value=TRACKS):
            tracks = main._fetch_bilibili_danmaku_subtitle_catalog_sync(
                "BV1xx411c7mD", aid=1, cid=2
            )
        self.assertEqual(2, len(tracks))
        self.assertEqual("https://aisubtitle.hdslb.com/bfs/ai_subtitle/prod/a.json", tracks[0]["subtitle_url"])
        self.assertTrue(tracks[0]["is_auto"])
        self.assertEqual("zh-CN", tracks[1]["lan"])
        self.assertFalse(tracks[1]["is_auto"])

    def test_danmaku_catalog_returns_empty_on_api_failure(self):
        with patch.object(
            main, "_request_bilibili_api_sync", side_effect=main.BilibiliPlaybackError(detail="blocked")
        ):
            tracks = main._fetch_bilibili_danmaku_subtitle_catalog_sync(
                "BV1xx411c7mD", aid=1, cid=2
            )
        self.assertEqual([], tracks)

    def test_danmaku_catalog_handles_missing_subtitle_block(self):
        with patch.object(main, "_request_bilibili_api_sync", return_value={}):
            tracks = main._fetch_bilibili_danmaku_subtitle_catalog_sync(
                "BV1xx411c7mD", aid=1, cid=2
            )
        self.assertEqual([], tracks)


if __name__ == "__main__":
    unittest.main()

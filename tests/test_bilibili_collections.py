import unittest
from unittest.mock import patch

from fastapi import HTTPException

from backend import bilibili_collections as bc


FAV_INFO = {"id": 3600132992, "title": "翻译过的歌~", "cnt_info": {"collect": 5}, "upper": {"name": "橘子"}}
FAV_PAGE_1 = {
    "medias": [
        {"type": 2, "bvid": "BV1wLaB6bEWn", "title": "歌曲 A", "duration": 215, "cover": "c1", "upper": {"name": "橘子"}},
        {"type": 2, "bvid": "BV1ocaZ66ETE", "title": "歌曲 B", "duration": 180, "cover": "c2"},
        {"type": 21, "bvid": "", "title": "已失效"},
    ],
    "has_more": True,
}
FAV_PAGE_2 = {
    "medias": [
        {"type": 2, "bvid": "BV1tuho6HE12", "title": "歌曲 C", "duration": 200, "cover": "c3"},
    ],
    "has_more": False,
}
SEASON_INFO = {"id": 2046621, "title": "样片日记", "media_count": 26, "mid": 946974, "upper": {"name": "影视飓风"}}
SEASON_PAGE_1 = {
    "archives": [
        {"bvid": "BV1be41127ft", "title": "第一集", "duration": 974, "pic": "p1"},
        {"bvid": "BV132421A7VN", "title": "第二集", "duration": 1059, "pic": "p2"},
    ],
    "page": {"page_num": 1, "page_size": 30, "total": 2},
}


class ParseCollectionUrlTests(unittest.TestCase):
    def test_list_ml_link(self):
        ref = bc.parse_collection_url(
            "https://www.bilibili.com/list/ml3600132992?oid=117365199077785&bvid=BV1wLaB6bEWn"
        )
        self.assertIsNotNone(ref)
        self.assertEqual(("fav", 3600132992), (ref.kind, ref.id))

    def test_space_favlist_link(self):
        ref = bc.parse_collection_url("https://space.bilibili.com/946974/favlist?fid=3600132992&ftype=create")
        self.assertEqual(("fav", 3600132992, 946974), (ref.kind, ref.id, ref.mid))

    def test_space_collection_link(self):
        ref = bc.parse_collection_url(
            "https://space.bilibili.com/946974/channel/collectiondetail?sid=2046621"
        )
        self.assertEqual(("season", 2046621, 946974), (ref.kind, ref.id, ref.mid))

    def test_plain_video_link_is_not_a_collection(self):
        self.assertIsNone(bc.parse_collection_url("https://www.bilibili.com/video/BV1be41127ft"))

    def test_foreign_host_rejected(self):
        self.assertIsNone(bc.parse_collection_url("https://evil.test/list/ml123"))

    def test_empty_value(self):
        self.assertIsNone(bc.parse_collection_url(""))

    def test_teamspeak_url_markup_is_unwrapped(self):
        ref = bc.parse_collection_url(
            "[URL]https://www.bilibili.com/list/ml123035108?oid=1&bvid=BV1cdXtY9EX8[/URL]"
        )
        self.assertEqual(("fav", 123035108), (ref.kind, ref.id))

        labelled = bc.parse_collection_url(
            "[url=https://space.bilibili.com/946974/favlist?fid=3600132992]收藏夹[/url]"
        )
        self.assertEqual(("fav", 3600132992, 946974), (labelled.kind, labelled.id, labelled.mid))

    def test_strip_chat_markup_leaves_plain_links(self):
        self.assertEqual(
            "https://www.bilibili.com/video/BV1xx411c7mD",
            bc.strip_chat_markup("https://www.bilibili.com/video/BV1xx411c7mD"),
        )


class FavPreviewTests(unittest.TestCase):
    def test_reads_pages_and_filters_dead_entries(self):
        pages = {"1": FAV_PAGE_1, "2": FAV_PAGE_2}

        def fake_request(path, params, *, cookie=None):
            if path == "/x/v3/fav/folder/info":
                return FAV_INFO
            return pages[str(params["pn"])]

        with patch.object(bc, "_request", side_effect=fake_request):
            preview = bc.fetch_fav_preview(bc.CollectionRef("fav", 3600132992))
        self.assertEqual("翻译过的歌~", preview.title)
        self.assertEqual(5, preview.total)
        self.assertEqual(["BV1wLaB6bEWn", "BV1ocaZ66ETE", "BV1tuho6HE12"], [i.bvid for i in preview.items])
        self.assertEqual(215000, preview.items[0].duration_ms)
        self.assertEqual("橘子", preview.items[0].artist)

    def test_limit_truncates(self):
        def fake_request(path, params, *, cookie=None):
            return FAV_INFO if path.endswith("folder/info") else FAV_PAGE_1

        with patch.object(bc, "_request", side_effect=fake_request):
            preview = bc.fetch_fav_preview(bc.CollectionRef("fav", 1), limit=1)
        self.assertEqual(1, len(preview.items))
        self.assertTrue(preview.truncated)


class SeasonPreviewTests(unittest.TestCase):
    def test_reads_season_with_mid_from_info(self):
        def fake_request(path, params, *, cookie=None):
            if path == "/x/v1/medialist/info":
                return SEASON_INFO
            return SEASON_PAGE_1

        with patch.object(bc, "_request", side_effect=fake_request):
            preview = bc.fetch_season_preview(bc.CollectionRef("season", 2046621))
        self.assertEqual("样片日记", preview.title)
        self.assertEqual(26, preview.total)
        self.assertEqual(946974, preview.mid)
        self.assertEqual(["BV1be41127ft", "BV132421A7VN"], [i.bvid for i in preview.items])
        self.assertEqual(974000, preview.items[0].duration_ms)

    def test_follows_page_total(self):
        calls = []

        def fake_request(path, params, *, cookie=None):
            if path == "/x/v1/medialist/info":
                return SEASON_INFO
            calls.append(params["page_num"])
            if params["page_num"] == 1:
                return {"archives": [{"bvid": "BV1", "title": "a", "duration": 10}],
                        "page": {"page_num": 1, "page_size": 30, "total": 31}}
            return {"archives": [{"bvid": "BV2", "title": "b", "duration": 10}],
                    "page": {"page_num": 2, "page_size": 30, "total": 31}}

        with patch.object(bc, "_request", side_effect=fake_request):
            preview = bc.fetch_season_preview(bc.CollectionRef("season", 2046621))
        self.assertEqual([1, 2], calls)
        self.assertEqual(["BV1", "BV2"], [i.bvid for i in preview.items])

    def test_missing_mid_raises(self):
        with patch.object(bc, "_request", return_value={"title": "x"}):
            with self.assertRaises(HTTPException):
                bc.fetch_season_preview(bc.CollectionRef("season", 1))


class SeasonRefFromViewTests(unittest.TestCase):
    def test_reads_ugc_season(self):
        view = {"ugc_season": {"id": 2046621, "mid": 946974, "title": "样片日记"}}
        ref = bc.season_ref_from_view(view)
        self.assertEqual(("season", 2046621, 946974), (ref.kind, ref.id, ref.mid))

    def test_owner_fallback(self):
        view = {"ugc_season": {"id": 7, "owner": {"mid": 42}}}
        self.assertEqual(42, bc.season_ref_from_view(view).mid)

    def test_absent_returns_none(self):
        self.assertIsNone(bc.season_ref_from_view({}))
        self.assertIsNone(bc.season_ref_from_view({"ugc_season": None}))


if __name__ == "__main__":
    unittest.main()

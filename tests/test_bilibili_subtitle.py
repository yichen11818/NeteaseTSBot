import unittest
from unittest.mock import patch

from backend import main
from tests.test_bilibili_proto import _message, _track


class _FakeResponse:
    def __init__(self, content: bytes):
        self.content = content

    def raise_for_status(self):
        pass


def _client_factory(content: bytes):
    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *exc_info):
            return False

        def get(self, url, params=None):
            return _FakeResponse(content)

    return FakeClient


def _tracks_payload():
    return _message(
        1,
        _message(3, _track(11, "ai-zh", "中文（AI）", "//aisubtitle.hdslb.com/a.json")),
    )


class BilibiliSubtitleCatalogTests(unittest.TestCase):
    def test_player_tracks_short_circuit_protobuf(self):
        player_tracks = [{"lan": "ai-zh", "subtitle_url": "https://example.test/a.json"}]
        with patch.object(
            main, "_fetch_bilibili_web_view_sync", return_value={"aid": 1, "cid": 2}
        ), patch.object(
            main, "_fetch_bilibili_player_subtitle_catalog_sync", return_value=player_tracks
        ), patch.object(
            main, "_fetch_bilibili_protobuf_subtitle_catalog_sync"
        ) as protobuf:
            result = main._fetch_bilibili_subtitle_catalog_sync("BV1xx411c7mD", cookie="SESSDATA=a")
        self.assertEqual(player_tracks, result)
        protobuf.assert_not_called()

    def test_empty_player_tracks_fall_through_to_protobuf(self):
        protobuf_tracks = [{"lan": "ai-zh", "subtitle_url": "https://example.test/b.json"}]
        with patch.object(
            main, "_fetch_bilibili_web_view_sync", return_value={"aid": 1, "cid": 2}
        ), patch.object(
            main, "_fetch_bilibili_player_subtitle_catalog_sync", return_value=[]
        ), patch.object(
            main, "_fetch_bilibili_protobuf_subtitle_catalog_sync", return_value=protobuf_tracks
        ) as protobuf:
            result = main._fetch_bilibili_subtitle_catalog_sync("BV1xx411c7mD", cookie="SESSDATA=a")
        self.assertEqual(protobuf_tracks, result)
        protobuf.assert_called_once_with("BV1xx411c7mD", aid=1, cid=2, cookie="SESSDATA=a")

    def test_protobuf_catalog_is_empty_without_cookie(self):
        calls = []

        class CountingClient:
            def __init__(self, **kwargs):
                calls.append(kwargs)

            def __enter__(self):
                return self

            def __exit__(self, *exc_info):
                return False

            def get(self, url, params=None):
                return _FakeResponse(_tracks_payload())

        with patch.object(main.httpx, "Client", CountingClient):
            result = main._fetch_bilibili_protobuf_subtitle_catalog_sync(
                "BV1xx411c7mD", aid=1, cid=2, cookie=None
            )
        self.assertEqual([], result)
        self.assertEqual([], calls)

    def test_protobuf_catalog_normalizes_urls_and_flags_ai(self):
        with patch.object(main.httpx, "Client", _client_factory(_tracks_payload())):
            result = main._fetch_bilibili_protobuf_subtitle_catalog_sync(
                "BV1xx411c7mD", aid=1, cid=2, cookie="SESSDATA=a"
            )
        self.assertEqual(1, len(result))
        self.assertEqual("https://aisubtitle.hdslb.com/a.json", result[0]["subtitle_url"])
        self.assertEqual("ai-zh", result[0]["lan"])
        self.assertTrue(result[0]["is_auto"])

    def test_protobuf_catalog_ignores_json_error_body(self):
        with patch.object(main.httpx, "Client", _client_factory(b'{"code":-101}')):
            result = main._fetch_bilibili_protobuf_subtitle_catalog_sync(
                "BV1xx411c7mD", aid=1, cid=2, cookie="SESSDATA=expired"
            )
        self.assertEqual([], result)


if __name__ == "__main__":
    unittest.main()

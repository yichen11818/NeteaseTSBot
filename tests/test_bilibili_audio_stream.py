import unittest
from unittest.mock import patch

from backend import main


def stream(stream_id: int, url: str = "", **extra):
    payload = {"id": stream_id, "baseUrl": url or f"https://example.test/{stream_id}.m4s"}
    payload.update(extra)
    return payload


class BilibiliAudioStreamTests(unittest.TestCase):
    def test_picks_highest_audio_id_regardless_of_order(self):
        dash = {"audio": [stream(30216), stream(30280), stream(30232)]}
        url, suffix = main._select_bilibili_audio_stream(dash)
        self.assertTrue(url.endswith("30280.m4s"))
        self.assertEqual(".m4s", suffix)

    def test_prefers_hires_and_dolby_when_available(self):
        dash = {"audio": [stream(30280), stream(30251, codecs="flac")]}
        url, suffix = main._select_bilibili_audio_stream(dash)
        self.assertTrue(url.endswith("30251.m4s"))
        self.assertEqual(".flac", suffix)

    def test_ties_break_on_bandwidth(self):
        dash = {
            "audio": [
                stream(30280, "https://example.test/low.m4s", bandwidth=1000),
                stream(30280, "https://example.test/high.m4s", bandwidth=9000),
            ]
        }
        url, _ = main._select_bilibili_audio_stream(dash)
        self.assertEqual("https://example.test/high.m4s", url)

    def test_falls_back_to_backup_url(self):
        dash = {
            "audio": [
                {
                    "id": 30280,
                    "base_url": "",
                    "backup_url": ["https://example.test/backup.m4s"],
                }
            ]
        }
        url, _ = main._select_bilibili_audio_stream(dash)
        self.assertEqual("https://example.test/backup.m4s", url)

    def test_single_low_quality_stream_is_kept(self):
        url, suffix = main._select_bilibili_audio_stream({"audio": [stream(30216)]})
        self.assertTrue(url.endswith("30216.m4s"))
        self.assertEqual(".m4s", suffix)

    def test_ignores_malformed_entries(self):
        dash = {"audio": ["nope", None, stream(30232)]}
        url, _ = main._select_bilibili_audio_stream(dash)
        self.assertTrue(url.endswith("30232.m4s"))

    def test_missing_dash_falls_back_to_durl(self):
        payload = {"durl": [{"url": "https://example.test/video.mp4"}]}
        url, suffix = main._extract_bilibili_playurl_download_target(payload)
        self.assertEqual("https://example.test/video.mp4", url)
        self.assertEqual(".mp4", suffix)

    def test_empty_payload_returns_empty_target(self):
        self.assertEqual(("", ""), main._extract_bilibili_playurl_download_target({}))
        self.assertEqual(("", ""), main._select_bilibili_audio_stream(None))

    def test_playurl_requests_all_quality_bits(self):
        with patch.object(main, "_request_bilibili_api_sync", return_value={}) as request:
            main._fetch_bilibili_playurl_sync("BV1xx411c7mD", 62131, dash=True, cookie="SESSDATA=x")
        params = request.call_args.args[1]
        self.assertEqual(4048, params["fnval"])
        self.assertEqual(127, params["qn"])
        self.assertEqual(1, params["fourk"])
        self.assertEqual(62131, params["cid"])
        self.assertEqual("SESSDATA=x", request.call_args.kwargs["cookie"])
        self.assertFalse(request.call_args.kwargs["sign"])

    def test_non_dash_playurl_keeps_plain_flv_request(self):
        with patch.object(main, "_request_bilibili_api_sync", return_value={}) as request:
            main._fetch_bilibili_playurl_sync("BV1xx411c7mD", 62131, dash=False)
        self.assertEqual(0, request.call_args.args[1]["fnval"])


if __name__ == "__main__":
    unittest.main()

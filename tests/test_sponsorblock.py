from pathlib import Path
import tempfile
import unittest

from backend.universal_sources import (
    is_youtube_url,
    parse_sponsorblock_categories,
    resolve_ytdlp_playback,
)


class SponsorBlockTests(unittest.TestCase):
    def test_parse_categories_filters_invalid_and_sorts(self):
        self.assertEqual(
            ["music_offtopic", "selfpromo", "sponsor"],
            parse_sponsorblock_categories("sponsor, invalid_cat; MUSIC_OFFTOPIC , selfpromo, sponsor"),
        )
        self.assertEqual([], parse_sponsorblock_categories(""))
        self.assertEqual([], parse_sponsorblock_categories("bogus"))

    def test_is_youtube_url(self):
        self.assertTrue(is_youtube_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ"))
        self.assertTrue(is_youtube_url("https://music.youtube.com/watch?v=dQw4w9WgXcQ"))
        self.assertTrue(is_youtube_url("https://youtu.be/dQw4w9WgXcQ"))
        self.assertFalse(is_youtube_url("https://soundcloud.com/user/track"))
        self.assertFalse(is_youtube_url("https://youtube.com.evil.com/watch?v=dQw4w9WgXcQ"))

    def test_resolve_ytdlp_playback_attaches_sponsorblock_postprocessors_and_isolates_cache(self):
        recorded_opts: list[dict] = []

        class FakeYDL:
            def __init__(self, opts):
                self.opts = opts
                recorded_opts.append(opts)

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def extract_info(self, url, download=False):
                if not download:
                    return {"id": "dQw4w9WgXcQ", "title": "Test Video", "duration": 180, "webpage_url": url}
                out_path = Path(self.opts["outtmpl"].replace("%(ext)s", "m4a"))
                out_path.write_bytes(b"audio-bytes")
                return {
                    "id": "dQw4w9WgXcQ",
                    "title": "Test Video",
                    "duration": 180,
                    "webpage_url": url,
                    "requested_downloads": [{"filepath": str(out_path)}],
                }

        fake_mod = type("FakeYtDlp", (), {"YoutubeDL": FakeYDL})
        with tempfile.TemporaryDirectory() as tmp:
            res = resolve_ytdlp_playback(
                "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                cache_dir=Path(tmp),
                resolve_dns=False,
                sponsorblock_enabled=True,
                sponsorblock_categories="sponsor,music_offtopic",
                yt_dlp_module=fake_mod,
            )
            self.assertIn("_sb_", Path(res.cached_path).stem)
            dl_opts = recorded_opts[-1]
            pps = dl_opts.get("postprocessors") or []
            self.assertEqual(["SponsorBlock", "ModifyChapters"], [p["key"] for p in pps])
            self.assertEqual(["music_offtopic", "sponsor"], pps[0]["categories"])
            self.assertEqual(["music_offtopic", "sponsor"], pps[1]["remove_sponsor_segments"])

    def test_sponsorblock_download_failure_falls_back_to_clean_download(self):
        calls: list[dict] = []

        class FallbackYDL:
            def __init__(self, opts):
                self.opts = opts
                calls.append(opts)

            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def extract_info(self, url, download=False):
                if not download:
                    return {"id": "dQw4w9WgXcQ", "title": "Fallback Video", "duration": 120, "webpage_url": url}
                if self.opts.get("postprocessors"):
                    raise RuntimeError("sponsor.ajay.app timed out")
                out_path = Path(self.opts["outtmpl"].replace("%(ext)s", "opus"))
                out_path.write_bytes(b"fallback-audio")
                return {
                    "id": "dQw4w9WgXcQ",
                    "title": "Fallback Video",
                    "duration": 120,
                    "webpage_url": url,
                    "requested_downloads": [{"filepath": str(out_path)}],
                }

        fake_mod = type("FakeYtDlp", (), {"YoutubeDL": FallbackYDL})
        with tempfile.TemporaryDirectory() as tmp:
            res = resolve_ytdlp_playback(
                "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                cache_dir=Path(tmp),
                resolve_dns=False,
                sponsorblock_enabled=True,
                sponsorblock_categories="sponsor",
                yt_dlp_module=fake_mod,
            )
            self.assertTrue(Path(res.cached_path).is_file())
            self.assertNotIn("_sb_", Path(res.cached_path).stem)
            # 1 probe + 1 failed SB download + 1 fallback clean download
            self.assertEqual(3, len(calls))
            self.assertIsNone(calls[-1].get("postprocessors"))


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from backend.universal_sources import (
    UniversalSourceError,
    build_direct_url_track,
    collect_local_tracks,
    encode_ytdlp_source,
    list_local_audio,
    materialize_ytdlp_cookies,
    parse_audio_filename,
    read_sidecar_lrc,
    resolve_local_playback_path,
    resolve_safe_local_path,
    resolve_ytdlp_playback,
    resolve_ytdlp_url,
    search_ytdlp,
    split_ytdlp_source,
    strip_chat_url,
    validate_http_url,
)


class _FakeYoutubeDL:
    def __init__(self, handler):
        self._handler = handler

    def __call__(self, opts):
        self._opts = opts
        return self

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def extract_info(self, target, download=False):
        return self._handler(target, download, self._opts)


class _FakeYtDlpModule:
    def __init__(self, handler):
        self.YoutubeDL = _FakeYoutubeDL(handler)


class UniversalSourcesTests(unittest.TestCase):
    def test_strip_chat_url_handles_ts_bbcode_and_discord_brackets(self):
        self.assertEqual(
            "https://youtu.be/dQw4w9WgXcQ",
            strip_chat_url("[URL]https://youtu.be/dQw4w9WgXcQ[/URL]"),
        )
        self.assertEqual(
            "https://example.com/song.mp3",
            strip_chat_url("[url=https://example.com]https://example.com/song.mp3[/url]"),
        )
        self.assertEqual(
            "https://soundcloud.com/a/b",
            strip_chat_url("<https://soundcloud.com/a/b>"),
        )

    def test_validate_http_url_blocks_ssrf_and_non_http(self):
        for bad in (
            "",
            "file:///etc/passwd",
            "ftp://example.com/a.mp3",
            "javascript:alert(1)",
            "http://127.0.0.1:8009/health",
            "http://localhost:3000/",
            "http://foo.local/stream.mp3",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.5/radio.ogg",
            "http://192.168.1.10/song.flac",
            "http://[::1]:8080/a.mp3",
            "http://[::ffff:127.0.0.1]/a.mp3",
            "https://example.com/bad url.mp3",
        ):
            with self.subTest(url=bad):
                with self.assertRaises(UniversalSourceError):
                    validate_http_url(bad, allow_private=False, resolve_dns=False)

        # Public IP literal allowed
        self.assertEqual(
            "https://1.1.1.1/stream.mp3",
            validate_http_url("https://1.1.1.1/stream.mp3", allow_private=False, resolve_dns=False),
        )
        # Private allowed when explicitly enabled
        self.assertEqual(
            "http://192.168.1.10/song.flac",
            validate_http_url("http://192.168.1.10/song.flac", allow_private=True, resolve_dns=False),
        )

    def test_validate_http_url_blocks_dns_rebinding_to_private_ip(self):
        fake_addrinfo = [(2, 1, 6, "", ("127.0.0.1", 80))]
        with patch("backend.universal_sources.socket.getaddrinfo", return_value=fake_addrinfo):
            with self.assertRaises(UniversalSourceError) as ctx:
                validate_http_url("http://rebind.example.com/audio.mp3", allow_private=False, resolve_dns=True)
            self.assertEqual(403, ctx.exception.status_code)

    def test_direct_url_track_infers_metadata(self):
        track = build_direct_url_track(
            "https://cdn.example.com/music/City%20Lights.flac",
            allow_private=False,
            resolve_dns=False,
        )
        self.assertTrue(track["track_id"].startswith("url:"))
        self.assertLessEqual(len(track["track_id"]), 24)
        self.assertEqual("City Lights", track["title"])
        self.assertEqual("cdn.example.com", track["artist"])

    def test_local_audio_browse_search_containment_and_sidecar_lrc(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "music"
            (root / "OST").mkdir(parents=True)
            (root / ".hidden").mkdir()
            (root / ".hidden" / "secret.mp3").write_bytes(b"abc")
            outside = Path(tmp) / "outside.mp3"
            outside.write_bytes(b"nope")

            song1 = root / "OST" / "01 - Joe Hisaishi - Summer.flac"
            song1.write_bytes(b"fLaC0000")
            lrc1 = root / "OST" / "01 - Joe Hisaishi - Summer.lrc"
            lrc1.write_text("[00:01.00]Hello summer\n", encoding="utf-8")

            song2 = root / "LoFi Beat.mp3"
            song2.write_bytes(b"ID30000")
            (root / "readme.txt").write_text("ignore me", encoding="utf-8")

            title, artist, album = parse_audio_filename(song1, root)
            self.assertEqual(("Summer", "Joe Hisaishi", "OST"), (title, artist, album))

            top = list_local_audio(root)
            self.assertTrue(top["exists"])
            self.assertEqual([{"name": "OST", "path": "OST"}], top["directories"])
            self.assertEqual(1, top["total"])
            self.assertEqual("LoFi Beat.mp3", top["items"][0]["filename"])

            found = list_local_audio(root, query="summer")
            self.assertEqual(1, found["total"])
            self.assertTrue(found["items"][0]["has_lyrics"])
            self.assertEqual("OST/01 - Joe Hisaishi - Summer.flac", found["items"][0]["path"])

            self.assertIn("Hello summer", read_sidecar_lrc(song1, root))

            # Traversal & hidden files rejected
            for bad in ("../outside.mp3", "OST/../../outside.mp3", ".hidden/secret.mp3", "/etc/passwd"):
                with self.subTest(path=bad):
                    with self.assertRaises(UniversalSourceError) as ctx:
                        resolve_safe_local_path(root, bad)
                    self.assertEqual(403, ctx.exception.status_code)

            with self.assertRaises(UniversalSourceError):
                resolve_local_playback_path(root, str(outside))

            all_tracks = collect_local_tracks(root, "", recursive=True)
            self.assertEqual(2, len(all_tracks))

    def test_ytdlp_search_and_playlist_cap(self):
        def handler(target, download, opts):
            if target.startswith("ytsearch"):
                return {
                    "entries": [
                        {
                            "id": "abc123",
                            "title": "Synthwave Night",
                            "uploader": "RetroFM",
                            "duration": 245,
                            "ie_key": "Youtube",
                            "thumbnail": "https://i.ytimg.com/vi/abc123/hqdefault.jpg",
                        },
                        {"id": "del1", "title": "[Deleted video]", "webpage_url": "https://youtu.be/del1"},
                    ]
                }
            return {
                "title": "Chill Mix",
                "entries": [
                    {"id": f"v{i}", "title": f"Track {i}", "duration": 180, "webpage_url": f"https://www.youtube.com/watch?v=v{i}"}
                    for i in range(5)
                ] + [
                    {"id": "long", "title": "10 Hour Rain", "duration": 36000, "webpage_url": "https://www.youtube.com/watch?v=long"}
                ],
            }

        fake_mod = _FakeYtDlpModule(handler)
        results = search_ytdlp("synthwave", limit=5, yt_dlp_module=fake_mod)
        self.assertEqual(1, len(results))
        self.assertEqual("https://www.youtube.com/watch?v=abc123", results[0]["webpage_url"])
        self.assertEqual(245000, results[0]["duration_ms"])

        resolved = resolve_ytdlp_url(
            "https://www.youtube.com/playlist?list=PL123",
            allow_playlist=True,
            max_playlist_items=3,
            max_duration_minutes=60,
            resolve_dns=False,
            yt_dlp_module=fake_mod,
        )
        self.assertTrue(resolved["is_playlist"])
        self.assertTrue(resolved["truncated"])
        self.assertEqual(3, len(resolved["items"]))
        self.assertEqual("Chill Mix", resolved["playlist_title"])

    def test_ytdlp_download_cache_and_live_stream(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache_dir = Path(tmp) / "ytdlp"
            calls = []

            def handler(target, download, opts):
                calls.append(download)
                if "live" in target:
                    return {
                        "id": "live1",
                        "title": "Lofi Girl Radio",
                        "is_live": True,
                        "url": "https://manifest.example.com/live.m3u8",
                        "webpage_url": target,
                    }
                if download:
                    out = Path(opts["outtmpl"].replace("%(ext)s", "webm"))
                    out.write_bytes(b"WEBM_AUDIO_DATA")
                return {
                    "id": "vid1",
                    "title": "Demo Song",
                    "uploader": "Artist",
                    "duration": 120,
                    "webpage_url": target,
                }

            fake_mod = _FakeYtDlpModule(handler)
            res1 = resolve_ytdlp_playback(
                "https://www.youtube.com/watch?v=vid1",
                cache_dir=cache_dir,
                resolve_dns=False,
                yt_dlp_module=fake_mod,
            )
            self.assertTrue(Path(res1.playback_target).is_file())
            self.assertEqual([False, True], calls)

            # Second call reuses cache without invoking yt-dlp again
            encoded = encode_ytdlp_source(res1.webpage_url, res1.cached_path)
            wp, cp = split_ytdlp_source(encoded)
            self.assertEqual("https://www.youtube.com/watch?v=vid1", wp)
            self.assertEqual(res1.cached_path, cp)
            res2 = resolve_ytdlp_playback(
                encoded,
                cache_dir=cache_dir,
                resolve_dns=False,
                yt_dlp_module=fake_mod,
            )
            self.assertEqual(res1.cached_path, res2.cached_path)
            self.assertEqual([False, True], calls)

            # Live stream returns stream URL directly without downloading
            live_res = resolve_ytdlp_playback(
                "https://www.youtube.com/watch?v=live1",
                cache_dir=cache_dir,
                resolve_dns=False,
                yt_dlp_module=fake_mod,
            )
            self.assertEqual("https://manifest.example.com/live.m3u8", live_res.playback_target)
            self.assertEqual("", live_res.cached_path)

    def test_materialize_ytdlp_cookies(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "cookies.txt"
            out = materialize_ytdlp_cookies("# Netscape HTTP Cookie File\nfoo", "", target)
            self.assertEqual(str(target), out)
            self.assertTrue(target.is_file())
            out2 = materialize_ytdlp_cookies("", "/custom/cookies.txt", target)
            self.assertEqual("/custom/cookies.txt", out2)
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()

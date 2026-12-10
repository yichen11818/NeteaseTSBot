import json
import unittest
from unittest.mock import AsyncMock, patch

from backend.song_ref import resolve_share_text
from backend.spotify_bridge import (
    SpotifyBridgeError,
    SpotifyRef,
    fetch_spotify_metadata,
    parse_spotify_embed_html,
    parse_spotify_ref,
)


def _embed_html(entity: dict) -> str:
    payload = {
        "props": {
            "pageProps": {
                "state": {
                    "data": {
                        "entity": entity,
                    }
                }
            }
        }
    }
    return f'<html><head></head><body><script id="__NEXT_DATA__" type="application/json">{json.dumps(payload)}</script></body></html>'


class SpotifyBridgeParsingTests(unittest.TestCase):
    def test_parse_track_playlist_album_and_localized_urls(self):
        t = parse_spotify_ref("https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT?si=abc")
        self.assertEqual(SpotifyRef("track", "4cOdK2wGLETKBW3PvgPWqT"), t)

        localized = parse_spotify_ref("https://open.spotify.com/intl-zh/track/4cOdK2wGLETKBW3PvgPWqT")
        self.assertEqual(SpotifyRef("track", "4cOdK2wGLETKBW3PvgPWqT"), localized)

        pl = parse_spotify_ref("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M")
        self.assertEqual(SpotifyRef("playlist", "37i9dQZF1DXcBWIGoYBM5M"), pl)

        al = parse_spotify_ref("https://open.spotify.com/album/1DFixLWuPkv3KT3TnV35m3")
        self.assertEqual(SpotifyRef("album", "1DFixLWuPkv3KT3TnV35m3"), al)

        uri = parse_spotify_ref("spotify:track:4cOdK2wGLETKBW3PvgPWqT")
        self.assertEqual(SpotifyRef("track", "4cOdK2wGLETKBW3PvgPWqT"), uri)

    def test_rejects_spoofed_hosts(self):
        self.assertIsNone(parse_spotify_ref("https://open.spotify.com.evil.com/track/4cOdK2wGLETKBW3PvgPWqT"))
        self.assertIsNone(parse_spotify_ref("http://127.0.0.1:8080/track/4cOdK2wGLETKBW3PvgPWqT"))

    def test_parse_embed_track_and_playlist(self):
        ref = SpotifyRef("track", "4cOdK2wGLETKBW3PvgPWqT")
        html = _embed_html({
            "name": "Never Gonna Give You Up",
            "artists": [{"name": "Rick Astley"}],
            "duration": 213573,
            "coverArt": {"sources": [{"url": "https://i.scdn.co/image/cover1"}]},
        })
        col = parse_spotify_embed_html(html, ref)
        self.assertIsNotNone(col)
        assert col is not None
        self.assertEqual("track", col.kind)
        self.assertEqual(1, len(col.tracks))
        self.assertEqual("Never Gonna Give You Up", col.tracks[0].title)
        self.assertEqual("Rick Astley", col.tracks[0].artist)
        self.assertEqual(213573, col.tracks[0].duration_ms)
        self.assertEqual("https://i.scdn.co/image/cover1", col.tracks[0].artwork_url)

        pl_ref = SpotifyRef("playlist", "37i9dQZF1DXcBWIGoYBM5M")
        pl_html = _embed_html({
            "name": "Today's Top Hits",
            "trackList": [
                {"title": "Song A", "subtitle": "Artist A,\u00a0Artist B", "duration": 180000, "uri": "spotify:track:aaa"},
                {"title": "Song B", "subtitle": "Artist C", "duration": 200000, "uri": "spotify:track:bbb"},
            ],
        })
        pl_col = parse_spotify_embed_html(pl_html, pl_ref, max_tracks=1)
        self.assertIsNotNone(pl_col)
        assert pl_col is not None
        self.assertEqual("Today's Top Hits", pl_col.title)
        self.assertEqual(1, len(pl_col.tracks))
        self.assertEqual("Artist A, Artist B", pl_col.tracks[0].artist)


class SpotifyBridgeAsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_oembed_fallback_when_embed_html_unparseable(self):
        ref = SpotifyRef("track", "4cOdK2wGLETKBW3PvgPWqT")

        async def fake_fetch(url: str) -> tuple[int, str]:
            if "/embed/" in url:
                return 200, "<html>no next data</html>"
            if "/oembed?" in url:
                return 200, json.dumps({"title": "Fallback Track", "thumbnail_url": "https://i.scdn.co/thumb.jpg"})
            return 404, ""

        col = await fetch_spotify_metadata(ref, fetcher=fake_fetch)
        self.assertEqual("Fallback Track", col.title)
        self.assertEqual("https://i.scdn.co/thumb.jpg", col.tracks[0].artwork_url)

    async def test_raises_404_when_embed_and_oembed_fail(self):
        ref = SpotifyRef("playlist", "37i9dQZF1DXcBWIGoYBM5M")

        async def fake_fetch(_url: str) -> tuple[int, str]:
            return 404, ""

        with self.assertRaises(SpotifyBridgeError) as ctx:
            await fetch_spotify_metadata(ref, fetcher=fake_fetch)
        self.assertEqual(404, ctx.exception.status_code)

    async def test_song_ref_resolves_spotify_short_link_and_direct_link(self):
        direct = await resolve_share_text("听听这首 https://open.spotify.com/intl-zh/track/4cOdK2wGLETKBW3PvgPWqT?si=123")
        self.assertIsNotNone(direct)
        assert direct is not None
        self.assertEqual("song", direct.kind)
        self.assertEqual("spotify", direct.platform)
        self.assertEqual("4cOdK2wGLETKBW3PvgPWqT", direct.item_id)

        pl = await resolve_share_text("https://open.spotify.com/album/1DFixLWuPkv3KT3TnV35m3")
        self.assertIsNotNone(pl)
        assert pl is not None
        self.assertEqual("playlist", pl.kind)
        self.assertEqual("spotify", pl.platform)
        self.assertEqual("album:1DFixLWuPkv3KT3TnV35m3", pl.item_id)

        async def fake_redirect(_url: str) -> tuple[int, str | None]:
            return 302, "https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT"

        with patch("backend.song_ref.validate_http_url", side_effect=lambda u, **kw: u):
            short = await resolve_share_text("https://spotify.link/abc123XYZ", fetcher=fake_redirect)
        self.assertIsNotNone(short)
        assert short is not None
        self.assertEqual("spotify", short.platform)
        self.assertEqual("4cOdK2wGLETKBW3PvgPWqT", short.item_id)


if __name__ == "__main__":
    unittest.main()

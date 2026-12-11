import asyncio
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.main as main_mod
from backend.models import Base, HistoryItem, QueueItem
from backend.runtime_config import DEFINITION_BY_KEY, initialize_runtime_settings


class WebEnhancementsBackendTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        with self.Session() as seed:
            with patch("backend.runtime_config.write_voice_config", return_value="rev-0"):
                initialize_runtime_settings(seed)

        def _override_session():
            s = self.Session()
            try:
                yield s
            finally:
                s.close()

        main_mod.app.dependency_overrides[main_mod.get_session] = _override_session
        self.client = TestClient(main_mod.app)

    def tearDown(self):
        main_mod._cancel_sleep_timer(broadcast=False)
        main_mod.app.dependency_overrides.pop(main_mod.get_session, None)
        self.engine.dispose()

    def test_queue_deduplicate_and_shuffle_preserve_currently_playing(self):
        with self.Session() as s:
            r1 = QueueItem(track_id="netease:1", title="Song A", artist="Art", source_url="", sort_rank=1)
            r2 = QueueItem(track_id="netease:2", title="Song B", artist="Art", source_url="", sort_rank=2)
            r3 = QueueItem(track_id="netease:1", title="Song A dup", artist="Art", source_url="", sort_rank=3)
            r4 = QueueItem(track_id="netease:3", title="Song C", artist="Art", source_url="", sort_rank=4)
            s.add_all([r1, r2, r3, r4])
            s.commit()
            playing_id = r3.id

        with patch.object(main_mod, "_current_queue_item_id", playing_id):
            res = self.client.post("/queue/deduplicate")
            self.assertEqual(200, res.status_code)
            data = res.json()
            self.assertEqual(1, data["removed"])
            self.assertEqual(3, data["remaining"])

            # Verify playing item was preserved while its duplicate was removed.
            q_ids = [item["id"] for item in self.client.get("/queue").json()]
            self.assertIn(playing_id, q_ids)
            self.assertEqual(3, len(q_ids))

            # Shuffle preserves playing_id at index 0.
            shuf = self.client.post("/queue/shuffle-order")
            self.assertEqual(200, shuf.status_code)
            self.assertEqual(3, shuf.json()["count"])
            q_after = [item["id"] for item in self.client.get("/queue").json()]
            self.assertEqual(playing_id, q_after[0])

    def test_sleep_timer_http_crud_and_validation(self):
        r0 = self.client.get("/voice/sleep-timer")
        self.assertEqual(200, r0.status_code)
        self.assertFalse(r0.json()["active"])

        r_bad = self.client.put("/voice/sleep-timer", json={"mode": "invalid"})
        self.assertEqual(400, r_bad.status_code)
        r_bad_min = self.client.put("/voice/sleep-timer", json={"mode": "minutes", "minutes": 0})
        self.assertEqual(400, r_bad_min.status_code)

        r1 = self.client.put("/voice/sleep-timer", json={"mode": "after_track"})
        self.assertEqual(200, r1.status_code)
        self.assertTrue(r1.json()["active"])
        self.assertEqual("after_track", r1.json()["mode"])

        r2 = self.client.put("/voice/sleep-timer", json={"mode": "minutes", "minutes": 30})
        self.assertEqual(200, r2.status_code)
        self.assertTrue(r2.json()["active"])
        self.assertGreater(r2.json()["remaining_seconds"], 1700)

        r3 = self.client.delete("/voice/sleep-timer")
        self.assertEqual(200, r3.status_code)
        self.assertFalse(r3.json()["active"])

    def test_history_stats_aggregates_tracks_requesters_sources_and_hours(self):
        with self.Session() as s:
            s.add_all([
                HistoryItem(track_id="netease:10", title="Song X", artist="Artist 1", duration=180_000, cover_url="https://img/x", source_url="", requested_by="Alice"),
                HistoryItem(track_id="netease:10", title="Song X", artist="Artist 1", duration=180_000, cover_url="https://img/x", source_url="", requested_by="Bob"),
                HistoryItem(track_id="bilibili:BV1xx411c7mD", title="Bili Y", artist="UP", duration=240_000, cover_url="", source_url="", requested_by="Alice"),
                HistoryItem(track_id="jellyfin:jf123", title="JF Track", artist="Local", duration=200_000, cover_url="", source_url="", requested_by="Alice"),
            ])
            s.commit()

        res = self.client.get("/history/stats", params={"days": 30})
        self.assertEqual(200, res.status_code)
        d = res.json()
        self.assertEqual(4, d["total_plays"])
        self.assertEqual(3, d["unique_tracks"])
        self.assertEqual(800, d["total_duration_seconds"])
        self.assertEqual("Song X", d["top_tracks"][0]["title"])
        self.assertEqual(2, d["top_tracks"][0]["plays"])
        self.assertEqual("Alice", d["top_requesters"][0]["name"])
        self.assertEqual(3, d["top_requesters"][0]["plays"])
        self.assertEqual(24, len(d["hourly_activity"]))
        self.assertEqual(14, len(d["daily_trend"]))
        # Jellyfin cover uses proxy URL, never leaking API keys
        jf_entry = next(t for t in d["top_tracks"] if t["track_id"] == "jellyfin:jf123")
        self.assertEqual("/jellyfin/image/jf123", jf_entry["cover_url"])

    def test_admin_cache_get_and_clear_protects_playing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            bili_dir = Path(tmp) / "bili"
            yt_dir = Path(tmp) / "yt"
            up_dir = Path(tmp) / "up"
            bili_dir.mkdir()
            yt_dir.mkdir()
            up_dir.mkdir()
            active_file = bili_dir / "playing.m4a"
            stale_file = bili_dir / "old.m4a"
            yt_file = yt_dir / "vid.opus"
            active_file.write_bytes(b"12345")
            stale_file.write_bytes(b"1234567890")
            yt_file.write_bytes(b"abcdef")

            fake_voice = SimpleNamespace(get_status=AsyncMock(return_value=SimpleNamespace(state="STATE_PLAYING")))
            with patch.object(main_mod, "BILIBILI_AUDIO_DIR", bili_dir), \
                 patch.object(main_mod, "YTDLP_AUDIO_DIR", yt_dir), \
                 patch.object(main_mod, "upload_media", SimpleNamespace(root_dir=up_dir)), \
                 patch.object(main_mod, "_current_source_url", str(active_file)), \
                 patch.object(main_mod, "voice", fake_voice), \
                 patch("backend.main.require_admin", return_value=(SimpleNamespace(username="admin"), SimpleNamespace(csrf_token="ok"))), \
                 patch("backend.main.require_csrf", return_value=None):
                r_get = self.client.get("/admin/cache")
                self.assertEqual(200, r_get.status_code)
                body = r_get.json()
                self.assertEqual(15, body["caches"]["bilibili"]["bytes"])
                self.assertEqual(6, body["caches"]["ytdlp"]["bytes"])
                self.assertTrue(body["runtime"]["voice_connected"])

                r_clr = self.client.post("/admin/cache/clear", json={"target": "all"})
                self.assertEqual(200, r_clr.status_code)
                clr = r_clr.json()
                self.assertEqual(2, clr["cleared_files"])
                self.assertEqual(16, clr["cleared_bytes"])
                # Currently playing file is preserved!
                self.assertTrue(active_file.is_file())
                self.assertFalse(stale_file.exists())
                self.assertFalse(yt_file.exists())

    def test_nginx_disables_buffering_for_sse_and_bot_locale_registered(self):
        nginx_conf = (Path(__file__).resolve().parents[1] / "docker" / "nginx-web.conf").read_text(encoding="utf-8")
        self.assertIn("location = /api/events", nginx_conf)
        self.assertIn("proxy_buffering off;", nginx_conf)
        self.assertIn("backend.bot_locale", DEFINITION_BY_KEY)
        self.assertIn("ja-JP", DEFINITION_BY_KEY["backend.bot_locale"].options)


class WebEnhancementsAsyncTests(unittest.IsolatedAsyncioTestCase):
    async def test_sse_broadcast_delivers_event_and_sleep_after_track_stops_autoplay(self):
        q: asyncio.Queue[tuple[str, str]] = asyncio.Queue(maxsize=8)
        main_mod._sse_subscribers.add(q)
        try:
            main_mod._broadcast_sse("status", {"reason": "test"})
            ev_type, payload = await asyncio.wait_for(q.get(), timeout=1.0)
            self.assertEqual("status", ev_type)
            self.assertIn('"reason": "test"', payload)
        finally:
            main_mod._sse_subscribers.discard(q)

        # Sleep timer after_track halts auto-play on track finish
        main_mod._sleep_timer_mode = "after_track"
        mock_continue = AsyncMock()
        with patch.object(main_mod, "_take_now_playing_if_match", AsyncMock(return_value=99)), \
             patch.object(main_mod, "_continue_auto_play", mock_continue):
            await main_mod._handle_playback_finished("https://audio.example/track.mp3")
        mock_continue.assert_not_awaited()
        self.assertEqual("off", main_mod._sleep_timer_mode)


if __name__ == "__main__":
    unittest.main()

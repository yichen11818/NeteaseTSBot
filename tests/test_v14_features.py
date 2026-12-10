from __future__ import annotations

import base64
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import AsyncMock, patch
import zlib

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.db import Base
from backend.jellyfin import (
    JellyfinClient,
    JellyfinConfig,
    build_proxy_cover_url,
    build_stream_url,
    build_universal_url,
    map_jellyfin_lyrics_to_lrc,
    map_jellyfin_song,
)
from backend.kugou import (
    KRC_KEY,
    KugouClient,
    KugouError,
    calculate_mid,
    decode_krc,
    krc_to_lrc,
    map_kugou_playlist,
    map_kugou_song,
    playlist_aes_decrypt,
    playlist_aes_encrypt,
    rsa_encrypt2,
    sign_key,
    signature_android,
    signature_web,
)
from backend.models import QueueItem
from backend.qqmusic_session import QQCredential, QQManagedSession, parse_qq_credential
from backend.runtime_config import DEFINITION_BY_KEY, initialize_runtime_settings, update_settings
from backend.saved_queues import (
    SavedQueueError,
    delete_saved_queue,
    find_saved_queue,
    list_saved_queues,
    save_current_queue,
)
from backend.song_ref import (
    find_share_short_link,
    parse_playlist_ref,
    parse_selection_index,
    parse_song_ref,
    resolve_share_text,
    split_chat_chunks,
)
from backend.upload_media import (
    UploadMediaError,
    UploadMediaManager,
    extracted_audio_extension,
    parse_ffmpeg_probe,
    safe_upload_filename,
)


class SavedQueuesTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)

    def tearDown(self) -> None:
        self.engine.dispose()

    def test_save_list_overwrite_and_skip_temp_uploads(self) -> None:
        with self.Session() as session:
            session.add_all([
                QueueItem(track_id="netease:101", title="Song A", artist="Artist A", source_url="http://a"),
                QueueItem(track_id="upload:deadbeef", title="Temp Clip", artist="本地上传", source_url="/tmp/a.mp3"),
                QueueItem(track_id="kugou:abc|1|2", title="Song B", artist="Artist B", source_url=""),
            ])
            session.commit()

            saved = save_current_queue(session, name="开黑战歌")
            self.assertEqual(saved["name"], "开黑战歌")
            self.assertEqual(saved["item_count"], 2)
            self.assertEqual(saved["skipped_uploads"], 1)

            listed = list_saved_queues(session)
            self.assertEqual(len(listed), 1)
            self.assertEqual(listed[0]["name"], "开黑战歌")

            with self.assertRaises(SavedQueueError):
                save_current_queue(session, name="开黑战歌", overwrite=False)

            found = find_saved_queue(session, name="开黑战歌")
            self.assertIsNotNone(found)
            self.assertTrue(delete_saved_queue(session, name="开黑战歌"))
            self.assertEqual(list_saved_queues(session), [])


class UploadMediaTests(unittest.TestCase):
    def test_probe_parser_and_container_selection(self) -> None:
        stderr = (
            "Input #0, mov,mp4,m4a,3gp,3g2,mj2, from 'clip.mp4':\n"
            "  Duration: 00:02:15.50, start: 0.000000, bitrate: 1500 kb/s\n"
            "  Stream #0:0[0x1](und): Video: h264\n"
            "  Stream #0:1[0x2](und): Audio: aac (LC), 48000 Hz, stereo\n"
        )
        probe = parse_ffmpeg_probe(stderr)
        self.assertTrue(probe.recognized)
        self.assertTrue(probe.has_audio)
        self.assertEqual(probe.audio_codec, "aac")
        self.assertEqual(probe.duration_ms, 135500)
        self.assertEqual(extracted_audio_extension("aac"), ".m4a")
        self.assertEqual(extracted_audio_extension("opus"), ".mka")

    def test_safe_filename_preserves_extension(self) -> None:
        long_name = "a" * 220 + ".flac"
        safe = safe_upload_filename(long_name)
        self.assertTrue(safe.endswith(".flac"))
        self.assertLessEqual(len(safe), 165)

    def test_upload_lifecycle_and_reference_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            mgr = UploadMediaManager(root_dir=root)
            src = root / "incoming.mp3"
            src.write_bytes(b"ID3" + b"\x00" * 128)
            with patch("backend.upload_media.probe_media_file") as mock_probe:
                mock_probe.return_value = parse_ffmpeg_probe(
                    "Input #0, mp3, from 'incoming.mp3':\n"
                    "  Duration: 00:01:00.00\n"
                    "  Stream #0:0: Audio: mp3, 44100 Hz, stereo\n"
                )
                rec = mgr.save_file(filename="my track.mp3", temp_path=src, max_bytes=10 * 1024 * 1024)
            self.assertTrue(Path(rec["file_path"]).is_file())
            self.assertEqual(rec["title"], "my track")

            # While still referenced in queue, cleanup must preserve it.
            mgr.mark_played(rec["track_id"])
            self.assertEqual(mgr.cleanup_unreferenced({rec["track_id"]}), 0)
            self.assertTrue(Path(rec["file_path"]).is_file())

            # Once no longer referenced, cleanup deletes the file.
            self.assertEqual(mgr.cleanup_unreferenced(set()), 1)
            self.assertFalse(Path(rec["file_path"]).is_file())

            # Unsupported extension rejected.
            bad = root / "bad.exe"
            bad.write_bytes(b"MZ")
            with self.assertRaises(UploadMediaError):
                mgr.save_file(filename="bad.exe", temp_path=bad, max_bytes=1024 * 1024)


class QQManagedSessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_session_state_transitions(self) -> None:
        now = [1_700_000_000.0]
        persisted: list[dict] = []
        applied: list[str] = []

        fake_client = AsyncMock()
        session = QQManagedSession(
            refresh_client=fake_client,
            on_persist=persisted.append,
            on_cookie_applied=applied.append,
            now_fn=lambda: now[0],
            auto_renew_enabled=True,
        )
        self.assertEqual(session.status_payload()["renewal_status"], "none")

        # Manual cookie -> cookie_only
        session.apply_manual_cookie("uin=123; qm_keyst=abc")
        self.assertEqual(session.status_payload()["renewal_status"], "cookie_only")

        # OAuth credential -> scheduled
        cred = QQCredential(
            musicid=123456,
            musickey="Q_H_L_key1",
            refresh_key="ref_key_1",
            musickey_create_time=int(now[0]),
            key_expires_in=86400,
        )
        session.apply_credential(cred)
        st = session.status_payload()
        self.assertEqual(st["renewal_status"], "scheduled")
        self.assertIsNotNone(st["next_refresh_at"])
        self.assertIn("qm_keyst=Q_H_L_key1", applied[-1])

        # Refresh success updates cookie
        next_cred = parse_qq_credential({"musicid": 123456, "musickey": "Q_H_L_key2", "refresh_key": "ref_key_2"}, cred)
        fake_client.refresh.return_value = ("refreshed", next_cred)
        res = await session.refresh_now()
        self.assertTrue(res["ok"])
        self.assertEqual(session.status_payload()["renewal_status"], "scheduled")
        self.assertIn("qm_keyst=Q_H_L_key2", applied[-1])

        # Transient upstream error -> retrying
        fake_client.refresh.return_value = ("upstream_error", None)
        res2 = await session.refresh_now()
        self.assertFalse(res2["ok"])
        self.assertEqual(session.status_payload()["renewal_status"], "retrying")

        # Permanent rejection -> reauth_required
        fake_client.refresh.return_value = ("reauth_required", None)
        res3 = await session.refresh_now()
        self.assertFalse(res3["ok"])
        self.assertEqual(session.status_payload()["renewal_status"], "reauth_required")
        self.assertIsNone(session.status_payload()["next_refresh_at"])


class SongRefAndChunkingTests(unittest.IsolatedAsyncioTestCase):
    def test_selection_and_direct_refs(self) -> None:
        self.assertEqual(parse_selection_index("#2"), 2)
        self.assertEqual(parse_selection_index("# 10"), 10)
        self.assertIsNone(parse_selection_index("#0"))
        self.assertIsNone(parse_selection_index("hello"))

        ne = parse_song_ref("分享单曲 https://music.163.com/#/song?id=186016 (@网易云音乐)")
        self.assertIsNotNone(ne)
        self.assertEqual((ne.platform, ne.song_id), ("netease", "186016"))

        qq = parse_song_ref("[URL]https://y.qq.com/n/ryqq/songDetail/0039MnYb0qxYhV[/URL]")
        self.assertIsNotNone(qq)
        self.assertEqual((qq.platform, qq.song_id), ("qqmusic", "0039MnYb0qxYhV"))

        bili = parse_song_ref("https://www.bilibili.com/video/BV1xx411c7mD?p=3")
        self.assertIsNotNone(bili)
        self.assertEqual((bili.platform, bili.song_id, bili.page), ("bilibili", "BV1xx411c7mD", 3))

        pl = parse_playlist_ref("https://y.qq.com/n/ryqq/playlist/748123456")
        self.assertIsNotNone(pl)
        self.assertEqual((pl.platform, pl.playlist_id), ("qqmusic", "748123456"))

    async def test_whitelisted_short_link_resolution(self) -> None:
        share_copy = "分享周杰伦的单曲《晴天》: http://163cn.tv/AbCd123 (来自@网易云音乐)"
        self.assertEqual(find_share_short_link(share_copy), "http://163cn.tv/AbCd123")

        async def fake_fetch(url: str) -> tuple[int, str | None]:
            return 302, "https://music.163.com/song?id=186016"

        resolved = await resolve_share_text(share_copy, fetcher=fake_fetch)
        self.assertIsNotNone(resolved)
        self.assertEqual(resolved.kind, "song")
        self.assertEqual(resolved.platform, "netease")
        self.assertEqual(resolved.item_id, "186016")

        # Non-whitelisted host must not be fetched.
        self.assertIsNone(find_share_short_link("http://127.0.0.1:8080/internal"))

    def test_utf8_safe_chat_chunking(self) -> None:
        long_text = "\n".join(f"第{i}行 🎵 测试中文歌词分片不会截断多字节字符" for i in range(40))
        chunks = split_chat_chunks(long_text, max_bytes=200)
        self.assertGreater(len(chunks), 3)
        for chunk in chunks:
            self.assertLessEqual(len(chunk.encode("utf-8")), 200)
        self.assertEqual("\n".join(chunks), long_text)


class JellyfinAndKugouTests(unittest.TestCase):
    def test_jellyfin_mappers_and_urls(self) -> None:
        item = {
            "Id": "abc123",
            "Name": "Track One",
            "Artists": ["Artist A", "Artist B"],
            "Album": "Album X",
            "RunTimeTicks": 185 * 10_000_000,
            "ImageTags": {"Primary": "tag1"},
        }
        song = map_jellyfin_song(item)
        self.assertEqual(song["id"], "abc123")
        self.assertEqual(song["artist"], "Artist A / Artist B")
        self.assertEqual(song["duration_ms"], 185000)
        self.assertEqual(build_proxy_cover_url(item), "/api/jellyfin/image/abc123?tag=tag1")
        self.assertIn("/Audio/abc123/stream?static=true&api_key=tok", build_stream_url("http://jf:8096", "tok", "abc123"))
        self.assertIn("maxStreamingBitrate=320000", build_universal_url("http://jf:8096", token="tok", user_id="u1", device_id="d1", item_id="abc123", kbps=320))

        lrc = map_jellyfin_lyrics_to_lrc({
            "Lyrics": [
                {"Start": 12_500_000, "Text": "Line two"},
                {"Start": 0, "Text": "Line one"},
            ]
        })
        self.assertEqual(lrc, "[00:00.00]Line one\n[00:01.25]Line two")

        client = JellyfinClient()
        client.configure(JellyfinConfig(enabled=True, server_url="http://jf:8096/", api_key="k", user_id="u"))
        self.assertTrue(client.enabled)

    def test_kugou_crypto_krc_and_mappers(self) -> None:
        mid = calculate_mid("seed-guid")
        self.assertTrue(mid.isdigit())
        self.assertEqual(len(signature_android({"a": 1, "b": "x"})), 32)
        self.assertEqual(len(signature_web({"b": 2, "a": 1})), 32)
        self.assertEqual(len(sign_key("deadbeef", mid, 0)), 32)

        key, enc_b64 = playlist_aes_encrypt({"hello": "kugou"})
        self.assertEqual(playlist_aes_decrypt(base64.b64decode(enc_b64), key), {"hello": "kugou"})
        self.assertGreater(len(rsa_encrypt2({"aes": key})), 100)

        # Round-trip KRC encoding & decoding
        sample_krc = "[ti:Test]\n[12340,2000]<0,500,0>你<500,500,0>好\n"
        compressed = zlib.compress(sample_krc.encode("utf-8"))
        xored = bytes(b ^ KRC_KEY[i % len(KRC_KEY)] for i, b in enumerate(compressed))
        blob = base64.b64encode(b"krc1" + xored).decode("ascii")
        decoded = decode_krc(blob)
        self.assertIn("[12340,2000]", decoded)
        lrc = krc_to_lrc(decoded)
        self.assertIn("[00:12.34]你好", lrc)

        song = map_kugou_song({
            "hash": "AABBCC",
            "album_audio_id": 42,
            "album_id": 99,
            "songname": "晴天",
            "singername": "周杰伦",
            "album_name": "叶惠美",
            "duration": 269,
            "trans_param": {"union_cover": "http://img.kg/{size}/cover.jpg"},
        })
        self.assertIsNotNone(song)
        self.assertEqual(song["id"], "aabbcc|42|99")
        self.assertEqual(song["duration_ms"], 269000)
        self.assertEqual(song["cover_url"], "https://img.kg/240/cover.jpg")

        pl = map_kugou_playlist({"global_collection_id": "collection_1", "name": "精选", "count": 50})
        self.assertIsNotNone(pl)
        self.assertEqual(pl["id"], "collection_1")

    def test_runtime_config_registers_all_new_feature_flags(self) -> None:
        expected = [
            "voice.ducking_enabled",
            "voice.ducking_volume_percent",
            "voice.auto_pause_empty_channel",
            "backend.saved_queues_enabled",
            "backend.auto_resume_queue_on_startup",
            "backend.upload_media_enabled",
            "backend.upload_media_max_mb",
            "backend.qqmusic_auto_renew_enabled",
            "backend.jellyfin_enabled",
            "backend.jellyfin_url",
            "backend.kugou_enabled",
            "backend.kugou_default_quality",
        ]
        for key in expected:
            self.assertIn(key, DEFINITION_BY_KEY)


if __name__ == "__main__":
    unittest.main()

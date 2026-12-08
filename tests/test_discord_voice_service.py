from __future__ import annotations

import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from backend.grpc_codegen import ensure_voice_stubs
from discord_voice.audio_fx import AudioFxState, build_ffmpeg_filtergraph, build_ffmpeg_options
from discord_voice.config import load_discord_config, strip_command_prefix
from discord_voice.server import DiscordVoiceServicer


class _FakeTransport:
    def __init__(self) -> None:
        self.connected = True
        self.plays: list[dict] = []
        self.paused = False
        self.stopped = 0
        self.volume = 100
        self.notices: list[str] = []
        self.presences: list[str] = []
        self.last_on_finished = None

    async def play_audio(self, source_url, *, start_time_s, volume_percent, fx, on_finished):
        self.paused = False
        self.last_on_finished = on_finished
        self.plays.append({
            "source_url": source_url,
            "start_time_s": start_time_s,
            "volume_percent": volume_percent,
            "af": build_ffmpeg_filtergraph(fx),
        })

    async def pause_audio(self):
        self.paused = True

    async def resume_audio(self):
        self.paused = False

    async def stop_audio(self):
        self.stopped += 1
        self.paused = False

    async def set_volume(self, volume_percent: int):
        self.volume = volume_percent

    async def send_notice(self, message: str):
        self.notices.append(message)

    async def set_presence(self, description: str):
        self.presences.append(description)


class DiscordVoiceServiceTests(unittest.TestCase):
    def test_audio_fx_clamping_and_filtergraph(self):
        fx = AudioFxState()
        self.assertEqual("", build_ffmpeg_filtergraph(fx))

        changed = fx.update(pan=2.5, width=0.0, swap_lr=True, bass_db=25.0, reverb_mix=0.5)
        self.assertTrue(changed)
        self.assertEqual(1.0, fx.pan)
        self.assertEqual(0.0, fx.width)
        self.assertEqual(18.0, fx.bass_db)
        af = build_ffmpeg_filtergraph(fx)
        self.assertIn("pan=stereo|c0=c1|c1=c0", af)
        self.assertIn("bass=g=18.00", af)
        self.assertIn("aecho=", af)

        before_remote, opts_remote = build_ffmpeg_options("https://example.com/a.mp3", start_time_s=12.5, fx=fx)
        self.assertIn("-reconnect 1", before_remote)
        self.assertIn("-ss 12.500", before_remote)
        self.assertIn("-af ", opts_remote)

        before_local, _ = build_ffmpeg_options("/app/music/a.flac", start_time_s=0.0)
        self.assertNotIn("-reconnect", before_local)

    def test_config_file_overrides_env_and_prefix_parsing(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_file = Path(tmp) / "voice-service.json"
            cfg_file.write_text(
                json.dumps({
                    "TSBOT_DISCORD_TOKEN": "file-token",
                    "TSBOT_DISCORD_GUILD_ID": "1234567890",
                    "TSBOT_DISCORD_VOICE_CHANNEL_ID": "9876543210",
                    "TSBOT_DISCORD_COMMAND_PREFIX": "!",
                    "TSBOT_VOICE_CONFIG_REVISION": "rev-42",
                }),
                encoding="utf-8",
            )
            cfg = load_discord_config(
                config_file=cfg_file,
                environ={"TSBOT_DISCORD_TOKEN": "env-token"},
            )
            self.assertTrue(cfg.is_configured)
            self.assertEqual("file-token", cfg.token)
            self.assertEqual(1234567890, cfg.guild_id)
            self.assertEqual(9876543210, cfg.voice_channel_id)
            self.assertEqual("rev-42", cfg.config_revision)

        self.assertEqual("play test", strip_command_prefix("!play test", "!"))
        self.assertIsNone(strip_command_prefix("hello chat", "!"))
        self.assertEqual("播放 晴天", strip_command_prefix("播放 晴天", ""))

    def test_servicer_grpc_contract_lifecycle(self):
        ensure_voice_stubs()
        from backend._generated import voice_pb2

        async def scenario():
            transport = _FakeTransport()
            cfg = load_discord_config(config_file="__nonexistent__.json", environ={})
            svc = DiscordVoiceServicer(transport=transport, config=cfg, pb2=voice_pb2)

            ping = await svc.Ping(voice_pb2.Empty(), None)
            self.assertIn("discord-voice", ping.version)

            entry = svc.events.subscribe(chat=True, playback=True, log=False)
            res = await svc.Play(
                voice_pb2.PlayRequest(source_url="/app/music/song.flac", title="Song", notice="Now playing Song"),
                None,
            )
            self.assertTrue(res.ok)
            self.assertEqual(["Now playing Song"], transport.notices)

            st = await svc.GetStatus(voice_pb2.Empty(), None)
            self.assertEqual(voice_pb2.StatusResponse.STATE_PLAYING, st.state)
            self.assertEqual("Song", st.now_playing_title)
            self.assertTrue(st.teamspeak_connected)

            # Live FX update restarts stream with filtergraph
            fx_res = await svc.SetAudioFx(voice_pb2.SetAudioFxRequest(bass_db=6.0), None)
            self.assertTrue(fx_res.ok)
            self.assertEqual(2, len(transport.plays))
            self.assertIn("bass=g=6.00", transport.plays[-1]["af"])

            got_fx = await svc.GetAudioFx(voice_pb2.Empty(), None)
            self.assertAlmostEqual(6.0, got_fx.bass_db, places=2)

            await svc.SetVolume(voice_pb2.SetVolumeRequest(volume_percent=135), None)
            self.assertEqual(135, transport.volume)

            await svc.Pause(voice_pb2.Empty(), None)
            self.assertTrue(transport.paused)
            await svc.Resume(voice_pb2.Empty(), None)
            self.assertFalse(transport.paused)

            await svc.Seek(voice_pb2.SeekRequest(time=42.0), None)
            self.assertAlmostEqual(42.0, transport.plays[-1]["start_time_s"], places=2)

            await svc.SetClientDescription(voice_pb2.SetClientDescriptionRequest(description="Yumi TSBot\nLine2"), None)
            self.assertEqual(["Yumi TSBot\nLine2"], transport.presences)

            await svc.emit_chat(invoker_uid="u1", invoker_name="Alice", text="skip")
            await transport.last_on_finished(None)

            ev_types = []
            q = entry[0]
            while not q.empty():
                ev = q.get_nowait()
                ev_types.append(ev.WhichOneof("payload"))
            self.assertEqual(["playback", "chat", "playback"], ev_types)

            await svc.Stop(voice_pb2.Empty(), None)
            st2 = await svc.GetStatus(voice_pb2.Empty(), None)
            self.assertEqual(voice_pb2.StatusResponse.STATE_IDLE, st2.state)

        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()

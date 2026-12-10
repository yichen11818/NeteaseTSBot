from __future__ import annotations

import asyncio
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

import grpc

from discord_voice.audio_fx import AudioFxState, build_ffmpeg_filtergraph, build_ffmpeg_options
from discord_voice.config import load_discord_config, strip_command_prefix
from discord_voice.server import DiscordPyTransport, DiscordVoiceServicer, _load_voice_protos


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
        self.fail_play_error: Exception | None = None

    async def play_audio(self, source_url, *, start_time_s, volume_percent, fx, on_finished):
        if self.fail_play_error is not None:
            raise self.fail_play_error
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


class _FakeTextChannel:
    def __init__(self, channel_id: int, name: str = "general") -> None:
        self.id = channel_id
        self.name = name
        self.sent: list[tuple[str, dict]] = []

    async def send(self, content: str, **kwargs):
        self.sent.append((content, kwargs))


class _FakeVoiceClient:
    def __init__(self, *, guild: _FakeGuild, channel: _FakeVoiceChannel, connected: bool = True) -> None:
        self.guild = guild
        self.channel = channel
        self._connected = connected
        self._playing = False
        self._paused = False
        self.disconnected_calls: list[bool] = []
        self.moved_to: list[Any] = []
        self.stop_calls = 0
        self.play_calls: list[tuple[Any, Any]] = []
        self.play_error: Exception | None = None

    def is_connected(self) -> bool:
        return self._connected

    def is_playing(self) -> bool:
        return self._playing

    def is_paused(self) -> bool:
        return self._paused

    async def disconnect(self, *, force: bool = False) -> None:
        self.disconnected_calls.append(force)
        self._connected = False
        self._playing = False
        self._paused = False
        if self.guild.voice_client is self:
            self.guild.voice_client = None

    async def move_to(self, channel) -> None:
        self.moved_to.append(channel)
        self.channel = channel

    def play(self, source, *, after=None) -> None:
        if self.play_error is not None:
            raise self.play_error
        self._playing = True
        self._paused = False
        self.play_calls.append((source, after))

    def stop(self) -> None:
        self.stop_calls += 1
        self._playing = False
        self._paused = False

    def pause(self) -> None:
        if self._playing:
            self._playing = False
            self._paused = True

    def resume(self) -> None:
        if self._paused:
            self._paused = False
            self._playing = True


class _FakeGuild:
    def __init__(self, guild_id: int) -> None:
        self.id = guild_id
        self.voice_client: _FakeVoiceClient | None = None


class _FakeVoiceChannel:
    def __init__(self, channel_id: int, name: str, guild: _FakeGuild) -> None:
        self.id = channel_id
        self.name = name
        self.guild = guild
        self.connect_calls: list[dict] = []
        self.connect_error: Exception | None = None

    async def connect(self, *, reconnect: bool = True, self_deaf: bool = True) -> _FakeVoiceClient:
        self.connect_calls.append({"reconnect": reconnect, "self_deaf": self_deaf})
        if self.connect_error is not None:
            raise self.connect_error
        vc = _FakeVoiceClient(guild=self.guild, channel=self, connected=True)
        self.guild.voice_client = vc
        return vc


def _make_fake_discord_module():
    no_mentions_sentinel = object()

    class _AllowedMentions:
        @classmethod
        def none(cls):
            return no_mentions_sentinel

    class _Intents:
        def __init__(self) -> None:
            self.message_content = False
            self.voice_states = False
            self.guilds = False

        @classmethod
        def default(cls):
            return cls()

    class _FFmpegPCMAudio:
        instances: list[_FFmpegPCMAudio] = []

        def __init__(self, source: str, *, before_options: str = "", options: str = "") -> None:
            self.source = source
            self.before_options = before_options
            self.options = options
            self.cleaned_up = False
            self.__class__.instances.append(self)

        def cleanup(self) -> None:
            self.cleaned_up = True

    class _PCMVolumeTransformer:
        def __init__(self, original, *, volume: float = 1.0) -> None:
            self.original = original
            self.volume = volume

    class _ActivityType:
        listening = "listening"

    class _Activity:
        def __init__(self, *, type, name: str) -> None:
            self.type = type
            self.name = name

    class _Client:
        def __init__(self, *, intents) -> None:
            self.intents = intents
            self.events: dict[str, Any] = {}
            self.user = types.SimpleNamespace(id=999999, name="Bot")
            self.channels: dict[int, Any] = {}
            self._closed = False
            self.started_tokens: list[str] = []

        def event(self, fn):
            self.events[fn.__name__] = fn
            return fn

        def get_channel(self, channel_id: int):
            return self.channels.get(channel_id)

        async def fetch_channel(self, channel_id: int):
            if channel_id in self.channels:
                return self.channels[channel_id]
            raise RuntimeError(f"channel {channel_id} not found")

        async def start(self, token: str) -> None:
            self.started_tokens.append(token)

        def is_closed(self) -> bool:
            return self._closed

        async def close(self) -> None:
            self._closed = True

        async def change_presence(self, *, activity=None) -> None:
            self.last_activity = activity

    mod = types.ModuleType("discord")
    mod.AllowedMentions = _AllowedMentions  # type: ignore[attr-defined]
    mod.Intents = _Intents  # type: ignore[attr-defined]
    mod.FFmpegPCMAudio = _FFmpegPCMAudio  # type: ignore[attr-defined]
    mod.PCMVolumeTransformer = _PCMVolumeTransformer  # type: ignore[attr-defined]
    mod.Activity = _Activity  # type: ignore[attr-defined]
    mod.ActivityType = _ActivityType  # type: ignore[attr-defined]
    mod.Client = _Client  # type: ignore[attr-defined]
    return mod, no_mentions_sentinel


class DiscordVoiceServiceTests(unittest.TestCase):
    def test_load_voice_protos_in_fresh_subprocess(self):
        repo_root = Path(__file__).resolve().parent.parent
        proc = subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                (
                    "from discord_voice.server import _load_voice_protos; "
                    "pb2, pb2_grpc = _load_voice_protos(); "
                    "assert hasattr(pb2, 'PlayRequest'); "
                    "assert hasattr(pb2_grpc, 'add_VoiceServiceServicer_to_server')"
                ),
            ],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(0, proc.returncode, f"stdout={proc.stdout}\nstderr={proc.stderr}")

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
        self.assertIn("-rw_timeout 15000000", before_remote)
        self.assertIn("-ss 12.500", before_remote)
        self.assertIn("-af ", opts_remote)

        before_http, _ = build_ffmpeg_options("http://example.com/stream.ogg")
        self.assertIn("-rw_timeout 15000000", before_http)

        before_local, _ = build_ffmpeg_options("/app/music/a.flac", start_time_s=0.0)
        self.assertNotIn("-reconnect", before_local)
        self.assertNotIn("-rw_timeout", before_local)

    def test_config_file_overrides_env_including_empty_strings(self):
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

            # Explicit empty strings in voice-service.json must override non-empty env vars
            cfg_file.write_text(
                json.dumps({
                    "TSBOT_DISCORD_TOKEN": "",
                    "TSBOT_DISCORD_GUILD_ID": "",
                    "TSBOT_DISCORD_VOICE_CHANNEL_ID": "",
                    "TSBOT_DISCORD_TEXT_CHANNEL_ID": "",
                    "TSBOT_DISCORD_COMMAND_PREFIX": "",
                }),
                encoding="utf-8",
            )
            cleared_cfg = load_discord_config(
                config_file=cfg_file,
                environ={
                    "TSBOT_DISCORD_TOKEN": "env-token",
                    "TSBOT_DISCORD_GUILD_ID": "111",
                    "TSBOT_DISCORD_VOICE_CHANNEL_ID": "222",
                    "TSBOT_DISCORD_TEXT_CHANNEL_ID": "333",
                    "TSBOT_DISCORD_COMMAND_PREFIX": "!",
                },
            )
            self.assertFalse(cleared_cfg.is_configured)
            self.assertEqual("", cleared_cfg.token)
            self.assertIsNone(cleared_cfg.guild_id)
            self.assertIsNone(cleared_cfg.voice_channel_id)
            self.assertIsNone(cleared_cfg.text_channel_id)
            self.assertEqual("", cleared_cfg.command_prefix)

        self.assertEqual("play test", strip_command_prefix("!play test", "!"))
        self.assertIsNone(strip_command_prefix("hello chat", "!"))
        self.assertEqual("播放 晴天", strip_command_prefix("播放 晴天", ""))

    def test_servicer_grpc_contract_lifecycle(self):
        voice_pb2, _ = _load_voice_protos()

        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                state_path = Path(tmp) / "voice_state.json"
                transport = _FakeTransport()
                cfg = load_discord_config(
                    config_file="__nonexistent__.json",
                    environ={"TSBOT_VOICE_STATE_FILE": str(state_path)},
                )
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

    def test_play_seek_and_audio_fx_failures_do_not_corrupt_state_or_emit_error_cascade(self):
        voice_pb2, _ = _load_voice_protos()

        class _FakeContext:
            def __init__(self) -> None:
                self.aborted: list[tuple[Any, str]] = []

            async def abort(self, code, details):
                self.aborted.append((code, details))

        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                state_path = Path(tmp) / "voice_state.json"
                transport = _FakeTransport()
                transport.fail_play_error = RuntimeError("not connected to voice channel")
                cfg = load_discord_config(
                    config_file="__nonexistent__.json",
                    environ={"TSBOT_VOICE_STATE_FILE": str(state_path)},
                )
                svc = DiscordVoiceServicer(transport=transport, config=cfg, pb2=voice_pb2)
                entry = svc.events.subscribe(chat=False, playback=True, log=False)

                ctx = _FakeContext()
                res = await svc.Play(
                    voice_pb2.PlayRequest(source_url="/app/music/a.flac", title="Track A", notice="Now playing A"),
                    ctx,
                )
                self.assertFalse(res.ok)
                self.assertEqual([(grpc.StatusCode.FAILED_PRECONDITION, "not connected to voice channel")], ctx.aborted)
                self.assertEqual([], transport.notices)
                self.assertEqual(voice_pb2.StatusResponse.STATE_IDLE, svc.state)
                self.assertEqual("", svc.now_playing_title)
                self.assertEqual("", svc.now_playing_source_url)
                # Crucially: no PlaybackEvent.TYPE_ERROR emitted (would trigger backend queue-wipe cascade)
                self.assertTrue(entry[0].empty())

                # Start valid playback, then test Seek validation & failure rollback
                transport.fail_play_error = None
                ok_res = await svc.Play(
                    voice_pb2.PlayRequest(source_url="/app/music/a.flac", title="Track A", notice="Now playing A"),
                    None,
                )
                self.assertTrue(ok_res.ok)

                for bad_time in (math.nan, math.inf, -math.inf):
                    bad_seek = await svc.Seek(voice_pb2.SeekRequest(time=bad_time), None)
                    self.assertFalse(bad_seek.ok)
                    self.assertEqual(voice_pb2.StatusResponse.STATE_PLAYING, svc.state)

                # Seek failure restores safe STATE_IDLE + clears now_playing_*
                transport.fail_play_error = RuntimeError("ffmpeg crashed")
                fail_seek = await svc.Seek(voice_pb2.SeekRequest(time=10.0), None)
                self.assertFalse(fail_seek.ok)
                self.assertEqual(voice_pb2.StatusResponse.STATE_IDLE, svc.state)
                self.assertEqual("", svc.now_playing_title)
                self.assertEqual("", svc.now_playing_source_url)

                # Seek while idle is rejected
                idle_seek = await svc.Seek(voice_pb2.SeekRequest(time=5.0), None)
                self.assertFalse(idle_seek.ok)

                # SetAudioFx live reload failure persists FX and rolls back playback state safely
                transport.fail_play_error = None
                await svc.Play(voice_pb2.PlayRequest(source_url="/app/music/b.flac", title="Track B"), None)
                transport.fail_play_error = RuntimeError("voice dropped")
                fx_fail = await svc.SetAudioFx(voice_pb2.SetAudioFxRequest(bass_db=9.0), None)
                self.assertFalse(fx_fail.ok)
                self.assertEqual(voice_pb2.StatusResponse.STATE_IDLE, svc.state)
                self.assertEqual("", svc.now_playing_title)
                self.assertEqual("", svc.now_playing_source_url)
                self.assertAlmostEqual(9.0, svc.fx.bass_db, places=2)

        asyncio.run(scenario())

    def test_voice_state_json_persistence_and_corrupt_tolerance(self):
        voice_pb2, _ = _load_voice_protos()

        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                state_path = Path(tmp) / "voice_state.json"
                cfg = load_discord_config(
                    config_file="__nonexistent__.json",
                    environ={"TSBOT_VOICE_STATE_FILE": str(state_path)},
                )
                svc1 = DiscordVoiceServicer(transport=_FakeTransport(), config=cfg, pb2=voice_pb2)
                await svc1.SetVolume(voice_pb2.SetVolumeRequest(volume_percent=77), None)
                await svc1.SetAudioFx(
                    voice_pb2.SetAudioFxRequest(pan=-0.5, width=1.8, swap_lr=True, bass_db=7.5, reverb_mix=0.4),
                    None,
                )

                saved = json.loads(state_path.read_text(encoding="utf-8"))
                self.assertEqual(77, saved["volume_percent"])
                self.assertAlmostEqual(-0.5, saved["fx_pan"], places=3)
                self.assertAlmostEqual(1.8, saved["fx_width"], places=3)
                self.assertTrue(saved["fx_swap_lr"])
                self.assertAlmostEqual(7.5, saved["fx_bass_db"], places=3)
                self.assertAlmostEqual(0.4, saved["fx_reverb_mix"], places=3)

                # Fresh servicer restores volume and audio FX from voice_state.json
                svc2 = DiscordVoiceServicer(transport=_FakeTransport(), config=cfg, pb2=voice_pb2)
                self.assertEqual(77, svc2.volume_percent)
                self.assertAlmostEqual(-0.5, svc2.fx.pan, places=3)
                self.assertAlmostEqual(1.8, svc2.fx.width, places=3)
                self.assertTrue(svc2.fx.swap_lr)
                self.assertAlmostEqual(7.5, svc2.fx.bass_db, places=3)
                self.assertAlmostEqual(0.4, svc2.fx.reverb_mix, places=3)

                # Corrupt JSON is gracefully ignored
                state_path.write_text("{corrupt json", encoding="utf-8")
                svc3 = DiscordVoiceServicer(transport=_FakeTransport(), config=cfg, pb2=voice_pb2)
                self.assertEqual(100, svc3.volume_percent)
                self.assertAlmostEqual(0.0, svc3.fx.bass_db, places=3)

        asyncio.run(scenario())

    def test_empty_token_waits_for_idle_stop_event_no_tight_loop(self):
        fake_discord, _ = _make_fake_discord_module()

        async def scenario():
            loop = asyncio.get_running_loop()
            cfg = load_discord_config(config_file="__nonexistent__.json", environ={})
            self.assertFalse(cfg.is_configured)
            with mock.patch.dict(sys.modules, {"discord": fake_discord}):
                transport = DiscordPyTransport(config=cfg, on_chat_command=mock.AsyncMock(), loop=loop)
                start_task = asyncio.create_task(transport.start())
                await asyncio.sleep(0.05)
                # Must still be waiting (NOT returning immediately and hot-looping)
                self.assertFalse(start_task.done())
                await transport.close()
                await asyncio.wait_for(start_task, timeout=1.0)
                self.assertEqual([], transport.client.started_tokens)

        asyncio.run(scenario())

    def test_transport_leave_resets_servicer_allowed_mentions_and_routing(self):
        voice_pb2, _ = _load_voice_protos()
        fake_discord, no_mentions = _make_fake_discord_module()

        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                state_path = Path(tmp) / "voice_state.json"
                loop = asyncio.get_running_loop()
                cfg = load_discord_config(
                    config_file="__nonexistent__.json",
                    environ={
                        "TSBOT_DISCORD_TOKEN": "tok",
                        "TSBOT_DISCORD_VOICE_CHANNEL_ID": "1001",
                        "TSBOT_DISCORD_TEXT_CHANNEL_ID": "2001",
                        "TSBOT_VOICE_STATE_FILE": str(state_path),
                    },
                )
                chat_calls: list[dict] = []

                async def _on_chat(**kwargs):
                    chat_calls.append(kwargs)

                with mock.patch.dict(sys.modules, {"discord": fake_discord}):
                    transport = DiscordPyTransport(config=cfg, on_chat_command=_on_chat, loop=loop)
                    servicer = DiscordVoiceServicer(transport=transport, config=cfg, pb2=voice_pb2)

                    guild1 = _FakeGuild(10)
                    guild2 = _FakeGuild(20)
                    vch1 = _FakeVoiceChannel(1001, "Music 1", guild1)
                    vch2 = _FakeVoiceChannel(1002, "Music 2", guild2)
                    cfg_text = _FakeTextChannel(2001, "bot-notices")
                    other_text = _FakeTextChannel(2002, "other-chat")
                    dm_text = _FakeTextChannel(9999, "dm")

                    transport.client.channels[1001] = vch1
                    transport.client.channels[2001] = cfg_text
                    transport.client.channels[2002] = other_text
                    transport.client.channels[9999] = dm_text

                    # 1. on_ready only auto-joins on the FIRST ready (not Gateway reconnects)
                    on_ready = transport.client.events["on_ready"]
                    await on_ready()
                    self.assertEqual(1, len(vch1.connect_calls))
                    self.assertTrue(transport.connected)

                    # Start playing a track
                    log_entry = servicer.events.subscribe(chat=False, playback=False, log=True)
                    play_res = await servicer.Play(
                        voice_pb2.PlayRequest(source_url="/app/music/a.flac", title="Song A", notice="@everyone Song A"),
                        None,
                    )
                    self.assertTrue(play_res.ok)
                    self.assertEqual(voice_pb2.StatusResponse.STATE_PLAYING, servicer.state)
                    # Notice sent to configured text channel with AllowedMentions.none()
                    self.assertEqual(1, len(cfg_text.sent))
                    self.assertIs(no_mentions, cfg_text.sent[-1][1].get("allowed_mentions"))

                    # 2. Sending commands in another channel and in DM must NOT override explicit text_channel_id
                    on_message = transport.client.events["on_message"]
                    author = types.SimpleNamespace(id=42, name="Alice", display_name="Alice", bot=False, voice=None)
                    await on_message(types.SimpleNamespace(author=author, guild=guild1, channel=other_text, content="!status"))
                    await on_message(types.SimpleNamespace(author=author, guild=None, channel=dm_text, content="!status"))
                    self.assertEqual(2002, transport._last_text_channel_id)  # DM did not overwrite last guild text channel

                    await transport.send_notice("Global notice")
                    self.assertEqual(2, len(cfg_text.sent))
                    self.assertEqual(0, len(other_text.sent))
                    self.assertEqual(0, len(dm_text.sent))
                    self.assertIs(no_mentions, cfg_text.sent[-1][1].get("allowed_mentions"))

                    # 3. !leave disconnects even when is_connected() is False AND resets servicer state + emits stop
                    vc1 = transport._voice_client
                    vc1._connected = False  # simulate disconnected/reconnecting voice client
                    await on_message(types.SimpleNamespace(author=author, guild=guild1, channel=other_text, content="!leave"))
                    self.assertEqual([True], vc1.disconnected_calls)
                    self.assertIsNone(transport._voice_client)
                    self.assertEqual(voice_pb2.StatusResponse.STATE_IDLE, servicer.state)
                    self.assertEqual("", servicer.now_playing_title)
                    self.assertEqual("", servicer.now_playing_source_url)
                    self.assertIs(no_mentions, other_text.sent[-1][1].get("allowed_mentions"))
                    log_ev = log_entry[0].get_nowait()
                    self.assertEqual("stopped", log_ev.log.message)

                    # 4. Second on_ready (Gateway reconnect) must NOT drag bot back into vch1 after !leave
                    await on_ready()
                    self.assertEqual(1, len(vch1.connect_calls))
                    self.assertIsNone(transport._voice_client)

                    # 5. Cross-guild _connect_to_channel disconnects old guild instead of move_to
                    await transport._connect_to_channel(vch1)
                    old_vc = transport._voice_client
                    await transport._connect_to_channel(vch2)
                    self.assertEqual([True], old_vc.disconnected_calls)
                    self.assertEqual([], old_vc.moved_to)
                    self.assertIs(guild2.voice_client, transport._voice_client)

                    # 6. Stale/disconnected guild.voice_client is disconnected cleanly before reconnecting
                    stale_vc = transport._voice_client
                    stale_vc._connected = False
                    await transport._connect_to_channel(vch2)
                    self.assertEqual([True], stale_vc.disconnected_calls)
                    self.assertEqual(2, len(vch2.connect_calls))
                    self.assertTrue(transport.connected)

                    # 7. !join replies also pass AllowedMentions.none()
                    await on_message(types.SimpleNamespace(author=author, guild=guild2, channel=other_text, content="!join"))
                    self.assertIs(no_mentions, other_text.sent[-1][1].get("allowed_mentions"))

                    # 8. Notice fallback when text_channel_id is NOT set ignores DMs and uses last guild channel
                    cfg_no_text = load_discord_config(
                        config_file="__nonexistent__.json",
                        environ={"TSBOT_DISCORD_TOKEN": "tok", "TSBOT_VOICE_STATE_FILE": str(state_path)},
                    )
                    transport2 = DiscordPyTransport(config=cfg_no_text, on_chat_command=_on_chat, loop=loop)
                    transport2.client.channels[2002] = other_text
                    transport2.client.channels[9999] = dm_text
                    transport2._ready.set()
                    on_msg2 = transport2.client.events["on_message"]
                    await on_msg2(types.SimpleNamespace(author=author, guild=None, channel=dm_text, content="!ping"))
                    self.assertIsNone(transport2._last_text_channel_id)
                    await on_msg2(types.SimpleNamespace(author=author, guild=guild1, channel=other_text, content="!ping"))
                    self.assertEqual(2002, transport2._last_text_channel_id)
                    before_count = len(other_text.sent)
                    await transport2.send_notice("Fallback guild notice")
                    self.assertEqual(before_count + 1, len(other_text.sent))
                    self.assertEqual(0, len(dm_text.sent))

        asyncio.run(scenario())

    def test_ffmpeg_cleanup_on_play_failure_and_play_token_race_safety(self):
        fake_discord, _ = _make_fake_discord_module()

        async def scenario():
            loop = asyncio.get_running_loop()
            cfg = load_discord_config(config_file="__nonexistent__.json", environ={"TSBOT_DISCORD_TOKEN": "tok"})
            with mock.patch.dict(sys.modules, {"discord": fake_discord}):
                transport = DiscordPyTransport(config=cfg, on_chat_command=mock.AsyncMock(), loop=loop)
                guild = _FakeGuild(1)
                vch = _FakeVoiceChannel(100, "Music", guild)
                vc = await vch.connect()
                transport._voice_client = vc

                # 1. vc.play() failure cleans up FFmpegPCMAudio source so subprocess is not leaked
                vc.play_error = RuntimeError("already playing")
                fake_discord.FFmpegPCMAudio.instances.clear()
                with self.assertRaises(RuntimeError):
                    await transport.play_audio(
                        "https://example.com/1.mp3",
                        start_time_s=0.0,
                        volume_percent=100,
                        fx=AudioFxState(),
                        on_finished=mock.AsyncMock(),
                    )
                self.assertEqual(1, len(fake_discord.FFmpegPCMAudio.instances))
                self.assertTrue(fake_discord.FFmpegPCMAudio.instances[0].cleaned_up)

                # 2. Per-playback token suppresses stale _after callbacks even long after stop/replace
                vc.play_error = None
                finished_calls: list[str] = []

                async def _fin_1(_err):
                    finished_calls.append("track1")

                async def _fin_2(_err):
                    finished_calls.append("track2")

                await transport.play_audio(
                    "https://example.com/1.mp3",
                    start_time_s=0.0,
                    volume_percent=100,
                    fx=AudioFxState(),
                    on_finished=_fin_1,
                )
                after_1 = vc.play_calls[-1][1]

                await transport.play_audio(
                    "https://example.com/2.mp3",
                    start_time_s=0.0,
                    volume_percent=100,
                    fx=AudioFxState(),
                    on_finished=_fin_2,
                )
                after_2 = vc.play_calls[-1][1]

                # Late callback from track 1 must be ignored; callback from track 2 must run
                after_1(None)
                after_2(None)
                await asyncio.sleep(0.05)
                self.assertEqual(["track2"], finished_calls)
                self.assertEqual(set(), transport._bg_tasks)

                # Calling stop_audio invalidates track 2's callback as well
                await transport.stop_audio()
                after_2(None)
                await asyncio.sleep(0.05)
                self.assertEqual(["track2"], finished_calls)

                # Closed loop guard on call_soon_threadsafe must not raise
                await transport.play_audio(
                    "https://example.com/3.mp3",
                    start_time_s=0.0,
                    volume_percent=100,
                    fx=AudioFxState(),
                    on_finished=_fin_2,
                )
                after_3 = vc.play_calls[-1][1]
                fake_closed_loop = types.SimpleNamespace(
                    is_closed=lambda: False,
                    call_soon_threadsafe=mock.Mock(side_effect=RuntimeError("Event loop is closed")),
                )
                transport._loop = fake_closed_loop  # type: ignore[assignment]
                after_3(None)
                fake_closed_loop.call_soon_threadsafe.assert_called_once()

        asyncio.run(scenario())

    def test_serve_unexpected_bot_exit_backs_off_and_cancels_pending_tasks(self):
        from discord_voice import server as discord_server

        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                state_path = Path(tmp) / "voice_state.json"
                cfg = load_discord_config(
                    config_file="__nonexistent__.json",
                    environ={"TSBOT_DISCORD_TOKEN": "tok", "TSBOT_VOICE_STATE_FILE": str(state_path)},
                )
                sleep_calls: list[float] = []
                real_sleep = asyncio.sleep

                async def _fake_sleep(delay: float):
                    sleep_calls.append(delay)
                    await real_sleep(0)

                class _DummyTransport:
                    def __init__(self, **_kwargs) -> None:
                        self.closed = False

                    @property
                    def connected(self) -> bool:
                        return False

                    async def start(self) -> None:
                        # Return immediately without reload_event to simulate unexpected exit
                        return

                    async def close(self) -> None:
                        self.closed = True

                class _DummyGrpcServer:
                    def __init__(self) -> None:
                        self.started = False
                        self.stopped = False

                    def add_generic_rpc_handlers(self, _handlers) -> None:
                        pass

                    def add_registered_method_handlers(self, _service_name, _handlers) -> None:
                        pass

                    def add_insecure_port(self, _addr: str) -> None:
                        pass

                    async def start(self) -> None:
                        self.started = True

                    async def stop(self, grace: float = 0) -> None:
                        self.stopped = True

                dummy_server = _DummyGrpcServer()

                async def _never_reload(_initial, stop_event: asyncio.Event) -> None:
                    await stop_event.wait()

                with (
                    mock.patch.object(discord_server, "load_discord_config", return_value=cfg),
                    mock.patch.object(discord_server, "DiscordPyTransport", _DummyTransport),
                    mock.patch.object(discord_server, "_watch_config_revision", _never_reload),
                    mock.patch.object(discord_server.grpc.aio, "server", return_value=dummy_server),
                    mock.patch.object(discord_server.asyncio, "sleep", side_effect=_fake_sleep),
                    mock.patch.dict("os.environ", {"TSBOT_DISCORD_NO_RELOAD": "1"}),
                ):
                    await discord_server.serve("127.0.0.1:0")

                self.assertTrue(dummy_server.started)
                self.assertTrue(dummy_server.stopped)
                self.assertIn(5.0, sleep_calls)

        asyncio.run(scenario())

    def test_docker_compose_discord_sets_backend_voice_driver(self):
        repo_root = Path(__file__).resolve().parent.parent
        text = (repo_root / "docker-compose.discord.yml").read_text(encoding="utf-8")
        self.assertIn("backend:", text)
        backend_section = text.split("backend:", 1)[1]
        self.assertIn("TSBOT_VOICE_DRIVER: discord", backend_section)


if __name__ == "__main__":
    unittest.main()

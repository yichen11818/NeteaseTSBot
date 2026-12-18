from __future__ import annotations

import asyncio
import json
import math
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

import grpc

from discord_voice.audio_fx import (
    AudioFxState,
    VALID_FX_PRESETS,
    build_ffmpeg_filtergraph,
    build_ffmpeg_options,
    normalize_preset,
)
from discord_voice.config import load_discord_config, strip_command_prefix
from discord_voice.server import (
    CheckedFFmpegPCMAudio,
    DiscordPyTransport,
    DiscordVoiceServicer,
    _load_voice_protos,
    build_now_playing_embed,
)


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

    def test_new_config_fields_and_multi_prefix_strip(self):
        # Defaults when absent
        default_cfg = load_discord_config(config_file="__nonexistent__.json", environ={})
        self.assertFalse(default_cfg.loudnorm_enabled)
        self.assertFalse(default_cfg.auto_pause_empty_channel)
        self.assertEqual(0, default_cfg.auto_leave_seconds)
        self.assertTrue(default_cfg.slash_commands_enabled)
        self.assertTrue(default_cfg.embed_player_enabled)
        self.assertTrue(default_cfg.auto_join_enabled)
        self.assertTrue(default_cfg.voice_status_enabled)

        with tempfile.TemporaryDirectory() as tmp:
            cfg_file = Path(tmp) / "voice-service.json"
            cfg_file.write_text(
                json.dumps({
                    "TSBOT_VOICE_LOUDNORM_ENABLED": True,
                    "TSBOT_VOICE_AUTO_PAUSE_EMPTY_CHANNEL": "1",
                    "TSBOT_DISCORD_AUTO_LEAVE_SECONDS": 180,
                    "TSBOT_DISCORD_SLASH_COMMANDS_ENABLED": False,
                    "TSBOT_DISCORD_EMBED_PLAYER_ENABLED": "0",
                }),
                encoding="utf-8",
            )
            cfg = load_discord_config(config_file=cfg_file, environ={})
            self.assertTrue(cfg.loudnorm_enabled)
            self.assertTrue(cfg.auto_pause_empty_channel)
            self.assertEqual(180, cfg.auto_leave_seconds)
            self.assertFalse(cfg.slash_commands_enabled)
            self.assertFalse(cfg.embed_player_enabled)

            # Explicit 0 in file must override non-zero env var (0 truthiness check)
            cfg_file.write_text(json.dumps({"TSBOT_DISCORD_AUTO_LEAVE_SECONDS": 0}), encoding="utf-8")
            zero_cfg = load_discord_config(
                config_file=cfg_file,
                environ={"TSBOT_DISCORD_AUTO_LEAVE_SECONDS": "300"},
            )
            self.assertEqual(0, zero_cfg.auto_leave_seconds)

            # Clamping bounds: negative -> 0, >86400 -> 86400
            neg_cfg = load_discord_config(
                config_file="__nonexistent__.json",
                environ={"TSBOT_DISCORD_AUTO_LEAVE_SECONDS": "-42"},
            )
            self.assertEqual(0, neg_cfg.auto_leave_seconds)

            big_cfg = load_discord_config(
                config_file="__nonexistent__.json",
                environ={"TSBOT_DISCORD_AUTO_LEAVE_SECONDS": "999999"},
            )
            self.assertEqual(86400, big_cfg.auto_leave_seconds)

        # Multi-prefix & longest-prefix-first matching
        self.assertEqual("play 晴天", strip_command_prefix("!play 晴天", "!,.,/"))
        self.assertEqual("skip", strip_command_prefix(".skip", "!,.,/"))
        self.assertEqual("queue", strip_command_prefix("/queue", "!,.,/"))
        self.assertEqual("play 稻香", strip_command_prefix("！play 稻香", "!,！"))
        self.assertIsNone(strip_command_prefix("hello world", "!,.,/"))
        # Longest prefix ("!!") must match before shorter prefix ("!")
        self.assertEqual("play song", strip_command_prefix("!!play song", "!,!!"))
        self.assertIsNone(strip_command_prefix("!!", "!,!!"))
        # Empty prefix still returns raw text directly
        self.assertEqual("播放 晴天", strip_command_prefix("  播放 晴天  ", ""))
        self.assertIsNone(strip_command_prefix("   ", ""))

    def test_audio_fx_presets_loudnorm_and_shlex_safety(self):
        self.assertEqual(
            ("none", "bass_boost", "nightcore", "slowed_reverb", "8d", "karaoke", "vaporwave"),
            VALID_FX_PRESETS,
        )
        self.assertEqual("none", normalize_preset(None))
        self.assertEqual("none", normalize_preset(""))
        self.assertEqual("none", normalize_preset("unknown_preset"))
        self.assertEqual("nightcore", normalize_preset("  NightCore "))

        # fx=None with loudnorm=True must still emit -af loudnorm=...
        _, opts_loud_only = build_ffmpeg_options("/app/a.flac", fx=None, loudnorm=True)
        self.assertEqual(["-vn", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11"], shlex.split(opts_loud_only))

        # Every preset + custom DSP + loudnorm builds a valid shlex-safe -af chain in exact order
        for preset in VALID_FX_PRESETS:
            fx = AudioFxState()
            changed = fx.update(preset=preset)
            self.assertEqual(preset != "none", changed)
            self.assertEqual(preset, fx.preset)

            af_only = build_ffmpeg_filtergraph(fx, loudnorm=False)
            if preset == "none":
                self.assertEqual("", af_only)
            else:
                self.assertTrue(len(af_only) > 0)

            fx.update(swap_lr=True, bass_db=6.0, width=1.5, pan=0.25, reverb_mix=0.4)
            af_full = build_ffmpeg_filtergraph(fx, loudnorm=True)
            self.assertTrue(af_full.endswith("loudnorm=I=-16:TP=-1.5:LRA=11"))
            if preset != "none":
                self.assertTrue(af_full.startswith(af_only + ","))
            self.assertIn("pan=stereo|c0=c1|c1=c0", af_full)
            self.assertIn("bass=g=6.00", af_full)

            _, opts = build_ffmpeg_options("https://example.com/song.mp3", fx=fx, loudnorm=True)
            tokens = shlex.split(opts)
            self.assertEqual(["-vn", "-af", af_full], tokens)

    def test_set_and_get_audio_fx_preset_persistence_and_loudnorm_option(self):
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
                await svc.Play(voice_pb2.PlayRequest(source_url="/app/a.flac", title="Track"), None)

                res = await svc.SetAudioFx(voice_pb2.SetAudioFxRequest(preset="nightcore"), None)
                self.assertTrue(res.ok)
                self.assertEqual(2, len(transport.plays))
                self.assertIn("asetrate=48000*1.25", transport.plays[-1]["af"])

                got = await svc.GetAudioFx(voice_pb2.Empty(), None)
                self.assertEqual("nightcore", got.preset)

                saved = json.loads(state_path.read_text(encoding="utf-8"))
                self.assertEqual("nightcore", saved["fx_preset"])

                # Restored in fresh servicer
                svc2 = DiscordVoiceServicer(transport=_FakeTransport(), config=cfg, pb2=voice_pb2)
                self.assertEqual("nightcore", svc2.fx.preset)
                got2 = await svc2.GetAudioFx(voice_pb2.Empty(), None)
                self.assertEqual("nightcore", got2.preset)

                # Loudnorm enabled passes loudnorm into FFmpegPCMAudio options
                fake_discord, _ = _make_fake_discord_module()
                cfg_loud = load_discord_config(
                    config_file="__nonexistent__.json",
                    environ={
                        "TSBOT_DISCORD_TOKEN": "tok",
                        "TSBOT_VOICE_LOUDNORM_ENABLED": "true",
                    },
                )
                with mock.patch.dict(sys.modules, {"discord": fake_discord}):
                    real_transport = DiscordPyTransport(
                        config=cfg_loud,
                        on_chat_command=mock.AsyncMock(),
                        loop=asyncio.get_running_loop(),
                    )
                    guild = _FakeGuild(1)
                    vch = _FakeVoiceChannel(100, "Music", guild)
                    real_transport._voice_client = await vch.connect()
                    fake_discord.FFmpegPCMAudio.instances.clear()
                    await real_transport.play_audio(
                        "/app/a.flac",
                        start_time_s=0.0,
                        volume_percent=100,
                        fx=AudioFxState(preset="8d"),
                        on_finished=mock.AsyncMock(),
                    )
                    opts = fake_discord.FFmpegPCMAudio.instances[-1].options
                    self.assertIn("apulsator=hz=0.125:amount=0.85", opts)
                    self.assertIn("loudnorm=I=-16:TP=-1.5:LRA=11", opts)

        asyncio.run(scenario())

    def test_checked_ffmpeg_exit_error_vs_intentional_stop(self):
        voice_pb2, _ = _load_voice_protos()

        class _FakeProc:
            def __init__(self, poll_vals: list[int | None], wait_val: int | None = None) -> None:
                self._poll_vals = list(poll_vals)
                self._wait_val = wait_val
                self.wait_calls: list[float] = []

            def poll(self):
                if self._poll_vals:
                    return self._poll_vals.pop(0)
                return self._wait_val

            def wait(self, timeout=None):
                self.wait_calls.append(timeout)
                return self._wait_val

        # 1. Clean exit (rc=0) -> no error
        src_ok = CheckedFFmpegPCMAudio("a.mp3", process=_FakeProc([0]), chunks=[b"pcm"])
        self.assertEqual(b"pcm", src_ok.read())
        self.assertEqual(b"", src_ok.read())
        self.assertIsNone(src_ok.exit_error)

        # 2. Unexpected EOF with poll() -> None then wait(0.5) -> 1 records RuntimeError
        proc_fail = _FakeProc([None], wait_val=1)
        src_fail = CheckedFFmpegPCMAudio("bad.mp3", process=proc_fail, chunks=[b"pcm"])
        self.assertEqual(b"pcm", src_fail.read())
        self.assertEqual(b"", src_fail.read())
        self.assertEqual([0.5], proc_fail.wait_calls)
        self.assertIsInstance(src_fail.exit_error, RuntimeError)
        self.assertIn("ffmpeg exited with code 1", str(src_fail.exit_error))

        # 3. Intentional stop suppresses exit_error even on non-zero signal returncode
        src_stopped = CheckedFFmpegPCMAudio("a.mp3", process=_FakeProc([-15]), chunks=[])
        src_stopped.mark_intentional_stop()
        self.assertEqual(b"", src_stopped.read())
        self.assertIsNone(src_stopped.exit_error)

        # 4. Integration through DiscordPyTransport + DiscordVoiceServicer emits TYPE_ERROR
        fake_discord, _ = _make_fake_discord_module()

        class _ReadableFFmpegPCMAudio(fake_discord.FFmpegPCMAudio):
            next_process: Any = None

            def __init__(self, source: str, *, before_options: str = "", options: str = "") -> None:
                super().__init__(source, before_options=before_options, options=options)
                self._process = self.__class__.next_process

            def read(self) -> bytes:
                return b""

        fake_discord.FFmpegPCMAudio = _ReadableFFmpegPCMAudio

        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                cfg = load_discord_config(
                    config_file="__nonexistent__.json",
                    environ={
                        "TSBOT_DISCORD_TOKEN": "tok",
                        "TSBOT_VOICE_STATE_FILE": str(Path(tmp) / "state.json"),
                        "TSBOT_DISCORD_EMBED_PLAYER_ENABLED": "false",
                    },
                )
                with mock.patch.dict(sys.modules, {"discord": fake_discord}):
                    transport = DiscordPyTransport(
                        config=cfg,
                        on_chat_command=mock.AsyncMock(),
                        loop=asyncio.get_running_loop(),
                    )
                    servicer = DiscordVoiceServicer(transport=transport, config=cfg, pb2=voice_pb2)
                    guild = _FakeGuild(1)
                    vch = _FakeVoiceChannel(100, "Music", guild)
                    vc = await vch.connect()
                    transport._voice_client = vc

                    pb_entry = servicer.events.subscribe(chat=False, playback=True, log=False)
                    _ReadableFFmpegPCMAudio.next_process = _FakeProc([1])
                    await servicer.Play(voice_pb2.PlayRequest(source_url="https://x/1.mp3", title="Broken"), None)
                    _ = pb_entry[0].get_nowait()  # TYPE_STARTED

                    # Simulate FFmpeg reaching EOF with non-zero exit code then _after(None)
                    raw_src = transport._ffmpeg_source
                    self.assertEqual(b"", raw_src.read())
                    after_cb = vc.play_calls[-1][1]
                    after_cb(None)
                    await asyncio.sleep(0.05)

                    err_ev = pb_entry[0].get_nowait()
                    self.assertEqual(voice_pb2.PlaybackEvent.TYPE_ERROR, err_ev.playback.type)
                    self.assertEqual("Broken", err_ev.playback.title)
                    self.assertIn("ffmpeg exited with code 1", err_ev.playback.detail)
                    self.assertEqual(voice_pb2.StatusResponse.STATE_ERROR, servicer.state)

                    # Intentional stop marks source and emits NO TYPE_ERROR
                    _ReadableFFmpegPCMAudio.next_process = _FakeProc([-9])
                    await servicer.Play(voice_pb2.PlayRequest(source_url="https://x/2.mp3", title="Normal"), None)
                    _ = pb_entry[0].get_nowait()  # TYPE_STARTED
                    raw_src2 = transport._ffmpeg_source
                    after_cb2 = vc.play_calls[-1][1]
                    await servicer.Stop(voice_pb2.Empty(), None)
                    self.assertTrue(raw_src2._intentional_stop)
                    self.assertEqual(b"", raw_src2.read())
                    after_cb2(None)
                    await asyncio.sleep(0.05)
                    self.assertTrue(pb_entry[0].empty())

        asyncio.run(scenario())

    def test_voice_channel_status_clear_presence_and_voice_state_updates(self):
        voice_pb2, _ = _load_voice_protos()
        fake_discord, _ = _make_fake_discord_module()

        class _RichVoiceChannel(_FakeVoiceChannel):
            def __init__(self, channel_id: int, name: str, guild: _FakeGuild) -> None:
                super().__init__(channel_id, name, guild)
                self.members: list[Any] = []
                self.status_edits: list[str | None] = []
                self.edit_error: Exception | None = None

            async def edit(self, *, status=None) -> None:
                if self.edit_error is not None:
                    raise self.edit_error
                self.status_edits.append(status)

        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                cfg = load_discord_config(
                    config_file="__nonexistent__.json",
                    environ={
                        "TSBOT_DISCORD_TOKEN": "tok",
                        "TSBOT_DISCORD_TEXT_CHANNEL_ID": "2001",
                        "TSBOT_VOICE_STATE_FILE": str(Path(tmp) / "state.json"),
                        "TSBOT_VOICE_AUTO_PAUSE_EMPTY_CHANNEL": "true",
                        "TSBOT_DISCORD_AUTO_LEAVE_SECONDS": "0",
                        "TSBOT_DISCORD_EMBED_PLAYER_ENABLED": "false",
                    },
                )
                with mock.patch.dict(sys.modules, {"discord": fake_discord}):
                    transport = DiscordPyTransport(
                        config=cfg,
                        on_chat_command=mock.AsyncMock(),
                        loop=asyncio.get_running_loop(),
                    )
                    transport._auto_pause_debounce_s = 0.04
                    servicer = DiscordVoiceServicer(transport=transport, config=cfg, pb2=voice_pb2)
                    transport._ready.set()

                    guild = _FakeGuild(10)
                    vch1 = _RichVoiceChannel(1001, "Music 1", guild)
                    vch2 = _RichVoiceChannel(1002, "Music 2", guild)
                    text_ch = _FakeTextChannel(2001, "notices")
                    transport.client.channels[2001] = text_ch

                    bot_member = types.SimpleNamespace(id=transport.client.user.id, bot=True)
                    alice = types.SimpleNamespace(id=42, bot=False)
                    vch1.members = [bot_member, alice]
                    vc = await vch1.connect()
                    transport._voice_client = vc

                    log_entry = servicer.events.subscribe(chat=False, playback=False, log=True)

                    # Play sets voice channel status; SetClientDescription sets presence
                    await servicer.Play(voice_pb2.PlayRequest(source_url="/app/a.flac", title="晴天"), None)
                    self.assertEqual(["🎵 晴天"], vch1.status_edits)
                    await servicer.SetClientDescription(voice_pb2.SetClientDescriptionRequest(description="正在听 晴天"), None)
                    self.assertIsNotNone(transport.client.last_activity)

                    # Empty presence string clears activity to None
                    await transport.set_presence("   ")
                    self.assertIsNone(transport.client.last_activity)

                    # edit(status=...) failure never crashes
                    vch1.edit_error = TypeError("status unsupported")
                    await transport.set_voice_channel_status("🎵 晴天")
                    vch1.edit_error = None

                    # 1. Auto-pause debounce: listener leaves then quickly rejoins -> NOT paused
                    on_vsu = transport.client.events["on_voice_state_update"]
                    vch1.members = [bot_member]
                    await on_vsu(alice, types.SimpleNamespace(channel=vch1), types.SimpleNamespace(channel=None))
                    await asyncio.sleep(0.01)
                    vch1.members = [bot_member, alice]
                    await on_vsu(alice, types.SimpleNamespace(channel=None), types.SimpleNamespace(channel=vch1))
                    await asyncio.sleep(0.06)
                    self.assertEqual(voice_pb2.StatusResponse.STATE_PLAYING, servicer.state)
                    self.assertTrue(log_entry[0].empty())

                    # 2. Channel stays empty past debounce -> auto-pauses & emits auto_paused log
                    vch1.members = [bot_member]
                    await on_vsu(alice, types.SimpleNamespace(channel=vch1), types.SimpleNamespace(channel=None))
                    await asyncio.sleep(0.08)
                    self.assertEqual(voice_pb2.StatusResponse.STATE_PAUSED, servicer.state)
                    self.assertTrue(servicer._auto_paused)
                    self.assertTrue(vc.is_paused())
                    pause_log = log_entry[0].get_nowait()
                    self.assertEqual("auto_paused: channel empty", pause_log.log.message)

                    # 3. Listener rejoins -> auto-resumes & emits auto_resumed log
                    vch1.members = [bot_member, alice]
                    await on_vsu(alice, types.SimpleNamespace(channel=None), types.SimpleNamespace(channel=vch1))
                    self.assertEqual(voice_pb2.StatusResponse.STATE_PLAYING, servicer.state)
                    self.assertFalse(servicer._auto_paused)
                    self.assertTrue(vc.is_playing())
                    resume_log = log_entry[0].get_nowait()
                    self.assertEqual("auto_resumed: listener joined", resume_log.log.message)

                    # 4. Manual Pause must NOT be overridden when listener leaves and rejoins
                    await servicer.Pause(voice_pb2.Empty(), None)
                    self.assertFalse(servicer._auto_paused)
                    vch1.members = [bot_member]
                    await on_vsu(alice, types.SimpleNamespace(channel=vch1), types.SimpleNamespace(channel=None))
                    await asyncio.sleep(0.08)
                    vch1.members = [bot_member, alice]
                    await on_vsu(alice, types.SimpleNamespace(channel=None), types.SimpleNamespace(channel=vch1))
                    self.assertEqual(voice_pb2.StatusResponse.STATE_PAUSED, servicer.state)
                    self.assertTrue(vc.is_paused())
                    self.assertTrue(log_entry[0].empty())

                    # 5. Bot moved to another voice channel updates status on old & new channels
                    await servicer.Resume(voice_pb2.Empty(), None)
                    vc.channel = vch2
                    vch2.members = [bot_member, alice]
                    await on_vsu(bot_member, types.SimpleNamespace(channel=vch1), types.SimpleNamespace(channel=vch2))
                    self.assertIsNone(vch1.status_edits[-1])
                    self.assertEqual("🎵 晴天", vch2.status_edits[-1])

                    # 6. Bot kicked from voice channel stops audio, clears status & presence, calls on_leave
                    await servicer.SetClientDescription(voice_pb2.SetClientDescriptionRequest(description="Playing"), None)
                    self.assertIsNotNone(transport.client.last_activity)
                    await on_vsu(bot_member, types.SimpleNamespace(channel=vch2), types.SimpleNamespace(channel=None))
                    self.assertIsNone(transport._voice_client)
                    self.assertEqual(voice_pb2.StatusResponse.STATE_IDLE, servicer.state)
                    self.assertIsNone(vch2.status_edits[-1])
                    self.assertIsNone(transport.client.last_activity)
                    kick_log = log_entry[0].get_nowait()
                    self.assertEqual("stopped", kick_log.log.message)

                    # 7. Auto-leave timer leaves empty channel & sends notice, and cancels if listener joins
                    cfg_leave = load_discord_config(
                        config_file="__nonexistent__.json",
                        environ={
                            "TSBOT_DISCORD_TOKEN": "tok",
                            "TSBOT_DISCORD_TEXT_CHANNEL_ID": "2001",
                            "TSBOT_VOICE_STATE_FILE": str(Path(tmp) / "state2.json"),
                            "TSBOT_DISCORD_AUTO_LEAVE_SECONDS": "1",
                            "TSBOT_DISCORD_EMBED_PLAYER_ENABLED": "false",
                        },
                    )
                    transport2 = DiscordPyTransport(
                        config=cfg_leave,
                        on_chat_command=mock.AsyncMock(),
                        loop=asyncio.get_running_loop(),
                    )
                    servicer2 = DiscordVoiceServicer(transport=transport2, config=cfg_leave, pb2=voice_pb2)
                    transport2._ready.set()
                    transport2.client.channels[2001] = text_ch
                    vch3 = _RichVoiceChannel(1003, "Lounge", _FakeGuild(11))
                    vc3 = await vch3.connect()
                    transport2._voice_client = vc3
                    on_vsu2 = transport2.client.events["on_voice_state_update"]

                    # Patch asyncio.sleep only for auto-leave delay so test finishes quickly
                    real_sleep = asyncio.sleep

                    async def _fast_sleep(delay: float):
                        await real_sleep(0.05 if delay >= 1.0 else delay)

                    with mock.patch("discord_voice.server.asyncio.sleep", side_effect=_fast_sleep):
                        # Listener leaves then rejoins quickly -> cancels auto-leave
                        vch3.members = [bot_member]
                        await on_vsu2(alice, types.SimpleNamespace(channel=vch3), types.SimpleNamespace(channel=None))
                        await real_sleep(0.01)
                        vch3.members = [bot_member, alice]
                        await on_vsu2(alice, types.SimpleNamespace(channel=None), types.SimpleNamespace(channel=vch3))
                        await real_sleep(0.08)
                        self.assertTrue(transport2.connected)

                        # Now stays empty -> leaves, stops, clears status, sends notice, resets servicer
                        await servicer2.Play(voice_pb2.PlayRequest(source_url="/app/b.flac", title="Night"), None)
                        vch3.members = [bot_member]
                        await on_vsu2(alice, types.SimpleNamespace(channel=vch3), types.SimpleNamespace(channel=None))
                        await real_sleep(0.1)
                        self.assertFalse(transport2.connected)
                        self.assertIsNone(transport2._voice_client)
                        self.assertEqual(voice_pb2.StatusResponse.STATE_IDLE, servicer2.state)
                        self.assertIsNone(vch3.status_edits[-1])
                        self.assertTrue(any("自动离开" in msg for msg, _ in text_ch.sent))

        asyncio.run(scenario())

    def test_embed_builder_interactive_card_auto_join_and_slash_commands(self):
        voice_pb2, _ = _load_voice_protos()

        # 1. Pure build_now_playing_embed checks (without live Discord)
        embed = build_now_playing_embed(
            title="晴天",
            artist="周杰伦",
            album="叶惠美",
            artwork_url="https://example.com/cover.jpg",
            duration_s=269.4,
            source="netease",
            requested_by="Alice",
            state_label="playing",
            volume_percent=85,
        )
        self.assertEqual("晴天", embed.title)
        self.assertEqual("周杰伦 · 叶惠美", embed.description)
        self.assertEqual("https://example.com/cover.jpg", embed.thumbnail.url)
        fields = {f.name: f.value for f in embed.fields}
        self.assertEqual("▶️ 正在播放", fields["状态"])
        self.assertEqual("04:29", fields["时长"])
        self.assertEqual("网易云", fields["来源"])
        self.assertEqual("85%", fields["音量"])
        self.assertEqual("Alice", fields["点歌人"])

        # Non-http artwork is ignored, 0 duration -> 直播/未知, all source badges mapped
        expected_badges = {
            "netease": "网易云",
            "qqmusic": "QQ音乐",
            "kugou": "酷狗",
            "bilibili": "B站",
            "jellyfin": "Jellyfin",
            "ytdlp": "yt-dlp",
            "url": "直链",
            "local": "本地",
            "upload": "上传",
            "spotify": "Spotify",
        }
        for src_key, badge in expected_badges.items():
            e = build_now_playing_embed(
                title="Live",
                artwork_url="/local/cover.png",
                duration_s=0.0,
                source=src_key,
                state_label="paused",
            )
            self.assertIsNone(e.thumbnail.url)
            fmap = {f.name: f.value for f in e.fields}
            self.assertEqual("⏸ 已暂停", fmap["状态"])
            self.assertEqual("直播/未知", fmap["时长"])
            self.assertEqual(badge, fmap["来源"])

        e_stopped = build_now_playing_embed(title="Done", state_label="stopped")
        self.assertEqual("⏹ 已停止", {f.name: f.value for f in e_stopped.fields}["状态"])

        # 2. Full Discord mock with Embed, ui.View/Button, and app_commands.CommandTree
        fake_discord, no_mentions = _make_fake_discord_module()

        class _FakeEmbed:
            def __init__(self, *, title=None, description=None, color=None) -> None:
                self.title = title
                self.description = description
                self.color = color
                self.thumbnail = types.SimpleNamespace(url=None)
                self.fields: list[Any] = []

            def set_thumbnail(self, *, url=None):
                self.thumbnail = types.SimpleNamespace(url=url)
                return self

            def add_field(self, *, name, value, inline=True):
                self.fields.append(types.SimpleNamespace(name=name, value=value, inline=inline))
                return self

        class _FakeView:
            def __init__(self, *, timeout=180.0) -> None:
                self.timeout = timeout
                self.children: list[Any] = []

            def add_item(self, item) -> None:
                self.children.append(item)

        class _FakeButton:
            def __init__(self, *, label="", style=None, custom_id=None, row=None) -> None:
                self.label = label
                self.style = style
                self.custom_id = custom_id
                self.row = row
                self.callback = None

        class _FakeButtonStyle:
            primary = "primary"
            secondary = "secondary"
            danger = "danger"

        class _FakeChoice:
            def __init__(self, *, name: str, value: str) -> None:
                self.name = name
                self.value = value

        class _FakeRange:
            def __class_getitem__(cls, item):
                return int

        class _FakeCommandTree:
            def __init__(self, client) -> None:
                self.client = client
                self.commands: dict[str, Any] = {}
                self.copied_guilds: list[int] = []
                self.synced_guilds: list[int | None] = []

            def command(self, *, name: str, description: str = ""):
                def _decorator(fn):
                    self.commands[name] = fn
                    return fn
                return _decorator

            def copy_global_to(self, *, guild) -> None:
                self.copied_guilds.append(guild.id)

            async def sync(self, *, guild=None) -> None:
                self.synced_guilds.append(guild.id if guild is not None else None)

        fake_discord.Embed = _FakeEmbed
        fake_discord.ui = types.SimpleNamespace(View=_FakeView, Button=_FakeButton)
        fake_discord.ButtonStyle = _FakeButtonStyle
        fake_discord.Interaction = object
        fake_discord.Object = lambda id: types.SimpleNamespace(id=id)
        fake_discord.app_commands = types.SimpleNamespace(
            CommandTree=_FakeCommandTree,
            Choice=_FakeChoice,
            Range=_FakeRange,
            choices=lambda **_kw: (lambda fn: fn),
            describe=lambda **_kw: (lambda fn: fn),
        )

        class _EditableMessage:
            def __init__(self, embed, view) -> None:
                self.embed = embed
                self.view = view
                self.edits: list[tuple[Any, Any]] = []
                self.fail_edit = False

            async def edit(self, *, embed=None, view=None) -> None:
                if self.fail_edit:
                    raise RuntimeError("404 NotFound")
                self.embed = embed
                self.view = view
                self.edits.append((embed, view))

        class _EmbedTextChannel:
            def __init__(self, channel_id: int) -> None:
                self.id = channel_id
                self.messages: list[_EditableMessage] = []
                self.plain_sent: list[str] = []

            async def send(self, content: str = "", *, embed=None, view=None, allowed_mentions=None):
                if embed is not None:
                    msg = _EditableMessage(embed, view)
                    self.messages.append(msg)
                    return msg
                self.plain_sent.append(content)
                return types.SimpleNamespace(content=content, allowed_mentions=allowed_mentions)

        def _make_interaction(*, user, channel_id: int, guild):
            deferred: list[bool] = []
            replied: list[tuple[str, dict]] = []

            class _Resp:
                def is_done(self) -> bool:
                    return bool(deferred or replied)

                async def defer(self, **_kw) -> None:
                    deferred.append(True)

                async def send_message(self, content: str, **kwargs) -> None:
                    replied.append((content, kwargs))

            return types.SimpleNamespace(
                user=user,
                channel_id=channel_id,
                guild=guild,
                response=_Resp(),
                deferred=deferred,
                replied=replied,
            )

        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                cfg = load_discord_config(
                    config_file="__nonexistent__.json",
                    environ={
                        "TSBOT_DISCORD_TOKEN": "tok",
                        "TSBOT_DISCORD_GUILD_ID": "10",
                        "TSBOT_DISCORD_TEXT_CHANNEL_ID": "2001",
                        "TSBOT_VOICE_STATE_FILE": str(Path(tmp) / "state.json"),
                    },
                )
                chat_forwards: list[dict] = []

                async def _on_chat(**kwargs):
                    chat_forwards.append(kwargs)

                with mock.patch.dict(sys.modules, {"discord": fake_discord}):
                    transport = DiscordPyTransport(
                        config=cfg,
                        on_chat_command=_on_chat,
                        loop=asyncio.get_running_loop(),
                    )
                    servicer = DiscordVoiceServicer(transport=transport, config=cfg, pb2=voice_pb2)
                    guild = _FakeGuild(10)
                    vch = _FakeVoiceChannel(1001, "Music", guild)
                    text_ch = _EmbedTextChannel(2001)
                    transport.client.channels[2001] = text_ch

                    # on_ready syncs slash commands to configured guild
                    await transport.client.events["on_ready"]()
                    self.assertEqual([10], transport._tree.copied_guilds)
                    self.assertEqual([10], transport._tree.synced_guilds)
                    expected_cmds = {
                        "play", "add", "search", "skip", "pause", "resume", "stop",
                        "queue", "now", "help", "volume", "mode", "fx", "save", "load",
                        "join", "leave",
                    }
                    self.assertTrue(expected_cmds.issubset(set(transport._tree.commands.keys())))

                    # Auto-join caller's voice channel on text playback command (!play)
                    alice = types.SimpleNamespace(
                        id=42,
                        name="Alice",
                        display_name="Alice",
                        bot=False,
                        voice=types.SimpleNamespace(channel=vch),
                    )
                    self.assertFalse(transport.connected)
                    await transport.client.events["on_message"](
                        types.SimpleNamespace(author=alice, guild=guild, channel=text_ch, content="!play 晴天")
                    )
                    self.assertTrue(transport.connected)
                    self.assertEqual(1, len(vch.connect_calls))
                    self.assertEqual("play 晴天", chat_forwards[-1]["text"])

                    # Play sends Embed card (no duplicate plain-text notice)
                    await servicer.Play(
                        voice_pb2.PlayRequest(
                            source_url="/app/a.flac",
                            title="晴天",
                            artist="周杰伦",
                            album="叶惠美",
                            artwork_url="https://example.com/a.jpg",
                            duration_s=269.0,
                            source="netease",
                            requested_by="Alice",
                            notice="Plain fallback",
                        ),
                        None,
                    )
                    self.assertEqual(1, len(text_ch.messages))
                    self.assertEqual([], text_ch.plain_sent)
                    card1 = text_ch.messages[0]
                    self.assertEqual("晴天", card1.embed.title)
                    self.assertIsNone(card1.view.timeout)
                    self.assertEqual(8, len(card1.view.children))
                    self.assertEqual([0, 0, 0, 0, 1, 1, 1, 1], [b.row for b in card1.view.children])

                    # Pause, Resume, SetVolume, Play #2, Stop all edit card1 in-place
                    await servicer.Pause(voice_pb2.Empty(), None)
                    self.assertEqual(1, len(text_ch.messages))
                    self.assertEqual("⏸ 已暂停", {f.name: f.value for f in card1.embed.fields}["状态"])

                    await servicer.SetVolume(voice_pb2.SetVolumeRequest(volume_percent=70), None)
                    self.assertEqual("70%", {f.name: f.value for f in card1.embed.fields}["音量"])

                    await servicer.Resume(voice_pb2.Empty(), None)
                    self.assertEqual("▶️ 正在播放", {f.name: f.value for f in card1.embed.fields}["状态"])

                    # If card1 edit fails (deleted), a new card2 is sent and remembered
                    card1.fail_edit = True
                    await servicer.Stop(voice_pb2.Empty(), None)
                    self.assertEqual(2, len(text_ch.messages))
                    self.assertEqual("⏹ 已停止", {f.name: f.value for f in text_ch.messages[-1].embed.fields}["状态"])

                    # Clicking all 8 interactive buttons defers & emits TARGET_MODE_INTERNAL_UI = 4
                    chat_entry = servicer.events.subscribe(chat=True, playback=False, log=False)
                    expected_ui_payloads = [
                        "ui:toggle_pause", "ui:next", "ui:toggle_shuffle", "ui:cycle_repeat",
                        "ui:vol_down", "ui:vol_up", "ui:stop", "ui:queue",
                    ]
                    for btn, expected_payload in zip(card1.view.children, expected_ui_payloads):
                        inter = _make_interaction(user=alice, channel_id=2099, guild=guild)
                        await btn.callback(inter)
                        self.assertEqual([True], inter.deferred)
                        self.assertEqual(2099, transport._last_text_channel_id)
                        ev = chat_entry[0].get_nowait()
                        self.assertEqual(4, voice_pb2.ChatEvent.TARGET_MODE_INTERNAL_UI)
                        self.assertEqual(voice_pb2.ChatEvent.TARGET_MODE_INTERNAL_UI, ev.chat.target_mode)
                        self.assertEqual("42", ev.chat.invoker_unique_id)
                        self.assertEqual("Alice", ev.chat.invoker_name)
                        self.assertEqual(expected_payload, ev.chat.message)

                    # Slash commands emit exact TARGET_MODE_INTERNAL_UI cmd:* payloads + /leave & /join
                    cmds = transport._tree.commands
                    inter_leave = _make_interaction(user=alice, channel_id=2001, guild=guild)
                    await cmds["leave"](inter_leave)
                    self.assertFalse(transport.connected)
                    self.assertTrue(len(inter_leave.replied) == 1)

                    # /play auto-joins caller's voice channel & emits cmd:play
                    inter_play = _make_interaction(user=alice, channel_id=2055, guild=guild)
                    await cmds["play"](inter_play, query="稻香")
                    self.assertTrue(transport.connected)
                    self.assertEqual(2055, transport._last_text_channel_id)
                    self.assertTrue(inter_play.replied[0][1].get("ephemeral"))
                    self.assertEqual("cmd:play 稻香", chat_entry[0].get_nowait().chat.message)

                    slash_cases = [
                        (cmds["play"], {"query": None}, "cmd:play"),
                        (cmds["add"], {"query": "夜曲"}, "cmd:add 夜曲"),
                        (cmds["search"], {"query": "晴天", "platform": "qqmusic"}, "cmd:search -q 晴天"),
                        (cmds["search"], {"query": "晴天", "platform": None}, "cmd:search 晴天"),
                        (cmds["skip"], {}, "cmd:skip"),
                        (cmds["pause"], {}, "cmd:pause"),
                        (cmds["resume"], {}, "cmd:resume"),
                        (cmds["stop"], {}, "cmd:stop"),
                        (cmds["queue"], {}, "cmd:queue"),
                        (cmds["now"], {}, "cmd:now"),
                        (cmds["help"], {}, "cmd:help"),
                        (cmds["volume"], {"level": 125}, "cmd:vol 125"),
                        (cmds["mode"], {"mode": "random"}, "cmd:random"),
                        (cmds["mode"], {"mode": "order"}, "cmd:order"),
                        (cmds["fx"], {"preset": "vaporwave"}, "cmd:fx preset vaporwave"),
                        (cmds["fx"], {"preset": "reset"}, "cmd:fx reset"),
                        (cmds["save"], {"name": "fav"}, "cmd:save_queue fav"),
                        (cmds["load"], {"name": "fav", "append": False}, "cmd:load_queue fav"),
                        (cmds["load"], {"name": "fav", "append": True}, "cmd:load_queue -a fav"),
                    ]
                    for fn, kwargs, expected_msg in slash_cases:
                        inter = _make_interaction(user=alice, channel_id=2055, guild=guild)
                        await fn(inter, **kwargs)
                        ev = chat_entry[0].get_nowait()
                        self.assertEqual(voice_pb2.ChatEvent.TARGET_MODE_INTERNAL_UI, ev.chat.target_mode)
                        self.assertEqual(expected_msg, ev.chat.message)

                    # /join handled directly by transport
                    inter_join = _make_interaction(user=alice, channel_id=2055, guild=guild)
                    await cmds["join"](inter_join)
                    self.assertIn("Music", inter_join.replied[0][0])

                    # When embed_player_enabled=False, plain-text notice is used and no Embed card is sent
                    cfg_plain = load_discord_config(
                        config_file="__nonexistent__.json",
                        environ={
                            "TSBOT_DISCORD_TOKEN": "tok",
                            "TSBOT_DISCORD_TEXT_CHANNEL_ID": "2001",
                            "TSBOT_DISCORD_EMBED_PLAYER_ENABLED": "false",
                            "TSBOT_DISCORD_SLASH_COMMANDS_ENABLED": "false",
                            "TSBOT_VOICE_STATE_FILE": str(Path(tmp) / "state_plain.json"),
                        },
                    )
                    transport_plain = DiscordPyTransport(
                        config=cfg_plain,
                        on_chat_command=_on_chat,
                        loop=asyncio.get_running_loop(),
                    )
                    self.assertIsNone(transport_plain._tree)
                    servicer_plain = DiscordVoiceServicer(transport=transport_plain, config=cfg_plain, pb2=voice_pb2)
                    transport_plain._ready.set()
                    text_ch_plain = _EmbedTextChannel(2001)
                    transport_plain.client.channels[2001] = text_ch_plain
                    transport_plain._voice_client = await _FakeVoiceChannel(1009, "V", _FakeGuild(99)).connect()
                    await servicer_plain.Play(
                        voice_pb2.PlayRequest(source_url="/app/c.flac", title="Plain", notice="Now playing Plain"),
                        None,
                    )
                    self.assertEqual([], text_ch_plain.messages)
                    self.assertEqual(["Now playing Plain"], text_ch_plain.plain_sent)

        asyncio.run(scenario())

    def test_auto_join_and_voice_status_config_parsing(self):
        # Absent / empty default to True for backward compatibility
        cfg_default = load_discord_config(config_file="__nonexistent__.json", environ={})
        self.assertTrue(cfg_default.auto_join_enabled)
        self.assertTrue(cfg_default.voice_status_enabled)

        cfg_empty = load_discord_config(
            config_file="__nonexistent__.json",
            environ={
                "TSBOT_DISCORD_AUTO_JOIN_ENABLED": "",
                "TSBOT_DISCORD_VOICE_STATUS_ENABLED": "",
            },
        )
        self.assertTrue(cfg_empty.auto_join_enabled)
        self.assertTrue(cfg_empty.voice_status_enabled)

        # Env parsing: "0" and "false" -> False
        cfg_env_false = load_discord_config(
            config_file="__nonexistent__.json",
            environ={
                "TSBOT_DISCORD_AUTO_JOIN_ENABLED": "0",
                "TSBOT_DISCORD_VOICE_STATUS_ENABLED": "false",
            },
        )
        self.assertFalse(cfg_env_false.auto_join_enabled)
        self.assertFalse(cfg_env_false.voice_status_enabled)

        cfg_env_false2 = load_discord_config(
            config_file="__nonexistent__.json",
            environ={
                "TSBOT_DISCORD_AUTO_JOIN_ENABLED": "false",
                "TSBOT_DISCORD_VOICE_STATUS_ENABLED": "0",
            },
        )
        self.assertFalse(cfg_env_false2.auto_join_enabled)
        self.assertFalse(cfg_env_false2.voice_status_enabled)

        # voice-service.json overrides env vars
        with tempfile.TemporaryDirectory() as tmp:
            cfg_file = Path(tmp) / "voice-service.json"
            cfg_file.write_text(
                json.dumps({
                    "TSBOT_DISCORD_AUTO_JOIN_ENABLED": False,
                    "TSBOT_DISCORD_VOICE_STATUS_ENABLED": "0",
                }),
                encoding="utf-8",
            )
            cfg_file_false = load_discord_config(
                config_file=cfg_file,
                environ={
                    "TSBOT_DISCORD_AUTO_JOIN_ENABLED": "1",
                    "TSBOT_DISCORD_VOICE_STATUS_ENABLED": "true",
                },
            )
            self.assertFalse(cfg_file_false.auto_join_enabled)
            self.assertFalse(cfg_file_false.voice_status_enabled)

            cfg_file.write_text(
                json.dumps({
                    "TSBOT_DISCORD_AUTO_JOIN_ENABLED": "true",
                    "TSBOT_DISCORD_VOICE_STATUS_ENABLED": True,
                }),
                encoding="utf-8",
            )
            cfg_file_true = load_discord_config(
                config_file=cfg_file,
                environ={
                    "TSBOT_DISCORD_AUTO_JOIN_ENABLED": "0",
                    "TSBOT_DISCORD_VOICE_STATUS_ENABLED": "false",
                },
            )
            self.assertTrue(cfg_file_true.auto_join_enabled)
            self.assertTrue(cfg_file_true.voice_status_enabled)

    def test_auto_join_disabled_blocks_playback_auto_join_but_allows_manual_join(self):
        voice_pb2, _ = _load_voice_protos()
        fake_discord, _ = _make_fake_discord_module()

        class _FakeCommandTree:
            def __init__(self, client) -> None:
                self.client = client
                self.commands: dict[str, Any] = {}

            def command(self, *, name: str, description: str = ""):
                def _decorator(fn):
                    self.commands[name] = fn
                    return fn
                return _decorator

            async def sync(self, *, guild=None) -> None:
                pass

        fake_discord.Interaction = object
        fake_discord.app_commands = types.SimpleNamespace(
            CommandTree=_FakeCommandTree,
            choices=lambda **_kw: (lambda fn: fn),
            describe=lambda **_kw: (lambda fn: fn),
        )

        def _make_interaction(*, user, channel_id: int, guild):
            replied: list[tuple[str, dict]] = []

            class _Resp:
                def is_done(self) -> bool:
                    return bool(replied)

                async def send_message(self, content: str, **kwargs) -> None:
                    replied.append((content, kwargs))

            return types.SimpleNamespace(
                user=user,
                channel_id=channel_id,
                guild=guild,
                response=_Resp(),
                replied=replied,
            )

        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                cfg = load_discord_config(
                    config_file="__nonexistent__.json",
                    environ={
                        "TSBOT_DISCORD_TOKEN": "tok",
                        "TSBOT_DISCORD_AUTO_JOIN_ENABLED": "0",
                        "TSBOT_VOICE_STATE_FILE": str(Path(tmp) / "state.json"),
                    },
                )
                self.assertFalse(cfg.auto_join_enabled)
                chat_forwards: list[dict] = []

                async def _on_chat(**kwargs):
                    chat_forwards.append(kwargs)

                with mock.patch.dict(sys.modules, {"discord": fake_discord}):
                    transport = DiscordPyTransport(
                        config=cfg,
                        on_chat_command=_on_chat,
                        loop=asyncio.get_running_loop(),
                    )
                    servicer = DiscordVoiceServicer(transport=transport, config=cfg, pb2=voice_pb2)
                    guild = _FakeGuild(10)
                    vch = _FakeVoiceChannel(1001, "Music", guild)
                    text_ch = _FakeTextChannel(2001, "general")
                    alice = types.SimpleNamespace(
                        id=42,
                        name="Alice",
                        display_name="Alice",
                        bot=False,
                        voice=types.SimpleNamespace(channel=vch),
                    )

                    # Direct ensure_voice_for_member returns False and does not connect
                    self.assertFalse(await transport.ensure_voice_for_member(alice))
                    self.assertFalse(transport.connected)
                    self.assertEqual(0, len(vch.connect_calls))

                    # Playback text command (!play) does NOT auto-join, still forwards command
                    on_message = transport.client.events["on_message"]
                    await on_message(
                        types.SimpleNamespace(author=alice, guild=guild, channel=text_ch, content="!play 晴天")
                    )
                    self.assertFalse(transport.connected)
                    self.assertEqual(0, len(vch.connect_calls))
                    self.assertEqual("play 晴天", chat_forwards[-1]["text"])

                    # Slash playback command (/play) does NOT auto-join, still emits UI command
                    chat_entry = servicer.events.subscribe(chat=True, playback=False, log=False)
                    inter_play = _make_interaction(user=alice, channel_id=2001, guild=guild)
                    await transport._tree.commands["play"](inter_play, query="稻香")
                    self.assertFalse(transport.connected)
                    self.assertEqual(0, len(vch.connect_calls))
                    self.assertEqual("cmd:play 稻香", chat_entry[0].get_nowait().chat.message)

                    # Manual !join STILL connects to caller's voice channel
                    await on_message(
                        types.SimpleNamespace(author=alice, guild=guild, channel=text_ch, content="!join")
                    )
                    self.assertTrue(transport.connected)
                    self.assertEqual(1, len(vch.connect_calls))
                    self.assertTrue(any("Music" in msg for msg, _ in text_ch.sent))

                    # Leave and verify manual /join also STILL connects
                    await transport.leave_voice(guild=guild)
                    self.assertFalse(transport.connected)
                    inter_join = _make_interaction(user=alice, channel_id=2001, guild=guild)
                    await transport._tree.commands["join"](inter_join)
                    self.assertTrue(transport.connected)
                    self.assertEqual(2, len(vch.connect_calls))

        asyncio.run(scenario())

    def test_voice_status_disabled_skips_channel_edit(self):
        voice_pb2, _ = _load_voice_protos()
        fake_discord, _ = _make_fake_discord_module()

        class _TrackingVoiceChannel(_FakeVoiceChannel):
            def __init__(self, channel_id: int, name: str, guild: _FakeGuild) -> None:
                super().__init__(channel_id, name, guild)
                self.edit_calls: list[dict] = []

            async def edit(self, **kwargs) -> None:
                self.edit_calls.append(kwargs)

        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                cfg = load_discord_config(
                    config_file="__nonexistent__.json",
                    environ={
                        "TSBOT_DISCORD_TOKEN": "tok",
                        "TSBOT_DISCORD_VOICE_STATUS_ENABLED": "false",
                        "TSBOT_DISCORD_EMBED_PLAYER_ENABLED": "false",
                        "TSBOT_VOICE_STATE_FILE": str(Path(tmp) / "state.json"),
                    },
                )
                self.assertFalse(cfg.voice_status_enabled)
                with mock.patch.dict(sys.modules, {"discord": fake_discord}):
                    transport = DiscordPyTransport(
                        config=cfg,
                        on_chat_command=mock.AsyncMock(),
                        loop=asyncio.get_running_loop(),
                    )
                    servicer = DiscordVoiceServicer(transport=transport, config=cfg, pb2=voice_pb2)
                    guild = _FakeGuild(10)
                    vch = _TrackingVoiceChannel(1001, "Music", guild)
                    transport._voice_client = await vch.connect()

                    # Direct calls (with implicit and explicit channel) must be clean no-ops
                    await transport.set_voice_channel_status("🎵 晴天")
                    await transport.set_voice_channel_status("🎵 晴天", channel=vch)
                    await transport.set_voice_channel_status("", channel=vch)
                    self.assertEqual([], vch.edit_calls)

                    # Servicer Play and Stop also never call channel.edit(status=...)
                    await servicer.Play(voice_pb2.PlayRequest(source_url="/app/a.flac", title="晴天"), None)
                    await servicer.Stop(voice_pb2.Empty(), None)
                    self.assertEqual([], vch.edit_calls)

        asyncio.run(scenario())

    def test_set_avatar_rpc_noop_and_config_watcher_reload_fields(self):
        from discord_voice import server as discord_server

        voice_pb2, voice_pb2_grpc = _load_voice_protos()

        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                state_path = Path(tmp) / "state.json"
                cfg = load_discord_config(
                    config_file="__nonexistent__.json",
                    environ={"TSBOT_VOICE_STATE_FILE": str(state_path)},
                )
                svc = DiscordVoiceServicer(transport=_FakeTransport(), config=cfg, pb2=voice_pb2)

                res = await svc.SetAvatar(voice_pb2.SetAvatarRequest(file_path="/tmp/cover.png"), None)
                self.assertTrue(res.ok)
                self.assertEqual("not applicable on discord", res.message)

                # Confirm servicer satisfies full gRPC registration contract including SetAvatar
                class _RegServer:
                    def __init__(self) -> None:
                        self.methods: dict[str, Any] = {}

                    def add_generic_rpc_handlers(self, _handlers) -> None:
                        pass

                    def add_registered_method_handlers(self, _service_name, handlers) -> None:
                        self.methods.update(handlers)

                reg_server = _RegServer()
                voice_pb2_grpc.add_VoiceServiceServicer_to_server(svc, reg_server)
                self.assertIn("SetAvatar", reg_server.methods)

                # Config watcher triggers reload on auto_join_enabled or voice_status_enabled changes
                for env_override in (
                    {"TSBOT_DISCORD_AUTO_JOIN_ENABLED": "0"},
                    {"TSBOT_DISCORD_VOICE_STATUS_ENABLED": "false"},
                ):
                    initial = load_discord_config(config_file="__nonexistent__.json", environ={})
                    updated = load_discord_config(config_file="__nonexistent__.json", environ=env_override)
                    stop_ev = asyncio.Event()
                    with (
                        mock.patch.object(discord_server, "_CONFIG_POLL_SECONDS", 0.0),
                        mock.patch.object(discord_server, "load_discord_config", return_value=updated),
                    ):
                        await asyncio.wait_for(discord_server._watch_config_revision(initial, stop_ev), timeout=1.0)
                    self.assertTrue(stop_ev.is_set())

        asyncio.run(scenario())

    def test_get_status_propagates_connection_error_when_offline(self):
        voice_pb2, _ = _load_voice_protos()

        async def scenario():
            with tempfile.TemporaryDirectory() as tmp:
                state_path = Path(tmp) / "state.json"
                cfg = load_discord_config(
                    config_file="__nonexistent__.json",
                    environ={"TSBOT_VOICE_STATE_FILE": str(state_path)},
                )
                transport = _FakeTransport()
                transport.connected = False
                transport.last_error = "LoginFailure: Improper token has been passed."
                svc = DiscordVoiceServicer(transport=transport, config=cfg, pb2=voice_pb2)

                st_off = await svc.GetStatus(voice_pb2.Empty(), None)
                self.assertFalse(st_off.teamspeak_connected)
                self.assertEqual("LoginFailure: Improper token has been passed.", st_off.connection_error)

                transport.connected = True
                st_on = await svc.GetStatus(voice_pb2.Empty(), None)
                self.assertTrue(st_on.teamspeak_connected)
                self.assertEqual("", st_on.connection_error)

        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()

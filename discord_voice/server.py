from __future__ import annotations

import asyncio
import importlib
import json
import logging
import math
import os
from pathlib import Path
import sys
import time
from typing import Any, Protocol

import grpc

from .audio_fx import AudioFxState, build_ffmpeg_options
from .config import DiscordVoiceConfig, load_discord_config, strip_command_prefix

logger = logging.getLogger("tsbot.discord_voice")

VERSION = "discord-voice-0.1.0"
_CONFIG_POLL_SECONDS = 2.0


def _load_voice_protos():
    repo_root = Path(__file__).resolve().parent.parent
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    from backend.grpc_codegen import ensure_voice_stubs

    ensure_voice_stubs()

    gen_dir = repo_root / "backend" / "_generated"
    if str(gen_dir) not in sys.path:
        sys.path.insert(0, str(gen_dir))

    voice_pb2_grpc = importlib.import_module("voice_pb2_grpc")
    voice_pb2 = importlib.import_module("voice_pb2")
    return voice_pb2, voice_pb2_grpc


class DiscordTransport(Protocol):
    """Abstract voice/chat bridge so gRPC logic stays cleanly unit-testable."""

    @property
    def connected(self) -> bool: ...

    async def play_audio(
        self,
        source_url: str,
        *,
        start_time_s: float,
        volume_percent: int,
        fx: AudioFxState,
        on_finished: Any,
    ) -> None: ...

    async def pause_audio(self) -> None: ...
    async def resume_audio(self) -> None: ...
    async def stop_audio(self) -> None: ...
    async def set_volume(self, volume_percent: int) -> None: ...
    async def send_notice(self, message: str) -> None: ...
    async def set_presence(self, description: str) -> None: ...


class EventHub:
    """Simple async pub/sub fan-out for VoiceService.SubscribeEvents."""

    def __init__(self) -> None:
        self._subscribers: set[tuple[asyncio.Queue, bool, bool, bool]] = set()

    def subscribe(self, *, chat: bool, playback: bool, log: bool) -> tuple[asyncio.Queue, bool, bool, bool]:
        entry = (asyncio.Queue(maxsize=256), chat, playback, log)
        self._subscribers.add(entry)
        return entry

    def unsubscribe(self, entry: tuple[asyncio.Queue, bool, bool, bool]) -> None:
        self._subscribers.discard(entry)

    def publish(self, kind: str, event: Any) -> None:
        for queue, want_chat, want_playback, want_log in list(self._subscribers):
            if kind == "chat" and not want_chat:
                continue
            if kind == "playback" and not want_playback:
                continue
            if kind == "log" and not want_log:
                continue
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                try:
                    queue.get_nowait()
                    queue.put_nowait(event)
                except asyncio.QueueEmpty:
                    pass


class DiscordPyTransport:
    """Real discord.py (>=2.7 with DAVE E2EE via davey) transport."""

    def __init__(
        self,
        *,
        config: DiscordVoiceConfig,
        on_chat_command: Any,
        loop: asyncio.AbstractEventLoop,
        on_leave: Any = None,
    ) -> None:
        import discord  # type: ignore

        self._discord = discord
        self._config = config
        self._on_chat_command = on_chat_command
        self._on_leave = on_leave
        self._loop = loop
        self._voice_client: Any = None
        self._transformer: Any = None
        self._last_text_channel_id: int | None = None
        self._ready = asyncio.Event()
        self._idle_stop_event = asyncio.Event()
        self._voice_lock = asyncio.Lock()
        self._did_initial_auto_join = False
        self._play_token = 0
        self._bg_tasks: set[asyncio.Task[Any]] = set()

        intents = discord.Intents.default()
        intents.message_content = True
        intents.voice_states = True
        intents.guilds = True

        client = discord.Client(intents=intents)
        self.client = client

        @client.event
        async def on_ready() -> None:
            logger.info("Discord bot logged in as %s (id=%s)", client.user, getattr(client.user, "id", "?"))
            self._ready.set()
            if not self._did_initial_auto_join:
                self._did_initial_auto_join = True
                await self._auto_join_configured_channel()

        @client.event
        async def on_message(message: Any) -> None:
            if message.author.bot:
                return
            if self._config.guild_id and getattr(message.guild, "id", None) != self._config.guild_id:
                return
            cleaned = strip_command_prefix(message.content or "", self._config.command_prefix)
            if not cleaned:
                return
            if message.guild is not None:
                self._last_text_channel_id = getattr(message.channel, "id", self._last_text_channel_id)
            low = cleaned.lower()
            if low in {"join", "进频道", "加入"}:
                await self._handle_join_command(message)
                return
            if low in {"leave", "disconnect", "退出", "离开"}:
                await self._handle_leave_command(message)
                return
            await self._on_chat_command(
                invoker_uid=str(message.author.id),
                invoker_name=str(getattr(message.author, "display_name", message.author.name)),
                text=cleaned,
                is_private=message.guild is None,
            )

    def set_on_leave(self, callback: Any) -> None:
        self._on_leave = callback

    def _no_mentions(self) -> Any:
        return self._discord.AllowedMentions.none()

    @property
    def connected(self) -> bool:
        vc = self._voice_client
        return bool(vc is not None and vc.is_connected())

    async def start(self) -> None:
        if not self._config.is_configured:
            logger.warning("TSBOT_DISCORD_TOKEN is not configured; waiting for Web settings apply.")
            await self._idle_stop_event.wait()
            return
        await self.client.start(self._config.token)

    async def close(self) -> None:
        self._idle_stop_event.set()
        try:
            await self.stop_audio()
            for task in list(self._bg_tasks):
                task.cancel()
            if self._voice_client is not None:
                await self._voice_client.disconnect(force=True)
                self._voice_client = None
        except Exception:
            pass
        if not self.client.is_closed():
            await self.client.close()

    async def _auto_join_configured_channel(self) -> None:
        channel_id = self._config.voice_channel_id
        if not channel_id:
            return
        channel = self.client.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.client.fetch_channel(channel_id)
            except Exception as exc:
                logger.warning("Failed to fetch Discord voice channel %s: %s", channel_id, exc)
                return
        await self._connect_to_channel(channel)

    async def _connect_to_channel(self, channel: Any) -> None:
        async with self._voice_lock:
            target_guild = getattr(channel, "guild", None)
            target_guild_id = getattr(target_guild, "id", None)
            target_channel_id = getattr(channel, "id", None)
            guild_vc = getattr(target_guild, "voice_client", None)
            current_vc = self._voice_client

            try:
                # Disconnect cleanly before switching to another guild or replacing a mismatched client.
                if current_vc is not None:
                    current_guild = getattr(current_vc, "guild", None) or getattr(
                        getattr(current_vc, "channel", None), "guild", None
                    )
                    current_guild_id = getattr(current_guild, "id", None)
                    different_guild = (
                        target_guild_id is not None
                        and current_guild_id is not None
                        and current_guild_id != target_guild_id
                    )
                    if different_guild or (guild_vc is not None and current_vc is not guild_vc):
                        await self.stop_audio()
                        try:
                            await current_vc.disconnect(force=True)
                        except Exception as exc:
                            logger.debug("Failed to disconnect previous guild voice client: %s", exc)
                        self._voice_client = None
                        current_vc = None

                active_vc = guild_vc if guild_vc is not None else current_vc

                if active_vc is not None:
                    if active_vc.is_connected():
                        self._voice_client = active_vc
                        if getattr(getattr(active_vc, "channel", None), "id", None) == target_channel_id:
                            return
                        await active_vc.move_to(channel)
                    else:
                        # Existing voice_client is disconnected or stuck reconnecting; clean it up first.
                        try:
                            await active_vc.disconnect(force=True)
                        except Exception as exc:
                            logger.debug("Failed to disconnect stale voice client: %s", exc)
                        self._voice_client = None
                        self._voice_client = await channel.connect(reconnect=True, self_deaf=True)
                else:
                    self._voice_client = await channel.connect(reconnect=True, self_deaf=True)

                logger.info(
                    "Connected to Discord voice channel: %s (%s)",
                    getattr(channel, "name", "?"),
                    getattr(channel, "id", "?"),
                )
            except Exception as exc:
                logger.error("Failed to connect to Discord voice channel: %s", exc)
                raise

    async def _handle_join_command(self, message: Any) -> None:
        voice_state = getattr(message.author, "voice", None)
        channel = getattr(voice_state, "channel", None)
        if channel is None:
            await message.channel.send(
                "Please join a voice channel first. / 请先加入一个语音频道。",
                allowed_mentions=self._no_mentions(),
            )
            return
        try:
            await self._connect_to_channel(channel)
            await message.channel.send(
                f"Joined voice channel: **{channel.name}**",
                allowed_mentions=self._no_mentions(),
            )
        except Exception as exc:
            await message.channel.send(
                f"Failed to join voice channel: {exc}",
                allowed_mentions=self._no_mentions(),
            )

    async def _handle_leave_command(self, message: Any) -> None:
        disconnected_any = False
        async with self._voice_lock:
            await self.stop_audio()
            guild = getattr(message, "guild", None)
            guild_vc = getattr(guild, "voice_client", None)
            clients_to_disconnect: list[Any] = []
            if guild_vc is not None:
                clients_to_disconnect.append(guild_vc)
            if self._voice_client is not None and self._voice_client is not guild_vc:
                clients_to_disconnect.append(self._voice_client)

            for vc in clients_to_disconnect:
                disconnected_any = True
                try:
                    force = not bool(vc.is_connected())
                    await vc.disconnect(force=force)
                except Exception as exc:
                    logger.debug("Disconnect during !leave encountered error: %s", exc)
                    try:
                        await vc.disconnect(force=True)
                    except Exception:
                        pass
            self._voice_client = None

        if disconnected_any:
            if self._on_leave is not None:
                try:
                    await self._on_leave()
                except Exception as exc:
                    logger.debug("on_leave callback failed: %s", exc)
            await message.channel.send(
                "Left the voice channel.",
                allowed_mentions=self._no_mentions(),
            )
        else:
            await message.channel.send(
                "Not currently connected to a voice channel.",
                allowed_mentions=self._no_mentions(),
            )

    async def _ensure_voice_client(self) -> Any:
        if self._voice_client is not None and self._voice_client.is_connected():
            return self._voice_client
        if self._config.voice_channel_id:
            await self._auto_join_configured_channel()
        if self._voice_client is not None and self._voice_client.is_connected():
            return self._voice_client
        raise RuntimeError(
            "Discord bot is not connected to a voice channel. Set TSBOT_DISCORD_VOICE_CHANNEL_ID or send !join in Discord."
        )

    async def play_audio(
        self,
        source_url: str,
        *,
        start_time_s: float,
        volume_percent: int,
        fx: AudioFxState,
        on_finished: Any,
    ) -> None:
        vc = await self._ensure_voice_client()
        self._play_token += 1
        play_token = self._play_token
        if vc.is_playing() or vc.is_paused():
            vc.stop()
        self._transformer = None

        before_opts, opts = build_ffmpeg_options(source_url, start_time_s=start_time_s, fx=fx)
        raw_source = self._discord.FFmpegPCMAudio(source_url, before_options=before_opts, options=opts)
        try:
            transformer = self._discord.PCMVolumeTransformer(raw_source, volume=max(0.0, volume_percent / 100.0))
        except Exception:
            raw_source.cleanup()
            raise

        def _after(err: Exception | None) -> None:
            if play_token != self._play_token:
                return

            def _spawn() -> None:
                if play_token != self._play_token:
                    return
                task = asyncio.create_task(on_finished(err))
                self._bg_tasks.add(task)
                task.add_done_callback(self._bg_tasks.discard)

            try:
                if not self._loop.is_closed():
                    self._loop.call_soon_threadsafe(_spawn)
            except RuntimeError:
                pass

        try:
            vc.play(transformer, after=_after)
        except Exception:
            raw_source.cleanup()
            raise
        self._transformer = transformer

    async def pause_audio(self) -> None:
        if self._voice_client is not None and self._voice_client.is_playing():
            self._voice_client.pause()

    async def resume_audio(self) -> None:
        if self._voice_client is not None and self._voice_client.is_paused():
            self._voice_client.resume()

    async def stop_audio(self) -> None:
        self._play_token += 1
        if self._voice_client is not None and (self._voice_client.is_playing() or self._voice_client.is_paused()):
            self._voice_client.stop()
        self._transformer = None

    async def set_volume(self, volume_percent: int) -> None:
        if self._transformer is not None:
            self._transformer.volume = max(0.0, volume_percent / 100.0)

    async def send_notice(self, message: str) -> None:
        if not message or not self._ready.is_set():
            return
        channel_id = self._config.text_channel_id or self._last_text_channel_id
        if not channel_id:
            return
        channel = self.client.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.client.fetch_channel(channel_id)
            except Exception:
                return
        try:
            await channel.send(message[:1900], allowed_mentions=self._no_mentions())
        except Exception as exc:
            logger.debug("Failed to send Discord notice: %s", exc)

    async def set_presence(self, description: str) -> None:
        if not self._ready.is_set():
            return
        first_line = next((line.strip() for line in (description or "").splitlines() if line.strip()), "")
        if not first_line:
            return
        try:
            activity = self._discord.Activity(
                type=self._discord.ActivityType.listening,
                name=first_line[:120],
            )
            await self.client.change_presence(activity=activity)
        except Exception as exc:
            logger.debug("Failed to update Discord presence: %s", exc)


class DiscordVoiceServicer:
    """Implements tsbot.voice.v1.VoiceService gRPC contract over a DiscordTransport."""

    def __init__(
        self,
        *,
        transport: DiscordTransport,
        config: DiscordVoiceConfig,
        pb2: Any,
    ) -> None:
        self.transport = transport
        self.config = config
        self.pb2 = pb2
        self.events = EventHub()
        self.fx = AudioFxState()
        self.volume_percent = 100
        self.state = pb2.StatusResponse.STATE_IDLE
        self.now_playing_title = ""
        self.now_playing_source_url = ""
        self._started_monotonic: float | None = None
        self._offset_s: float = 0.0
        self._paused_at: float | None = None
        self._generation = 0
        self._lock = asyncio.Lock()
        self._load_persisted_state()
        if hasattr(transport, "set_on_leave") and getattr(transport, "_on_leave", None) is None:
            transport.set_on_leave(self.on_leave)

    def _load_persisted_state(self) -> None:
        raw_path = (self.config.state_file or "").strip()
        if not raw_path:
            return
        path = Path(raw_path)
        try:
            text = path.read_text(encoding="utf-8").strip()
            if not text:
                return
            data = json.loads(text)
        except (FileNotFoundError, OSError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return

        raw_vol = data.get("volume_percent")
        if isinstance(raw_vol, (int, float)) and not isinstance(raw_vol, bool) and math.isfinite(raw_vol):
            self.volume_percent = max(0, min(200, int(raw_vol)))

        def _opt_float(key: str) -> float | None:
            val = data.get(key)
            if isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val):
                return float(val)
            return None

        raw_swap = data.get("fx_swap_lr")
        swap_lr = bool(raw_swap) if isinstance(raw_swap, bool) else None
        self.fx.update(
            pan=_opt_float("fx_pan"),
            width=_opt_float("fx_width"),
            swap_lr=swap_lr,
            bass_db=_opt_float("fx_bass_db"),
            reverb_mix=_opt_float("fx_reverb_mix"),
        )

    def _save_persisted_state(self) -> None:
        raw_path = (self.config.state_file or "").strip()
        if not raw_path:
            return
        path = Path(raw_path)
        payload = {
            "volume_percent": int(self.volume_percent),
            "fx_pan": float(self.fx.pan),
            "fx_width": float(self.fx.width),
            "fx_swap_lr": bool(self.fx.swap_lr),
            "fx_bass_db": float(self.fx.bass_db),
            "fx_reverb_mix": float(self.fx.reverb_mix),
        }
        tmp_path = path.with_name(f".{path.name}.tmp.{os.getpid()}")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            os.replace(tmp_path, path)
        except OSError as exc:
            logger.debug("Failed to persist voice state to %s: %s", path, exc)
            try:
                if tmp_path.exists():
                    tmp_path.unlink()
            except OSError:
                pass

    def _reset_playback_state(self) -> None:
        self.state = self.pb2.StatusResponse.STATE_IDLE
        self.now_playing_title = ""
        self.now_playing_source_url = ""
        self._started_monotonic = None
        self._paused_at = None
        self._offset_s = 0.0

    def _now_ms(self) -> int:
        return int(time.time() * 1000)

    def _current_position_s(self) -> float:
        if self._started_monotonic is None:
            return self._offset_s
        end = self._paused_at if self._paused_at is not None else time.monotonic()
        return max(0.0, self._offset_s + (end - self._started_monotonic))

    def _emit_playback(self, event_type: int, title: str, source_url: str, detail: str = "") -> None:
        ev = self.pb2.Event(
            unix_ms=self._now_ms(),
            playback=self.pb2.PlaybackEvent(
                type=event_type,
                title=title,
                source_url=source_url,
                detail=detail,
            ),
        )
        self.events.publish("playback", ev)

    def _emit_log(self, level: int, message: str) -> None:
        ev = self.pb2.Event(
            unix_ms=self._now_ms(),
            log=self.pb2.LogEvent(
                level=level,
                message=message,
            ),
        )
        self.events.publish("log", ev)

    async def on_leave(self) -> None:
        """Reset playback state when the bot leaves a voice channel (e.g. via !leave)."""
        async with self._lock:
            self._generation += 1
            self._reset_playback_state()
        self._emit_log(self.pb2.LogEvent.LEVEL_INFO, "stopped")

    async def emit_chat(self, *, invoker_uid: str, invoker_name: str, text: str, is_private: bool = False) -> None:
        mode = (
            self.pb2.ChatEvent.TARGET_MODE_PRIVATE
            if is_private
            else self.pb2.ChatEvent.TARGET_MODE_CHANNEL
        )
        ev = self.pb2.Event(
            unix_ms=self._now_ms(),
            chat=self.pb2.ChatEvent(
                target_mode=mode,
                invoker_unique_id=invoker_uid,
                invoker_name=invoker_name,
                message=text,
            ),
        )
        self.events.publish("chat", ev)

    async def _start_internal(
        self,
        title: str,
        source_url: str,
        *,
        start_time_s: float = 0.0,
        notice: str = "",
        emit_start: bool = True,
    ) -> None:
        offset_s = max(0.0, float(start_time_s or 0.0))
        self._generation += 1
        gen = self._generation

        async def _on_finished(err: Exception | None) -> None:
            async with self._lock:
                if gen != self._generation:
                    return
                finished_title = self.now_playing_title
                finished_url = self.now_playing_source_url
                self._reset_playback_state()
                if err:
                    self.state = self.pb2.StatusResponse.STATE_ERROR
            if err:
                self._emit_playback(self.pb2.PlaybackEvent.TYPE_ERROR, finished_title, finished_url, str(err))
            else:
                self._emit_playback(self.pb2.PlaybackEvent.TYPE_FINISHED, finished_title, finished_url, "")

        await self.transport.play_audio(
            source_url,
            start_time_s=offset_s,
            volume_percent=self.volume_percent,
            fx=self.fx,
            on_finished=_on_finished,
        )

        # Mutate state and send notice only after transport.play_audio succeeds.
        self.now_playing_title = title
        self.now_playing_source_url = source_url
        self._offset_s = offset_s
        self._started_monotonic = time.monotonic()
        self._paused_at = None
        self.state = self.pb2.StatusResponse.STATE_PLAYING

        if notice:
            try:
                await self.transport.send_notice(notice)
            except Exception as exc:
                logger.debug("Failed to send playback notice: %s", exc)

        if emit_start:
            self._emit_playback(self.pb2.PlaybackEvent.TYPE_STARTED, title, source_url, "")

    async def Ping(self, request: Any, context: Any) -> Any:
        return self.pb2.PingResponse(version=VERSION)

    async def Play(self, request: Any, context: Any) -> Any:
        source_url = str(request.source_url or "").strip()
        title = str(request.title or "").strip() or source_url
        if not source_url:
            return self.pb2.CommandResponse(ok=False, message="source_url is required")
        async with self._lock:
            try:
                await self._start_internal(title, source_url, start_time_s=0.0, notice=str(request.notice or ""))
                return self.pb2.CommandResponse(ok=True, message="playing")
            except Exception as exc:
                self._reset_playback_state()
                logger.warning("Play failed before playback started: %s", exc)
                if context is not None and hasattr(context, "abort"):
                    await context.abort(grpc.StatusCode.FAILED_PRECONDITION, str(exc))
                return self.pb2.CommandResponse(ok=False, message=str(exc))

    async def Pause(self, request: Any, context: Any) -> Any:
        async with self._lock:
            await self.transport.pause_audio()
            if self.state == self.pb2.StatusResponse.STATE_PLAYING:
                self.state = self.pb2.StatusResponse.STATE_PAUSED
                self._paused_at = time.monotonic()
            return self.pb2.CommandResponse(ok=True, message="paused")

    async def Resume(self, request: Any, context: Any) -> Any:
        async with self._lock:
            await self.transport.resume_audio()
            if self.state == self.pb2.StatusResponse.STATE_PAUSED:
                if self._paused_at is not None and self._started_monotonic is not None:
                    self._offset_s += max(0.0, self._paused_at - self._started_monotonic)
                self._started_monotonic = time.monotonic()
                self._paused_at = None
                self.state = self.pb2.StatusResponse.STATE_PLAYING
            return self.pb2.CommandResponse(ok=True, message="resumed")

    async def Seek(self, request: Any, context: Any) -> Any:
        try:
            raw_time = float(request.time or 0.0)
        except (TypeError, ValueError):
            return self.pb2.CommandResponse(ok=False, message="invalid seek time")
        if not math.isfinite(raw_time):
            return self.pb2.CommandResponse(ok=False, message="seek time must be finite")
        target = max(0.0, raw_time)
        async with self._lock:
            if (
                self.state not in {self.pb2.StatusResponse.STATE_PLAYING, self.pb2.StatusResponse.STATE_PAUSED}
                or not self.now_playing_source_url
            ):
                return self.pb2.CommandResponse(ok=False, message="nothing is playing")
            was_paused = self.state == self.pb2.StatusResponse.STATE_PAUSED
            try:
                await self._start_internal(
                    self.now_playing_title,
                    self.now_playing_source_url,
                    start_time_s=target,
                    emit_start=False,
                )
                if was_paused:
                    await self.transport.pause_audio()
                    self.state = self.pb2.StatusResponse.STATE_PAUSED
                    self._paused_at = time.monotonic()
                return self.pb2.CommandResponse(ok=True, message=f"seeked to {target:.2f}s")
            except Exception as exc:
                self._reset_playback_state()
                return self.pb2.CommandResponse(ok=False, message=str(exc))

    async def Stop(self, request: Any, context: Any) -> Any:
        async with self._lock:
            self._generation += 1
            await self.transport.stop_audio()
            self._reset_playback_state()
        self._emit_log(self.pb2.LogEvent.LEVEL_INFO, "stopped")
        return self.pb2.CommandResponse(ok=True, message="stopped")

    async def Skip(self, request: Any, context: Any) -> Any:
        return await self.Stop(request, context)

    async def SendNotice(self, request: Any, context: Any) -> Any:
        await self.transport.send_notice(str(request.message or ""))
        return self.pb2.CommandResponse(ok=True, message="sent")

    async def SetClientDescription(self, request: Any, context: Any) -> Any:
        await self.transport.set_presence(str(request.description or ""))
        return self.pb2.CommandResponse(ok=True, message="updated")

    async def SetVolume(self, request: Any, context: Any) -> Any:
        async with self._lock:
            self.volume_percent = max(0, min(200, int(request.volume_percent)))
            self._save_persisted_state()
            await self.transport.set_volume(self.volume_percent)
            return self.pb2.CommandResponse(ok=True, message=f"volume={self.volume_percent}")

    async def GetStatus(self, request: Any, context: Any) -> Any:
        return self.pb2.StatusResponse(
            state=self.state,
            now_playing_title=self.now_playing_title,
            now_playing_source_url=self.now_playing_source_url,
            volume_percent=self.volume_percent,
            config_revision=self.config.config_revision,
            teamspeak_connected=self.transport.connected,
        )

    async def SetAudioFx(self, request: Any, context: Any) -> Any:
        async with self._lock:
            changed = self.fx.update(
                pan=request.pan if request.HasField("pan") else None,
                width=request.width if request.HasField("width") else None,
                swap_lr=request.swap_lr if request.HasField("swap_lr") else None,
                bass_db=request.bass_db if request.HasField("bass_db") else None,
                reverb_mix=request.reverb_mix if request.HasField("reverb_mix") else None,
            )
            if changed:
                self._save_persisted_state()
            if changed and self.now_playing_source_url and self.state in {
                self.pb2.StatusResponse.STATE_PLAYING,
                self.pb2.StatusResponse.STATE_PAUSED,
            }:
                pos = self._current_position_s()
                was_paused = self.state == self.pb2.StatusResponse.STATE_PAUSED
                try:
                    await self._start_internal(
                        self.now_playing_title,
                        self.now_playing_source_url,
                        start_time_s=pos,
                        emit_start=False,
                    )
                    if was_paused:
                        await self.transport.pause_audio()
                        self.state = self.pb2.StatusResponse.STATE_PAUSED
                        self._paused_at = time.monotonic()
                except Exception as exc:
                    self._reset_playback_state()
                    return self.pb2.CommandResponse(ok=False, message=f"fx saved; live reload failed: {exc}")
        return self.pb2.CommandResponse(ok=True, message="updated")

    async def GetAudioFx(self, request: Any, context: Any) -> Any:
        return self.pb2.AudioFxResponse(
            pan=self.fx.pan,
            width=self.fx.width,
            swap_lr=self.fx.swap_lr,
            bass_db=self.fx.bass_db,
            reverb_mix=self.fx.reverb_mix,
        )

    async def SubscribeEvents(self, request: Any, context: Any):
        entry = self.events.subscribe(
            chat=bool(request.include_chat),
            playback=bool(request.include_playback),
            log=bool(request.include_log),
        )
        queue = entry[0]
        try:
            while not context.cancelled():
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=1.0)
                except asyncio.TimeoutError:
                    continue
                yield event
        finally:
            self.events.unsubscribe(entry)


async def _watch_config_revision(
    initial: DiscordVoiceConfig,
    stop_event: asyncio.Event,
) -> None:
    while not stop_event.is_set():
        await asyncio.sleep(_CONFIG_POLL_SECONDS)
        latest = load_discord_config()
        if (
            latest.config_revision != initial.config_revision
            or latest.token != initial.token
            or latest.guild_id != initial.guild_id
            or latest.voice_channel_id != initial.voice_channel_id
            or latest.text_channel_id != initial.text_channel_id
            or latest.command_prefix != initial.command_prefix
        ):
            logger.info("Detected updated voice-service.json; restarting Discord voice client.")
            stop_event.set()
            return


async def serve(listen_addr: str = "0.0.0.0:50051") -> None:
    pb2, pb2_grpc = _load_voice_protos()

    while True:
        config = load_discord_config()
        logging.basicConfig(
            level=getattr(logging, config.log_level, logging.INFO),
            format="%(asctime)s [%(levelname)s] [discord-voice] %(message)s",
            force=True,
        )
        loop = asyncio.get_running_loop()
        servicer_holder: list[DiscordVoiceServicer] = []

        async def _forward_chat(*, invoker_uid: str, invoker_name: str, text: str, is_private: bool) -> None:
            if servicer_holder:
                await servicer_holder[0].emit_chat(
                    invoker_uid=invoker_uid,
                    invoker_name=invoker_name,
                    text=text,
                    is_private=is_private,
                )

        async def _notify_leave() -> None:
            if servicer_holder:
                await servicer_holder[0].on_leave()

        transport = DiscordPyTransport(
            config=config,
            on_chat_command=_forward_chat,
            on_leave=_notify_leave,
            loop=loop,
        )
        servicer = DiscordVoiceServicer(transport=transport, config=config, pb2=pb2)
        servicer_holder.append(servicer)

        grpc_server = grpc.aio.server()
        pb2_grpc.add_VoiceServiceServicer_to_server(servicer, grpc_server)
        grpc_server.add_insecure_port(listen_addr)
        await grpc_server.start()
        logger.info("Discord VoiceService gRPC listening on %s (revision=%s)", listen_addr, config.config_revision or "-")

        reload_event = asyncio.Event()
        watcher = asyncio.create_task(_watch_config_revision(config, reload_event))
        bot_task = asyncio.create_task(transport.start())
        reload_task = asyncio.create_task(reload_event.wait())

        try:
            done, pending = await asyncio.wait(
                {reload_task, bot_task},
                return_when=asyncio.FIRST_COMPLETED,
            )
            for task in pending:
                task.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)

            if bot_task in done:
                if not bot_task.cancelled() and bot_task.exception() is not None:
                    logger.error("Discord client exited with error: %s", bot_task.exception())
                elif not reload_event.is_set():
                    logger.warning("Discord client exited unexpectedly while not reloading; restarting in 5s.")
                if not reload_event.is_set():
                    await asyncio.sleep(5.0)
        finally:
            watcher.cancel()
            await asyncio.gather(watcher, return_exceptions=True)
            await transport.close()
            if not bot_task.done():
                bot_task.cancel()
                await asyncio.gather(bot_task, return_exceptions=True)
            if not reload_task.done():
                reload_task.cancel()
                await asyncio.gather(reload_task, return_exceptions=True)
            await grpc_server.stop(grace=2)

        if os.getenv("TSBOT_DISCORD_NO_RELOAD") == "1":
            break

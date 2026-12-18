from __future__ import annotations

import asyncio
from dataclasses import dataclass
import importlib
import json
import logging
import math
import os
from pathlib import Path
import sys
import time
import types
from typing import Any, Protocol

import grpc

from .audio_fx import AudioFxState, build_ffmpeg_options
from .config import DiscordVoiceConfig, load_discord_config, strip_command_prefix
from .slash_commands import register_slash_commands

logger = logging.getLogger("tsbot.discord_voice")

VERSION = "discord-voice-0.2.0"
_CONFIG_POLL_SECONDS = 2.0

_SOURCE_BADGES: dict[str, str] = {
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

_STATE_LABELS: dict[str, tuple[str, int]] = {
    "playing": ("▶️ 正在播放", 0x1DB954),
    "paused": ("⏸ 已暂停", 0xF59E0B),
    "stopped": ("⏹ 已停止", 0x64748B),
}

_PLAYER_CARD_BUTTONS: tuple[tuple[int, str, str, str], ...] = (
    (0, "⏯", "ui:toggle_pause", "primary"),
    (0, "⏭", "ui:next", "secondary"),
    (0, "🔀", "ui:toggle_shuffle", "secondary"),
    (0, "🔁", "ui:cycle_repeat", "secondary"),
    (1, "🔉 -10%", "ui:vol_down", "secondary"),
    (1, "🔊 +10%", "ui:vol_up", "secondary"),
    (1, "⏹", "ui:stop", "danger"),
    (1, "📜 队列", "ui:queue", "secondary"),
)

_PLAYBACK_COMMAND_HEADS = frozenset({
    "play", "p", "播放", "来一首", "放",
    "add", "a", "加", "增加", "入队", "点歌",
    "resume", "continue", "恢复", "继续",
    "skip", "next", "跳过", "下一首", "切歌",
    "select", "选择", "选歌单", "歌单选择",
    "load", "load_queue", "加载队列", "加载清单",
    "b站", "点播b站", "合集", "加入合集", "点播合集", "收藏夹", "加入收藏夹", "点播收藏夹",
    "yt", "youtube", "ytdlp", "ytadd", "点播yt",
    "url", "stream", "直链", "电台", "urladd", "点播直链",
    "local", "本地", "localadd", "点播本地",
    "kg", "kugou", "酷狗", "kgadd", "点播酷狗",
    "jf", "jellyfin", "jfadd", "点播jf",
})


def _extract_command_head(cleaned: str) -> str:
    s = (cleaned or "").strip()
    for sep in (" ", "\t", ":", "："):
        idx = s.find(sep)
        if idx != -1:
            s = s[:idx]
            break
    return s.strip().lower()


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


@dataclass
class NowPlayingMeta:
    title: str = ""
    artist: str = ""
    album: str = ""
    artwork_url: str = ""
    duration_s: float = 0.0
    source: str = ""
    requested_by: str = ""
    state_label: str = "stopped"
    volume_percent: int = 100


class _SimpleEmbed:
    """Lightweight discord.Embed fallback so embed building is testable without discord.py."""

    def __init__(
        self,
        *,
        title: str | None = None,
        description: str | None = None,
        color: int | None = None,
    ) -> None:
        self.title = title
        self.description = description
        self.color = color
        self.thumbnail = types.SimpleNamespace(url=None)
        self.fields: list[Any] = []

    def set_thumbnail(self, *, url: str | None) -> _SimpleEmbed:
        self.thumbnail = types.SimpleNamespace(url=url)
        return self

    def add_field(self, *, name: str, value: str, inline: bool = True) -> _SimpleEmbed:
        self.fields.append(types.SimpleNamespace(name=name, value=value, inline=inline))
        return self

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "title": self.title,
            "description": self.description,
            "color": self.color,
            "fields": [{"name": f.name, "value": f.value, "inline": f.inline} for f in self.fields],
        }
        if self.thumbnail.url:
            out["thumbnail"] = {"url": self.thumbnail.url}
        return out


def format_duration_mmss(duration_s: float) -> str:
    try:
        val = float(duration_s)
    except (TypeError, ValueError):
        return "直播/未知"
    if not math.isfinite(val) or val <= 0.0:
        return "直播/未知"
    total = int(val)
    mins, secs = divmod(total, 60)
    return f"{mins:02d}:{secs:02d}"


def format_source_badge(source: str) -> str:
    clean = (source or "").strip()
    if not clean:
        return "未知"
    return _SOURCE_BADGES.get(clean.lower(), clean)


def build_now_playing_embed(
    *,
    title: str,
    artist: str = "",
    album: str = "",
    artwork_url: str = "",
    duration_s: float = 0.0,
    source: str = "",
    requested_by: str = "",
    state_label: str = "playing",
    volume_percent: int = 100,
    discord_mod: Any = None,
) -> Any:
    """Build a Now Playing Discord Embed (pure & unit-testable without live Discord)."""
    embed_cls: Any = None
    if discord_mod is not None and hasattr(discord_mod, "Embed"):
        embed_cls = discord_mod.Embed
    else:
        try:
            import discord as _discord  # type: ignore

            embed_cls = _discord.Embed
        except Exception:
            embed_cls = _SimpleEmbed

    clean_title = (title or "未命名曲目").strip()[:256]
    clean_artist = (artist or "").strip()
    clean_album = (album or "").strip()
    if clean_artist and clean_album:
        description: str | None = f"{clean_artist} · {clean_album}"[:4096]
    elif clean_artist:
        description = clean_artist[:4096]
    elif clean_album:
        description = clean_album[:4096]
    else:
        description = None

    status_text, color = _STATE_LABELS.get((state_label or "playing").strip().lower(), _STATE_LABELS["playing"])
    embed = embed_cls(title=clean_title, description=description, color=color)

    clean_artwork = (artwork_url or "").strip()
    if clean_artwork.lower().startswith(("http://", "https://")):
        embed.set_thumbnail(url=clean_artwork)

    vol = max(0, min(200, int(volume_percent)))
    req_by = (requested_by or "").strip() or "未知"

    embed.add_field(name="状态", value=status_text, inline=True)
    embed.add_field(name="时长", value=format_duration_mmss(duration_s), inline=True)
    embed.add_field(name="来源", value=format_source_badge(source), inline=True)
    embed.add_field(name="音量", value=f"{vol}%", inline=True)
    embed.add_field(name="点歌人", value=req_by[:256], inline=True)
    return embed


class _CheckedFFmpegMixin:
    """Detect non-zero FFmpeg exit codes on unexpected EOF without false positives on intentional stop."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self._intentional_stop: bool = False
        self.exit_error: Exception | None = None
        super().__init__(*args, **kwargs)

    def mark_intentional_stop(self) -> None:
        self._intentional_stop = True

    def read(self) -> bytes:
        super_read = getattr(super(), "read", None)
        data = super_read() if callable(super_read) else b""
        if not data and not self._intentional_stop and self.exit_error is None:
            self._inspect_process_exit()
        return data

    def _inspect_process_exit(self) -> None:
        proc = getattr(self, "_process", None)
        if proc is None:
            return
        try:
            rc = proc.poll()
            if rc is None:
                try:
                    rc = proc.wait(timeout=0.5)
                except Exception:
                    rc = proc.poll()
        except Exception:
            return
        if rc not in (None, 0):
            self.exit_error = RuntimeError(f"ffmpeg exited with code {rc}")


_CHECKED_FFMPEG_CACHE: dict[type, type] = {}


def create_checked_ffmpeg_audio(base_cls: type, *args: Any, **kwargs: Any) -> Any:
    if issubclass(base_cls, _CheckedFFmpegMixin):
        return base_cls(*args, **kwargs)
    cls = _CHECKED_FFMPEG_CACHE.get(base_cls)
    if cls is None:
        cls = type("CheckedFFmpegPCMAudio", (_CheckedFFmpegMixin, base_cls), {})
        _CHECKED_FFMPEG_CACHE[base_cls] = cls
    return cls(*args, **kwargs)


try:
    import discord as _real_discord  # type: ignore

    class CheckedFFmpegPCMAudio(_CheckedFFmpegMixin, _real_discord.FFmpegPCMAudio):  # type: ignore[misc]
        pass

    class _BaseView(_real_discord.ui.View):  # type: ignore[misc]
        pass
except Exception:
    class _StubFFmpegPCMAudio:
        def __init__(
            self,
            source: str = "",
            *,
            before_options: str = "",
            options: str = "",
            process: Any = None,
            chunks: list[bytes] | None = None,
        ) -> None:
            self.source = source
            self.before_options = before_options
            self.options = options
            self._process = process
            self._chunks = list(chunks or [])
            self.cleaned_up = False

        def read(self) -> bytes:
            if self._chunks:
                return self._chunks.pop(0)
            return b""

        def cleanup(self) -> None:
            self.cleaned_up = True

    class CheckedFFmpegPCMAudio(_CheckedFFmpegMixin, _StubFFmpegPCMAudio):
        pass

    class _BaseView:
        def __init__(self, *, timeout: float | None = None) -> None:
            self.timeout = timeout
            self.children: list[Any] = []

        def add_item(self, item: Any) -> None:
            self.children.append(item)


def _attach_player_buttons(view: Any, discord_mod: Any, on_ui_action: Any) -> Any:
    ui_mod = getattr(discord_mod, "ui", None)
    button_cls = getattr(ui_mod, "Button", None) if ui_mod is not None else None
    style_enum = getattr(discord_mod, "ButtonStyle", None)
    if button_cls is None:
        return view

    for row, label, payload, style_name in _PLAYER_CARD_BUTTONS:
        style = getattr(style_enum, style_name, None) if style_enum is not None else None
        kwargs: dict[str, Any] = {
            "label": label,
            "custom_id": f"tsbot:{payload}",
            "row": row,
        }
        if style is not None:
            kwargs["style"] = style
        btn = button_cls(**kwargs)

        async def _callback(interaction: Any, _payload: str = payload) -> None:
            resp = getattr(interaction, "response", None)
            if resp is not None and hasattr(resp, "defer"):
                try:
                    is_done = resp.is_done() if hasattr(resp, "is_done") else False
                    if not is_done:
                        await resp.defer()
                except Exception as exc:
                    logger.debug("Failed to defer button interaction: %s", exc)
            await on_ui_action(interaction, _payload)

        btn.callback = _callback
        view.add_item(btn)
    return view


class MusicControlView(_BaseView):
    """Persistent 2-row interactive button bar for the Discord Embed player card."""

    def __init__(self, *, on_ui_action: Any, discord_mod: Any = None) -> None:
        super().__init__(timeout=None)
        self._on_ui_action = on_ui_action
        mod = discord_mod
        if mod is None:
            try:
                import discord as _discord  # type: ignore

                mod = _discord
            except Exception:
                mod = None
        if mod is not None:
            _attach_player_buttons(self, mod, on_ui_action)


def create_music_control_view(discord_mod: Any, *, on_ui_action: Any) -> Any:
    ui_mod = getattr(discord_mod, "ui", None)
    view_cls = getattr(ui_mod, "View", None) if ui_mod is not None else None
    button_cls = getattr(ui_mod, "Button", None) if ui_mod is not None else None
    if view_cls is None or button_cls is None:
        return None
    if view_cls is _BaseView:
        return MusicControlView(on_ui_action=on_ui_action, discord_mod=discord_mod)

    class _DynamicMusicControlView(view_cls):  # type: ignore[valid-type, misc]
        def __init__(self) -> None:
            super().__init__(timeout=None)
            _attach_player_buttons(self, discord_mod, on_ui_action)

    return _DynamicMusicControlView()


def _cancel_task_safe(task: asyncio.Task[Any] | None) -> None:
    if task is None or task.done():
        return
    try:
        current = asyncio.current_task()
    except RuntimeError:
        current = None
    if task is not current:
        task.cancel()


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
        on_ui_event: Any = None,
        initial_error: str = "",
    ) -> None:
        import discord  # type: ignore

        self._discord = discord
        self._config = config
        self._on_chat_command = on_chat_command
        self._on_leave = on_leave
        self._on_ui_event = on_ui_event
        self._servicer: Any = None
        self._loop = loop
        self._voice_client: Any = None
        self._transformer: Any = None
        self._ffmpeg_source: Any = None
        self._last_text_channel_id: int | None = None
        self._player_card_message: Any = None
        self._player_card_channel_id: int | None = None
        self._last_error: str = ""
        if initial_error:
            self._set_last_error(initial_error)
        self._ready = asyncio.Event()
        self._idle_stop_event = asyncio.Event()
        self._voice_lock = asyncio.Lock()
        self._did_initial_auto_join = False
        self._did_sync_commands = False
        self._leaving_intentionally = False
        self._play_token = 0
        self._bg_tasks: set[asyncio.Task[Any]] = set()
        self._empty_pause_task: asyncio.Task[Any] | None = None
        self._empty_leave_task: asyncio.Task[Any] | None = None
        self._auto_pause_debounce_s: float = 1.5

        intents = discord.Intents.default()
        intents.message_content = True
        intents.voice_states = True
        intents.guilds = True

        client = discord.Client(intents=intents)
        self.client = client
        self._tree: Any = None
        if self._config.slash_commands_enabled:
            self._tree = register_slash_commands(discord, client, self)

        @client.event
        async def on_ready() -> None:
            logger.info("Discord bot logged in as %s (id=%s)", client.user, getattr(client.user, "id", "?"))
            self._last_error = ""
            self._ready.set()
            if self._tree is not None and not self._did_sync_commands:
                self._did_sync_commands = True
                try:
                    if self._config.guild_id and hasattr(self._discord, "Object"):
                        guild_obj = self._discord.Object(id=self._config.guild_id)
                        if hasattr(self._tree, "copy_global_to"):
                            self._tree.copy_global_to(guild=guild_obj)
                        await self._tree.sync(guild=guild_obj)
                        logger.info("Synced Discord slash commands to guild %s", self._config.guild_id)
                    else:
                        await self._tree.sync()
                        logger.info("Synced global Discord slash commands")
                except Exception as exc:
                    logger.warning("Failed to sync Discord slash commands: %s", exc)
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
            if _extract_command_head(cleaned) in _PLAYBACK_COMMAND_HEADS:
                await self.ensure_voice_for_member(message.author)
            await self._on_chat_command(
                invoker_uid=str(message.author.id),
                invoker_name=str(getattr(message.author, "display_name", message.author.name)),
                text=cleaned,
                is_private=message.guild is None,
            )

        @client.event
        async def on_voice_state_update(member: Any, before: Any, after: Any) -> None:
            await self._handle_voice_state_update(member, before, after)

    def set_on_leave(self, callback: Any) -> None:
        self._on_leave = callback

    def set_on_ui_event(self, callback: Any) -> None:
        self._on_ui_event = callback

    def set_servicer(self, servicer: Any) -> None:
        self._servicer = servicer

    def _no_mentions(self) -> Any:
        return self._discord.AllowedMentions.none()

    def _cancel_empty_pause_timer(self) -> None:
        _cancel_task_safe(self._empty_pause_task)
        self._empty_pause_task = None

    def _cancel_empty_leave_timer(self) -> None:
        _cancel_task_safe(self._empty_leave_task)
        self._empty_leave_task = None

    def _cancel_empty_timers(self) -> None:
        self._cancel_empty_pause_timer()
        self._cancel_empty_leave_timer()

    def _count_listeners(self, channel: Any) -> int:
        members = getattr(channel, "members", None)
        if members is None:
            return 1
        return sum(1 for m in members if not getattr(m, "bot", False))

    def _is_servicer_playing(self) -> bool:
        if self._servicer is None:
            return bool(self._voice_client is not None and self._voice_client.is_playing())
        return bool(self._servicer.state == self._servicer.pb2.StatusResponse.STATE_PLAYING)

    async def _run_auto_pause_debounce(self) -> None:
        try:
            await asyncio.sleep(self._auto_pause_debounce_s)
            vc = self._voice_client
            if vc is None or not vc.is_connected():
                return
            channel = getattr(vc, "channel", None)
            if channel is None or self._count_listeners(channel) > 0:
                return
            if self._servicer is not None:
                await self._servicer.auto_pause_empty()
            else:
                await self.pause_audio()
        except asyncio.CancelledError:
            return
        finally:
            try:
                current = asyncio.current_task()
            except RuntimeError:
                current = None
            if self._empty_pause_task is current:
                self._empty_pause_task = None

    async def _run_auto_leave_timer(self) -> None:
        delay = float(self._config.auto_leave_seconds)
        if delay <= 0:
            return
        try:
            await asyncio.sleep(delay)
            vc = self._voice_client
            if vc is None or not vc.is_connected():
                return
            channel = getattr(vc, "channel", None)
            if channel is None or self._count_listeners(channel) > 0:
                return
            guild = getattr(vc, "guild", None) or getattr(channel, "guild", None)
            left = await self.leave_voice(guild=guild)
            if left:
                await self.send_notice(
                    f"语音频道无人已满 {self._config.auto_leave_seconds} 秒，机器人已自动离开语音频道。"
                )
        except asyncio.CancelledError:
            return
        finally:
            try:
                current = asyncio.current_task()
            except RuntimeError:
                current = None
            if self._empty_leave_task is current:
                self._empty_leave_task = None

    async def _evaluate_channel_occupancy(self, channel: Any) -> None:
        if channel is None:
            return
        listeners = self._count_listeners(channel)
        if listeners == 0:
            if self._config.auto_pause_empty_channel and self._is_servicer_playing():
                if self._empty_pause_task is None or self._empty_pause_task.done():
                    self._empty_pause_task = asyncio.create_task(self._run_auto_pause_debounce())
            if self._config.auto_leave_seconds > 0:
                if self._empty_leave_task is None or self._empty_leave_task.done():
                    self._empty_leave_task = asyncio.create_task(self._run_auto_leave_timer())
        else:
            self._cancel_empty_timers()
            if self._config.auto_pause_empty_channel and self._servicer is not None:
                await self._servicer.auto_resume_if_auto_paused()

    async def _handle_voice_state_update(self, member: Any, before: Any, after: Any) -> None:
        bot_user = getattr(self.client, "user", None)
        bot_id = getattr(bot_user, "id", None)
        member_id = getattr(member, "id", None)
        before_ch = getattr(before, "channel", None)
        after_ch = getattr(after, "channel", None)

        if bot_id is not None and member_id == bot_id:
            if before_ch is not None and after_ch is None:
                # Kicked or disconnected from voice channel
                if self._leaving_intentionally or self._voice_client is None:
                    return
                if self._config.guild_id:
                    ch_guild_id = getattr(getattr(before_ch, "guild", None), "id", None)
                    if ch_guild_id is not None and ch_guild_id != self._config.guild_id:
                        return
                self._cancel_empty_timers()
                self._play_token += 1
                if self._ffmpeg_source is not None and hasattr(self._ffmpeg_source, "mark_intentional_stop"):
                    self._ffmpeg_source.mark_intentional_stop()
                vc = self._voice_client
                if vc is not None and (vc.is_playing() or vc.is_paused()):
                    vc.stop()
                self._transformer = None
                self._ffmpeg_source = None
                self._voice_client = None
                await self.set_voice_channel_status("", channel=before_ch)
                await self.set_presence("")
                if self._on_leave is not None:
                    try:
                        await self._on_leave()
                    except Exception as exc:
                        logger.debug("on_leave callback failed on voice disconnect: %s", exc)
                return

            if before_ch != after_ch and after_ch is not None:
                if self._config.guild_id:
                    ch_guild_id = getattr(getattr(after_ch, "guild", None), "id", None)
                    if ch_guild_id is not None and ch_guild_id != self._config.guild_id:
                        return
                if before_ch is not None:
                    await self.set_voice_channel_status("", channel=before_ch)
                title = getattr(self._servicer, "now_playing_title", "") if self._servicer is not None else ""
                if title:
                    await self.set_voice_channel_status(f"🎵 {title}", channel=after_ch)
                await self._evaluate_channel_occupancy(after_ch)
            return

        vc = self._voice_client
        if vc is None or not vc.is_connected():
            return
        bot_channel = getattr(vc, "channel", None)
        if bot_channel is None:
            return
        bot_ch_id = getattr(bot_channel, "id", None)
        before_id = getattr(before_ch, "id", None)
        after_id = getattr(after_ch, "id", None)
        if before_id != bot_ch_id and after_id != bot_ch_id:
            return
        await self._evaluate_channel_occupancy(bot_channel)

    @property
    def connected(self) -> bool:
        vc = self._voice_client
        return bool(vc is not None and vc.is_connected())

    @property
    def last_error(self) -> str:
        return "" if self.connected else self._last_error

    def _set_last_error(self, msg: str) -> None:
        cleaned = " ".join(str(msg or "").split())
        if len(cleaned) > 300:
            cleaned = cleaned[:297] + "..."
        self._last_error = cleaned

    async def start(self) -> None:
        if not self._config.is_configured:
            self._set_last_error("Discord Bot Token is not configured")
            logger.warning("TSBOT_DISCORD_TOKEN is not configured; waiting for Web settings apply.")
            await self._idle_stop_event.wait()
            return
        try:
            await self.client.start(self._config.token)
        except Exception as exc:
            self._set_last_error(f"{type(exc).__name__}: {exc}")
            raise

    async def close(self) -> None:
        self._idle_stop_event.set()
        self._cancel_empty_timers()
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
                self._set_last_error(f"fetch_channel({channel_id}) failed: {type(exc).__name__}: {exc}")
                logger.warning("Failed to fetch Discord voice channel %s: %s", channel_id, exc)
                return
        try:
            await self._connect_to_channel(channel)
        except Exception:
            # Error already logged and recorded on self._last_error inside _connect_to_channel.
            return

    async def ensure_voice_for_member(self, member: Any) -> bool:
        """Auto-join the caller's voice channel when the bot is not currently in voice."""
        if not self._config.auto_join_enabled:
            return False
        if self.connected:
            return True
        voice_state = getattr(member, "voice", None)
        channel = getattr(voice_state, "channel", None)
        if channel is None:
            return False
        try:
            await self._connect_to_channel(channel)
            return True
        except Exception as exc:
            logger.debug("Auto-join for member %s failed: %s", getattr(member, "id", "?"), exc)
            return False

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

                self._last_error = ""
                logger.info(
                    "Connected to Discord voice channel: %s (%s)",
                    getattr(channel, "name", "?"),
                    getattr(channel, "id", "?"),
                )
            except Exception as exc:
                self._set_last_error(f"{type(exc).__name__}: {exc}")
                logger.error("Failed to connect to Discord voice channel: %s", exc)
                raise

    async def leave_voice(self, guild: Any = None) -> bool:
        """Disconnect cleanly from voice, clearing audio, timers, status, and notifying servicer."""
        self._cancel_empty_timers()
        disconnected_any = False
        self._leaving_intentionally = True
        try:
            async with self._voice_lock:
                await self.stop_audio()
                guild_vc = getattr(guild, "voice_client", None) if guild is not None else None
                clients_to_disconnect: list[Any] = []
                if guild_vc is not None:
                    clients_to_disconnect.append(guild_vc)
                if self._voice_client is not None and self._voice_client is not guild_vc:
                    clients_to_disconnect.append(self._voice_client)

                for vc in clients_to_disconnect:
                    disconnected_any = True
                    if vc is not self._voice_client and vc.is_connected():
                        await self.set_voice_channel_status("", channel=getattr(vc, "channel", None))
                    try:
                        force = not bool(vc.is_connected())
                        await vc.disconnect(force=force)
                    except Exception as exc:
                        logger.debug("Disconnect during leave encountered error: %s", exc)
                        try:
                            await vc.disconnect(force=True)
                        except Exception:
                            pass
                self._voice_client = None
        finally:
            self._leaving_intentionally = False

        if disconnected_any and self._on_leave is not None:
            try:
                await self._on_leave()
            except Exception as exc:
                logger.debug("on_leave callback failed: %s", exc)
        return disconnected_any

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
        disconnected_any = await self.leave_voice(guild=getattr(message, "guild", None))
        if disconnected_any:
            await message.channel.send(
                "Left the voice channel.",
                allowed_mentions=self._no_mentions(),
            )
        else:
            await message.channel.send(
                "Not currently connected to a voice channel.",
                allowed_mentions=self._no_mentions(),
            )

    async def _reply_interaction(
        self,
        interaction: Any,
        content: str,
        *,
        ephemeral: bool = True,
        delete_after: float | None = None,
    ) -> None:
        resp = getattr(interaction, "response", None)
        followup = getattr(interaction, "followup", None)
        kwargs: dict[str, Any] = {
            "ephemeral": ephemeral,
            "allowed_mentions": self._no_mentions(),
        }
        if delete_after is not None:
            kwargs["delete_after"] = delete_after

        is_done = bool(resp.is_done()) if resp is not None and hasattr(resp, "is_done") else False
        if resp is not None and hasattr(resp, "send_message") and not is_done:
            try:
                await resp.send_message(content, **kwargs)
                return
            except TypeError:
                kwargs.pop("delete_after", None)
                try:
                    await resp.send_message(content, **kwargs)
                    return
                except Exception as exc:
                    logger.debug("Failed to reply to slash interaction: %s", exc)
                    return
            except Exception as exc:
                logger.debug("Failed to reply to slash interaction: %s", exc)
                return

        if followup is not None and hasattr(followup, "send"):
            kwargs.pop("delete_after", None)
            try:
                await followup.send(content, **kwargs)
            except Exception as exc:
                logger.debug("Failed to send slash followup: %s", exc)

    def _record_interaction_channel(self, interaction: Any) -> None:
        has_guild_attr = hasattr(interaction, "guild") or hasattr(interaction, "guild_id")
        if has_guild_attr and getattr(interaction, "guild", None) is None and getattr(interaction, "guild_id", None) is None:
            return
        ch_id = getattr(interaction, "channel_id", None)
        if ch_id is None:
            ch_id = getattr(getattr(interaction, "channel", None), "id", None)
        if ch_id is not None:
            self._last_text_channel_id = int(ch_id)

    async def _emit_ui_action(self, interaction: Any, payload: str) -> None:
        self._record_interaction_channel(interaction)
        user = getattr(interaction, "user", None)
        invoker_id = str(getattr(user, "id", "") or "")
        invoker_name = str(getattr(user, "display_name", None) or getattr(user, "name", None) or "Discord")
        if self._on_ui_event is not None:
            await self._on_ui_event(invoker_id=invoker_id, invoker_name=invoker_name, payload=payload)
        elif self._servicer is not None:
            await self._servicer.emit_internal_ui_event(
                invoker_id=invoker_id,
                invoker_name=invoker_name,
                payload=payload,
            )

    async def _dispatch_slash_ui_command(
        self,
        interaction: Any,
        payload: str,
        *,
        auto_join: bool = False,
    ) -> None:
        self._record_interaction_channel(interaction)
        await self._reply_interaction(interaction, "⏳ 已提交指令…", ephemeral=True, delete_after=3)
        if auto_join:
            user = getattr(interaction, "user", None)
            if user is not None:
                await self.ensure_voice_for_member(user)
        await self._emit_ui_action(interaction, payload)

    async def handle_slash_join(self, interaction: Any) -> None:
        self._record_interaction_channel(interaction)
        user = getattr(interaction, "user", None)
        voice_state = getattr(user, "voice", None)
        channel = getattr(voice_state, "channel", None)
        if channel is None:
            await self._reply_interaction(
                interaction,
                "Please join a voice channel first. / 请先加入一个语音频道。",
                ephemeral=True,
            )
            return
        try:
            await self._connect_to_channel(channel)
            await self._reply_interaction(
                interaction,
                f"Joined voice channel: **{getattr(channel, 'name', '')}**",
                ephemeral=True,
            )
        except Exception as exc:
            await self._reply_interaction(
                interaction,
                f"Failed to join voice channel: {exc}",
                ephemeral=True,
            )

    async def handle_slash_leave(self, interaction: Any) -> None:
        self._record_interaction_channel(interaction)
        disconnected = await self.leave_voice(guild=getattr(interaction, "guild", None))
        if disconnected:
            await self._reply_interaction(interaction, "Left the voice channel. / 已离开语音频道。", ephemeral=True)
        else:
            await self._reply_interaction(
                interaction,
                "Not currently connected to a voice channel. / 当前未连接语音频道。",
                ephemeral=True,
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

    async def set_voice_channel_status(self, text: str, *, channel: Any = None) -> None:
        if not self._config.voice_status_enabled:
            return
        target = channel
        if target is None:
            vc = self._voice_client
            if vc is None or not vc.is_connected():
                return
            target = getattr(vc, "channel", None)
        if target is None or not hasattr(target, "edit"):
            return
        clean = (text or "").strip()
        status_val = clean[:480] if clean else None
        try:
            await target.edit(status=status_val)
        except Exception as exc:
            logger.debug("Failed to update Discord voice channel status: %s", exc)

    async def play_audio(
        self,
        source_url: str,
        *,
        start_time_s: float,
        volume_percent: int,
        fx: AudioFxState,
        on_finished: Any,
        title: str = "",
    ) -> None:
        vc = await self._ensure_voice_client()
        self._play_token += 1
        play_token = self._play_token
        if self._ffmpeg_source is not None and hasattr(self._ffmpeg_source, "mark_intentional_stop"):
            self._ffmpeg_source.mark_intentional_stop()
        if vc.is_playing() or vc.is_paused():
            vc.stop()
        self._transformer = None
        self._ffmpeg_source = None

        before_opts, opts = build_ffmpeg_options(
            source_url,
            start_time_s=start_time_s,
            fx=fx,
            loudnorm=self._config.loudnorm_enabled,
        )
        raw_source = create_checked_ffmpeg_audio(
            self._discord.FFmpegPCMAudio,
            source_url,
            before_options=before_opts,
            options=opts,
        )
        try:
            transformer = self._discord.PCMVolumeTransformer(raw_source, volume=max(0.0, volume_percent / 100.0))
        except Exception:
            raw_source.cleanup()
            raise

        def _after(err: Exception | None) -> None:
            if play_token != self._play_token:
                return
            is_intentional = bool(getattr(raw_source, "_intentional_stop", False))
            exit_err = None if is_intentional else getattr(raw_source, "exit_error", None)
            final_err = err or exit_err
            if is_intentional and err is None:
                return

            def _spawn() -> None:
                if play_token != self._play_token:
                    return
                task = asyncio.create_task(on_finished(final_err))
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
        self._ffmpeg_source = raw_source

        if title:
            await self.set_voice_channel_status(f"🎵 {title}")

    async def pause_audio(self) -> None:
        if self._voice_client is not None and self._voice_client.is_playing():
            self._voice_client.pause()

    async def resume_audio(self) -> None:
        if self._voice_client is not None and self._voice_client.is_paused():
            self._voice_client.resume()

    async def stop_audio(self) -> None:
        self._play_token += 1
        if self._ffmpeg_source is not None and hasattr(self._ffmpeg_source, "mark_intentional_stop"):
            self._ffmpeg_source.mark_intentional_stop()
        if self._voice_client is not None and (self._voice_client.is_playing() or self._voice_client.is_paused()):
            self._voice_client.stop()
        self._transformer = None
        self._ffmpeg_source = None
        await self.set_voice_channel_status("")

    async def set_volume(self, volume_percent: int) -> None:
        if self._transformer is not None:
            self._transformer.volume = max(0.0, volume_percent / 100.0)

    async def _resolve_text_channel(self) -> tuple[int | None, Any]:
        if not self._ready.is_set():
            return None, None
        channel_id = self._config.text_channel_id or self._last_text_channel_id
        if not channel_id:
            return None, None
        channel = self.client.get_channel(channel_id)
        if channel is None:
            try:
                channel = await self.client.fetch_channel(channel_id)
            except Exception:
                return None, None
        return int(channel_id), channel

    async def upsert_player_card(self, meta: NowPlayingMeta, *, create_if_missing: bool = True) -> bool:
        """Send or edit the interactive Embed player card in-place to prevent channel spam."""
        if not self._config.embed_player_enabled:
            return False
        if getattr(self._discord, "Embed", None) is None:
            return False

        channel_id, channel = await self._resolve_text_channel()
        if channel_id is None or channel is None:
            return False

        embed = build_now_playing_embed(
            title=meta.title,
            artist=meta.artist,
            album=meta.album,
            artwork_url=meta.artwork_url,
            duration_s=meta.duration_s,
            source=meta.source,
            requested_by=meta.requested_by,
            state_label=meta.state_label,
            volume_percent=meta.volume_percent,
            discord_mod=self._discord,
        )
        view = create_music_control_view(self._discord, on_ui_action=self._emit_ui_action)

        if self._player_card_message is not None and self._player_card_channel_id == channel_id:
            try:
                await self._player_card_message.edit(embed=embed, view=view)
                return True
            except Exception as exc:
                logger.debug("Player card in-place edit failed, resetting card reference: %s", exc)
                self._player_card_message = None
                self._player_card_channel_id = None

        if not create_if_missing:
            return False

        try:
            msg = await channel.send(embed=embed, view=view, allowed_mentions=self._no_mentions())
            self._player_card_message = msg
            self._player_card_channel_id = channel_id
            return True
        except Exception as exc:
            logger.debug("Failed to send Discord Embed player card: %s", exc)
            return False

    async def send_notice(self, message: str) -> None:
        if not message or not self._ready.is_set():
            return
        _, channel = await self._resolve_text_channel()
        if channel is None:
            return
        try:
            await channel.send(message[:1900], allowed_mentions=self._no_mentions())
        except Exception as exc:
            logger.debug("Failed to send Discord notice: %s", exc)

    async def set_presence(self, description: str) -> None:
        if not self._ready.is_set():
            return
        first_line = next((line.strip() for line in (description or "").splitlines() if line.strip()), "")
        try:
            if not first_line:
                await self.client.change_presence(activity=None)
                return
            activity = self._discord.Activity(
                type=self._discord.ActivityType.listening,
                name=first_line[:120],
            )
            await self.client.change_presence(activity=activity)
        except Exception as exc:
            logger.debug("Failed to update Discord presence: %s", exc)


DiscordVoiceBridge = DiscordPyTransport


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
        self.now_playing_meta: NowPlayingMeta | None = None
        self._auto_paused = False
        self._started_monotonic: float | None = None
        self._offset_s: float = 0.0
        self._paused_at: float | None = None
        self._generation = 0
        self._lock = asyncio.Lock()
        self._load_persisted_state()
        if hasattr(transport, "set_on_leave") and getattr(transport, "_on_leave", None) is None:
            transport.set_on_leave(self.on_leave)
        if hasattr(transport, "set_servicer"):
            transport.set_servicer(self)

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
        raw_preset = data.get("fx_preset")
        preset = str(raw_preset) if isinstance(raw_preset, str) else None
        self.fx.update(
            pan=_opt_float("fx_pan"),
            width=_opt_float("fx_width"),
            swap_lr=swap_lr,
            bass_db=_opt_float("fx_bass_db"),
            reverb_mix=_opt_float("fx_reverb_mix"),
            preset=preset,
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
            "fx_preset": str(self.fx.preset),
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
        self._auto_paused = False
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

    async def _clear_presence_safe(self) -> None:
        try:
            await self.transport.set_presence("")
        except Exception as exc:
            logger.debug("Failed to clear Discord presence: %s", exc)

    async def _set_voice_channel_status_safe(self, text: str) -> None:
        if hasattr(self.transport, "set_voice_channel_status"):
            try:
                await self.transport.set_voice_channel_status(text)
            except Exception as exc:
                logger.debug("Failed to set voice channel status: %s", exc)

    async def _refresh_player_card(self, *, state_label: str | None = None, create_if_missing: bool = False) -> bool:
        if not self.config.embed_player_enabled:
            return False
        if not hasattr(self.transport, "upsert_player_card"):
            return False
        meta = self.now_playing_meta
        if meta is None:
            return False
        if state_label is not None:
            meta.state_label = state_label
        meta.volume_percent = self.volume_percent
        try:
            return bool(await self.transport.upsert_player_card(meta, create_if_missing=create_if_missing))
        except Exception as exc:
            logger.debug("Failed to refresh Discord player card: %s", exc)
            return False

    async def on_leave(self) -> None:
        """Reset playback state when the bot leaves a voice channel (e.g. via !leave or kick)."""
        async with self._lock:
            self._generation += 1
            self._reset_playback_state()
        await self._clear_presence_safe()
        await self._refresh_player_card(state_label="stopped", create_if_missing=False)
        self._emit_log(self.pb2.LogEvent.LEVEL_INFO, "stopped")

    async def auto_pause_empty(self) -> bool:
        """Pause playback due to empty voice channel without overriding manual pauses."""
        async with self._lock:
            if self.state != self.pb2.StatusResponse.STATE_PLAYING:
                return False
            await self.transport.pause_audio()
            self.state = self.pb2.StatusResponse.STATE_PAUSED
            self._paused_at = time.monotonic()
            self._auto_paused = True
        await self._refresh_player_card(state_label="paused", create_if_missing=False)
        self._emit_log(self.pb2.LogEvent.LEVEL_INFO, "auto_paused: channel empty")
        return True

    async def auto_resume_if_auto_paused(self) -> bool:
        """Resume playback when a listener joins ONLY if it was auto-paused."""
        async with self._lock:
            if not self._auto_paused or self.state != self.pb2.StatusResponse.STATE_PAUSED:
                return False
            await self.transport.resume_audio()
            if self._paused_at is not None and self._started_monotonic is not None:
                self._offset_s += max(0.0, self._paused_at - self._started_monotonic)
            self._started_monotonic = time.monotonic()
            self._paused_at = None
            self.state = self.pb2.StatusResponse.STATE_PLAYING
            self._auto_paused = False
        await self._refresh_player_card(state_label="playing", create_if_missing=False)
        self._emit_log(self.pb2.LogEvent.LEVEL_INFO, "auto_resumed: listener joined")
        return True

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

    async def emit_internal_ui_event(
        self,
        *,
        invoker_id: str,
        invoker_name: str,
        payload: str,
    ) -> None:
        text = (payload or "").strip()
        if not text:
            return
        ev = self.pb2.Event(
            unix_ms=self._now_ms(),
            chat=self.pb2.ChatEvent(
                target_mode=self.pb2.ChatEvent.TARGET_MODE_INTERNAL_UI,
                invoker_unique_id=str(invoker_id or ""),
                invoker_name=str(invoker_name or ""),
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
        meta: NowPlayingMeta | None = None,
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
            await self._set_voice_channel_status_safe("")
            await self._refresh_player_card(state_label="stopped", create_if_missing=False)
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

        # Mutate state and send notice/card only after transport.play_audio succeeds.
        self.now_playing_title = title
        self.now_playing_source_url = source_url
        self._offset_s = offset_s
        self._started_monotonic = time.monotonic()
        self._paused_at = None
        self._auto_paused = False
        self.state = self.pb2.StatusResponse.STATE_PLAYING
        if meta is not None:
            meta.state_label = "playing"
            meta.volume_percent = self.volume_percent
            self.now_playing_meta = meta
        elif self.now_playing_meta is not None:
            self.now_playing_meta.state_label = "playing"
            self.now_playing_meta.volume_percent = self.volume_percent

        await self._set_voice_channel_status_safe(f"🎵 {title}")

        if emit_start:
            card_sent = False
            if self.config.embed_player_enabled and self.now_playing_meta is not None:
                card_sent = await self._refresh_player_card(state_label="playing", create_if_missing=True)
            if not card_sent and notice:
                try:
                    await self.transport.send_notice(notice)
                except Exception as exc:
                    logger.debug("Failed to send playback notice: %s", exc)
            self._emit_playback(self.pb2.PlaybackEvent.TYPE_STARTED, title, source_url, "")
        elif notice:
            try:
                await self.transport.send_notice(notice)
            except Exception as exc:
                logger.debug("Failed to send playback notice: %s", exc)

    async def Ping(self, request: Any, context: Any) -> Any:
        return self.pb2.PingResponse(version=VERSION)

    async def Play(self, request: Any, context: Any) -> Any:
        source_url = str(request.source_url or "").strip()
        title = str(request.title or "").strip() or source_url
        if not source_url:
            return self.pb2.CommandResponse(ok=False, message="source_url is required")
        raw_dur = getattr(request, "duration_s", 0.0) or 0.0
        try:
            dur_val = float(raw_dur)
            if not math.isfinite(dur_val) or dur_val < 0.0:
                dur_val = 0.0
        except (TypeError, ValueError):
            dur_val = 0.0
        meta = NowPlayingMeta(
            title=title,
            artist=str(getattr(request, "artist", "") or "").strip(),
            album=str(getattr(request, "album", "") or "").strip(),
            artwork_url=str(getattr(request, "artwork_url", "") or "").strip(),
            duration_s=dur_val,
            source=str(getattr(request, "source", "") or "").strip(),
            requested_by=str(getattr(request, "requested_by", "") or "").strip(),
            state_label="playing",
            volume_percent=self.volume_percent,
        )
        async with self._lock:
            try:
                await self._start_internal(
                    title,
                    source_url,
                    start_time_s=0.0,
                    notice=str(request.notice or ""),
                    meta=meta,
                )
                return self.pb2.CommandResponse(ok=True, message="playing")
            except Exception as exc:
                self._reset_playback_state()
                logger.warning("Play failed before playback started: %s", exc)
                if context is not None and hasattr(context, "abort"):
                    await context.abort(grpc.StatusCode.FAILED_PRECONDITION, str(exc))
                return self.pb2.CommandResponse(ok=False, message=str(exc))

    async def Pause(self, request: Any, context: Any) -> Any:
        async with self._lock:
            self._auto_paused = False
            was_active = self.state in {
                self.pb2.StatusResponse.STATE_PLAYING,
                self.pb2.StatusResponse.STATE_PAUSED,
            }
            await self.transport.pause_audio()
            if self.state == self.pb2.StatusResponse.STATE_PLAYING:
                self.state = self.pb2.StatusResponse.STATE_PAUSED
                self._paused_at = time.monotonic()
        await self._refresh_player_card(state_label="paused", create_if_missing=was_active)
        return self.pb2.CommandResponse(ok=True, message="paused")

    async def Resume(self, request: Any, context: Any) -> Any:
        async with self._lock:
            self._auto_paused = False
            was_active = self.state in {
                self.pb2.StatusResponse.STATE_PLAYING,
                self.pb2.StatusResponse.STATE_PAUSED,
            }
            await self.transport.resume_audio()
            if self.state == self.pb2.StatusResponse.STATE_PAUSED:
                if self._paused_at is not None and self._started_monotonic is not None:
                    self._offset_s += max(0.0, self._paused_at - self._started_monotonic)
                self._started_monotonic = time.monotonic()
                self._paused_at = None
                self.state = self.pb2.StatusResponse.STATE_PLAYING
        await self._refresh_player_card(state_label="playing", create_if_missing=was_active)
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
            was_auto_paused = self._auto_paused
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
                    self._auto_paused = was_auto_paused
                return self.pb2.CommandResponse(ok=True, message=f"seeked to {target:.2f}s")
            except Exception as exc:
                self._reset_playback_state()
                return self.pb2.CommandResponse(ok=False, message=str(exc))

    async def Stop(self, request: Any, context: Any) -> Any:
        async with self._lock:
            was_active = self.state in {
                self.pb2.StatusResponse.STATE_PLAYING,
                self.pb2.StatusResponse.STATE_PAUSED,
            }
            self._generation += 1
            await self.transport.stop_audio()
            self._reset_playback_state()
        await self._clear_presence_safe()
        await self._refresh_player_card(state_label="stopped", create_if_missing=was_active)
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

    async def SetAvatar(self, request: Any, context: Any) -> Any:
        return self.pb2.CommandResponse(ok=True, message="not applicable on discord")

    async def SetVolume(self, request: Any, context: Any) -> Any:
        async with self._lock:
            self.volume_percent = max(0, min(200, int(request.volume_percent)))
            self._save_persisted_state()
            await self.transport.set_volume(self.volume_percent)
            is_active = self.state in {
                self.pb2.StatusResponse.STATE_PLAYING,
                self.pb2.StatusResponse.STATE_PAUSED,
            }
        await self._refresh_player_card(create_if_missing=is_active)
        return self.pb2.CommandResponse(ok=True, message=f"volume={self.volume_percent}")

    async def GetStatus(self, request: Any, context: Any) -> Any:
        connected = bool(self.transport.connected)
        connection_error = "" if connected else str(getattr(self.transport, "last_error", "") or "")
        return self.pb2.StatusResponse(
            state=self.state,
            now_playing_title=self.now_playing_title,
            now_playing_source_url=self.now_playing_source_url,
            volume_percent=self.volume_percent,
            config_revision=self.config.config_revision,
            teamspeak_connected=connected,
            connection_error=connection_error,
        )

    async def SetAudioFx(self, request: Any, context: Any) -> Any:
        async with self._lock:
            changed = self.fx.update(
                pan=request.pan if request.HasField("pan") else None,
                width=request.width if request.HasField("width") else None,
                swap_lr=request.swap_lr if request.HasField("swap_lr") else None,
                bass_db=request.bass_db if request.HasField("bass_db") else None,
                reverb_mix=request.reverb_mix if request.HasField("reverb_mix") else None,
                preset=request.preset if request.HasField("preset") else None,
            )
            if changed:
                self._save_persisted_state()
            if changed and self.now_playing_source_url and self.state in {
                self.pb2.StatusResponse.STATE_PLAYING,
                self.pb2.StatusResponse.STATE_PAUSED,
            }:
                pos = self._current_position_s()
                was_paused = self.state == self.pb2.StatusResponse.STATE_PAUSED
                was_auto_paused = self._auto_paused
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
                        self._auto_paused = was_auto_paused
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
            preset=self.fx.preset,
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
            or latest.loudnorm_enabled != initial.loudnorm_enabled
            or latest.auto_pause_empty_channel != initial.auto_pause_empty_channel
            or latest.auto_leave_seconds != initial.auto_leave_seconds
            or latest.slash_commands_enabled != initial.slash_commands_enabled
            or latest.embed_player_enabled != initial.embed_player_enabled
            or latest.auto_join_enabled != initial.auto_join_enabled
            or latest.voice_status_enabled != initial.voice_status_enabled
        ):
            logger.info("Detected updated voice-service.json; restarting Discord voice client.")
            stop_event.set()
            return


async def serve(listen_addr: str = "0.0.0.0:50051") -> None:
    pb2, pb2_grpc = _load_voice_protos()
    last_startup_error = ""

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

        async def _forward_ui(*, invoker_id: str, invoker_name: str, payload: str) -> None:
            if servicer_holder:
                await servicer_holder[0].emit_internal_ui_event(
                    invoker_id=invoker_id,
                    invoker_name=invoker_name,
                    payload=payload,
                )

        async def _notify_leave() -> None:
            if servicer_holder:
                await servicer_holder[0].on_leave()

        transport = DiscordPyTransport(
            config=config,
            on_chat_command=_forward_chat,
            on_leave=_notify_leave,
            on_ui_event=_forward_ui,
            loop=loop,
            initial_error=last_startup_error,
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

            if reload_event.is_set():
                last_startup_error = ""
            elif bot_task in done:
                if not bot_task.cancelled() and bot_task.exception() is not None:
                    exc = bot_task.exception()
                    last_startup_error = f"{type(exc).__name__}: {exc}"
                    logger.error("Discord client exited with error: %s", exc)
                else:
                    last_startup_error = (
                        str(getattr(transport, "last_error", "") or "")
                        or "Discord client exited unexpectedly"
                    )
                    logger.warning("Discord client exited unexpectedly while not reloading; restarting in 5s.")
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

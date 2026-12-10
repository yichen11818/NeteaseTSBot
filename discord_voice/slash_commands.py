"""Discord Slash Command registration helper.

Intentionally omits `from __future__ import annotations` so discord.py's
app_commands runtime annotation inspection receives concrete runtime types
instead of deferred string annotations.
"""

from typing import Any, Optional

_SEARCH_PLATFORM_FLAGS = {
    "netease": "-n",
    "qqmusic": "-q",
    "kugou": "-k",
    "jellyfin": "-j",
}


def _unwrap_choice(value: Any) -> str:
    if value is None:
        return ""
    raw = getattr(value, "value", value)
    return str(raw or "").strip()


def _maybe_choices(app_commands: Any, **kwargs: list[tuple[str, str]]):
    choices_fn = getattr(app_commands, "choices", None)
    choice_cls = getattr(app_commands, "Choice", None)
    if choices_fn is None or choice_cls is None:
        return lambda fn: fn
    built = {
        param: [choice_cls(name=label, value=val) for label, val in items]
        for param, items in kwargs.items()
    }
    return choices_fn(**built)


def _maybe_describe(app_commands: Any, **kwargs: str):
    describe_fn = getattr(app_commands, "describe", None)
    if describe_fn is None:
        return lambda fn: fn
    return describe_fn(**kwargs)


def register_slash_commands(discord_mod: Any, client: Any, transport: Any) -> Any:
    """Create and populate an app_commands.CommandTree bound to `transport`."""
    app_commands = getattr(discord_mod, "app_commands", None)
    if app_commands is None or not hasattr(app_commands, "CommandTree"):
        return None

    tree = app_commands.CommandTree(client)
    interaction_t = getattr(discord_mod, "Interaction", Any)
    range_cls = getattr(app_commands, "Range", None)
    if range_cls is not None:
        try:
            volume_t: Any = range_cls[int, 0, 200]
        except Exception:
            volume_t = int
    else:
        volume_t = int

    @tree.command(name="play", description="播放歌曲或恢复队列播放 / Play a track or resume playback")
    @_maybe_describe(app_commands, query="歌曲名称、链接或编号（留空则直接开始播放队列）")
    async def slash_play(interaction: interaction_t, query: Optional[str] = None) -> None:
        q = (query or "").strip()
        payload = f"cmd:play {q}" if q else "cmd:play"
        await transport._dispatch_slash_ui_command(interaction, payload, auto_join=True)

    @tree.command(name="add", description="点歌并加入播放队列 / Add a track to the queue")
    @_maybe_describe(app_commands, query="歌曲名称、链接或编号")
    async def slash_add(interaction: interaction_t, query: str) -> None:
        q = (query or "").strip()
        payload = f"cmd:add {q}" if q else "cmd:add"
        await transport._dispatch_slash_ui_command(interaction, payload, auto_join=True)

    @tree.command(name="search", description="搜索歌曲 / Search tracks across music platforms")
    @_maybe_describe(app_commands, query="搜索关键词", platform="指定搜索平台（可选）")
    @_maybe_choices(
        app_commands,
        platform=[
            ("网易云音乐 (Netease)", "netease"),
            ("QQ音乐 (QQMusic)", "qqmusic"),
            ("酷狗音乐 (Kugou)", "kugou"),
            ("Jellyfin 媒体库", "jellyfin"),
        ],
    )
    async def slash_search(
        interaction: interaction_t,
        query: str,
        platform: Optional[str] = None,
    ) -> None:
        q = (query or "").strip()
        plat = _unwrap_choice(platform).lower()
        flag = _SEARCH_PLATFORM_FLAGS.get(plat, "")
        if flag and q:
            payload = f"cmd:search {flag} {q}"
        elif q:
            payload = f"cmd:search {q}"
        else:
            payload = "cmd:search"
        await transport._dispatch_slash_ui_command(interaction, payload, auto_join=False)

    @tree.command(name="skip", description="跳过当前曲目 / Skip the current track")
    async def slash_skip(interaction: interaction_t) -> None:
        await transport._dispatch_slash_ui_command(interaction, "cmd:skip", auto_join=False)

    @tree.command(name="pause", description="暂停播放 / Pause playback")
    async def slash_pause(interaction: interaction_t) -> None:
        await transport._dispatch_slash_ui_command(interaction, "cmd:pause", auto_join=False)

    @tree.command(name="resume", description="恢复播放 / Resume playback")
    async def slash_resume(interaction: interaction_t) -> None:
        await transport._dispatch_slash_ui_command(interaction, "cmd:resume", auto_join=False)

    @tree.command(name="stop", description="停止播放 / Stop playback")
    async def slash_stop(interaction: interaction_t) -> None:
        await transport._dispatch_slash_ui_command(interaction, "cmd:stop", auto_join=False)

    @tree.command(name="queue", description="查看当前播放队列 / Show the current queue")
    async def slash_queue(interaction: interaction_t) -> None:
        await transport._dispatch_slash_ui_command(interaction, "cmd:queue", auto_join=False)

    @tree.command(name="now", description="查看当前正在播放的曲目 / Show now playing")
    async def slash_now(interaction: interaction_t) -> None:
        await transport._dispatch_slash_ui_command(interaction, "cmd:now", auto_join=False)

    @tree.command(name="help", description="查看机器人帮助说明 / Show command help")
    async def slash_help(interaction: interaction_t) -> None:
        await transport._dispatch_slash_ui_command(interaction, "cmd:help", auto_join=False)

    @tree.command(name="volume", description="调节音量 (0-200%) / Set playback volume")
    @_maybe_describe(app_commands, level="音量百分比 (0 - 200)")
    async def slash_volume(interaction: interaction_t, level: volume_t) -> None:
        clamped = max(0, min(200, int(level)))
        await transport._dispatch_slash_ui_command(interaction, f"cmd:vol {clamped}", auto_join=False)

    @tree.command(name="mode", description="切换播放模式 / Switch playback order mode")
    @_maybe_describe(app_commands, mode="播放模式")
    @_maybe_choices(
        app_commands,
        mode=[
            ("随机播放 (Random)", "random"),
            ("顺序播放 (Order)", "order"),
        ],
    )
    async def slash_mode(interaction: interaction_t, mode: str) -> None:
        selected = _unwrap_choice(mode).lower()
        payload = "cmd:random" if selected == "random" else "cmd:order"
        await transport._dispatch_slash_ui_command(interaction, payload, auto_join=False)

    @tree.command(name="fx", description="切换音频音效预设 / Apply or reset audio FX preset")
    @_maybe_describe(app_commands, preset="选择音效预设或重置")
    @_maybe_choices(
        app_commands,
        preset=[
            ("无预设 (None)", "none"),
            ("重低音增强 (Bass Boost)", "bass_boost"),
            ("夜核加速 (Nightcore)", "nightcore"),
            ("减速混响 (Slowed + Reverb)", "slowed_reverb"),
            ("8D 环绕 (8D Audio)", "8d"),
            ("伴奏消人声 (Karaoke)", "karaoke"),
            ("蒸汽波 (Vaporwave)", "vaporwave"),
            ("重置全部音效 (Reset)", "reset"),
        ],
    )
    async def slash_fx(interaction: interaction_t, preset: str) -> None:
        selected = _unwrap_choice(preset).lower()
        payload = "cmd:fx reset" if selected == "reset" else f"cmd:fx preset {selected or 'none'}"
        await transport._dispatch_slash_ui_command(interaction, payload, auto_join=False)

    @tree.command(name="save", description="保存当前队列为清单 / Save current queue")
    @_maybe_describe(app_commands, name="清单名称")
    async def slash_save(interaction: interaction_t, name: str) -> None:
        clean_name = (name or "").strip()
        payload = f"cmd:save_queue {clean_name}" if clean_name else "cmd:save_queue"
        await transport._dispatch_slash_ui_command(interaction, payload, auto_join=False)

    @tree.command(name="load", description="加载已保存的队列清单 / Load a saved queue")
    @_maybe_describe(app_commands, name="清单名称", append="是否追加到当前队列末尾（默认替换）")
    async def slash_load(interaction: interaction_t, name: str, append: bool = False) -> None:
        clean_name = (name or "").strip()
        if append:
            payload = f"cmd:load_queue -a {clean_name}" if clean_name else "cmd:load_queue -a"
        else:
            payload = f"cmd:load_queue {clean_name}" if clean_name else "cmd:load_queue"
        await transport._dispatch_slash_ui_command(interaction, payload, auto_join=True)

    @tree.command(name="join", description="让机器人加入你所在的语音频道 / Join your voice channel")
    async def slash_join(interaction: interaction_t) -> None:
        await transport.handle_slash_join(interaction)

    @tree.command(name="leave", description="让机器人离开当前语音频道 / Leave the voice channel")
    async def slash_leave(interaction: interaction_t) -> None:
        await transport.handle_slash_leave(interaction)

    return tree

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any


VALID_FX_PRESETS: tuple[str, ...] = (
    "none",
    "bass_boost",
    "nightcore",
    "slowed_reverb",
    "8d",
    "karaoke",
    "vaporwave",
)

_FX_PRESET_ALIASES: dict[str, str] = {
    "none": "none",
    "off": "none",
    "default": "none",
    "pure": "none",
    "纯净": "none",
    "原声": "none",
    "关闭": "none",
    "bass_boost": "bass_boost",
    "bassboost": "bass_boost",
    "bass-boost": "bass_boost",
    "重低音": "bass_boost",
    "低音": "bass_boost",
    "nightcore": "nightcore",
    "nc": "nightcore",
    "加速": "nightcore",
    "slowed_reverb": "slowed_reverb",
    "slowed": "slowed_reverb",
    "slowed+reverb": "slowed_reverb",
    "slowed-reverb": "slowed_reverb",
    "慢放": "slowed_reverb",
    "慢放混响": "slowed_reverb",
    "8d": "8d",
    "8d环绕": "8d",
    "环绕": "8d",
    "karaoke": "karaoke",
    "伴奏": "karaoke",
    "消人声": "karaoke",
    "vaporwave": "vaporwave",
    "蒸汽波": "vaporwave",
}


def normalize_fx_preset(raw: str | None) -> str | None:
    """Return canonical FX preset name, or None if invalid."""
    key = (raw or "").strip().lower()
    if not key:
        return "none"
    return _FX_PRESET_ALIASES.get(key)


@dataclass(frozen=True)
class CommandSpec:
    id: str
    category: str  # "playback" | "queue" | "sources" | "system"
    label_zh: str
    label_en: str
    description_zh: str
    description_en: str
    usage: str
    default_aliases: tuple[str, ...]


DEFAULT_COMMAND_SPECS: tuple[CommandSpec, ...] = (
    # Playback
    CommandSpec(
        id="play",
        category="playback",
        label_zh="立即播放",
        label_en="Play Now",
        description_zh="播放指定歌曲、搜索结果 #序号、分享短链/Spotify 链接，或无参数播放队首",
        description_en="Play a track, #index, share/Spotify link, or start from queue head",
        usage="play [#序号|ID|链接|关键词]",
        default_aliases=("play", "p", "播放", "来一首", "放"),
    ),
    CommandSpec(
        id="add",
        category="playback",
        label_zh="加入队列",
        label_en="Add to Queue",
        description_zh="将指定歌曲、#序号或分享/Spotify 链接追加到播放队列",
        description_en="Append a track, #index, or share/Spotify link to the queue",
        usage="add <#序号|ID|链接|关键词>",
        default_aliases=("add", "a", "加", "增加", "入队", "点歌"),
    ),
    CommandSpec(
        id="search",
        category="playback",
        label_zh="搜索歌曲",
        label_en="Search",
        description_zh="搜索歌曲（支持 -n 网易云 / -q QQ / -k 酷狗 / -j Jellyfin）并可用 #序号 点播",
        description_en="Search tracks (-n NetEase / -q QQ / -k Kugou / -j Jellyfin) and pick with #N",
        usage="search [-n|-q|-k|-j] <关键词>",
        default_aliases=("search", "s", "find", "搜", "搜索", "查"),
    ),
    CommandSpec(
        id="pause",
        category="playback",
        label_zh="暂停播放",
        label_en="Pause",
        description_zh="暂停当前播放",
        description_en="Pause current playback",
        usage="pause",
        default_aliases=("pause", "暂停"),
    ),
    CommandSpec(
        id="resume",
        category="playback",
        label_zh="恢复播放",
        label_en="Resume",
        description_zh="从暂停位置继续播放",
        description_en="Resume paused playback",
        usage="resume",
        default_aliases=("resume", "continue", "恢复", "继续"),
    ),
    CommandSpec(
        id="stop",
        category="playback",
        label_zh="停止播放",
        label_en="Stop",
        description_zh="停止当前播放并保持空闲",
        description_en="Stop playback",
        usage="stop",
        default_aliases=("stop", "停止"),
    ),
    CommandSpec(
        id="skip",
        category="playback",
        label_zh="切歌 / 下一首",
        label_en="Skip / Next",
        description_zh="跳过当前曲目并播放下一首",
        description_en="Skip the current track and play the next one",
        usage="skip",
        default_aliases=("skip", "next", "跳过", "下一首", "切歌"),
    ),
    CommandSpec(
        id="vol",
        category="playback",
        label_zh="音量调节",
        label_en="Volume",
        description_zh="设置播放音量（0–200%）",
        description_en="Set playback volume (0-200%)",
        usage="vol <0-200>",
        default_aliases=("vol", "volume", "音量", "声音"),
    ),
    CommandSpec(
        id="fx",
        category="playback",
        label_zh="音效与预设",
        label_en="Audio FX & Presets",
        description_zh="调节声像/声场/低音/混响，或一键切换预设（nightcore / slowed_reverb / 8d / bass_boost / karaoke / vaporwave / reset）",
        description_en="Adjust DSP sliders or apply one-click presets (nightcore, slowed_reverb, 8d, bass_boost, karaoke, vaporwave, reset)",
        usage="fx [preset <名>|pan|width|swap|bass|reverb|reset]",
        default_aliases=("fx", "音效"),
    ),
    # Queue
    CommandSpec(
        id="now",
        category="queue",
        label_zh="播放状态",
        label_en="Now Playing",
        description_zh="查看当前曲目、状态、音量与队列数量",
        description_en="Show current track, state, volume, and queue size",
        usage="now",
        default_aliases=("now", "np", "status", "状态", "当前"),
    ),
    CommandSpec(
        id="queue",
        category="queue",
        label_zh="查看队列",
        label_en="View Queue",
        description_zh="显示当前播放队列前几首曲目",
        description_en="Display upcoming tracks in the queue",
        usage="queue",
        default_aliases=("queue", "q", "队列", "列表"),
    ),
    CommandSpec(
        id="clear",
        category="queue",
        label_zh="清空队列",
        label_en="Clear Queue",
        description_zh="清空当前播放队列",
        description_en="Clear all items from the queue",
        usage="clear",
        default_aliases=("clear", "清空", "清空队列"),
    ),
    CommandSpec(
        id="random",
        category="queue",
        label_zh="随机播放",
        label_en="Shuffle Mode",
        description_zh="切换为随机播放模式",
        description_en="Switch playback to shuffle mode",
        usage="random [on|off]",
        default_aliases=("random", "shuffle", "随机", "随机播放", "随机播放列表里的曲目"),
    ),
    CommandSpec(
        id="order",
        category="queue",
        label_zh="顺序播放",
        label_en="Sequential Mode",
        description_zh="切换为顺序播放模式",
        description_en="Switch playback to sequential order",
        usage="order",
        default_aliases=("order", "ordered", "顺序", "顺序播放", "顺序播放列表里的曲目"),
    ),
    CommandSpec(
        id="playlist",
        category="queue",
        label_zh="歌单导入 / 搜索",
        label_en="Playlist Import",
        description_zh="按关键词搜索网易云歌单，或直接导入网易云/QQ/YouTube/Spotify 歌单链接",
        description_en="Search NetEase playlists or import NetEase/QQ/YouTube/Spotify playlist links",
        usage="playlist <关键词|id:ID|歌单链接>",
        default_aliases=("playlist", "playlists", "歌单list", "歌单", "歌单列表"),
    ),
    CommandSpec(
        id="select",
        category="queue",
        label_zh="选择搜索到的歌单",
        label_en="Select Playlist",
        description_zh="从上一次 playlist 搜索结果中按编号选择导入",
        description_en="Import a playlist by index from the previous playlist search",
        usage="select <编号>",
        default_aliases=("select", "选择", "选歌单", "歌单选择"),
    ),
    CommandSpec(
        id="save_queue",
        category="queue",
        label_zh="保存队列清单",
        label_en="Save Queue",
        description_zh="将当前队列保存为命名清单（需开启已存队列功能）",
        description_en="Save current queue as a named snapshot",
        usage="save <清单名称>",
        default_aliases=("save", "保存队列", "保存清单"),
    ),
    CommandSpec(
        id="load_queue",
        category="queue",
        label_zh="加载已存队列",
        label_en="Load Saved Queue",
        description_zh="加载已保存队列（加 -a 追加到当前队列）",
        description_en="Load a saved queue (-a to append)",
        usage="load [-a] <清单名称>",
        default_aliases=("load", "加载队列", "加载清单"),
    ),
    CommandSpec(
        id="list_saved_queues",
        category="queue",
        label_zh="列出已存队列",
        label_en="List Saved Queues",
        description_zh="列出所有已保存的队列清单",
        description_en="List all saved queue snapshots",
        usage="queues",
        default_aliases=("queues", "已存队列", "清单"),
    ),
    # Sources
    CommandSpec(
        id="bilibili_play",
        category="sources",
        label_zh="B站立即播放",
        label_en="Bilibili Play",
        description_zh="输入 BV 号或 B 站链接立即播放音频",
        description_en="Play audio from a Bilibili BV ID or link",
        usage="b站 <BV号或链接>",
        default_aliases=("b站",),
    ),
    CommandSpec(
        id="bilibili_add",
        category="sources",
        label_zh="B站加入队列",
        label_en="Bilibili Add",
        description_zh="将 B 站视频音频加入播放队列",
        description_en="Add a Bilibili video audio to queue",
        usage="点播b站 <BV号或链接>",
        default_aliases=("点播b站",),
    ),
    CommandSpec(
        id="bilibili_season",
        category="sources",
        label_zh="B站合集 / 多P导入",
        label_en="Bilibili Season",
        description_zh="导入整个 B 站合集或多 P 视频",
        description_en="Queue a Bilibili UGC season or multi-part video",
        usage="合集 <合集链接>",
        default_aliases=("合集", "加入合集", "点播合集"),
    ),
    CommandSpec(
        id="bilibili_fav",
        category="sources",
        label_zh="B站收藏夹导入",
        label_en="Bilibili Favorites",
        description_zh="导入 B 站公开收藏夹",
        description_en="Queue a Bilibili favorites folder",
        usage="收藏夹 <收藏夹链接或ID>",
        default_aliases=("收藏夹", "加入收藏夹", "点播收藏夹"),
    ),
    CommandSpec(
        id="kugou_play",
        category="sources",
        label_zh="酷狗立即播放",
        label_en="Kugou Play",
        description_zh="通过内建酷狗直连搜索并立即播放",
        description_en="Search and play from built-in Kugou provider",
        usage="kg <关键词>",
        default_aliases=("kg", "kugou", "酷狗"),
    ),
    CommandSpec(
        id="kugou_add",
        category="sources",
        label_zh="酷狗加入队列",
        label_en="Kugou Add",
        description_zh="通过酷狗搜索并加入队列",
        description_en="Search Kugou and append to queue",
        usage="kgadd <关键词>",
        default_aliases=("kgadd", "点播酷狗"),
    ),
    CommandSpec(
        id="jellyfin_play",
        category="sources",
        label_zh="Jellyfin 立即播放",
        label_en="Jellyfin Play",
        description_zh="从自建 Jellyfin 音乐库搜索并立即播放",
        description_en="Search and play from Jellyfin library",
        usage="jf <关键词>",
        default_aliases=("jf", "jellyfin"),
    ),
    CommandSpec(
        id="jellyfin_add",
        category="sources",
        label_zh="Jellyfin 加入队列",
        label_en="Jellyfin Add",
        description_zh="从 Jellyfin 音乐库搜索并加入队列",
        description_en="Search Jellyfin library and append to queue",
        usage="jfadd <关键词>",
        default_aliases=("jfadd", "点播jf"),
    ),
    CommandSpec(
        id="ytdlp_play",
        category="sources",
        label_zh="yt-dlp 立即播放",
        label_en="yt-dlp Play",
        description_zh="通过 yt-dlp 播放 YouTube / SoundCloud 等站点链接或关键词",
        description_en="Play YouTube/SoundCloud/etc. link or search via yt-dlp",
        usage="yt <关键词或链接>",
        default_aliases=("yt", "youtube", "ytdlp"),
    ),
    CommandSpec(
        id="ytdlp_add",
        category="sources",
        label_zh="yt-dlp 加入队列",
        label_en="yt-dlp Add",
        description_zh="通过 yt-dlp 解析链接或关键词并加入队列",
        description_en="Add a yt-dlp link or search result to queue",
        usage="ytadd <关键词或链接>",
        default_aliases=("ytadd", "点播yt"),
    ),
    CommandSpec(
        id="url_play",
        category="sources",
        label_zh="直链 / 电台播放",
        label_en="Direct URL Play",
        description_zh="直接播放 HTTP(S) 音频流或网络电台",
        description_en="Play a direct HTTP(S) audio stream or web radio",
        usage="url <http(s)链接>",
        default_aliases=("url", "stream", "直链", "电台"),
    ),
    CommandSpec(
        id="url_add",
        category="sources",
        label_zh="直链加入队列",
        label_en="Direct URL Add",
        description_zh="将 HTTP(S) 音频直链加入队列",
        description_en="Append a direct HTTP(S) audio stream to queue",
        usage="urladd <http(s)链接>",
        default_aliases=("urladd", "点播直链"),
    ),
    CommandSpec(
        id="local_play",
        category="sources",
        label_zh="本地音频播放",
        label_en="Local Audio Play",
        description_zh="从本地挂载音频目录搜索并立即播放",
        description_en="Search and play from local audio directory",
        usage="local <文件名关键词>",
        default_aliases=("local", "本地"),
    ),
    CommandSpec(
        id="local_add",
        category="sources",
        label_zh="本地音频入队",
        label_en="Local Audio Add",
        description_zh="将本地音频文件加入队列",
        description_en="Append a local audio file to queue",
        usage="localadd <文件名关键词>",
        default_aliases=("localadd", "点播本地"),
    ),
    # System
    CommandSpec(
        id="desc",
        category="system",
        label_zh="修改机器人简介",
        label_en="Set Description",
        description_zh="更新 TeamSpeak 客户端简介或 Discord 状态文案",
        description_en="Update TeamSpeak client description or Discord presence",
        usage="desc <内容>",
        default_aliases=("desc", "简介", "签名"),
    ),
    CommandSpec(
        id="help",
        category="system",
        label_zh="命令帮助",
        label_en="Help",
        description_zh="在聊天窗口输出当前可用命令列表",
        description_en="Show available chat commands",
        usage="help",
        default_aliases=("help", "h", "?", "帮助", "菜单", "指令", "命令"),
    ),
)

COMMAND_SPEC_BY_ID: dict[str, CommandSpec] = {spec.id: spec for spec in DEFAULT_COMMAND_SPECS}
_WHITESPACE_SEP_RE = re.compile(r"[ \t:：]")
_MAX_ALIAS_LEN = 40
_MAX_ALIASES_PER_CMD = 20


def parse_prefix_list(raw: str) -> list[str]:
    """Parse comma-separated command prefixes, sorted longest-first."""
    text = (raw or "").strip()
    if not text:
        return []
    prefixes: list[str] = []
    for part in text.split(","):
        token = part.strip()
        if token and token not in prefixes:
            prefixes.append(token)
    prefixes.sort(key=len, reverse=True)
    return prefixes


def _clean_aliases(raw_aliases: Any) -> list[str]:
    if isinstance(raw_aliases, str):
        raw_list = [part.strip() for part in re.split(r"[,，\n]+", raw_aliases)]
    elif isinstance(raw_aliases, (list, tuple)):
        raw_list = [str(item or "").strip() for item in raw_aliases]
    else:
        return []
    cleaned: list[str] = []
    seen: set[str] = set()
    for alias in raw_list:
        if not alias:
            continue
        if len(alias) > _MAX_ALIAS_LEN:
            alias = alias[:_MAX_ALIAS_LEN]
        if any(ch in alias for ch in (" ", "\t", "\r", "\n", ":", "：")):
            continue
        low = alias.lower()
        if low in seen:
            continue
        seen.add(low)
        cleaned.append(alias)
        if len(cleaned) >= _MAX_ALIASES_PER_CMD:
            break
    return cleaned


def normalize_command_overrides(raw: str | dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Parse stored JSON or dict into normalized command overrides without raising."""
    if raw is None or raw == "":
        return {}
    data: Any = raw
    if isinstance(raw, str):
        try:
            data = json.loads(raw)
        except (ValueError, TypeError, json.JSONDecodeError):
            return {}
    if not isinstance(data, dict):
        return {}

    result: dict[str, dict[str, Any]] = {}
    for cmd_id, entry in data.items():
        spec = COMMAND_SPEC_BY_ID.get(str(cmd_id))
        if spec is None or not isinstance(entry, dict):
            continue
        enabled = bool(entry.get("enabled", True))
        if "aliases" in entry:
            aliases = _clean_aliases(entry.get("aliases"))
            if not aliases:
                aliases = list(spec.default_aliases)
        else:
            aliases = list(spec.default_aliases)
        default_norm = [a.lower() for a in spec.default_aliases]
        cur_norm = [a.lower() for a in aliases]
        if enabled is True and cur_norm == default_norm:
            continue
        result[spec.id] = {"enabled": enabled, "aliases": aliases}
    return result


def validate_command_overrides(raw: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Strictly validate overrides submitted via PUT /admin/commands."""
    if not isinstance(raw, dict):
        raise ValueError("commands 必须是对象映射")

    normalized: dict[str, dict[str, Any]] = {}
    for cmd_id, entry in raw.items():
        cid = str(cmd_id)
        spec = COMMAND_SPEC_BY_ID.get(cid)
        if spec is None:
            raise ValueError(f"未知命令 ID: {cid}")
        if not isinstance(entry, dict):
            raise ValueError(f"命令 {cid} 配置格式无效")
        enabled = bool(entry.get("enabled", True))
        if "aliases" in entry:
            raw_aliases = entry.get("aliases")
            if isinstance(raw_aliases, str):
                tokens = [t.strip() for t in re.split(r"[,，\n]+", raw_aliases) if t.strip()]
            elif isinstance(raw_aliases, list):
                tokens = [str(t or "").strip() for t in raw_aliases if str(t or "").strip()]
            else:
                raise ValueError(f"命令 {cid} 的别名列表格式无效")
            for token in tokens:
                if len(token) > _MAX_ALIAS_LEN:
                    raise ValueError(f"命令 {cid} 别名过长（最多 {_MAX_ALIAS_LEN} 字符）: {token[:20]}")
                if any(ch in token for ch in (" ", "\t", "\r", "\n", ":", "：")):
                    raise ValueError(f"命令 {cid} 别名不能包含空格或冒号: {token}")
            aliases = _clean_aliases(tokens)
            if enabled and not aliases:
                raise ValueError(f"已启用的命令 {cid} 至少需要保留一个别名")
            if not aliases:
                aliases = list(spec.default_aliases)
        else:
            aliases = list(spec.default_aliases)

        default_norm = [a.lower() for a in spec.default_aliases]
        cur_norm = [a.lower() for a in aliases]
        if enabled is True and cur_norm == default_norm:
            continue
        normalized[cid] = {"enabled": enabled, "aliases": aliases}

    # Verify there are no duplicate aliases among all effective enabled commands.
    owner_by_alias: dict[str, str] = {}
    for spec in DEFAULT_COMMAND_SPECS:
        ov = normalized.get(spec.id)
        enabled = True if ov is None else bool(ov.get("enabled", True))
        if not enabled:
            continue
        aliases = list(spec.default_aliases) if ov is None else list(ov.get("aliases") or spec.default_aliases)
        for alias in aliases:
            key = alias.lower()
            prev = owner_by_alias.get(key)
            if prev is not None and prev != spec.id:
                raise ValueError(f"别名冲突：「{alias}」同时被命令 {prev} 和 {spec.id} 使用")
            owner_by_alias[key] = spec.id

    return normalized


def effective_alias_map(overrides: dict[str, dict[str, Any]] | None = None) -> dict[str, str]:
    """Build lowercased alias -> canonical command ID map for all enabled commands."""
    ov_map = overrides or {}
    alias_to_cmd: dict[str, str] = {}
    for spec in DEFAULT_COMMAND_SPECS:
        ov = ov_map.get(spec.id)
        if ov is not None and not bool(ov.get("enabled", True)):
            continue
        aliases = ov.get("aliases") if (ov is not None and ov.get("aliases")) else spec.default_aliases
        for alias in aliases:
            key = str(alias).strip().lower()
            if key and key not in alias_to_cmd:
                alias_to_cmd[key] = spec.id
    return alias_to_cmd


def is_command_enabled(cmd_id: str, overrides: dict[str, dict[str, Any]] | None = None) -> bool:
    if cmd_id not in COMMAND_SPEC_BY_ID:
        return False
    ov = (overrides or {}).get(cmd_id)
    if ov is None:
        return True
    return bool(ov.get("enabled", True))


def parse_chat_message(
    message: str,
    *,
    prefix: str = "",
    require_prefix: bool = False,
    overrides: dict[str, dict[str, Any]] | None = None,
) -> tuple[str | None, str]:
    """Parse raw chat text into (canonical_cmd_id, arg) using configured prefixes & overrides."""
    msg = (message or "").strip()
    if not msg:
        return None, ""

    configured_prefixes = parse_prefix_list(prefix)
    matched_prefix = False
    s = msg
    if configured_prefixes:
        for pfx in configured_prefixes:
            if s.startswith(pfx):
                s = s[len(pfx):].lstrip()
                matched_prefix = True
                break
        if not matched_prefix and require_prefix:
            return None, ""
    else:
        if s.startswith("!") or s.startswith("！"):
            s = s[1:].lstrip()
            matched_prefix = True
        elif require_prefix:
            return None, ""

    if not s:
        return None, ""

    match = _WHITESPACE_SEP_RE.search(s)
    if match:
        idx = match.start()
        sep = s[idx]
        head = s[:idx]
        tail = s[idx + 1:]
        if sep in (":", "："):
            tail = tail.lstrip()
    else:
        head = s
        tail = ""

    head_norm = head.strip().lower()
    if not head_norm:
        return None, ""

    alias_map = effective_alias_map(overrides)
    cmd = alias_map.get(head_norm)
    if not cmd:
        return None, ""
    return cmd, tail.strip()


def build_command_catalog(
    overrides: dict[str, dict[str, Any]] | None,
    *,
    prefix: str = "",
    require_prefix: bool = False,
    discord_prefix: str = "!",
) -> dict[str, Any]:
    """Build JSON payload for GET /admin/commands."""
    ov_map = overrides or {}
    items: list[dict[str, Any]] = []
    for spec in DEFAULT_COMMAND_SPECS:
        ov = ov_map.get(spec.id)
        enabled = True if ov is None else bool(ov.get("enabled", True))
        aliases = list(spec.default_aliases) if ov is None else list(ov.get("aliases") or spec.default_aliases)
        default_norm = [a.lower() for a in spec.default_aliases]
        cur_norm = [a.lower() for a in aliases]
        customized = (not enabled) or (cur_norm != default_norm)
        items.append({
            "id": spec.id,
            "category": spec.category,
            "label_zh": spec.label_zh,
            "label_en": spec.label_en,
            "description_zh": spec.description_zh,
            "description_en": spec.description_en,
            "usage": spec.usage,
            "default_aliases": list(spec.default_aliases),
            "aliases": aliases,
            "enabled": enabled,
            "customized": customized,
        })
    return {
        "prefix": prefix,
        "require_prefix": bool(require_prefix),
        "discord_prefix": discord_prefix,
        "commands": items,
    }


def format_dynamic_help(
    *,
    prefix: str = "",
    require_prefix: bool = False,
    overrides: dict[str, dict[str, Any]] | None = None,
) -> str:
    """Format concise chat help reflecting currently enabled commands, aliases, and prefix."""
    ov_map = overrides or {}
    prefixes = parse_prefix_list(prefix)
    if prefixes:
        pfx_label = f"prefix: {' / '.join(prefixes)}" + (" (required)" if require_prefix else " (optional)")
    else:
        pfx_label = "required ! prefix" if require_prefix else "optional ! prefix"

    def alias_pair(cmd_id: str) -> str | None:
        spec = COMMAND_SPEC_BY_ID.get(cmd_id)
        if spec is None:
            return None
        ov = ov_map.get(cmd_id)
        if ov is not None and not bool(ov.get("enabled", True)):
            return None
        aliases = list(spec.default_aliases) if ov is None else list(ov.get("aliases") or spec.default_aliases)
        if not aliases:
            return None
        # Show up to 2 concise aliases
        if len(aliases) == 1:
            return aliases[0]
        return f"{aliases[0]}|{aliases[1]}"

    def join_line(entries: list[str | None]) -> str | None:
        kept = [e for e in entries if e]
        return " / ".join(kept) if kept else None

    lines = [f"Commands ({pfx_label}):"]
    row_defs: list[list[tuple[str, str]]] = [
        [("help", ""), ("now", ""), ("queue", ""), ("clear", "")],
        [("search", " [-n|-q|-k|-j] <关键词>")],
        [("play", " [#序号|ID|链接|Spotify|关键词]"), ("add", " <同上>")],
        [("kugou_play", ""), ("jellyfin_play", ""), ("bilibili_play", ""), ("bilibili_season", ""), ("bilibili_fav", ""), ("ytdlp_play", ""), ("url_play", ""), ("local_play", "")],
        [("playlist", " <关键词|id:ID|链接>"), ("select", " <编号>")],
        [("save_queue", " <名>"), ("load_queue", " [-a] <名>"), ("list_saved_queues", "")],
        [("order", ""), ("random", ""), ("pause", ""), ("resume", ""), ("stop", ""), ("skip", "")],
        [("vol", " <0-200>"), ("fx", " [preset <名>|pan|width|swap|bass|reverb|reset]")],
    ]
    for row in row_defs:
        rendered: list[str | None] = []
        for cid, suffix in row:
            pair = alias_pair(cid)
            if pair:
                rendered.append(f"{pair}{suffix}")
        line = join_line(rendered)
        if line:
            lines.append(line)
    return "\n".join(lines)

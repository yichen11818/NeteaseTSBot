from __future__ import annotations

from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import re
import time
from typing import Any, Literal

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .config import settings
from .music_quality import NETEASE_QUALITIES
from .queue_quality import QQMUSIC_QUALITIES
from .crypto import (
    decrypt_text,
    encrypt_text,
    get_cookie_key_file,
    get_cookie_key_source,
    is_placeholder_cookie_key,
)
from .models import AppSetting
from .logger import reconfigure_logger
from .managed_assets import asset_path, assets_payload, ASSET_BY_KEY, voice_avatar_config_path


SettingType = Literal["string", "integer", "boolean", "secret", "password", "url", "select", "multiline"]


@dataclass(frozen=True)
class SettingDefinition:
    key: str
    group: str
    label: str
    type: SettingType = "string"
    env: str = ""
    default: Any = ""
    sensitive: bool = False
    restart: str = "none"
    minimum: int | None = None
    maximum: int | None = None
    options: tuple[str, ...] = ()
    help: str = ""
    backend_attr: str = ""
    strict_integer: bool = False


DEFINITIONS: tuple[SettingDefinition, ...] = (
    SettingDefinition("web.app_name", "web", "界面名称", env="TSBOT_WEB_APP_NAME", default="Yumi TSBot", backend_attr="web_app_name"),
    SettingDefinition("web.log_level", "web", "Web 日志等级", type="select", env="VITE_LOG_LEVEL", default="INFO", options=("DEBUG", "INFO", "WARN", "ERROR"), backend_attr="web_log_level"),
    SettingDefinition("backend.netease_enabled", "music_netease", "启用网易云音乐", type="boolean", env="TSBOT_NETEASE_ENABLED", default=True, backend_attr="netease_enabled"),
    SettingDefinition("backend.netease_api_base", "music_netease", "网易云 API 地址", type="url", env="TSBOT_NETEASE_API_BASE", default="http://127.0.0.1:3000/", backend_attr="netease_api_base"),
    SettingDefinition("backend.netease_default_quality", "music_netease", "默认请求音质", type="select", env="TSBOT_NETEASE_DEFAULT_QUALITY", default="auto", options=NETEASE_QUALITIES, backend_attr="netease_default_quality", help="auto 为自动最高，仅影响新点播。"),
    SettingDefinition("backend.netease_random_cn_ip", "music_netease", "随机国内 IP（randomCNIP）", type="boolean", env="TSBOT_NETEASE_RANDOM_CN_IP", default=False, backend_attr="netease_random_cn_ip", help="用于缓解海外服务器风控。"),
    SettingDefinition("backend.netease_unblock_enabled", "music_netease", "灰歌与 VIP 试听自动解灰", type="boolean", env="TSBOT_NETEASE_UNBLOCK_ENABLED", default=False, backend_attr="netease_unblock_enabled", help="无版权或仅 30 秒试听时自动匹配完整音源。"),
    SettingDefinition("backend.netease_unblock_sources", "music_netease", "解灰音源优先级", env="TSBOT_NETEASE_UNBLOCK_SOURCES", default="", backend_attr="netease_unblock_sources", help="逗号分隔，如 pyncmd,kuwo,kugou,qq；留空用默认。"),
    SettingDefinition("backend.qqmusic_enabled", "music_qqmusic", "启用 QQ 音乐", type="boolean", env="TSBOT_QQMUSIC_ENABLED", default=True, backend_attr="qqmusic_enabled"),
    SettingDefinition("backend.qqmusic_default_quality", "music_qqmusic", "默认请求音质", type="select", env="TSBOT_QQMUSIC_DEFAULT_QUALITY", default="320", options=QQMUSIC_QUALITIES, backend_attr="qqmusic_default_quality", help="仅影响新点播。"),
    SettingDefinition("backend.qqmusic_auto_renew_enabled", "music_qqmusic", "扫码凭据自动续期", type="boolean", env="TSBOT_QQMUSIC_AUTO_RENEW_ENABLED", default=True, backend_attr="qqmusic_auto_renew_enabled", help="仅对扫码登录生效，手动 Cookie 不自动续期。"),
    SettingDefinition("backend.kugou_enabled", "music_kugou", "启用酷狗音乐", type="boolean", env="TSBOT_KUGOU_ENABLED", default=True, backend_attr="kugou_enabled"),
    SettingDefinition("backend.kugou_default_quality", "music_kugou", "酷狗默认音质", type="select", env="TSBOT_KUGOU_DEFAULT_QUALITY", default="320", options=("128", "320", "flac", "high"), backend_attr="kugou_default_quality", help="flac/high 需 VIP 权限。"),
    SettingDefinition("backend.jellyfin_enabled", "music_jellyfin", "启用 Jellyfin 音乐库", type="boolean", env="TSBOT_JELLYFIN_ENABLED", default=False, backend_attr="jellyfin_enabled"),
    SettingDefinition("backend.jellyfin_url", "music_jellyfin", "服务器地址", env="TSBOT_JELLYFIN_URL", default="", backend_attr="jellyfin_url", help="如 http://192.168.1.10:8096，勿以 / 结尾。"),
    SettingDefinition("backend.jellyfin_auth_mode", "music_jellyfin", "认证方式", type="select", env="TSBOT_JELLYFIN_AUTH_MODE", default="apikey", options=("apikey", "userpass"), backend_attr="jellyfin_auth_mode"),
    SettingDefinition("backend.jellyfin_api_key", "music_jellyfin", "API Key", type="secret", env="TSBOT_JELLYFIN_API_KEY", sensitive=True, backend_attr="jellyfin_api_key"),
    SettingDefinition("backend.jellyfin_user_id", "music_jellyfin", "User ID", env="TSBOT_JELLYFIN_USER_ID", default="", backend_attr="jellyfin_user_id"),
    SettingDefinition("backend.jellyfin_username", "music_jellyfin", "用户名", env="TSBOT_JELLYFIN_USERNAME", default="", backend_attr="jellyfin_username"),
    SettingDefinition("backend.jellyfin_password", "music_jellyfin", "密码", type="password", env="TSBOT_JELLYFIN_PASSWORD", sensitive=True, backend_attr="jellyfin_password"),
    SettingDefinition("backend.jellyfin_quality", "music_jellyfin", "播放音质", type="select", env="TSBOT_JELLYFIN_QUALITY", default="direct", options=("direct", "320", "192", "128"), backend_attr="jellyfin_quality", help="direct 原文件直传，其余由服务端转码。"),
    SettingDefinition("backend.voice_grpc_addr", "backend", "Voice gRPC 地址", env="TSBOT_VOICE_GRPC_ADDR", default="127.0.0.1:50051", backend_attr="voice_grpc_addr", help="本机 127.0.0.1:50051，Docker 用 voice-service:50051。"),
    SettingDefinition("backend.log_level", "backend", "后端日志等级", type="select", env="TSBOT_LOG_LEVEL", default="INFO", options=("DEBUG", "INFO", "WARNING", "ERROR"), backend_attr="log_level"),
    SettingDefinition("backend.log_file", "backend", "后端日志文件", env="TSBOT_LOG_FILE", default="logs/backend.log", backend_attr="log_file"),
    SettingDefinition("backend.api_tokens", "access", "外部 API Token", type="secret", env="TSBOT_API_TOKENS", sensitive=True, backend_attr="api_tokens", help="多个用逗号分隔。"),
    SettingDefinition("backend.bilibili_enabled", "music", "启用 B 站音源", type="boolean", env="TSBOT_BILIBILI_ENABLED", default=True, backend_attr="bilibili_enabled"),
    SettingDefinition("backend.bilibili_max_duration_minutes", "music", "最大点播时长（分钟）", type="integer", env="TSBOT_BILIBILI_MAX_DURATION_MINUTES", default=180, minimum=0, maximum=10080, backend_attr="bilibili_max_duration_minutes", help="0 表示不限制。"),
    SettingDefinition("backend.bilibili_audio_cache_ttl_hours", "music", "缓存保留时间（小时）", type="integer", env="TSBOT_BILIBILI_AUDIO_CACHE_TTL_HOURS", default=72, minimum=0, maximum=8760, backend_attr="bilibili_audio_cache_ttl_hours"),
    SettingDefinition("backend.bilibili_audio_cache_max_mb", "music", "缓存空间上限（MiB）", type="integer", env="TSBOT_BILIBILI_AUDIO_CACHE_MAX_MB", default=2048, minimum=0, maximum=1048576, backend_attr="bilibili_audio_cache_max_mb"),
    SettingDefinition("backend.bilibili_audio_partial_ttl_minutes", "music", "未完成下载保留时间（分钟）", type="integer", env="TSBOT_BILIBILI_AUDIO_PARTIAL_TTL_MINUTES", default=60, minimum=0, maximum=10080, backend_attr="bilibili_audio_partial_ttl_minutes"),
    SettingDefinition("backend.ytdlp_enabled", "music_universal", "启用 yt-dlp（YouTube 等站点）", type="boolean", env="TSBOT_YTDLP_ENABLED", default=True, backend_attr="ytdlp_enabled"),
    SettingDefinition("backend.direct_url_enabled", "music_universal", "启用直链 / 网络电台", type="boolean", env="TSBOT_DIRECT_URL_ENABLED", default=True, backend_attr="direct_url_enabled"),
    SettingDefinition("backend.local_music_enabled", "music_universal", "启用本地音频库", type="boolean", env="TSBOT_LOCAL_MUSIC_ENABLED", default=True, backend_attr="local_music_enabled"),
    SettingDefinition("backend.local_music_dir", "music_universal", "本地音频目录", env="TSBOT_LOCAL_MUSIC_DIR", default="./music", backend_attr="local_music_dir", help="支持同名 .lrc 歌词文件。"),
    SettingDefinition("backend.direct_url_allow_private", "music_universal", "允许直链访问内网地址", type="boolean", env="TSBOT_DIRECT_URL_ALLOW_PRIVATE", default=False, backend_attr="direct_url_allow_private", help="仅播放局域网流媒体时开启。"),
    SettingDefinition("backend.ytdlp_max_duration_minutes", "music_universal", "yt-dlp 最大时长（分钟）", type="integer", env="TSBOT_YTDLP_MAX_DURATION_MINUTES", default=180, minimum=0, maximum=10080, backend_attr="ytdlp_max_duration_minutes"),
    SettingDefinition("backend.ytdlp_max_playlist_items", "music_universal", "yt-dlp 歌单导入上限", type="integer", env="TSBOT_YTDLP_MAX_PLAYLIST_ITEMS", default=50, minimum=1, maximum=200, backend_attr="ytdlp_max_playlist_items"),
    SettingDefinition("backend.ytdlp_audio_cache_ttl_hours", "music_universal", "yt-dlp 缓存保留（小时）", type="integer", env="TSBOT_YTDLP_AUDIO_CACHE_TTL_HOURS", default=72, minimum=0, maximum=8760, backend_attr="ytdlp_audio_cache_ttl_hours"),
    SettingDefinition("backend.ytdlp_audio_cache_max_mb", "music_universal", "yt-dlp 缓存上限（MiB）", type="integer", env="TSBOT_YTDLP_AUDIO_CACHE_MAX_MB", default=2048, minimum=0, maximum=1048576, backend_attr="ytdlp_audio_cache_max_mb"),
    SettingDefinition("backend.ytdlp_proxy", "music_universal", "yt-dlp 代理地址", env="TSBOT_YTDLP_PROXY", default="", backend_attr="ytdlp_proxy", help="如 http://127.0.0.1:7890，留空直连。"),
    SettingDefinition("backend.ytdlp_cookies_file", "music_universal", "yt-dlp Cookies 文件路径", env="TSBOT_YTDLP_COOKIES_FILE", default="", backend_attr="ytdlp_cookies_file", help="Netscape 格式路径；下方内容优先。"),
    SettingDefinition("backend.ytdlp_cookies", "music_universal", "yt-dlp Cookies 内容", type="secret", env="TSBOT_YTDLP_COOKIES", sensitive=True, backend_attr="ytdlp_cookies", help="Netscape 格式文本，用于缓解风控。"),
    SettingDefinition("backend.ytdlp_sponsorblock_enabled", "music_universal", "YouTube SponsorBlock 跳过片段", type="boolean", env="TSBOT_YTDLP_SPONSORBLOCK_ENABLED", default=False, backend_attr="ytdlp_sponsorblock_enabled", help="自动跳过广告与非音乐片段。"),
    SettingDefinition("backend.ytdlp_sponsorblock_categories", "music_universal", "SponsorBlock 移除类别", env="TSBOT_YTDLP_SPONSORBLOCK_CATEGORIES", default="sponsor,music_offtopic,selfpromo,interaction", backend_attr="ytdlp_sponsorblock_categories", help="逗号分隔，如 sponsor,intro,outro。"),
    SettingDefinition("backend.spotify_bridge_enabled", "music_universal", "启用 Spotify 链接桥接", type="boolean", env="TSBOT_SPOTIFY_BRIDGE_ENABLED", default=True, backend_attr="spotify_bridge_enabled", help="解析 Spotify 链接并转至可用音源播放。"),
    SettingDefinition("backend.spotify_bridge_target", "music_universal", "Spotify 桥接目标音源", type="select", env="TSBOT_SPOTIFY_BRIDGE_TARGET", default="auto", options=("auto", "ytdlp", "netease", "qqmusic", "kugou"), backend_attr="spotify_bridge_target"),
    SettingDefinition("backend.chat_command_prefix", "commands", "聊天指令前缀", env="TSBOT_CHAT_COMMAND_PREFIX", default="", backend_attr="chat_command_prefix", help="逗号分隔，如 !,.,/；留空为兼容模式。"),
    SettingDefinition("backend.chat_command_require_prefix", "commands", "必须带前缀触发指令", type="boolean", env="TSBOT_CHAT_COMMAND_REQUIRE_PREFIX", default=False, backend_attr="chat_command_require_prefix", help="避免普通聊天误触发指令。"),
    SettingDefinition("backend.chat_command_overrides", "commands", "聊天指令覆盖配置（JSON）", env="TSBOT_CHAT_COMMAND_OVERRIDES", default="{}", backend_attr="chat_command_overrides"),
    SettingDefinition("backend.bot_locale", "voice_behavior", "机器人回复语言", type="select", env="TSBOT_BOT_LOCALE", default="zh-CN", options=("zh-CN", "zh-TW", "en-US", "ja-JP", "ko-KR", "de-DE", "ru-RU"), backend_attr="bot_locale"),
    SettingDefinition("backend.audio_fx_admin_only", "audio", "仅管理员可调整音效", type="boolean", env="TSBOT_AUDIO_FX_ADMIN_ONLY", default=False, backend_attr="audio_fx_admin_only", help="开启后普通访客不显示音效入口。"),
    SettingDefinition("voice.ducking_enabled", "voice_behavior", "人声闪避", type="boolean", env="TSBOT_VOICE_DUCKING_ENABLED", default=False, restart="voice", help="频道有人说话时自动压低背景音乐。"),
    SettingDefinition("voice.ducking_volume_percent", "voice_behavior", "闪避目标音量（%）", type="integer", env="TSBOT_VOICE_DUCKING_VOLUME_PERCENT", default=30, minimum=0, maximum=100, restart="voice", strict_integer=True, help="范围 0–100，默认 30%。"),
    SettingDefinition("voice.ducking_attack_ms", "voice_behavior", "闪避下降时间（ms）", type="integer", env="TSBOT_VOICE_DUCKING_ATTACK_MS", default=50, minimum=0, maximum=5000, restart="voice", strict_integer=True),
    SettingDefinition("voice.ducking_hold_ms", "voice_behavior", "闪避保持时间（ms）", type="integer", env="TSBOT_VOICE_DUCKING_HOLD_MS", default=700, minimum=0, maximum=10000, restart="voice", strict_integer=True),
    SettingDefinition("voice.ducking_release_ms", "voice_behavior", "闪避恢复时间（ms）", type="integer", env="TSBOT_VOICE_DUCKING_RELEASE_MS", default=500, minimum=0, maximum=5000, restart="voice", strict_integer=True),
    SettingDefinition("voice.auto_pause_empty_channel", "voice_behavior", "频道无人时自动暂停", type="boolean", env="TSBOT_VOICE_AUTO_PAUSE_EMPTY_CHANNEL", default=False, restart="voice", help="有成员回到频道后自动恢复。"),
    SettingDefinition("voice.loudnorm_enabled", "voice_behavior", "自动响度均衡", type="boolean", env="TSBOT_VOICE_LOUDNORM_ENABLED", default=False, restart="voice", help="平衡不同歌曲的音量差异。"),
    SettingDefinition("backend.chat_announce_enabled", "voice_behavior", "频道自动文字播报", type="boolean", env="TSBOT_CHAT_ANNOUNCE_ENABLED", default=True, backend_attr="chat_announce_enabled", help="关闭后静默播歌，仍回复手动指令。"),
    SettingDefinition("backend.remove_played_from_queue", "queue_behavior", "播放完成后自动移出队列", type="boolean", env="TSBOT_REMOVE_PLAYED_FROM_QUEUE", default=False, backend_attr="remove_played_from_queue", help="循环模式下自动保留；仍记录在最近播放。"),
    SettingDefinition("backend.saved_queues_enabled", "queue_behavior", "保存 / 加载队列清单", type="boolean", env="TSBOT_SAVED_QUEUES_ENABLED", default=False, backend_attr="saved_queues_enabled", help="支持网页与 !save / !load / !queues。"),
    SettingDefinition("backend.auto_resume_queue_on_startup", "queue_behavior", "重启后自动恢复队列播放", type="boolean", env="TSBOT_AUTO_RESUME_QUEUE_ON_STARTUP", default=False, backend_attr="auto_resume_queue_on_startup"),
    SettingDefinition("backend.radio_enabled", "radio", "启用永不断歌电台", type="boolean", env="TSBOT_RADIO_ENABLED", default=False, backend_attr="radio_enabled", help="队列放空时自动接管续播。"),
    SettingDefinition("backend.radio_mode", "radio", "电台续播来源", type="select", env="TSBOT_RADIO_MODE", default="similar_song", options=("similar_song", "personal_fm", "playlist"), backend_attr="radio_mode"),
    SettingDefinition("backend.radio_fallback_playlist", "radio", "兜底歌单 ID 或链接", env="TSBOT_RADIO_FALLBACK_PLAYLIST", default="", backend_attr="radio_fallback_playlist", help="填写网易云歌单 ID 或完整链接。"),
    SettingDefinition("backend.radio_avoid_repeat_count", "radio", "近期去重窗口（首）", type="integer", env="TSBOT_RADIO_AVOID_REPEAT_COUNT", default=30, minimum=0, maximum=200, backend_attr="radio_avoid_repeat_count", strict_integer=True, help="0 表示不去重，默认 30。"),
    SettingDefinition("backend.upload_media_enabled", "queue_behavior", "网页拖拽上传临时播歌", type="boolean", env="TSBOT_UPLOAD_MEDIA_ENABLED", default=False, backend_attr="upload_media_enabled", help="支持音视频，播完自动清理临时文件。"),
    SettingDefinition("backend.upload_media_max_mb", "queue_behavior", "单次上传大小上限（MiB）", type="integer", env="TSBOT_UPLOAD_MEDIA_MAX_MB", default=200, minimum=5, maximum=2048, backend_attr="upload_media_max_mb", strict_integer=True, help="范围 5–2048 MiB。"),
    SettingDefinition("backend.playback_recovery_enabled", "recovery", "自动恢复播放", type="boolean", env="TSBOT_PLAYBACK_RECOVERY_ENABLED", default=True, backend_attr="playback_recovery_enabled", help="音源临时故障时自动重试。"),
    SettingDefinition("backend.playback_retry_count", "recovery", "重试次数", type="integer", env="TSBOT_PLAYBACK_RETRY_COUNT", default=3, minimum=0, maximum=10, backend_attr="playback_retry_count", strict_integer=True, help="不含首次请求；0 则直接执行耗尽动作。"),
    SettingDefinition("backend.playback_retry_initial_delay_seconds", "recovery", "首次重试间隔（秒）", type="integer", env="TSBOT_PLAYBACK_RETRY_INITIAL_DELAY_SECONDS", default=15, minimum=5, maximum=300, backend_attr="playback_retry_initial_delay_seconds", strict_integer=True),
    SettingDefinition("backend.playback_retry_max_delay_seconds", "recovery", "最大重试间隔（秒）", type="integer", env="TSBOT_PLAYBACK_RETRY_MAX_DELAY_SECONDS", default=60, minimum=5, maximum=3600, backend_attr="playback_retry_max_delay_seconds", strict_integer=True, help="不能小于首次重试间隔。"),
    SettingDefinition("backend.playback_exhausted_action", "recovery", "重试耗尽后的动作", type="select", env="TSBOT_PLAYBACK_EXHAUSTED_ACTION", default="SKIP", options=("SKIP", "WAIT"), backend_attr="playback_exhausted_action", help="SKIP 暂时跳过；WAIT 冷却后继续重试。"),
    SettingDefinition("backend.playback_cooldown_seconds", "recovery", "冷却时间（秒）", type="integer", env="TSBOT_PLAYBACK_COOLDOWN_SECONDS", default=300, minimum=30, maximum=3600, backend_attr="playback_cooldown_seconds", strict_integer=True),
    SettingDefinition("backend.playback_failed_tracks_before_cooldown", "recovery", "连续失败曲目数上限", type="integer", env="TSBOT_PLAYBACK_FAILED_TRACKS_BEFORE_COOLDOWN", default=3, minimum=1, maximum=100, backend_attr="playback_failed_tracks_before_cooldown", strict_integer=True, help="达到上限后进入冷却。"),
    SettingDefinition("voice.ts3_host", "teamspeak", "TeamSpeak 服务器", env="TSBOT_TS3_HOST", default="127.0.0.1", restart="voice", help="域名或 IP，不含 http://。"),
    SettingDefinition("voice.ts3_port", "teamspeak", "TeamSpeak 端口", type="integer", env="TSBOT_TS3_PORT", default=9987, minimum=1, maximum=65535, restart="voice", help="UDP 语音端口，默认 9987。"),
    SettingDefinition("voice.ts3_nickname", "teamspeak", "机器人昵称", env="TSBOT_TS3_NICKNAME", default="tsbot", restart="voice"),
    SettingDefinition("voice.ts3_server_password", "teamspeak", "服务器密码", type="password", env="TSBOT_TS3_SERVER_PASSWORD", sensitive=True, restart="voice"),
    SettingDefinition("voice.ts3_channel_id", "teamspeak", "频道 ID", env="TSBOT_TS3_CHANNEL_ID", restart="voice", help="与频道路径二选一，留空进默认频道。"),
    SettingDefinition("voice.ts3_channel_path", "teamspeak", "频道路径", env="TSBOT_TS3_CHANNEL_PATH", restart="voice"),
    SettingDefinition("voice.ts3_channel_password", "teamspeak", "频道密码", type="password", env="TSBOT_TS3_CHANNEL_PASSWORD", sensitive=True, restart="voice"),
    SettingDefinition("voice.ts3_identity_file", "teamspeak", "Identity 文件", env="TSBOT_TS3_IDENTITY_FILE", default="./logs/identity.json", restart="voice"),
    SettingDefinition("voice.ts3_identity", "teamspeak", "Identity 内容", type="secret", env="TSBOT_TS3_IDENTITY", sensitive=True, restart="voice", help="留空则使用上方身份文件。"),
    SettingDefinition("voice.ts3_avatar_enabled", "teamspeak", "启用机器人头像上传", type="boolean", env="TSBOT_TS3_AVATAR_ENABLED", default=True, restart="voice", backend_attr="ts3_avatar_enabled"),
    SettingDefinition("voice.ts3_dynamic_cover_avatar", "teamspeak", "切歌同步专辑封面为头像", type="boolean", env="TSBOT_TS3_DYNAMIC_COVER_AVATAR", default=False, restart="voice", backend_attr="ts3_dynamic_cover_avatar", help="停播后恢复静态头像。"),
    SettingDefinition("backend.ts_description_sync_enabled", "teamspeak", "自动同步播放信息到简介", type="boolean", env="TSBOT_TS_DESCRIPTION_SYNC_ENABLED", default=True, backend_attr="ts_description_sync_enabled"),
    SettingDefinition("voice.allow_direct_description", "teamspeak", "允许直接更新客户端简介", type="boolean", env="TSBOT_TS3_ALLOW_DIRECT_CLIENTUPDATE_DESCRIPTION", default=False, restart="voice"),
    SettingDefinition("voice.description_title", "teamspeak", "客户端简介标题", type="multiline", env="TSBOT_TS3_CLIENT_DESCRIPTION_TITLE", default="Yumi TSBot", restart="voice", backend_attr="voice_description_title"),
    SettingDefinition("voice.description_intro", "teamspeak", "客户端简介正文", type="multiline", env="TSBOT_TS3_CLIENT_DESCRIPTION_INTRO", default="TeamSpeak 音乐机器人\\n支持网易云 / QQ 音乐 / B站", restart="voice", backend_attr="voice_description_intro"),
    SettingDefinition("voice.serverquery_user", "serverquery", "ServerQuery 用户名", env="TSBOT_TS3_SERVERQUERY_USER", restart="voice"),
    SettingDefinition("voice.serverquery_password", "serverquery", "ServerQuery 密码", type="password", env="TSBOT_TS3_SERVERQUERY_PASSWORD", sensitive=True, restart="voice"),
    SettingDefinition("voice.serverquery_host", "serverquery", "ServerQuery 主机", env="TSBOT_TS3_SERVERQUERY_HOST", restart="voice"),
    SettingDefinition("voice.serverquery_port", "serverquery", "ServerQuery 端口", type="integer", env="TSBOT_TS3_SERVERQUERY_PORT", default=10011, minimum=1, maximum=65535, restart="voice", help="TCP 端口，默认 10011。"),
    SettingDefinition("voice.serverquery_sid", "serverquery", "虚拟服务器 SID", env="TSBOT_TS3_SERVERQUERY_SID", restart="voice"),
    SettingDefinition("voice.serverquery_use_port", "serverquery", "语音端口映射", type="integer", env="TSBOT_TS3_SERVERQUERY_USE_PORT", default=9987, minimum=1, maximum=65535, restart="voice"),
    SettingDefinition("voice.log_level", "backend", "Voice 日志等级", type="select", env="TSBOT_VOICE_LOG_LEVEL", default="INFO", options=("DEBUG", "INFO", "WARNING", "ERROR"), restart="voice"),
    SettingDefinition("voice.pcm_buffer_seconds", "backend", "PCM 预缓冲上限（秒）", type="integer", env="TSBOT_VOICE_PCM_BUFFER_SECONDS", default=5, minimum=1, maximum=30, restart="voice", strict_integer=True, help="范围 1–30 秒，不限制歌曲时长。"),
    SettingDefinition("voice.state_file", "backend", "播放状态文件", env="TSBOT_VOICE_STATE_FILE", default="./logs/voice_state.json", restart="voice"),
    SettingDefinition("voice.driver", "discord", "语音驱动类型", type="select", env="TSBOT_VOICE_DRIVER", default="teamspeak", options=("teamspeak", "discord"), restart="voice"),
    SettingDefinition("voice.discord_token", "discord", "Discord Bot Token", type="secret", env="TSBOT_DISCORD_TOKEN", sensitive=True, restart="voice", help="需在开发者后台开启 Message Content Intent。"),
    SettingDefinition("voice.discord_guild_id", "discord", "服务器 (Guild) ID", env="TSBOT_DISCORD_GUILD_ID", restart="voice", help="可选，限制仅在指定服务器生效。"),
    SettingDefinition("voice.discord_voice_channel_id", "discord", "默认语音频道 ID", env="TSBOT_DISCORD_VOICE_CHANNEL_ID", restart="voice", help="启动自动加入；也可发 !join 召唤。"),
    SettingDefinition("voice.discord_text_channel_id", "discord", "默认文字频道 ID", env="TSBOT_DISCORD_TEXT_CHANNEL_ID", restart="voice", help="留空则回复触发指令的频道。"),
    SettingDefinition("voice.discord_command_prefix", "discord", "Discord 指令前缀", env="TSBOT_DISCORD_COMMAND_PREFIX", default="!", restart="voice", help="多前缀用逗号分隔，默认 !。"),
    SettingDefinition("voice.discord_slash_commands_enabled", "discord", "启用斜杠指令（/play 等）", type="boolean", env="TSBOT_DISCORD_SLASH_COMMANDS_ENABLED", default=True, restart="voice"),
    SettingDefinition("voice.discord_embed_player_enabled", "discord", "启用交互式 Embed 播控卡片", type="boolean", env="TSBOT_DISCORD_EMBED_PLAYER_ENABLED", default=True, restart="voice", help="在文字频道原地更新带封面与播控按钮的卡片。"),
    SettingDefinition("voice.discord_auto_leave_seconds", "discord", "空频道自动退出（秒）", type="integer", env="TSBOT_DISCORD_AUTO_LEAVE_SECONDS", default=0, minimum=0, maximum=86400, restart="voice", strict_integer=True, help="0 表示保持常驻不自动退出。"),
    SettingDefinition("voice.discord_auto_join_enabled", "discord", "点歌自动加入发起者频道", type="boolean", env="TSBOT_DISCORD_AUTO_JOIN_ENABLED", default=True, restart="voice"),
    SettingDefinition("voice.discord_voice_status_enabled", "discord", "同步当前曲目到频道状态栏", type="boolean", env="TSBOT_DISCORD_VOICE_STATUS_ENABLED", default=True, restart="voice"),
    SettingDefinition("backend.levels_enabled", "levels", "启用 TS6 在线等级系统", type="boolean", env="TSBOT_LEVELS_ENABLED", default=False, backend_attr="levels_enabled", help="按在线时长自动授予服务器组。"),
    SettingDefinition("backend.levels_webquery_url", "levels", "WebQuery 地址", type="url", env="TSBOT_LEVELS_WEBQUERY_URL", default="http://127.0.0.1:10080", backend_attr="levels_webquery_url"),
    SettingDefinition("backend.levels_api_key", "levels", "WebQuery API Key", type="secret", env="TSBOT_LEVELS_API_KEY", sensitive=True, backend_attr="levels_api_key"),
    SettingDefinition("backend.levels_server_id", "levels", "虚拟服务器 ID", type="integer", env="TSBOT_LEVELS_SERVER_ID", default=1, minimum=1, maximum=65535, backend_attr="levels_server_id", strict_integer=True),
    SettingDefinition("backend.levels_poll_seconds", "levels", "轮询间隔（秒）", type="integer", env="TSBOT_LEVELS_POLL_SECONDS", default=60, minimum=5, maximum=3600, backend_attr="levels_poll_seconds", strict_integer=True, help="范围 5–3600 秒，默认 60。"),
    SettingDefinition("backend.levels_db", "levels", "等级数据库路径", type="string", env="TSBOT_LEVELS_DB", default="./data/levels.db", backend_attr="levels_db"),
    SettingDefinition("backend.levels_thresholds", "levels", "等级阈值映射（JSON）", type="multiline", env="TSBOT_LEVELS_THRESHOLDS", default="{}", backend_attr="levels_thresholds", help="小时数到服务器组 ID，如 {\"1\": 20, \"10\": 21}。"),
    SettingDefinition("backend.levels_protected_groups", "levels", "受保护服务器组 ID", env="TSBOT_LEVELS_PROTECTED_GROUPS", default="6", backend_attr="levels_protected_groups", help="逗号分隔，避免误改管理员组。"),
    SettingDefinition("backend.levels_excluded_uids", "levels", "排除的用户 UID", env="TSBOT_LEVELS_EXCLUDED_UIDS", default="", backend_attr="levels_excluded_uids", help="逗号分隔，不参与时长统计。"),
    SettingDefinition("backend.levels_afk_channels", "levels", "挂机不计分频道 ID", env="TSBOT_LEVELS_AFK_CHANNELS", default="", backend_attr="levels_afk_channels", help="逗号分隔。"),
)


DEFINITION_BY_KEY = {definition.key: definition for definition in DEFINITIONS}
PENDING_EFFECTS_KEY = "__runtime.pending_effects"


def _env_value(definition: SettingDefinition) -> Any:
    if definition.key == "backend.api_tokens":
        tokens = settings.get_api_tokens()
        return ",".join(tokens)
    if definition.key == "voice.log_level":
        return os.getenv("TSBOT_VOICE_LOG_LEVEL") or os.getenv("TSBOT_LOG_LEVEL") or definition.default
    raw = os.getenv(definition.env) if definition.env else None
    if raw is None and definition.backend_attr:
        raw = getattr(settings, definition.backend_attr, None)
    if raw is None or raw == "":
        return definition.default
    if definition.type == "integer":
        if definition.strict_integer:
            try:
                return validate_value(definition, raw)
            except (TypeError, ValueError):
                return definition.default
        try:
            return int(raw)
        except (TypeError, ValueError):
            return definition.default
    if definition.type == "boolean":
        return str(raw).strip().lower() in {"1", "true", "yes", "on"}
    if definition.type == "select":
        try:
            return validate_value(definition, raw)
        except ValueError:
            return definition.default
    return str(raw)


def _serialize(definition: SettingDefinition, value: Any) -> str:
    serialized = json.dumps(value, ensure_ascii=False)
    return encrypt_text(serialized) if definition.sensitive else serialized


def _deserialize(definition: SettingDefinition, value: str) -> Any:
    raw = decrypt_text(value) if definition.sensitive else value
    return json.loads(raw)


def initialize_runtime_settings(session: Session) -> None:
    changed = False
    for definition in DEFINITIONS:
        if session.get(AppSetting, definition.key) is not None:
            continue
        value = _env_value(definition)
        if definition.sensitive and not value:
            continue
        session.add(AppSetting(key=definition.key, value=_serialize(definition, value)))
        changed = True
    pending = session.get(AppSetting, PENDING_EFFECTS_KEY)
    if pending is not None:
        session.delete(pending)
        changed = True
    _validate_recovery_settings(session, {})
    if changed:
        session.commit()
    apply_backend_settings(session)
    write_voice_config(session)


def get_value(session: Session, definition: SettingDefinition) -> Any:
    row = session.get(AppSetting, definition.key)
    if row is None:
        return _env_value(definition)
    try:
        return _deserialize(definition, row.value)
    except Exception as exc:
        raise RuntimeError(f"无法读取配置 {definition.key}") from exc


def validate_value(definition: SettingDefinition, value: Any) -> Any:
    if definition.type == "integer":
        if definition.strict_integer and not (
            isinstance(value, int)
            or (isinstance(value, str) and re.fullmatch(r"[0-9]+", value.strip()))
        ):
            raise ValueError("必须是整数")
        if isinstance(value, bool):
            raise ValueError("必须是整数")
        value = int(value)
        if definition.minimum is not None and value < definition.minimum:
            raise ValueError(f"不能小于 {definition.minimum}")
        if definition.maximum is not None and value > definition.maximum:
            raise ValueError(f"不能大于 {definition.maximum}")
    elif definition.type == "boolean":
        if not isinstance(value, bool):
            raise ValueError("必须是布尔值")
    else:
        value = str(value).strip()
        if definition.key == "web.app_name" and not value:
            raise ValueError("界面名称不能为空")
        if definition.type == "url" and not re.match(r"^https?://", value, re.IGNORECASE):
            raise ValueError("必须是 http:// 或 https:// 地址")
        if definition.key == "backend.jellyfin_url" and value and not re.match(r"^https?://", value, re.IGNORECASE):
            raise ValueError("必须是 http:// 或 https:// 地址")
        if definition.key == "backend.chat_command_overrides":
            from .chat_commands import validate_command_overrides
            if not value:
                value = "{}"
            else:
                try:
                    parsed = json.loads(value)
                except (TypeError, ValueError, json.JSONDecodeError) as exc:
                    raise ValueError("必须是合法的 JSON 对象") from exc
                validated = validate_command_overrides(parsed)
                value = json.dumps(validated, ensure_ascii=False)
        if definition.key == "backend.levels_thresholds":
            if not value:
                value = "{}"
            else:
                try:
                    parsed = json.loads(value)
                except (TypeError, ValueError, json.JSONDecodeError) as exc:
                    raise ValueError("等级阈值必须是合法的 JSON 对象") from exc
                if not isinstance(parsed, dict):
                    raise ValueError("等级阈值必须是 JSON 对象，例如 {\"1\": 20}")
                for raw_h, raw_g in parsed.items():
                    try:
                        h = float(raw_h)
                    except (TypeError, ValueError) as exc:
                        raise ValueError(f"小时数必须是数字: {raw_h}") from exc
                    if not math.isfinite(h) or not (h > 0) or isinstance(raw_g, bool) or not isinstance(raw_g, int) or raw_g <= 0:
                        raise ValueError("小时数须大于 0，服务器组 ID 须为正整数")
        if definition.key in {"backend.levels_protected_groups", "backend.levels_afk_channels"} and value:
            for part in value.split(","):
                token = part.strip()
                if token and not re.fullmatch(r"[0-9]+", token):
                    raise ValueError(f"必须为逗号分隔的整数 ID: {token}")
        if definition.options:
            selected = next((option for option in definition.options if option.lower() == value.lower()), None)
            if selected is None:
                raise ValueError("不支持的选项")
            value = selected
    return value


def _validate_recovery_settings(session: Session, values: dict[str, Any]) -> None:
    def prospective(key: str) -> Any:
        definition = DEFINITION_BY_KEY[key]
        if key in values:
            return _env_value(definition) if values[key] is None else values[key]
        return get_value(session, definition)

    initial = prospective("backend.playback_retry_initial_delay_seconds")
    maximum = prospective("backend.playback_retry_max_delay_seconds")
    if initial > maximum:
        raise HTTPException(status_code=422, detail={"fields": {
            "backend.playback_retry_max_delay_seconds": "不能小于首次重试间隔",
        }})


def _pending_effects(session: Session) -> set[str]:
    row = session.get(AppSetting, PENDING_EFFECTS_KEY)
    if row is None:
        return set()
    try:
        values = json.loads(row.value)
    except (TypeError, ValueError, json.JSONDecodeError):
        return set()
    if not isinstance(values, list):
        return set()
    return {str(value) for value in values if str(value) in {"none", "voice", "backend"}}


def _store_pending_effects(session: Session, effects: set[str]) -> None:
    row = session.get(AppSetting, PENDING_EFFECTS_KEY)
    if not effects:
        if row is not None:
            session.delete(row)
        return
    value = json.dumps(sorted(effects), ensure_ascii=False)
    if row is None:
        session.add(AppSetting(key=PENDING_EFFECTS_KEY, value=value))
    else:
        row.value = value


def update_settings(session: Session, values: dict[str, Any], *, apply: bool = True) -> set[str]:
    effects: set[str] = set()
    errors: dict[str, str] = {}
    normalized: dict[str, Any] = {}
    for key, value in values.items():
        definition = DEFINITION_BY_KEY.get(key)
        if definition is None:
            errors[key] = "未知配置项"
            continue
        if definition.sensitive and value == "":
            continue
        if value is None:
            normalized[key] = None
            continue
        try:
            normalized[key] = validate_value(definition, value)
        except (TypeError, ValueError) as exc:
            errors[key] = str(exc)
    if errors:
        raise HTTPException(status_code=422, detail={"fields": errors})

    _validate_recovery_settings(session, normalized)

    for key, value in normalized.items():
        definition = DEFINITION_BY_KEY[key]
        row = session.get(AppSetting, key)
        if value is None:
            if definition.sensitive:
                if row is None:
                    session.add(AppSetting(key=key, value=_serialize(definition, "")))
                elif get_value(session, definition) != "":
                    row.value = _serialize(definition, "")
                else:
                    continue
            elif row is not None:
                session.delete(row)
            else:
                continue
        elif row is None:
            session.add(AppSetting(key=key, value=_serialize(definition, value)))
        else:
            if get_value(session, definition) == value:
                continue
            row.value = _serialize(definition, value)
        effects.add(definition.restart)
    if apply:
        effects.update(_pending_effects(session))
        _store_pending_effects(session, set())
    else:
        _store_pending_effects(session, _pending_effects(session) | effects)
    session.commit()
    if not apply:
        return effects

    apply_backend_settings(session)
    if "voice" in effects:
        write_voice_config(session, force_restart=True)
    return effects


def apply_backend_settings(session: Session) -> None:
    for definition in DEFINITIONS:
        if definition.backend_attr:
            setattr(settings, definition.backend_attr, get_value(session, definition))
    settings.api_token = ""
    reconfigure_logger(str(settings.log_level or "INFO"), str(settings.log_file or ""))


def _voice_env(session: Session) -> dict[str, str]:
    result: dict[str, str] = {}
    for definition in DEFINITIONS:
        if not definition.key.startswith("voice.") or not definition.env:
            continue
        value = get_value(session, definition)
        if isinstance(value, bool):
            result[definition.env] = "1" if value else "0"
        else:
            result[definition.env] = "" if value is None else str(value)
    # The voice logger historically reads TSBOT_LOG_LEVEL.
    result["TSBOT_LOG_LEVEL"] = result.pop("TSBOT_VOICE_LOG_LEVEL", "INFO")
    avatar = ASSET_BY_KEY["teamspeak-avatar"]
    avatar_enabled = bool(get_value(session, DEFINITION_BY_KEY["voice.ts3_avatar_enabled"]))
    result["TSBOT_TS3_AVATAR_FILE"] = voice_avatar_config_path() if (avatar_enabled and asset_path(avatar).is_file()) else ""
    result["TSBOT_TS3_AVATAR_DIR"] = ""
    return result


def write_voice_config(session: Session, *, force_restart: bool = False) -> str:
    path = Path(settings.voice_config_file)
    if not path.is_absolute():
        path = Path(__file__).resolve().parent.parent / path
    path.parent.mkdir(parents=True, exist_ok=True)
    values = _voice_env(session)
    try:
        previous = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        previous = {}
    revision = str(previous.get("TSBOT_VOICE_CONFIG_REVISION") or "")
    if force_restart:
        revision = str(time.time_ns())
    if revision:
        values["TSBOT_VOICE_CONFIG_REVISION"] = revision
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(values, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(temporary, 0o600)
    temporary.replace(path)
    return revision


def voice_config_revision() -> str:
    path = Path(settings.voice_config_file)
    if not path.is_absolute():
        path = Path(__file__).resolve().parent.parent / path
    try:
        values = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return ""
    return str(values.get("TSBOT_VOICE_CONFIG_REVISION") or "")


def settings_payload(session: Session) -> dict[str, Any]:
    fields: list[dict[str, Any]] = []
    for definition in DEFINITIONS:
        value = get_value(session, definition)
        fields.append({
            "key": definition.key,
            "group": definition.group,
            "label": definition.label,
            "type": definition.type,
            "value": None if definition.sensitive else value,
            "configured": bool(value) if definition.sensitive else True,
            "sensitive": definition.sensitive,
            "restart": definition.restart,
            "minimum": definition.minimum,
            "maximum": definition.maximum,
            "options": list(definition.options),
            "help": definition.help,
        })
    return {
        "fields": fields,
        "assets": assets_payload(),
        "apply_pending": bool(_pending_effects(session)),
        "bootstrap": {
            "backend_host": settings.host,
            "backend_port": settings.port,
            "database": os.getenv("DATABASE_URL") or os.getenv("TSBOT_DATABASE_URL") or "sqlite:///./tsbot.db",
            "cookie_key_configured": not is_placeholder_cookie_key(settings.cookie_key),
            "cookie_key_source": get_cookie_key_source(),
            "cookie_key_file": get_cookie_key_file(),
            "voice_config_file": settings.voice_config_file,
            "initial_password_file": settings.initial_password_file,
            "web_host": os.getenv("TSBOT_WEB_HOST", "127.0.0.1"),
            "web_port": os.getenv("TSBOT_WEB_PORT", "8080"),
            "web_api_proxy_target": os.getenv("TSBOT_WEB_API_PROXY_TARGET", "自动推导"),
            "web_allowed_hosts": os.getenv("TSBOT_WEB_ALLOWED_HOSTS", "未限制"),
        },
    }

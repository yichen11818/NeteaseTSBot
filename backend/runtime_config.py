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
    SettingDefinition("backend.netease_enabled", "music_netease", "启用网易云音乐音源", type="boolean", env="TSBOT_NETEASE_ENABLED", default=True, backend_attr="netease_enabled", help="关闭后搜索页隐藏网易云标签页，且拦截网易云点歌、歌单导入与相关聊天指令。"),
    SettingDefinition("backend.netease_api_base", "music_netease", "网易云 API 地址", type="url", env="TSBOT_NETEASE_API_BASE", default="http://127.0.0.1:3000/", backend_attr="netease_api_base"),
    SettingDefinition("backend.netease_default_quality", "music_netease", "默认请求音质", type="select", env="TSBOT_NETEASE_DEFAULT_QUALITY", default="auto", options=NETEASE_QUALITIES, backend_attr="netease_default_quality", help="auto 为自动最高，不是跟随服务器。支持标准至超清母带 / 臻音全景声（vivid）；账号权限与平台风控可能限制实际播放音质，自动最高保留标准音质回退。只影响新点播。"),
    SettingDefinition("backend.netease_random_cn_ip", "music_netease", "海外防风控：随机国内 IP（randomCNIP）", type="boolean", env="TSBOT_NETEASE_RANDOM_CN_IP", default=False, backend_attr="netease_random_cn_ip", help="开启后向网易云 API 请求附加 randomCNIP=true（需 MFC-Creations/NeteaseCloudMusicApi），可显著降低海外服务器触发 -460/-462 风控的概率。"),
    SettingDefinition("backend.netease_unblock_enabled", "music_netease", "灰歌与 30 秒 VIP 试听自动解灰", type="boolean", env="TSBOT_NETEASE_UNBLOCK_ENABLED", default=False, backend_attr="netease_unblock_enabled", help="开启后，遇到无版权灰歌或仅返回 30 秒 VIP 试听片段时，自动调用网易云 API 的 /song/url/match 匹配完整播放链接（需 MFC-Creations/NeteaseCloudMusicApi）。"),
    SettingDefinition("backend.netease_unblock_sources", "music_netease", "解灰音源优先级（可选）", env="TSBOT_NETEASE_UNBLOCK_SOURCES", default="", backend_attr="netease_unblock_sources", help="逗号分隔的第三方匹配音源，例如 pyncmd,kuwo,kugou,qq,migu；留空则使用网易云 API 服务端默认顺序。"),
    SettingDefinition("backend.qqmusic_enabled", "music_qqmusic", "启用 QQ 音乐音源", type="boolean", env="TSBOT_QQMUSIC_ENABLED", default=True, backend_attr="qqmusic_enabled", help="关闭后搜索页隐藏 QQ 音乐标签页，并禁用 QQ 音乐点播与歌单导入。"),
    SettingDefinition("backend.qqmusic_default_quality", "music_qqmusic", "默认请求音质", type="select", env="TSBOT_QQMUSIC_DEFAULT_QUALITY", default="320", options=QQMUSIC_QUALITIES, backend_attr="qqmusic_default_quality", help="当前适配器支持 M4A、MP3 128 和 MP3 320。请求音质不保证实际格式或完整歌曲，会员权限、资源与试听限制仍适用。只影响新点播。"),
    SettingDefinition("backend.qqmusic_auto_renew_enabled", "music_qqmusic", "QQ 音乐自动续期", type="boolean", env="TSBOT_QQMUSIC_AUTO_RENEW_ENABLED", default=True, backend_attr="qqmusic_auto_renew_enabled", help="扫码登录获得续期凭据后，每 24 小时或在到期前自动续期；手动粘贴 Cookie 模式不会自动续期。"),
    SettingDefinition("backend.kugou_enabled", "music_kugou", "启用酷狗音乐音源", type="boolean", env="TSBOT_KUGOU_ENABLED", default=True, backend_attr="kugou_enabled", help="内建酷狗直连适配器，无需外置 API 容器；支持搜索、播放、KRC 歌词解码与扫码登录。"),
    SettingDefinition("backend.kugou_default_quality", "music_kugou", "酷狗默认请求音质", type="select", env="TSBOT_KUGOU_DEFAULT_QUALITY", default="320", options=("128", "320", "flac", "high"), backend_attr="kugou_default_quality", help="128/320 为 MP3，flac/high 为无损（需酷狗 VIP 权限）。"),
    SettingDefinition("backend.jellyfin_enabled", "music_jellyfin", "启用 Jellyfin 音乐库", type="boolean", env="TSBOT_JELLYFIN_ENABLED", default=False, backend_attr="jellyfin_enabled", help="连接自建 Jellyfin 服务器作为音源，支持搜索、专辑/歌单、同步歌词、电台 Instant Mix 与播放进度回传。"),
    SettingDefinition("backend.jellyfin_url", "music_jellyfin", "Jellyfin 服务器地址", env="TSBOT_JELLYFIN_URL", default="", backend_attr="jellyfin_url", help="例如 http://192.168.1.10:8096 或 https://jellyfin.example.com（不要以 / 结尾）。"),
    SettingDefinition("backend.jellyfin_auth_mode", "music_jellyfin", "Jellyfin 认证方式", type="select", env="TSBOT_JELLYFIN_AUTH_MODE", default="apikey", options=("apikey", "userpass"), backend_attr="jellyfin_auth_mode", help="apikey：使用 API Key + User ID；userpass：使用用户名和密码自动登录换取 Token。"),
    SettingDefinition("backend.jellyfin_api_key", "music_jellyfin", "Jellyfin API Key", type="secret", env="TSBOT_JELLYFIN_API_KEY", sensitive=True, backend_attr="jellyfin_api_key", help="在 Jellyfin 控制台「API 密钥」创建后填入（apikey 模式必填）。"),
    SettingDefinition("backend.jellyfin_user_id", "music_jellyfin", "Jellyfin User ID", env="TSBOT_JELLYFIN_USER_ID", default="", backend_attr="jellyfin_user_id", help="在 Jellyfin 用户页面 URL 的 userId= 参数中获取（apikey 模式必填）。"),
    SettingDefinition("backend.jellyfin_username", "music_jellyfin", "Jellyfin 用户名", env="TSBOT_JELLYFIN_USERNAME", default="", backend_attr="jellyfin_username", help="userpass 模式使用的 Jellyfin 用户名。"),
    SettingDefinition("backend.jellyfin_password", "music_jellyfin", "Jellyfin 密码", type="password", env="TSBOT_JELLYFIN_PASSWORD", sensitive=True, backend_attr="jellyfin_password", help="userpass 模式使用的 Jellyfin 密码。"),
    SettingDefinition("backend.jellyfin_quality", "music_jellyfin", "Jellyfin 播放音质", type="select", env="TSBOT_JELLYFIN_QUALITY", default="direct", options=("direct", "320", "192", "128"), backend_attr="jellyfin_quality", help="direct 为原始文件直传（推荐）；320/192/128 由 Jellyfin 服务端转码，适合公网低带宽。"),
    SettingDefinition("backend.voice_grpc_addr", "backend", "Voice gRPC 地址", env="TSBOT_VOICE_GRPC_ADDR", default="127.0.0.1:50051", backend_attr="voice_grpc_addr"),
    SettingDefinition("backend.log_level", "backend", "后端日志等级", type="select", env="TSBOT_LOG_LEVEL", default="INFO", options=("DEBUG", "INFO", "WARNING", "ERROR"), backend_attr="log_level"),
    SettingDefinition("backend.log_file", "backend", "后端日志文件", env="TSBOT_LOG_FILE", default="logs/backend.log", backend_attr="log_file"),
    SettingDefinition("backend.api_tokens", "access", "外部 API Token", type="secret", env="TSBOT_API_TOKENS", sensitive=True, backend_attr="api_tokens", help="多个 Token 使用逗号分隔"),
    SettingDefinition("backend.bilibili_enabled", "music", "启用 B 站音源", type="boolean", env="TSBOT_BILIBILI_ENABLED", default=True, backend_attr="bilibili_enabled", help="关闭后搜索页隐藏 B 站标签页，并禁用 B 站视频/合集/收藏夹点播。"),
    SettingDefinition("backend.bilibili_max_duration_minutes", "music", "B站最大点播时长（分钟）", type="integer", env="TSBOT_BILIBILI_MAX_DURATION_MINUTES", default=180, minimum=0, maximum=10080, backend_attr="bilibili_max_duration_minutes"),
    SettingDefinition("backend.bilibili_audio_cache_ttl_hours", "music", "B站缓存保留时间（小时）", type="integer", env="TSBOT_BILIBILI_AUDIO_CACHE_TTL_HOURS", default=72, minimum=0, maximum=8760, backend_attr="bilibili_audio_cache_ttl_hours"),
    SettingDefinition("backend.bilibili_audio_cache_max_mb", "music", "B站缓存上限（MiB）", type="integer", env="TSBOT_BILIBILI_AUDIO_CACHE_MAX_MB", default=2048, minimum=0, maximum=1048576, backend_attr="bilibili_audio_cache_max_mb"),
    SettingDefinition("backend.bilibili_audio_partial_ttl_minutes", "music", "未完成下载保留时间（分钟）", type="integer", env="TSBOT_BILIBILI_AUDIO_PARTIAL_TTL_MINUTES", default=60, minimum=0, maximum=10080, backend_attr="bilibili_audio_partial_ttl_minutes"),
    SettingDefinition("backend.ytdlp_enabled", "music_universal", "启用 yt-dlp 音源（YouTube 等千余站点）", type="boolean", env="TSBOT_YTDLP_ENABLED", default=True, backend_attr="ytdlp_enabled", help="关闭后隐藏 yt-dlp 搜索/解析面板并禁用 yt / ytadd 聊天点播。"),
    SettingDefinition("backend.direct_url_enabled", "music_universal", "启用直链 / 网络电台音源", type="boolean", env="TSBOT_DIRECT_URL_ENABLED", default=True, backend_attr="direct_url_enabled", help="关闭后隐藏直链电台面板并禁用 url / 电台 聊天点播。"),
    SettingDefinition("backend.local_music_enabled", "music_universal", "启用本地音频库", type="boolean", env="TSBOT_LOCAL_MUSIC_ENABLED", default=True, backend_attr="local_music_enabled", help="关闭后隐藏本地音频库面板并禁用 local / 本地 聊天点播。"),
    SettingDefinition("backend.local_music_dir", "music_universal", "本地音频目录", env="TSBOT_LOCAL_MUSIC_DIR", default="./music", backend_attr="local_music_dir", help="本地音频库根目录（Docker 部署默认挂载 ./music:/app/music:ro），严格限制目录内访问，支持同名 .lrc 歌词文件。"),
    SettingDefinition("backend.direct_url_allow_private", "music_universal", "允许直链访问内网地址", type="boolean", env="TSBOT_DIRECT_URL_ALLOW_PRIVATE", default=False, backend_attr="direct_url_allow_private", help="默认关闭以防止 SSRF；仅当需要播放局域网 NAS / 自建电台流时开启。"),
    SettingDefinition("backend.ytdlp_max_duration_minutes", "music_universal", "yt-dlp 最大单曲时长（分钟）", type="integer", env="TSBOT_YTDLP_MAX_DURATION_MINUTES", default=180, minimum=0, maximum=10080, backend_attr="ytdlp_max_duration_minutes"),
    SettingDefinition("backend.ytdlp_max_playlist_items", "music_universal", "yt-dlp 单次歌单导入上限", type="integer", env="TSBOT_YTDLP_MAX_PLAYLIST_ITEMS", default=50, minimum=1, maximum=200, backend_attr="ytdlp_max_playlist_items"),
    SettingDefinition("backend.ytdlp_audio_cache_ttl_hours", "music_universal", "yt-dlp 缓存保留时间（小时）", type="integer", env="TSBOT_YTDLP_AUDIO_CACHE_TTL_HOURS", default=72, minimum=0, maximum=8760, backend_attr="ytdlp_audio_cache_ttl_hours"),
    SettingDefinition("backend.ytdlp_audio_cache_max_mb", "music_universal", "yt-dlp 缓存上限（MiB）", type="integer", env="TSBOT_YTDLP_AUDIO_CACHE_MAX_MB", default=2048, minimum=0, maximum=1048576, backend_attr="ytdlp_audio_cache_max_mb"),
    SettingDefinition("backend.ytdlp_proxy", "music_universal", "yt-dlp 代理地址（可选）", env="TSBOT_YTDLP_PROXY", default="", backend_attr="ytdlp_proxy", help="例如 http://127.0.0.1:7890 或 socks5://127.0.0.1:1080，留空直连。"),
    SettingDefinition("backend.ytdlp_cookies_file", "music_universal", "yt-dlp Cookies 文件路径（可选）", env="TSBOT_YTDLP_COOKIES_FILE", default="", backend_attr="ytdlp_cookies_file", help="Netscape 格式 cookies.txt 路径；若下方已粘贴 Cookies 内容则优先使用下方内容。"),
    SettingDefinition("backend.ytdlp_cookies", "music_universal", "yt-dlp Cookies 内容（可选）", type="secret", env="TSBOT_YTDLP_COOKIES", sensitive=True, backend_attr="ytdlp_cookies", help="加密存储的 Netscape cookies.txt 文本，用于缓解 VPS IP 访问 YouTube 时的风控验证。"),
    SettingDefinition("backend.ytdlp_sponsorblock_enabled", "music_universal", "启用 YouTube SponsorBlock 自动跳广告/非音乐片段", type="boolean", env="TSBOT_YTDLP_SPONSORBLOCK_ENABLED", default=False, backend_attr="ytdlp_sponsorblock_enabled", help="开启后，下载缓存 YouTube 音频时自动通过 SponsorBlock 剪除赞助广告与非音乐片段（API 不可达时自动回退原音频）。"),
    SettingDefinition("backend.ytdlp_sponsorblock_categories", "music_universal", "SponsorBlock 移除类别", env="TSBOT_YTDLP_SPONSORBLOCK_CATEGORIES", default="sponsor,music_offtopic,selfpromo,interaction", backend_attr="ytdlp_sponsorblock_categories", help="逗号分隔：sponsor, music_offtopic, selfpromo, interaction, intro, outro, preview, filler。"),
    SettingDefinition("backend.spotify_bridge_enabled", "music_universal", "启用 Spotify 链接自动桥接播放", type="boolean", env="TSBOT_SPOTIFY_BRIDGE_ENABLED", default=True, backend_attr="spotify_bridge_enabled", help="无需额外容器或 API Key：粘贴 Spotify 单曲/歌单/专辑链接或 spotify.link 短链，自动提取曲名与歌手并桥接到现有音源播放。"),
    SettingDefinition("backend.spotify_bridge_target", "music_universal", "Spotify 桥接目标音源", type="select", env="TSBOT_SPOTIFY_BRIDGE_TARGET", default="auto", options=("auto", "ytdlp", "netease", "qqmusic", "kugou"), backend_attr="spotify_bridge_target", help="auto 按 yt-dlp → 网易云 → QQ 音乐 → 酷狗 顺序自动匹配；也可指定固定目标音源。"),
    SettingDefinition("backend.chat_command_prefix", "commands", "聊天指令前缀（全局 / TS）", env="TSBOT_CHAT_COMMAND_PREFIX", default="", backend_attr="chat_command_prefix", help="多个前缀用英文逗号分隔（如 !,.,/）；留空则保持兼容模式（支持可选 ! 前缀或直接发送中文/英文指令）。"),
    SettingDefinition("backend.chat_command_require_prefix", "commands", "聊天必须带前缀才触发指令", type="boolean", env="TSBOT_CHAT_COMMAND_REQUIRE_PREFIX", default=False, backend_attr="chat_command_require_prefix", help="开启后，频道普通聊天不会误触发无前缀指令（未填自定义前缀时要求以 ! 开头）。"),
    SettingDefinition("backend.chat_command_overrides", "commands", "聊天指令自定义配置（JSON）", env="TSBOT_CHAT_COMMAND_OVERRIDES", default="{}", backend_attr="chat_command_overrides", help="由网页「聊天指令」可视化面板维护各命令的启用状态与自定义别名。"),
    SettingDefinition("backend.bot_locale", "voice_behavior", "机器人回复语言", type="select", env="TSBOT_BOT_LOCALE", default="zh-CN", options=("zh-CN", "zh-TW", "en-US", "ja-JP", "ko-KR", "de-DE", "ru-RU"), backend_attr="bot_locale", help="指定机器人在频道自动播报与默认帮助文案中优先使用的语言。"),
    SettingDefinition("backend.audio_fx_admin_only", "audio", "仅管理员可调整音效", type="boolean", env="TSBOT_AUDIO_FX_ADMIN_ONLY", default=False, backend_attr="audio_fx_admin_only", help="开启后只有管理员能修改输出音效，前台播放器不再显示音效入口。"),
    SettingDefinition("voice.ducking_enabled", "voice_behavior", "启用人声闪避（Voice Ducking）", type="boolean", env="TSBOT_VOICE_DUCKING_ENABLED", default=False, restart="voice", help="当频道内有其他成员说话时，自动平滑压低背景音乐音量，说完后平滑恢复。"),
    SettingDefinition("voice.ducking_volume_percent", "voice_behavior", "闪避目标音量比例（%）", type="integer", env="TSBOT_VOICE_DUCKING_VOLUME_PERCENT", default=30, minimum=0, maximum=100, restart="voice", strict_integer=True, help="有人说话时将音乐压低至原音量的百分比（0-100，默认 30%）。"),
    SettingDefinition("voice.ducking_attack_ms", "voice_behavior", "闪避下降时间（ms）", type="integer", env="TSBOT_VOICE_DUCKING_ATTACK_MS", default=50, minimum=0, maximum=5000, restart="voice", strict_integer=True, help="检测到人声后压低音量的过渡时长，默认 50ms。"),
    SettingDefinition("voice.ducking_hold_ms", "voice_behavior", "闪避保持时间（ms）", type="integer", env="TSBOT_VOICE_DUCKING_HOLD_MS", default=700, minimum=0, maximum=10000, restart="voice", strict_integer=True, help="说话停顿后保持低音量的缓冲时长，避免句间抖动，默认 700ms。"),
    SettingDefinition("voice.ducking_release_ms", "voice_behavior", "闪避恢复时间（ms）", type="integer", env="TSBOT_VOICE_DUCKING_RELEASE_MS", default=500, minimum=0, maximum=5000, restart="voice", strict_integer=True, help="无人说话后平滑恢复到原音量的时长，默认 500ms。"),
    SettingDefinition("voice.auto_pause_empty_channel", "voice_behavior", "频道无人时自动暂停", type="boolean", env="TSBOT_VOICE_AUTO_PAUSE_EMPTY_CHANNEL", default=False, restart="voice", help="机器人所在频道没有其他成员时自动暂停，有成员进入频道后自动恢复；不会误恢复用户手动暂停的曲目。"),
    SettingDefinition("voice.loudnorm_enabled", "voice_behavior", "启用自动响度均衡（Loudnorm）", type="boolean", env="TSBOT_VOICE_LOUDNORM_ENABLED", default=False, restart="voice", help="通过 FFmpeg EBU R128 响度均衡（I=-16 LUFS）自动拉齐不同来源歌曲的音量差异，适合跨平台混播（对 TS 与 Discord 均生效）。"),
    SettingDefinition("backend.chat_announce_enabled", "voice_behavior", "启用频道自动文字播报", type="boolean", env="TSBOT_CHAT_ANNOUNCE_ENABLED", default=True, backend_attr="chat_announce_enabled", help="控制切歌通知与不可播放跳过等自动频道文字播报；关闭后静默播歌，但不影响手动发聊天指令的回复。"),
    SettingDefinition("backend.remove_played_from_queue", "queue_behavior", "播放完成后自动移出队列", type="boolean", env="TSBOT_REMOVE_PLAYED_FROM_QUEUE", default=False, backend_attr="remove_played_from_queue", help="开启后，歌曲自然播完或切歌后自动从播放队列中删除（列表循环与单曲循环模式下自动保留；已播曲目仍记录在「最近播放」中，搭配「永不断歌电台」可避免队列无限堆积）。"),
    SettingDefinition("backend.saved_queues_enabled", "queue_behavior", "启用保存/加载队列清单", type="boolean", env="TSBOT_SAVED_QUEUES_ENABLED", default=False, backend_attr="saved_queues_enabled", help="开启后可在队列页和聊天命令（!save / !load / !queues）保存、替换或追加已存队列清单。"),
    SettingDefinition("backend.auto_resume_queue_on_startup", "queue_behavior", "重启后自动恢复队列播放", type="boolean", env="TSBOT_AUTO_RESUME_QUEUE_ON_STARTUP", default=False, backend_attr="auto_resume_queue_on_startup", help="开启后，服务重启且队列非空时自动从队首恢复播放（不记忆上次曲目内部进度）。"),
    SettingDefinition("backend.radio_enabled", "radio", "启用永不断歌电台模式", type="boolean", env="TSBOT_RADIO_ENABLED", default=False, backend_attr="radio_enabled", help="默认关闭。开启后，当队列自然放空时自动接管续播（按所选电台来源挑选下一首；不会打断手动停止或睡眠定时）。"),
    SettingDefinition("backend.radio_mode", "radio", "电台续播来源", type="select", env="TSBOT_RADIO_MODE", default="similar_song", options=("similar_song", "personal_fm", "playlist"), backend_attr="radio_mode", help="similar_song：基于上一首曲目按网易云相似歌曲无限延伸；personal_fm：使用网易云私人 FM（需登录网易云账号）；playlist：从指定兜底歌单随机抽取。"),
    SettingDefinition("backend.radio_fallback_playlist", "radio", "兜底歌单 ID 或链接", env="TSBOT_RADIO_FALLBACK_PLAYLIST", default="", backend_attr="radio_fallback_playlist", help="支持网易云歌单纯数字 ID 或完整链接（如 3778678 或 https://music.163.com/#/playlist?id=3778678）。playlist 模式作为主来源，其他模式无结果时自动回退到此歌单。"),
    SettingDefinition("backend.radio_avoid_repeat_count", "radio", "电台近期去重窗口（首）", type="integer", env="TSBOT_RADIO_AVOID_REPEAT_COUNT", default=30, minimum=0, maximum=200, backend_attr="radio_avoid_repeat_count", strict_integer=True, help="电台选歌时尽量避开最近播放过的 N 首曲目（0 表示不去重，默认 30）。"),
    SettingDefinition("backend.upload_media_enabled", "queue_behavior", "启用网页拖拽上传本地音视频临时播歌", type="boolean", env="TSBOT_UPLOAD_MEDIA_ENABLED", default=False, backend_attr="upload_media_enabled", help="开启后可在搜索页拖拽上传本地音频/视频（视频自动抽取音轨），播放结束或清空队列后自动清理临时文件。"),
    SettingDefinition("backend.upload_media_max_mb", "queue_behavior", "单次上传文件大小上限（MiB）", type="integer", env="TSBOT_UPLOAD_MEDIA_MAX_MB", default=200, minimum=5, maximum=2048, backend_attr="upload_media_max_mb", strict_integer=True, help="限制单个上传音视频文件的最大体积（5-2048 MiB）。"),
    SettingDefinition("backend.playback_recovery_enabled", "recovery", "自动恢复播放", type="boolean", env="TSBOT_PLAYBACK_RECOVERY_ENABLED", default=True, backend_attr="playback_recovery_enabled", help="对音乐源临时故障安排重试。关闭并应用后会取消等待中的恢复任务，不中断正常播放。"),
    SettingDefinition("backend.playback_retry_count", "recovery", "重试次数", type="integer", env="TSBOT_PLAYBACK_RETRY_COUNT", default=3, minimum=0, maximum=10, backend_attr="playback_retry_count", strict_integer=True, help="不包含首次请求；0 表示首次失败后直接执行下方的耗尽策略。"),
    SettingDefinition("backend.playback_retry_initial_delay_seconds", "recovery", "首次重试间隔（秒）", type="integer", env="TSBOT_PLAYBACK_RETRY_INITIAL_DELAY_SECONDS", default=15, minimum=5, maximum=300, backend_attr="playback_retry_initial_delay_seconds", strict_integer=True),
    SettingDefinition("backend.playback_retry_max_delay_seconds", "recovery", "最大重试间隔（秒）", type="integer", env="TSBOT_PLAYBACK_RETRY_MAX_DELAY_SECONDS", default=60, minimum=5, maximum=3600, backend_attr="playback_retry_max_delay_seconds", strict_integer=True, help="间隔按倍数增加，直到此上限；不能小于首次间隔。"),
    SettingDefinition("backend.playback_exhausted_action", "recovery", "重试耗尽后的动作", type="select", env="TSBOT_PLAYBACK_EXHAUSTED_ACTION", default="SKIP", options=("SKIP", "WAIT"), backend_attr="playback_exhausted_action", help="SKIP：本轮暂时跳过，保留队列条目；WAIT：保留当前目标，冷却后开启下一轮重试。"),
    SettingDefinition("backend.playback_cooldown_seconds", "recovery", "冷却时间（秒）", type="integer", env="TSBOT_PLAYBACK_COOLDOWN_SECONDS", default=300, minimum=30, maximum=3600, backend_attr="playback_cooldown_seconds", strict_integer=True),
    SettingDefinition("backend.playback_failed_tracks_before_cooldown", "recovery", "连续失败曲目数上限", type="integer", env="TSBOT_PLAYBACK_FAILED_TRACKS_BEFORE_COOLDOWN", default=3, minimum=1, maximum=100, backend_attr="playback_failed_tracks_before_cooldown", strict_integer=True, help="达到此数量后先冷却，防止音乐源整体异常时快速遍历队列。"),
    SettingDefinition("voice.ts3_host", "teamspeak", "TeamSpeak 服务器", env="TSBOT_TS3_HOST", default="127.0.0.1", restart="voice"),
    SettingDefinition("voice.ts3_port", "teamspeak", "TeamSpeak 端口", type="integer", env="TSBOT_TS3_PORT", default=9987, minimum=1, maximum=65535, restart="voice"),
    SettingDefinition("voice.ts3_nickname", "teamspeak", "机器人昵称", env="TSBOT_TS3_NICKNAME", default="tsbot", restart="voice"),
    SettingDefinition("voice.ts3_server_password", "teamspeak", "服务器密码", type="password", env="TSBOT_TS3_SERVER_PASSWORD", sensitive=True, restart="voice"),
    SettingDefinition("voice.ts3_channel_id", "teamspeak", "频道 ID", env="TSBOT_TS3_CHANNEL_ID", restart="voice"),
    SettingDefinition("voice.ts3_channel_path", "teamspeak", "频道路径", env="TSBOT_TS3_CHANNEL_PATH", restart="voice"),
    SettingDefinition("voice.ts3_channel_password", "teamspeak", "频道密码", type="password", env="TSBOT_TS3_CHANNEL_PASSWORD", sensitive=True, restart="voice"),
    SettingDefinition("voice.ts3_identity_file", "teamspeak", "Identity 文件", env="TSBOT_TS3_IDENTITY_FILE", default="./logs/identity.json", restart="voice"),
    SettingDefinition("voice.ts3_identity", "teamspeak", "Identity 内容", type="secret", env="TSBOT_TS3_IDENTITY", sensitive=True, restart="voice"),
    SettingDefinition("voice.ts3_avatar_enabled", "teamspeak", "启用机器人头像上传", type="boolean", env="TSBOT_TS3_AVATAR_ENABLED", default=True, restart="voice", backend_attr="ts3_avatar_enabled", help="关闭后停止向 TeamSpeak 上传机器人头像，但保留已上传的静态头像文件，重新开启即可恢复。"),
    SettingDefinition("voice.ts3_dynamic_cover_avatar", "teamspeak", "切歌自动切换专辑封面为机器人头像", type="boolean", env="TSBOT_TS3_DYNAMIC_COVER_AVATAR", default=False, restart="voice", backend_attr="ts3_dynamic_cover_avatar", help="开启后播放歌曲时自动将当前曲目封面设为 TeamSpeak 机器人头像，停止播放后恢复静态头像（需同时启用上方头像上传；默认关闭以防频繁传输触发服务器限流）。"),
    SettingDefinition("backend.ts_description_sync_enabled", "teamspeak", "自动同步播放信息到客户端简介", type="boolean", env="TSBOT_TS_DESCRIPTION_SYNC_ENABLED", default=True, backend_attr="ts_description_sync_enabled", help="开启后切歌与队列变动时自动更新 TeamSpeak 机器人客户端简介；关闭后不再自动改写简介。"),
    SettingDefinition("voice.allow_direct_description", "teamspeak", "允许直接更新客户端简介", type="boolean", env="TSBOT_TS3_ALLOW_DIRECT_CLIENTUPDATE_DESCRIPTION", default=False, restart="voice"),
    SettingDefinition("voice.description_title", "teamspeak", "客户端简介标题", type="multiline", env="TSBOT_TS3_CLIENT_DESCRIPTION_TITLE", default="Yumi TSBot", restart="voice", backend_attr="voice_description_title"),
    SettingDefinition("voice.description_intro", "teamspeak", "客户端简介正文", type="multiline", env="TSBOT_TS3_CLIENT_DESCRIPTION_INTRO", default="TeamSpeak 音乐机器人\\n支持网易云 / QQ 音乐 / B站", restart="voice", backend_attr="voice_description_intro"),
    SettingDefinition("voice.serverquery_user", "serverquery", "ServerQuery 用户名", env="TSBOT_TS3_SERVERQUERY_USER", restart="voice"),
    SettingDefinition("voice.serverquery_password", "serverquery", "ServerQuery 密码", type="password", env="TSBOT_TS3_SERVERQUERY_PASSWORD", sensitive=True, restart="voice"),
    SettingDefinition("voice.serverquery_host", "serverquery", "ServerQuery 主机", env="TSBOT_TS3_SERVERQUERY_HOST", restart="voice"),
    SettingDefinition("voice.serverquery_port", "serverquery", "ServerQuery 端口", type="integer", env="TSBOT_TS3_SERVERQUERY_PORT", default=10011, minimum=1, maximum=65535, restart="voice"),
    SettingDefinition("voice.serverquery_sid", "serverquery", "虚拟服务器 SID", env="TSBOT_TS3_SERVERQUERY_SID", restart="voice"),
    SettingDefinition("voice.serverquery_use_port", "serverquery", "语音端口映射", type="integer", env="TSBOT_TS3_SERVERQUERY_USE_PORT", default=9987, minimum=1, maximum=65535, restart="voice"),
    SettingDefinition("voice.log_level", "backend", "Voice 日志等级", type="select", env="TSBOT_VOICE_LOG_LEVEL", default="INFO", options=("DEBUG", "INFO", "WARNING", "ERROR"), restart="voice"),
    SettingDefinition("voice.pcm_buffer_seconds", "backend", "PCM 预缓冲上限（秒）", type="integer", env="TSBOT_VOICE_PCM_BUFFER_SECONDS", default=5, minimum=1, maximum=30, restart="voice", strict_integer=True, help="限制提前解码的音频量，不限制歌曲时长。缓冲满后等待播放消耗，不丢帧或跳歌；应用配置后 Voice 会重启。读取通道即为缓冲上限，解码器另有自身开销。"),
    SettingDefinition("voice.state_file", "backend", "播放状态文件", env="TSBOT_VOICE_STATE_FILE", default="./logs/voice_state.json", restart="voice"),
    SettingDefinition("voice.driver", "discord", "语音驱动类型", type="select", env="TSBOT_VOICE_DRIVER", default="teamspeak", options=("teamspeak", "discord"), restart="voice", help="teamspeak 使用 Rust voice-service（TS3/TS6）；discord 需搭配 discord-voice-service（docker-compose.discord.yml）。"),
    SettingDefinition("voice.discord_token", "discord", "Discord Bot Token", type="secret", env="TSBOT_DISCORD_TOKEN", sensitive=True, restart="voice", help="在 Discord Developer Portal 创建 Bot 并开启 Message Content Intent 后填入。"),
    SettingDefinition("voice.discord_guild_id", "discord", "Discord 服务器 (Guild) ID", env="TSBOT_DISCORD_GUILD_ID", restart="voice", help="可选，填写后启动时自动加入指定服务器与语音频道。"),
    SettingDefinition("voice.discord_voice_channel_id", "discord", "Discord 默认语音频道 ID", env="TSBOT_DISCORD_VOICE_CHANNEL_ID", restart="voice", help="机器人启动后自动连接的语音频道 ID；也可在文字频道发 !join 拉入当前频道。"),
    SettingDefinition("voice.discord_text_channel_id", "discord", "Discord 文字通知频道 ID", env="TSBOT_DISCORD_TEXT_CHANNEL_ID", restart="voice", help="机器人发送播报与回复指令的默认文字频道 ID（留空则回复最近触发指令的频道）。"),
    SettingDefinition("voice.discord_command_prefix", "discord", "Discord 指令前缀", env="TSBOT_DISCORD_COMMAND_PREFIX", default="!", restart="voice", help="支持逗号分隔多个前缀（如 !,.,/），留空则直接响应中英文指令；默认 ! 以防误触发群聊。"),
    SettingDefinition("voice.discord_slash_commands_enabled", "discord", "启用 Discord 原生斜杠指令（/play 等）", type="boolean", env="TSBOT_DISCORD_SLASH_COMMANDS_ENABLED", default=True, restart="voice", help="注册原生 Discord Slash Commands（/play /skip /queue /fx /volume /join /leave 等），自动带参数提示且不依赖前缀。"),
    SettingDefinition("voice.discord_embed_player_enabled", "discord", "启用 Discord 交互式 Embed 播控卡片", type="boolean", env="TSBOT_DISCORD_EMBED_PLAYER_ENABLED", default=True, restart="voice", help="切歌时在文字频道原地更新带封面与播控按钮（⏯ ⏭ 🔀 🔁 🔉 🔊 ⏹ 📜）的 Embed 卡片，不刷屏。"),
    SettingDefinition("voice.discord_auto_leave_seconds", "discord", "Discord 空频道自动退出时间（秒）", type="integer", env="TSBOT_DISCORD_AUTO_LEAVE_SECONDS", default=0, minimum=0, maximum=86400, restart="voice", strict_integer=True, help="语音频道无人持续指定秒数后自动退出语音频道；0 表示保持 24/7 驻留不自动退出。"),
    SettingDefinition("voice.discord_auto_join_enabled", "discord", "点歌自动跟进发起者所在语音频道", type="boolean", env="TSBOT_DISCORD_AUTO_JOIN_ENABLED", default=True, restart="voice", help="机器人未在语音频道时，用户执行点歌指令自动加入其所在语音频道；关闭后仅响应手动 !join / /join 或固定默认频道。"),
    SettingDefinition("voice.discord_voice_status_enabled", "discord", "同步当前曲目到 Discord 语音频道状态栏", type="boolean", env="TSBOT_DISCORD_VOICE_STATUS_ENABLED", default=True, restart="voice", help="播放时自动在语音频道状态栏展示当前曲目，停播时清空；若服务器未授予频道状态权限或不希望改动频道状态可关闭。"),
    SettingDefinition("backend.levels_enabled", "levels", "启用 TS6 在线等级系统", type="boolean", env="TSBOT_LEVELS_ENABLED", default=False, backend_attr="levels_enabled", help="通过 TeamSpeak WebQuery 定期统计成员在线时长并自动授予对应服务器组（修改后立即生效，无需重启后端）。"),
    SettingDefinition("backend.levels_webquery_url", "levels", "WebQuery 地址", type="url", env="TSBOT_LEVELS_WEBQUERY_URL", default="http://127.0.0.1:10080", backend_attr="levels_webquery_url", help="TeamSpeak 6 WebQuery HTTP(S) 根地址，例如 http://127.0.0.1:10080。"),
    SettingDefinition("backend.levels_api_key", "levels", "WebQuery API Key", type="secret", env="TSBOT_LEVELS_API_KEY", sensitive=True, backend_attr="levels_api_key", help="具有 clientlist 与服务器组管理权限的 WebQuery API Key（加密存储）。"),
    SettingDefinition("backend.levels_server_id", "levels", "虚拟服务器 ID", type="integer", env="TSBOT_LEVELS_SERVER_ID", default=1, minimum=1, maximum=65535, backend_attr="levels_server_id", strict_integer=True),
    SettingDefinition("backend.levels_poll_seconds", "levels", "轮询统计间隔（秒）", type="integer", env="TSBOT_LEVELS_POLL_SECONDS", default=60, minimum=5, maximum=3600, backend_attr="levels_poll_seconds", strict_integer=True, help="每隔多少秒通过 WebQuery 采样一次在线成员（5–3600 秒，默认 60）。"),
    SettingDefinition("backend.levels_db", "levels", "等级数据库路径", env="TSBOT_LEVELS_DB", default="./data/levels.db", backend_attr="levels_db", help="独立 SQLite 数据库路径，用于持久化累计在线时长与租约。"),
    SettingDefinition("backend.levels_thresholds", "levels", "等级阈值映射（JSON）", type="multiline", env="TSBOT_LEVELS_THRESHOLDS", default="{}", backend_attr="levels_thresholds", help="累计小时数到服务器组 ID 的 JSON 映射，例如 {\"1\": 20, \"10\": 21, \"30\": 22}。"),
    SettingDefinition("backend.levels_protected_groups", "levels", "受保护服务器组 ID", env="TSBOT_LEVELS_PROTECTED_GROUPS", default="6", backend_attr="levels_protected_groups", help="逗号分隔的管理员/受保护服务器组 ID，等级系统绝不会增删这些组的成员。"),
    SettingDefinition("backend.levels_excluded_uids", "levels", "排除的用户 UID", env="TSBOT_LEVELS_EXCLUDED_UIDS", default="", backend_attr="levels_excluded_uids", help="逗号分隔的 TeamSpeak Unique ID，列表中的用户不参与在线时长累计（例如音乐机器人自身）。"),
    SettingDefinition("backend.levels_afk_channels", "levels", "挂机不计分频道 ID", env="TSBOT_LEVELS_AFK_CHANNELS", default="", backend_attr="levels_afk_channels", help="逗号分隔的频道 ID，位于这些频道内不累计在线时长。"),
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

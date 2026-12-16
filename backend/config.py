import re
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="TSBOT_",
        env_file=str(Path(__file__).resolve().parent / ".env"),
        extra="ignore",
    )

    host: str = "127.0.0.1"
    port: int = 8009
    levels_enabled: bool = False
    levels_db: str = "./data/levels.db"
    levels_webquery_url: str = "http://127.0.0.1:10080"
    levels_api_key: str = ""
    levels_server_id: int = 1
    levels_poll_seconds: int = 60
    levels_thresholds: str = "{}"  # JSON: cumulative hours -> server group ID
    levels_protected_groups: str = "6"  # comma separated IDs; include all admin groups
    levels_excluded_uids: str = ""
    levels_afk_channels: str = ""
    voice_grpc_addr: str = "127.0.0.1:50051"
    
    cookie_key: str = "dev-cookie-key"
    netease_api_base: str = "http://127.0.0.1:3000/"
    netease_default_quality: str = "auto"
    netease_random_cn_ip: bool = False
    netease_unblock_enabled: bool = False
    netease_unblock_sources: str = ""
    qqmusic_default_quality: str = "320"
    
    # 日志配置
    log_level: str = "INFO"
    log_file: str = "logs/backend.log"

    api_token: str = ""
    api_tokens: str = ""

    admin_token: str = ""
    initial_admin_password: str = ""
    initial_password_file: str = "./logs/initial-admin-password.txt"
    session_cookie_name: str = Field(default="tsbot_admin_session", pattern=r"^[A-Za-z0-9_-]+$")
    voice_config_file: str = "./logs/voice-service.json"
    web_app_name: str = "Yumi TSBot"
    web_app_icon: str = ""
    web_log_level: str = "INFO"
    voice_description_title: str = "Yumi TSBot"
    voice_description_intro: str = "TeamSpeak 音乐机器人\\n支持网易云 / QQ 音乐 / B站"
    ts_description_sync_enabled: bool = True
    ts3_avatar_enabled: bool = True
    ts3_dynamic_cover_avatar: bool = False
    chat_announce_enabled: bool = True
    netease_enabled: bool = True
    qqmusic_enabled: bool = True
    bilibili_enabled: bool = True
    ytdlp_enabled: bool = True
    direct_url_enabled: bool = True
    local_music_enabled: bool = True
    bilibili_max_duration_minutes: int = 180
    bilibili_audio_cache_ttl_hours: int = 72
    bilibili_audio_cache_max_mb: int = 2048
    bilibili_audio_partial_ttl_minutes: int = 60
    local_music_dir: str = "./music"
    direct_url_allow_private: bool = False
    ytdlp_max_duration_minutes: int = 180
    ytdlp_max_playlist_items: int = 50
    ytdlp_audio_cache_ttl_hours: int = 72
    ytdlp_audio_cache_max_mb: int = 2048
    ytdlp_cookies_file: str = ""
    ytdlp_cookies: str = ""
    ytdlp_proxy: str = ""
    ytdlp_sponsorblock_enabled: bool = False
    ytdlp_sponsorblock_categories: str = "sponsor,music_offtopic,selfpromo,interaction"
    spotify_bridge_enabled: bool = True
    spotify_bridge_target: str = "auto"
    chat_command_prefix: str = ""
    chat_command_require_prefix: bool = False
    chat_command_overrides: str = "{}"
    bot_locale: str = "zh-CN"
    playback_recovery_enabled: bool = True
    audio_fx_admin_only: bool = False
    playback_retry_count: int = 3
    playback_retry_initial_delay_seconds: int = 15
    playback_retry_max_delay_seconds: int = 60
    playback_exhausted_action: str = "SKIP"
    playback_cooldown_seconds: int = 300
    playback_failed_tracks_before_cooldown: int = 3
    saved_queues_enabled: bool = False
    auto_resume_queue_on_startup: bool = False
    remove_played_from_queue: bool = False
    radio_enabled: bool = False
    radio_mode: str = "similar_song"
    radio_fallback_playlist: str = ""
    radio_avoid_repeat_count: int = 30
    upload_media_enabled: bool = False
    upload_media_max_mb: int = 200
    qqmusic_auto_renew_enabled: bool = True
    jellyfin_enabled: bool = False
    jellyfin_url: str = ""
    jellyfin_auth_mode: str = "apikey"
    jellyfin_api_key: str = ""
    jellyfin_user_id: str = ""
    jellyfin_username: str = ""
    jellyfin_password: str = ""
    jellyfin_quality: str = "direct"
    kugou_enabled: bool = True
    kugou_default_quality: str = "320"

    def get_api_tokens(self) -> list[str]:
        tokens: list[str] = []
        for raw in (self.api_token, self.api_tokens):
            for part in re.split(r"[\s,]+", raw or ""):
                token = part.strip()
                if token and token not in tokens:
                    tokens.append(token)
        return tokens


settings = Settings()

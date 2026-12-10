from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
from typing import Mapping


def _parse_optional_int(raw: str) -> int | None:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        val = int(text)
        return val if val > 0 else None
    except ValueError:
        return None


@dataclass(frozen=True)
class DiscordVoiceConfig:
    token: str = ""
    guild_id: int | None = None
    voice_channel_id: int | None = None
    text_channel_id: int | None = None
    command_prefix: str = "!"
    log_level: str = "INFO"
    config_revision: str = ""
    state_file: str = "./logs/voice_state.json"

    @property
    def is_configured(self) -> bool:
        return bool(self.token.strip())


def read_voice_config_file(path: Path) -> dict[str, str]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {str(k): str(v) for k, v in data.items() if v is not None}


def load_discord_config(
    *,
    config_file: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> DiscordVoiceConfig:
    env = dict(os.environ if environ is None else environ)
    cfg_path_raw = str(config_file or env.get("TSBOT_VOICE_CONFIG_FILE") or "./logs/voice-service.json")
    file_vals = read_voice_config_file(Path(cfg_path_raw))

    def pick(key: str, default: str = "") -> str:
        if key in file_vals:
            return file_vals[key]
        env_val = env.get(key)
        if env_val is not None and env_val != "":
            return env_val
        return default

    # Command prefix may legitimately be empty string when configured in voice-service.json
    if "TSBOT_DISCORD_COMMAND_PREFIX" in file_vals:
        prefix = file_vals["TSBOT_DISCORD_COMMAND_PREFIX"].strip()
    else:
        prefix = env.get("TSBOT_DISCORD_COMMAND_PREFIX", "!").strip()

    log_level = (pick("TSBOT_LOG_LEVEL", "INFO").strip() or "INFO").upper()
    state_file = pick("TSBOT_VOICE_STATE_FILE", "./logs/voice_state.json").strip() or "./logs/voice_state.json"

    return DiscordVoiceConfig(
        token=pick("TSBOT_DISCORD_TOKEN", "").strip(),
        guild_id=_parse_optional_int(pick("TSBOT_DISCORD_GUILD_ID", "")),
        voice_channel_id=_parse_optional_int(pick("TSBOT_DISCORD_VOICE_CHANNEL_ID", "")),
        text_channel_id=_parse_optional_int(pick("TSBOT_DISCORD_TEXT_CHANNEL_ID", "")),
        command_prefix=prefix,
        log_level=log_level,
        config_revision=pick("TSBOT_VOICE_CONFIG_REVISION", "").strip(),
        state_file=state_file,
    )


def strip_command_prefix(content: str, prefix: str) -> str | None:
    """Return normalized command payload if message matches prefix, else None."""
    text = (content or "").strip()
    if not text:
        return None
    clean_prefix = (prefix or "").strip()
    if not clean_prefix:
        return text
    if not text.startswith(clean_prefix):
        return None
    rest = text[len(clean_prefix):].strip()
    return rest or None

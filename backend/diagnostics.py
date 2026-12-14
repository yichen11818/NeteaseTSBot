"""Bounded, administrator-only deployment checks & sanitized diagnostic reports. Never return upstream errors or credentials."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import platform
import re
from typing import Any

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import settings
from .crypto import get_cookie_key_source, is_placeholder_cookie_key
from .runtime_config import DEFINITION_BY_KEY, get_value, settings_payload, voice_config_revision
from .version import APP_VERSION
from .voice_client import VoiceClient

_CREDENTIAL_IN_URL_RE = re.compile(r"(https?://)[^/@\s]+@")
_SENSITIVE_ASSIGN_RE = re.compile(
    r"(?i)(cookie|token|password|secret|apikey|api_key|authorization|music_u)\s*[:=]\s*[^\s,;\"']+"
)


def _check(id_: str, label: str, status: str, detail: str, action: str = "", *, group: str = "backend", required: bool = True) -> dict[str, Any]:
    return {"id": id_, "label": label, "status": status, "detail": detail, "action": action, "group": group, "required": required}


def sanitize_diagnostic_text(raw: str) -> str:
    """Scrub URLs-with-credentials and token/cookie-like key=value pairs from diagnostic text."""
    text_out = _CREDENTIAL_IN_URL_RE.sub(r"\1***@", raw or "")
    text_out = _SENSITIVE_ASSIGN_RE.sub(r"\1=***", text_out)
    return text_out


async def _voice_checks(voice: VoiceClient, expected_revision: str, *, driver: str = "teamspeak") -> list[dict[str, Any]]:
    is_discord = driver == "discord"
    target_label = "Discord 语音连接" if is_discord else "TeamSpeak 连接"
    target_group = "discord" if is_discord else "teamspeak"
    try:
        status = await asyncio.wait_for(voice.get_status(), timeout=3)
    except Exception:
        return [
            _check("voice", "Voice 服务", "error", "后端无法在 3 秒内读取语音服务状态。", "检查 Voice 服务是否运行、gRPC 地址和容器网络；Docker 部署使用 voice-service:50051。"),
            _check("teamspeak", target_label, "warning", "语音服务离线，暂时无法检查语音平台连接。", "先恢复 Voice 服务，再重新检查。", group=target_group),
        ]
    checks = [_check("voice", "Voice 服务", "success", "后端已成功读取语音服务状态。")]
    if expected_revision and getattr(status, "config_revision", "") != expected_revision:
        checks.append(_check("voice_config", "配置应用", "warning", "Voice 尚未确认当前配置版本。", "稍候重试；若一直未更新，检查共享配置文件挂载和 Voice 重启日志。"))
    connected = getattr(status, "teamspeak_connected", None)
    if connected is True:
        detail = (
            "语音服务已报告 Discord 语音连接正常。"
            if is_discord
            else "语音服务已报告 TeamSpeak 会话连接成功。连接成功不代表已验证目标频道或实际音频播放，可点击下方「3 秒测试音」验证出声。"
        )
        checks.append(_check("teamspeak", target_label, "success", detail, group=target_group))
    elif connected is False:
        action = (
            "检查 Discord Bot Token、Message Content Intent 开关与语音频道权限，再查看 discord-voice 日志。"
            if is_discord
            else "检查服务器地址、语音 UDP 端口（默认 9987）、服务器及频道密码、身份权限与防火墙，再查看 Voice 日志。"
        )
        checks.append(_check("teamspeak", target_label, "error", f"Voice 正在运行，但尚未连接{' Discord' if is_discord else ' TeamSpeak'}。", action, group=target_group))
    else:
        checks.append(_check("teamspeak", target_label, "warning", "当前 Voice 版本不提供语音平台连接状态。", "更新 Voice 服务，或在客户端确认机器人是否已进入目标频道。", group=target_group))
    return checks


async def _netease_check(base_url: str) -> dict[str, Any]:
    try:
        async with httpx.AsyncClient(timeout=4, follow_redirects=False, trust_env=False) as client:
            response = await client.get(f"{base_url.rstrip('/')}/search/default")
            response.raise_for_status()
            data = response.json()
            # A reachable HTML page or an arbitrary JSON service is not a music API.
            if not isinstance(data, dict) or data.get("code") != 200 or not isinstance(data.get("data"), dict):
                raise ValueError("unexpected API response")
        return _check("netease", "网易云 API（可选）", "success", "音乐 API 返回了有效响应；此检查不验证账号权限或歌曲可播放性。", group="music_netease", required=False)
    except Exception:
        return _check("netease", "网易云 API（可选）", "warning", "音乐 API 不可访问或返回格式不符合预期。QQ 音乐、酷狗、B 站与 YouTube 不依赖它。", "如需网易云请使用 `--profile netease` 或 `deploy/ncm-api/` 启动服务并确认地址；容器内 127.0.0.1 指向容器自身。", group="music_netease", required=False)


async def run_diagnostics(session: Session, voice: VoiceClient) -> dict[str, Any]:
    checks = []
    driver = "teamspeak"
    try:
        session.execute(text("SELECT 1"))
        checks.append(_check("backend", "后端与数据库", "success", "管理员会话和数据库读取正常。"))
        pending = settings_payload(session)["apply_pending"]
        netease_url = str(get_value(session, DEFINITION_BY_KEY["backend.netease_api_base"]))
        driver = str(get_value(session, DEFINITION_BY_KEY["voice.driver"]) or "teamspeak").strip().lower()
    except Exception:
        return {"ready": False, "checks": [_check("backend", "后端配置与数据库", "error", "无法读取数据库或运行配置。", "检查数据目录权限、数据库状态，以及升级后是否保留原加密密钥。")]}
    if pending:
        checks.append(_check("pending", "配置应用", "warning", "有已保存但尚未应用的配置。", "点击「应用配置」后重新检查连接。"))
    if is_placeholder_cookie_key(settings.cookie_key):
        checks.append(_check("encryption", "启动加密密钥", "warning", "仍在使用默认加密密钥。", "新部署会自动生成并持久化随机密钥；若为旧库升级，请在备份后按文档迁移密钥。", required=False))
    else:
        source_label = "自动持久化文件 (data/.cookie_key)" if get_cookie_key_source() == "auto_file" else "环境变量 (TSBOT_COOKIE_KEY)"
        checks.append(_check("encryption", "启动加密密钥", "success", f"已使用有效 256-bit 加密密钥（来源：{source_label}）。", required=False))
    voice_checks, music_check = await asyncio.gather(
        _voice_checks(voice, voice_config_revision(), driver=driver),
        _netease_check(netease_url),
    )
    checks.extend(voice_checks)
    checks.append(music_check)
    return {
        "ready": all(item["status"] == "success" for item in checks if item["required"]),
        "driver": driver,
        "version": APP_VERSION,
        "checks": checks,
    }


async def build_sanitized_diagnostics_report(session: Session, voice: VoiceClient) -> dict[str, Any]:
    """Build a privacy-safe Markdown & JSON diagnostic report suitable for GitHub Issues."""
    diag = await run_diagnostics(session, voice)
    driver = str(diag.get("driver") or "teamspeak")

    source_flags = {
        "netease": bool(settings.netease_enabled),
        "qqmusic": bool(settings.qqmusic_enabled),
        "kugou": bool(settings.kugou_enabled),
        "bilibili": bool(settings.bilibili_enabled),
        "ytdlp": bool(settings.ytdlp_enabled),
        "spotify_bridge": bool(settings.spotify_bridge_enabled),
        "jellyfin": bool(settings.jellyfin_enabled),
        "direct_url": bool(settings.direct_url_enabled),
        "local_music": bool(settings.local_music_enabled),
        "upload_media": bool(settings.upload_media_enabled),
    }
    enabled_sources = [name for name, enabled in source_flags.items() if enabled]
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    lines = [
        "### NeteaseTSBot Sanitized Diagnostics Report",
        "",
        f"- **Version**: `v{APP_VERSION}`",
        f"- **Generated At**: `{generated_at}`",
        f"- **Platform**: `{platform.system()} {platform.machine()} / Python {platform.python_version()}`",
        f"- **Voice Driver**: `{driver}`",
        f"- **Cookie Key Source**: `{get_cookie_key_source()}`",
        f"- **Overall Ready**: `{'Yes' if diag.get('ready') else 'No'}`",
        f"- **Enabled Sources**: `{', '.join(enabled_sources) or 'none'}`",
        "",
        "#### Check Results",
        "| Check | Status | Detail |",
        "| --- | --- | --- |",
    ]
    for item in diag.get("checks", []):
        label = sanitize_diagnostic_text(str(item.get("label") or item.get("id") or ""))
        st = str(item.get("status") or "unknown").upper()
        detail = sanitize_diagnostic_text(str(item.get("detail") or "")).replace("|", "/")
        lines.append(f"| {label} | `{st}` | {detail} |")

    lines.extend([
        "",
        "_Note: Cookies, passwords, API tokens, hostnames, and personal IP addresses are intentionally omitted._",
    ])

    return {
        **diag,
        "generated_at": generated_at,
        "enabled_sources": enabled_sources,
        "cookie_key_source": get_cookie_key_source(),
        "markdown": "\n".join(lines),
    }

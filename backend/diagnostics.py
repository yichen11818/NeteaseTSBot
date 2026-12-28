"""Bounded, administrator-only deployment checks & sanitized diagnostic reports. Never return upstream errors or credentials."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import time
from typing import Any
from urllib.parse import urlparse

import httpx
from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import settings
from .crypto import get_cookie_key_source, is_placeholder_cookie_key
from .db import get_sqlite_db_path
from .models import Secret
from .runtime_config import DEFINITION_BY_KEY, get_value, settings_payload, voice_config_revision
from .version import APP_VERSION, detect_deployment_mode
from .voice_client import VoiceClient

_CREDENTIAL_IN_URL_RE = re.compile(r"(https?://)[^/@\s]+@")
_SENSITIVE_ASSIGN_RE = re.compile(
    r"(?i)(cookie|token|password|secret|apikey|api_key|authorization|music_u)\s*[:=]\s*[^\s,;\"']+"
)
_BEARER_TOKEN_RE = re.compile(r"(?i)\b(bearer|bot)\s+[A-Za-z0-9._\-]{16,}")
_IPV4_RE = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "0.0.0.0"})


def _is_docker_env() -> bool:
    return Path("/.dockerenv").is_file() or bool(os.getenv("TSBOT_IN_DOCKER"))


def _check(
    id_: str,
    label: str,
    status: str,
    detail: str,
    action: str = "",
    *,
    group: str = "backend",
    required: bool = True,
    suggestions: list[str] | None = None,
    latency_ms: int | None = None,
) -> dict[str, Any]:
    item: dict[str, Any] = {
        "id": id_,
        "label": label,
        "status": status,
        "detail": detail,
        "action": action,
        "group": group,
        "required": required,
    }
    if suggestions:
        item["suggestions"] = list(suggestions)
    if latency_ms is not None:
        item["latency_ms"] = int(latency_ms)
    return item


def sanitize_diagnostic_text(raw: str) -> str:
    """Scrub URLs-with-credentials and token/cookie-like key=value pairs from diagnostic text."""
    text_out = _CREDENTIAL_IN_URL_RE.sub(r"\1***@", raw or "")
    text_out = _SENSITIVE_ASSIGN_RE.sub(r"\1=***", text_out)
    text_out = _BEARER_TOKEN_RE.sub(r"\1 ***", text_out)
    return text_out


def sanitize_connection_error(raw: str, *, max_len: int = 300) -> str:
    """Normalize and scrub raw voice connection errors so they are safe for API responses and reports."""
    cleaned = sanitize_diagnostic_text(str(raw or ""))
    cleaned = " ".join(cleaned.split())
    if not cleaned:
        return ""
    cleaned = _IPV4_RE.sub(
        lambda m: m.group(0) if m.group(0) in {"127.0.0.1", "0.0.0.0"} else "<redacted-ip>",
        cleaned,
    )
    if len(cleaned) > max_len:
        cleaned = cleaned[: max(0, max_len - 3)].rstrip() + "..."
    return cleaned


def _diagnose_teamspeak_connection_error(
    raw_error: str,
    port: int,
) -> tuple[str, str, list[str]] | None:
    """Translate concrete TeamSpeak handshake/disconnect errors into actionable Chinese guidance."""
    clean = sanitize_connection_error(raw_error)
    if not clean:
        return None
    low = clean.lower()

    if (
        "connectfailedbanned" in low
        or "you are banned" in low
        or "banned from server" in low
        or "kickserverban" in low
    ):
        return (
            f"Voice 正在运行，但 TeamSpeak 服务器拒绝连接：机器人已被服务器封禁（{clean}）。",
            "请到 TeamSpeak 服务器封禁列表解除对机器人 IP / UID 的封禁；解除后机器人会自动重连，无需重启服务。",
            [
                "在 TeamSpeak 客户端打开「工具 → 封禁列表（Ban List）」，查找机器人所在机器的 IP、Unique ID 或昵称并删除封禁记录（如报错含 by / uid / reason，可直接据此核对封禁操作人与原因）。",
                "如果服务器启用了防刷（Anti-Flood）、投诉自动封禁或管理员误封，请将机器人 IP 加入白名单，并为机器人身份组提高 i_client_needed_ban_power 与 i_client_needed_complain_power。",
                "解除封禁后等待约 30~60 秒机器人会自动恢复连接；也可在设置页点击「应用配置」立即发起重连。",
            ],
        )

    if "kicked from server" in low or "kickserver" in low:
        return (
            f"Voice 正在运行，但机器人刚被踢出 TeamSpeak 服务器（{clean}）。",
            "请核对踢出操作人与原因；若未被封禁，机器人会自动重连，也可在设置页点击「应用配置」立即重连。",
            [
                "根据报错中的操作人（by / uid）与原因（reason）确认是否为管理员手动踢出或服务器规则触发。",
                "若频繁被误踢，请在 TeamSpeak 服务端为机器人身份组提高 i_client_needed_kick_from_server_power 权限。",
            ],
        )

    if "serverinvalidpassword" in low or "invalid server password" in low:
        return (
            f"Voice 正在运行，但 TeamSpeak 服务器拒绝连接：服务器加入密码不正确（{clean}）。",
            "请核对「TeamSpeak 连接 → 服务器密码」，修改后点击「应用配置」重新连接。",
            [
                "检查「TeamSpeak 连接」中的「服务器密码」是否与当前 TeamSpeak 服务器一致（注意区分大小写与首尾空格）。",
                "如果服务器未设置密码，请将服务器密码留空后再应用配置。",
            ],
        )

    if "channelinvalidpassword" in low or "invalid channel password" in low:
        return (
            f"Voice 正在运行，但无法进入目标频道：频道密码不正确（{clean}）。",
            "请核对「TeamSpeak 连接 → 频道密码」，或清空目标频道设置以先加入默认大厅。",
            [
                "检查「TeamSpeak 连接」中的「频道密码」是否与目标频道密码一致。",
                "如果不确定频道密码，可先留空「频道 ID」与「频道路径」，确认连入默认频道后再由管理员移入目标频道。",
            ],
        )

    if "clienttoomanyclonesconnected" in low or "too many clones" in low:
        return (
            f"Voice 正在运行，但 TeamSpeak 服务器拒绝连接：同一身份或 IP 的同时在线连接数达到上限（{clean}）。",
            "请检查是否已有同身份/同 IP 机器人在线，或在 TeamSpeak 权限组调大 i_client_max_clones_uid。",
            [
                "检查是否有重复运行的旧 TSBot 容器或进程正在占用同一身份连接目标服务器。",
                "若需要在同一台机器/同一服务器多开多个机器人，请为每个实例使用独立身份（TSBOT_TS3_IDENTITY），并在 TS 服务端适当提高 i_client_max_clones_uid。",
            ],
        )

    if "servermaxclientsreached" in low or "channelmaxclientsreached" in low:
        return (
            f"Voice 正在运行，但 TeamSpeak 服务器拒绝连接：服务器或目标频道在线人数已满（{clean}）。",
            "请更换未满的目标频道，或在 TeamSpeak 服务器适当调大最大在线人数上限。",
            [
                "确认目标 TeamSpeak 服务器或目标频道当前未达到人数上限（Max Clients）。",
                "若仅是目标频道已满，可在「TeamSpeak 连接」切换为其他频道或留空使用默认大厅。",
            ],
        )

    if "channelinvalidid" in low or "channelnotfound" in low or "invalid channel" in low:
        return (
            f"Voice 正在运行，但目标频道无效或不存在（{clean}）。",
            "请核对「TeamSpeak 连接」中的频道 ID / 频道路径（二选一），或留空以加入默认大厅。",
            [
                "「频道 ID」与「频道路径」只需填写其中一项；请确认频道未被删除且拼写/层级路径正确。",
                "如果不确定 ID 或路径，可以先留空两项并点击「应用配置」验证能否连入默认频道。",
            ],
        )

    if "clientnicknameinuse" in low or "nickname is already in use" in low or "already in use" in low:
        return (
            f"Voice 正在运行，但 TeamSpeak 服务器拒绝连接：机器人昵称已被占用（{clean}）。",
            "请检查是否已有同名机器人在线，或在「TeamSpeak 连接」更换机器人昵称后应用配置。",
            [
                "检查当前 TeamSpeak 服务器中是否已有同名客户端或旧机器人进程在线。",
                "在「TeamSpeak 连接 → 机器人昵称」中更换一个新昵称并点击「应用配置」。",
            ],
        )

    if (
        "securitylevel" in low
        or "security level" in low
        or "insufficientidentity" in low
        or "connectfailedsecuritylevel" in low
    ):
        return (
            f"Voice 正在运行，但 TeamSpeak 服务器拒绝连接：机器人身份安全等级未达到服务器要求（{clean}）。",
            "请提高机器人身份（Identity）安全等级，或在 TeamSpeak 虚拟服务器设置适当降低所需安全等级。",
            [
                "在 TeamSpeak 客户端使用「工具 → 身份（Identities）」提升一个身份的安全等级后导出并配置到机器人，或在服务器虚拟主机设置中降低所需最低安全等级。",
                "如已手动配置 TSBOT_TS3_IDENTITY，请确认该身份的安全等级不低于服务器要求。",
            ],
        )

    return None


def _diagnose_discord_connection_error(raw_error: str) -> tuple[str, str, list[str]] | None:
    """Translate concrete Discord bot/voice errors into actionable Chinese guidance."""
    clean = sanitize_connection_error(raw_error)
    if not clean:
        return None
    low = clean.lower()

    if "token is not configured" in low:
        return (
            "Discord 语音服务已启动，但尚未填写 Discord Bot Token。",
            "请前往「Discord 语音」填入有效的 Bot Token 并点击「应用配置」。",
            [
                "在 Discord Developer Portal → Applications → Bot 页面复制 Bot Token。",
                "填入「Discord 语音 → Bot Token」后保存并点击右上角「应用配置」。",
            ],
        )

    if "loginfailure" in low or "improper token" in low or "401" in low or "unauthorized" in low:
        return (
            f"Discord 语音服务登录失败：Bot Token 无效或已被重置（{clean}）。",
            "请前往 Discord Developer Portal 重新复制/重置 Bot Token，更新后点击「应用配置」。",
            [
                "确认填入的是 Bot Token（不是 Client Secret 或 Application ID），且首尾没有多余空格。",
                "如果此前泄露或重新生成过 Token，旧 Token 会立即失效，需要粘贴新 Token 并重新应用配置。",
            ],
        )

    if "privilegedintentsrequired" in low or "privileged intent" in low or "4014" in low:
        return (
            f"Discord 语音服务登录失败：未开启必需的 Privileged Intents 权限（{clean}）。",
            "请在 Discord Developer Portal 开启 Message Content Intent 后重新连接。",
            [
                "打开 Discord Developer Portal → 选择你的应用 → Bot → Privileged Gateway Intents。",
                "打开「Message Content Intent」（建议同时开启「Server Members Intent」）并保存修改。",
                "保存后回到 TSBot 点击「应用配置」或等待数秒自动重连。",
            ],
        )

    if "forbidden" in low or "missing access" in low or "missing permissions" in low or "403" in low:
        return (
            f"Discord 语音服务权限不足，无法加入目标语音频道（{clean}）。",
            "请检查机器人在目标服务器及语音频道的 View Channel / Connect / Speak 权限。",
            [
                "确认机器人已受邀加入目标 Discord 服务器，且没有被频道权限覆盖（Channel Overrides）拒绝进入。",
                "为机器人角色授予目标语音频道的 View Channel、Connect 和 Speak 权限。",
            ],
        )

    if "notfound" in low or "unknown channel" in low or "404" in low:
        return (
            f"Discord 目标语音频道不存在或不可见（{clean}）。",
            "请核对「Discord 语音 → 语音频道 ID」，或留空后在语音频道使用 /join 或 !join 召唤机器人。",
            [
                "在 Discord 开启开发者模式后右键目标语音频道复制纯数字频道 ID。",
                "确认填写的是语音频道 ID 而不是文字频道或服务器（Guild）ID。",
            ],
        )

    if (
        "cannot connect to host" in low
        or "clientconnectorerror" in low
        or "proxyerror" in low
        or "timed out" in low
        or "timeouterror" in low
    ):
        return (
            f"Discord 语音服务无法连接到 Discord 服务器（{clean}）。",
            "请检查运行机器的网络连通性；国内网络环境需为 discord-voice 配置可用的 HTTP/SOCKS 代理。",
            [
                "确认当前主机或容器能够访问 discord.com 与 Discord Gateway。",
                "若需代理，检查代理服务是否存活以及容器/环境变量中的代理地址是否正确。",
            ],
        )

    return None


async def _probe_teamspeak_target(host: str, port: int) -> tuple[str, list[str]]:
    """Inspect configured TS host/port for common misconfigurations (Docker loopback, DNS failure, etc.)."""
    cleaned_host = (host or "").strip()
    if not cleaned_host:
        return (
            "未填写 TeamSpeak 服务器地址。",
            [
                "在「TeamSpeak 连接」中填写服务器域名或 IP（不要包含 http:// 或端口号）。",
                "填写后点击右上角「应用配置」自动重启 Voice 服务生效。",
            ],
        )
    if "://" in cleaned_host or "/" in cleaned_host:
        return (
            "TeamSpeak 服务器地址格式有误（包含协议头或斜杠）。",
            [
                "请只填写纯域名或 IP，例如 ts.example.com 或 192.168.1.10，不要写 http:// 或路径。",
                "端口号请单独填写在「TeamSpeak 端口」中（默认 UDP 9987）。",
            ],
        )

    suggestions: list[str] = []
    if _is_docker_env() and cleaned_host.lower() in _LOOPBACK_HOSTS:
        suggestions.append(
            "当前运行在 Docker 容器内，填写 127.0.0.1 / localhost 会连向容器自身！如果 TS 服务器在宿主机，请改为宿主机局域网 IP、host.docker.internal，或在 Compose 中使用 host 网络。"
        )

    loop = asyncio.get_running_loop()
    try:
        infos = await asyncio.wait_for(
            loop.getaddrinfo(cleaned_host, port, type=socket.SOCK_DGRAM),
            timeout=2.5,
        )
        if not infos:
            raise socket.gaierror("empty addrinfo")
    except (socket.gaierror, asyncio.TimeoutError, OSError):
        suggestions.extend([
            "服务器域名无法解析：请核对「TeamSpeak 服务器」拼写是否正确，且运行机器的 DNS 正常。",
            "如果使用自定义域名 SRV 记录，可先尝试直接填写 TS 服务器的公网/内网 IP 与 UDP 端口排查。",
        ])
        return "目标 TeamSpeak 服务器地址无法解析（DNS 解析失败）。", suggestions

    suggestions.extend([
        f"确认服务器 UDP 端口 {port}（默认 9987）已在云厂商安全组、路由器与系统防火墙放行（TeamSpeak 语音走 UDP，不是 TCP）。",
        "核对服务器加入密码、目标频道 ID / 频道路径以及频道密码是否正确（频道 ID 与频道路径二选一即可）。",
        "如果连接的是 TeamSpeak 6 服务器，确认使用的是内置 Rust voice-service 且服务器版本支持标准语音接入。",
        "查看 logs/ 目录或容器日志中的 voice-service 输出以确认具体握手拒绝原因。",
    ])
    return f"目标地址 DNS 解析正常，但 Voice 尚未建立到 UDP {port} 的语音会话。", suggestions


async def _voice_checks(
    voice: VoiceClient,
    expected_revision: str,
    *,
    driver: str = "teamspeak",
    ts_host: str = "",
    ts_port: int = 9987,
) -> list[dict[str, Any]]:
    is_discord = driver == "discord"
    target_label = "Discord 语音连接" if is_discord else "TeamSpeak 连接"
    target_group = "discord" if is_discord else "teamspeak"
    t0 = time.monotonic()
    try:
        status = await asyncio.wait_for(voice.get_status(), timeout=3)
        voice_latency = int((time.monotonic() - t0) * 1000)
    except Exception:
        voice_suggestions = [
            "检查 voice-service 进程是否正在运行（Docker 部署请执行 docker compose ps / docker logs 查看报错）。",
            "核对「服务与日志 → Voice gRPC 地址」：单容器 AIO / 绿色一键包应为 127.0.0.1:50051；分离式 Docker Compose 应为 voice-service:50051。",
            "若在 Windows 上运行绿色一键包，确认杀毒软件 / Windows Defender 未拦截 bin/voice-service.exe。",
        ]
        return [
            _check(
                "voice",
                "Voice 服务",
                "error",
                "后端无法在 3 秒内读取语音服务状态。",
                "检查 Voice 服务是否运行、gRPC 地址和容器网络；Docker 部署使用 voice-service:50051。",
                suggestions=voice_suggestions,
            ),
            _check(
                "teamspeak",
                target_label,
                "warning",
                "语音服务离线，暂时无法检查语音平台连接。",
                "先恢复 Voice 服务，再重新检查。",
                group=target_group,
            ),
        ]

    checks = [
        _check(
            "voice",
            "Voice 服务",
            "success",
            f"后端已成功读取语音服务状态（耗时 {voice_latency} ms）。",
            latency_ms=voice_latency,
        )
    ]
    if expected_revision and getattr(status, "config_revision", "") != expected_revision:
        checks.append(
            _check(
                "voice_config",
                "配置应用",
                "warning",
                "Voice 尚未确认当前配置版本。",
                "稍候重试；若一直未更新，检查共享配置文件挂载和 Voice 重启日志。",
            )
        )

    connected = getattr(status, "teamspeak_connected", None)
    raw_connection_error = str(getattr(status, "connection_error", "") or "").strip()
    clean_connection_error = sanitize_connection_error(raw_connection_error)
    if connected is True:
        detail = (
            "语音服务已报告 Discord 语音连接正常。"
            if is_discord
            else "语音服务已报告 TeamSpeak 会话连接成功。连接成功不代表已验证目标频道或实际音频播放，可点击下方「3 秒测试音」验证出声。"
        )
        checks.append(_check("teamspeak", target_label, "success", detail, group=target_group))
    elif connected is False:
        if is_discord:
            matched_discord = _diagnose_discord_connection_error(clean_connection_error)
            if matched_discord is not None:
                detail, action, suggestions = matched_discord
            else:
                detail = (
                    f"Voice 正在运行，但尚未连接 Discord。最近一次连接报错：{clean_connection_error}"
                    if clean_connection_error
                    else "Voice 正在运行，但尚未连接 Discord。"
                )
                action = "检查 Discord Bot Token、Message Content Intent 开关与语音频道权限，再查看 discord-voice 日志。"
                suggestions = [
                    "确认在 Discord Developer Portal 已开启 Message Content Intent 与 Server Members Intent。",
                    "确认机器人已受邀加入目标服务器，且拥有语音频道的 Connect / Speak 权限。",
                    "检查运行机器能否直连 Discord API / Gateway（国内网络环境需为 discord-voice 配置可用代理）。",
                ]
            checks.append(
                _check(
                    "teamspeak",
                    target_label,
                    "error",
                    detail,
                    action,
                    group=target_group,
                    suggestions=suggestions,
                )
            )
        else:
            matched_ts = _diagnose_teamspeak_connection_error(clean_connection_error, ts_port)
            if matched_ts is not None:
                detail, action, suggestions = matched_ts
            else:
                detail_hint, suggestions = await _probe_teamspeak_target(ts_host, ts_port)
                if clean_connection_error:
                    detail = f"Voice 正在运行，但尚未连接 TeamSpeak。{detail_hint} 最近一次连接报错：{clean_connection_error}"
                else:
                    detail = f"Voice 正在运行，但尚未连接 TeamSpeak。{detail_hint}"
                action = "检查服务器地址、语音 UDP 端口（默认 9987）、服务器及频道密码、身份权限与防火墙，再查看 Voice 日志。"
            checks.append(
                _check(
                    "teamspeak",
                    target_label,
                    "error",
                    detail,
                    action,
                    group=target_group,
                    suggestions=suggestions,
                )
            )
    else:
        checks.append(
            _check(
                "teamspeak",
                target_label,
                "warning",
                "当前 Voice 版本不提供语音平台连接状态。",
                "更新 Voice 服务，或在客户端确认机器人是否已进入目标频道。",
                group=target_group,
            )
        )
    return checks


async def _netease_check(base_url: str, *, has_cookie: bool = False) -> dict[str, Any]:
    cleaned = (base_url or "").strip().rstrip("/")
    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    in_docker = _is_docker_env()
    deploy_mode = detect_deployment_mode()

    t0 = time.monotonic()
    try:
        async with httpx.AsyncClient(timeout=4, follow_redirects=False, trust_env=False) as client:
            response = await client.get(f"{cleaned}/search/default")
            latency_ms = int((time.monotonic() - t0) * 1000)
            if response.status_code == 400:
                try:
                    err_data = response.json()
                except Exception:
                    err_data = {}
                err_code = str(err_data.get("code") or "") if isinstance(err_data, dict) else ""
                if err_code in {"-460", "-462"}:
                    return _check(
                        "netease",
                        "网易云 API（可选）",
                        "warning",
                        f"网易云 API 可达（{latency_ms} ms），但返回了风控状态码 {err_code}。",
                        "在「网易云音乐」设置中开启「海外防风控：随机国内 IP（randomCNIP）」并登录网易云账号。",
                        group="music_netease",
                        required=False,
                        latency_ms=latency_ms,
                        suggestions=[
                            "在「网易云音乐」设置页勾选「海外防风控：随机国内 IP（randomCNIP）」并点击应用配置。",
                            "前往「音乐账号登录」扫码登录网易云账号（有效登录 Cookie 可大幅降低风控）。",
                            "确认网易云 API 使用的是新版 MFC-Creations/NeteaseCloudMusicApi。",
                        ],
                    )
            response.raise_for_status()
            data = response.json()
            # A reachable HTML page or an arbitrary JSON service is not a music API.
            if not isinstance(data, dict) or data.get("code") != 200 or not isinstance(data.get("data"), dict):
                raise ValueError("unexpected API response")
        cookie_note = "已配置网易云账号 Cookie。" if has_cookie else "当前未登录网易云账号（游客模式可正常搜索，VIP/私人 FM/每日推荐需扫码登录）。"
        return _check(
            "netease",
            "网易云 API（可选）",
            "success",
            f"音乐 API 返回了有效响应（耗时 {latency_ms} ms）；{cookie_note}",
            group="music_netease",
            required=False,
            latency_ms=latency_ms,
        )
    except httpx.TimeoutException:
        suggestions = [
            "网易云 API 响应超时（>4 秒）：请检查运行机器的网络连通性，或确认网易云 API 容器未配置失效的 http_proxy / https_proxy 环境变量。",
            "如果服务器在海外，建议在「网易云音乐」设置中开启 randomCNIP。",
            "QQ 音乐、酷狗直连、B 站、YouTube 与本地音频库不依赖网易云 API，可直接点播。",
        ]
        return _check(
            "netease",
            "网易云 API（可选）",
            "warning",
            "连接网易云 API 超时（4 秒内未响应）。QQ 音乐、酷狗、B 站与 YouTube 不依赖它。",
            "检查网易云 API 服务负载、网络代理或端口连通性。",
            group="music_netease",
            required=False,
            suggestions=suggestions,
        )
    except httpx.ConnectError:
        suggestions = []
        if in_docker and host in _LOOPBACK_HOSTS:
            if deploy_mode == "aio":
                suggestions.append(
                    "单容器 AIO 镜像需在启动环境变量中设置 TSBOT_ENABLE_NCM_API=true 才会内置启动 127.0.0.1:3000 网易云 API。"
                )
            else:
                suggestions.append(
                    "分离式 Docker 容器内的 127.0.0.1 指向容器自身！请将网易云 API 地址改为 http://ncm-api:3000/，并使用 `--profile netease` 启动 ncm-api 容器。"
                )
        elif deploy_mode == "portable":
            suggestions.append(
                "Windows 绿色包标准轻量版不含内置网易云 API；如需开箱即用网易云，请下载【全功能版 (full.zip)】或在上方填入远程网易云 API 地址。"
            )
            suggestions.append(
                "若已下载全功能版，请确认杀毒软件未拦截 runtime/node/node.exe，并检查启动窗口中的端口避让提示。"
            )
        else:
            suggestions.append(
                "无法连接到配置的网易云 API 端口：请确认 NeteaseCloudMusicApi 服务已启动，且地址与端口（默认 3000）无防火墙拦截。"
            )
        suggestions.append("如暂不使用网易云，可在「网易云音乐」设置关闭该音源，QQ 音乐 / 酷狗 / B 站 / YouTube 均已内建免配置可用。")
        return _check(
            "netease",
            "网易云 API（可选）",
            "warning",
            "无法连接到网易云 API（端口未监听或连接被拒绝）。QQ 音乐、酷狗、B 站与 YouTube 不依赖它。",
            "如需网易云请启动内置/独立网易云 API 服务并核对地址；容器内 127.0.0.1 指向容器自身。",
            group="music_netease",
            required=False,
            suggestions=suggestions,
        )
    except Exception:
        return _check(
            "netease",
            "网易云 API（可选）",
            "warning",
            "音乐 API 不可访问或返回格式不符合预期。QQ 音乐、酷狗、B 站与 YouTube 不依赖它。",
            "如需网易云请使用 `--profile netease` 或 `deploy/ncm-api/` 启动服务并确认地址；容器内 127.0.0.1 指向容器自身。",
            group="music_netease",
            required=False,
            suggestions=[
                "确认地址指向的是 NeteaseCloudMusicApi 而不是 Web 控制台或其他网页（访问 /search/default 应返回 JSON 且 code=200）。",
                "推荐使用维护中的 MFC-Creations/NeteaseCloudMusicApi 镜像。",
            ],
        )


def _runtime_env_checks() -> list[dict[str, Any]]:
    """Check FFmpeg binary, disk free space, and launcher port auto-remaps."""
    checks: list[dict[str, Any]] = []

    ffmpeg_path = shutil.which("ffmpeg")
    if ffmpeg_path:
        checks.append(
            _check(
                "ffmpeg",
                "FFmpeg 音频引擎",
                "success",
                "已检测到可用的 FFmpeg 可执行文件（音频解码、响度均衡、音效与视频抽音轨就绪）。",
                required=False,
            )
        )
    else:
        checks.append(
            _check(
                "ffmpeg",
                "FFmpeg 音频引擎",
                "warning",
                "未在 PATH 中找到 ffmpeg，部分音频转码、响度均衡与拖拽上传视频抽音轨将不可用。",
                "安装 ffmpeg 或重新完整解压包含 bin/ffmpeg 的官方发布包。",
                required=False,
                suggestions=[
                    "Linux: 执行 `sudo apt install -y ffmpeg`（Debian/Ubuntu）或对应发行版包管理器安装。",
                    "Windows 绿色包：确认压缩包已完整解压，bin\\ffmpeg.exe 未被杀毒软件误删。",
                ],
            )
        )

    db_raw = get_sqlite_db_path()
    disk_target = Path(db_raw).resolve().parent if db_raw else Path(".").resolve()
    try:
        disk_target.mkdir(parents=True, exist_ok=True)
        usage = shutil.disk_usage(disk_target)
        free_mb = usage.free // (1024 * 1024)
        if free_mb < 500:
            checks.append(
                _check(
                    "disk_space",
                    "数据目录与磁盘空间",
                    "warning",
                    f"数据目录所在磁盘剩余空间仅约 {free_mb} MiB，可能导致音频缓存或备份失败。",
                    "清理磁盘空间或适当调小 B 站 / yt-dlp 缓存上限。",
                    group="music",
                    required=False,
                    suggestions=[
                        "在「B 站与缓存」或「服务与日志」中点击一键清理音频缓存。",
                        "确保数据目录至少保留 1 GiB 以上可用空间用于 SQLite 备份与缓存。",
                    ],
                )
            )
        else:
            checks.append(
                _check(
                    "disk_space",
                    "数据目录与磁盘空间",
                    "success",
                    f"数据目录可写，当前可用磁盘空间约 {free_mb / 1024:.1f} GiB。",
                    required=False,
                )
            )
    except OSError:
        pass

    raw_remaps = (os.getenv("TSBOT_PORT_REMAPS") or "").strip()
    if raw_remaps:
        try:
            remaps = json.loads(raw_remaps)
        except json.JSONDecodeError:
            remaps = []
        if isinstance(remaps, list) and remaps:
            parts = [
                f"{item.get('service', 'service')}: {item.get('preferred')} → {item.get('actual')}"
                for item in remaps
                if isinstance(item, dict)
            ]
            if parts:
                checks.append(
                    _check(
                        "port_remaps",
                        "端口冲突自动避让",
                        "warning",
                        f"本次启动检测到端口被其他程序占用，启动器已自动避让：{'；'.join(parts)}。",
                        "如需固定原端口，请先释放占用该端口的其他程序，或修改 tsbot.env 中的端口配置。",
                        required=False,
                    )
                )

    return checks


async def run_diagnostics(session: Session, voice: VoiceClient) -> dict[str, Any]:
    checks = []
    driver = "teamspeak"
    ts_host = ""
    ts_port = 9987
    has_netease_cookie = False
    try:
        session.execute(text("SELECT 1"))
        checks.append(_check("backend", "后端与数据库", "success", "管理员会话和数据库读取正常。"))
        pending = settings_payload(session)["apply_pending"]
        netease_url = str(get_value(session, DEFINITION_BY_KEY["backend.netease_api_base"]))
        driver = str(get_value(session, DEFINITION_BY_KEY["voice.driver"]) or "teamspeak").strip().lower()
    except Exception:
        return {
            "ready": False,
            "checks": [
                _check(
                    "backend",
                    "后端配置与数据库",
                    "error",
                    "无法读取数据库或运行配置。",
                    "检查数据目录权限、数据库状态，以及升级后是否保留原加密密钥。",
                    suggestions=[
                        "确认 data/ 目录具有读写权限且未被只读挂载。",
                        "如果是跨机迁移，确认原机器的 data/.cookie_key 或 TSBOT_COOKIE_KEY 环境变量已同步。",
                    ],
                )
            ],
        }
    try:
        ts_host = str(get_value(session, DEFINITION_BY_KEY["voice.ts3_host"]) or "")
        ts_port = int(get_value(session, DEFINITION_BY_KEY["voice.ts3_port"]) or 9987)
    except Exception:
        ts_host = ""
        ts_port = 9987
    try:
        cookie_row = session.get(Secret, "netease_cookie")
        has_netease_cookie = bool(cookie_row and getattr(cookie_row, "value", None))
    except Exception:
        has_netease_cookie = False
    if pending:
        checks.append(_check("pending", "配置应用", "warning", "有已保存但尚未应用的配置。", "点击「应用配置」后重新检查连接。"))
    if is_placeholder_cookie_key(settings.cookie_key):
        checks.append(
            _check(
                "encryption",
                "启动加密密钥",
                "warning",
                "仍在使用默认加密密钥。",
                "新部署会自动生成并持久化随机密钥；若为旧库升级，请在备份后按文档迁移密钥。",
                required=False,
            )
        )
    else:
        source_label = "自动持久化文件 (data/.cookie_key)" if get_cookie_key_source() == "auto_file" else "环境变量 (TSBOT_COOKIE_KEY)"
        checks.append(_check("encryption", "启动加密密钥", "success", f"已使用有效 256-bit 加密密钥（来源：{source_label}）。", required=False))
    voice_checks, music_check = await asyncio.gather(
        _voice_checks(voice, voice_config_revision(), driver=driver, ts_host=ts_host, ts_port=ts_port),
        _netease_check(netease_url, has_cookie=has_netease_cookie),
    )
    checks.extend(voice_checks)
    checks.append(music_check)
    checks.extend(_runtime_env_checks())
    return {
        "ready": all(item["status"] == "success" for item in checks if item["required"]),
        "driver": driver,
        "deployment_mode": detect_deployment_mode(),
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
        "radio": bool(getattr(settings, "radio_enabled", False)),
    }
    enabled_sources = [name for name, enabled in source_flags.items() if enabled]
    generated_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    lines = [
        "### NeteaseTSBot Sanitized Diagnostics Report",
        "",
        f"- **Version**: `v{APP_VERSION}`",
        f"- **Deployment Mode**: `{diag.get('deployment_mode', 'unknown')}`",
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

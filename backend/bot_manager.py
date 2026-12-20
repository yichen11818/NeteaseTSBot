"""Built-in dynamic multi-bot instance manager and streaming reverse-proxy gateway.

Enables TS3AudioBot-style WebUI multi-bot management (create / start / stop / restart /
delete isolated TS3, TS6, and Discord bot instances on the fly) inside single-container
All-in-One Docker deployments and Windows / Linux portable one-click bundles without
editing docker-compose files or mounting Docker sockets.

Architecture:
- Primary bot (`id = "default"`) stays untouched on its existing DB/logs/port (8009 / 50051).
- Extra bots live under `data/bots/<id>/{data,logs,tmp}` with isolated SQLite DBs,
  auto-persisted encryption keys, session cookies (`tsbot_admin_session_<id>`), and
  independent `voice-service` / `discord_voice` + `backend` child processes.
- Serves dynamic `/servers.json`, authenticated `/api/manager/*` lifecycle APIs, and
  streaming `/api/servers/<id>/*` reverse proxy (supporting SSE `/events` and uploads).
- When `TSBOT_MANAGER_SERVE_WEB=true` (portable mode), also serves `web/dist` static SPA
  and proxies `/api/*` to the default bot on a single port (8080).
"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hmac
import json
import logging
import os
from pathlib import Path
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import time
from typing import Any, AsyncIterator, Mapping
from urllib.parse import unquote

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
import httpx
from pydantic import BaseModel, Field

from .backup import (
    BackupError,
    MAX_BACKUP_ARCHIVE_BYTES,
    create_multi_backup_bytes,
    inspect_backup_bytes,
    restore_extra_bots_from_entries,
)


logger = logging.getLogger("tsbot.bot_manager")

BOT_ID_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
RESERVED_BOT_IDS = frozenset(
    {"default", "manager", "api", "assets", "s", "servers", "admin", "health", "healthz", "external"}
)
HOP_BY_HOP_HEADERS = frozenset(
    {
        "connection",
        "keep-alive",
        "proxy-authenticate",
        "proxy-authorization",
        "te",
        "trailers",
        "transfer-encoding",
        "upgrade",
        "host",
        "content-length",
    }
)
STATIC_EXTENSIONS = frozenset(
    {
        ".js", ".mjs", ".css", ".map", ".png", ".jpg", ".jpeg", ".gif", ".webp",
        ".svg", ".ico", ".woff", ".woff2", ".ttf", ".eot", ".json", ".webmanifest",
        ".txt", ".xml",
    }
)
TRUTHY = {"1", "true", "yes", "on"}
BASE_BACKEND_PORT = 8101
BASE_GRPC_PORT = 50101


def _is_truthy(val: str | None) -> bool:
    return (val or "").strip().lower() in TRUTHY


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def validate_bot_id(raw: str) -> str:
    bot_id = (raw or "").strip().lower()
    if not bot_id or len(bot_id) > 32 or not BOT_ID_RE.match(bot_id):
        raise ValueError("机器人 ID 仅支持小写字母开头，由小写字母、数字和短横线组成（1–32 字符）")
    if bot_id in RESERVED_BOT_IDS:
        raise ValueError(f"机器人 ID '{bot_id}' 为系统保留名称，请换一个")
    return bot_id


def slugify_bot_id(name: str, existing: set[str]) -> str:
    raw = re.sub(r"[^a-z0-9]+", "-", (name or "").strip().lower()).strip("-")
    if not raw or not raw[0].isalpha():
        raw = f"bot-{raw}" if raw else "bot"
    base = raw[:24].rstrip("-") or "bot"
    if base not in existing and base not in RESERVED_BOT_IDS and BOT_ID_RE.match(base):
        return base
    for idx in range(2, 999):
        cand = f"{base[:20].rstrip('-')}-{idx}"
        if cand not in existing and cand not in RESERVED_BOT_IDS and BOT_ID_RE.match(cand):
            return cand
    raise ValueError("无法自动生成可用机器人 ID，请手动指定")


def _port_is_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.15)
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            return False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        elif os.name != "nt":
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def _kill_process_tree(proc: subprocess.Popen[bytes] | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
    except OSError:
        pass
    try:
        proc.wait(timeout=4.0)
        return
    except subprocess.TimeoutExpired:
        pass
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        try:
            proc.kill()
        except OSError:
            pass


def _find_voice_binary(root: Path, explicit: str = "") -> Path | None:
    if explicit:
        p = Path(explicit)
        if p.is_file():
            return p
    exe = "voice-service.exe" if os.name == "nt" else "voice-service"
    candidates = [
        Path("/usr/local/bin/voice-service"),
        root / "bin" / exe,
        root / "voice-service" / "target" / "release" / exe,
    ]
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def clone_admin_credential_db(source_db: Path, target_db: Path) -> bool:
    """Copy hashed admin credential from default bot's SQLite DB into a newly created bot DB.

    Never reads or logs plaintext passwords. Sets `must_change_password = 0` so the admin
    can immediately sign in to the new bot using their existing password.
    """
    if not source_db.is_file():
        return False
    try:
        src = sqlite3.connect(f"file:{source_db.as_posix()}?mode=ro", uri=True, timeout=5.0)
        try:
            row = src.execute(
                "SELECT username, password_hash, created_at, updated_at FROM admin_credentials WHERE username = 'admin' LIMIT 1"
            ).fetchone()
        finally:
            src.close()
    except sqlite3.Error:
        return False

    if not row or not row[1]:
        return False

    target_db.parent.mkdir(parents=True, exist_ok=True)
    dst = sqlite3.connect(str(target_db), timeout=5.0)
    try:
        dst.execute(
            """
            CREATE TABLE IF NOT EXISTS admin_credentials (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username VARCHAR(64) NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                must_change_password BOOLEAN NOT NULL DEFAULT 0,
                created_at DATETIME,
                updated_at DATETIME
            )
            """
        )
        dst.execute(
            """
            INSERT OR REPLACE INTO admin_credentials
                (username, password_hash, must_change_password, created_at, updated_at)
            VALUES (?, ?, 0, ?, ?)
            """,
            (row[0], row[1], row[2], row[3]),
        )
        dst.commit()
        return True
    except sqlite3.Error:
        return False
    finally:
        dst.close()


@dataclass
class BotRecord:
    id: str
    name: str
    driver: str = "teamspeak"
    auto_start: bool = True
    backend_port: int = BASE_BACKEND_PORT
    grpc_port: int = BASE_GRPC_PORT
    created_at: str = field(default_factory=_utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> BotRecord:
        return cls(
            id=str(raw["id"]),
            name=str(raw.get("name") or raw["id"]),
            driver="discord" if str(raw.get("driver") or "").lower() == "discord" else "teamspeak",
            auto_start=bool(raw.get("auto_start", True)),
            backend_port=int(raw["backend_port"]),
            grpc_port=int(raw["grpc_port"]),
            created_at=str(raw.get("created_at") or _utc_now_iso()),
        )


@dataclass
class BotProcessState:
    desired_running: bool = False
    status: str = "stopped"  # stopped | starting | running | error
    last_error: str = ""
    voice_proc: subprocess.Popen[bytes] | None = None
    backend_proc: subprocess.Popen[bytes] | None = None
    restart_times: list[float] = field(default_factory=list)
    seed_env: dict[str, str] = field(default_factory=dict)


class CreateBotRequest(BaseModel):
    id: str = ""
    name: str = Field(..., min_length=1, max_length=64)
    driver: str = "teamspeak"
    auto_start: bool = True
    start_now: bool = True
    clone_admin_password: bool = True
    # Optional quick-connect fields (seeded into bot DB on first boot, never stored in registry.json)
    ts3_host: str = ""
    ts3_port: int | None = None
    ts3_nickname: str = ""
    ts3_channel_path: str = ""
    ts3_server_password: str = ""
    ts3_channel_password: str = ""
    discord_token: str = ""
    discord_guild_id: str = ""
    discord_voice_channel_id: str = ""


class UpdateBotRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=64)
    auto_start: bool | None = None


class BotManager:
    """Manages dynamic bot registry, per-bot isolated processes, and watchdog supervision."""

    def __init__(
        self,
        *,
        root: Path,
        data_dir: Path | None = None,
        default_backend_url: str = "http://127.0.0.1:8009",
        default_db_path: Path | None = None,
        default_logs_dir: Path | None = None,
        default_name: str = "主机器人",
        mode: str = "aio",
        max_bots: int = 20,
        voice_bin: str = "",
        python_exe: str | None = None,
        base_env: Mapping[str, str] | None = None,
    ) -> None:
        self.root = root.resolve()
        self.data_dir = (data_dir or (self.root / "data" / "bots")).resolve()
        self.registry_file = self.data_dir / "registry.json"
        self.default_backend_url = default_backend_url.rstrip("/")
        self.default_db_path = (default_db_path or (self.root / "data" / "tsbot.db")).resolve()
        self.default_logs_dir = (default_logs_dir or (self.root / "logs")).resolve()
        self.default_name = default_name
        self.mode = mode
        self.max_bots = max(1, min(max_bots, 50))
        self.voice_bin = voice_bin
        self.python_exe = python_exe or sys.executable
        self.base_env = dict(os.environ if base_env is None else base_env)

        self._records: dict[str, BotRecord] = {}
        self._states: dict[str, BotProcessState] = {}
        self._lock = asyncio.Lock()
        self._watchdog_task: asyncio.Task[None] | None = None
        self._stopping = False
        self._load_registry()

    def _load_registry(self) -> None:
        if not self.registry_file.is_file():
            return
        try:
            parsed = json.loads(self.registry_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, ValueError):
            logger.warning("Failed reading bot registry at %s; starting empty", self.registry_file)
            return
        if not isinstance(parsed, dict):
            return
        if isinstance(parsed.get("default_name"), str) and parsed["default_name"].strip():
            self.default_name = parsed["default_name"].strip()[:64]
        for entry in parsed.get("bots") or []:
            if not isinstance(entry, dict):
                continue
            try:
                rec = BotRecord.from_dict(entry)
                validate_bot_id(rec.id)
            except (KeyError, TypeError, ValueError):
                continue
            self._records[rec.id] = rec
            self._states[rec.id] = BotProcessState()

    def _save_registry(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        payload = {
            "default_name": self.default_name,
            "bots": [rec.to_dict() for rec in self._records.values()],
        }
        tmp = self.registry_file.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(self.registry_file)

    def _bot_dir(self, bot_id: str) -> Path:
        validate_bot_id(bot_id)
        candidate = (self.data_dir / bot_id).resolve()
        candidate.relative_to(self.data_dir)
        return candidate

    def _allocate_ports(self) -> tuple[int, int]:
        used_backend = {rec.backend_port for rec in self._records.values()} | {8008, 8009, 8080}
        used_grpc = {rec.grpc_port for rec in self._records.values()} | {50051}

        b_port = BASE_BACKEND_PORT
        while b_port in used_backend or not _port_is_free(b_port):
            b_port += 1
            if b_port > 8999:
                raise RuntimeError("没有可用的内部后端端口")

        g_port = BASE_GRPC_PORT
        while g_port in used_grpc or not _port_is_free(g_port):
            g_port += 1
            if g_port > 59999:
                raise RuntimeError("没有可用的内部 gRPC 端口")

        return b_port, g_port

    def _resolve_live_driver(self, bot_id: str, fallback: str) -> str:
        cfg_file = (
            self.default_logs_dir / "voice-service.json"
            if bot_id == "default"
            else self._bot_dir(bot_id) / "logs" / "voice-service.json"
        )
        if cfg_file.is_file():
            try:
                parsed = json.loads(cfg_file.read_text(encoding="utf-8"))
                if isinstance(parsed, dict):
                    drv = str(parsed.get("TSBOT_VOICE_DRIVER") or "").strip().lower()
                    if drv in {"teamspeak", "discord"}:
                        return drv
            except (OSError, json.JSONDecodeError, ValueError):
                pass
        return "discord" if fallback == "discord" else "teamspeak"

    def _build_bot_env(self, rec: BotRecord, seed_env: Mapping[str, str] | None = None) -> dict[str, str]:
        bot_dir = self._bot_dir(rec.id)
        data_sub = bot_dir / "data"
        logs_sub = bot_dir / "logs"
        tmp_sub = bot_dir / "tmp"
        for d in (data_sub, logs_sub, tmp_sub):
            d.mkdir(parents=True, exist_ok=True)

        env = dict(self.base_env)
        # Drop any single-instance overrides from parent env that shouldn't leak into new bots.
        for strip_key in (
            "TSBOT_COOKIE_KEY",
            "TSBOT_INITIAL_ADMIN_PASSWORD",
            "TSBOT_TS3_HOST",
            "TSBOT_TS3_PORT",
            "TSBOT_TS3_NICKNAME",
            "TSBOT_TS3_SERVER_PASSWORD",
            "TSBOT_TS3_CHANNEL_ID",
            "TSBOT_TS3_CHANNEL_PATH",
            "TSBOT_TS3_CHANNEL_PASSWORD",
            "TSBOT_TS3_IDENTITY",
            "TSBOT_TS3_IDENTITY_FILE",
            "TSBOT_DISCORD_TOKEN",
            "TSBOT_DISCORD_GUILD_ID",
            "TSBOT_DISCORD_VOICE_CHANNEL_ID",
            "TSBOT_DISCORD_TEXT_CHANNEL_ID",
        ):
            env.pop(strip_key, None)

        db_path = data_sub / "tsbot.db"
        cookie_suffix = rec.id.replace("-", "_")
        env["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
        env["TSBOT_HOST"] = "127.0.0.1"
        env["TSBOT_PORT"] = str(rec.backend_port)
        env["TSBOT_VOICE_GRPC_ADDR"] = f"127.0.0.1:{rec.grpc_port}"
        env["TSBOT_VOICE_CONFIG_FILE"] = str(logs_sub / "voice-service.json")
        env["TSBOT_VOICE_STATE_FILE"] = str(logs_sub / "voice_state.json")
        env["TSBOT_TS3_IDENTITY_FILE"] = str(logs_sub / "identity.json")
        env["TSBOT_LOG_FILE"] = str(logs_sub / "backend.log")
        env["TSBOT_INITIAL_PASSWORD_FILE"] = str(logs_sub / "initial-admin-password.txt")
        env["TSBOT_SESSION_COOKIE_NAME"] = f"tsbot_admin_session_{cookie_suffix}"
        env["TSBOT_WEB_APP_NAME"] = rec.name
        env["TSBOT_VOICE_DRIVER"] = self._resolve_live_driver(rec.id, rec.driver)
        env.setdefault("TSBOT_LOCAL_MUSIC_DIR", str(self.root / "music"))
        env.setdefault("PYTHONUTF8", "1")

        # Share built-in NetEase API automatically when active.
        if _is_truthy(self.base_env.get("TSBOT_ENABLE_NCM_API")) and not env.get("TSBOT_NETEASE_API_BASE"):
            ncm_port = (self.base_env.get("TSBOT_NCM_API_PORT") or "3000").strip() or "3000"
            env["TSBOT_NETEASE_API_BASE"] = f"http://127.0.0.1:{ncm_port}/"

        # Add root/bin to PATH for bundled ffmpeg & voice-service.
        bin_dir = self.root / "bin"
        if bin_dir.is_dir():
            sep = ";" if os.name == "nt" else ":"
            cur_path = env.get("PATH") or ""
            if str(bin_dir) not in cur_path:
                env["PATH"] = f"{bin_dir}{sep}{cur_path}" if cur_path else str(bin_dir)

        if seed_env:
            for k, v in seed_env.items():
                if v != "":
                    env[k] = v

        return env

    def _spawn_voice(self, rec: BotRecord, env: dict[str, str]) -> subprocess.Popen[bytes]:
        driver = self._resolve_live_driver(rec.id, rec.driver)
        env = dict(env)
        env["TSBOT_VOICE_DRIVER"] = driver
        grpc_addr = f"127.0.0.1:{rec.grpc_port}"
        if driver == "discord":
            cmd = [self.python_exe, "-m", "discord_voice", grpc_addr]
        else:
            vbin = _find_voice_binary(self.root, self.voice_bin)
            if vbin is None:
                raise RuntimeError("未找到 voice-service 可执行文件，无法启动 TeamSpeak 语音实例")
            cmd = [str(vbin), grpc_addr]
        return subprocess.Popen(cmd, env=env, cwd=str(self.root))

    def _spawn_backend(self, rec: BotRecord, env: dict[str, str]) -> subprocess.Popen[bytes]:
        cmd = [
            self.python_exe,
            "-m",
            "uvicorn",
            "backend.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(rec.backend_port),
        ]
        return subprocess.Popen(cmd, env=env, cwd=str(self.root))

    def get_servers_catalog(self) -> dict[str, list[dict[str, str]]]:
        if not self._records:
            return {"servers": []}
        servers = [{"id": "default", "name": self.default_name}]
        for rec in self._records.values():
            servers.append({"id": rec.id, "name": rec.name})
        return {"servers": servers}

    def resolve_upstream_url(self, bot_id: str) -> tuple[str | None, str]:
        if bot_id == "default":
            return self.default_backend_url, "ok"
        rec = self._records.get(bot_id)
        if rec is None:
            return None, "not_found"
        st = self._states.get(bot_id)
        if st is None or not st.desired_running or st.status == "stopped":
            return None, "stopped"
        return f"http://127.0.0.1:{rec.backend_port}", "ok"

    async def start_bot(self, bot_id: str) -> None:
        async with self._lock:
            rec = self._records.get(bot_id)
            if rec is None:
                raise HTTPException(status_code=404, detail=f"未找到机器人实例: {bot_id}")
            st = self._states.setdefault(bot_id, BotProcessState())
            if st.desired_running and st.backend_proc and st.backend_proc.poll() is None:
                return
            env = self._build_bot_env(rec, seed_env=st.seed_env)
            st.desired_running = True
            st.last_error = ""
            st.status = "starting"
            st.restart_times.clear()
            try:
                st.voice_proc = self._spawn_voice(rec, env)
                st.backend_proc = self._spawn_backend(rec, env)
                # Seed env is only needed for initial DB creation; wipe sensitive values from memory after spawn.
                st.seed_env = {}
            except Exception as exc:
                _kill_process_tree(st.voice_proc)
                _kill_process_tree(st.backend_proc)
                st.voice_proc = None
                st.backend_proc = None
                st.desired_running = False
                st.status = "error"
                st.last_error = str(exc)
                raise HTTPException(status_code=500, detail=f"启动机器人失败: {exc}") from exc

    async def stop_bot(self, bot_id: str) -> None:
        if bot_id == "default":
            raise HTTPException(status_code=400, detail="主机器人实例不可停止或删除")
        async with self._lock:
            if bot_id not in self._records:
                raise HTTPException(status_code=404, detail=f"未找到机器人实例: {bot_id}")
            st = self._states.setdefault(bot_id, BotProcessState())
            st.desired_running = False
            st.status = "stopped"
            st.last_error = ""
            vproc, bproc = st.voice_proc, st.backend_proc
            st.voice_proc = None
            st.backend_proc = None
        await asyncio.to_thread(_kill_process_tree, bproc)
        await asyncio.to_thread(_kill_process_tree, vproc)

    async def restart_bot(self, bot_id: str) -> None:
        if bot_id == "default":
            raise HTTPException(status_code=400, detail="请通过主机器人设置页应用配置以热重启主语音服务")
        await self.stop_bot(bot_id)
        await self.start_bot(bot_id)

    async def create_bot(self, req: CreateBotRequest) -> dict[str, Any]:
        async with self._lock:
            if len(self._records) >= self.max_bots:
                raise HTTPException(status_code=400, detail=f"已达到最大托管机器人数量上限（{self.max_bots}）")

            name = req.name.strip()
            if not name:
                raise HTTPException(status_code=400, detail="机器人名称不能为空")

            try:
                bot_id = (
                    validate_bot_id(req.id)
                    if req.id.strip()
                    else slugify_bot_id(name, set(self._records.keys()))
                )
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc

            if bot_id in self._records:
                raise HTTPException(status_code=409, detail=f"机器人 ID '{bot_id}' 已存在")

            driver = "discord" if (req.driver or "").strip().lower() == "discord" else "teamspeak"
            try:
                backend_port, grpc_port = self._allocate_ports()
            except RuntimeError as exc:
                raise HTTPException(status_code=503, detail=str(exc)) from exc

            rec = BotRecord(
                id=bot_id,
                name=name,
                driver=driver,
                auto_start=bool(req.auto_start),
                backend_port=backend_port,
                grpc_port=grpc_port,
            )

            bot_dir = self._bot_dir(bot_id)
            (bot_dir / "data").mkdir(parents=True, exist_ok=True)
            (bot_dir / "logs").mkdir(parents=True, exist_ok=True)
            (bot_dir / "tmp").mkdir(parents=True, exist_ok=True)

            cloned_password = False
            if req.clone_admin_password:
                cloned_password = clone_admin_credential_db(
                    self.default_db_path,
                    bot_dir / "data" / "tsbot.db",
                )

            seed_env: dict[str, str] = {"TSBOT_VOICE_DRIVER": driver}
            if req.ts3_host.strip():
                seed_env["TSBOT_TS3_HOST"] = req.ts3_host.strip()
            if req.ts3_port is not None and 1 <= int(req.ts3_port) <= 65535:
                seed_env["TSBOT_TS3_PORT"] = str(int(req.ts3_port))
            if req.ts3_nickname.strip():
                seed_env["TSBOT_TS3_NICKNAME"] = req.ts3_nickname.strip()
            if req.ts3_channel_path.strip():
                seed_env["TSBOT_TS3_CHANNEL_PATH"] = req.ts3_channel_path.strip()
            if req.ts3_server_password:
                seed_env["TSBOT_TS3_SERVER_PASSWORD"] = req.ts3_server_password
            if req.ts3_channel_password:
                seed_env["TSBOT_TS3_CHANNEL_PASSWORD"] = req.ts3_channel_password
            if req.discord_token.strip():
                seed_env["TSBOT_DISCORD_TOKEN"] = req.discord_token.strip()
            if req.discord_guild_id.strip():
                seed_env["TSBOT_DISCORD_GUILD_ID"] = req.discord_guild_id.strip()
            if req.discord_voice_channel_id.strip():
                seed_env["TSBOT_DISCORD_VOICE_CHANNEL_ID"] = req.discord_voice_channel_id.strip()

            self._records[bot_id] = rec
            self._states[bot_id] = BotProcessState(seed_env=seed_env)
            self._save_registry()

        if req.start_now:
            await self.start_bot(bot_id)

        return {
            "ok": True,
            "bot": await self.inspect_bot(bot_id),
            "cloned_admin_password": cloned_password,
            "servers": self.get_servers_catalog()["servers"],
        }

    async def update_bot(self, bot_id: str, req: UpdateBotRequest) -> dict[str, Any]:
        async with self._lock:
            if bot_id == "default":
                if req.name is not None and req.name.strip():
                    self.default_name = req.name.strip()[:64]
                    self._save_registry()
                return {"ok": True, "bot": await self.inspect_bot("default")}

            rec = self._records.get(bot_id)
            if rec is None:
                raise HTTPException(status_code=404, detail=f"未找到机器人实例: {bot_id}")
            if req.name is not None and req.name.strip():
                rec.name = req.name.strip()[:64]
            if req.auto_start is not None:
                rec.auto_start = bool(req.auto_start)
            self._save_registry()
        return {"ok": True, "bot": await self.inspect_bot(bot_id)}

    async def delete_bot(self, bot_id: str, *, purge_data: bool = False) -> dict[str, Any]:
        if bot_id == "default":
            raise HTTPException(status_code=400, detail="主机器人实例不可删除")
        await self.stop_bot(bot_id)
        async with self._lock:
            if bot_id not in self._records:
                raise HTTPException(status_code=404, detail=f"未找到机器人实例: {bot_id}")
            self._records.pop(bot_id, None)
            self._states.pop(bot_id, None)
            self._save_registry()
        if purge_data:
            bot_dir = self._bot_dir(bot_id)
            if bot_dir.exists():
                await asyncio.to_thread(shutil.rmtree, bot_dir, True)
        return {
            "ok": True,
            "deleted": bot_id,
            "purged": purge_data,
            "servers": self.get_servers_catalog()["servers"],
        }

    async def _probe_voice_status(self, backend_url: str) -> dict[str, Any] | None:
        try:
            async with httpx.AsyncClient(timeout=1.5) as client:
                r = await client.get(f"{backend_url}/voice/status")
                if r.status_code == 200:
                    data = r.json()
                    if isinstance(data, dict):
                        return data
        except Exception:
            pass
        return None

    async def inspect_bot(self, bot_id: str) -> dict[str, Any]:
        multi_active = len(self._records) > 0
        if bot_id == "default":
            live = await self._probe_voice_status(self.default_backend_url)
            driver = self._resolve_live_driver("default", self.base_env.get("TSBOT_VOICE_DRIVER", "teamspeak"))
            return {
                "id": "default",
                "name": self.default_name,
                "is_default": True,
                "driver": driver,
                "auto_start": True,
                "status": "running" if live is not None else "starting",
                "last_error": "",
                "backend_port": int(self.default_backend_url.rsplit(":", 1)[-1]) if ":" in self.default_backend_url else 8009,
                "grpc_port": 50051,
                "teamspeak_connected": bool(live.get("teamspeak_connected")) if live else False,
                "playback_state": str(live.get("state") or "STATE_IDLE") if live else "OFFLINE",
                "now_playing_title": str(live.get("now_playing_title") or "") if live else "",
                "console_url": "/s/default/search" if multi_active else "/search",
            }

        rec = self._records.get(bot_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"未找到机器人实例: {bot_id}")
        st = self._states.get(bot_id) or BotProcessState()
        live = None
        if st.desired_running and st.backend_proc and st.backend_proc.poll() is None:
            live = await self._probe_voice_status(f"http://127.0.0.1:{rec.backend_port}")
            if live is not None:
                st.status = "running"
        driver = self._resolve_live_driver(rec.id, rec.driver)
        return {
            "id": rec.id,
            "name": rec.name,
            "is_default": False,
            "driver": driver,
            "auto_start": rec.auto_start,
            "status": st.status,
            "last_error": st.last_error,
            "backend_port": rec.backend_port,
            "grpc_port": rec.grpc_port,
            "created_at": rec.created_at,
            "teamspeak_connected": bool(live.get("teamspeak_connected")) if live else False,
            "playback_state": str(live.get("state") or "STATE_IDLE") if live else "OFFLINE",
            "now_playing_title": str(live.get("now_playing_title") or "") if live else "",
            "console_url": f"/s/{rec.id}/search",
        }

    async def list_bots(self) -> list[dict[str, Any]]:
        ids = ["default", *self._records.keys()]
        return list(await asyncio.gather(*(self.inspect_bot(bid) for bid in ids)))

    async def start_auto_bots(self) -> None:
        self._stopping = False
        for rec in list(self._records.values()):
            if rec.auto_start:
                try:
                    await self.start_bot(rec.id)
                except Exception as exc:
                    logger.warning("Auto-start failed for bot %s: %s", rec.id, exc)
        if self._watchdog_task is None or self._watchdog_task.done():
            self._watchdog_task = asyncio.create_task(self._watchdog_loop())

    async def shutdown(self) -> None:
        self._stopping = True
        if self._watchdog_task is not None:
            self._watchdog_task.cancel()
            try:
                await self._watchdog_task
            except asyncio.CancelledError:
                pass
            self._watchdog_task = None
        for bot_id in list(self._records.keys()):
            try:
                await self.stop_bot(bot_id)
            except Exception:
                pass

    async def _watchdog_loop(self) -> None:
        while not self._stopping:
            try:
                await asyncio.sleep(1.5)
                for bot_id, rec in list(self._records.items()):
                    st = self._states.get(bot_id)
                    if st is None or not st.desired_running:
                        continue
                    v_dead = st.voice_proc is not None and st.voice_proc.poll() is not None
                    b_dead = st.backend_proc is not None and st.backend_proc.poll() is not None
                    if not (v_dead or b_dead):
                        continue

                    now = time.monotonic()
                    st.restart_times = [t for t in st.restart_times if now - t < 60.0]
                    st.restart_times.append(now)
                    if len(st.restart_times) > 5:
                        st.desired_running = False
                        st.status = "error"
                        st.last_error = "子进程 60 秒内连续异常退出超过 5 次，已暂停自动拉起，请检查该实例日志。"
                        _kill_process_tree(st.voice_proc)
                        _kill_process_tree(st.backend_proc)
                        st.voice_proc = None
                        st.backend_proc = None
                        continue

                    env = self._build_bot_env(rec)
                    try:
                        if v_dead:
                            st.voice_proc = self._spawn_voice(rec, env)
                        if b_dead:
                            st.backend_proc = self._spawn_backend(rec, env)
                            st.status = "starting"
                    except Exception as exc:
                        st.last_error = str(exc)
            except asyncio.CancelledError:
                return
            except Exception as exc:
                logger.debug("watchdog loop error: %s", exc)


async def _fetch_default_auth_status(default_backend_url: str, cookie_header: str) -> dict[str, Any]:
    headers: dict[str, str] = {}
    if cookie_header:
        headers["Cookie"] = cookie_header
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{default_backend_url}/auth/status", headers=headers)
            if r.status_code == 200:
                data = r.json()
                if isinstance(data, dict):
                    return data
    except Exception:
        pass
    return {"authenticated": False, "must_change_password": False}


async def _require_manager_admin(
    request: Request,
    default_backend_url: str,
    *,
    require_csrf: bool = False,
) -> dict[str, Any]:
    auth = await _fetch_default_auth_status(default_backend_url, request.headers.get("cookie") or "")
    if not auth.get("authenticated"):
        raise HTTPException(status_code=401, detail="请先登录主机器人管理员账号后再管理机器人实例")
    if auth.get("must_change_password"):
        raise HTTPException(status_code=403, detail="请先修改主机器人默认管理员密码")
    if require_csrf:
        expected = str(auth.get("csrf_token") or "")
        provided = (request.headers.get("x-csrf-token") or "").strip()
        if not expected or not provided or not hmac.compare_digest(expected, provided):
            raise HTTPException(status_code=403, detail="CSRF 校验失败，请刷新页面后重试")
    return auth


def _dynamic_hop_by_hop(connection_values: list[str]) -> set[str]:
    extra: set[str] = set()
    for val in connection_values:
        for token in str(val or "").split(","):
            name = token.strip().lower()
            if name:
                extra.add(name)
    return extra


async def _proxy_http_request(request: Request, upstream_base: str, subpath: str) -> Response:
    norm_sub = "/" + subpath.lstrip("/") if subpath else "/"
    target_url = f"{upstream_base.rstrip('/')}{norm_sub}"
    if request.url.query:
        target_url = f"{target_url}?{request.url.query}"

    req_hop = HOP_BY_HOP_HEADERS | _dynamic_hop_by_hop(request.headers.getlist("connection"))
    out_headers = {
        k: v
        for k, v in request.headers.items()
        if k.lower() not in req_hop
    }
    # Since responses are streamed via aiter_raw(), never let httpx silently inject
    # Accept-Encoding: gzip/deflate when the downstream caller did not advertise support.
    if not any(k.lower() == "accept-encoding" for k in out_headers):
        out_headers["Accept-Encoding"] = "identity"
    out_headers["X-Forwarded-For"] = request.client.host if request.client else "127.0.0.1"
    out_headers["X-Forwarded-Proto"] = request.url.scheme

    is_sse = norm_sub.rstrip("/") == "/events"
    timeout = httpx.Timeout(connect=10.0, read=None if is_sse else 300.0, write=300.0, pool=10.0)

    client = httpx.AsyncClient(timeout=timeout, follow_redirects=False)

    async def body_iter() -> AsyncIterator[bytes]:
        async for chunk in request.stream():
            if chunk:
                yield chunk

    try:
        req = client.build_request(
            method=request.method,
            url=target_url,
            headers=out_headers,
            content=body_iter() if request.method not in {"GET", "HEAD"} else None,
        )
        upstream = await client.send(req, stream=True)
    except httpx.HTTPError as exc:
        await client.aclose()
        return JSONResponse(
            status_code=502,
            content={"detail": f"无法连接到目标机器人后端（{type(exc).__name__}）"},
        )

    resp_hop = HOP_BY_HOP_HEADERS | _dynamic_hop_by_hop(upstream.headers.get_list("connection"))
    resp_headers: list[tuple[str, str]] = []
    seen_resp_names: set[str] = set()
    for k, v in upstream.headers.multi_items():
        low = k.lower()
        if low in resp_hop:
            continue
        resp_headers.append((k, v))
        seen_resp_names.add(low)
    if is_sse:
        if "x-accel-buffering" not in seen_resp_names:
            resp_headers.append(("X-Accel-Buffering", "no"))
        if "cache-control" not in seen_resp_names:
            resp_headers.append(("Cache-Control", "no-cache"))

    async def stream_response() -> AsyncIterator[bytes]:
        try:
            # Keep the upstream Content-Encoding header consistent with the bytes we stream.
            async for chunk in upstream.aiter_raw():
                yield chunk
        finally:
            await upstream.aclose()
            await client.aclose()

    response = StreamingResponse(
        stream_response(),
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type"),
    )
    for k, v in resp_headers:
        if k.lower() == "content-type":
            continue
        response.headers.append(k, v)
    return response


def _safe_static_file(dist_root: Path, url_path: str) -> Path | None:
    rel = unquote(url_path).lstrip("/")
    if not rel or rel.endswith("/") or "\x00" in rel or "\\" in rel:
        return None
    try:
        cand = (dist_root / rel).resolve()
        cand.relative_to(dist_root)
    except (OSError, ValueError):
        return None
    return cand


def create_manager_app(
    *,
    manager: BotManager | None = None,
    serve_web: bool | None = None,
    web_dist_dir: Path | str | None = None,
) -> FastAPI:
    repo_root = Path(os.getenv("TSBOT_MANAGER_ROOT") or Path(__file__).resolve().parent.parent).resolve()
    mgr = manager or BotManager(
        root=repo_root,
        data_dir=Path(os.getenv("TSBOT_MANAGER_DATA_DIR") or (repo_root / "data" / "bots")),
        default_backend_url=os.getenv("TSBOT_MANAGER_DEFAULT_BACKEND") or "http://127.0.0.1:8009",
        default_db_path=Path(os.getenv("TSBOT_MANAGER_DEFAULT_DB") or (repo_root / "data" / "tsbot.db")),
        default_logs_dir=Path(os.getenv("TSBOT_MANAGER_DEFAULT_LOGS") or (repo_root / "logs")),
        default_name=os.getenv("TSBOT_MANAGER_DEFAULT_NAME") or "主机器人",
        mode=os.getenv("TSBOT_MANAGER_MODE") or "aio",
        max_bots=int(os.getenv("TSBOT_MANAGER_MAX_BOTS") or "20"),
        voice_bin=os.getenv("TSBOT_MANAGER_VOICE_BIN") or "",
    )
    should_serve_web = _is_truthy(os.getenv("TSBOT_MANAGER_SERVE_WEB")) if serve_web is None else serve_web
    dist_root = Path(
        web_dist_dir
        or os.getenv("TSBOT_WEB_DIST_DIR")
        or (repo_root / "web" / "dist")
    ).resolve()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        await mgr.start_auto_bots()
        try:
            yield
        finally:
            await mgr.shutdown()

    api = FastAPI(title="TSBot Bot Instance Manager", lifespan=lifespan)
    api.state.manager = mgr

    @api.get("/servers.json")
    async def servers_catalog() -> JSONResponse:
        return JSONResponse(
            content=mgr.get_servers_catalog(),
            headers={"Cache-Control": "no-store"},
        )

    @api.get("/api/manager/capabilities")
    async def manager_capabilities() -> dict[str, Any]:
        return {
            "enabled": True,
            "mode": mgr.mode,
            "bot_count": 1 + len(mgr._records),
            "max_bots": mgr.max_bots,
        }

    @api.get("/api/manager/auth")
    async def manager_auth(request: Request) -> dict[str, Any]:
        return await _fetch_default_auth_status(mgr.default_backend_url, request.headers.get("cookie") or "")

    @api.get("/api/manager/bots")
    async def manager_list_bots(request: Request) -> dict[str, Any]:
        await _require_manager_admin(request, mgr.default_backend_url, require_csrf=False)
        return {
            "mode": mgr.mode,
            "max_bots": mgr.max_bots,
            "bots": await mgr.list_bots(),
            "servers": mgr.get_servers_catalog()["servers"],
        }

    @api.post("/api/manager/bots")
    async def manager_create_bot(req: CreateBotRequest, request: Request) -> dict[str, Any]:
        await _require_manager_admin(request, mgr.default_backend_url, require_csrf=True)
        return await mgr.create_bot(req)

    @api.patch("/api/manager/bots/{bot_id}")
    @api.put("/api/manager/bots/{bot_id}")
    async def manager_update_bot(bot_id: str, req: UpdateBotRequest, request: Request) -> dict[str, Any]:
        await _require_manager_admin(request, mgr.default_backend_url, require_csrf=True)
        return await mgr.update_bot(bot_id, req)

    @api.post("/api/manager/bots/{bot_id}/start")
    async def manager_start_bot(bot_id: str, request: Request) -> dict[str, Any]:
        await _require_manager_admin(request, mgr.default_backend_url, require_csrf=True)
        await mgr.start_bot(bot_id)
        return {"ok": True, "bot": await mgr.inspect_bot(bot_id)}

    @api.post("/api/manager/bots/{bot_id}/stop")
    async def manager_stop_bot(bot_id: str, request: Request) -> dict[str, Any]:
        await _require_manager_admin(request, mgr.default_backend_url, require_csrf=True)
        await mgr.stop_bot(bot_id)
        return {"ok": True, "bot": await mgr.inspect_bot(bot_id)}

    @api.post("/api/manager/bots/{bot_id}/restart")
    async def manager_restart_bot(bot_id: str, request: Request) -> dict[str, Any]:
        await _require_manager_admin(request, mgr.default_backend_url, require_csrf=True)
        await mgr.restart_bot(bot_id)
        return {"ok": True, "bot": await mgr.inspect_bot(bot_id)}

    @api.delete("/api/manager/bots/{bot_id}")
    async def manager_delete_bot(bot_id: str, request: Request, purge_data: bool = False) -> dict[str, Any]:
        await _require_manager_admin(request, mgr.default_backend_url, require_csrf=True)
        return await mgr.delete_bot(bot_id, purge_data=purge_data)

    async def _read_manager_backup_body(request: Request) -> bytes:
        chunks: list[bytes] = []
        total = 0
        async for chunk in request.stream():
            if not chunk:
                continue
            total += len(chunk)
            if total > MAX_BACKUP_ARCHIVE_BYTES:
                raise HTTPException(
                    status_code=413,
                    detail=f"备份文件过大，超过上限 {MAX_BACKUP_ARCHIVE_BYTES // (1024 * 1024)} MiB",
                )
            chunks.append(chunk)
        return b"".join(chunks)

    @api.get("/api/manager/backup/export")
    async def manager_backup_export(request: Request, include_secrets: bool = True) -> Response:
        await _require_manager_admin(request, mgr.default_backend_url, require_csrf=False)
        records = [rec.to_dict() for rec in mgr._records.values()]
        try:
            zip_bytes, _manifest = await asyncio.to_thread(
                create_multi_backup_bytes,
                default_db_path=mgr.default_db_path,
                default_logs_dir=mgr.default_logs_dir,
                default_name=mgr.default_name,
                bots_data_dir=mgr.data_dir,
                bot_records=records,
                include_secrets=include_secrets,
            )
        except BackupError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        suffix = "full" if include_secrets else "sanitized"
        filename = f"tsbot-multibot-backup-{suffix}-{stamp}.zip"
        return Response(
            content=zip_bytes,
            media_type="application/zip",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Cache-Control": "no-store",
            },
        )

    @api.post("/api/manager/backup/inspect")
    async def manager_backup_inspect(request: Request) -> dict[str, Any]:
        await _require_manager_admin(request, mgr.default_backend_url, require_csrf=True)
        raw = await _read_manager_backup_body(request)
        try:
            info = await asyncio.to_thread(inspect_backup_bytes, raw)
        except BackupError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        info.pop("_entries", None)
        return info

    @api.post("/api/manager/backup/restore")
    async def manager_backup_restore(request: Request) -> dict[str, Any]:
        await _require_manager_admin(request, mgr.default_backend_url, require_csrf=True)
        raw = await _read_manager_backup_body(request)
        try:
            inspected = await asyncio.to_thread(inspect_backup_bytes, raw)
        except BackupError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        entries = inspected["_entries"]
        include_secrets = bool(inspected["include_secrets"])

        # 1. Stop all currently running extra bots before modifying their data files.
        for bid in list(mgr._records.keys()):
            try:
                await mgr.stop_bot(bid)
            except Exception:
                pass

        # 2. Delegate primary restore to the running default backend so its in-memory config reloads cleanly.
        forward_headers: dict[str, str] = {"Content-Type": "application/zip"}
        if request.headers.get("cookie"):
            forward_headers["Cookie"] = request.headers["cookie"]
        if request.headers.get("x-csrf-token"):
            forward_headers["X-CSRF-Token"] = request.headers["x-csrf-token"]
        async with httpx.AsyncClient(timeout=120.0) as client:
            primary_resp = await client.post(
                f"{mgr.default_backend_url}/admin/backup/restore",
                content=raw,
                headers=forward_headers,
            )
        if primary_resp.status_code >= 400:
            try:
                detail = primary_resp.json().get("detail") or primary_resp.text
            except Exception:
                detail = primary_resp.text or f"HTTP {primary_resp.status_code}"
            raise HTTPException(status_code=primary_resp.status_code, detail=f"主机器人恢复失败：{detail}")
        primary_result = primary_resp.json()

        # 3. Restore extra managed bots (registry + per-bot DB/keys/assets/logs) and reload.
        restored_extra_bots: list[str] = []
        if inspected.get("has_extra_bots"):
            restored_extra_bots = await asyncio.to_thread(
                restore_extra_bots_from_entries,
                entries,
                bots_data_dir=mgr.data_dir,
                include_secrets=include_secrets,
            )
            mgr._load_registry()
            await mgr.start_auto_bots()

        return {
            "ok": True,
            "scope": "multi" if inspected.get("has_extra_bots") else "single",
            "include_secrets": include_secrets,
            "restored_extra_bots": restored_extra_bots,
            "primary_restore": primary_result,
            "pre_restore_backup": primary_result.get("pre_restore_backup", ""),
            "relogin_required": bool(primary_result.get("relogin_required", include_secrets)),
            "restart_recommended": bool(primary_result.get("restart_recommended", include_secrets)),
            "warnings": primary_result.get("warnings") or [],
            "servers": mgr.get_servers_catalog()["servers"],
        }

    @api.api_route(
        "/api/servers/{bot_id}/{rest:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
    )
    async def proxy_server_api(bot_id: str, rest: str, request: Request) -> Response:
        upstream, state = mgr.resolve_upstream_url(bot_id)
        if upstream is None:
            if state == "not_found":
                return JSONResponse(status_code=404, content={"detail": f"未找到机器人实例: {bot_id}"})
            return JSONResponse(status_code=503, content={"detail": f"机器人实例 '{bot_id}' 当前已停止，请在实例管理中启动"})
        return await _proxy_http_request(request, upstream, rest)

    if should_serve_web:
        @api.api_route(
            "/api/{rest:path}",
            methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
        )
        async def proxy_default_api(rest: str, request: Request) -> Response:
            return await _proxy_http_request(request, mgr.default_backend_url, rest)

        @api.api_route(
            "/external/{rest:path}",
            methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
        )
        async def proxy_default_external(rest: str, request: Request) -> Response:
            return await _proxy_http_request(request, mgr.default_backend_url, f"external/{rest}")

        @api.api_route("/{full_path:path}", methods=["GET", "HEAD"])
        async def serve_spa(full_path: str) -> Response:
            index_file = dist_root / "index.html"
            if not index_file.is_file():
                return PlainTextResponse("Web UI build not found", status_code=404)
            url_path = "/" + full_path.lstrip("/")
            candidate = _safe_static_file(dist_root, url_path)
            if candidate is not None and candidate.is_file():
                headers: dict[str, str] = {}
                if url_path.startswith("/assets/"):
                    headers["Cache-Control"] = "public, max-age=31536000, immutable"
                elif candidate.name in {"index.html", "sw.js", "manifest.webmanifest"}:
                    headers["Cache-Control"] = "no-cache"
                return FileResponse(candidate, headers=headers)
            suffix = Path(unquote(url_path)).suffix.lower()
            if url_path.startswith("/assets/") or suffix in STATIC_EXTENSIONS:
                return PlainTextResponse("Not Found", status_code=404)
            return FileResponse(index_file, headers={"Cache-Control": "no-cache"})

    return api


app = create_manager_app()

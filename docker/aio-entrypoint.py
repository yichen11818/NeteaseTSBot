#!/usr/bin/env python3
"""Lightweight PID 1 process supervisor for the NeteaseTSBot All-in-One container.

Supervises:
- voice-service (Rust TS3/TS6) or discord_voice (Python Discord DAVE) on loopback 127.0.0.1:50051
- FastAPI backend on TSBOT_HOST:TSBOT_PORT (default 127.0.0.1:8009)
- Nginx web console + /api reverse proxy on port 8080
- Optional NetEase Cloud Music API (@mf-creations/neteasecloudmusicapi) on 127.0.0.1:3000
  when TSBOT_ENABLE_NCM_API=true (with inherited proxy env vars cleared).
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
from typing import Mapping

PROXY_ENV_VARS = (
    "http_proxy",
    "https_proxy",
    "no_proxy",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "NO_PROXY",
)

NCM_API_ENTRY = "/opt/ncm-api/node_modules/@mf-creations/neteasecloudmusicapi/app.js"
TRUTHY = {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class ServiceSpec:
    name: str
    cmd: tuple[str, ...]
    env: dict[str, str]
    critical: bool = True


def _is_truthy(val: str | None) -> bool:
    return (val or "").strip().lower() in TRUTHY


def resolve_voice_driver(env: Mapping[str, str]) -> str:
    """Resolve active voice driver from shared voice-service.json if present, else env."""
    cfg_path = Path(env.get("TSBOT_VOICE_CONFIG_FILE") or "/app/logs/voice-service.json")
    if cfg_path.is_file():
        try:
            parsed = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                file_driver = str(parsed.get("TSBOT_VOICE_DRIVER") or "").strip().lower()
                if file_driver in {"teamspeak", "discord"}:
                    return file_driver
        except (OSError, json.JSONDecodeError, ValueError):
            pass
    raw = str(env.get("TSBOT_VOICE_DRIVER") or "teamspeak").strip().lower()
    return "discord" if raw == "discord" else "teamspeak"


def build_service_specs(env: Mapping[str, str] | None = None) -> list[ServiceSpec]:
    base_env = dict(os.environ if env is None else env)
    driver = resolve_voice_driver(base_env)
    host = (base_env.get("TSBOT_HOST") or "127.0.0.1").strip() or "127.0.0.1"
    port = (base_env.get("TSBOT_PORT") or "8009").strip() or "8009"
    grpc_addr = (base_env.get("TSBOT_VOICE_GRPC_ADDR") or "127.0.0.1:50051").strip() or "127.0.0.1:50051"

    specs: list[ServiceSpec] = []

    if _is_truthy(base_env.get("TSBOT_ENABLE_NCM_API")):
        ncm_env = {k: v for k, v in base_env.items() if k not in PROXY_ENV_VARS}
        ncm_port = (base_env.get("TSBOT_NCM_API_PORT") or "3000").strip() or "3000"
        ncm_env["HOST"] = "127.0.0.1"
        ncm_env["PORT"] = ncm_port
        if _is_truthy(base_env.get("TSBOT_NETEASE_RANDOM_CN_IP")) and not ncm_env.get("ENABLE_RANDOM_CN_IP"):
            ncm_env["ENABLE_RANDOM_CN_IP"] = "true"
        specs.append(
            ServiceSpec(
                name="ncm-api",
                cmd=("node", NCM_API_ENTRY),
                env=ncm_env,
                critical=False,
            )
        )

    voice_env = dict(base_env)
    voice_env["TSBOT_VOICE_DRIVER"] = driver
    if driver == "discord":
        voice_cmd = (sys.executable, "-m", "discord_voice", grpc_addr)
    else:
        voice_cmd = ("/usr/local/bin/voice-service", grpc_addr)
    specs.append(ServiceSpec(name="voice-service", cmd=voice_cmd, env=voice_env, critical=True))

    backend_env = dict(base_env)
    backend_env["TSBOT_HOST"] = host
    backend_env["TSBOT_PORT"] = port
    backend_env["TSBOT_VOICE_GRPC_ADDR"] = grpc_addr
    specs.append(
        ServiceSpec(
            name="backend",
            cmd=(sys.executable, "-m", "uvicorn", "backend.main:app", "--host", host, "--port", port),
            env=backend_env,
            critical=True,
        )
    )

    manager_port = (base_env.get("TSBOT_MANAGER_PORT") or "8008").strip() or "8008"
    manager_env = dict(base_env)
    manager_env["TSBOT_MANAGER_MODE"] = "aio"
    manager_env["TSBOT_MANAGER_ROOT"] = "/app"
    manager_env["TSBOT_MANAGER_DEFAULT_BACKEND"] = f"http://127.0.0.1:{port}"
    manager_env["TSBOT_MANAGER_SERVE_WEB"] = "false"
    specs.append(
        ServiceSpec(
            name="bot-manager",
            cmd=(sys.executable, "-m", "uvicorn", "backend.bot_manager:app", "--host", "127.0.0.1", "--port", manager_port),
            env=manager_env,
            critical=False,
        )
    )

    specs.append(
        ServiceSpec(
            name="nginx",
            cmd=("nginx", "-g", "daemon off;"),
            env=dict(base_env),
            critical=True,
        )
    )
    return specs


def _log(msg: str) -> None:
    print(f"[aio-supervisor] {msg}", flush=True)


def run_supervisor() -> int:
    for d in ("/app/data", "/app/logs", "/app/music", "/app/tmp"):
        Path(d).mkdir(parents=True, exist_ok=True)

    specs = build_service_specs()
    procs: dict[str, subprocess.Popen[bytes]] = {}
    restart_counts: dict[str, list[float]] = {s.name: [] for s in specs}
    stopping = False

    def handle_signal(signum: int, _frame: object) -> None:
        nonlocal stopping
        if not stopping:
            _log(f"Received signal {signum}; shutting down all services...")
            stopping = True

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    def start_one(spec: ServiceSpec) -> None:
        _log(f"Starting {spec.name}: {' '.join(spec.cmd)}")
        procs[spec.name] = subprocess.Popen(spec.cmd, env=spec.env)

    for spec in specs:
        start_one(spec)

    exit_code = 0
    try:
        while not stopping:
            for spec in specs:
                proc = procs.get(spec.name)
                if proc is None:
                    continue
                rc = proc.poll()
                if rc is None:
                    continue
                if stopping:
                    break
                now = time.monotonic()
                recent = [t for t in restart_counts[spec.name] if now - t < 60.0]
                recent.append(now)
                restart_counts[spec.name] = recent
                _log(f"Service {spec.name} exited with code {rc} (restarts in last 60s: {len(recent)})")
                if spec.critical and len(recent) > 5:
                    _log(f"Critical service {spec.name} exceeded restart budget; exiting container.")
                    stopping = True
                    exit_code = rc if rc != 0 else 1
                    break
                time.sleep(min(5.0, float(len(recent))))
                if not stopping:
                    # Re-check driver on voice-service restart in case user switched in Web UI
                    if spec.name == "voice-service":
                        refreshed = next(s for s in build_service_specs() if s.name == "voice-service")
                        start_one(refreshed)
                    else:
                        start_one(spec)
            time.sleep(0.5)
    finally:
        for name, proc in list(procs.items()):
            if proc.poll() is None:
                _log(f"Terminating {name} (pid={proc.pid})")
                try:
                    proc.terminate()
                except OSError:
                    pass
        deadline = time.monotonic() + 8.0
        for name, proc in list(procs.items()):
            remaining = max(0.0, deadline - time.monotonic())
            try:
                proc.wait(timeout=remaining)
            except subprocess.TimeoutExpired:
                _log(f"Force-killing {name} (pid={proc.pid})")
                try:
                    proc.kill()
                except OSError:
                    pass
    return exit_code


if __name__ == "__main__":
    raise SystemExit(run_supervisor())

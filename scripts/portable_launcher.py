#!/usr/bin/env python3
"""Cross-platform portable launcher for NeteaseTSBot one-click bundles (Windows & Linux).

Supervises on localhost without requiring Docker or Nginx:
- Optional built-in NetEase Cloud Music API (`@mf-creations/neteasecloudmusicapi`)
  when bundled under `runtime/node` + `runtime/ncm-api` (Full edition)
- Native Rust `voice-service` (TS3/TS6) or `discord_voice` (Discord DAVE E2EE)
- FastAPI backend + Vue 3 Web UI on a single port (`backend.standalone_app:app`, default :8080)
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
from typing import Mapping
import urllib.error
import urllib.request
import webbrowser


PROXY_ENV_VARS = (
    "http_proxy",
    "https_proxy",
    "no_proxy",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "NO_PROXY",
)
TRUTHY = {"1", "true", "yes", "on"}
FALSY = {"0", "false", "no", "off"}
NCM_API_RELATIVE_ENTRY = Path("runtime/ncm-api/node_modules/@mf-creations/neteasecloudmusicapi/app.js")


@dataclass(frozen=True)
class ManagedService:
    name: str
    cmd: tuple[str, ...]
    env: dict[str, str]
    cwd: Path
    critical: bool = True


def _is_truthy(val: str | None) -> bool:
    return (val or "").strip().lower() in TRUTHY


def _is_falsy(val: str | None) -> bool:
    return (val or "").strip().lower() in FALSY


def load_env_file(path: Path) -> dict[str, str]:
    """Parse shell-style `export KEY=\"VAL\"` or `KEY=VAL` env files safely."""
    loaded: dict[str, str] = {}
    if not path.is_file():
        return loaded
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if not key:
            continue
        if len(val) >= 2 and val[0] == val[-1] and val[0] in {"'", '"'}:
            val = val[1:-1]
        loaded[key] = val
    return loaded


def resolve_voice_driver(root: Path, env: Mapping[str, str]) -> str:
    cfg_raw = env.get("TSBOT_VOICE_CONFIG_FILE") or str(root / "logs" / "voice-service.json")
    cfg_path = Path(cfg_raw)
    if not cfg_path.is_absolute():
        cfg_path = root / cfg_path
    if cfg_path.is_file():
        try:
            parsed = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                driver = str(parsed.get("TSBOT_VOICE_DRIVER") or "").strip().lower()
                if driver in {"teamspeak", "discord"}:
                    return driver
        except (OSError, json.JSONDecodeError, ValueError):
            pass
    raw = str(env.get("TSBOT_VOICE_DRIVER") or "teamspeak").strip().lower()
    return "discord" if raw == "discord" else "teamspeak"


def find_bundled_node(root: Path, *, is_windows: bool | None = None) -> Path | None:
    win = (os.name == "nt") if is_windows is None else is_windows
    candidates = (
        [root / "runtime" / "node" / "node.exe", root / "bin" / "node.exe"]
        if win
        else [root / "runtime" / "node" / "bin" / "node", root / "bin" / "node"]
    )
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def find_voice_binary(root: Path, *, is_windows: bool | None = None) -> Path | None:
    win = (os.name == "nt") if is_windows is None else is_windows
    exe = "voice-service.exe" if win else "voice-service"
    candidates = [
        root / "bin" / exe,
        root / "voice-service" / "target" / "release" / exe,
    ]
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def build_portable_services(
    root: Path,
    env: Mapping[str, str] | None = None,
    *,
    python_exe: str | None = None,
    is_windows: bool | None = None,
) -> tuple[list[ManagedService], dict[str, str]]:
    """Build process specs and summary metadata for a portable TSBot installation."""
    root = root.resolve()
    win = (os.name == "nt") if is_windows is None else is_windows
    py = python_exe or sys.executable

    merged: dict[str, str] = {}
    env_file = root / "tsbot.env"
    if env_file.is_file():
        merged.update(load_env_file(env_file))
    merged.update(os.environ if env is None else env)

    bin_dir = root / "bin"
    if bin_dir.is_dir():
        sep = ";" if win else ":"
        existing_path = merged.get("PATH") or ""
        merged["PATH"] = f"{bin_dir}{sep}{existing_path}" if existing_path else str(bin_dir)

    host = (merged.get("TSBOT_WEB_HOST") or merged.get("TSBOT_HOST") or "0.0.0.0").strip() or "0.0.0.0"
    port = (merged.get("TSBOT_WEB_PORT") or merged.get("TSBOT_PORT") or "8080").strip() or "8080"
    grpc_addr = (merged.get("TSBOT_VOICE_GRPC_ADDR") or "127.0.0.1:50051").strip() or "127.0.0.1:50051"

    merged.setdefault("DATABASE_URL", "sqlite:///./data/tsbot.db")
    merged.setdefault("TSBOT_VOICE_GRPC_ADDR", grpc_addr)
    merged.setdefault("TSBOT_VOICE_CONFIG_FILE", "./logs/voice-service.json")
    merged.setdefault("TSBOT_INITIAL_PASSWORD_FILE", "./logs/initial-admin-password.txt")
    merged.setdefault("TSBOT_LOCAL_MUSIC_DIR", "./music")
    merged.setdefault("TSBOT_WEB_DIST_DIR", str(root / "web" / "dist"))
    merged.setdefault("PYTHONUTF8", "1")
    merged.setdefault("PYTHONIOENCODING", "utf-8")

    # Ensure root is importable when running under Windows embeddable Python (`._pth`).
    existing_pypath = merged.get("PYTHONPATH") or ""
    pysep = ";" if win else ":"
    merged["PYTHONPATH"] = f"{root}{pysep}{existing_pypath}" if existing_pypath else str(root)

    specs: list[ManagedService] = []
    meta: dict[str, str] = {
        "host": host,
        "port": port,
        "ncm_enabled": "false",
        "driver": resolve_voice_driver(root, merged),
    }

    ncm_entry = root / NCM_API_RELATIVE_ENTRY
    bundled_node = find_bundled_node(root, is_windows=win)
    enable_ncm_raw = merged.get("TSBOT_ENABLE_NCM_API")
    should_start_ncm = (
        ncm_entry.is_file()
        and bundled_node is not None
        and not _is_falsy(enable_ncm_raw)
    )
    if should_start_ncm:
        ncm_port = (merged.get("TSBOT_NCM_API_PORT") or "3000").strip() or "3000"
        ncm_env = {k: v for k, v in merged.items() if k not in PROXY_ENV_VARS}
        ncm_env["HOST"] = "127.0.0.1"
        ncm_env["PORT"] = ncm_port
        if _is_truthy(merged.get("TSBOT_NETEASE_RANDOM_CN_IP")) and not ncm_env.get("ENABLE_RANDOM_CN_IP"):
            ncm_env["ENABLE_RANDOM_CN_IP"] = "true"
        specs.append(
            ManagedService(
                name="ncm-api",
                cmd=(str(bundled_node), str(ncm_entry)),
                env=ncm_env,
                cwd=ncm_entry.parent,
                critical=False,
            )
        )
        merged.setdefault("TSBOT_NETEASE_API_BASE", f"http://127.0.0.1:{ncm_port}/")
        meta["ncm_enabled"] = "true"
        meta["ncm_port"] = ncm_port

    driver = meta["driver"]
    voice_env = dict(merged)
    voice_env["TSBOT_VOICE_DRIVER"] = driver
    if driver == "discord":
        voice_cmd: tuple[str, ...] = (py, "-m", "discord_voice", grpc_addr)
    else:
        voice_bin = find_voice_binary(root, is_windows=win)
        if voice_bin is None:
            raise FileNotFoundError(
                f"未找到语音引擎二进制文件（请检查 {root / 'bin'} 目录是否完整解压）。"
            )
        voice_cmd = (str(voice_bin), grpc_addr)
    specs.append(ManagedService(name="voice-service", cmd=voice_cmd, env=voice_env, cwd=root, critical=True))

    backend_port = (merged.get("TSBOT_INTERNAL_BACKEND_PORT") or "8009").strip() or "8009"
    if backend_port == port:
        backend_port = "8009" if port != "8009" else "8019"

    backend_env = dict(merged)
    backend_env["TSBOT_HOST"] = "127.0.0.1"
    backend_env["TSBOT_PORT"] = backend_port
    specs.append(
        ManagedService(
            name="backend",
            cmd=(py, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", backend_port),
            env=backend_env,
            cwd=root,
            critical=True,
        )
    )

    manager_env = dict(merged)
    manager_env["TSBOT_MANAGER_MODE"] = "portable"
    manager_env["TSBOT_MANAGER_ROOT"] = str(root)
    manager_env["TSBOT_MANAGER_DEFAULT_BACKEND"] = f"http://127.0.0.1:{backend_port}"
    manager_env["TSBOT_MANAGER_DEFAULT_DB"] = str(root / "data" / "tsbot.db")
    manager_env["TSBOT_MANAGER_DEFAULT_LOGS"] = str(root / "logs")
    manager_env["TSBOT_MANAGER_SERVE_WEB"] = "true"
    specs.append(
        ManagedService(
            name="bot-manager",
            cmd=(py, "-m", "uvicorn", "backend.bot_manager:app", "--host", host, "--port", port),
            env=manager_env,
            cwd=root,
            critical=True,
        )
    )

    return specs, meta


def _log(msg: str) -> None:
    print(f"[TSBot] {msg}", flush=True)


def _pid_file(root: Path) -> Path:
    return root / "logs" / "tsbot-portable.pids.json"


def _write_pid_file(root: Path, procs: Mapping[str, subprocess.Popen[bytes]]) -> None:
    payload = {
        "supervisor_pid": os.getpid(),
        "children": {name: p.pid for name, p in procs.items() if p.poll() is None},
    }
    try:
        _pid_file(root).write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except OSError:
        pass


def _kill_pid(pid: int) -> None:
    if pid <= 0 or pid == os.getpid():
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass


def stop_running_instance(root: Path) -> int:
    pf = _pid_file(root)
    if not pf.is_file():
        _log("未发现正在运行的 TSBot 实例（无 PID 记录）。")
        return 0
    try:
        data = json.loads(pf.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        data = {}
    for _name, cpid in (data.get("children") or {}).items():
        if isinstance(cpid, int):
            _kill_pid(cpid)
    sup = data.get("supervisor_pid")
    if isinstance(sup, int):
        _kill_pid(sup)
    try:
        pf.unlink(missing_ok=True)
    except OSError:
        pass
    _log("已停止 TSBot 全部进程。")
    return 0


def _wait_ready_and_announce(root: Path, meta: Mapping[str, str], open_browser: bool, stop_evt: threading.Event) -> None:
    port = meta["port"]
    url = f"http://127.0.0.1:{port}"
    health_url = f"{url}/api/features"
    for _ in range(90):
        if stop_evt.is_set():
            return
        try:
            with urllib.request.urlopen(health_url, timeout=1.5) as resp:
                if resp.status == 200:
                    break
        except (urllib.error.URLError, TimeoutError, OSError):
            pass
        stop_evt.wait(0.5)
    else:
        _log(f"后端启动耗时较长，请稍后手动打开浏览器访问: {url}")
        return

    print("", flush=True)
    print("============================================================", flush=True)
    print(f"  TSBot 已启动！Web 控制台: {url}", flush=True)
    if meta.get("ncm_enabled") == "true":
        print(f"  内置网易云 API 已就绪: http://127.0.0.1:{meta.get('ncm_port', '3000')}/", flush=True)
    else:
        print("  当前为标准版（QQ / 酷狗 / B站 / YouTube / 本地库开箱即用）", flush=True)
    pw_file = root / "logs" / "initial-admin-password.txt"
    if pw_file.is_file():
        pw = pw_file.read_text(encoding="utf-8", errors="replace").strip()
        if pw:
            print(f"  首次登录管理员账号: admin  初始密码: {pw}", flush=True)
    print("  按 Ctrl+C 或关闭本窗口即可安全停止全部服务。", flush=True)
    print("============================================================", flush=True)
    print("", flush=True)

    if open_browser and not stop_evt.is_set():
        try:
            webbrowser.open(url)
        except Exception:
            pass


def run_launcher(root: Path, *, open_browser: bool) -> int:
    root = root.resolve()
    for sub in ("data", "logs", "music", "tmp"):
        (root / sub).mkdir(parents=True, exist_ok=True)

    specs, meta = build_portable_services(root)
    procs: dict[str, subprocess.Popen[bytes]] = {}
    restart_counts: dict[str, list[float]] = {s.name: [] for s in specs}
    stopping = False
    stop_evt = threading.Event()

    def handle_signal(signum: int, _frame: object) -> None:
        nonlocal stopping
        if not stopping:
            _log(f"收到退出信号 ({signum})，正在安全关闭所有服务...")
            stopping = True
            stop_evt.set()

    signal.signal(signal.SIGINT, handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, handle_signal)

    def start_one(spec: ManagedService) -> None:
        _log(f"启动 {spec.name} ...")
        procs[spec.name] = subprocess.Popen(spec.cmd, env=spec.env, cwd=str(spec.cwd))
        _write_pid_file(root, procs)

    for spec in specs:
        start_one(spec)

    ready_thread = threading.Thread(
        target=_wait_ready_and_announce,
        args=(root, meta, open_browser, stop_evt),
        daemon=True,
    )
    ready_thread.start()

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
                _log(f"服务 {spec.name} 已退出 (code={rc})，60 秒内重启次数: {len(recent)}")
                if spec.critical and len(recent) > 5:
                    _log(f"核心服务 {spec.name} 连续异常退出，中止运行。")
                    stopping = True
                    stop_evt.set()
                    exit_code = rc if rc != 0 else 1
                    break
                time.sleep(min(4.0, float(len(recent))))
                if not stopping:
                    if spec.name == "voice-service":
                        refreshed_specs, _ = build_portable_services(root)
                        refreshed = next(s for s in refreshed_specs if s.name == "voice-service")
                        start_one(refreshed)
                    else:
                        start_one(spec)
            time.sleep(0.5)
    finally:
        stop_evt.set()
        for name, proc in list(procs.items()):
            if proc.poll() is None:
                _log(f"停止 {name} (pid={proc.pid}) ...")
                try:
                    proc.terminate()
                except OSError:
                    pass
        deadline = time.monotonic() + 6.0
        for name, proc in list(procs.items()):
            remaining = max(0.0, deadline - time.monotonic())
            try:
                proc.wait(timeout=remaining)
            except subprocess.TimeoutExpired:
                _log(f"强制结束 {name} (pid={proc.pid})")
                _kill_pid(proc.pid)
        try:
            _pid_file(root).unlink(missing_ok=True)
        except OSError:
            pass
    return exit_code


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="NeteaseTSBot portable launcher")
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent.parent)
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser on startup")
    parser.add_argument("--stop", action="store_true", help="Stop a running portable TSBot instance")
    args = parser.parse_args(argv)

    if args.stop:
        return stop_running_instance(args.root)

    no_browser = args.no_browser or _is_truthy(os.getenv("TSBOT_NO_BROWSER")) or (os.name != "nt")
    return run_launcher(args.root, open_browser=not no_browser)


if __name__ == "__main__":
    raise SystemExit(main())

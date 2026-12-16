#!/usr/bin/env python3
"""Cross-platform portable launcher for NeteaseTSBot one-click bundles (Windows & Linux).

Supervises on localhost without requiring Docker or Nginx:
- Optional built-in NetEase Cloud Music API (`@mf-creations/neteasecloudmusicapi`)
  when bundled under `runtime/node` + `runtime/ncm-api` (Full edition)
- Native Rust `voice-service` (TS3/TS6) or `discord_voice` (Discord DAVE E2EE)
- FastAPI backend + Bot Instance Manager + Vue 3 Web UI on a single port (default :8080)

Deployment hardening:
- Automatic port conflict detection and avoidance (Web, internal backend, gRPC, NCM API)
- Pre-flight environment validation & friendly Chinese self-diagnostics on startup/crash
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
from typing import Callable, Mapping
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


def is_port_available(host: str, port: int) -> bool:
    """Accurately check whether a TCP port can be bound on Windows & Linux."""
    if port < 1 or port > 65535:
        return False
    # 1. Active loopback connect probe catches listeners even when SO_REUSEADDR quirks exist.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.settimeout(0.15)
        try:
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                return False
        except OSError:
            pass
    # 2. Exclusive bind probe verifies the requested interface(s) are actually free.
    bind_hosts = ["127.0.0.1"]
    if host and host not in {"127.0.0.1", "localhost"}:
        bind_hosts.append(host)
    for bhost in bind_hosts:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            elif os.name != "nt":
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((bhost, port))
            except OSError:
                return False
    return True


def allocate_available_port(
    host: str,
    preferred: int,
    *,
    reserved: set[int],
    max_scan: int = 50,
    port_checker: Callable[[str, int], bool] | None = None,
) -> tuple[int, bool]:
    """Return `(actual_port, remapped)`. Scans upward from `preferred` on conflict."""
    checker = port_checker or is_port_available
    base = max(1024, min(65000, int(preferred)))
    for offset in range(max_scan + 1):
        cand = base + offset
        if cand > 65535:
            break
        if cand in reserved:
            continue
        if checker(host, cand):
            reserved.add(cand)
            return cand, (cand != base)
    reserved.add(base)
    return base, False


def _parse_port(raw: str | None, default: int) -> int:
    try:
        val = int(str(raw or "").strip())
        if 1 <= val <= 65535:
            return val
    except ValueError:
        pass
    return default


def _split_host_port(addr: str, default_host: str, default_port: int) -> tuple[str, int]:
    cleaned = (addr or "").strip()
    if ":" in cleaned:
        h, p = cleaned.rsplit(":", 1)
        return (h.strip() or default_host), _parse_port(p, default_port)
    return default_host, default_port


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


def preflight_diagnostics(
    root: Path,
    env: Mapping[str, str],
    *,
    is_windows: bool | None = None,
) -> list[str]:
    """Run non-fatal pre-flight environment checks and return Chinese diagnostic warnings."""
    win = (os.name == "nt") if is_windows is None else is_windows
    warnings: list[str] = []

    ffmpeg_exe = "ffmpeg.exe" if win else "ffmpeg"
    has_bundled_ffmpeg = (root / "bin" / ffmpeg_exe).is_file()
    if not has_bundled_ffmpeg and not shutil.which("ffmpeg", path=env.get("PATH")):
        warnings.append(
            "未检测到 ffmpeg：音频转码与播放可能异常。"
            + ("请重新完整解压压缩包并检查杀毒软件是否误删 bin\\ffmpeg.exe。" if win else "请执行 `sudo apt install -y ffmpeg`（或对应系统包管理器）安装。")
        )

    for sub in ("data", "logs"):
        target = root / sub
        try:
            target.mkdir(parents=True, exist_ok=True)
            probe = target / ".write-probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
        except OSError:
            warnings.append(
                f"目录 {target} 不可写：请勿将压缩包解压在只读目录或 Program Files 下，建议移到普通用户目录。"
            )

    return warnings


def diagnose_service_exit(service_name: str, exit_code: int, root: Path, meta: Mapping[str, str]) -> list[str]:
    """Return concrete, newbie-friendly Chinese troubleshooting steps when a service fails."""
    tips: list[str] = []
    if service_name == "voice-service":
        if meta.get("driver") == "discord":
            tips.append("Discord 语音驱动异常退出：请确认网络可访问 Discord Gateway（必要时在 tsbot.env 配置代理），并在设置中核对 Discord Bot Token。")
        else:
            tips.append("TeamSpeak 语音引擎（voice-service）异常退出：")
            tips.append("  1) 检查是否被 Windows Defender / 杀毒软件误拦截 bin/voice-service.exe；")
            tips.append("  2) 检查 logs/voice-service.json 中的 TeamSpeak 服务器地址与端口（UDP 9987）配置；")
            tips.append(f"  3) 查看详细日志：{root / 'logs' / 'backend.log'}。")
    elif service_name == "backend":
        tips.append("后端服务（backend）异常退出：")
        tips.append(f"  1) 查看报错详情：{root / 'logs' / 'backend.log'}；")
        tips.append("  2) 确认 data/tsbot.db 未被其他程序独占锁定，且数据目录具有读写权限；")
        tips.append("  3) 若为旧版迁移，确认 data/.cookie_key 与数据库匹配。")
    elif service_name == "bot-manager":
        tips.append("Web 控制台网关（bot-manager）异常退出：")
        tips.append(f"  1) 检查端口 {meta.get('port', '8080')} 是否被系统防火墙/安全策略禁止监听；")
        tips.append("  2) 可在 tsbot.env 中自定义 TSBOT_WEB_PORT=18080 后重新启动。")
    elif service_name == "ncm-api":
        tips.append("内置网易云 API（ncm-api）未就绪（不影响 QQ 音乐 / 酷狗 / B 站 / YouTube 使用）：")
        tips.append("  1) 检查杀毒软件是否拦截了 runtime/node/node.exe；")
        tips.append(f"  2) 确认端口 {meta.get('ncm_port', '3000')} 未被占用或拦截；")
        tips.append("  3) 也可以在网页「设置 → 网易云音乐」改填远程网易云 API 地址。")
    return tips


def build_portable_services(
    root: Path,
    env: Mapping[str, str] | None = None,
    *,
    python_exe: str | None = None,
    is_windows: bool | None = None,
    check_ports: bool = False,
    port_checker: Callable[[str, int], bool] | None = None,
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
    preferred_web_port = _parse_port(merged.get("TSBOT_WEB_PORT") or merged.get("TSBOT_PORT"), 8080)
    grpc_host, preferred_grpc_port = _split_host_port(
        merged.get("TSBOT_VOICE_GRPC_ADDR") or "127.0.0.1:50051",
        "127.0.0.1",
        50051,
    )
    preferred_backend_port = _parse_port(merged.get("TSBOT_INTERNAL_BACKEND_PORT"), 8009)
    preferred_ncm_port = _parse_port(merged.get("TSBOT_NCM_API_PORT"), 3000)

    port_remaps: list[dict[str, Any]] = []
    reserved_ports: set[int] = set()
    auto_avoid = check_ports and not _is_falsy(merged.get("TSBOT_AUTO_AVOID_PORT_CONFLICT"))

    if auto_avoid:
        web_port_int, web_remapped = allocate_available_port(
            host, preferred_web_port, reserved=reserved_ports, port_checker=port_checker
        )
        if web_remapped:
            port_remaps.append({"service": "Web 控制台", "preferred": preferred_web_port, "actual": web_port_int})
    else:
        web_port_int = preferred_web_port
        reserved_ports.add(web_port_int)

    if auto_avoid:
        backend_port_int, backend_remapped = allocate_available_port(
            "127.0.0.1", preferred_backend_port, reserved=reserved_ports, port_checker=port_checker
        )
        if backend_remapped:
            port_remaps.append({"service": "内部后端", "preferred": preferred_backend_port, "actual": backend_port_int})
    else:
        backend_port_int = preferred_backend_port
        if backend_port_int == web_port_int:
            backend_port_int = 8009 if web_port_int != 8009 else 8019
        reserved_ports.add(backend_port_int)

    if auto_avoid:
        grpc_port_int, grpc_remapped = allocate_available_port(
            grpc_host, preferred_grpc_port, reserved=reserved_ports, port_checker=port_checker
        )
        if grpc_remapped:
            port_remaps.append({"service": "Voice gRPC", "preferred": preferred_grpc_port, "actual": grpc_port_int})
    else:
        grpc_port_int = preferred_grpc_port
        reserved_ports.add(grpc_port_int)

    port = str(web_port_int)
    backend_port = str(backend_port_int)
    grpc_addr = f"{grpc_host}:{grpc_port_int}"

    merged.setdefault("DATABASE_URL", "sqlite:///./data/tsbot.db")
    merged["TSBOT_VOICE_GRPC_ADDR"] = grpc_addr
    merged.setdefault("TSBOT_VOICE_CONFIG_FILE", "./logs/voice-service.json")
    merged.setdefault("TSBOT_INITIAL_PASSWORD_FILE", "./logs/initial-admin-password.txt")
    merged.setdefault("TSBOT_LOCAL_MUSIC_DIR", "./music")
    merged.setdefault("TSBOT_WEB_DIST_DIR", str(root / "web" / "dist"))
    merged.setdefault("TSBOT_PORTABLE_MODE", "1")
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
        "backend_port": backend_port,
        "grpc_addr": grpc_addr,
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
        if auto_avoid:
            ncm_port_int, ncm_remapped = allocate_available_port(
                "127.0.0.1", preferred_ncm_port, reserved=reserved_ports, port_checker=port_checker
            )
            if ncm_remapped:
                port_remaps.append({"service": "内置网易云 API", "preferred": preferred_ncm_port, "actual": ncm_port_int})
        else:
            ncm_port_int = preferred_ncm_port
            reserved_ports.add(ncm_port_int)
        ncm_port = str(ncm_port_int)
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

    if port_remaps:
        remaps_json = json.dumps(port_remaps, ensure_ascii=False)
        merged["TSBOT_PORT_REMAPS"] = remaps_json
        meta["port_remaps"] = remaps_json

    driver = meta["driver"]
    voice_env = dict(merged)
    voice_env["TSBOT_VOICE_DRIVER"] = driver
    if driver == "discord":
        voice_cmd: tuple[str, ...] = (py, "-m", "discord_voice", grpc_addr)
    else:
        voice_bin = find_voice_binary(root, is_windows=win)
        if voice_bin is None:
            raise FileNotFoundError(
                f"未找到语音引擎二进制文件（请检查 {root / 'bin'} 目录是否完整解压，或是否被杀毒软件误删）。"
            )
        voice_cmd = (str(voice_bin), grpc_addr)
    specs.append(ManagedService(name="voice-service", cmd=voice_cmd, env=voice_env, cwd=root, critical=True))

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


def _probe_ncm_api(port: str) -> bool:
    url = f"http://127.0.0.1:{port}/search/default"
    try:
        with urllib.request.urlopen(url, timeout=2.0) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
                return isinstance(data, dict) and data.get("code") == 200
    except Exception:
        pass
    return False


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
        _log(f"排查建议：若浏览器打不开，请查看 {root / 'logs' / 'backend.log'} 并确认安全软件未拦截本地端口。")
        return

    ncm_ready = False
    if meta.get("ncm_enabled") == "true":
        ncm_port = meta.get("ncm_port", "3000")
        for _ in range(16):
            if stop_evt.is_set():
                return
            if _probe_ncm_api(ncm_port):
                ncm_ready = True
                break
            stop_evt.wait(0.5)

    print("", flush=True)
    print("============================================================", flush=True)
    print(f"  TSBot 已启动！Web 控制台: {url}", flush=True)
    if meta.get("port_remaps"):
        try:
            remaps = json.loads(meta["port_remaps"])
            for item in remaps:
                print(
                    f"  [自动避让] {item['service']}原端口 {item['preferred']} 被占用，已改用 {item['actual']}",
                    flush=True,
                )
        except Exception:
            pass
    if meta.get("ncm_enabled") == "true":
        ncm_port = meta.get("ncm_port", "3000")
        if ncm_ready:
            print(f"  内置网易云 API 已就绪: http://127.0.0.1:{ncm_port}/", flush=True)
        else:
            print(f"  [提示] 内置网易云 API (127.0.0.1:{ncm_port}) 尚未就绪：", flush=True)
            for tip in diagnose_service_exit("ncm-api", 0, root, meta):
                print(f"    {tip}", flush=True)
    else:
        print("  当前为标准版（QQ / 酷狗 / B站 / YouTube / 本地库开箱即用）", flush=True)
    pw_file = root / "logs" / "initial-admin-password.txt"
    if pw_file.is_file():
        pw = pw_file.read_text(encoding="utf-8", errors="replace").strip()
        if pw:
            print(f"  首次登录管理员账号: admin  初始密码: {pw}", flush=True)
    print("  排错提示：进入网页「设置 → 连接诊断与试音」可一键检测 TS 端口与网易云状态。", flush=True)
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

    try:
        specs, meta = build_portable_services(root, check_ports=True)
    except Exception as exc:
        _log(f"启动前检查失败：{exc}")
        _log("排查建议：请确认压缩包已完整解压（不含损坏文件），且杀毒软件未隔离 bin/ 目录。")
        return 1

    if meta.get("port_remaps"):
        try:
            for item in json.loads(meta["port_remaps"]):
                _log(
                    f"⚠️ 检测到 {item['service']} 默认端口 {item['preferred']} 已被占用，已自动避让并改用端口 {item['actual']}。"
                )
        except Exception:
            pass

    for warn in preflight_diagnostics(root, specs[-1].env if specs else os.environ):
        _log(f"⚠️ 自检提示：{warn}")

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
                if len(recent) == 1 or len(recent) > 5:
                    for tip in diagnose_service_exit(spec.name, rc, root, meta):
                        _log(tip)
                if spec.critical and len(recent) > 5:
                    _log(f"核心服务 {spec.name} 连续异常退出，中止运行。")
                    stopping = True
                    stop_evt.set()
                    exit_code = rc if rc != 0 else 1
                    break
                time.sleep(min(4.0, float(len(recent))))
                if not stopping:
                    if spec.name == "voice-service":
                        # Preserve the already-allocated ports when reloading voice driver config.
                        fixed_env = dict(os.environ)
                        fixed_env["TSBOT_WEB_PORT"] = meta["port"]
                        fixed_env["TSBOT_INTERNAL_BACKEND_PORT"] = meta["backend_port"]
                        fixed_env["TSBOT_VOICE_GRPC_ADDR"] = meta["grpc_addr"]
                        if meta.get("ncm_port"):
                            fixed_env["TSBOT_NCM_API_PORT"] = meta["ncm_port"]
                        refreshed_specs, _ = build_portable_services(root, env=fixed_env, check_ports=False)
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

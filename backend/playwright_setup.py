"""Optional Playwright / Chromium management for the Bilibili subtitle fallback.

The fallback is not required for normal operation: with an admin cookie the
player API already returns AI subtitle tracks. Chromium is only used when that
catalog is empty, so both the Python package and the browser stay optional and
can be installed from the web console on demand.
"""

from __future__ import annotations

import subprocess
import sys
import threading
import time
from pathlib import Path

from .logger import logger

_INSTALL_LOG_LINES = 30
_browser_cache: tuple[float, bool] | None = None
_browser_cache_lock = threading.Lock()

_state_lock = threading.Lock()
_process: subprocess.Popen[str] | None = None
_state: dict[str, object] = {
    "state": "idle",  # idle | running | success | failed
    "message": "",
    "log_tail": "",
    "returncode": None,
    "started_at": 0.0,
    "finished_at": 0.0,
}


def dependency_installed() -> bool:
    try:
        import playwright  # noqa: F401
    except Exception:
        return False
    return True


def reset_browser_cache() -> None:
    global _browser_cache
    with _browser_cache_lock:
        _browser_cache = None


def _load_sync_playwright():
    """Late import so the module works when the optional package is absent."""
    from playwright.sync_api import sync_playwright

    return sync_playwright


def browser_installed() -> bool:
    """Whether the Chromium binary exists, without launching a browser."""
    global _browser_cache
    if not dependency_installed():
        return False
    now = time.time()
    with _browser_cache_lock:
        cached = _browser_cache
    if cached is not None and cached[0] > now:
        return cached[1]

    installed = False
    try:
        with _load_sync_playwright()() as playwright:
            executable = playwright.chromium.executable_path
        installed = bool(executable) and Path(executable).is_file()
    except Exception as exc:
        logger.debug("playwright browser probe failed: %s", exc)

    with _browser_cache_lock:
        _browser_cache = (now + 60.0, installed)
    return installed


def _set_state(**values: object) -> None:
    with _state_lock:
        _state.update(values)


def install_state() -> dict[str, object]:
    with _state_lock:
        snapshot = dict(_state)
    snapshot["running"] = snapshot.get("state") == "running"
    return snapshot


def _read_output(process: subprocess.Popen[str]) -> tuple[int, str]:
    lines: list[str] = []
    if process.stdout is not None:
        for line in process.stdout:
            lines.append(line.rstrip())
            if len(lines) > _INSTALL_LOG_LINES:
                lines.pop(0)
            # Publish progress so the console can show the live installer tail.
            _set_state(log_tail="\n".join(lines))
    return process.wait(), "\n".join(lines)


def _install_worker() -> None:
    global _process
    _set_state(
        state="running",
        message="downloading Chromium",
        log_tail="",
        returncode=None,
        started_at=time.time(),
        finished_at=0.0,
    )
    try:
        process = subprocess.Popen(
            [sys.executable, "-m", "playwright", "install", "chromium"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        _process = process
        returncode, tail = _read_output(process)
    except Exception as exc:
        logger.warning("playwright chromium install failed to start: %s", exc)
        _set_state(
            state="failed",
            message=f"failed to start installer: {exc}",
            finished_at=time.time(),
            returncode=None,
        )
        _process = None
        return

    reset_browser_cache()
    if returncode == 0:
        _set_state(
            state="success",
            message="Chromium installed",
            log_tail=tail,
            returncode=0,
            finished_at=time.time(),
        )
        logger.info("playwright chromium installed from the web console")
    else:
        _set_state(
            state="failed",
            message=f"installer exited with code {returncode}",
            log_tail=tail,
            returncode=returncode,
            finished_at=time.time(),
        )
        logger.warning("playwright chromium install failed with code %s", returncode)
    _process = None


def start_install() -> dict[str, object]:
    """Start a background Chromium install; returns the current state."""
    with _state_lock:
        running = _state.get("state") == "running"
    if running:
        return install_state()
    if not dependency_installed():
        _set_state(
            state="failed",
            message="playwright package is not installed; run pip install -r backend/requirements-optional.txt",
            log_tail="",
            returncode=None,
            finished_at=time.time(),
        )
        return install_state()

    thread = threading.Thread(target=_install_worker, name="playwright-install", daemon=True)
    thread.start()
    return install_state()


def status_payload() -> dict[str, object]:
    state = install_state()
    return {
        "playwright_dependency_installed": dependency_installed(),
        "playwright_browser_installed": browser_installed(),
        "playwright_install_state": state.get("state"),
        "playwright_install_running": state.get("running"),
        "playwright_install_message": state.get("message"),
        "playwright_install_log_tail": state.get("log_tail"),
    }

"""Standalone single-port ASGI wrapper serving both Vue SPA (`web/dist`) and FastAPI `/api/*`.

Used by Windows/Linux portable one-click bundles so users need neither Nginx nor Node.js
to run the Web console + backend API on port 8080. Docker multi-container and AIO builds
continue using `backend.main:app` behind Nginx without any change.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from starlette.responses import FileResponse, PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from .main import app as backend_app


_REPO_ROOT = Path(__file__).resolve().parent.parent
_BACKEND_DIRECT_PREFIXES = ("/external", "/healthz", "/docs", "/openapi.json", "/redoc")
_STATIC_EXTENSIONS = frozenset(
    {
        ".js",
        ".mjs",
        ".css",
        ".map",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".svg",
        ".ico",
        ".woff",
        ".woff2",
        ".ttf",
        ".eot",
        ".json",
        ".webmanifest",
        ".txt",
        ".xml",
    }
)


def _resolve_web_dist_dir(explicit: Path | str | None = None) -> Path:
    if explicit is not None:
        return Path(explicit).resolve()
    env_dir = (os.getenv("TSBOT_WEB_DIST_DIR") or "").strip()
    if env_dir:
        return Path(env_dir).resolve()
    return (_REPO_ROOT / "web" / "dist").resolve()


def _is_direct_backend_path(path: str) -> bool:
    for prefix in _BACKEND_DIRECT_PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            return True
    return False


def _strip_api_prefix(scope: Scope) -> Scope:
    path: str = scope.get("path") or "/"
    stripped = path[4:] or "/"
    new_scope = dict(scope)
    new_scope["path"] = stripped
    raw_path = scope.get("raw_path")
    if isinstance(raw_path, (bytes, bytearray)):
        if raw_path == b"/api":
            new_scope["raw_path"] = b"/"
        elif raw_path.startswith(b"/api/"):
            new_scope["raw_path"] = bytes(raw_path[4:]) or b"/"
    return new_scope


def _safe_static_target(dist_root: Path, url_path: str) -> Path | None:
    rel = unquote(url_path).lstrip("/")
    if not rel or rel.endswith("/"):
        return None
    if "\x00" in rel or "\\" in rel:
        return None
    try:
        candidate = (dist_root / rel).resolve()
        candidate.relative_to(dist_root)
    except (OSError, ValueError):
        return None
    return candidate


def create_standalone_app(
    *,
    api_app: ASGIApp = backend_app,
    web_dist_dir: Path | str | None = None,
) -> ASGIApp:
    dist_root = _resolve_web_dist_dir(web_dist_dir)

    async def standalone_asgi(scope: Scope, receive: Receive, send: Send) -> None:
        scope_type = scope["type"]
        if scope_type == "lifespan":
            await api_app(scope, receive, send)
            return

        path: str = scope.get("path") or "/"
        if path == "/api" or path.startswith("/api/"):
            await api_app(_strip_api_prefix(scope), receive, send)
            return

        if scope_type == "websocket":
            await api_app(scope, receive, send)
            return

        if scope_type != "http":
            await api_app(scope, receive, send)
            return

        method = str(scope.get("method") or "GET").upper()
        if method not in {"GET", "HEAD"} or _is_direct_backend_path(path):
            await api_app(scope, receive, send)
            return

        index_file = dist_root / "index.html"
        if not index_file.is_file():
            await api_app(scope, receive, send)
            return

        candidate = _safe_static_target(dist_root, path)
        if candidate is not None and candidate.is_file():
            headers: dict[str, str] = {}
            if path.startswith("/assets/"):
                headers["Cache-Control"] = "public, max-age=31536000, immutable"
            elif candidate.name in {"index.html", "sw.js", "manifest.webmanifest"}:
                headers["Cache-Control"] = "no-cache"
            response: Any = FileResponse(candidate, headers=headers)
            await response(scope, receive, send)
            return

        # Missing asset files should return 404 rather than HTML index fallback.
        suffix = Path(unquote(path)).suffix.lower()
        if path.startswith("/assets/") or suffix in _STATIC_EXTENSIONS:
            response = PlainTextResponse("Not Found", status_code=404)
            await response(scope, receive, send)
            return

        response = FileResponse(index_file, headers={"Cache-Control": "no-cache"})
        await response(scope, receive, send)

    return standalone_asgi


app = create_standalone_app()

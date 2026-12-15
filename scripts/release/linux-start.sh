#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "[TSBot] 未检测到 python3，请先安装 Python 3.11+（或改用 Docker 一键部署）。" >&2
  exit 1
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "[TSBot] 提示：未在 PATH 中检测到 ffmpeg，音频解码播放需要 ffmpeg（例如 apt install ffmpeg）。" >&2
fi

VENV_DIR="$ROOT_DIR/.venv"
if [ ! -x "$VENV_DIR/bin/python" ]; then
  echo "[TSBot] 首次运行：正在创建 Python 虚拟环境并安装依赖..."
  "$PYTHON_BIN" -m venv "$VENV_DIR"
  "$VENV_DIR/bin/pip" install --no-cache-dir -r "$ROOT_DIR/backend/requirements.txt"
fi

exec "$VENV_DIR/bin/python" "$ROOT_DIR/scripts/portable_launcher.py" --root "$ROOT_DIR" "$@"

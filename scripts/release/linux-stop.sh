#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$ROOT_DIR/.venv/bin/python"
if [ ! -x "$PY" ]; then
  PY="${PYTHON_BIN:-python3}"
fi
exec "$PY" "$ROOT_DIR/scripts/portable_launcher.py" --root "$ROOT_DIR" --stop

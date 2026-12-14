#!/usr/bin/env bash
# NeteaseTSBot safe one-click updater (Docker Compose).
# Preserves tsbot.env, ./data/, ./logs/, and ./music/; backs up ./data/tsbot.db before pulling new images.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -f "./docker-compose.prebuilt.yml" ]; then
  WORK_DIR="$(pwd)"
elif [ -f "${SCRIPT_DIR}/docker-compose.prebuilt.yml" ]; then
  WORK_DIR="${SCRIPT_DIR}"
elif [ -f "${SCRIPT_DIR}/../docker-compose.prebuilt.yml" ]; then
  WORK_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
else
  printf '[ERR] 未找到 docker-compose.prebuilt.yml，请在 NeteaseTSBot 部署目录下执行此脚本。\n' >&2
  exit 1
fi

cd "$WORK_DIR"

DRIVER="teamspeak"
WITH_NETEASE="false"
SKIP_BACKUP=0

while [ "$#" -gt 0 ]; do
  case "$1" in
    --driver)
      DRIVER="${2:?--driver requires teamspeak or discord}"
      shift 2
      ;;
    --with-netease)
      WITH_NETEASE="true"
      shift
      ;;
    --without-netease)
      WITH_NETEASE="false"
      shift
      ;;
    --skip-backup)
      SKIP_BACKUP=1
      shift
      ;;
    -h|--help)
      cat <<'EOF'
NeteaseTSBot Safe Updater

Usage:
  ./update.sh [--driver teamspeak|discord] [--with-netease|--without-netease] [--skip-backup]

Reads .tsbot-install.conf automatically if present, backs up data/tsbot.db into data/backups/,
pulls the latest prebuilt Docker images, and restarts containers without overwriting tsbot.env or data/.
EOF
      exit 0
      ;;
    *)
      printf '[ERR] Unknown option: %s\n' "$1" >&2
      exit 2
      ;;
  esac
done

# Load persisted install configuration if available
if [ -f "./.tsbot-install.conf" ]; then
  # shellcheck disable=SC1091
  . "./.tsbot-install.conf"
  DRIVER="${TSBOT_INSTALL_DRIVER:-$DRIVER}"
  WITH_NETEASE="${TSBOT_INSTALL_WITH_NETEASE:-$WITH_NETEASE}"
else
  # Auto-detect running ncm-api container when .tsbot-install.conf does not exist
  if docker compose -f docker-compose.prebuilt.yml ps --services --status running 2>/dev/null | grep -qx "ncm-api"; then
    WITH_NETEASE="true"
  fi
fi

# Also honor registry/tag variables from tsbot.env if present
if [ -f "./tsbot.env" ]; then
  while IFS='=' read -r k v; do
    k="${k#export }"
    k="${k//[[:space:]]/}"
    v="${v%\"}"
    v="${v#\"}"
    case "$k" in
      TSBOT_IMAGE_REGISTRY|TSBOT_IMAGE_NAMESPACE|TSBOT_IMAGE_REPO|TSBOT_IMAGE_TAG|TSBOT_NCM_API_IMAGE)
        export "${k}=${v}"
        ;;
    esac
  done < <(grep -E '^(export[[:space:]]+)?TSBOT_(IMAGE_|NCM_API_)' ./tsbot.env || true)
fi

COMPOSE_ARGS=(-f docker-compose.prebuilt.yml)
if [ "$DRIVER" = "discord" ] && [ -f "./docker-compose.discord.yml" ]; then
  COMPOSE_ARGS+=(-f docker-compose.discord.yml)
fi
if [ "$WITH_NETEASE" = "true" ]; then
  COMPOSE_ARGS+=(--profile netease)
fi

if [ "$SKIP_BACKUP" -eq 0 ] && [ -f "./data/tsbot.db" ]; then
  mkdir -p "./data/backups"
  TS="$(date +%Y%m%d-%H%M%S)"
  BACKUP_FILE="./data/backups/tsbot.db.${TS}.bak"
  cp "./data/tsbot.db" "$BACKUP_FILE"
  printf '[OK]   已备份数据库到 %s\n' "$BACKUP_FILE"
fi

printf '[INFO] 正在拉取最新镜像 (docker compose %s pull)...\n' "${COMPOSE_ARGS[*]}"
docker compose "${COMPOSE_ARGS[@]}" pull

printf '[INFO] 正在重建并启动容器...\n'
docker compose "${COMPOSE_ARGS[@]}" up -d

printf '[INFO] 等待后端健康检查...\n'
for _ in $(seq 1 20); do
  if command -v curl >/dev/null 2>&1 && curl -fsS --max-time 2 http://127.0.0.1:8009/health >/dev/null 2>&1; then
    printf '[OK]   升级完成，后端已恢复正常！\n'
    exit 0
  fi
  sleep 1.5
done

printf '[WARN] 容器已重启，但 30 秒内未收到 /health 响应，请检查日志：docker compose %s logs --tail=80 backend\n' "${COMPOSE_ARGS[*]}"

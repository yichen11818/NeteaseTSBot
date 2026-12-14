#!/usr/bin/env bash
# NeteaseTSBot one-click Docker installer for Linux / macOS.
#
# Quick start:
#   curl -fsSL https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.sh | bash
#
# Non-interactive example:
#   curl -fsSL https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.sh | bash -s -- \
#     --yes --dir ./neteasetsbot --driver teamspeak --with-netease --registry dockerhub

set -euo pipefail

REPO_OWNER="yichen11818"
REPO_NAME="NeteaseTSBot"
RAW_BASE="${TSBOT_GITHUB_RAW_BASE:-https://raw.githubusercontent.com/${REPO_OWNER}/${REPO_NAME}/main}"

INSTALL_DIR=""
DRIVER=""
WITH_NETEASE=""
REGISTRY=""
IMAGE_TAG="latest"
NON_INTERACTIVE=0
NO_START=0

if [ -t 1 ]; then
  C_RESET='\033[0m'
  C_BOLD='\033[1m'
  C_GREEN='\033[32m'
  C_YELLOW='\033[33m'
  C_RED='\033[31m'
  C_CYAN='\033[36m'
else
  C_RESET='' C_BOLD='' C_GREEN='' C_YELLOW='' C_RED='' C_CYAN=''
fi

info()  { printf '%b[INFO]%b %s\n' "$C_CYAN" "$C_RESET" "$*"; }
ok()    { printf '%b[OK]%b   %s\n' "$C_GREEN" "$C_RESET" "$*"; }
warn()  { printf '%b[WARN]%b %s\n' "$C_YELLOW" "$C_RESET" "$*"; }
err()   { printf '%b[ERR]%b  %s\n' "$C_RED" "$C_RESET" "$*" >&2; }

usage() {
  cat <<'EOF'
NeteaseTSBot One-Click Docker Installer (Linux / macOS)

Usage:
  install.sh [options]

Options:
  --dir <path>            Target installation directory (default: ./neteasetsbot, or current repo if already inside one)
  --driver <mode>         Voice driver: teamspeak (default) or discord
  --with-netease          Start bundled NetEase Cloud Music API container (--profile netease)
  --without-netease       Skip bundled NetEase Cloud Music API container
  --registry <source>     Image registry: dockerhub (default), ghcr, or custom mirror host (e.g. docker.1ms.run)
  --tag <tag>             Image tag (default: latest)
  --yes, --non-interactive
                          Use defaults / flags without interactive prompts
  --no-start              Download Compose files and generate tsbot.env without starting Docker containers
  -h, --help              Show this help message
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --dir)
      INSTALL_DIR="${2:?--dir requires a path}"
      shift 2
      ;;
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
    --registry)
      REGISTRY="${2:?--registry requires dockerhub, ghcr, or a registry host}"
      shift 2
      ;;
    --tag)
      IMAGE_TAG="${2:?--tag requires an image tag}"
      shift 2
      ;;
    --yes|--non-interactive)
      NON_INTERACTIVE=1
      shift
      ;;
    --no-start)
      NO_START=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      err "Unknown argument: $1"
      usage >&2
      exit 2
      ;;
  esac
done

prompt_read() {
  local prompt_text="$1"
  local default_val="$2"
  local reply=""
  if [ "$NON_INTERACTIVE" -eq 1 ]; then
    printf '%s' "$default_val"
    return 0
  fi
  if [ -r /dev/tty ]; then
    printf '%s' "$prompt_text" > /dev/tty
    IFS= read -r reply < /dev/tty || reply=""
  else
    reply=""
  fi
  if [ -z "$reply" ]; then
    printf '%s' "$default_val"
  else
    printf '%s' "$reply"
  fi
}

has_cmd() {
  command -v "$1" >/dev/null 2>&1
}

download_file() {
  local rel_path="$1"
  local dest_path="$2"
  local url="${RAW_BASE}/${rel_path}"
  if has_cmd curl; then
    curl -fsSL "$url" -o "$dest_path"
  elif has_cmd wget; then
    wget -qO "$dest_path" "$url"
  else
    err "Neither curl nor wget is installed. Please install curl first."
    exit 1
  fi
}

generate_random_hex() {
  if has_cmd openssl; then
    openssl rand -hex 32
  elif has_cmd python3; then
    python3 -c 'import secrets; print(secrets.token_hex(32))'
  elif [ -r /dev/urandom ] && has_cmd od; then
    od -An -tx1 -N32 /dev/urandom | tr -d ' \n'
  else
    printf ''
  fi
}

check_port_in_use() {
  local port="$1"
  if has_cmd ss; then
    ss -tln 2>/dev/null | grep -Eq "[:.]${port}[[:space:]]" && return 0 || return 1
  elif has_cmd lsof; then
    lsof -iTCP:"$port" -sTCP:LISTEN -Pn >/dev/null 2>&1 && return 0 || return 1
  elif has_cmd netstat; then
    netstat -tln 2>/dev/null | grep -Eq "[:.]${port}[[:space:]]" && return 0 || return 1
  fi
  return 1
}

detect_host_ip() {
  local ip=""
  if has_cmd hostname; then
    ip="$(hostname -I 2>/dev/null | awk '{print $1}' || true)"
  fi
  if [ -z "$ip" ] && has_cmd ip; then
    ip="$(ip route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i=="src") {print $(i+1); exit}}' || true)"
  fi
  printf '%s' "${ip:-127.0.0.1}"
}

printf '\n%b=====================================================%b\n' "$C_BOLD$C_CYAN" "$C_RESET"
printf '%b  NeteaseTSBot 一键部署向导 (Docker Compose)%b\n' "$C_BOLD" "$C_RESET"
printf '%b  Docs: https://yichen11818.github.io/NeteaseTSBot/%b\n' "$C_CYAN" "$C_RESET"
printf '%b=====================================================%b\n\n' "$C_BOLD$C_CYAN" "$C_RESET"

# 1. Pre-flight Docker check (unless --no-start)
if [ "$NO_START" -eq 0 ]; then
  if ! has_cmd docker; then
    err "未检测到 Docker。请先安装 Docker 后重试："
    printf '  官方脚本:   curl -fsSL https://get.docker.com | sh\n' >&2
    printf '  国内镜像源: curl -fsSL https://get.docker.com | sh -s -- --mirror Aliyun\n' >&2
    exit 1
  fi
  if ! docker compose version >/dev/null 2>&1; then
    err "未检测到 Docker Compose v2（docker compose）。请升级 Docker 或安装 docker-compose-plugin。"
    exit 1
  fi
  if ! docker info >/dev/null 2>&1; then
    err "无法连接 Docker 守护进程。请确认 Docker 已启动，或使用 sudo 运行 / 将当前用户加入 docker 用户组。"
    exit 1
  fi
  ok "Docker 与 Docker Compose v2 环境正常"

  for p in 8080 8009; do
    if check_port_in_use "$p"; then
      warn "检测到本机端口 ${p} 已被占用。如果这是旧版 TSBot 正在运行请忽略，否则请先释放端口或修改 Compose 端口映射。"
    fi
  done
fi

# 2. Resolve installation directory
if [ -z "$INSTALL_DIR" ]; then
  if [ -f "./docker-compose.prebuilt.yml" ]; then
    DEFAULT_DIR="."
  else
    DEFAULT_DIR="./neteasetsbot"
  fi
  INSTALL_DIR="$(prompt_read "安装目录 [默认 ${DEFAULT_DIR}]: " "$DEFAULT_DIR")"
fi

# 3. Choose voice driver
if [ -z "$DRIVER" ]; then
  if [ "$NON_INTERACTIVE" -eq 1 ]; then
    DRIVER="teamspeak"
  else
    printf '\n选择语音平台驱动：\n' > /dev/tty 2>/dev/null || true
    printf '  1) TeamSpeak 3 / 6（默认，推荐）\n' > /dev/tty 2>/dev/null || true
    printf '  2) Discord（含 DAVE 端到端语音加密、斜杠指令与 Embed 播控卡片）\n' > /dev/tty 2>/dev/null || true
    choice="$(prompt_read "请输入选项 [1]: " "1")"
    case "$choice" in
      2|discord|Discord) DRIVER="discord" ;;
      *) DRIVER="teamspeak" ;;
    esac
  fi
fi

case "$DRIVER" in
  teamspeak|discord) ;;
  *)
    err "不支持的驱动类型: ${DRIVER}（仅支持 teamspeak 或 discord）"
    exit 2
    ;;
esac

# 4. Choose NetEase Cloud Music API bundle
if [ -z "$WITH_NETEASE" ]; then
  if [ "$NON_INTERACTIVE" -eq 1 ]; then
    WITH_NETEASE="true"
  else
    printf '\n是否同时一键启动网易云音乐 API 容器（moefurina/neteasecloudmusicapi:latest）？\n' > /dev/tty 2>/dev/null || true
    printf '  注：QQ 音乐、B 站、酷狗直连、YouTube、Jellyfin 均无需此容器；开启后将自动对接 http://ncm-api:3000/。\n' > /dev/tty 2>/dev/null || true
    ans="$(prompt_read "同时启动网易云 API？[Y/n]: " "Y")"
    case "$ans" in
      n|N|no|NO|false) WITH_NETEASE="false" ;;
      *) WITH_NETEASE="true" ;;
    esac
  fi
fi

# 5. Choose image registry
if [ -z "$REGISTRY" ]; then
  if [ "$NON_INTERACTIVE" -eq 1 ]; then
    REGISTRY="dockerhub"
  else
    printf '\n选择镜像源：\n' > /dev/tty 2>/dev/null || true
    printf '  1) Docker Hub（docker.io/yumi118/neteasetsbot-*，默认）\n' > /dev/tty 2>/dev/null || true
    printf '  2) GitHub Container Registry（ghcr.io/yichen11818/neteasetsbot-*）\n' > /dev/tty 2>/dev/null || true
    printf '  3) 自定义 Docker Hub 加速镜像域名（如 docker.1ms.run）\n' > /dev/tty 2>/dev/null || true
    reg_choice="$(prompt_read "请输入选项 [1]: " "1")"
    case "$reg_choice" in
      2|ghcr) REGISTRY="ghcr" ;;
      3) REGISTRY="$(prompt_read "请输入镜像加速域名（不含 https://，如 docker.1ms.run）: " "docker.io")" ;;
      *) REGISTRY="dockerhub" ;;
    esac
  fi
fi

case "$REGISTRY" in
  dockerhub|docker.io)
    IMAGE_REGISTRY="docker.io"
    IMAGE_NAMESPACE="yumi118"
    ;;
  ghcr|ghcr.io)
    IMAGE_REGISTRY="ghcr.io"
    IMAGE_NAMESPACE="yichen11818"
    ;;
  *)
    # Custom mirror proxying Docker Hub
    IMAGE_REGISTRY="${REGISTRY#https://}"
    IMAGE_REGISTRY="${IMAGE_REGISTRY#http://}"
    IMAGE_REGISTRY="${IMAGE_REGISTRY%/}"
    IMAGE_NAMESPACE="yumi118"
    ;;
esac

mkdir -p "$INSTALL_DIR"
cd "$INSTALL_DIR"
mkdir -p data logs music

info "安装目录: $(pwd)"
info "语音驱动: ${DRIVER} | 网易云 API: ${WITH_NETEASE} | 镜像源: ${IMAGE_REGISTRY}/${IMAGE_NAMESPACE}"

# 6. Ensure compose files and update helper exist
if [ ! -f "./docker-compose.prebuilt.yml" ]; then
  info "下载 docker-compose.prebuilt.yml ..."
  download_file "docker-compose.prebuilt.yml" "./docker-compose.prebuilt.yml"
fi

if [ "$DRIVER" = "discord" ] && [ ! -f "./docker-compose.discord.yml" ]; then
  info "下载 docker-compose.discord.yml ..."
  download_file "docker-compose.discord.yml" "./docker-compose.discord.yml"
fi

if [ ! -f "./update.sh" ]; then
  if [ -f "./scripts/update.sh" ]; then
    cp "./scripts/update.sh" "./update.sh"
  else
    download_file "scripts/update.sh" "./update.sh" || true
  fi
  [ -f "./update.sh" ] && chmod +x "./update.sh" || true
fi

# 7. Write minimal tsbot.env if missing (never overwrite existing user env)
if [ -f "./tsbot.env" ]; then
  ok "保留已有 tsbot.env（不覆盖现有配置与加密密钥）"
else
  COOKIE_KEY="$(generate_random_hex)"
  {
    printf '# Generated by NeteaseTSBot install.sh\n'
    printf '# Runtime settings (TeamSpeak / Discord / Music Sources / Commands) are managed in the Web UI.\n\n'
    if [ -n "$COOKIE_KEY" ]; then
      printf 'TSBOT_COOKIE_KEY=%s\n' "$COOKIE_KEY"
    else
      printf '# Leaving TSBOT_COOKIE_KEY empty lets backend auto-generate and persist ./data/.cookie_key\n'
      printf 'TSBOT_COOKIE_KEY=\n'
    fi
    printf 'TSBOT_IMAGE_REGISTRY=%s\n' "$IMAGE_REGISTRY"
    printf 'TSBOT_IMAGE_NAMESPACE=%s\n' "$IMAGE_NAMESPACE"
    printf 'TSBOT_IMAGE_REPO=neteasetsbot\n'
    printf 'TSBOT_IMAGE_TAG=%s\n' "$IMAGE_TAG"
    if [ "$DRIVER" = "discord" ]; then
      printf 'TSBOT_VOICE_DRIVER=discord\n'
    fi
    if [ "$WITH_NETEASE" = "true" ]; then
      printf 'TSBOT_NETEASE_API_BASE=http://ncm-api:3000/\n'
      printf 'TSBOT_NCM_API_IMAGE=moefurina/neteasecloudmusicapi:latest\n'
    fi
  } > "./tsbot.env"
  chmod 600 "./tsbot.env" 2>/dev/null || true
  ok "已生成 tsbot.env（包含随机 256-bit 加密密钥）"
fi

# Persist chosen install mode for update.sh
{
  printf 'TSBOT_INSTALL_DRIVER=%s\n' "$DRIVER"
  printf 'TSBOT_INSTALL_WITH_NETEASE=%s\n' "$WITH_NETEASE"
  printf 'TSBOT_IMAGE_REGISTRY=%s\n' "$IMAGE_REGISTRY"
  printf 'TSBOT_IMAGE_NAMESPACE=%s\n' "$IMAGE_NAMESPACE"
  printf 'TSBOT_IMAGE_TAG=%s\n' "$IMAGE_TAG"
} > "./.tsbot-install.conf"

COMPOSE_ARGS=(-f docker-compose.prebuilt.yml)
if [ "$DRIVER" = "discord" ]; then
  COMPOSE_ARGS+=(-f docker-compose.discord.yml)
fi
if [ "$WITH_NETEASE" = "true" ]; then
  COMPOSE_ARGS+=(--profile netease)
fi

if [ "$NO_START" -eq 1 ]; then
  ok "配置文件已就绪（--no-start 模式跳过启动）。手动启动命令："
  printf '  cd %s && docker compose' "$(pwd)"
  printf ' %s' "${COMPOSE_ARGS[@]}"
  printf ' up -d\n'
  exit 0
fi

# 8. Export registry vars for compose interpolation and start stack
export TSBOT_IMAGE_REGISTRY="$IMAGE_REGISTRY"
export TSBOT_IMAGE_NAMESPACE="$IMAGE_NAMESPACE"
export TSBOT_IMAGE_REPO="neteasetsbot"
export TSBOT_IMAGE_TAG="$IMAGE_TAG"

info "正在拉取镜像并启动容器..."
docker compose "${COMPOSE_ARGS[@]}" pull
docker compose "${COMPOSE_ARGS[@]}" up -d

# 9. Wait for backend health / initial admin password
info "等待后端就绪（最多 45 秒）..."
READY=0
for _ in $(seq 1 30); do
  if has_cmd curl && curl -fsS --max-time 2 http://127.0.0.1:8009/health >/dev/null 2>&1; then
    READY=1
    break
  fi
  sleep 1.5
done

HOST_IP="$(detect_host_ip)"
INIT_PW_FILE="./logs/initial-admin-password.txt"
INIT_PW=""
if [ -f "$INIT_PW_FILE" ]; then
  INIT_PW="$(tr -d '\r\n' < "$INIT_PW_FILE" 2>/dev/null || true)"
fi

printf '\n%b=====================================================%b\n' "$C_BOLD$C_GREEN" "$C_RESET"
if [ "$READY" -eq 1 ]; then
  printf '%b  NeteaseTSBot 启动成功！%b\n' "$C_BOLD$C_GREEN" "$C_RESET"
else
  printf '%b  容器已启动（后端仍在初始化中，可稍候几秒刷新）%b\n' "$C_BOLD$C_YELLOW" "$C_RESET"
fi
printf '%b=====================================================%b\n\n' "$C_BOLD$C_GREEN" "$C_RESET"

printf '  Web 控制台（本机）:  http://127.0.0.1:8080\n'
if [ "$HOST_IP" != "127.0.0.1" ]; then
  printf '  Web 控制台（局域网）: http://%s:8080\n' "$HOST_IP"
fi
printf '  管理员用户名:        admin\n'
if [ -n "$INIT_PW" ]; then
  printf '  初始一次性密码:      %b%s%b\n' "$C_BOLD$C_YELLOW" "$INIT_PW" "$C_RESET"
  printf '  （首次登录后将强制修改密码，改密后该密码文件自动删除）\n'
else
  printf '  查看初始密码命令:    cat %s/logs/initial-admin-password.txt\n' "$(pwd)"
  printf '  （若为已有部署升级，请继续使用原管理员密码）\n'
fi

printf '\n下一步：\n'
printf '  1. 打开上方 Web 控制台，使用 admin 登录并修改初始密码\n'
if [ "$DRIVER" = "discord" ]; then
  printf '  2. 进入「系统配置 → Discord 语音驱动」填写 Bot Token 并点击「应用并检查」\n'
else
  printf '  2. 进入「系统配置 → TeamSpeak 连接」填写服务器地址、端口与昵称并点击「应用并检查」\n'
fi
if [ "$WITH_NETEASE" = "true" ]; then
  printf '  3. 网易云音乐 API 已随栈启动并自动对接 http://ncm-api:3000/，可直接在搜索页试播\n'
else
  printf '  3. QQ 音乐、B 站、酷狗直连与 YouTube 开箱即用；如需网易云，可随时加上 --profile netease 启动\n'
fi
printf '\n常用运维命令（在 %s 目录下执行）：\n' "$(pwd)"
printf '  一键升级:   ./update.sh\n'
printf '  查看日志:   docker compose %s logs -f\n' "${COMPOSE_ARGS[*]}"
printf '  停止服务:   docker compose %s down\n\n' "${COMPOSE_ARGS[*]}"

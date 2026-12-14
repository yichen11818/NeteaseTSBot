# Docker Compose 部署指南

如果你更习惯直接使用 `docker compose` 管理编排文件，本页提供所有官方预构建与源码构建组合。

## 前置要求

- Docker Engine + Docker Compose v2（`docker compose version` 可用）
- 预构建镜像同时支持 **`linux/amd64`** 与 **`linux/arm64`**（自 `v1.3.0` 与 `latest` 起提供双架构 Manifest，树莓派 / ARM VPS 均可直接运行）

## 方案 A：预构建镜像（最推荐）

```bash
git clone https://github.com/yichen11818/NeteaseTSBot.git
cd NeteaseTSBot
cp tsbot.env.example tsbot.env
```

::: tip 关于 `TSBOT_COOKIE_KEY`
你可以按注释把 `tsbot.env` 中的 `TSBOT_COOKIE_KEY` 改为 `openssl rand -hex 32` 生成的值；如果直接保持模板原样或留空，后端首次启动也会自动生成 256-bit 随机密钥并持久化保存在 `./data/.cookie_key`（已有旧部署升级时请务必保留原密钥，切勿随意替换）。
:::

### 1. 基础启动（TeamSpeak 3/6，不含网易云 API）

```bash
docker compose -f docker-compose.prebuilt.yml up -d
```

### 2. 基础启动 + 同时拉起网易云 API（自动对接）

```bash
docker compose -f docker-compose.prebuilt.yml --profile netease up -d
```

- 自动拉起 `ncm-api`（默认 `moefurina/neteasecloudmusicapi:latest`），仅在 Docker 内网通信，不对外暴露 `3000` 端口。
- 当数据库内「网易云 API 地址」仍为默认值 `http://127.0.0.1:3000/` 时，后端启动后会自动探测并对接为 `http://ncm-api:3000/`。

### 3. Discord 语音驱动（支持强制 DAVE E2EE）

```bash
# Discord 驱动（不含网易云 API）
docker compose -f docker-compose.prebuilt.yml -f docker-compose.discord.yml up -d

# Discord 驱动 + 网易云 API
docker compose -f docker-compose.prebuilt.yml -f docker-compose.discord.yml --profile netease up -d
```

### 4. 切换镜像源或固定版本

::: code-group

```bash [固定版本（如 v1.4.1）]
TSBOT_IMAGE_TAG=v1.4.1 docker compose -f docker-compose.prebuilt.yml up -d
```

```bash [改用 GHCR]
TSBOT_IMAGE_REGISTRY=ghcr.io \
TSBOT_IMAGE_NAMESPACE=yichen11818 \
docker compose -f docker-compose.prebuilt.yml up -d
```

```bash [自定义 Docker Hub 加速域名]
TSBOT_IMAGE_REGISTRY=docker.1ms.run \
TSBOT_IMAGE_NAMESPACE=yumi118 \
docker compose -f docker-compose.prebuilt.yml up -d
```

:::

::: warning 注意 Docker Hub 与 GHCR 命名空间不同
- Docker Hub 命名空间是 **`yumi118`**（`docker.io/yumi118/neteasetsbot-*`）
- GHCR 命名空间是 **`yichen11818`**（`ghcr.io/yichen11818/neteasetsbot-*`）
:::

---

## 方案 B：本地源码构建 Docker 镜像

适合修改代码后自行构建镜像：

```bash
cp tsbot.env.example tsbot.env
docker compose up -d --build
```

搭配 Discord 驱动本地构建：

```bash
docker compose -f docker-compose.yml -f docker-compose.discord.yml up -d --build
```

---

## 方案 C：All-in-One 单容器部署（一条 `docker run`，免 Compose）

适合喜欢「单容器一把梭」的新手、轻量云主机、群晖/绿联/Portainer 单容器面板或只开放一个 `8080` 端口的场景。镜像同时内置 **Web 控制台 + FastAPI 后端 + Rust TS3/TS6 与 Discord DAVE 语音引擎 + 可选网易云 API（`@mf-creations/neteasecloudmusicapi`）**，支持 `linux/amd64` 与 `linux/arm64`：

::: code-group

```bash [docker run 一行启动（含内置网易云 API）]
docker run -d --name tsbot --restart unless-stopped \
  -p 8080:8080 \
  -v ./data:/app/data \
  -v ./logs:/app/logs \
  -v ./music:/app/music:ro \
  -e TSBOT_ENABLE_NCM_API=true \
  yumi118/neteasetsbot-aio:latest
```

```bash [docker-compose.aio.yml 单服务编排]
TSBOT_ENABLE_NCM_API=true docker compose -f docker-compose.aio.yml up -d
```

```bash [GHCR 镜像 + Discord 语音驱动]
docker run -d --name tsbot --restart unless-stopped \
  -p 8080:8080 \
  -v ./data:/app/data \
  -v ./logs:/app/logs \
  -v ./music:/app/music:ro \
  -e TSBOT_VOICE_DRIVER=discord \
  -e TSBOT_ENABLE_NCM_API=true \
  ghcr.io/yichen11818/neteasetsbot-aio:latest
```

:::

- `TSBOT_ENABLE_NCM_API` 默认 `false`；设为 `true` 时自动在容器内部 `127.0.0.1:3000` 拉起增强版网易云 API（自动清空代理变量），后端默认地址 `http://127.0.0.1:3000/` 直接连通，无需额外配置。
- 未配置 `TSBOT_COOKIE_KEY` 时自动在 `/app/data/.cookie_key` 生成并持久化随机 256-bit 密钥。
- 多服务器统一管理或独立扩缩容场景，仍推荐使用多容器方案 A 或 [多服务器指南](/guide/multi-server)。

---

## 默认端口、挂载卷与安全网络设计

| 服务 | 默认暴露端口 | 说明 |
| --- | --- | --- |
| `web` | `8080:8080` | Nginx 托管 Web 控制台，并将 `/api/*` 反向代理至 `backend` |
| `backend` | `8009:8009` | FastAPI 后端与外部 REST API（仅需公网开放 8080 时可按需改为 `127.0.0.1:8009:8009`） |
| `voice-service` | **不发布宿主机端口** | 语音 gRPC 无应用层认证，默认仅在 Docker 内网由 `backend` 通过 `voice-service:50051` 访问 |
| `ncm-api`（可选） | **不发布宿主机端口** | `--profile netease` 启动，仅在 Docker 内网提供 `http://ncm-api:3000/` |

持久化目录说明：

- `./data:/app/data` — SQLite 数据库 `tsbot.db`、自动生成的 `.cookie_key`、上传的图标/头像与等级库 `levels.db`
- `./logs:/app/logs` — 服务日志、初始管理员密码 `initial-admin-password.txt`、`voice-service.json`、TS 机器人身份 `identity.json`
- `./music:/app/music:ro` — 只读本地音频库挂载目录（支持同名 `.lrc` 歌词）

### 宿主机调试 gRPC（仅本机开发）

需要从宿主机直连容器内 gRPC 时，可显式叠加仅绑定回环地址的调试文件：

```bash
docker compose -f docker-compose.prebuilt.yml -f deploy/compose/docker-compose.voice-debug.yml up -d
```

结束调试后请去掉 `-f deploy/compose/docker-compose.voice-debug.yml` 重新执行 `up -d`。**切勿把未认证的 `50051` gRPC 端口发布到公网。**

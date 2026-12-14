# Docker Compose Guide

Prebuilt multi-architecture images (`linux/amd64` and `linux/arm64`) are published to both Docker Hub (`docker.io/yumi118/neteasetsbot-*`) and GHCR (`ghcr.io/yichen11818/neteasetsbot-*`).

## Prebuilt Stack

```bash
git clone https://github.com/yichen11818/NeteaseTSBot.git
cd NeteaseTSBot
cp tsbot.env.example tsbot.env

# TeamSpeak 3/6 (without NetEase API)
docker compose -f docker-compose.prebuilt.yml up -d

# TeamSpeak 3/6 + bundled NetEase API (auto-wired to http://ncm-api:3000/)
docker compose -f docker-compose.prebuilt.yml --profile netease up -d

# Discord DAVE E2EE voice driver + NetEase API
docker compose -f docker-compose.prebuilt.yml -f docker-compose.discord.yml --profile netease up -d
```

## Switch Registry or Pin Version

```bash
# Use GHCR (note namespace is yichen11818 on GHCR, yumi118 on Docker Hub)
TSBOT_IMAGE_REGISTRY=ghcr.io TSBOT_IMAGE_NAMESPACE=yichen11818 \
  docker compose -f docker-compose.prebuilt.yml up -d

# Pin a specific release tag
TSBOT_IMAGE_TAG=v1.4.1 docker compose -f docker-compose.prebuilt.yml up -d
```

## Build from Source

```bash
docker compose up -d --build
```

## All-in-One Single Container (One `docker run`, No Compose Needed)

Bundles Nginx Web UI (`8080`), FastAPI backend, Rust TS3/TS6 & Discord DAVE voice drivers, and an optional built-in NetEase Cloud Music API (`@mf-creations/neteasecloudmusicapi`) in one multi-arch (`amd64` / `arm64`) image:

```bash
docker run -d --name tsbot --restart unless-stopped \
  -p 8080:8080 \
  -v ./data:/app/data \
  -v ./logs:/app/logs \
  -v ./music:/app/music:ro \
  -e TSBOT_ENABLE_NCM_API=true \
  yumi118/neteasetsbot-aio:latest
```

Or via single-service Compose: `TSBOT_ENABLE_NCM_API=true docker compose -f docker-compose.aio.yml up -d` (also published at `ghcr.io/yichen11818/neteasetsbot-aio:latest`; set `-e TSBOT_VOICE_DRIVER=discord` for Discord).

## Network & Ports

- `web`: `8080:8080` (Nginx + Web UI + `/api/*` reverse proxy)
- `backend`: `8009:8009` (FastAPI backend & REST API)
- `voice-service`: **internal only (`voice-service:50051`)** — gRPC has no application-layer authentication and is never published by default. For local host debugging only, overlay `-f deploy/compose/docker-compose.voice-debug.yml` (loopback `127.0.0.1:50051` only).
- `ncm-api` (`--profile netease`): **internal only (`http://ncm-api:3000/`)** with proxy env vars cleared by default.

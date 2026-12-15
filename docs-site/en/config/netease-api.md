# NetEase Cloud Music API Repositories & One-Click Launch

QQ Music, Kugou Direct, Bilibili, YouTube (`yt-dlp`), Spotify link bridge, Jellyfin, Direct URL/Radio, and Local Audio work **without** any extra API container. Only **NetEase Cloud Music** requires an external Node API container.

## Upstream Repositories & Images

| Variant | Upstream GitHub Repo | Docker Image | npm One-Liner | Notes |
| --- | --- | --- | --- | --- |
| **Re-Enhanced (Active Default)** | [MFC-Creations/NeteaseCloudMusicApi](https://github.com/MFC-Creations/NeteaseCloudMusicApi) | `moefurina/neteasecloudmusicapi:latest` (`amd64/arm64`) | `npx @mf-creations/neteasecloudmusicapi` (Node ≥ 22) | Actively maintained revival (MFC-Creations & MoeFurina); default in NeteaseTSBot |
| **Original (Archived)** | [Binaryify/NeteaseCloudMusicApi](https://github.com/Binaryify/NeteaseCloudMusicApi) | `binaryify/netease_cloud_music_api:latest` | `npx NeteaseCloudMusicApi@latest` | Classic upstream image (fallback option) |

## Four One-Click Launch Options

### 1. Bundled with One-Click Installer (Recommended)

Run `install.sh` or `install.ps1` and answer **Y** to NetEase API; it automatically starts `--profile netease` and sets `TSBOT_NETEASE_API_BASE=http://ncm-api:3000/`.

### 2. Bundled Compose Profile (Auto-Wired)

```bash
docker compose -f docker-compose.prebuilt.yml --profile netease up -d
```

When `backend.netease_api_base` is still at its default (`http://127.0.0.1:3000/`), the backend probes `http://ncm-api:3000/search/default` on startup and wires it automatically.

### 3. Standalone Compose (`deploy/ncm-api/`)

```bash
cd deploy/ncm-api
docker compose up -d

# Expose to LAN / remote TSBot instances
NCM_API_BIND=0.0.0.0 NCM_API_PORT=3000 docker compose up -d
```

### 4. All-in-One Single Container (Built-in Toggle) or Standalone `docker run`

```bash
# Single-container AIO with built-in NetEase API (loopback 127.0.0.1:3000 inside container)
docker run -d --name tsbot --restart unless-stopped \
  -p 8080:8080 \
  -v ./data:/app/data -v ./logs:/app/logs -v ./music:/app/music:ro \
  -e TSBOT_ENABLE_NCM_API=true \
  yumi118/neteasetsbot-aio:latest

# Or run standalone ncm-api container
docker run -d --name tsbot-ncm-api --restart unless-stopped \
  -p 127.0.0.1:3000:3000 \
  -e http_proxy= -e https_proxy= -e no_proxy= \
  -e HTTP_PROXY= -e HTTPS_PROXY= -e NO_PROXY= \
  moefurina/neteasecloudmusicapi:latest
```

## Address Mapping & Pitfalls

| Topology | NetEase API Base URL |
| --- | --- |
| Same Compose stack (`--profile netease`) | `http://ncm-api:3000/` (auto-wired) |
| Source TSBot + local `ncm-api` | `http://127.0.0.1:3000/` |
| Docker TSBot + host `ncm-api` | `http://host.docker.internal:3000/` |
| Remote host / residential NAS | `http://<host-ip>:3000/` |

- **Proxy env trap**: Node's `request` client honors `http_proxy` / `https_proxy`; our Compose templates explicitly clear all 6 proxy env vars to prevent random request failures.
- **Overseas VPS risk control (`-460` / `-462`)**: With `MFC-Creations/NeteaseCloudMusicApi`, enable **Random Mainland CN IP (`randomCNIP`)** under **System Settings → NetEase Cloud Music** (or set `TSBOT_NETEASE_RANDOM_CN_IP=true` / `ENABLE_RANDOM_CN_IP=true`). Hosting `ncm-api` on a residential/Mainland host and scanning QR login under **Music Membership Login** further minimizes blocks.

## Enhanced Capabilities with `MFC-Creations/NeteaseCloudMusicApi`

All features below work automatically with `moefurina/neteasecloudmusicapi:latest` (and the AIO container's built-in API) while gracefully falling back on older API servers:

- **Random CN IP Anti-Risk (`randomCNIP`)**: One-click toggle in **System Settings → NetEase Cloud Music** to mitigate `-460`/`-462` blocks on overseas VPS hosts.
- **Grey Track & 30s VIP Trial Auto-Unblock (`/song/url/match`)**: Opt-in toggle (with optional source priority such as `pyncmd,kuwo,kugou,qq,migu`) that resolves full playable streams when NetEase returns a blocked track or 30s VIP preview.
- **Word-by-Word YRC Lyrics + Romaji & Translations (`/lyric/new`)**: Renders karaoke per-word progression, bilingual translations, and a toggleable romaji line across fullscreen player themes (including AMLL Liquid Glass).
- **Cloud Search (`/cloudsearch`)**: Richer covers, artist metadata, and VIP indicators with fewer follow-up requests (auto-falls back to `/search`).
- **Vivid Surround (`vivid`) Audio Quality**: Added to both server defaults and per-user quality selectors.
- **Official Charts, Daily Picks & Personal FM**: Built-in NetEase Discovery panel on the Search view for browsing official Toplists, queuing Daily Recommendations, and refreshing Personal FM.

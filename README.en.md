# TSBot · TeamSpeak 3 / 6 Music Bot

[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Platform](https://img.shields.io/badge/platform-Linux-informational)
[![Release](https://img.shields.io/github/v/release/yichen11818/NeteaseTSBot)](https://github.com/yichen11818/NeteaseTSBot/releases/latest)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)
[![中文 README](https://img.shields.io/badge/README-%E4%B8%AD%E6%96%87-red)](README.md)

Listen together in your TeamSpeak channel. Search and queue **Netease Cloud Music, QQ Music, and Bilibili audio** through chat commands or a Web console.

**NeteaseTSBot** supports **TeamSpeak 3 / 6**, with playback queues, lyrics, and prebuilt Docker images for self-hosting.

**v1.2.0 update:** 16 WCAG-verified console themes with a theme-adaptive waveform logo, 5 fullscreen playback layouts (split, stage, lyric-sweep, vinyl, cassette) with custom GL/Canvas dynamic backdrops and album cover palette extraction, Chinese-localized Ambient Studio & matching floating Audio Effects drawer, aligned library grids, and an enriched offline demo. [Release notes](docs/releases/v1.2.0.md).

**Multiple servers, one project:** one Web console can manage independent TeamSpeak bots, each with its own queue, volume, channel, music accounts, administrator and persistent data. Copy `servers.example.json` to `servers.json`, run `python scripts/multi_server.py --init-env`, then build and start the generated Compose project from source. Use the Web server selector to switch bots. See the [operations guide](HOWTOSTART.md#一个项目连接多个-teamspeak-服务器) for setup, migration and verification scope. The existing startup scripts remain single-server entry points. Generated services include health checks, restart-on-exit policies and log rotation. The shared Web gateway starts independently of instance health, so one unavailable instance cannot block the management entry point.

[Get started](#start-with-prebuilt-docker-images) · [API reference](docs/API.md) · [Contribute](CONTRIBUTING.md) · [Report an issue](https://github.com/yichen11818/NeteaseTSBot/issues/new/choose) · [中文](README.md)

**[Try the live demo →](https://yichen11818.github.io/NeteaseTSBot/)** Explore simulated search, queues, and lyrics without installing anything. The demo does not play real audio. [Demo deployment guide](docs/DEMO.md).

![TSBot Web console](docs/1.png)

## Start with prebuilt Docker images

You need a Linux host, Docker Compose, and a reachable TeamSpeak 3 / 6 server. Existing installations should keep their environment file, database, and encryption key when upgrading.

```bash
git clone https://github.com/yichen11818/NeteaseTSBot.git
cd NeteaseTSBot
cp tsbot.env.example tsbot.env
```

Replace `TSBOT_COOKIE_KEY` in `tsbot.env` with your own random key (generate one with `openssl rand -hex 32`), then start:

```bash
docker compose -f docker-compose.prebuilt.yml up -d
docker compose -f docker-compose.prebuilt.yml ps
```

1. Open `http://<server-address>:8080`.
2. Read the initial password from `logs/initial-admin-password.txt` on the host, sign in as `admin`, and change the password.
3. Set your TeamSpeak server, channel, and music sources in the Web system settings. Apply the configuration and check that the bot joins your channel.
   First-time administrators enter the setup wizard after changing their password; it saves and applies configuration, then checks Voice, TeamSpeak, and the optional Netease API separately.
4. Search and queue a track in the Web console, or send `help` to the bot in TeamSpeak.

Netease features require your own `NeteaseCloudMusicApi` service. QQ Music and Bilibili adapters are built in. Some features require a platform login; playback depends on account permissions and platform restrictions.

For troubleshooting, run `docker compose -f docker-compose.prebuilt.yml logs --tail=100 backend voice-service`. See [source installation](#quick-start-recommended) and [Docker options](#docker-deployment) for more detail.

The **PCM prefetch limit (seconds)** setting is available under system settings → advanced → services and logs. It defaults to 5 seconds and accepts integers from 1 to 30. It bounds decoded audio held ahead of playback for every source; a full buffer makes the reader wait without discarding frames or limiting track duration. This limit controls the bounded reader channel itself, without an additional PCM queue; the decoder/process have their own overhead, so this is not a total process-memory limit.

Save stages the change; Apply restarts Voice and interrupts active playback, following the existing Voice settings flow. `TSBOT_VOICE_PCM_BUFFER_SECONDS` seeds a new database setting or configures standalone Voice; existing persisted settings take precedence. Missing, non-integer or out-of-range standalone values fall back to 5 seconds. Unlimited buffering is not supported.

## Help build TSBot

Deployment reports, reproducible bug reports, documentation, translations, and code are welcome. See the [contribution guide and starter tasks](CONTRIBUTING.md); you can work on one component at a time. Issues and pull requests in English or Chinese are welcome.

If TSBot helps you, consider starring the repository. To receive release notifications, choose **Watch → Custom → Releases** on GitHub.

## Features

TSBot is a TeamSpeak based music bot; the `voice-service` primary client connection already supports TS6 (historical env var names remain `TSBOT_TS3_*`). It provides:

- **TeamSpeak voice playback** (connects to TeamSpeak servers and plays audio via `voice-service`; primary client connection supports TS3/TS6)
- **Queue and playback control** (pause/resume/next/previous, volume, etc.); the volume bar supports dragging, arrow keys and the mouse wheel (about 2% per notch) and shows the percentage, and output effects are adjustable from the player popover or Settings → Output effects
- **Four playback modes** (in-order, shuffle, list loop, single loop) selected from a menu in the player; in-order keeps the queue and stops at the end, list loop wraps, single loop repeats the current track
- **Netease music search/playlists/likes/lyrics** (via external `NeteaseCloudMusicApi`)
- **QQ Music search/playlists/lyrics/play URLs** (built into backend; login-required features can be configured from the web console)
- **Bilibili video search and audio playback** (built-in adapter and local audio cache; available subtitles can be displayed on the lyrics page)
- **Web console** (Vue 3 frontend for search/queue/lyrics/settings)
- **External integration API** (`/external/*` for search, queue, status, and playback history; see [API documentation](docs/API.md))

<details>
<summary>More screenshots</summary>

![TSBot screenshot 2](docs/2.png)
![TSBot screenshot 3](docs/3.png)
![TSBot screenshot 4](docs/4.png)
![TSBot screenshot 5](docs/5.png)

</details>

## Why TSBot (Pain Points and Goals)

This project aims to solve the "dependency hell" and maintainability issues of older setups.

A common old stack looked like this:

- `TS3AudioBot`
- `NeteaseCloudMusicApi`
- `TS3AudioBot-NetEaseCloudmusic-plugin`

In practice, this stack often suffers from:

- **Heavy coupling**: the three pieces are tightly bound by versions, interfaces, and runtime assumptions, making deployment and troubleshooting expensive.
- **Hard API replacement/updates**: Netease-related APIs change frequently, and replacing/upgrading API logic can cascade into bot core or plugin code.
- **Critical plugin disappearance**: if `TS3AudioBot-NetEaseCloudmusic-plugin` becomes unavailable, the whole chain breaks and can no longer be maintained.

TSBot redraws those boundaries:

- **Voice and business logic are decoupled**: `voice-service` only handles "connect to TeamSpeak + play audio", exposing a stable gRPC control surface.
- **Netease is a replaceable dependency**: backend talks to an external `NeteaseCloudMusicApi` service configured in Web system settings; future replacements/upgrades are largely isolated in backend adapters.
- **Maintainable and evolvable architecture**: frontend/backend/voice-service can iterate independently, reducing single-point breakage.

The project has 3 components:

- **backend/**: Python/FastAPI backend (queue/search/Netease + QQ Music integration/voice control)
- **voice-service/**: Rust voice service (TeamSpeak connection + audio playback, exposes gRPC to backend)
- **web/**: Vue 3 + Vite frontend (web console/player UI)

More docs:

- `HOWTOSTART.md` (deployment/run guide)
- `LOGGING.md` (unified logging system)
- `web/README.md` (frontend details)

## System Requirements

- **Linux** (Ubuntu 20.04+ recommended)
- **Python**: 3.8+
- **Node.js**: 16+
- **Rust**: 1.70+ (for `voice-service`)

Music source dependency notes:

- **NeteaseCloudMusicApi** (required only for Netease features; self-hosted HTTP service)
- **QQ Music** (built into backend; user playlists and more stable song URLs usually require an admin QQ Music cookie)

## Architecture Overview

```text
   [web (Vue3)]  <--HTTP-->  [backend (FastAPI)]  <--gRPC-->  [voice-service (Rust)]  -->  TeamSpeak (TS3/TS6)
                                 |
                                 | HTTP
                                 v
                        [NeteaseCloudMusicApi]
```

## TeamSpeak / TS6 Support

- The `voice-service` primary client connection path already supports TeamSpeak login, channel join, text messaging, and audio playback against TS3/TS6 servers.
- Configure TeamSpeak connections in Web system settings. Historical `TSBOT_TS3_*` environment values are imported once when the corresponding database settings do not yet exist.
- The code still contains an optional legacy `ServerQuery` fallback used only for old-style `client_description` updates; it is not the TS6 HTTP(S) Query interface.

## Netease Support (Optional, via `NeteaseCloudMusicApi`)

### TeamSpeak playlist commands

- `playlist <keywords>` searches Netease playlists and shows up to five results.
- `select <number>` adds a result from your latest search; results are scoped to your TeamSpeak user and expire after five minutes.
- `playlist id:<ID>` adds a Netease playlist directly, without searching first; for example, `playlist id:123456789`. The ID must be a positive integer. The Chinese alias is `歌单 id:<ID>`.
- A bare numeric argument, such as `playlist 123456789`, remains a keyword search. Direct ID import preserves your previous search results for subsequent `select` commands.
- Both import paths use the same queue behavior: available tracks are added, and playback starts if the player is idle. Playlist visibility and playable tracks depend on the music account and upstream permissions.

This project does **not** directly call Netease official APIs. Instead, it forwards through your own `NeteaseCloudMusicApi` deployment.

- **NPM**: https://www.npmjs.com/package/NeteaseCloudMusicApi
- **Docs**: https://neteasecloudmusicapi.js.org/#/

After deployment, set the Netease API URL in Web system settings (for example, `http://127.0.0.1:3000/` for a source installation on the same host).

Common deployment options (choose one, exact args follow upstream docs):

```bash
# Option A: start directly with npx
npx NeteaseCloudMusicApi@latest

# Option B: use Docker (common image: binaryify/neteasecloudmusicapi)
# docker run -d --name ncm-api -p 3000:3000 binaryify/neteasecloudmusicapi
```

It is recommended to deploy this service where **backend can reach it** (same host `127.0.0.1:3000` or an internal network address).

## QQ Music Support (Built-in)

QQ Music support is provided directly by the backend; you do not need to deploy a separate QQ Music API service.

- Search, song details, playlists, lyrics, album/artist/MV information are already exposed by backend endpoints.
- Play URLs, user playlists, and other login-required features usually need an admin QQ Music cookie.
- Admins can scan a QR code in the web console, or call `/admin/qqmusic/*` APIs to store/confirm the cookie.

## Quick Start (Recommended)

### 1) Configure Environment Variables

Copy the template and edit:

```bash
cp tsbot.env.example tsbot.env
```

For a new installation, set `TSBOT_COOKIE_KEY` to your own random key. Keep the same key when upgrading so stored credentials remain readable.

The backend generates an initial password for `admin`, writes it to `logs/initial-admin-password.txt`, and requires a password change on first login. Configure TeamSpeak, music sources, platform logins, and external API tokens in the Web system settings, then apply the configuration. Saving settings alone does not apply them to running services.

If you lose the admin password, run this on the server from the project root (using the backend environment created below):

```bash
backend/.venv/bin/python -m backend.admin_cli reset-password
```

The environment file retains startup settings for the database, listening addresses, Web proxy, and development ports. Old `TSBOT_TS3_*` and music-source environment values are imported only when their database settings do not exist. `TSBOT_ADMIN_TOKEN` is a legacy one-time initialization input, not an ongoing admin API credential.

### 2) Install Dependencies

Backend (Python):

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# Optional: Bilibili AI-subtitle fallback (disabled by default, can also be
# installed from the console with one click)
# pip install -r requirements-optional.txt
# python -m playwright install chromium
cd ..
```

Frontend (Node):

```bash
cd web
npm install
cd ..
```

Voice service (Rust):

```bash
# Install Rust if not installed
# https://rustup.rs/

# Build voice-service
make voice-build
```

You can also use the convenience targets added to the repository:

```bash
make backend-setup
make web-build
make all
```

### 3) Foreground Startup (production-style)

Run in 3 terminals:

```bash
./run-voicemake.sh
```

```bash
./run-backend.sh
```

```bash
./run-web.sh
```

These scripts automatically read root `tsbot.env`. `run-web.sh` now builds the frontend bundle first, then serves it with `vite preview` on `TSBOT_WEB_PORT` (default `8080`).

### 4) One-Command Startup (`nohup`, recommended for remote servers)

```bash
chmod +x ./nohup-start.sh ./nohup-stop.sh ./nohup-status.sh

# Start (launches voice/backend/web and writes logs to logs/)
./nohup-start.sh

# Check status (ports + log paths)
./nohup-status.sh

# Stop
./nohup-stop.sh
```

### 5) Local Development Startup (with reload / dev server)

Run in 3 terminals:

```bash
./run-voicemake.sh
```

```bash
backend/.venv/bin/uvicorn backend.main:app --reload --reload-exclude "backend/_generated/*" --host 127.0.0.1 --port 8009
```

```bash
npm --prefix web run dev
```

Local development uses `http://127.0.0.1:5173` by default and proxies `/api` to the backend.

<p align="center">
  <b>🌟 推荐项目 / Related Project</b><br><br>
  <a href="https://github.com/EchoSixHIYA/WebSpeak-client-for-TeamSpeak">
    <img src="https://gh-card.dev/repos/EchoSixHIYA/WebSpeak-client-for-TeamSpeak.svg?fullname=true" alt="WebSpeak-client-for-TeamSpeak" />
  </a>
</p>

## Docker Deployment

The repository now includes:

- `docker-compose.yml`
- `docker-compose.prebuilt.yml`
- `Dockerfile.backend`
- `Dockerfile.voice-service`
- `Dockerfile.web`

### 1) Prepare env file

```bash
cp tsbot.env.example tsbot.env
```

If your `NeteaseCloudMusicApi` runs on the host machine, set its URL to `http://host.docker.internal:3000/` in Web system settings after startup.

### 2) Build and run

```bash
docker compose up -d --build
```

### 3) Inspect

```bash
docker compose ps
docker compose logs -f backend
docker compose logs -f web
```

### 4) Stop

```bash
docker compose down
```

Compose starts 3 services by default:

- `voice-service` (`50051` inside the container network only; see [local debugging](HOWTOSTART.md#docker-运行))
- `backend` (`8009`)
- `web` (`8080`, Nginx serves the production frontend bundle and reverse-proxies `/api/*` to backend)

### 5) Use published images directly (Docker Hub / GHCR)

If you do not want to build locally, you can consume the prebuilt images published by GitHub Actions. The repository also ships `docker-compose.prebuilt.yml`, which pulls the official Docker Hub images by default:

```bash
# Docker Hub (default latest)
docker compose -f docker-compose.prebuilt.yml up -d

# Pin a release tag, for example v0.4.0
TSBOT_IMAGE_TAG=v0.4.0 docker compose -f docker-compose.prebuilt.yml up -d

# Switch to GHCR
TSBOT_IMAGE_REGISTRY=ghcr.io \
TSBOT_IMAGE_NAMESPACE=yichen11818 \
docker compose -f docker-compose.prebuilt.yml up -d
```

Image naming format (the Docker Hub namespace is `yumi118`; the current GitHub Packages / GHCR owner is `yichen11818`; forks can override via env vars):

- `docker.io/<namespace>/neteasetsbot-backend:<tag>`
- `docker.io/<namespace>/neteasetsbot-web:<tag>`
- `docker.io/<namespace>/neteasetsbot-voice-service:<tag>`
- `ghcr.io/<owner>/neteasetsbot-backend:<tag>`
- `ghcr.io/<owner>/neteasetsbot-web:<tag>`
- `ghcr.io/<owner>/neteasetsbot-voice-service:<tag>`

Notes:

- GitHub **Packages** only shows GHCR packages, so it stays empty if you only push to Docker Hub.
- Seeing **3 image repositories** is expected because the project publishes `backend`, `web`, and `voice-service` separately.
- GitHub **Releases** also includes `tsbot-<version>-linux-amd64.tar.gz` and `SHA256SUMS.txt`; those are downloadable bundles, not container images. From v1.0.0, bundles include all tracked sources, multi-server deployment tools, the compiled Voice binary and Web assets. See the operations guide for usage.

## Default Ports

- **voice-service gRPC**: `127.0.0.1:50051`
- **backend**: `127.0.0.1:8009` (`TSBOT_PORT`)
- **web (production / Docker / run-web.sh)**: `127.0.0.1:8080` (`TSBOT_WEB_PORT`)
- **web (local dev server)**: `127.0.0.1:5173` (`VITE_DEV_PORT`)

Backend OpenAPI docs:

- `http://127.0.0.1:8009/docs`

## Platform Login State (Netease / QQ Music / Bilibili)

Use **System settings → Music membership login** to manage platform logins. Cookies are encrypted in the database. The old `/cookie` page redirects to this settings section.

### Bilibili

The built-in adapter supports video search and audio playback, with local audio caching. Administrator login is available through QR code or manual cookie entry. With a cookie, the player API returns AI subtitle tracks directly. The Chromium fallback is optional and off by default: it only renders the page when the player API returns no tracks, and can be installed from the same card. The backend Docker image no longer bundles Chromium; build with `--build-arg INSTALL_PLAYWRIGHT=1` to bake it in.


### Netease Cookie

Personal account cookies are stored in the browser and scoped to each server in multi-server mode. The account page and liked songs use the same storage entry point. Legacy global cookies migrate once; existing scoped credentials take precedence, and reading, replacing or clearing an account retires stale global credentials so another server cannot inherit them.

Liked songs can be searched by title, artist or album and sorted by original order, newest addition or name. The complete collection is fetched before showing the first 200 songs; scrolling reveals another 200. Search and sorting cover the entire fetched collection. Old paginated caches are reloaded; Refresh forces an update. Tracks without an upstream addition timestamp sort last, and detail or timestamp request failures are shown explicitly. Large collections may take longer on first load. The server selector supports keyboard navigation, narrow screens and dark mode.

For `auto` quality, a `-460` risk-control response triggers one standard-quality attempt, then a legacy endpoint attempt at 320000 bps only if standard is also blocked. Explicit quality selections do not downgrade automatically; unrelated upstream errors retain accurate diagnostics. See [provider quality behavior](docs/MUSIC_QUALITY.md).

Backend encrypts and stores the "admin Netease cookie" in database (`tsbot.db`) for:

- getting more stable song URLs (avoid anonymous restrictions on some endpoints)
- accessing features requiring login state (playlists, likes, etc.)

The Web console handles administrator authentication through `/auth/login`. Direct API clients must retain the admin session and include the session CSRF token on state-changing requests. Admin APIs include:

- `POST /admin/cookie`: store cookie
- `GET /admin/status`: check if cookie exists
- `GET /admin/account`: verify cookie validity

The frontend also provides a setup UI (see `web/README.md`).

### QQ Music Cookie

Backend also encrypts and stores the "admin QQ Music cookie" in database (`tsbot.db`) for:

- getting more stable QQ Music play URLs
- accessing login-required features such as user playlists and account info

The Web console handles administrator authentication through `/auth/login`. Direct API clients must retain the admin session and include the session CSRF token on state-changing requests. Admin APIs include:

- `GET /admin/qqmusic/status`: check if cookie exists
- `POST /admin/qqmusic/cookie`: store cookie manually
- `POST /admin/qqmusic/qr/confirm`: confirm QR login from the web UI and persist the cookie

The web console includes a QQ Music QR login flow.

## Logging

Logs are written to `logs/` by default:

- `logs/backend.log`
- `logs/voice.log`
- `logs/web.log`

See `LOGGING.md` for details (`scripts/log-viewer.sh` / `scripts/unified-logger.sh`).

## Project Structure

```text
.
├── backend/         # FastAPI backend
├── web/             # Vue3 frontend
├── voice-service/   # Rust voice service (gRPC + TeamSpeak)
├── proto/           # gRPC proto definitions
├── data/            # runtime data/config (e.g. config.json)
├── logs/            # runtime logs (created by startup scripts)
├── HOWTOSTART.md
├── LOGGING.md
└── tsbot.env.example
```

## FAQ

- **Is the web port 5173 or 8080?**
  - `5173` is the local Vite dev server (`npm --prefix web run dev` / `VITE_DEV_PORT`)
  - `8080` is the production foreground and Docker default (`run-web.sh` / `nohup-start.sh` / `TSBOT_WEB_PORT`)

- **Frontend request errors / cannot reach backend?**
  - Recommended default is `VITE_API_BASE=/api`, which is reverse-proxied by dev server / preview / Docker Nginx to backend
  - If you do not use same-origin proxying, set `VITE_API_BASE` explicitly or point `TSBOT_WEB_API_PROXY_TARGET` at the backend

- **Seeing a Vite host security error when accessing via domain?**
  - That is Vite host validation working as designed.
  - Set `TSBOT_WEB_ALLOWED_HOSTS="dev.example.com,.example.com"` in `tsbot.env` and only whitelist the domains you really need.

- **Backend cannot reach voice-service?**
  - Check `TSBOT_VOICE_GRPC_ADDR` is `127.0.0.1:50051`
  - Ensure `make voice-run` or `run-voicemake.sh` is running

- **Is TS6 fully supported?**
  - The primary client connection supports TS6. Configure it in Web system settings; historical `TSBOT_TS3_*` environment values are imported once for migration.
  - Legacy `TSBOT_TS3_SERVERQUERY_*` settings still map to the old ServerQuery fallback, not TS6 HTTP(S) Query.

## Contributors and Thanks

Thank you to everyone who has contributed code, documentation, proposals, bug reports, and testing in real deployments.
The acknowledgments below are based on commit, pull request, and issue history. Unmerged proposals are appreciated too; follow the linked PRs for their implementation status.

### Code and Maintenance

| Contributor | Contribution |
| --- | --- |
| [@yichen11818](https://github.com/yichen11818) | Project creation and maintenance, core features, deployment support, documentation, and community support. |
| [@BreadAira](https://github.com/BreadAira) | Fixes for Netease cookie parsing, Bilibili covers, shared audio files and Chromium in Docker deployments ([PR #9](https://github.com/yichen11818/NeteaseTSBot/pull/9), [Issue #8](https://github.com/yichen11818/NeteaseTSBot/issues/8)). |
| [@Marius128](https://github.com/Marius128) | Optional TeamSpeak user levels, Bilibili chat playback commands, and accompanying documentation and tests ([PR #19](https://github.com/yichen11818/NeteaseTSBot/pull/19)). |
| [@nitonitori](https://github.com/nitonitori) | Netease automatic quality fallback on risk-control errors, direct playlist ID imports, configurable playback recovery and cooldown, separate Netease and QQ Music quality defaults, configurable PCM prefetch with backpressure, and the backend Playwright image build fix ([PR #22](https://github.com/yichen11818/NeteaseTSBot/pull/22), [#23](https://github.com/yichen11818/NeteaseTSBot/pull/23), [#26](https://github.com/yichen11818/NeteaseTSBot/pull/26), [#27](https://github.com/yichen11818/NeteaseTSBot/pull/27), [#29](https://github.com/yichen11818/NeteaseTSBot/pull/29), [#31](https://github.com/yichen11818/NeteaseTSBot/pull/31), all merged). Thank you for the accompanying documentation, regression tests, and fixes addressing review findings. |
| [@ZhuMengMeng666](https://github.com/ZhuMengMeng666) | Per-server personal Netease cookie isolation, legacy bitrate fallback after automatic quality risk-control failures, multi-server health checks, restart policies and log rotation, liked-song search/sorting/incremental display, and server selector improvements ([PR #32](https://github.com/yichen11818/NeteaseTSBot/pull/32), [#33](https://github.com/yichen11818/NeteaseTSBot/pull/33), [#34](https://github.com/yichen11818/NeteaseTSBot/pull/34), [#35](https://github.com/yichen11818/NeteaseTSBot/pull/35), all merged). Thank you for improving multi-server operation and maintenance. |

### Proposals, Reports, and Verification

| Contributor | Contribution |
| --- | --- |
| [@yume2017cn](https://github.com/yume2017cn) | Proposed shuffle, playlist selection, queue clearing, and other chat commands; investigated search display and playback state. The chat requirements were subsequently reimplemented by the maintainer ([PR #10](https://github.com/yichen11818/NeteaseTSBot/pull/10)). |
| [@Yz017](https://github.com/Yz017) | Submitted a project organization proposal ([PR #12](https://github.com/yichen11818/NeteaseTSBot/pull/12), not merged). |
| [@Ideenaster](https://github.com/Ideenaster) | Detailed reproduction, root-cause analysis, a suggested fix, and playback verification for the repeat-all queue deletion bug ([Issue #13](https://github.com/yichen11818/NeteaseTSBot/issues/13)). |
| [@TICK077](https://github.com/TICK077) | Investigated Netease and QQ Music deployment, search, and login issues, providing logs and API results ([Issue #11](https://github.com/yichen11818/NeteaseTSBot/issues/11)). |
| [@screamingshark](https://github.com/screamingshark) | Reported and verified Docker frontend/backend connectivity issues and shared Netease VIP playback and API findings ([Issue #4](https://github.com/yichen11818/NeteaseTSBot/issues/4), [#7](https://github.com/yichen11818/NeteaseTSBot/issues/7)). |
| [@liufeng7375-spec](https://github.com/liufeng7375-spec) | Requested TS6 support and multi-bot management, and reported Netease QR login risk-control issues ([Issue #1](https://github.com/yichen11818/NeteaseTSBot/issues/1), [#3](https://github.com/yichen11818/NeteaseTSBot/issues/3), [#5](https://github.com/yichen11818/NeteaseTSBot/issues/5), [#6](https://github.com/yichen11818/NeteaseTSBot/issues/6)). |
| [@ZhuMengMeng666](https://github.com/ZhuMengMeng666) | Described the need to connect multiple TeamSpeak servers from a single multi-bot deployment ([Issue #18](https://github.com/yichen11818/NeteaseTSBot/issues/18)). |

Thanks also to everyone who tries, discusses, and shares the project. See [CONTRIBUTING.md](CONTRIBUTING.md) to get involved, or submit a PR to add any contribution we missed.

## License

See `LICENSE`.

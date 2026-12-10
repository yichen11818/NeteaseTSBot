# TSBot (NeteaseTSBot)

**Modern self-hosted TeamSpeak 3 / 6 & Discord multi-platform music bot** built with **Rust / Python (gRPC voice drivers) + FastAPI + Vue 3**.

- **GitHub Repository (MIT)**: https://github.com/yichen11818/NeteaseTSBot
- **Online Live Demo (EN / 中文)**: https://yichen11818.github.io/NeteaseTSBot/?lang=en
- **Documentation & Multi-Server Guide**: https://github.com/yichen11818/NeteaseTSBot/blob/main/HOWTOSTART.md
- **NAS / Panel App Stores (1Panel / CasaOS / Unraid / fnOS)**: https://github.com/yichen11818/NeteaseTSBot/tree/main/deploy/appstores

## Highlights

- **TeamSpeak 3 / 6 & Discord Voice**: Standalone Rust `voice-service` for native TS3/TS6 stereo Opus streaming, plus optional drop-in `discord-voice` driver (`docker-compose.discord.yml`, supports mandatory **DAVE E2EE** via `discord.py >= 2.7` + `davey`).
- **Universal Music Sources**: Built-in **`yt-dlp`** (YouTube, SoundCloud, podcasts, 1,000+ sites), **direct HTTP/HTTPS audio & radio streams** (with SSRF protection), **local audio library** (`/app/music`, sidecar `.lrc` lyrics), **QQ Music**, and **Bilibili Audio** (multi-P, collections/favorites up to 100 tracks, AI subtitles), plus optional external `NeteaseCloudMusicApi`.
- **Panoramic Web Player, Bilingual UI & 16 Themes**: English & Chinese i18n (`?lang=en`), 5 switchable fullscreen layouts (AMLL Liquid Glass, Vinyl Turntable, Hi-Fi Cassette Deck with 14-segment VU meter, Split, Stage), 4 dynamic WebGL/Canvas backdrops, real-time stereo audio FX, and 16 WCAG-checked light/dark themes.
- **Multi-Arch Prebuilt Images**: Published for `linux/amd64` and `linux/arm64` across four modular repositories:
  - `yumi118/neteasetsbot-voice-service` — Rust TeamSpeak 3/6 voice & gRPC service
  - `yumi118/neteasetsbot-discord-voice` — Optional Discord voice & gRPC service (DAVE E2EE)
  - `yumi118/neteasetsbot-backend` — FastAPI backend, queue manager & music adapters
  - `yumi118/neteasetsbot-web` — Nginx static frontend & `/api/*` reverse proxy

## Quick Start (Docker Compose)

```bash
git clone https://github.com/yichen11818/NeteaseTSBot.git
cd NeteaseTSBot
cp tsbot.env.example tsbot.env
# Edit tsbot.env and set a random TSBOT_COOKIE_KEY (e.g. `openssl rand -hex 32`)

# Start default TeamSpeak stack (built-in yt-dlp, Local, Direct URL, QQ Music, Bilibili)
docker compose -f docker-compose.prebuilt.yml up -d

# Optional: switch voice driver to Discord (DAVE E2EE)
# docker compose -f docker-compose.prebuilt.yml -f docker-compose.discord.yml up -d

# Optional: also start bundled NeteaseCloudMusicApi (then set URL to http://ncm-api:3000/)
# docker compose -f docker-compose.prebuilt.yml --profile netease up -d
```

Open `http://<your-server-ip>:8080`, read the one-time initial password from `logs/initial-admin-password.txt`, change the password, and configure your TeamSpeak server under **System Settings**.

For version pinning (`TSBOT_IMAGE_TAG=v1.4.0`), GHCR mirror (`ghcr.io/yichen11818/neteasetsbot-*`), upgrades, and multi-server deployments, see the [GitHub README](https://github.com/yichen11818/NeteaseTSBot#readme).

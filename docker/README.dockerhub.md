# TSBot (NeteaseTSBot)

**Modern self-hosted TeamSpeak 3 / 6 multi-platform music bot** built with **Rust (gRPC voice client) + Python (FastAPI) + Vue 3**.

- **GitHub Repository (MIT)**: https://github.com/yichen11818/NeteaseTSBot
- **Online Live Demo**: https://yichen11818.github.io/NeteaseTSBot/
- **Documentation & Multi-Server Guide**: https://github.com/yichen11818/NeteaseTSBot/blob/main/HOWTOSTART.md

## Highlights

- **Native TS3 / TS6 Voice**: Standalone Rust `voice-service` for stereo Opus streaming and in-channel Chinese/English chat commands (no legacy C++ TS3 Client SDK).
- **3 Music Sources**: Netease Cloud Music (via external `NeteaseCloudMusicApi`), **built-in QQ Music**, and **built-in Bilibili Audio** (multi-P, UGC collections & public favorites bulk import up to 100 tracks, AI subtitles).
- **Panoramic Web Player & 16 Themes**: 5 fullscreen layouts (AMLL Liquid Glass, Vinyl Turntable, Hi-Fi Cassette Deck with 14-segment VU meter, Split, Stage), 4 dynamic WebGL/Canvas backdrops, real-time audio FX, and 16 WCAG-checked light/dark themes.
- **Multi-Arch Prebuilt Images**: Published for `linux/amd64` and `linux/arm64` across three modular repositories:
  - `yumi118/neteasetsbot-voice-service` — Rust TeamSpeak voice & gRPC service
  - `yumi118/neteasetsbot-backend` — FastAPI backend, queue manager & music adapters
  - `yumi118/neteasetsbot-web` — Nginx static frontend & `/api/*` reverse proxy

## Quick Start (Docker Compose)

```bash
git clone https://github.com/yichen11818/NeteaseTSBot.git
cd NeteaseTSBot
cp tsbot.env.example tsbot.env
# Edit tsbot.env and set a random TSBOT_COOKIE_KEY (e.g. `openssl rand -hex 32`)

# Start default stack (built-in QQ Music + Bilibili)
docker compose -f docker-compose.prebuilt.yml up -d

# Optional: also start bundled NeteaseCloudMusicApi (then set URL to http://ncm-api:3000/)
# docker compose -f docker-compose.prebuilt.yml --profile netease up -d
```

Open `http://<your-server-ip>:8080`, read the one-time initial password from `logs/initial-admin-password.txt`, change the password, and configure your TeamSpeak server under **System Settings**.

For version pinning (`TSBOT_IMAGE_TAG=v1.2.0`), GHCR mirror (`ghcr.io/yichen11818/neteasetsbot-*`), upgrades, and multi-server deployments, see the [GitHub README](https://github.com/yichen11818/NeteaseTSBot#readme).

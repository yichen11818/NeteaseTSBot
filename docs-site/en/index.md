---
layout: home

hero:
  name: NeteaseTSBot
  text: Open-Source Self-Hosted TeamSpeak & Discord Music Bot
  tagline: One-line install · Full visual Web console · NetEase / QQ Music / Bilibili / Kugou / YouTube / Spotify / Jellyfin all-in-one
  image:
    src: /logo.svg
    alt: NeteaseTSBot Logo
  actions:
    - theme: brand
      text: 5-Minute Quick Start
      link: /en/guide/getting-started
    - theme: alt
      text: NetEase API Launch
      link: /en/config/netease-api
    - theme: alt
      text: Live Interactive Demo
      link: https://yichen11818.github.io/NeteaseTSBot/demo/
    - theme: alt
      text: GitHub
      link: https://github.com/yichen11818/NeteaseTSBot

features:
  - icon: 🚀
    title: Zero-Friction Deployment
    details: One-line installers for Linux/macOS/Windows, Docker Compose, and 1Panel/CasaOS/NAS templates with auto-persisted encryption keys and auto-wired NetEase API.
    link: /en/guide/install-script
    linkText: One-click install
  - icon: 🎵
    title: 10+ Music Sources
    details: QQ Music (QR auto-renew), Kugou direct, Bilibili, YouTube (yt-dlp + SponsorBlock), Spotify link bridge, Jellyfin, Direct URL/Radio, Local Library, plus bundled NetEase API.
    link: /en/config/sources
    linkText: Source matrix
  - icon: 🎧
    title: TeamSpeak 3/6 & Discord DAVE
    details: Native Rust voice engine for TS3/TS6 (voice ducking, empty-channel auto-pause, dynamic cover avatar) plus optional Discord driver with mandatory DAVE E2EE, slash commands & Embed controls.
    link: /en/config/audio-and-voice
    linkText: Voice features
  - icon: 🖥️
    title: Modern Web Console
    details: AMLL / Vinyl / Cassette player styles, WebSocket realtime sync, 7 UI locales, aggregated multi-source search, drag-and-drop media uploads, and saved queues.
    link: https://yichen11818.github.io/NeteaseTSBot/demo/
    linkText: Try Live Demo
  - icon: 💬
    title: Visual Chat Commands & REST API
    details: Customize every chat prefix, alias, and toggle visually in Web Settings; integrates natively with WebSpeak plugin and TeamSpeakClaw LLM Agent.
    link: /en/api/ecosystem
    linkText: Explore ecosystem
  - icon: 🌐
    title: Multi-Server Ready
    details: Manage multiple TeamSpeak servers from one Web gateway with isolated cookies, queues, identities, and safe one-click upgrades.
    link: /en/guide/multi-server
    linkText: Multi-server guide
---

## One-Line Quick Start

::: code-group

```bash [Linux / macOS]
curl -fsSL https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.sh | bash
```

```powershell [Windows PowerShell]
irm https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.ps1 | iex
```

```bash [Single-Container All-in-One (with built-in NetEase API)]
docker run -d --name tsbot --restart unless-stopped \
  -p 8080:8080 \
  -v ./data:/app/data \
  -v ./logs:/app/logs \
  -v ./music:/app/music:ro \
  -e TSBOT_ENABLE_NCM_API=true \
  yumi118/neteasetsbot-aio:latest
```

```bash [Docker Compose (with NetEase API)]
git clone https://github.com/yichen11818/NeteaseTSBot.git
cd NeteaseTSBot
cp tsbot.env.example tsbot.env
docker compose -f docker-compose.prebuilt.yml --profile netease up -d
```

:::

::: tip Beginner-Friendly Defaults
1. **Automatic encryption key**: If `TSBOT_COOKIE_KEY` is omitted or left as a placeholder, the backend automatically generates and persists a 256-bit key in `data/.cookie_key` on first startup.
2. **Automatic NetEase API wiring**: Starting with `--profile netease` or the installer option automatically detects and wires `http://ncm-api:3000/`.
3. **Web-first configuration**: Open `http://<server-ip>:8080`, sign in as `admin` with the one-time password in `logs/initial-admin-password.txt`, and configure everything visually.
:::

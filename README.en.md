<div align="center">

<img src="web/public/favicon.svg" width="68" height="68" alt="TSBot Logo" />

<h1>TSBot (NeteaseTSBot)</h1>

<p><strong>Open-Source Self-Hosted TeamSpeak 3 / 6 &amp; Discord Multi-Source Music Bot</strong></p>

<p>
Stream <b>NetEase, QQ Music, Kugou Direct, Jellyfin, Bilibili, YouTube (yt-dlp), Spotify Bridge, Direct Radio URLs, Local Audio &amp; Drag-and-Drop Temp Uploads</b> via chat commands or a 7-locale Web console,<br />
with voice ducking, EBU R128 loudness leveling, empty-channel auto-pause, saved queues, synced lyrics, 5 panoramic player layouts, 16 themes, live audio FX &amp; multi-arch Docker / NAS templates.
</p>

<p>
  <a href="https://github.com/yichen11818/NeteaseTSBot/releases/latest">
    <img src="https://img.shields.io/github/v/release/yichen11818/NeteaseTSBot?style=flat-square&color=2563eb" alt="Release" />
  </a>
  <a href="https://github.com/yichen11818/NeteaseTSBot/actions/workflows/checks.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/yichen11818/NeteaseTSBot/checks.yml?branch=main&style=flat-square&label=CI" alt="CI" />
  </a>
  <a href="https://hub.docker.com/r/yumi118/neteasetsbot-backend">
    <img src="https://img.shields.io/docker/pulls/yumi118/neteasetsbot-backend?style=flat-square&logo=docker&logoColor=white&label=Docker%20Pulls&color=0ea5e9" alt="Docker Pulls" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/license-MIT-blue?style=flat-square" alt="License" />
  </a>
  <img src="https://img.shields.io/badge/platform-Linux%20amd64%20%7C%20arm64-informational?style=flat-square" alt="Platform" />
  <a href="https://github.com/yichen11818/NeteaseTSBot/stargazers">
    <img src="https://img.shields.io/github/stars/yichen11818/NeteaseTSBot?style=flat-square&color=f59e0b" alt="Stars" />
  </a>
  <a href="https://github.com/yichen11818/NeteaseTSBot/discussions">
    <img src="https://img.shields.io/badge/community-Discussions-8b5cf6?style=flat-square" alt="Discussions" />
  </a>
  <a href="CONTRIBUTING.md">
    <img src="https://img.shields.io/badge/PRs-welcome-brightgreen?style=flat-square" alt="PRs Welcome" />
  </a>
  <a href="README.md">
    <img src="https://img.shields.io/badge/README-%E4%B8%AD%E6%96%87-dc2626?style=flat-square" alt="中文 README" />
  </a>
</p>

<p>
  <a href="https://yichen11818.github.io/NeteaseTSBot/en/">📖 Documentation</a> ·
  <a href="https://yichen11818.github.io/NeteaseTSBot/demo/?lang=en">🎧 Live Demo</a> ·
  <a href="https://yichen11818.github.io/NeteaseTSBot/en/config/netease-api">NetEase API Launch</a> ·
  <a href="#preview">Preview</a> ·
  <a href="#quick-start">Quick Start</a> ·
  <a href="#documentation-map">Docs Map</a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="https://github.com/yichen11818/NeteaseTSBot/issues/new/choose">Issues</a>
</p>

<p>
  <b><a href="https://yichen11818.github.io/NeteaseTSBot/en/">📖 Open Full Documentation Site (Deploy / NetEase API / Config / FAQ) →</a></b><br />
  <sub><a href="https://yichen11818.github.io/NeteaseTSBot/demo/?lang=en">Try Interactive Demo (No Install)</a> · <a href="docs/releases/v1.4.1.md">v1.4.1 Release Notes</a></sub>
</p>

</div>

---

## Preview

> Captured from a live self-hosted deployment (TeamSpeak Server + `voice-service` + `backend` + `web` + native TeamSpeak client). All 5 fullscreen layouts are independent switchable themes.

<div align="center">
  <img src="docs/screenshots/v1.2-live/player-amll.webp" alt="TSBot Fullscreen Player - Lyric Sweep (AMLL Liquid Glass)" />
  <br />
  <sub><b>Fullscreen Player · Lyric Sweep (AMLL Liquid Glass)</b> — Dynamic gradient flow backdrop, frosted transport bar, and depth-blurred lyrics</sub>
</div>

<br />

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/player-vinyl-studio.webp" alt="Vinyl Turntable, Aurora Backdrop & Ambient Studio" /><br />
      <sub><b>Vinyl Turntable + Ambient Studio</b>: spinning disc, Aurora shader, and OKLab cover palette extraction</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/player-cassette-fx.webp" alt="Hi-Fi Cassette Deck, Clear Sky & Real-Time Audio FX" /><br />
      <sub><b>Hi-Fi Cassette Deck + Audio FX</b>: dual reels, 14-segment VU meter, and live channel EQ/FX</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/ts-native-bot-profile.webp" alt="TSBot inside the native TeamSpeak desktop client" /><br />
      <sub><b>Native TeamSpeak Client</b>: channel presence, web-uploaded bot avatar, and live client bio</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/ts-native-channel-chat.webp" alt="In-channel TeamSpeak chat commands" /><br />
      <sub><b>In-Channel Chat Control</b>: visually customizable prefixes, aliases &amp; one-click cheat sheet copy</sub>
    </td>
  </tr>
</table>

<details>
<summary>🖼️ View more live screenshots (Multi-source search / Queue / Themes / Web Settings / WebSpeak / Mobile)</summary>

<br />

<table>
  <tr>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-search-bilibili.webp" alt="Bilibili multi-P, collections, and favorites search" /><br />
      <sub><b>Bilibili Search · Multi-P / Collections</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-queue.webp" alt="Cross-platform mixed playback queue" /><br />
      <sub><b>Mixed Queue · Live Player Bar</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-themes-sunset.webp" alt="16 Accessible Console Themes" /><br />
      <sub><b>16 WCAG-Verified Themes</b></sub>
    </td>
  </tr>
  <tr>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-search-multi.webp" alt="Aggregated multi-platform search" /><br />
      <sub><b>Aggregated Multi-Source Search</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-settings-ts.webp" alt="Web system settings" /><br />
      <sub><b>Web Settings · 3-Step Wizard &amp; 3s Audio Test</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/ts3-webspeak-live.webp" alt="WebSpeak embedded plugin" /><br />
      <sub><b>Embedded in WebSpeak Client</b></sub>
    </td>
  </tr>
</table>

<div align="center">
  <br />
  <img src="docs/screenshots/v1.2/player-mobile.png" width="260" alt="TSBot Mobile Fullscreen Player" />
</div>

</details>

---

## Key Highlights

| Area | Highlights |
| --- | --- |
| **TeamSpeak 3/6 & Discord DAVE** | Native Rust voice engine for **TS3/TS6** (no legacy C++ SDK) with dynamic cover avatar, voice ducking & empty-channel auto-pause; optional **Discord driver** with mandatory **DAVE E2EE**, native `/slash` commands & interactive Embed player cards |
| **10+ Music Sources** | Built-in **QQ Music** (24h QR auto-renew), **Kugou Direct** (KRC lyrics), **Bilibili** (multi-P / collections / AI subtitles), **YouTube (`yt-dlp` + SponsorBlock)**, **Spotify Link Bridge**, **Jellyfin**, **Direct Radio**, **Local Library** & **Drag-and-Drop Uploads**; one-click auto-wired **NetEase Cloud Music** |
| **Modern Web Console** | 7 UI locales, 16 themes, 5 panoramic player layouts, aggregated multi-source search, WebSocket sync, 7 one-click FX presets + EBU R128 Loudnorm, 3-step Setup Wizard, 3s test tone & sanitized diagnostic export |
| **Flexible Deployment** | One-line installer scripts, single-container All-in-One image, multi-container Compose, 1Panel/CasaOS/NAS/Unraid templates, source builds & isolated multi-server gateway |
| **Open API & Ecosystem** | Stable `/external/*` REST API + OpenAPI docs, integrated with [WebSpeak Plugin](https://github.com/yichen11818/webspeak-plugin-tsbot) and [TeamSpeakClaw LLM Agent](https://github.com/Dr1mH4X/TeamSpeakClaw) |

<a id="start-with-prebuilt-docker-images"></a>

## Quick Start

> Full deployment guides, NAS templates, source builds, multi-server setups, NetEase API pitfalls, and troubleshooting live on the **[NeteaseTSBot Documentation Site](https://yichen11818.github.io/NeteaseTSBot/en/)**.  
> No manual encryption key needed on fresh installs (auto-persisted to `./data/.cookie_key`). Open `http://<server-ip>:8080` and follow the 3-step Setup Wizard.

### Option 1: One-Line Interactive Installer (Linux / macOS / Windows)

```bash
# Linux / macOS (auto-checks Docker, TS/Discord choice, auto-wired NetEase API & ./update.sh updater)
curl -fsSL https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.sh | bash
```

```powershell
# Windows PowerShell (requires Docker Desktop)
irm https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.ps1 | iex
```

### Option 2: Single-Container All-in-One (`docker run`, No Compose Needed)

```bash
# Multi-arch linux/amd64 + linux/arm64; exposes only port 8080; set TSBOT_ENABLE_NCM_API=true for built-in NetEase API
docker run -d --name tsbot --restart unless-stopped \
  -p 8080:8080 \
  -v ./data:/app/data -v ./logs:/app/logs -v ./music:/app/music:ro \
  -e TSBOT_ENABLE_NCM_API=true \
  yumi118/neteasetsbot-aio:latest
```

### Option 3: Multi-Container Docker Compose (with Auto-Wired NetEase API)

```bash
git clone https://github.com/yichen11818/NeteaseTSBot.git && cd NeteaseTSBot
cp tsbot.env.example tsbot.env
docker compose -f docker-compose.prebuilt.yml --profile netease up -d
```

- Standalone NetEase API & upstream repos (`NeteaseCloudMusicApiEnhanced/api-enhanced` / `Binaryify/NeteaseCloudMusicApi`): see **[NetEase API Guide](https://yichen11818.github.io/NeteaseTSBot/en/config/netease-api)** or [`deploy/ncm-api/`](deploy/ncm-api/README.md).
- NAS & Panel Users (1Panel, CasaOS / ZimaOS, fnOS, Synology, Unraid): see **[NAS & App Stores](https://yichen11818.github.io/NeteaseTSBot/en/guide/nas)** or [`deploy/appstores/`](deploy/appstores/README.md).

---

## Documentation Map

| Topic | Docs Site (Recommended) | Repository Reference |
| --- | --- | --- |
| **5-Minute Quick Start** | [en/guide/getting-started](https://yichen11818.github.io/NeteaseTSBot/en/guide/getting-started) | [HOWTOSTART.md](HOWTOSTART.md) |
| **One-Click Install & Upgrade** | [en/guide/install-script](https://yichen11818.github.io/NeteaseTSBot/en/guide/install-script) | [scripts/install.sh](scripts/install.sh) · [scripts/update.sh](scripts/update.sh) |
| **Docker / AIO / Discord Driver** | [en/guide/docker](https://yichen11818.github.io/NeteaseTSBot/en/guide/docker) | [docker-compose.prebuilt.yml](docker-compose.prebuilt.yml) · [docker-compose.aio.yml](docker-compose.aio.yml) |
| **NetEase API Repos & Launch** | [en/config/netease-api](https://yichen11818.github.io/NeteaseTSBot/en/config/netease-api) | [deploy/ncm-api/README.md](deploy/ncm-api/README.md) |
| **Sources, Quality & Recovery** | [en/config/sources](https://yichen11818.github.io/NeteaseTSBot/en/config/sources) | [docs/MUSIC_QUALITY.md](docs/MUSIC_QUALITY.md) · [docs/PLAYBACK_RECOVERY.md](docs/PLAYBACK_RECOVERY.md) |
| **Audio FX, Voice & TS6 Levels** | [en/config/audio-and-voice](https://yichen11818.github.io/NeteaseTSBot/en/config/audio-and-voice) | [docs/levels.md](docs/levels.md) |
| **Chat Commands & Discord** | [en/config/commands](https://yichen11818.github.io/NeteaseTSBot/en/config/commands) | [docs/chat-bilibili.md](docs/chat-bilibili.md) |
| **Source Build, Multi-Server & Logs** | [en/guide/source](https://yichen11818.github.io/NeteaseTSBot/en/guide/source) · [en/guide/multi-server](https://yichen11818.github.io/NeteaseTSBot/en/guide/multi-server) | [docs/LOGGING.md](docs/LOGGING.md) · [web/README.md](web/README.md) |
| **Architecture, API & Ecosystem** | [en/api/architecture](https://yichen11818.github.io/NeteaseTSBot/en/api/architecture) · [en/api/external-api](https://yichen11818.github.io/NeteaseTSBot/en/api/external-api) | [docs/API.md](docs/API.md) · [docs/DEMO.md](docs/DEMO.md) |
| **FAQ & Troubleshooting** | [en/faq/](https://yichen11818.github.io/NeteaseTSBot/en/faq/) | [SECURITY.md](SECURITY.md) · [CHANGELOG.md](CHANGELOG.md) |

---

## Project Structure

```text
.
├── backend/         # FastAPI backend (sources, queue, auth, REST API, WebSocket)
├── web/             # Vue 3 frontend (7 locales, 16 themes, 5 player layouts, wizard & diagnostics)
├── voice-service/   # Rust voice engine (native TS3/TS6 + FFmpeg FX & voice ducking)
├── discord_voice/   # Optional Discord voice driver (DAVE E2EE, /slash & Embed player cards)
├── proto/           # Shared gRPC voice contract
├── docker/          # All Dockerfiles (including AIO), Nginx configs & supervisor entrypoint
├── deploy/          # App store templates (1Panel/CasaOS/NAS/Unraid), standalone ncm-api & aux Compose
├── scripts/         # One-click installers, updater, multi-server generator & local/ dev scripts
├── docs-site/       # Bilingual VitePress documentation site
├── docs/            # API, logging, release notes & live screenshots
└── tests/           # Backend, deployment & script regression tests
```

---

## Ecosystem

- **[yichen11818/webspeak-plugin-tsbot](https://github.com/yichen11818/webspeak-plugin-tsbot)** — Embedded WebSpeak API v2 `.wplugin` app auto-synced with upstream releases.
- **[Dr1mH4X/TeamSpeakClaw](https://github.com/Dr1mH4X/TeamSpeakClaw)** — LLM-powered TeamSpeak AI agent with full support for all 39 NeteaseTSBot v1.4 actions.
- **[EchoSixHIYA/WebSpeak-client-for-TeamSpeak](https://github.com/EchoSixHIYA/WebSpeak-client-for-TeamSpeak)** — Open-source browser-based TeamSpeak client.

---

## Contributors & Acknowledgments

Contributions, bug reports, translations, and PRs are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) to get started, and star the repo if TSBot helps your server.

### Contributors

Thanks to everyone who contributed code, proposals, reports, and testing:
[@yichen11818](https://github.com/yichen11818) · [@BreadAira](https://github.com/BreadAira) ([#9](https://github.com/yichen11818/NeteaseTSBot/pull/9)) · [@Marius128](https://github.com/Marius128) ([#19](https://github.com/yichen11818/NeteaseTSBot/pull/19)) · [@nitonitori](https://github.com/nitonitori) ([#22](https://github.com/yichen11818/NeteaseTSBot/pull/22), [#23](https://github.com/yichen11818/NeteaseTSBot/pull/23), [#26](https://github.com/yichen11818/NeteaseTSBot/pull/26), [#27](https://github.com/yichen11818/NeteaseTSBot/pull/27), [#29](https://github.com/yichen11818/NeteaseTSBot/pull/29), [#31](https://github.com/yichen11818/NeteaseTSBot/pull/31), [#44](https://github.com/yichen11818/NeteaseTSBot/pull/44)) · [@ZhuMengMeng666](https://github.com/ZhuMengMeng666) ([#32](https://github.com/yichen11818/NeteaseTSBot/pull/32), [#33](https://github.com/yichen11818/NeteaseTSBot/pull/33), [#34](https://github.com/yichen11818/NeteaseTSBot/pull/34), [#35](https://github.com/yichen11818/NeteaseTSBot/pull/35), [#40](https://github.com/yichen11818/NeteaseTSBot/pull/40)) · [@JCXYOZH](https://github.com/JCXYOZH) ([#43](https://github.com/yichen11818/NeteaseTSBot/pull/43)) · [@yume2017cn](https://github.com/yume2017cn) · [@Yz017](https://github.com/Yz017) · [@Ideenaster](https://github.com/Ideenaster) · [@TICK077](https://github.com/TICK077) · [@screamingshark](https://github.com/screamingshark) · [@liufeng7375-spec](https://github.com/liufeng7375-spec).

### Open-Source Acknowledgments

- **[ZHANGTIANYAO1/teamspeak-music-bot](https://github.com/ZHANGTIANYAO1/teamspeak-music-bot)** (MIT) — Reference for voice ducking, empty-channel auto-pause/resume, saved queues & startup resume, Jellyfin integration, drag-and-drop uploads, QQ Music managed auto-renewal, app share link resolution, and Kugou direct adapter.
- **[MakcRe/KuGouMusicApi](https://github.com/MakcRe/KuGouMusicApi)** (MIT) — Protocol reference for Kugou client encryption, signing, and KRC lyric decoding.
- **[Jellyfin](https://jellyfin.org/)** — Open-source media server and playback reporting API.
- **[ChocoMeow/Vocard](https://github.com/ChocoMeow/Vocard)** / **[museofficial/muse](https://github.com/museofficial/muse)** / **[Ariastarcos/mirasaki-music-bot](https://github.com/Ariastarcos/mirasaki-music-bot)** — Inspiration for Discord Embed player cards, native Slash Commands, Spotify link bridging, SponsorBlock, Loudnorm, and one-click FX presets.
- **[LINUX DO](https://linux.do/)** — Community feedback, discussion, and open-source support.

## Star History

<a href="https://www.star-history.com/#yichen11818/NeteaseTSBot&Date">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=yichen11818/NeteaseTSBot&type=Date&theme=dark" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=yichen11818/NeteaseTSBot&type=Date" />
   <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=yichen11818/NeteaseTSBot&type=Date" />
 </picture>
</a>

## License

[MIT License](LICENSE)

<div align="center">

<img src="web/public/favicon.svg" width="68" height="68" alt="TSBot Logo" />

<h1>TSBot</h1>

<p><strong>Self-Hosted TeamSpeak 3 / 6 &amp; Discord Multi-Source Music Bot</strong></p>

<p>
Stream <b>Netease, QQ Music, Kugou Direct, Jellyfin, Bilibili, YouTube (yt-dlp), Direct Radio URLs, Local Audio &amp; Drag-and-Drop Temp Uploads</b> via chat commands or a bilingual EN/ZH Web console,<br />
with voice ducking, empty-channel auto-pause, saved queues, synced lyrics, 5 switchable panoramic player layouts, 16 themes, live stereo FX &amp; multi-arch Docker / NAS templates.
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
  <a href="https://yichen11818.github.io/NeteaseTSBot/demo/?lang=en">Live Demo</a> ·
  <a href="https://yichen11818.github.io/NeteaseTSBot/en/config/netease-api">NetEase API Setup</a> ·
  <a href="#preview">Preview</a> ·
  <a href="#quick-deploy">Quick Deploy</a> ·
  <a href="#features">Features</a> ·
  <a href="#teamspeak-chat-commands">Chat Commands</a> ·
  <a href="#multi-server-deployment">Multi-Server</a> ·
  <a href="docs/API.md">API Docs</a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="https://github.com/yichen11818/NeteaseTSBot/discussions">Discussions</a> ·
  <a href="https://github.com/yichen11818/NeteaseTSBot/issues/new/choose">Issues</a>
</p>

<p>
  <b><a href="https://yichen11818.github.io/NeteaseTSBot/en/">📖 Read the Docs →</a></b> (Bilingual VitePress guides & troubleshooting) ·
  <b><a href="https://yichen11818.github.io/NeteaseTSBot/demo/?lang=en">🎧 Try the Live Demo →</a></b> (No install needed; 7-locale UI & simulated multi-source search · <a href="docs/DEMO.md">Demo Guide</a>) ·
  <b>v1.4.1</b> (<a href="docs/releases/v1.4.1.md">Release Notes</a>)
</p>

</div>

---

## Preview

> Captured from a live self-hosted deployment (TeamSpeak Server + `voice-service` + `backend` + `web` + native TeamSpeak desktop client). All 5 fullscreen layouts are **independent, switchable themes**—not stitched screenshots.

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
      <sub><b>Vinyl Turntable + Ambient Studio</b>: spinning disc, tonearm, Aurora shader, and live controls</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/player-cassette-fx.webp" alt="Hi-Fi Cassette Deck, Clear Sky & Real-Time Audio FX" /><br />
      <sub><b>Hi-Fi Cassette Deck + Audio FX</b>: dual tape reels, 14-segment L/R VU meter, and live channel EQ/FX</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/ts-native-bot-profile.webp" alt="TSBot inside the native TeamSpeak desktop client" /><br />
      <sub><b>Native TeamSpeak Client</b>: channel presence, web-uploaded bot avatar, and live client bio</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/ts-native-channel-chat.webp" alt="In-channel TeamSpeak chat commands" /><br />
      <sub><b>In-Channel Chat Control</b>: queue songs directly via <code>play</code> / <code>yt</code> / <code>url</code> / <code>local</code></sub>
    </td>
  </tr>
</table>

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
      <img src="docs/screenshots/v1.2-live/console-themes-sunset.webp" alt="16 Accessible Console Themes (Sunset)" /><br />
      <sub><b>Theme Gallery · 16 Themes (Sunset)</b></sub>
    </td>
  </tr>
</table>

<details>
<summary>🖼️ View more live screenshots (Multi-source search / Web Settings / WebSpeak / Mobile)</summary>

<br />

<table>
  <tr>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-search-multi.webp" alt="Unified multi-platform search" /><br />
      <sub><b>Unified Search (Netease / QQ / Bilibili)</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-settings-ts.webp" alt="Web system settings and avatar upload" /><br />
      <sub><b>Web Settings · Hot Reconnect</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/ts3-webspeak-live.webp" alt="WebSpeak browser client session" /><br />
      <sub><b>Listening via WebSpeak Browser Client</b></sub>
    </td>
  </tr>
</table>

<div align="center">
  <br />
  <img src="docs/screenshots/v1.2/player-mobile.png" width="280" alt="TSBot Mobile Fullscreen Player" />
  <br />
  <sub><b>Mobile Fullscreen Player</b> — bottom-docked transport bar and responsive layout</sub>
</div>

</details>

## Key Highlights

| Area | Overview |
| --- | --- |
| **TeamSpeak Voice** | Standalone Rust `voice-service` connects natively to **TS3 / TS6** channels for stereo playback, text chat control, optional **Voice Ducking** (smooth Attack/Hold/Release), and **Empty-Channel Auto-Pause / Resume** |
| **Multi-Platform Sources** | **Netease Cloud Music** (external `NeteaseCloudMusicApi`), **QQ Music** (built-in + 24h managed auto-renewal), **Kugou Direct** (built-in zero-container adapter + KRC lyrics), **Jellyfin** (optional personal music library), and **Bilibili Audio** (built-in: multi-P, collections, favorites, AI subtitles) |
| **Fullscreen Player** | **5 switchable layouts** (Split / Stage / Lyric Sweep / Vinyl / Cassette) + **4 dynamic GL/Canvas backdrops** + **24 presets** + **OKLab cover palette extraction** |
| **16 Accessible Themes & i18n** | **8 light & 8 dark** WCAG-verified console themes, **full English & Chinese UI (`?lang=en` + auto-detect)**, adaptive 4-bar waveform `BrandLogo` |
| **Universal Sources & Share Links** | Built-in **`yt-dlp`**, **direct audio / radio URLs** (SSRF-guarded), **local music library**, optional **Web drag-and-drop audio/video temp upload** (auto audio extraction & auto-cleanup), plus **App share copy / short-link auto-resolution** & chat `!play #N` |
| **Saved Queues & Auto-Resume** | Optional **Saved Queues** (Web UI + `!save` / `!load [-a]` / `!queues`) and **Auto-Resume Queue on Startup** |
| **Optional Discord Driver** | Drop-in gRPC voice service via `docker-compose.discord.yml` with mandatory **DAVE E2EE** (`discord.py >= 2.7` + `davey`), native `/slash` commands, in-place interactive Embed player cards, auto-join, empty-channel pause/leave, and voice channel status |
| **NAS & Panel App Stores** | Ready-to-import packages for **1Panel, CasaOS / ZimaOS, Unraid, fnOS, Synology & Portainer** in [deploy/appstores/](deploy/appstores/README.md) |
| **Playback, Presets & Loudnorm** | 4-mode cycling, wheel volume, Web-customizable chat command prefixes & aliases, frosted Audio FX popover with 7 one-click presets (Nightcore / Slowed+Reverb / 8D / Bass / Karaoke / Vaporwave), optional EBU R128 Loudnorm, Spotify link bridge, and YouTube SponsorBlock |
| **Multi-Server Gateway** | Manage multiple independent bots from one Compose project and one Web entry point with per-server cookies, health checks, and log rotation |
| **External API** | Stable `/external/*` endpoints (search, queue, status, history, replay) backed by OpenAPI docs |

> Release history: [CHANGELOG.md](CHANGELOG.md) · [v1.4.1 7-Locale i18n, Aggregated Search, Web Power Suite & Settings Toggles](docs/releases/v1.4.1.md) · [v1.4.0 Voice Behavior, Jellyfin/Kugou/Spotify, Web Commands, Discord Upgrade & FX Presets](docs/releases/v1.4.0.md) · [v1.3.1 1Panel/CasaOS Template Fixes](docs/releases/v1.3.1.md) · [v1.3.0 Universal Sources, EN/ZH i18n, Discord & ARM64](docs/releases/v1.3.0.md) · [v1.2.0 Themes & Fullscreen Player](docs/releases/v1.2.0.md) · [v1.1.0 Bilibili & Playback Modes](docs/releases/v1.1.0.md) · [v1.0.0 Initial Release](docs/releases/v1.0.0.md)

## Comparison

| Dimension | TSBot (NeteaseTSBot) | Legacy `TS3AudioBot` + Plugins |
| --- | --- | --- |
| **Architecture** | Decoupled Rust voice (`gRPC`) + FastAPI backend + Vue 3 web console | Tightly coupled core, plugins, and music API versions |
| **TS3 / TS6 Support** | Native Rust voice client (no legacy C++ SDK), works on TS3 & TS6 | Often requires extra patches or legacy runtime wrappers |
| **Music Sources** | **Built-in** QQ Music & Bilibili (multi-P / collections / favorites / AI subtitles) + pluggable Netease API | Relies on third-party plugins prone to abandonment |
| **UX & Visuals** | Chat commands + Web console, 16 themes, Vinyl/Cassette/AMLL fullscreen player, live audio FX | Mostly text-command driven without synced lyrics or Web FX |
| **Multi-Server & Ops** | Full Web settings, QR logins, hot reconnect, single-entry multi-server gateway | Manual config files and separate unmanaged processes |

<a id="start-with-prebuilt-docker-images"></a>

## Quick Deploy

> Full deployment guides and troubleshooting live on the **[NeteaseTSBot Docs Site](https://yichen11818.github.io/NeteaseTSBot/en/guide/getting-started)**. Existing installations should preserve their `tsbot.env`, `data/`, and encryption key when upgrading (use `./update.sh`).

### Option 1: One-Line Interactive Installer (Recommended)

```bash
# Linux / macOS (checks Docker, lets you pick TS/Discord, optional auto-wired NetEase API, and registry mirror)
curl -fsSL https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.sh | bash
```

```powershell
# Windows PowerShell (requires Docker Desktop)
irm https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.ps1 | iex
```

### Option 2: All-in-One Single Container (One `docker run`, Optional Built-in NetEase API)

```bash
# Multi-arch linux/amd64 + linux/arm64; exposes only port 8080 with auto-persisted encryption key
docker run -d --name tsbot --restart unless-stopped \
  -p 8080:8080 \
  -v ./data:/app/data \
  -v ./logs:/app/logs \
  -v ./music:/app/music:ro \
  -e TSBOT_ENABLE_NCM_API=true \
  yumi118/neteasetsbot-aio:latest
```

> Or via single-service Compose: `TSBOT_ENABLE_NCM_API=true docker compose -f docker-compose.aio.yml up -d` (also on `ghcr.io/yichen11818/neteasetsbot-aio:latest`; pass `-e TSBOT_VOICE_DRIVER=discord` for Discord).

### Option 3: Manual Multi-Container Docker Compose (Prebuilt `amd64/arm64` Images)

```bash
git clone https://github.com/yichen11818/NeteaseTSBot.git
cd NeteaseTSBot
cp tsbot.env.example tsbot.env

# Default TeamSpeak stack (if TSBOT_COOKIE_KEY is left unset/placeholder on a fresh install,
# backend auto-generates and persists a 256-bit key in ./data/.cookie_key)
docker compose -f docker-compose.prebuilt.yml up -d

# Optional: also start bundled NetEase API (moefurina/ncm-api:latest); backend auto-wires http://ncm-api:3000/
# docker compose -f docker-compose.prebuilt.yml --profile netease up -d

# Optional: switch voice driver to Discord (supports mandatory DAVE E2EE; can combine with --profile netease)
# docker compose -f docker-compose.prebuilt.yml -f docker-compose.discord.yml up -d

docker compose -f docker-compose.prebuilt.yml ps
```

> **One-click safe upgrade**: run `./scripts/update.sh` (or `./update.sh` in your install dir) to back up `data/tsbot.db`, pull latest images, and preserve existing credentials.  
> **NAS & Server Panel Users** (1Panel, CasaOS / ZimaOS, Unraid, fnOS, Synology, Portainer): skip `git clone` and use the ready-made templates under [deploy/appstores/](deploy/appstores/README.md). Drop audio files into `./music` (mounted read-only at `/app/music`) to browse & play locally.

1. Open `http://<server-address>:8080`.
2. Read the initial password from `logs/initial-admin-password.txt` on the host, sign in as `admin`, and change the password.
3. First-time administrators enter the setup wizard after changing their password (it saves and applies configuration, then checks Voice, TeamSpeak, and the optional Netease API separately); configure your TeamSpeak server, channel, and music sources, then apply configuration and verify the bot joins your channel.
4. Search and queue a track in the Web console, or send `help` to the bot in TeamSpeak.

> Netease features require your own `NeteaseCloudMusicApi` service. QQ Music and Bilibili adapters are built in. Some playback and account features require a platform login and depend on account permissions and upstream restrictions.

For troubleshooting, run `docker compose -f docker-compose.prebuilt.yml logs --tail=100 backend voice-service`. See [Source Installation](#quick-start-recommended), [Docker Deployment](#docker-deployment), and the [operations guide](HOWTOSTART.md).

## Features

### TeamSpeak / TS6 Support

- The `voice-service` primary client connection path supports TeamSpeak login, channel join, text messaging, and audio playback against **TS3 / TS6** servers (historical env var names remain `TSBOT_TS3_*`).
- Configure TeamSpeak connections in Web system settings. Legacy `TSBOT_TS3_*` environment values are imported once when the corresponding database settings do not yet exist.
- An optional legacy `ServerQuery` fallback remains only for old-style `client_description` updates; it is not the TS6 HTTP(S) Query interface.
- You can enable direct simulated-client profile bio updates inside Web system settings.

### Web Console & Fullscreen Player

- **Queue & Four Playback Modes**: Pause/resume/skip, drag-and-drop queue reordering, and queue search. The player bar cycles through four playback modes via a **single cycling button** (In-Order, Shuffle, List Loop, Single Loop); in-order playback keeps the queue and stops at the end (API still preserves `repeat_mode=none` for scripts).
- **Precision Volume & Output Audio Effects**: The volume bar supports dragging, arrow keys, and the mouse wheel (about 2% per notch) with animated number transitions and an accurate `0%` muted readout. Both the console player bar and fullscreen player provide matching frosted glass **Audio Effects** popovers (bass, reverb, stereo pan, stereo width, L/R channel swap) plus `Settings → Output effects`; admins can enable `audio_fx_admin_only` to lock FX edits.
- **Fullscreen Player & Ambient Studio**: Five switchable layouts (**Split**, **Stage**, **Lyric Sweep**, **Vinyl**, **Cassette**) paired with custom WebGL1/Canvas2D dynamic backdrops (**Flow**, **Clear Sky**, **Aurora**, **Soft Mist**) and **Classic** blurred cover art, 24 presets, and OKLab album cover palette extraction (automatically falling back to presets when cross-origin pixels are blocked). Lyrics support bilingual translations and click-to-seek.
- **16 Themes & Unified Console Layout**: 8 light and 8 dark WCAG-verified themes (`Light`, `Dark`, `Moss`, `Midnight`, `Lotus`, `Ember`, `Indigo`, `Harbor`, `Sakura`, `Opal`, `Jade`, `Peach`, `Tide`, `Orchid`, `Sunset`, `Midnight Bloom`), filterable `All / Light / Dark` theme cards with 3-column miniature previews, adaptive 4-bar waveform `BrandLogo`, docked desktop sidebar (`≥ 768px`), full-width bottom player bar, and aligned "My Music" table grids.

### Music Sources

#### Netease Cloud Music (Optional, One-Click `NeteaseCloudMusicApi` Launch)

This project does **not** directly call Netease official APIs; instead, it connects to your self-hosted NetEase Node API service. See the **[NetEase API Docs Page](https://yichen11818.github.io/NeteaseTSBot/en/config/netease-api)** and [deploy/ncm-api/README.md](deploy/ncm-api/README.md) for proxy pitfalls and overseas VPS risk-control advice:

- **Enhanced (Recommended Default)**: [NeteaseCloudMusicApiEnhanced/api-enhanced](https://github.com/NeteaseCloudMusicApiEnhanced/api-enhanced) · Docker image `moefurina/ncm-api:latest`
- **Original (Archived)**: [Binaryify/NeteaseCloudMusicApi](https://github.com/Binaryify/NeteaseCloudMusicApi) · Docker image `binaryify/netease_cloud_music_api:latest`

```bash
# Option A: launch alongside TSBot (auto-wired to http://ncm-api:3000/)
docker compose -f docker-compose.prebuilt.yml --profile netease up -d

# Option B: standalone Compose (for NAS / remote host / source installs; proxy env vars cleared)
cd deploy/ncm-api && docker compose up -d

# Option C: run directly via Node.js
npx @neteasecloudmusicapienhanced/api
```

#### QQ Music (Built-in + Managed Auto-Renewal)

- Search, track details, playlists, lyrics, album/artist/MV metadata, and stream resolution are built directly into the backend.
- Play URLs and user playlists usually require an admin QQ Music cookie, configurable via QR login in the Web console or `/admin/qqmusic/*`.
- **Managed Auto-Renewal Panel**: QR authorization stores OAuth renewal credentials to automatically refresh every 24h (or before expiry), displaying live renewal state (`scheduled` / `retrying` / `reauth_required` / `cookie_only`), timestamps, and a manual **Refresh Now** trigger.

#### Kugou Music (Built-in Direct Adapter)

- Self-contained pure-Python Kugou direct adapter (no external API container required) supporting search, playback, recommended playlists, Personal FM, KRC XOR+zlib lyric decoding to LRC, and optional QR / Cookie login.

#### Jellyfin Personal Music Library (Optional)

- Enable under **System settings → Jellyfin** with either **API Key + User ID** or **Username & Password** auth and a built-in **Test Connection** button.
- Supports track search, album/playlist browsing, Instant Mix radio, direct or transcoded streaming, synced lyrics, proxied cover art (keeping API keys hidden from browsers), and playback progress reporting.

#### Drag-and-Drop Temporary Media Upload (Optional)

- Enable under **System settings → Queue & Uploads** to upload local audio or video files directly from the Search view (videos automatically extract their audio stream via FFmpeg; supports Play Now / Play Next / Append) with automatic temporary file cleanup once finished or removed from the queue.

#### Bilibili Audio (Built-in)

- Built-in video search, rich metadata display (creator, category, description, likes/favorites/coins, source URL), audio download, and local caching (defaults to 72 hours / 2 GiB cap, configurable in music settings alongside max duration limits).
- **Audio Tiers & Risk-Control Fallback**: Uses WBI signing with automatic search fallback on `v_voucher` challenges; picks the highest available stream tier (**Hi-Res > Dolby > 192K > 132K > 64K**) when an admin cookie is present, falling back cleanly to anonymous access.
- **Multi-P, Collections & Favorites**: Queues by `BV` / `av` / URL (including `?p=N`) with per-part identities (`NP` badge and part picker), plus bulk import of UGC collections and favorite folders (up to 100 items per import).
- **3-Step Subtitle Resolution**: Logged-in player API (`/x/player/wbi/v2`) → anonymous danmaku view API (`/x/v2/dm/view` for AI subtitles without login) → optional Playwright Chromium fallback (disabled by default; installing Chromium is not required for search, playback, or multi-P).

### TeamSpeak Chat Commands

Commands accept Chinese or English and an optional `!` prefix. The Netease playlist commands below were reimplemented with isolation, expiration, and queue-state tests based on [PR #10](https://github.com/yichen11818/NeteaseTSBot/pull/10) (thanks `@yume2017cn`). See [Bilibili chat commands](docs/chat-bilibili.md) and [optional user levels](docs/levels.md) for extensions.

| Chinese | English | Behavior |
| --- | --- | --- |
| `歌单 <关键词>` | `playlist <keywords>` | Search Netease playlists and list up to 5 matches; scoped per TS user for 5 minutes. |
| `歌单 id:<ID>` | `playlist id:<ID>` | Import a Netease playlist directly by positive integer ID (`playlist id:123456789`). |
| `选择 <编号>` | `select <number>` | Queue playable tracks from your latest playlist search and start playing if idle. |
| `播放` | `play` | With no arguments, start playing the first track in the queue. |
| `播放 <ID/关键词/分享链接/#序号>` | `play <ID / keywords / share URL / #N>` | Search and immediately play; supports pasting Netease / QQ / Bilibili / Kugou app share copy or short links (`163cn.tv`, `c*.y.qq.com`, `b23.tv`, `t*.kugou.com`), or `#1`–`#10` from recent chat search results. |
| `搜索 [-n\|-q\|-k\|-j] <关键词>` | `search [-n\|-q\|-k\|-j] <keywords>` | Search across Netease / QQ / Kugou / Jellyfin and cache results for `#N` selection; long replies are automatically chunked safely by UTF-8 byte length. |
| `酷狗 <关键词>` / `jellyfin <关键词>` | `kg <keywords>` / `jf <keywords>` | Search & play directly from Kugou or Jellyfin (`kgadd` / `jfadd` to enqueue without interrupting). |
| `保存队列 <名称>` / `加载队列 [-a] <名称>` / `队列清单` | `save <name>` / `load [-a] <name>` / `queues` | Save current queue, replace or append (`-a`) a saved queue, or list saved queues (when Saved Queues is enabled). |
| `清空` | `clear` | Clear the queue, stop current playback, cancel loading tracks, and reset shuffle history. |
| `随机` / `随机播放` | `random` / `shuffle` | Switch to shuffle mode; starts a random queued track if idle. |
| `顺序` / `顺序播放` | `order` | Switch back to in-order playback. |
| `合集 <合集或视频链接>` | — | Import a Bilibili UGC collection (strips TS `[URL]` wrappers, checks multi-P first) and play track 1. |
| `收藏夹 <收藏夹链接或 media_id>` | — | Import a public Bilibili favorites folder (up to 100 items, skips oversized tracks) and play track 1. |

> Send `help`, `?`, `帮助`, `菜单`, or `指令` for full in-channel help. A bare numeric argument (e.g. `playlist 123456789`) remains a keyword search — use `id:` for direct ID import. Direct ID imports preserve your previous search results for subsequent `select` commands.

## Multi-Server Deployment

Run **multiple independent TeamSpeak bots from one Compose project and one Web console**:

- Each server runs its own `backend` and `voice-service` with isolated queues, volumes, channels, music accounts, admin credentials, and persistent data; switch instances from the Web top bar (keyboard navigable, mobile & dark-theme ready).
- Generated configs include health checks, restart-on-exit policies, and log rotation; the shared Web gateway starts independently of instance health so one unavailable bot never blocks the management UI.
- Existing single-server startup scripts remain untouched. Full setup, legacy migration, and verification scope are in the [multi-server operations guide](HOWTOSTART.md#一个项目连接多个-teamspeak-服务器).

```bash
cp servers.example.json servers.json
python scripts/multi_server.py --init-env
# Review generated env files & docker-compose.multi.json, then build and start from source
```

## Architecture & Design

```text
   [web (Vue3)]  <--HTTP-->  [backend (FastAPI)]  <--gRPC-->  [voice-service (Rust)]  -->  TeamSpeak (TS3/TS6)
                                 |
                                 ├── HTTP (optional) --> [NeteaseCloudMusicApi]
                                 └── Built-in       --> QQ Music / Bilibili
```

| Component | Stack | Responsibility |
| --- | --- | --- |
| `backend/` | Python · FastAPI | Queues, auth/RBAC, Netease/QQ/Bilibili adapters, audio cache, and `/external/*` API |
| `voice-service/` | Rust · gRPC | TeamSpeak TS3/TS6 client connection, audio decoding/streaming, and chat commands |
| `web/` | Vue 3 · Vite | Web console, theme gallery, fullscreen player, setup wizard, and server selector |

<details>
<summary>Why TSBot: Solving dependency coupling in legacy TS3AudioBot stacks</summary>

Traditional stacks (`TS3AudioBot` + `NeteaseCloudMusicApi` + `TS3AudioBot-NetEaseCloudmusic-plugin`) frequently suffered from:

1. **Heavy coupling** across tightly bound runtime versions and interfaces.
2. **Hard API updates** whenever upstream Netease endpoints changed.
3. **Critical plugin disappearance** when third-party plugins went unmaintained.

TSBot decouples **voice streaming** (`voice-service` over gRPC) from **music adapters** (`backend`, treating `NeteaseCloudMusicApi` as a replaceable HTTP dependency) and **Web UI** (`web/`), allowing each layer to evolve independently.

</details>

### Documentation

| Document | Topic |
| --- | --- |
| [HOWTOSTART.md](HOWTOSTART.md) | Full operations & deployment guide (source, Docker, multi-server, debugging) |
| [docs/LOGGING.md](docs/LOGGING.md) | Unified logging & `log-viewer.sh` / `unified-logger.sh` |
| [docs/API.md](docs/API.md) | Backend & `/external/*` HTTP API reference |
| [docs/DEMO.md](docs/DEMO.md) | Offline demo build & GitHub Pages deployment |
| [docs/MUSIC_QUALITY.md](docs/MUSIC_QUALITY.md) | Quality tiers & fallback behavior across Netease, QQ, and Bilibili |
| [docs/PLAYBACK_RECOVERY.md](docs/PLAYBACK_RECOVERY.md) | Playback recovery & cooldown behavior |
| [docs/chat-bilibili.md](docs/chat-bilibili.md) | Bilibili chat playback, multi-P, collections, and favorites |
| [docs/levels.md](docs/levels.md) | Optional TeamSpeak user levels & permissions (PR #19) |
| [web/README.md](web/README.md) | Frontend architecture, dev proxy, and build scripts |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Contribution guidelines & starter tasks |
| [CHANGELOG.md](CHANGELOG.md) | Release history index |
| [SECURITY.md](SECURITY.md) | Security model, secrets handling & vulnerability reporting |

<a id="quick-start-recommended"></a>

## Source Installation & Local Development

### System Requirements

- **Linux** (Ubuntu 20.04+ recommended)
- **Python**: `3.8+`
- **Node.js**: `18+` (`20+` recommended)
- **Rust**: `1.70+` (for `voice-service`)
- **Music source dependencies**: `NeteaseCloudMusicApi` (only for Netease), QQ Music (built in; user playlists/stable URLs usually require an admin cookie), Playwright Chromium (optional fallback for Bilibili AI subtitles, disabled by default; install one-click in Web console or run `pip install -r backend/requirements-optional.txt && python -m playwright install chromium`).

### 1) Configure Environment Variables

```bash
cp tsbot.env.example tsbot.env
```

For a new installation, set `TSBOT_COOKIE_KEY` to your own random key (keep the same key across upgrades so encrypted credentials stay readable). On first launch, `backend` writes a one-time `admin` password to `logs/initial-admin-password.txt` and requires changing it on login. If you lose the admin password, run from the project root:

```bash
backend/.venv/bin/python -m backend.admin_cli reset-password
```

<details>
<summary>Expand configuration flow, uploads directory, and PCM prefetch details</summary>

- **Save vs. Apply & Voice auto-restart**: Saving stages changes in SQLite; Applying merges staged changes and updates running services. When TeamSpeak, Voice, or bot avatar settings change, `voice-service` disconnects cleanly, restarts with the updated config version, and reports back to the Web UI (without Docker socket or systemd permissions).
- **PCM prefetch limit (seconds)**: Configured under `System settings → Advanced → Services & logs` (default `5` seconds, integer `1–30`). It bounds decoded audio held ahead of playback on the bounded reader channel for every source without truncating long tracks or limiting quality; applying restarts Voice and interrupts active playback. `TSBOT_VOICE_PCM_BUFFER_SECONDS` seeds a new DB setting or configures standalone Voice (missing/non-integer/out-of-range values fall back to `5` seconds; unlimited buffering is not supported). Because the decoder/process carry their own overhead, this is not a total process-memory limit.
- **Consolidated settings & uploads**: TeamSpeak connection/channel/identity/bio live in one category; Voice host/runtime live in one category; Netease, QQ, and Bilibili cookies live under `System settings → Music membership login` (`/cookie` redirects there). Web UI icons and bot avatars are uploaded directly via the browser into `uploads/` next to the SQLite database (`data/uploads/` in Docker Compose).
- **Read-only startup env vars**: `TSBOT_WEB_HOST`, `TSBOT_WEB_PORT`, Web proxy targets, allowed hosts, and dev ports control process launch and are displayed read-only in settings. `TSBOT_ADMIN_TOKEN` is a legacy one-time initialization input, not an ongoing admin API credential.

</details>

### 2) Install Dependencies

```bash
# Backend (Python)
cd backend && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# Optional: Bilibili AI-subtitle fallback
# pip install -r requirements-optional.txt && python -m playwright install chromium
cd ..

# Frontend (Node)
cd web && npm install && cd ..

# Voice service (Rust — install via https://rustup.rs/)
make voice-build
```

You can also use the convenience Makefile targets:

```bash
make backend-setup
make web-build
make all
```

### 3) Run Options

- **Foreground startup (production-style, 3 terminals)**:

  ```bash
  ./scripts/local/run-voicemake.sh
  ./scripts/local/run-backend.sh
  ./scripts/local/run-web.sh
  ```

  Reads root `tsbot.env` automatically; `scripts/local/run-web.sh` builds the bundle and runs `vite preview` on `TSBOT_WEB_PORT` (default `8080`).

- **One-command background startup (`nohup`, recommended for remote servers; or `make start` / `make status` / `make stop`)**:

  ```bash
  chmod +x ./scripts/local/*.sh
  ./scripts/local/nohup-start.sh   # launches voice/backend/web and writes logs to logs/
  ./scripts/local/nohup-status.sh  # inspect ports and log paths
  ./scripts/local/nohup-stop.sh    # stop all processes
  ```

- **Local development (reload / Vite dev server, 3 terminals)**:

  ```bash
  ./scripts/local/run-voicemake.sh
  backend/.venv/bin/uvicorn backend.main:app --reload --reload-exclude "backend/_generated/*" --host 127.0.0.1 --port 8009
  npm --prefix web run dev
  ```

  Local development serves `http://127.0.0.1:5173` and proxies `/api` to the backend.

---

<p align="center">
  <b>🌟 推荐项目 / Related Project</b><br><br>
  <a href="https://github.com/EchoSixHIYA/WebSpeak-client-for-TeamSpeak">
    <img src="https://gh-card.dev/repos/EchoSixHIYA/WebSpeak-client-for-TeamSpeak.svg?fullname=true" alt="WebSpeak-client-for-TeamSpeak" />
  </a><br />
  <sub><a href="https://github.com/EchoSixHIYA/WebSpeak-client-for-TeamSpeak">EchoSixHIYA/WebSpeak-client-for-TeamSpeak</a> — Open-source TeamSpeak Web Client</sub>
</p>

## Docker Deployment

The repository includes `docker-compose.yml`, `docker-compose.prebuilt.yml`, `Dockerfile.backend`, `Dockerfile.voice-service`, and `Dockerfile.web`.

### 1) Prepare Env File

```bash
cp tsbot.env.example tsbot.env
```

If `NeteaseCloudMusicApi` runs on the Docker host, set its URL to `http://host.docker.internal:3000/` in Web system settings after startup.

### 2) Build & Run Locally

```bash
docker compose up -d --build
```

> The built-in `backend` image omits Playwright Chromium by default for smaller size and faster builds. Enable it at runtime via one-click install under Bilibili settings (`PLAYWRIGHT_BROWSERS_PATH`), or bake it in with `--build-arg INSTALL_PLAYWRIGHT=1`.

### 3) Inspect & Stop

```bash
docker compose ps
docker compose logs -f backend
docker compose logs -f web
docker compose down
```

Compose runs 3 services by default:

| Service | Default Port | Notes |
| --- | --- | --- |
| `voice-service` | `50051` (container network only) | Rust voice client; host debugging steps in [HOWTOSTART.md](HOWTOSTART.md#docker-运行) |
| `backend` | `8009` | Python / FastAPI backend |
| `web` | `8080` | Nginx serves built Web assets and proxies `/api/*` to `backend` |

### 4) Use Published Images Directly (Docker Hub / GHCR)

```bash
# Docker Hub (default latest)
docker compose -f docker-compose.prebuilt.yml up -d

# Pin a release tag, for example v1.4.1
TSBOT_IMAGE_TAG=v1.4.1 docker compose -f docker-compose.prebuilt.yml up -d

# Switch to GHCR
TSBOT_IMAGE_REGISTRY=ghcr.io \
TSBOT_IMAGE_NAMESPACE=yichen11818 \
docker compose -f docker-compose.prebuilt.yml up -d
```

Image naming format (default Docker Hub namespace is `yumi118`; current GHCR owner is `yichen11818`; forks can override via env vars):

- `docker.io/<namespace>/neteasetsbot-backend:<tag>`
- `docker.io/<namespace>/neteasetsbot-web:<tag>`
- `docker.io/<namespace>/neteasetsbot-voice-service:<tag>`
- `docker.io/<namespace>/neteasetsbot-discord-voice:<tag>` (optional Discord DAVE E2EE driver)
- `ghcr.io/<owner>/neteasetsbot-backend:<tag>`
- `ghcr.io/<owner>/neteasetsbot-web:<tag>`
- `ghcr.io/<owner>/neteasetsbot-voice-service:<tag>`
- `ghcr.io/<owner>/neteasetsbot-discord-voice:<tag>` (optional)

> Notes: The publish workflow builds multi-arch images for `linux/amd64` and `linux/arm64` starting with **`v1.3.0`** and `latest` (`v1.2.0` and earlier tags are `amd64` only). GitHub **Packages** only lists GHCR images; seeing **4 separate repositories** (`backend`, `web`, `voice-service`, `discord-voice`) is expected; GitHub **Releases** also ships `tsbot-<version>-linux-amd64.tar.gz` and `SHA256SUMS.txt` (from v1.0.0, containing tracked sources, multi-server tools, compiled Voice binary, and Web assets — see [HOWTOSTART.md](HOWTOSTART.md)).

## Default Ports & Logging

| Service | Default Address | Env Var / Notes |
| --- | --- | --- |
| `voice-service` gRPC | `127.0.0.1:50051` | `TSBOT_VOICE_GRPC_ADDR` |
| `backend` (API & OpenAPI) | `127.0.0.1:8009` | `TSBOT_PORT` · Docs at `http://127.0.0.1:8009/docs` |
| `web` (Production / Docker) | `127.0.0.1:8080` | `TSBOT_WEB_PORT` |
| `web` (Local Dev Server) | `127.0.0.1:5173` | `VITE_DEV_PORT` |

Logs are written to `logs/backend.log`, `logs/voice.log`, and `logs/web.log` by default. See [docs/LOGGING.md](docs/LOGGING.md) (`scripts/log-viewer.sh` / `scripts/unified-logger.sh`).

## External API Token

Expose stable backend endpoints to external scripts, dashboards, or bots by configuring one or more tokens in the Web console's **External API** settings (`TSBOT_API_TOKEN` / `TSBOT_API_TOKENS`). Once enabled, `/external/*` accepts either header (see [docs/API.md](docs/API.md)):

- `Authorization: Bearer <token>`
- `x-api-token: <token>`

Recommended `/external/*` endpoints:

- `/external/status`: read current playback state and queue preview
- `/external/search`: unified search across `netease` / `qqmusic` / `bilibili`
- `/external/queue`: enqueue by track ID or search keywords
- `/external/history`: read recently played tracks
- `/external/history/{history_id}/replay`: re-queue or play a track from history

## Platform Login State (Netease / QQ Music / Bilibili)

Manage platform authorizations centrally under **System settings → Music membership login** (the old `/cookie` URL redirects here). Admin credentials are encrypted in `tsbot.db` using `TSBOT_COOKIE_KEY`. Direct admin API clients authenticate through `/auth/login`, retain the admin session, and send the session CSRF token on state-changing requests.

<details>
<summary>Expand Netease, QQ Music, and Bilibili credential details & admin endpoints</summary>

### Netease Cookie

- **Per-server browser isolation & liked songs**: Personal account cookies live in the browser and are scoped per server in multi-server mode (shared between Account and Liked Songs; legacy global cookies migrate once and retire on read/replace/clear). Liked songs support search by title, artist, or album and sorting by original order, newest addition, or title; 200 tracks render initially with incremental loading while search/sort cover the full fetched collection (missing addition timestamps sort last, explicit failure notices, Refresh forces reload).
- **Risk-control quality fallback**: For `auto` quality, `-460` triggers a standard-quality retry and then a legacy `320000 bps` endpoint attempt only if needed; explicit quality choices do not auto-downgrade. See [docs/MUSIC_QUALITY.md](docs/MUSIC_QUALITY.md).
- **Admin endpoints**: `POST /admin/cookie`, `GET /admin/status`, `GET /admin/account`, `GET /admin/qr/*` (also configurable via the Web setup UI; see `web/README.md`).

### QQ Music Cookie

- Encrypts admin QQ Music cookies in `tsbot.db` for stable play URLs and user playlists.
- Supports in-console QR login and `GET /admin/qqmusic/status`, `POST /admin/qqmusic/cookie`, `POST /admin/qqmusic/qr/confirm`.

### Bilibili Cookie

- Supports QR login, manual cookie entry, and live validity checking. With a cookie, the player API returns AI subtitle tracks and member audio tiers directly.
- Optional Chromium fallback stays disabled by default and can be downloaded from the same card when needed.

</details>

## Project Structure

```text
.
├── backend/         # FastAPI backend
├── web/             # Vue 3 frontend
├── voice-service/   # Rust voice service (gRPC + TeamSpeak)
├── discord_voice/   # Optional Discord voice driver (DAVE E2EE)
├── proto/           # gRPC proto definitions
├── docker/          # All Dockerfiles, Nginx configs & AIO supervisor
├── deploy/          # App stores (1Panel/CasaOS/NAS/Unraid), standalone ncm-api & aux Compose
├── scripts/         # One-click installers, updater, multi-server & local/ dev scripts
├── docs-site/       # Bilingual VitePress documentation site
├── docs/            # API, logging, release notes, and screenshots
├── tests/           # Backend & deployment regression tests
├── docker-compose*.yml
├── HOWTOSTART.md
└── tsbot.env.example
```

## FAQ

- **Is the Web port 5173 or 8080?**
  `5173` is the local Vite dev server (`npm --prefix web run dev` / `VITE_DEV_PORT`); `8080` is the production foreground and Docker default (`scripts/local/run-web.sh` / `scripts/local/nohup-start.sh` / `TSBOT_WEB_PORT`).
- **Frontend request errors or cannot reach backend?**
  Use the default `VITE_API_BASE=/api`, proxied by Vite dev/preview or Docker Nginx to `backend`. Otherwise set `VITE_API_BASE` or `TSBOT_WEB_API_PROXY_TARGET`.
- **Vite host security error when accessing via domain?**
  Whitelist only required domains in `tsbot.env` via `TSBOT_WEB_ALLOWED_HOSTS="dev.example.com,.example.com"`.
- **Backend cannot reach `voice-service`?**
  Verify `TSBOT_VOICE_GRPC_ADDR` is `127.0.0.1:50051` and ensure `make voice-run` or `scripts/local/run-voicemake.sh` is running.
- **Is TS6 fully supported?**
  Primary client connections support TS6 via Web system settings (`TSBOT_TS3_*` env vars remain for initial migration only). Legacy `TSBOT_TS3_SERVERQUERY_*` remains an old ServerQuery fallback, not TS6 HTTP(S) Query.

## Contributors and Thanks

Deployment reports, reproducible bug reports, documentation, translations, and code are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) and its starter tasks — you can work on one component at a time without mastering Python, Vue, and Rust all at once.

If TSBot helps you, consider starring the repository; use GitHub **Watch → Custom → Releases** for release notifications.

Thank you to everyone who has contributed code, docs, proposals, bug reports, and real-world verification (unmerged proposals are appreciated too; see linked PRs for status):

### Code and Maintenance

| Contributor | Contribution |
| --- | --- |
| [@yichen11818](https://github.com/yichen11818) | Project creation and maintenance, core features, deployment support, documentation, and community support. |
| [@BreadAira](https://github.com/BreadAira) | Fixes for Netease cookie parsing, Bilibili covers, shared audio files and Chromium in Docker deployments ([PR #9](https://github.com/yichen11818/NeteaseTSBot/pull/9), [Issue #8](https://github.com/yichen11818/NeteaseTSBot/issues/8)). |
| [@Marius128](https://github.com/Marius128) | Optional TeamSpeak user levels, Bilibili chat playback commands, and accompanying documentation and tests ([PR #19](https://github.com/yichen11818/NeteaseTSBot/pull/19)). |
| [@nitonitori](https://github.com/nitonitori) | Netease automatic quality fallback on risk-control errors, direct playlist ID imports, configurable playback recovery and cooldown, separate Netease and QQ Music quality defaults, configurable PCM prefetch with backpressure, backend Playwright image build fix, and QQ Music playlist import fix for TeamSpeak chat and Web shares ([PR #22](https://github.com/yichen11818/NeteaseTSBot/pull/22), [#23](https://github.com/yichen11818/NeteaseTSBot/pull/23), [#26](https://github.com/yichen11818/NeteaseTSBot/pull/26), [#27](https://github.com/yichen11818/NeteaseTSBot/pull/27), [#29](https://github.com/yichen11818/NeteaseTSBot/pull/29), [#31](https://github.com/yichen11818/NeteaseTSBot/pull/31), [#44](https://github.com/yichen11818/NeteaseTSBot/pull/44), all merged). Thank you for the accompanying documentation, regression tests, and fixes addressing review findings. |
| [@ZhuMengMeng666](https://github.com/ZhuMengMeng666) | Per-server personal Netease cookie isolation, legacy bitrate fallback after automatic quality risk-control failures, multi-server health checks, restart policies and log rotation, liked-song search/sorting/incremental display, server selector improvements, and volume bar styling with mouse-wheel volume control ([PR #32](https://github.com/yichen11818/NeteaseTSBot/pull/32), [#33](https://github.com/yichen11818/NeteaseTSBot/pull/33), [#34](https://github.com/yichen11818/NeteaseTSBot/pull/34), [#35](https://github.com/yichen11818/NeteaseTSBot/pull/35), [#40](https://github.com/yichen11818/NeteaseTSBot/pull/40), all merged). Thank you for improving multi-server operation and frontend UX. |
| [@JCXYOZH](https://github.com/JCXYOZH) | Fixed constant-time auth/CSRF/API-token comparisons raising 500 errors on non-ASCII inputs, with regression tests ([PR #43](https://github.com/yichen11818/NeteaseTSBot/pull/43), merged). |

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

### Open-Source Acknowledgments

- **[ZHANGTIANYAO1/teamspeak-music-bot](https://github.com/ZHANGTIANYAO1/teamspeak-music-bot)** (MIT) — Reference for voice ducking, empty-channel auto-pause/resume, saved queues & startup queue resume, Jellyfin integration, drag-and-drop temp uploads, QQ Music managed auto-renewal, app share link resolution + `#N` selection, and the Kugou direct adapter.
- **[MakcRe/KuGouMusicApi](https://github.com/MakcRe/KuGouMusicApi)** (MIT) — Protocol reference for Kugou client encryption, signing, and KRC lyric decoding.
- **[Jellyfin](https://jellyfin.org/)** — Open-source media server powering self-hosted music libraries and playback reporting.
- **[ChocoMeow/Vocard](https://github.com/ChocoMeow/Vocard)** / **[museofficial/muse](https://github.com/museofficial/muse)** / **[Ariastarcos/mirasaki-music-bot](https://github.com/Ariastarcos/mirasaki-music-bot)** — Inspiration for Discord interactive Embed player cards, native Slash Commands, Spotify link bridging, YouTube SponsorBlock, Loudnorm, and one-click FX presets.

### Community & Friendly Links

- **[LINUX DO](https://linux.do/)** — Developer & tech community; thank you for the feedback, discussion, and support for open-source projects.
- **[GitHub Discussions](https://github.com/yichen11818/NeteaseTSBot/discussions)** — Q&A, deployment experiences, and feature ideas.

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

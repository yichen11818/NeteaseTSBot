<div align="center">

<img src="web/public/favicon.svg" width="68" height="68" alt="TSBot Logo" />

<h1>TSBot</h1>

<p><strong>Self-Hosted TeamSpeak 3 / 6 &amp; Discord Multi-Source Music Bot</strong></p>

<p>
Stream <b>NetEase, QQ Music, Kugou Direct, Jellyfin, Bilibili, YouTube (yt-dlp), Spotify Bridge, Direct Radio URLs, Local Audio &amp; Drag-and-Drop Temp Uploads</b> via chat commands or a 7-locale Web console,<br />
with voice ducking, EBU R128 loudness leveling, empty-channel auto-pause, saved queues, word-by-word lyrics, 5 switchable panoramic player layouts, 16 themes, live stereo FX &amp; multi-arch Docker / NAS templates.
</p>

[![Release](https://img.shields.io/github/v/release/yichen11818/NeteaseTSBot?style=flat-square&color=2563eb)](https://github.com/yichen11818/NeteaseTSBot/releases/latest) [![CI](https://img.shields.io/github/actions/workflow/status/yichen11818/NeteaseTSBot/checks.yml?branch=main&style=flat-square&label=CI)](https://github.com/yichen11818/NeteaseTSBot/actions/workflows/checks.yml) [![Docker Pulls](https://img.shields.io/docker/pulls/yumi118/neteasetsbot-backend?style=flat-square&logo=docker&logoColor=white&label=Docker%20Pulls&color=0ea5e9)](https://hub.docker.com/r/yumi118/neteasetsbot-backend) [![License](https://img.shields.io/badge/license-MIT-blue?style=flat-square)](LICENSE) ![Platform](https://img.shields.io/badge/platform-Linux%20amd64%20%7C%20arm64-informational?style=flat-square) [![Stars](https://img.shields.io/github/stars/yichen11818/NeteaseTSBot?style=flat-square&color=f59e0b)](https://github.com/yichen11818/NeteaseTSBot/stargazers) [![Discussions](https://img.shields.io/badge/community-Discussions-8b5cf6?style=flat-square)](https://github.com/yichen11818/NeteaseTSBot/discussions) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen?style=flat-square)](CONTRIBUTING.md) [![中文 README](https://img.shields.io/badge/README-%E4%B8%AD%E6%96%87-dc2626?style=flat-square)](README.md)

<p>
  <a href="https://yichen11818.github.io/NeteaseTSBot/en/"><b>📖 Documentation</b></a> ·
  <a href="https://yichen11818.github.io/NeteaseTSBot/demo/?lang=en"><b>🎧 Live Demo</b></a> ·
  <a href="https://yichen11818.github.io/NeteaseTSBot/en/config/netease-api">🎵 NetEase API</a> ·
  <a href="#preview">Preview</a> ·
  <a href="#features">Features</a> ·
  <a href="#deployment--guides">Guides</a> ·
  <a href="#architecture--design">Architecture</a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="https://github.com/yichen11818/NeteaseTSBot/discussions">Discussions</a> ·
  <a href="https://github.com/yichen11818/NeteaseTSBot/issues/new/choose">Issues</a>
</p>

</div>

---

## Preview

> Captured from a live self-hosted deployment (TeamSpeak Server + `voice-service` + `backend` + `web` + native TeamSpeak desktop client). All 5 fullscreen layouts are **independent, switchable themes**—not stitched screenshots.

<div align="center">
  <img src="docs/screenshots/v1.2-live/player-amll.webp" alt="TSBot Fullscreen Player - Lyric Sweep (AMLL Liquid Glass)" />
  <br />
  <sub><b>Fullscreen Player · Lyric Sweep (AMLL Liquid Glass)</b> — Real-time word-by-word karaoke lyrics, romaji &amp; translations, dynamic gradient backdrop, and frosted transport bar</sub>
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
<summary>🖼️ View more live screenshots (Aggregated search / Web Settings / WebSpeak / Mobile)</summary>

<br />

<table>
  <tr>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-search-multi.webp" alt="Aggregated multi-platform search" /><br />
      <sub><b>Aggregated Search (NetEase / QQ / Kugou / Bilibili / yt-dlp)</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-settings-ts.webp" alt="Web system settings and avatar upload" /><br />
      <sub><b>Web Settings · 3-Step Wizard &amp; Hot Reconnect</b></sub>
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
| **TeamSpeak Voice** | Standalone Rust `voice-service` connects natively to **TS3 / TS6** channels for stereo playback, text chat control, dynamic album-cover avatars, optional **Voice Ducking** (smooth Attack/Hold/Release), **Empty-Channel Auto-Pause / Resume**, and **TS6 Online Levels** |
| **Multi-Platform Sources** | **NetEase Cloud Music** (auto-wired with [`MFC-Creations/NeteaseCloudMusicApi`](https://github.com/MFC-Creations/NeteaseCloudMusicApi): YRC word-by-word lyrics, `/cloudsearch`, Vivid Surround `vivid`, `randomCNIP`, grey/VIP auto-unblock, Official Charts / Daily Picks / Personal FM), **QQ Music** (built-in + 24h managed auto-renewal), **Kugou Direct** (built-in zero-container adapter + KRC lyrics), **Jellyfin** (optional personal music library), and **Bilibili Audio** (built-in: multi-P, collections, favorites, AI subtitles) |
| **Fullscreen Player** | **5 switchable layouts** (Split / Stage / Lyric Sweep / Vinyl / Cassette) + **4 dynamic GL/Canvas backdrops** + **24 presets** + **OKLab cover palette extraction** + **YRC karaoke lyrics &amp; romaji/translation tracks** |
| **16 Themes &amp; 7 Locales** | **8 light &amp; 8 dark** WCAG-verified console themes, **7 UI languages (ZH-CN / ZH-TW / EN / JA / KO / DE / RU)**, adaptive 4-bar waveform `BrandLogo`, and aggregated multi-source search |
| **Universal Sources &amp; Share Links** | Built-in **`yt-dlp`**, **direct audio / radio URLs** (SSRF-guarded), **local music library**, optional **Web drag-and-drop audio/video temp upload** (auto audio extraction &amp; auto-cleanup), plus **App share copy / short-link auto-resolution** &amp; chat `!play #N` |
| **Saved Queues &amp; Auto-Resume** | Optional **Saved Queues** (Web UI + `!save` / `!load [-a]` / `!queues`) and **Auto-Resume Queue on Startup** |
| **Optional Discord Driver** | Drop-in gRPC voice service with mandatory **DAVE E2EE** (`discord.py >= 2.7` + `davey`), native `/slash` commands, in-place interactive Embed player cards, auto-join, empty-channel pause/leave, and voice channel status |
| **NAS, App Stores &amp; AIO Image** | Multi-arch `linux/amd64` + `linux/arm64` prebuilt &amp; single-container All-in-One images; ready-to-import packages for **1Panel, CasaOS / ZimaOS, Unraid, fnOS, Synology &amp; Portainer** in [deploy/appstores/](deploy/appstores/README.md) |
| **Playback, Presets &amp; Loudnorm** | 4-mode cycling, wheel volume, Web-customizable chat command prefixes &amp; aliases, frosted Audio FX popover with 7 one-click presets (Nightcore / Slowed+Reverb / 8D / Bass / Karaoke / Vaporwave), optional EBU R128 Loudnorm, Spotify link bridge, and YouTube SponsorBlock |
| **Multi-Server Gateway** | Manage multiple independent bots from one Compose project and one Web entry point with per-server cookies, health checks, and log rotation |
| **External API** | Stable `/external/*` endpoints (search, queue, status, history, replay) backed by OpenAPI docs |

> Release history: [CHANGELOG.md](CHANGELOG.md) · [v1.4.8 Web Playlist Keyword Search, Personal NetEase Playlists (Per-User Isolation) & Dark Detail Polish](docs/releases/v1.4.8.md) · [v1.4.7 Site-Wide Queue/Bookmark Feedback, UI Polish & TeamSpeak Kick/Ban Diagnostics](docs/releases/v1.4.7.md) · [v1.4.6 Multi-Bot GZip Proxy Fix, Proxy/GZip Hardening, Targeted Voice Error Diagnostics & Docs Comparison](docs/releases/v1.4.6.md) · [v1.4.5 Personal Multi-Platform Likes Isolation, QQ Auto-Renewal, Built-in Cross-Source Unblock & Voice Stability](docs/releases/v1.4.5.md) · [v1.4.4 Remove Played from Queue, Settings UI Redesign & 405 Fix](docs/releases/v1.4.4.md) · [v1.4.3 Built-in WebUI Multi-Bot Manager, Endless Radio, Backup/Restore & Hardening](docs/releases/v1.4.3.md) · [v1.4.2 Windows Portable Bundles, 6 NetEase Enhancements, AIO Image & Onboarding Suite](docs/releases/v1.4.2.md) · [v1.4.1 7-Locale i18n, Aggregated Search, Web Power Suite & Settings Toggles](docs/releases/v1.4.1.md) · [v1.4.0 Voice Behavior, Jellyfin/Kugou/Spotify, Web Commands, Discord Upgrade & FX Presets](docs/releases/v1.4.0.md) · [v1.3.1 1Panel/CasaOS Template Fixes](docs/releases/v1.3.1.md) · [v1.3.0 Universal Sources, EN/ZH i18n, Discord & ARM64](docs/releases/v1.3.0.md) · [v1.2.0 Themes & Fullscreen Player](docs/releases/v1.2.0.md) · [v1.1.0 Bilibili & Playback Modes](docs/releases/v1.1.0.md) · [v1.0.0 Initial Release](docs/releases/v1.0.0.md)

## Comparison

| Dimension | TSBot (NeteaseTSBot) | Legacy `TS3AudioBot` + Plugins |
| --- | --- | --- |
| **Architecture** | Decoupled Rust voice (`gRPC`) + FastAPI backend + Vue 3 web console | Tightly coupled core, plugins, and music API versions |
| **TS3 / TS6 / Discord** | Native Rust voice client for TS3 &amp; TS6 (no legacy C++ SDK), plus optional Discord DAVE driver | Often requires extra patches or wrappers; no Discord support |
| **Music Sources** | **Built-in** QQ Music, Kugou Direct, Bilibili (multi-P / collections / favorites / AI subtitles), yt-dlp, Spotify bridge &amp; Jellyfin + auto-wired active NetEase API | Relies on third-party plugins prone to abandonment |
| **UX &amp; Visuals** | Chat commands + Web console, 16 themes, Vinyl/Cassette/AMLL karaoke fullscreen player, live audio FX | Mostly text-command driven without synced lyrics or Web FX |
| **Multi-Server &amp; Ops** | Full Web settings, 3-step Setup Wizard, QR logins, hot reconnect, single-entry multi-server gateway | Manual config files and separate unmanaged processes |

<a id="start-with-prebuilt-docker-images"></a>

## Deployment &amp; Guides

> To keep this README focused on introducing and showcasing TSBot, **all installation, deployment, configuration, and troubleshooting tutorials live on the bilingual documentation site**:
>
> 👉 **[Open NeteaseTSBot Documentation →](https://yichen11818.github.io/NeteaseTSBot/en/)** ([5-Minute Quick Start](https://yichen11818.github.io/NeteaseTSBot/en/guide/getting-started) · [One-Click Installer &amp; Safe Upgrade](https://yichen11818.github.io/NeteaseTSBot/en/guide/install-script) · [Docker / All-in-One / Discord](https://yichen11818.github.io/NeteaseTSBot/en/guide/docker) · [NAS &amp; App Stores](https://yichen11818.github.io/NeteaseTSBot/en/guide/nas) · [NetEase API Launch Guide](https://yichen11818.github.io/NeteaseTSBot/en/config/netease-api) · [Source Build &amp; Dev](https://yichen11818.github.io/NeteaseTSBot/en/guide/source) · [Multi-Server Gateway](https://yichen11818.github.io/NeteaseTSBot/en/guide/multi-server) · [FAQ](https://yichen11818.github.io/NeteaseTSBot/en/faq/))
>
> For offline reference, see [HOWTOSTART.md](HOWTOSTART.md). To try the UI without installing anything, launch the **[Interactive Live Demo](https://yichen11818.github.io/NeteaseTSBot/demo/?lang=en)** ([Demo Guide](docs/DEMO.md)).

## Features

### TeamSpeak / TS6 &amp; Discord Support

- The `voice-service` primary client connection path supports TeamSpeak login, channel join, text messaging, and audio playback against **TS3 / TS6** servers (historical env var names remain `TSBOT_TS3_*`).
- Supports web-uploaded bot avatars, optional dynamic album-cover avatars, smooth voice ducking, empty-channel auto-pause/resume, optional TS6 online level tracking, and legacy `ServerQuery` bio fallback.
- Optional `discord_voice` driver shares the same backend and queue contract, adding mandatory DAVE E2EE voice, native `/slash` commands, in-place interactive Embed player cards, auto-join/leave, and voice channel status sync.

### Web Console &amp; Fullscreen Player

- **Queue &amp; Four Playback Modes**: Pause/resume/skip, drag-and-drop queue reordering, deduplication, and shuffle. The player bar cycles through four playback modes via a **single cycling button** (In-Order, Shuffle, List Loop, Single Loop); in-order playback keeps the queue and stops at the end (API still preserves `repeat_mode=none` for scripts).
- **Precision Volume &amp; Output Audio Effects**: The volume bar supports dragging, arrow keys, and the mouse wheel (about 2% per notch) with animated number transitions and an accurate `0%` muted readout. Both the console player bar and fullscreen player provide matching frosted glass **Audio Effects** popovers (bass, reverb, stereo pan, stereo width, L/R channel swap + 7 one-click presets); admins can enable `audio_fx_admin_only` to lock FX edits.
- **Fullscreen Player &amp; Ambient Studio**: Five switchable layouts (**Split**, **Stage**, **Lyric Sweep**, **Vinyl**, **Cassette**) paired with custom WebGL1/Canvas2D dynamic backdrops (**Flow**, **Clear Sky**, **Aurora**, **Soft Mist**) and **Classic** blurred cover art, 24 presets, and OKLab album cover palette extraction. Lyrics support NetEase YRC word-by-word karaoke sweep, toggleable romaji, bilingual translations, per-track lyric offset nudging, and click-to-seek.
- **16 Themes &amp; 7 Locales**: 8 light and 8 dark WCAG-verified themes (`Light`, `Dark`, `Moss`, `Midnight`, `Lotus`, `Ember`, `Indigo`, `Harbor`, `Sakura`, `Opal`, `Jade`, `Peach`, `Tide`, `Orchid`, `Sunset`, `Midnight Bloom`), filterable `All / Light / Dark` theme cards with 3-column miniature previews, adaptive 4-bar waveform `BrandLogo`, plus a 3-step Setup Wizard, 3s audio test tone, and sanitized diagnostic export.

### Music Sources

#### NetEase Cloud Music (Auto-Wired with `MFC-Creations/NeteaseCloudMusicApi`)

- Connects to the actively maintained [`MFC-Creations/NeteaseCloudMusicApi`](https://github.com/MFC-Creations/NeteaseCloudMusicApi) (`moefurina/neteasecloudmusicapi:latest`, also compatible with `Binaryify/NeteaseCloudMusicApi`) with automatic detection of same-stack `ncm-api`.
- Supports **`/cloudsearch`** with rich covers and VIP badges, **YRC word-by-word karaoke lyrics + romaji &amp; translations (`/lyric/new`)**, full quality tiers up to Master &amp; **Vivid Surround (`vivid`)** with risk-control fallback, **Official Charts / Daily Picks / Personal FM** discovery panel, plus Web toggles for **Random Mainland CN IP (`randomCNIP`)** and **Grey / 30s VIP Trial Auto-Unblock (`/song/url/match`)**. See the **[NetEase API Guide](https://yichen11818.github.io/NeteaseTSBot/en/config/netease-api)** for setup options.

#### QQ Music (Built-in + Managed Auto-Renewal)

- Search, track details, playlists, lyrics, album/artist/MV metadata, and stream resolution are built directly into the backend.
- **Managed Auto-Renewal Panel**: QR authorization stores OAuth renewal credentials to automatically refresh every 24h (or before expiry), displaying live renewal state (`scheduled` / `retrying` / `reauth_required` / `cookie_only`), timestamps, and a manual **Refresh Now** trigger.

#### Kugou Music (Built-in Direct Adapter)

- Self-contained pure-Python Kugou direct adapter (no external API container required) supporting search, playback, recommended playlists, Personal FM, KRC XOR+zlib lyric decoding to LRC, and optional QR / Cookie login.

#### Jellyfin Personal Music Library (Optional)

- Supports either **API Key + User ID** or **Username &amp; Password** authentication with a built-in **Test Connection** button, track search, album/playlist browsing, Instant Mix radio, direct or transcoded streaming, synced lyrics, proxied cover art (keeping API keys hidden from browsers), and playback progress reporting.

#### Bilibili Audio (Built-in)

- Built-in video search, rich metadata display (creator, category, description, likes/favorites/coins, source URL), audio download, and local caching (defaults to 72 hours / 2 GiB cap, configurable alongside max duration limits).
- **Audio Tiers &amp; Risk-Control Fallback**: Uses WBI signing with automatic search fallback on `v_voucher` challenges; picks the highest available stream tier (**Hi-Res &gt; Dolby &gt; 192K &gt; 132K &gt; 64K**) when an admin cookie is present, falling back cleanly to anonymous access.
- **Multi-P, Collections, Favorites &amp; 3-Step Subtitles**: Queues by `BV` / `av` / URL (including `?p=N`) with per-part picker and bulk import of UGC collections/favorites (up to 100 items); resolves subtitles via logged-in player API → anonymous danmaku AI subtitles → optional Playwright fallback.

#### Universal Sources &amp; Temp Uploads (Built-in)

- Built-in **`yt-dlp`** (YouTube, SoundCloud, and 1,000+ sites with optional proxy, encrypted `cookies.txt`, and **SponsorBlock** ad/non-music skipping), **Spotify Link Bridge** (zero API key required), **Direct URL / Web Radio** (SSRF-guarded by default), **Local Music Library** (sidecar `.lrc` lyrics), and optional **Drag-and-Drop Temporary Media Upload** (auto audio extraction via FFmpeg and automatic cleanup).

### TeamSpeak / Discord Chat Commands

Commands accept Chinese or English, and prefixes, enabled states, and custom aliases can all be configured visually in the Web console (with one-click cheat-sheet copy). The NetEase playlist commands below were reimplemented with isolation, expiration, and queue-state tests based on [PR #10](https://github.com/yichen11818/NeteaseTSBot/pull/10) (thanks `@yume2017cn`). See [Bilibili chat commands](docs/chat-bilibili.md) and [optional user levels](docs/levels.md) for extensions.

| Chinese | English | Behavior |
| --- | --- | --- |
| `歌单 <关键词>` | `playlist <keywords>` | Search NetEase playlists and list up to 5 matches; scoped per user for 5 minutes. |
| `歌单 id:<ID>` | `playlist id:<ID>` | Import a NetEase playlist directly by positive integer ID (`playlist id:123456789`). |
| `选择 <编号>` | `select <number>` | Queue playable tracks from your latest playlist search and start playing if idle. |
| `播放` | `play` | With no arguments, start playing the first track in the queue. |
| `播放 <ID/关键词/分享链接/#序号>` | `play <ID / keywords / share URL / #N>` | Search and immediately play; supports pasting NetEase / QQ / Bilibili / Kugou / Spotify app share copy or short links (`163cn.tv`, `c*.y.qq.com`, `b23.tv`, `t*.kugou.com`, `spotify.link`), or `#1`–`#10` from recent chat search results. |
| `搜索 [-n\|-q\|-k\|-j] <关键词>` | `search [-n\|-q\|-k\|-j] <keywords>` | Search across NetEase / QQ / Kugou / Jellyfin and cache results for `#N` selection; long replies are automatically chunked safely by UTF-8 byte length. |
| `酷狗 <关键词>` / `jellyfin <关键词>` | `kg <keywords>` / `jf <keywords>` | Search &amp; play directly from Kugou or Jellyfin (`kgadd` / `jfadd` to enqueue without interrupting). |
| `保存队列 <名称>` / `加载队列 [-a] <名称>` / `队列清单` | `save <name>` / `load [-a] <name>` / `queues` | Save current queue, replace or append (`-a`) a saved queue, or list saved queues (when Saved Queues is enabled). |
| `清空` | `clear` | Clear the queue, stop current playback, cancel loading tracks, and reset shuffle history. |
| `随机` / `随机播放` | `random` / `shuffle` | Switch to shuffle mode; starts a random queued track if idle. |
| `顺序` / `顺序播放` | `order` | Switch back to in-order playback. |
| `合集 <合集或视频链接>` | — | Import a Bilibili UGC collection (strips TS `[URL]` wrappers, checks multi-P first) and play track 1. |
| `收藏夹 <收藏夹链接或 media_id>` | — | Import a public Bilibili favorites folder (up to 100 items, skips oversized tracks) and play track 1. |

> Send `help`, `?`, `帮助`, `菜单`, or `指令` for full in-channel help; Discord also ships with native `/play`, `/skip`, `/queue`, `/fx`, and `/volume` slash commands and interactive Embed cards. Full command docs: **[Chat Commands Guide](https://yichen11818.github.io/NeteaseTSBot/en/config/commands)**.

### Multi-Server Gateway Support

Run **multiple independent TeamSpeak bots from one Compose project and one Web console** with isolated queues, volumes, channels, music accounts, admin credentials, and persistent data, switchable from the top bar without any single offline instance blocking the gateway. See the **[Multi-Server Guide](https://yichen11818.github.io/NeteaseTSBot/en/guide/multi-server)** or [HOWTOSTART.md](HOWTOSTART.md#一个项目连接多个-teamspeak-服务器).

## Architecture &amp; Design

```text
   [web (Vue3)]  <--HTTP-->  [backend (FastAPI)]  <--gRPC-->  [voice-service (Rust)]   -->  TeamSpeak (TS3/TS6)
                                 |                <--gRPC-->  [discord_voice (DAVE)]   -->  Discord
                                 ├── HTTP (optional) --> [MFC-Creations/NeteaseCloudMusicApi]
                                 └── Built-in       --> QQ / Kugou / Bilibili / yt-dlp / Spotify / Jellyfin / Local
```

| Component | Stack | Responsibility |
| --- | --- | --- |
| `backend/` | Python · FastAPI | Queues, auth/RBAC, multi-source adapters, audio cache, WebSocket sync, and `/external/*` API |
| `voice-service/` | Rust · gRPC | Native TeamSpeak TS3/TS6 client connection, FFmpeg audio FX/ducking streaming, and chat commands |
| `discord_voice/` | Python · `discord.py` + `davey` | Optional Discord voice driver (mandatory DAVE E2EE, `/slash` commands &amp; Embed cards) |
| `web/` | Vue 3 · Vite | 7-locale Web console, 16-theme gallery, 5 fullscreen player layouts, setup wizard, and server selector |

<details>
<summary>Why TSBot: Solving dependency coupling in legacy TS3AudioBot stacks</summary>

Traditional stacks (`TS3AudioBot` + `NeteaseCloudMusicApi` + `TS3AudioBot-NetEaseCloudmusic-plugin`) frequently suffered from:

1. **Heavy coupling** across tightly bound runtime versions and interfaces.
2. **Hard API updates** whenever upstream NetEase endpoints changed.
3. **Critical plugin disappearance** when third-party plugins went unmaintained.

TSBot decouples **voice streaming** (`voice-service` / `discord_voice` over gRPC) from **music adapters** (`backend`, treating `NeteaseCloudMusicApi` as a replaceable HTTP dependency) and **Web UI** (`web/`), allowing each layer to evolve independently.

</details>

### Documentation

| Document | Topic |
| --- | --- |
| **[Online Docs Site (Recommended)](https://yichen11818.github.io/NeteaseTSBot/en/)** | Bilingual VitePress guides (Install Scripts, AIO, Docker, NAS, NetEase API, Config &amp; FAQ) |
| [HOWTOSTART.md](HOWTOSTART.md) | Offline operations &amp; deployment guide (source, Docker, multi-server, debugging) |
| [docs/LOGGING.md](docs/LOGGING.md) | Unified logging &amp; log viewer scripts |
| [docs/API.md](docs/API.md) | Backend &amp; `/external/*` HTTP API reference |
| [docs/DEMO.md](docs/DEMO.md) | Offline demo build &amp; GitHub Pages deployment |
| [docs/MUSIC_QUALITY.md](docs/MUSIC_QUALITY.md) | Quality tiers &amp; fallback behavior across NetEase, QQ, and Bilibili |
| [docs/PLAYBACK_RECOVERY.md](docs/PLAYBACK_RECOVERY.md) | Playback recovery &amp; cooldown behavior |
| [docs/chat-bilibili.md](docs/chat-bilibili.md) | Bilibili chat playback, multi-P, collections, and favorites |
| [docs/levels.md](docs/levels.md) | Optional TeamSpeak user levels &amp; permissions (PR #19) |
| [web/README.md](web/README.md) | Frontend architecture, dev proxy, and build scripts |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Contribution guidelines &amp; starter tasks |
| [CHANGELOG.md](CHANGELOG.md) | Release history index |
| [SECURITY.md](SECURITY.md) | Security model, secrets handling &amp; vulnerability reporting |

## Project Structure

```text
.
├── backend/         # FastAPI backend (sources, queue, auth, REST API, WebSocket)
├── web/             # Vue 3 frontend (7 locales, 16 themes, 5 player layouts, wizard & diagnostics)
├── voice-service/   # Rust voice service (gRPC + native TeamSpeak 3/6)
├── discord_voice/   # Optional Discord voice driver (DAVE E2EE)
├── proto/           # Shared gRPC proto definitions
├── docker/          # All Dockerfiles (including AIO), Nginx configs & supervisor entrypoint
├── deploy/          # App stores (1Panel/CasaOS/NAS/Unraid), standalone ncm-api & aux Compose
├── scripts/         # One-click installers, updater, multi-server & local/ dev scripts
├── docs-site/       # Bilingual VitePress documentation site
├── docs/            # API, logging, release notes, and screenshots
├── tests/           # Backend, deployment & script regression tests
├── docker-compose*.yml
├── HOWTOSTART.md
└── tsbot.env.example
```

## Ecosystem

- **[yichen11818/webspeak-plugin-tsbot](https://github.com/yichen11818/webspeak-plugin-tsbot)** — Embedded WebSpeak API v2 `.wplugin` app auto-synced with upstream releases.
- **[Dr1mH4X/TeamSpeakClaw](https://github.com/Dr1mH4X/TeamSpeakClaw)** — LLM-powered TeamSpeak AI agent supporting the full TSBot action suite.
- **[EchoSixHIYA/WebSpeak-client-for-TeamSpeak](https://github.com/EchoSixHIYA/WebSpeak-client-for-TeamSpeak)** — Open-source browser-based TeamSpeak client.

## Contributors and Thanks

Deployment reports, reproducible bug reports, documentation, translations, and code are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) and its starter tasks — you can work on one component at a time without mastering Python, Vue, and Rust all at once.

If TSBot helps you, consider starring the repository; use GitHub **Watch → Custom → Releases** for release notifications.

Thank you to everyone who has contributed code, docs, proposals, bug reports, and real-world verification (unmerged proposals are appreciated too; see linked PRs for status):

### Code and Maintenance

| Contributor | Contribution |
| --- | --- |
| [@yichen11818](https://github.com/yichen11818) | Project creation and maintenance, core features, deployment support, documentation, and community support. |
| [@BreadAira](https://github.com/BreadAira) | Fixes for NetEase cookie parsing, Bilibili covers, shared audio files and Chromium in Docker deployments ([PR #9](https://github.com/yichen11818/NeteaseTSBot/pull/9), [Issue #8](https://github.com/yichen11818/NeteaseTSBot/issues/8)). |
| [@Marius128](https://github.com/Marius128) | Optional TeamSpeak user levels, Bilibili chat playback commands, and accompanying documentation and tests ([PR #19](https://github.com/yichen11818/NeteaseTSBot/pull/19)). |
| [@nitonitori](https://github.com/nitonitori) | NetEase automatic quality fallback on risk-control errors, direct playlist ID imports, configurable playback recovery and cooldown, separate NetEase and QQ Music quality defaults, configurable PCM prefetch with backpressure, backend Playwright image build fix, and QQ Music playlist import fix for TeamSpeak chat and Web shares ([PR #22](https://github.com/yichen11818/NeteaseTSBot/pull/22), [#23](https://github.com/yichen11818/NeteaseTSBot/pull/23), [#26](https://github.com/yichen11818/NeteaseTSBot/pull/26), [#27](https://github.com/yichen11818/NeteaseTSBot/pull/27), [#29](https://github.com/yichen11818/NeteaseTSBot/pull/29), [#31](https://github.com/yichen11818/NeteaseTSBot/pull/31), [#44](https://github.com/yichen11818/NeteaseTSBot/pull/44), all merged). Thank you for the accompanying documentation, regression tests, and fixes addressing review findings. |
| [@ZhuMengMeng666](https://github.com/ZhuMengMeng666) | Per-server personal NetEase cookie isolation, legacy bitrate fallback after automatic quality risk-control failures, multi-server health checks, restart policies and log rotation, liked-song search/sorting/incremental display, server selector improvements, and volume bar styling with mouse-wheel volume control ([PR #32](https://github.com/yichen11818/NeteaseTSBot/pull/32), [#33](https://github.com/yichen11818/NeteaseTSBot/pull/33), [#34](https://github.com/yichen11818/NeteaseTSBot/pull/34), [#35](https://github.com/yichen11818/NeteaseTSBot/pull/35), [#40](https://github.com/yichen11818/NeteaseTSBot/pull/40), all merged). Thank you for improving multi-server operation and frontend UX. |
| [@JCXYOZH](https://github.com/JCXYOZH) | Fixed constant-time auth/CSRF/API-token comparisons raising 500 errors on non-ASCII inputs, with regression tests ([PR #43](https://github.com/yichen11818/NeteaseTSBot/pull/43), merged). |

### Proposals, Reports, and Verification

| Contributor | Contribution |
| --- | --- |
| [@yume2017cn](https://github.com/yume2017cn) | Proposed shuffle, playlist selection, queue clearing, and other chat commands; investigated search display and playback state. The chat requirements were subsequently reimplemented by the maintainer ([PR #10](https://github.com/yichen11818/NeteaseTSBot/pull/10)). |
| [@Yz017](https://github.com/Yz017) | Submitted a project organization proposal ([PR #12](https://github.com/yichen11818/NeteaseTSBot/pull/12), not merged). |
| [@Ideenaster](https://github.com/Ideenaster) | Detailed reproduction, root-cause analysis, a suggested fix, and playback verification for the repeat-all queue deletion bug ([Issue #13](https://github.com/yichen11818/NeteaseTSBot/issues/13)). |
| [@TICK077](https://github.com/TICK077) | Investigated NetEase and QQ Music deployment, search, and login issues, providing logs and API results ([Issue #11](https://github.com/yichen11818/NeteaseTSBot/issues/11)). |
| [@screamingshark](https://github.com/screamingshark) | Reported and verified Docker frontend/backend connectivity issues and shared NetEase VIP playback and API findings ([Issue #4](https://github.com/yichen11818/NeteaseTSBot/issues/4), [#7](https://github.com/yichen11818/NeteaseTSBot/issues/7)). |
| [@liufeng7375-spec](https://github.com/liufeng7375-spec) | Requested TS6 support and multi-bot management, and reported NetEase QR login risk-control issues ([Issue #1](https://github.com/yichen11818/NeteaseTSBot/issues/1), [#3](https://github.com/yichen11818/NeteaseTSBot/issues/3), [#5](https://github.com/yichen11818/NeteaseTSBot/issues/5), [#6](https://github.com/yichen11818/NeteaseTSBot/issues/6)). |
| [@ZhuMengMeng666](https://github.com/ZhuMengMeng666) | Described the need to connect multiple TeamSpeak servers from a single multi-bot deployment ([Issue #18](https://github.com/yichen11818/NeteaseTSBot/issues/18)). |

Thanks also to everyone who tries, discusses, and shares the project. See [CONTRIBUTING.md](CONTRIBUTING.md) to get involved, or submit a PR to add any contribution we missed.

### Open-Source Acknowledgments

- **[ZHANGTIANYAO1/teamspeak-music-bot](https://github.com/ZHANGTIANYAO1/teamspeak-music-bot)** (MIT) — Reference for voice ducking, empty-channel auto-pause/resume, saved queues &amp; startup queue resume, Jellyfin integration, drag-and-drop temp uploads, QQ Music managed auto-renewal, app share link resolution + `#N` selection, and the Kugou direct adapter.
- **[MFC-Creations/NeteaseCloudMusicApi](https://github.com/MFC-Creations/NeteaseCloudMusicApi)** (MIT) — Actively maintained NetEase Cloud Music Node.js API service.
- **[MakcRe/KuGouMusicApi](https://github.com/MakcRe/KuGouMusicApi)** (MIT) — Protocol reference for Kugou client encryption, signing, and KRC lyric decoding.
- **[Jellyfin](https://jellyfin.org/)** — Open-source media server powering self-hosted music libraries and playback reporting.
- **[ChocoMeow/Vocard](https://github.com/ChocoMeow/Vocard)** / **[museofficial/muse](https://github.com/museofficial/muse)** / **[Ariastarcos/mirasaki-music-bot](https://github.com/Ariastarcos/mirasaki-music-bot)** — Inspiration for Discord interactive Embed player cards, native Slash Commands, Spotify link bridging, YouTube SponsorBlock, Loudnorm, and one-click FX presets.

### Community &amp; Friendly Links

- **[LINUX DO](https://linux.do/)** — Developer &amp; tech community; thank you for the feedback, discussion, and support for open-source projects.
- **[GitHub Discussions](https://github.com/yichen11818/NeteaseTSBot/discussions)** — Q&amp;A, deployment experiences, and feature ideas.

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

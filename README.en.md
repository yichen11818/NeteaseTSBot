<div align="center">

<img src="web/public/favicon.svg" width="76" height="76" alt="TSBot Logo" />

<h1>TSBot (NeteaseTSBot)</h1>

<p><strong>Open-Source Self-Hosted TeamSpeak 3 / 6 &amp; Discord Multi-Source Music Bot</strong></p>

<p>
Decoupled Architecture · Native Rust Voice Engine · 10+ Music Sources · Word-by-Word Lyrics · Modern Web Console
</p>

[![Release](https://img.shields.io/github/v/release/yichen11818/NeteaseTSBot?style=flat-square&color=5f67ee)](https://github.com/yichen11818/NeteaseTSBot/releases/latest) [![Docker Pulls](https://img.shields.io/docker/pulls/yumi118/neteasetsbot-backend?style=flat-square&logo=docker&logoColor=white&label=Docker%20Pulls&color=0ea5e9)](https://hub.docker.com/r/yumi118/neteasetsbot-backend) [![CI](https://img.shields.io/github/actions/workflow/status/yichen11818/NeteaseTSBot/checks.yml?branch=main&style=flat-square&label=CI)](https://github.com/yichen11818/NeteaseTSBot/actions/workflows/checks.yml) [![Platform](https://img.shields.io/badge/platform-amd64%20%7C%20arm64-informational?style=flat-square)](https://hub.docker.com/r/yumi118/neteasetsbot-aio) [![License](https://img.shields.io/badge/license-MIT-blue?style=flat-square)](LICENSE) [![中文 README](https://img.shields.io/badge/README-%E4%B8%AD%E6%96%87-dc2626?style=flat-square)](README.md)

<p>
  <a href="https://yichen11818.github.io/NeteaseTSBot/en/"><b>📖 Documentation</b></a> ·
  <a href="https://yichen11818.github.io/NeteaseTSBot/demo/?lang=en"><b>🎧 Live Demo</b></a> ·
  <a href="https://yichen11818.github.io/NeteaseTSBot/en/config/netease-api">🎵 NetEase API</a> ·
  <a href="CHANGELOG.md">Changelog</a> ·
  <a href="https://github.com/yichen11818/NeteaseTSBot/discussions">Discussions</a> ·
  <a href="https://github.com/yichen11818/NeteaseTSBot/issues/new/choose">Issues</a>
</p>

<br />

<img src="docs/screenshots/v1.2-live/player-amll.webp" alt="TSBot Fullscreen Player - Lyric Sweep (AMLL Liquid Glass)" />
<br />
<sub><b>Fullscreen Player · Lyric Sweep (AMLL Liquid Glass)</b> — Real-time word-by-word karaoke lyrics, romaji &amp; translations, fluid backdrop, and frosted controls</sub>

</div>

---

## Visual Showcase

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/player-vinyl-studio.webp" alt="Vinyl Turntable, Aurora Backdrop & Ambient Studio" /><br />
      <sub><b>Vinyl Turntable + Ambient Studio</b>: 5 switchable panoramic layouts, Aurora shader &amp; OKLab cover palette</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/player-cassette-fx.webp" alt="Hi-Fi Cassette Deck, Clear Sky & Real-Time Audio FX" /><br />
      <sub><b>Hi-Fi Cassette Deck + Audio FX</b>: 7 one-click FX presets, live channel EQ &amp; EBU R128 loudness leveling</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/ts-native-bot-profile.webp" alt="TSBot inside the native TeamSpeak desktop client" /><br />
      <sub><b>Native TeamSpeak 3 / 6 Client</b>: native Rust voice connection, dynamic cover avatar, voice ducking &amp; auto-pause</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/ts-native-channel-chat.webp" alt="In-channel TeamSpeak chat commands" /><br />
      <sub><b>TeamSpeak &amp; Discord Control</b>: customizable chat commands, Discord native /slash commands &amp; interactive Embed cards</sub>
    </td>
  </tr>
</table>

<details>
<summary>🖼️ View more live screenshots (Aggregated Search / Mixed Queue / 16 Themes / Setup Wizard / WebSpeak / Mobile)</summary>

<br />

<table>
  <tr>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-search-bilibili.webp" alt="Bilibili multi-P, collections, and favorites search" /><br />
      <sub><b>Bilibili · Multi-P &amp; Collections</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-queue.webp" alt="Cross-platform mixed playback queue" /><br />
      <sub><b>Cross-Source Mixed Queue</b></sub>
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
      <sub><b>Web Settings · 3-Step Setup Wizard</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/ts3-webspeak-live.webp" alt="WebSpeak embedded plugin" /><br />
      <sub><b>Embedded WebSpeak Plugin</b></sub>
    </td>
  </tr>
</table>

<div align="center">
  <br />
  <img src="docs/screenshots/v1.2/player-mobile.png" width="260" alt="TSBot Mobile Fullscreen Player" />
</div>

</details>

---

## Highlights

- **Native TeamSpeak 3/6 & Discord Voice** — Dedicated Rust voice engine connecting directly to **TS3/TS6** (no legacy C++ SDK) with voice ducking, EBU R128 loudness normalization, empty-channel auto-pause, dynamic cover avatars, and TS6 online levels; optional **Discord driver** with mandatory **DAVE E2EE**, native `/slash` commands, and live Embed player cards.
- **10+ Built-In Music Sources** — **QQ Music** (QR login with 24h auto-renew), **Kugou Direct** (KRC lyrics), **Bilibili** (multi-P / collections / AI subtitles), **YouTube (`yt-dlp` + SponsorBlock)**, **Spotify Link Bridge**, **Jellyfin**, **Direct Radio**, **Local Library**, and **Drag-and-Drop Temp Uploads** work out of the box.
- **Enhanced NetEase Cloud Music** — Auto-wired with the actively maintained [`MFC-Creations/NeteaseCloudMusicApi`](https://github.com/MFC-Creations/NeteaseCloudMusicApi), bringing **YRC word-by-word karaoke lyrics + romaji/translations**, **`/cloudsearch`**, **Official Charts / Daily Picks / Personal FM**, **Vivid Surround (`vivid`)**, **overseas `randomCNIP` anti-risk toggle**, and **auto-unblock for grey/30s VIP trials**.
- **Modern Web Console** — 7 UI locales, 16 themes, 5 fullscreen player layouts, aggregated multi-source search, WebSocket sync, 7 one-click FX presets, saved queues, 3-step Setup Wizard, 3s test tone, and sanitized diagnostic export.
- **Zero-Friction Deployment** — Auto-persisted encryption keys on first boot; supports one-line installer scripts, single-container All-in-One (`amd64`/`arm64`), Docker Compose, 1Panel / CasaOS / NAS store templates, and multi-server gateway setups.

---

<a id="start-with-prebuilt-docker-images"></a>

## Documentation & Deployment

> **All installation guides, one-line scripts, All-in-One container, NAS templates, NetEase API setup, source configuration, chat commands, multi-server gateway, external API, and troubleshooting live on the documentation site:**
>
> 👉 **[Open NeteaseTSBot Documentation →](https://yichen11818.github.io/NeteaseTSBot/en/)** · **[Try Interactive Live Demo →](https://yichen11818.github.io/NeteaseTSBot/demo/?lang=en)** · Offline reference: [HOWTOSTART.md](HOWTOSTART.md)

---

## Ecosystem

- **[yichen11818/webspeak-plugin-tsbot](https://github.com/yichen11818/webspeak-plugin-tsbot)** — Embedded WebSpeak API v2 `.wplugin` app auto-synced with upstream releases
- **[Dr1mH4X/TeamSpeakClaw](https://github.com/Dr1mH4X/TeamSpeakClaw)** — LLM-powered TeamSpeak AI agent supporting the full TSBot action suite
- **[EchoSixHIYA/WebSpeak-client-for-TeamSpeak](https://github.com/EchoSixHIYA/WebSpeak-client-for-TeamSpeak)** — Open-source browser-based TeamSpeak client

---

## Contributors & Acknowledgments

Contributions are welcome via [CONTRIBUTING.md](CONTRIBUTING.md)! Thanks to every contributor:
[@yichen11818](https://github.com/yichen11818) · [@BreadAira](https://github.com/BreadAira) ([#9](https://github.com/yichen11818/NeteaseTSBot/pull/9)) · [@Marius128](https://github.com/Marius128) ([#19](https://github.com/yichen11818/NeteaseTSBot/pull/19)) · [@nitonitori](https://github.com/nitonitori) ([#22](https://github.com/yichen11818/NeteaseTSBot/pull/22), [#23](https://github.com/yichen11818/NeteaseTSBot/pull/23), [#26](https://github.com/yichen11818/NeteaseTSBot/pull/26), [#27](https://github.com/yichen11818/NeteaseTSBot/pull/27), [#29](https://github.com/yichen11818/NeteaseTSBot/pull/29), [#31](https://github.com/yichen11818/NeteaseTSBot/pull/31), [#44](https://github.com/yichen11818/NeteaseTSBot/pull/44)) · [@ZhuMengMeng666](https://github.com/ZhuMengMeng666) ([#32](https://github.com/yichen11818/NeteaseTSBot/pull/32), [#33](https://github.com/yichen11818/NeteaseTSBot/pull/33), [#34](https://github.com/yichen11818/NeteaseTSBot/pull/34), [#35](https://github.com/yichen11818/NeteaseTSBot/pull/35), [#40](https://github.com/yichen11818/NeteaseTSBot/pull/40)) · [@JCXYOZH](https://github.com/JCXYOZH) ([#43](https://github.com/yichen11818/NeteaseTSBot/pull/43)) · [@yume2017cn](https://github.com/yume2017cn) · [@Yz017](https://github.com/Yz017) · [@Ideenaster](https://github.com/Ideenaster) · [@TICK077](https://github.com/TICK077) · [@screamingshark](https://github.com/screamingshark) · [@liufeng7375-spec](https://github.com/liufeng7375-spec).

Special thanks to these open-source projects and communities:
- **[ZHANGTIANYAO1/teamspeak-music-bot](https://github.com/ZHANGTIANYAO1/teamspeak-music-bot)** (MIT) — Reference for voice ducking, empty-channel auto-pause, saved queues & startup resume, Jellyfin integration, drag-and-drop uploads, QQ Music auto-renewal, app share link resolution, and Kugou direct adapter
- **[MFC-Creations/NeteaseCloudMusicApi](https://github.com/MFC-Creations/NeteaseCloudMusicApi)** (MIT) — Actively maintained NetEase Cloud Music Node API
- **[MakcRe/KuGouMusicApi](https://github.com/MakcRe/KuGouMusicApi)** (MIT) — Protocol reference for Kugou encryption and KRC lyric decoding
- **[Jellyfin](https://jellyfin.org/)** · **[Vocard](https://github.com/ChocoMeow/Vocard)** / **[muse](https://github.com/museofficial/muse)** / **[mirasaki-music-bot](https://github.com/Ariastarcos/mirasaki-music-bot)** · **[LINUX DO](https://linux.do/)**

<details>
<summary>📈 Star History</summary>

<br />

<a href="https://www.star-history.com/#yichen11818/NeteaseTSBot&Date">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=yichen11818/NeteaseTSBot&type=Date&theme=dark" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=yichen11818/NeteaseTSBot&type=Date" />
   <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=yichen11818/NeteaseTSBot&type=Date" />
 </picture>
</a>

</details>

Licensed under the [MIT License](LICENSE).

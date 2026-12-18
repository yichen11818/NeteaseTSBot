# 5-Minute Quick Start

Get NeteaseTSBot running, connected to your TeamSpeak (or Discord) voice channel, and playing music in under 5 minutes.

## Three Key Concepts

1. **Everything runtime-related lives in the Web Console** — Open `http://<server-ip>:8080` after startup to configure TeamSpeak/Discord credentials, music accounts, audio FX, and chat commands visually.
2. **Most sources work out of the box** — QQ Music, Kugou direct, Bilibili, YouTube (`yt-dlp`), Spotify link bridge, Jellyfin, direct radio streams, and local audio files need zero extra containers. Only **NetEase Cloud Music** needs an external Node API container (one-click bundled via `--profile netease`).
3. **Zero manual key ceremony** — Leaving `TSBOT_COOKIE_KEY` empty/placeholder automatically generates and persists a 256-bit Fernet key at `./data/.cookie_key` (`0600`).

## Choose Your Deployment Method (Edition Comparison)

Not sure whether to pick the **Windows Full vs. Portable ZIP**, **Docker All-in-One vs. Docker Compose**, or **Linux prebuilt bundle**? Start with the quick selector below, then check the side-by-side matrix.

### 3-Second Picker

- **Windows PC without Docker (double-click & go)** → Download the **[Windows Full Bundle (`windows-x64-full.zip`)](/en/guide/windows-portable)** (or the smaller **Portable Standard (`windows-x64-portable.zip`)** if you don't need a built-in NetEase API).
- **Linux VPS / NAS / Raspberry Pi — single container + WebUI dynamic multi-bot manager** → Use **[Docker All-in-One (AIO)](/en/guide/docker)** (`neteasetsbot-aio`, single `8080` port).
- **Linux Server — separated containers, per-service logs & auto-backup upgrades** → Run the **[One-Click Script / Docker Compose](/en/guide/install-script)** (`install.sh` default stack).
- **Bare-metal Linux / ARM without Docker** → Download the **[Linux Prebuilt Tarball (`amd64` / `arm64`)](/en/guide/windows-portable)**.
- **1Panel / CasaOS / fnOS / Synology / Unraid** → Use **[NAS App Store Templates](/en/guide/nas)**.
- **Custom development / contributing PRs** → Follow **[Build from Source](/en/guide/source)**.

### Side-by-Side Comparison

| Method / Edition | Platform & Prerequisites | Built-in NetEase API | Voice Platforms | WebUI Dynamic Multi-Bot | Footprint & Topology | Upgrade & Migration | Guide |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Windows Full Bundle**<br>`windows-x64-full.zip` | Windows 10/11 (x64)<br>**Zero dependencies** (no Docker / Python / Node / FFmpeg needed) | ✅ **Bundled**<br>Portable Node 22 auto-starts on `127.0.0.1:3000` & auto-wires | ✅ TS3 / TS6 & Discord (DAVE E2EE) | ✅ **Built-in**<br>Create/start/stop extra bots in WebUI | Single port `8080`, automatic port conflict avoidance, launch via `启动TSBot.bat` | WebUI **1-click backup (.zip)** or copy `data/` & `logs/` | [Windows Bundles](/en/guide/windows-portable) |
| **Windows Portable Standard**<br>`windows-x64-portable.zip` | Windows 10/11 (x64)<br>**Zero dependencies** (no Docker / Python / FFmpeg needed) | ❌ **Not bundled**<br>Smaller archive & lower RAM (QQ / Kugou / Bilibili / YouTube work out of the box; connect remote NCM API anytime) | ✅ TS3 / TS6 & Discord (DAVE E2EE) | ✅ **Built-in**<br>Create/start/stop extra bots in WebUI | Single port `8080`, automatic port conflict avoidance, launch via `启动TSBot.bat` | Same (WebUI backup ZIP or preserve `data/` & `logs/`) | [Windows Bundles](/en/guide/windows-portable) |
| **Docker All-in-One (AIO)**<br>`neteasetsbot-aio` | Linux / macOS / Windows / NAS (`amd64` & `arm64`)<br>Docker only (no Compose required) | ⚙️ **Toggleable**<br>Set `-e TSBOT_ENABLE_NCM_API=true` to run inside the same container | ✅ TS3 / TS6 & Discord (DAVE E2EE)<br>Both engines in one image | ✅ **Built-in**<br>Dynamic multi-bot manager included | **Single container**, exposes only port `8080` | Pull latest image & recreate container (data lives in mounted volumes) | [Docker AIO](/en/guide/docker) |
| **Docker Compose Split**<br>`install.sh` / `prebuilt.yml` | Linux / macOS / Windows (`amd64` & `arm64`)<br>Docker + Compose v2 | ⚙️ **Via Profile**<br>Add `--profile netease` to start an isolated internal `ncm-api` container | ✅ TS3 / TS6 & Discord (DAVE E2EE)<br>Add `docker-compose.discord.yml` | 🧩 Orchestrated<br>See [Multi-Server Guide](/en/guide/multi-server) | Separate `web`, `backend`, `voice`, `ncm-api` containers — clean isolation & logs | Run `./update.sh` (auto-backs up DB) or `docker compose pull` | [Install Script](/en/guide/install-script) · [Docker](/en/guide/docker) |
| **Linux Prebuilt Tarball**<br>`linux-amd64 / arm64.tar.gz` | Bare-metal Linux / Raspberry Pi / ARM VPS<br>System Python 3.11+ & FFmpeg (no Docker / Rust / Node) | ❌ **Not bundled**<br>Point to remote NCM API or run `deploy/ncm-api` | ✅ TS3 / TS6 native binary<br>(Install `discord_voice/requirements.txt` in `.venv` for Discord) | ✅ **Built-in**<br>Local multi-bot manager included | Zero container overhead; prebuilt `voice-service` + `web/dist`, single-port `./start.sh` | WebUI backup ZIP or keep `data/` when extracting update | [Downloads](/en/guide/windows-portable) |
| **NAS App Templates**<br>`deploy-bundle.zip` / `appstore/` | 1Panel / CasaOS / fnOS / Synology / Unraid<br>Built-in NAS Docker | ⚙️ **Template toggle** | ✅ TS3 / TS6 / Discord depending on template | Included on AIO-based templates | Zero `git clone`; form-based deployment in NAS panel | Update image tag directly inside NAS panel | [NAS Guide](/en/guide/nas) |
| **From Source**<br>`git clone` | Linux / macOS / Windows<br>Python 3.11+, Node 20+, Rust, FFmpeg | ⚙️ Launch separately<br>See [NetEase API Guide](/en/config/netease-api) | ✅ Full TS3 / TS6 & Discord support | ✅ Supported (single-host or `multi_server.py`) | Local Rust & frontend compilation; ideal for debugging & PRs | `git pull` & rebuild | [Source Guide](/en/guide/source) |

::: tip The Two Most Common Comparisons
1. **Windows `full.zip` vs. `portable.zip`**: Both are zero-dependency bundles with TS3/TS6, Discord (DAVE E2EE), and WebUI multi-bot management. The **only difference** is that `full.zip` additionally bundles portable Node.js 22 and the local NetEase Cloud Music API so NetEase works immediately on double-click. Pick `portable.zip` if you want a smaller footprint and don't need a local NetEase API.
2. **Docker All-in-One (AIO) vs. Docker Compose Split**: **AIO** packs Web, Backend, both Voice engines, and optional NetEase API into one container (`docker run` ready) and includes the **WebUI dynamic multi-bot manager**. **Compose Split** separates each component into its own container for independent resource limits, cleaner per-service logs, and traditional Compose workflows.
:::

## 3 Steps to First Playback

### Step 1: Launch Containers

```bash
# Linux / macOS
curl -fsSL https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.sh | bash
```

```powershell
# Windows PowerShell (with Docker Desktop running)
irm https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.ps1 | iex
```

### Step 2: Sign In & Change Initial Password

1. Visit `http://<server-ip>:8080`.
2. Sign in as `admin` using the password printed by the installer (or read `./logs/initial-admin-password.txt`).
3. Set your own admin password; the one-time password file is removed automatically.

### Step 3: Connect Voice & Play

- **TeamSpeak**: Go to **System Settings → TeamSpeak Connection**, enter host, UDP port (`9987`), nickname, optional server/channel password, and click **Apply & Check**.
- **Discord**: Go to **System Settings → Discord Voice**, paste your Bot Token (with **Message Content Intent** enabled), and click **Apply & Check**.

Once the voice indicator turns green, open **Search** and play any track, or type `!play <song>` in channel chat!

## Next Steps

- [Windows Portable One-Click Bundles & Downloads](/en/guide/windows-portable)
- [One-Click Install Script](/en/guide/install-script)
- [NetEase API Repositories & One-Click Launch](/en/config/netease-api)
- [Music Sources & Quality](/en/config/sources)
- [FAQ & Troubleshooting](/en/faq/)

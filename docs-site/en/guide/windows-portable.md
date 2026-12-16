# Windows Portable One-Click Bundles & Release Downloads

Do not want to install Docker Desktop, Python, Node.js, Rust, or FFmpeg? Download a **Windows x64 Portable Zip** from GitHub Releases, extract it, and double-click **`启动TSBot.bat`** to launch immediately.

## GitHub Releases Package Matrix

Visit **[GitHub Releases (Latest)](https://github.com/yichen11818/NeteaseTSBot/releases/latest)** and pick the package that fits your environment:

| Package | Target Platform | What Is Inside |
| --- | --- | --- |
| `tsbot-v*-windows-x64-full.zip` | **Windows 10/11 x64 · Full (Recommended)** | Zero dependencies: bundles `voice-service.exe`, `ffmpeg.exe`, embedded Python 3.11, **portable Node.js 22 + NetEase API (`@mf-creations/neteasecloudmusicapi`)**, and built Web UI on single port `8080` |
| `tsbot-v*-windows-x64-portable.zip` | **Windows 10/11 x64 · Standard (Lite)** | Smaller zero-dependency bundle without embedded Node.js / NetEase API; QQ, Kugou, Bilibili, YouTube (`yt-dlp`), Spotify bridge, Jellyfin, radio &amp; local audio work out of the box |
| `tsbot-v*-linux-amd64.tar.gz` | **Linux x86_64** | Prebuilt `bin/voice-service`, built `web/dist`, and single-port `./start.sh` (no Nginx / Node / Rust required) |
| `tsbot-v*-linux-arm64.tar.gz` | **Linux ARM64** | For Raspberry Pi, Oracle ARM, fnOS, Synology, and other `aarch64` hosts |
| `tsbot-v*-deploy-bundle.zip` | **Docker / NAS Config Bundle** | Lightweight bundle (no `git clone` needed) with Compose files, installer scripts, NAS app store templates &amp; `deploy/ncm-api` |
| `SHA256SUMS.txt` | **Checksums** | SHA-256 digests for every release archive |

## 3 Steps to Run on Windows

1. **Extract the archive** to a clean folder (e.g. `D:\TSBot\`).
2. **Double-click `启动TSBot.bat`** — it launches `voice-service.exe`, the standalone single-port Web+API backend on `http://127.0.0.1:8080` (and built-in NetEase API on `127.0.0.1:3000` in the Full edition), prints the one-time `admin` password, and opens your browser automatically.
3. **Complete the 3-step Setup Wizard** in the Web console to connect your TeamSpeak (or Discord) server and click **Play 3s Test Tone**.

## Stopping, Auto Port Avoidance &amp; Cross-Device Migration

- **Automatic Port Conflict Avoidance**: If port `8080`, `8009`, `50051`, or built-in NetEase API port `3000` is already occupied on your machine, the portable launcher automatically advances to the next free port and opens the actual URL in your browser.
- Close the launcher window or double-click **`停止TSBot.bat`** to shut down all child processes cleanly.
- **One-Click Backup &amp; Migration (Recommended)**: Open **Settings → Backup, Migration &amp; Updates** in the Web console to export a verified `.zip` backup (including single or multi-bot data, `.cookie_key`, cookies, and TS identity) and restore it directly on a newer version, NAS, or Docker host—or copy `data/`, `logs/`, `music/`, and `tsbot.env` manually.

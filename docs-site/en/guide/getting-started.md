# 5-Minute Quick Start

Get NeteaseTSBot running, connected to your TeamSpeak (or Discord) voice channel, and playing music in under 5 minutes.

## Three Key Concepts

1. **Everything runtime-related lives in the Web Console** — Open `http://<server-ip>:8080` after startup to configure TeamSpeak/Discord credentials, music accounts, audio FX, and chat commands visually.
2. **Most sources work out of the box** — QQ Music, Kugou direct, Bilibili, YouTube (`yt-dlp`), Spotify link bridge, Jellyfin, direct radio streams, and local audio files need zero extra containers. Only **NetEase Cloud Music** needs an external Node API container (one-click bundled via `--profile netease`).
3. **Zero manual key ceremony** — Leaving `TSBOT_COOKIE_KEY` empty/placeholder automatically generates and persists a 256-bit Fernet key at `./data/.cookie_key` (`0600`).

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

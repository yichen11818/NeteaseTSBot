# First Login & Basic Setup

## 1. Initial Admin Password

On first boot, the backend generates a random one-time password for `admin` and writes it to `./logs/initial-admin-password.txt` (and backend logs). You must change it on first login; the file is deleted automatically afterward.

Lost password recovery:

```bash
docker compose -f docker-compose.prebuilt.yml exec backend python -m backend.admin_cli reset-password
```

## 2. Automatic `TSBOT_COOKIE_KEY` Persistence

Sensitive settings (platform cookies, TeamSpeak/Discord secrets, API tokens) are encrypted at rest with Fernet. If `TSBOT_COOKIE_KEY` is omitted or left as a placeholder on a fresh install, the backend auto-generates a 256-bit hex key and persists it to `./data/.cookie_key` (`0600`). Always preserve your existing key when upgrading.

## 3. TeamSpeak 3 / 6 Connection

Open **System Settings → TeamSpeak Connection** in the Web console:
- Enter server host, UDP voice port (`9987`), bot nickname, optional server/channel password, and channel ID or path.
- Click **Apply & Check** (remember: *Save* only stores to DB; *Apply & Check* restarts `voice-service` and runs diagnostics).

## 4. Discord Voice Driver

When running with `-f docker-compose.discord.yml`, open **System Settings → Discord Voice**, paste your Bot Token (with **Message Content Intent** enabled in Discord Developer Portal), and click **Apply & Check**.

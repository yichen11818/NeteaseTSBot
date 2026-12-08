# Unraid Deployment (Compose Manager)

TSBot runs as a 3-container stack (`web`, `backend`, `voice-service`). The cleanest way to run it on Unraid is via the **Docker Compose Manager** plugin from Community Applications:

1. Install **Docker Compose Manager** in Unraid **Apps**.
2. Create a new stack named `tsbot`.
3. Paste `docker-compose.yml` from [docker-compose.unraid.yml](docker-compose.unraid.yml).
4. Replace `TSBOT_COOKIE_KEY` with a random key (`openssl rand -hex 32`).
5. Click **Compose Up**, open `http://<UNRAID-IP>:8080`, and read `/mnt/user/appdata/tsbot/logs/initial-admin-password.txt` for the one-time admin password.

To use **Discord** instead of TeamSpeak 3/6, swap `voice-service` image to `yumi118/neteasetsbot-discord-voice:latest` and configure your Discord Bot Token in **Settings → Discord Voice Driver**.

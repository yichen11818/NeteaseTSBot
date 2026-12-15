# Multi-Server & Multi-Bot Management

NeteaseTSBot supports two ways to run multiple isolated TeamSpeak 3/6 and Discord bots behind a single Web gateway (`/s/<id>/search`):

## Option 1: Built-in WebUI Dynamic Bot Manager (Recommended · Zero Compose Edits)

Both the **All-in-One Docker image (`yumi118/neteasetsbot-aio`)** and the **Windows / Linux Portable bundles** include a built-in **Bot Manager** control plane (no `docker.sock` required):

1. Launch a single AIO container (or double-click `启动TSBot.bat` on Windows) and sign in as the primary `admin`.
2. Open **System Settings → Multi-Bot Instances** and click **Add Bot Instance**.
3. Pick **TeamSpeak 3 / 6** or **Discord (DAVE E2EE)** (you can mix both in one container), optionally pre-fill connection settings, and keep **Reuse primary admin password** enabled.
4. Start, stop, restart, rename, toggle auto-start, switch via the top bar, or delete instances directly in the browser. Each bot is stored cleanly under `./data/bots/<id>/{data,logs,tmp}` with its own SQLite database, encryption key, TS identity, and isolated session cookie (`tsbot_admin_session_<id>`), while automatically sharing the built-in NetEase API if enabled.

---

## Option 2: Multi-Container Docker Compose Generator

Host multiple TeamSpeak servers behind one Web gateway while keeping queues, identities, databases, encryption keys, and session cookies strictly isolated per container.

## Quick Setup

```bash
cp servers.example.json servers.json
# Edit servers.json with stable lowercase ids and display names
python scripts/multi_server.py --init-env
docker compose -f docker-compose.multi.json config --quiet
docker compose -f docker-compose.multi.json up -d --build
```

Each server gets its own `instances/<id>/tsbot.env`, `instances/<id>/data/`, `instances/<id>/logs/`, and isolated `backend-<id>` / `voice-<id>` containers.

Visit `http://<host>:8080` to switch servers from the top bar, or navigate directly to `/s/<id>/search`. Initial admin passwords are located at `instances/<id>/logs/initial-admin-password.txt`.

See [HOWTOSTART.md](https://github.com/yichen11818/NeteaseTSBot/blob/main/HOWTOSTART.md) for single-server migration instructions and operational verification notes.

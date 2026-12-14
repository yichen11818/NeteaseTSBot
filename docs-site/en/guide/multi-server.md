# Multi-Server Deployment

Host multiple TeamSpeak servers behind one Web gateway while keeping queues, identities, databases, encryption keys, and session cookies strictly isolated per server.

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

# FAQ & Troubleshooting

### 1. Lost or Forgot Admin Password
Reset from the deployment directory:
```bash
docker compose -f docker-compose.prebuilt.yml exec backend python -m backend.admin_cli reset-password
```

### 2. Decryption Failure After Upgrade
Always keep your original `tsbot.env` (`TSBOT_COOKIE_KEY`) and `./data/.cookie_key` when upgrading. Use `./update.sh` to automatically back up `data/tsbot.db` and preserve credentials.

### 3. Bot Cannot Connect to TeamSpeak
1. Verify host and **UDP voice port** (`9987`, not ServerQuery `10011`).
2. Click **Apply & Check** (saving alone does not restart `voice-service`).
3. Inspect logs: `docker compose -f docker-compose.prebuilt.yml logs --tail=100 voice-service`.

### 4. Discord Bot Online but Ignores `!play`
Enable **Message Content Intent** in the Discord Developer Portal and ensure containers were launched with `-f docker-compose.discord.yml`.

### 5. NetEase API Unreachable or `-462` Risk Control
- Never use `http://127.0.0.1:3000/` inside Docker to reach another container; use `http://ncm-api:3000/` (auto-wired with `--profile netease`) or `http://host.docker.internal:3000/`.
- Clear proxy env vars on `ncm-api` (handled automatically in our Compose templates) and host `ncm-api` on a non-datacenter / Mainland China IP if overseas VPS hits `-462`. See [NetEase API Guide](/en/config/netease-api).

### 6. YouTube 429 / Sign-in Verification
Upload/paste Netscape `cookies.txt` or configure a proxy under **System Settings → Universal Sources**.

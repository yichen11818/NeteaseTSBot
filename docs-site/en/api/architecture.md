# System Architecture

```mermaid
flowchart LR
  User["Browser / WebSpeak / External Client"] -->|HTTP & WS :8080| Web["web (Nginx + Vue 3 SPA)"]
  Web -->|Proxy /api/*| Backend["backend (FastAPI :8009)"]
  Agent["AI Agents (TeamSpeakClaw)"] -->|REST /external/* + Bearer Token| Backend

  subgraph Internal["Isolated Docker Network (gRPC & ncm-api not exposed)"]
    Backend <-->|gRPC :50051| Voice["voice-service (Rust TS3/TS6) or discord-voice (DAVE E2EE)"]
    Backend -->|HTTP :3000 Auto-wired| NCM["ncm-api (Optional --profile netease)"]
    Backend <--> DB[("SQLite ./data/tsbot.db + .cookie_key")]
    Backend -.->|Shared voice-service.json| Voice
  end

  Backend -->|Built-in Direct| Sources["QQ Music / Kugou / Bilibili / yt-dlp / Jellyfin / Local"]
  Voice <-->|UDP Voice & Chat| Platform["TeamSpeak 3/6 or Discord"]
```

- `web`: Vue 3 + TypeScript + Vite SPA served by Nginx (`8080`).
- `backend`: Python FastAPI service (`8009`) handling search, queue, auth, encrypted secrets, chat commands, WebSockets, and `/external/*` API.
- `voice-service` / `discord-voice`: Swappable gRPC voice engines implementing `proto/voice.proto` over internal port `50051`.
- `ncm-api`: Optional NetEase Cloud Music API container (`moefurina/neteasecloudmusicapi:latest`) on internal port `3000`.

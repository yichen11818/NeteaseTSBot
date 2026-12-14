# 系统架构与数据流

NeteaseTSBot 采用清晰的三层微服务解耦架构：Web 控制台、Python 业务后端与可热替换的 gRPC 语音引擎（TeamSpeak Rust 引擎或 Discord Python DAVE 引擎）。

## 整体拓扑图

```mermaid
flowchart LR
  User["用户浏览器 / WebSpeak / 外部调用方"] -->|HTTP / WebSocket :8080| Web["web (Nginx + Vue 3 SPA)"]
  Web -->|反向代理 /api/*| Backend["backend (FastAPI :8009)"]
  Agent["AI Agent (TeamSpeakClaw 等)"] -->|REST /external/* + Bearer Token| Backend

  subgraph Internal["Docker 内部隔离网络（不暴露 gRPC 与 ncm-api）"]
    Backend <-->|gRPC :50051| Voice["voice-service (Rust TS3/TS6) 或 discord-voice (DAVE E2EE)"]
    Backend -->|HTTP :3000 自动对接| NCM["ncm-api (可选 --profile netease)"]
    Backend <--> DB[("SQLite ./data/tsbot.db + .cookie_key")]
    Backend -.->|共享 voice-service.json| Voice
  end

  Backend -->|内建直连| Sources["QQ 音乐 / 酷狗 / B 站 / yt-dlp / Jellyfin / 本地库"]
  Voice <-->|UDP 语音 & 频道聊天| TS["TeamSpeak 3/6 或 Discord 服务器"]
```

## 核心组件职责

| 服务 | 技术栈 | 默认端口 | 职责 |
| --- | --- | --- | --- |
| `web` | Vue 3 + TypeScript + Vite + Nginx | `8080` | 托管前端 SPA（支持 7 国语言、AMLL/黑胶/磁带播放器、WebSocket 实时状态），将 `/api/*` 代理至后端 |
| `backend` | Python 3.11 + FastAPI + SQLAlchemy | `8009` | 音源检索与解析、播放队列、歌词、管理员认证与加密存储、聊天指令分发、外部 REST API、WebSocket 推送 |
| `voice-service` | Rust + Tokio + Tonic gRPC + FFmpeg + Opus | 内网 `50051` | 连接 TeamSpeak 3/6、FFmpeg 解码与实时音效/响度均衡/人声闪避、Opus 语音推流、频道消息上报、头像与简介同步 |
| `discord-voice` | Python + `discord.py >= 2.7` + `davey` + gRPC | 内网 `50051` | 实现与 `voice-service` 完全一致的 `proto/voice.proto` 契约，支持 Discord 强制 DAVE 端到端语音加密、斜杠指令与 Embed 卡片 |
| `ncm-api`（可选） | Node.js (`moefurina/neteasecloudmusicapi:latest`) | 内网 `3000` | 仅在使用网易云音乐时按需启用，提供网易云搜索/歌单/播放链接接口 |

## 安全边界设计

1. **gRPC 内网隔离**：`voice-service:50051` 无应用层鉴权，所有默认部署模板均不发布该端口到宿主机。
2. **Cookie 与密钥加密存储**：数据库内敏感项经 `TSBOT_COOKIE_KEY`（未填时自动生成并持久化的 256-bit 密钥 `./data/.cookie_key`）使用 Fernet 加密存储。
3. **管理员会话与 CSRF 防护**：Web 管理操作使用 HttpOnly 会话 Cookie 叠加 CSRF Token 校验；外部集成使用独立的 `/external/*` Token 隔离。

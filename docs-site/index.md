---
layout: home

hero:
  name: NeteaseTSBot
  text: 开源自托管 TeamSpeak & Discord 多音源音乐机器人
  tagline: 一行命令开箱即用 · Web 控制台全可视化配置 · 网易云 / QQ 音乐 / B 站 / 酷狗 / YouTube / Spotify / Jellyfin 全聚合
  image:
    src: /logo.svg
    alt: NeteaseTSBot Logo
  actions:
    - theme: brand
      text: 5 分钟快速开始
      link: /guide/getting-started
    - theme: alt
      text: 网易云 API 一键启动
      link: /config/netease-api
    - theme: alt
      text: 在线体验 Demo
      link: https://yichen11818.github.io/NeteaseTSBot/demo/
    - theme: alt
      text: GitHub 仓库
      link: https://github.com/yichen11818/NeteaseTSBot

features:
  - icon: 🚀
    title: 极简一键部署
    details: 提供 Linux/macOS/Windows 一键安装脚本、Docker Compose、1Panel/CasaOS/NAS 模板；自动生成持久化加密密钥与自动对接内置网易云 API。
    link: /guide/install-script
    linkText: 查看一键部署
  - icon: 🎵
    title: 10+ 音源一站聚合
    details: QQ 音乐（扫码托管续期）、酷狗直连、B 站、YouTube (yt-dlp + SponsorBlock)、Spotify 桥接、Jellyfin、直链电台、本地音频库开箱即用，网易云一键联动。
    link: /config/sources
    linkText: 查看音源矩阵
  - icon: 🎧
    title: TeamSpeak 3/6 & Discord 双栖
    details: 原生 Rust 语音引擎完整支持 TS3/TS6（含动态封面头像、人声闪避、无人自动暂停）；可选 Discord 驱动支持强制 DAVE E2EE、斜杠指令与 Embed 播控卡片。
    link: /config/audio-and-voice
    linkText: 了解语音特性
  - icon: 🖥️
    title: 现代 Web 控制台与播控体验
    details: 支持 AMLL / 黑胶 / 磁带多风格播放器、WebSocket 实时同步、7 种界面语言、聚合搜索、网页拖拽临时播歌、队列持久化与一键音效预设。
    link: https://yichen11818.github.io/NeteaseTSBot/demo/
    linkText: 打开交互式 Demo
  - icon: 💬
    title: 可视化聊天指令与外部 API
    details: 所有聊天指令前缀、别名与开关均可在 Web 端可视化配置；内置完备 REST API，无缝联动 WebSpeak 插件与 TeamSpeakClaw AI Agent。
    link: /api/ecosystem
    linkText: 探索生态集成
  - icon: 🌐
    title: 多服务器与企业级运维
    details: 一套 Web 入口统一管理多台 TeamSpeak 服务器，Cookie/队列/身份完全隔离；支持安全一键升级脚本与自动数据库备份。
    link: /guide/multi-server
    linkText: 多服务器指南
---

## 一行命令启动（Linux / macOS / Windows）

::: code-group

```bash [Linux / macOS 一键脚本]
curl -fsSL https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.sh | bash
```

```powershell [Windows PowerShell 一键脚本]
irm https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.ps1 | iex
```

```bash [Docker 单容器 All-in-One（内置可选网易云 API）]
docker run -d --name tsbot --restart unless-stopped \
  -p 8080:8080 \
  -v ./data:/app/data \
  -v ./logs:/app/logs \
  -v ./music:/app/music:ro \
  -e TSBOT_ENABLE_NCM_API=true \
  yumi118/neteasetsbot-aio:latest
```

```bash [Docker Compose 手动（含网易云 API）]
git clone https://github.com/yichen11818/NeteaseTSBot.git
cd NeteaseTSBot
cp tsbot.env.example tsbot.env
docker compose -f docker-compose.prebuilt.yml --profile netease up -d
```

:::

::: tip 零门槛提示
1. **无需手动生成密钥**：若未填写 `TSBOT_COOKIE_KEY`，后端首次启动会自动生成 256-bit 随机密钥并持久化到 `data/.cookie_key`。
2. **网易云 API 自动对接**：使用一键脚本勾选网易云 API，或加上 `--profile netease` 启动时，后端会自动探测并连接到 `http://ncm-api:3000/`。
3. **全程 Web 配置**：打开 `http://<服务器IP>:8080`，用 `logs/initial-admin-password.txt` 里的初始密码登录 `admin`，所有 TeamSpeak / Discord / 音源 / 指令参数均可直接在网页修改。
:::

## 实机界面预览

<div class="tsbot-showcase-grid">
  <div class="tsbot-showcase-card">
    <img src="/screenshots/player-amll.webp" alt="AMLL 歌词播放器" loading="lazy" />
    <p>沉浸式 AMLL 流体背景歌词播放器（支持黑胶 / 磁带多样式）</p>
  </div>
  <div class="tsbot-showcase-card">
    <img src="/screenshots/console-queue.webp" alt="队列与聚合控制" loading="lazy" />
    <p>队列拖拽排序、保存/恢复清单、去重与音质偏好</p>
  </div>
  <div class="tsbot-showcase-card">
    <img src="/screenshots/console-settings-ts.webp" alt="Web 可视化系统配置" loading="lazy" />
    <p>TeamSpeak / Discord / 音源 / 聊天指令全图形化配置</p>
  </div>
  <div class="tsbot-showcase-card">
    <img src="/screenshots/ts-native-channel-chat.webp" alt="TeamSpeak 频道实景" loading="lazy" />
    <p>TeamSpeak 原生频道点歌与自动简介/封面头像同步</p>
  </div>
</div>

<div align="center">

<img src="web/public/favicon.svg" width="68" height="68" alt="TSBot Logo" />

<h1>TSBot (NeteaseTSBot)</h1>

<p><strong>开源自托管 TeamSpeak 3 / 6 &amp; Discord 多音源音乐机器人</strong></p>

<p>
通过聊天指令或 7 语种现代 Web 控制台点播 <b>网易云音乐、QQ 音乐、酷狗直连、Jellyfin 私有曲库、Bilibili、YouTube (yt-dlp)、Spotify 桥接、直链电台、本地音频与拖拽临时上传</b>，<br />
内置人声闪避、自动响度均衡、频道无人暂停、队列清单与重启续播、逐字双语歌词、5 套全景播放页、16 套主题、实时音效与多架构 Docker / NAS 模板。
</p>

<p>
  <a href="https://github.com/yichen11818/NeteaseTSBot/releases/latest">
    <img src="https://img.shields.io/github/v/release/yichen11818/NeteaseTSBot?style=flat-square&color=2563eb" alt="Release" />
  </a>
  <a href="https://github.com/yichen11818/NeteaseTSBot/actions/workflows/checks.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/yichen11818/NeteaseTSBot/checks.yml?branch=main&style=flat-square&label=CI" alt="CI" />
  </a>
  <a href="https://hub.docker.com/r/yumi118/neteasetsbot-backend">
    <img src="https://img.shields.io/docker/pulls/yumi118/neteasetsbot-backend?style=flat-square&logo=docker&logoColor=white&label=Docker%20Pulls&color=0ea5e9" alt="Docker Pulls" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/license-MIT-blue?style=flat-square" alt="License" />
  </a>
  <img src="https://img.shields.io/badge/platform-Linux%20amd64%20%7C%20arm64-informational?style=flat-square" alt="Platform" />
  <a href="https://github.com/yichen11818/NeteaseTSBot/stargazers">
    <img src="https://img.shields.io/github/stars/yichen11818/NeteaseTSBot?style=flat-square&color=f59e0b" alt="Stars" />
  </a>
  <a href="https://github.com/yichen11818/NeteaseTSBot/discussions">
    <img src="https://img.shields.io/badge/community-Discussions-8b5cf6?style=flat-square" alt="Discussions" />
  </a>
  <a href="CONTRIBUTING.md">
    <img src="https://img.shields.io/badge/PRs-welcome-brightgreen?style=flat-square" alt="PRs Welcome" />
  </a>
  <a href="README.en.md">
    <img src="https://img.shields.io/badge/README-English-2563eb?style=flat-square" alt="English README" />
  </a>
</p>

<p>
  <a href="https://yichen11818.github.io/NeteaseTSBot/">📖 在线文档站</a> ·
  <a href="https://yichen11818.github.io/NeteaseTSBot/demo/">🎧 在线体验 Demo</a> ·
  <a href="https://yichen11818.github.io/NeteaseTSBot/config/netease-api">网易云 API 一键启动</a> ·
  <a href="#界面预览">界面预览</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#文档与资源导航">文档导航</a> ·
  <a href="CHANGELOG.md">更新日志</a> ·
  <a href="https://github.com/yichen11818/NeteaseTSBot/issues/new/choose">反馈问题</a>
</p>

<p>
  <b><a href="https://yichen11818.github.io/NeteaseTSBot/">📖 进入完整文档站（部署 / 网易云 API / 配置 / 排错）→</a></b><br />
  <sub><a href="https://yichen11818.github.io/NeteaseTSBot/demo/">免安装体验交互式 Demo</a> · <a href="docs/releases/v1.4.1.md">v1.4.1 发布说明</a></sub>
</p>

</div>

---

## 界面预览

> 真实部署环境（TeamSpeak Server + `voice-service` + `backend` + `web` + 原生 TeamSpeak 客户端）实机运行截图。全景播放页 5 套布局均为独立可切换主题。

<div align="center">
  <img src="docs/screenshots/v1.2-live/player-amll.webp" alt="TSBot 全景播放页 - 逐字流体 AMLL Liquid Glass" />
  <br />
  <sub><b>全景播放页 · 逐字流体（AMLL Liquid Glass）</b> — 动态流光背景、毛玻璃播控栏与景深同步歌词</sub>
</div>

<br />

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/player-vinyl-studio.webp" alt="黑胶唱机、极光背景与氛围工坊调参面板" /><br />
      <sub><b>黑胶唱机 + 「氛围工坊」</b>：旋转黑胶、极光着色器与 OKLab 封面取色</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/player-cassette-fx.webp" alt="Hi-Fi 磁带机、晴空背景与毛玻璃输出音效浮层" /><br />
      <sub><b>Hi-Fi 磁带机 + 「输出音效」</b>：双带盘卷带、14 段电平表与实时频道调音</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/ts-native-bot-profile.webp" alt="原生 TeamSpeak 客户端中的 TSBot 音乐机器人" /><br />
      <sub><b>原生 TeamSpeak 客户端实景</b>：独立频道身份、网页上传头像与动态简介</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/ts-native-channel-chat.webp" alt="原生 TeamSpeak 频道聊天直接发送点歌指令" /><br />
      <sub><b>频道聊天直接点歌</b>：支持 Web 可视化自定义前缀、别名与群公告速查表</sub>
    </td>
  </tr>
</table>

<details>
<summary>🖼️ 查看更多实机截图（多源搜索 / 队列 / 主题商店 / Web 设置 / WebSpeak / 移动端）</summary>

<br />

<table>
  <tr>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-search-bilibili.webp" alt="B 站多 P、合集与收藏夹聚合搜索" /><br />
      <sub><b>B 站搜索 · 分P / 合集 / 收藏夹</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-queue.webp" alt="跨平台混合播放队列" /><br />
      <sub><b>跨平台混合队列 · 实时播控栏</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-themes-sunset.webp" alt="16 套高对比度主题商店" /><br />
      <sub><b>16 套 WCAG 高对比度主题</b></sub>
    </td>
  </tr>
  <tr>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-search-multi.webp" alt="全平台聚合搜索" /><br />
      <sub><b>全平台聚合搜索</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-settings-ts.webp" alt="Web 可视化系统配置" /><br />
      <sub><b>全 Web 配置 · 3 步新手向导与 3 秒试音</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/ts3-webspeak-live.webp" alt="WebSpeak 浏览器端实景" /><br />
      <sub><b>WebSpeak 客户端内嵌插件实景</b></sub>
    </td>
  </tr>
</table>

<div align="center">
  <br />
  <img src="docs/screenshots/v1.2/player-mobile.png" width="260" alt="TSBot 移动端全景播放页" />
</div>

</details>

---

## 核心特性

| 维度 | 亮点 |
| --- | --- |
| **双平台语音驱动** | 原生 Rust 引擎直连 **TeamSpeak 3 / 6**（免老旧 C++ SDK），支持动态封面头像、人声闪避、频道无人自动暂停；可选 **Discord 驱动** 支持强制 **DAVE E2EE**、原生 `/slash` 斜杠指令与交互式 Embed 播控卡片 |
| **10+ 音源一站聚合** | **QQ 音乐**（扫码 24h 托管续期）、**酷狗直连**（KRC 歌词）、**B 站**（多 P / 合集 / 收藏夹 / AI 字幕）、**YouTube (`yt-dlp` + SponsorBlock)**、**Spotify 链接桥接**、**Jellyfin**、**直链电台**、**本地曲库**、**拖拽临时上传**开箱即用；**网易云音乐**一键联动自动对接 |
| **现代 Web 控制台** | 7 语种界面、16 套主题、5 套全景播放页、全平台聚合搜索、WebSocket 实时同步、7 档一键音效预设 + EBU R128 响度均衡、3 步新手向导 + 3 秒测试音 + 一键导出脱敏诊断报告 |
| **灵活部署与多服管理** | 支持一行脚本、单容器 All-in-One、多容器 Compose、1Panel/CasaOS/群晖/飞牛/Unraid、源码开发及单入口多服务器隔离部署 |
| **开放 API 与生态** | 稳定 `/external/*` REST API 与 OpenAPI 文档，内置联动 [WebSpeak 插件](https://github.com/yichen11818/webspeak-plugin-tsbot) 与 [TeamSpeakClaw AI Agent](https://github.com/Dr1mH4X/TeamSpeakClaw) |

<a id="先把机器人跑起来"></a>

## 快速开始

> 完整图文教程、NAS 商店模板、源码编译、多服务器管理、网易云 API 避坑与故障排查已全部收纳到 **[NeteaseTSBot 在线文档站](https://yichen11818.github.io/NeteaseTSBot/)**。  
> 首次启动无需手填加密密钥（自动生成并持久化到 `./data/.cookie_key`），打开 `http://<服务器IP>:8080` 按网页 3 步新手向导即可开播。

### 方式一：一行命令交互式部署（推荐，Linux / macOS / Windows）

```bash
# Linux / macOS（自动检测 Docker、可选 TS/Discord、自动对接网易云 API、支持镜像加速与 ./update.sh 安全升级）
curl -fsSL https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.sh | bash
```

```powershell
# Windows PowerShell（需已启动 Docker Desktop）
irm https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.ps1 | iex
```

### 方式二：All-in-One 单容器一条命令启动（免 Compose）

```bash
# 双架构 linux/amd64 + linux/arm64；仅暴露 8080 端口，TSBOT_ENABLE_NCM_API=true 一键开启内置网易云 API
docker run -d --name tsbot --restart unless-stopped \
  -p 8080:8080 \
  -v ./data:/app/data -v ./logs:/app/logs -v ./music:/app/music:ro \
  -e TSBOT_ENABLE_NCM_API=true \
  yumi118/neteasetsbot-aio:latest
```

### 方式三：Docker Compose 多容器（含可选网易云 API 自动对接）

```bash
git clone https://github.com/yichen11818/NeteaseTSBot.git && cd NeteaseTSBot
cp tsbot.env.example tsbot.env
docker compose -f docker-compose.prebuilt.yml --profile netease up -d
```

- 网易云 API 独立部署与上游仓库（`NeteaseCloudMusicApiEnhanced/api-enhanced` / `Binaryify/NeteaseCloudMusicApi`）：详见 **[网易云 API 专页](https://yichen11818.github.io/NeteaseTSBot/config/netease-api)** 或 [`deploy/ncm-api/`](deploy/ncm-api/README.md)。
- NAS / 面板用户（1Panel、CasaOS / ZimaOS、飞牛 fnOS、群晖、绿联、Unraid）：详见 **[NAS 与面板部署](https://yichen11818.github.io/NeteaseTSBot/guide/nas)** 或 [`deploy/appstores/`](deploy/appstores/README.md)。

---

## 文档与资源导航

| 主题 | 在线文档站（推荐） | 仓库本地文件 |
| --- | --- | --- |
| **5 分钟快速上手** | [guide/getting-started](https://yichen11818.github.io/NeteaseTSBot/guide/getting-started) | [HOWTOSTART.md](HOWTOSTART.md) |
| **一键脚本与安全升级** | [guide/install-script](https://yichen11818.github.io/NeteaseTSBot/guide/install-script) | [scripts/install.sh](scripts/install.sh) · [scripts/update.sh](scripts/update.sh) |
| **Docker / AIO / Discord 驱动** | [guide/docker](https://yichen11818.github.io/NeteaseTSBot/guide/docker) | [docker-compose.prebuilt.yml](docker-compose.prebuilt.yml) · [docker-compose.aio.yml](docker-compose.aio.yml) |
| **网易云 API 仓库与一键启动** | [config/netease-api](https://yichen11818.github.io/NeteaseTSBot/config/netease-api) | [deploy/ncm-api/README.md](deploy/ncm-api/README.md) |
| **全音源支持、音质与自动恢复** | [config/sources](https://yichen11818.github.io/NeteaseTSBot/config/sources) | [docs/MUSIC_QUALITY.md](docs/MUSIC_QUALITY.md) · [docs/PLAYBACK_RECOVERY.md](docs/PLAYBACK_RECOVERY.md) |
| **音效、闪避、语音行为与等级** | [config/audio-and-voice](https://yichen11818.github.io/NeteaseTSBot/config/audio-and-voice) | [docs/levels.md](docs/levels.md) |
| **聊天指令自定义与 Discord 卡片** | [config/commands](https://yichen11818.github.io/NeteaseTSBot/config/commands) | [docs/chat-bilibili.md](docs/chat-bilibili.md) |
| **源码安装、多服务器与日志** | [guide/source](https://yichen11818.github.io/NeteaseTSBot/guide/source) · [guide/multi-server](https://yichen11818.github.io/NeteaseTSBot/guide/multi-server) | [docs/LOGGING.md](docs/LOGGING.md) · [web/README.md](web/README.md) |
| **系统架构、外部 API 与生态** | [api/architecture](https://yichen11818.github.io/NeteaseTSBot/api/architecture) · [api/external-api](https://yichen11818.github.io/NeteaseTSBot/api/external-api) | [docs/API.md](docs/API.md) · [docs/DEMO.md](docs/DEMO.md) |
| **常见问题与排错速查** | [faq/](https://yichen11818.github.io/NeteaseTSBot/faq/) | [SECURITY.md](SECURITY.md) · [CHANGELOG.md](CHANGELOG.md) |

---

## 项目结构

```text
.
├── backend/         # FastAPI 后端（多音源适配、队列、鉴权、REST API、WebSocket）
├── web/             # Vue 3 前端（7 语种、16 主题、5 套全景播放页、3 步向导与诊断）
├── voice-service/   # Rust 语音服务（原生 TeamSpeak 3/6 + FFmpeg 音效与人声闪避）
├── discord_voice/   # 可选 Discord 语音驱动（DAVE E2EE、斜杠指令与 Embed 播控卡片）
├── proto/           # 共享 gRPC 语音契约定义
├── docker/          # 全部 Dockerfile（含 AIO 单容器）、Nginx 配置与进程管理
├── deploy/          # 应用商店模板（1Panel/CasaOS/NAS/Unraid）、独立 ncm-api 与辅助 Compose
├── scripts/         # 一键安装/升级脚本、多服务器生成器与 local/ 本地启停脚本
├── docs-site/       # VitePress 中英双语文档站
├── docs/            # API、日志、版本说明与实机截图
└── tests/           # 后端、部署与脚本回归测试
```

---

## 周边生态

- **[yichen11818/webspeak-plugin-tsbot](https://github.com/yichen11818/webspeak-plugin-tsbot)** — 将 TSBot WebUI 打包为 WebSpeak API v2 客户端内嵌插件（`.wplugin`），自动同步最新版。
- **[Dr1mH4X/TeamSpeakClaw](https://github.com/Dr1mH4X/TeamSpeakClaw)** — LLM 驱动的 TeamSpeak AI Agent，已原生支持 NeteaseTSBot v1.4 全套 39 项播控动作。
- **[EchoSixHIYA/WebSpeak-client-for-TeamSpeak](https://github.com/EchoSixHIYA/WebSpeak-client-for-TeamSpeak)** — 开源 TeamSpeak 浏览器语音客户端，配合 TSBot 开箱畅听。

---

<a id="贡献者与致谢"></a>

## 参与贡献与致谢

欢迎通过 [CONTRIBUTING.md](CONTRIBUTING.md) 提交 PR、翻译、部署经验与问题复现！如果项目帮到了你，欢迎点亮右上角 **Star**。

### 代码贡献、提案与验证

感谢每一位帮助项目前进的贡献者：
[@yichen11818](https://github.com/yichen11818) · [@BreadAira](https://github.com/BreadAira)（[#9](https://github.com/yichen11818/NeteaseTSBot/pull/9)） · [@Marius128](https://github.com/Marius128)（[#19](https://github.com/yichen11818/NeteaseTSBot/pull/19)） · [@nitonitori](https://github.com/nitonitori)（[#22](https://github.com/yichen11818/NeteaseTSBot/pull/22), [#23](https://github.com/yichen11818/NeteaseTSBot/pull/23), [#26](https://github.com/yichen11818/NeteaseTSBot/pull/26), [#27](https://github.com/yichen11818/NeteaseTSBot/pull/27), [#29](https://github.com/yichen11818/NeteaseTSBot/pull/29), [#31](https://github.com/yichen11818/NeteaseTSBot/pull/31), [#44](https://github.com/yichen11818/NeteaseTSBot/pull/44)） · [@ZhuMengMeng666](https://github.com/ZhuMengMeng666)（[#32](https://github.com/yichen11818/NeteaseTSBot/pull/32), [#33](https://github.com/yichen11818/NeteaseTSBot/pull/33), [#34](https://github.com/yichen11818/NeteaseTSBot/pull/34), [#35](https://github.com/yichen11818/NeteaseTSBot/pull/35), [#40](https://github.com/yichen11818/NeteaseTSBot/pull/40)） · [@JCXYOZH](https://github.com/JCXYOZH)（[#43](https://github.com/yichen11818/NeteaseTSBot/pull/43)） · [@yume2017cn](https://github.com/yume2017cn) · [@Yz017](https://github.com/Yz017) · [@Ideenaster](https://github.com/Ideenaster) · [@TICK077](https://github.com/TICK077) · [@screamingshark](https://github.com/screamingshark) · [@liufeng7375-spec](https://github.com/liufeng7375-spec)。

### 开源借鉴与特别致谢

- **[ZHANGTIANYAO1/teamspeak-music-bot](https://github.com/ZHANGTIANYAO1/teamspeak-music-bot)**（MIT）— 人声闪避、频道无人自动暂停、队列清单与重启续播、Jellyfin 适配、拖拽上传临时音视频、QQ 音乐托管自动续期、App 分享短链解析与酷狗直连实现思路参考。
- **[MakcRe/KuGouMusicApi](https://github.com/MakcRe/KuGouMusicApi)**（MIT）— 酷狗音乐客户端加密、签名与 KRC 歌词解码协议参考。
- **[Jellyfin](https://jellyfin.org/)** — 开源媒体服务器与播放汇报 API。
- **[ChocoMeow/Vocard](https://github.com/ChocoMeow/Vocard)** / **[museofficial/muse](https://github.com/museofficial/muse)** / **[Ariastarcos/mirasaki-music-bot](https://github.com/Ariastarcos/mirasaki-music-bot)** — Discord 交互式 Embed 卡片、Slash Commands、Spotify 桥接、SponsorBlock、Loudnorm 与一键音效预设参考。
- **[LINUX DO](https://linux.do/)** — 感谢社区与各位佬友对开源项目的交流与支持。

## Star History

<a href="https://www.star-history.com/#yichen11818/NeteaseTSBot&Date">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=yichen11818/NeteaseTSBot&type=Date&theme=dark" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=yichen11818/NeteaseTSBot&type=Date" />
   <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=yichen11818/NeteaseTSBot&type=Date" />
 </picture>
</a>

## License

[MIT License](LICENSE)

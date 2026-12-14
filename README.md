<div align="center">

<img src="web/public/favicon.svg" width="68" height="68" alt="TSBot Logo" />

<h1>TSBot</h1>

<p><strong>TeamSpeak 3 / 6 &amp; Discord 多平台音乐机器人</strong></p>

<p>
通过聊天指令或中英双语 Web 控制台点播 <b>网易云音乐、QQ 音乐、酷狗直连、Jellyfin 私有曲库、Bilibili、YouTube (yt-dlp)、直链电台、本地音频与拖拽上传临时音视频</b>，<br />
内置人声闪避、频道无人自动暂停、队列清单与重启续播、逐字双语歌词、5 套全景播放页、16 套主题、实时音效与多架构 Docker / NAS 应用商店模板。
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
  <a href="https://yichen11818.github.io/NeteaseTSBot/">📖 文档中心</a> ·
  <a href="https://yichen11818.github.io/NeteaseTSBot/demo/">在线体验 Demo</a> ·
  <a href="https://yichen11818.github.io/NeteaseTSBot/config/netease-api">网易云 API 一键启动</a> ·
  <a href="#界面预览">界面预览</a> ·
  <a href="#快速部署">快速部署</a> ·
  <a href="#功能特性">功能特性</a> ·
  <a href="#teamspeak-聊天指令">聊天指令</a> ·
  <a href="#多服务器部署">多服务器</a> ·
  <a href="docs/API.md">API 文档</a> ·
  <a href="CHANGELOG.md">更新日志</a> ·
  <a href="https://github.com/yichen11818/NeteaseTSBot/discussions">社区讨论</a> ·
  <a href="https://github.com/yichen11818/NeteaseTSBot/issues/new/choose">反馈问题</a>
</p>

<p>
  <b><a href="https://yichen11818.github.io/NeteaseTSBot/">📖 在线文档站 →</a></b>（VitePress 中英双语部署与排错指南） ·
  <b><a href="https://yichen11818.github.io/NeteaseTSBot/demo/">🎧 在线体验 Demo →</a></b>（无需安装，支持 7 语种与多源模拟搜索 · <a href="docs/DEMO.md">演示说明</a>） ·
  <b>v1.4.1</b>（<a href="docs/releases/v1.4.1.md">更新说明</a>）
</p>

</div>

---

## 界面预览

> 以下均为真实部署环境（TeamSpeak Server + `voice-service` + `backend` + `web` + 原生 TeamSpeak 客户端）实机运行截图。全景播放页的 5 套布局均为**独立可一键切换的主题**，非拼接页面。

<div align="center">
  <img src="docs/screenshots/v1.2-live/player-amll.webp" alt="TSBot 全景播放页 - 逐字流体 AMLL Liquid Glass" />
  <br />
  <sub><b>全景播放页 · 逐字流体（AMLL Liquid Glass）</b> — 流光动态背景、毛玻璃播控栏与景深同步歌词</sub>
</div>

<br />

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/player-vinyl-studio.webp" alt="黑胶唱机、极光背景与氛围工坊调参面板" /><br />
      <sub><b>黑胶唱机 + 「氛围工坊」</b>：旋转黑胶、极光着色器、封面取色与全中文调参</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/player-cassette-fx.webp" alt="Hi-Fi 磁带机、晴空背景与毛玻璃输出音效浮层" /><br />
      <sub><b>Hi-Fi 磁带机 + 「输出音效」</b>：双带盘卷带、14 段 L/R 电平表与实时频道调音</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/ts-native-bot-profile.webp" alt="原生 TeamSpeak 客户端中的 TSBot 音乐机器人" /><br />
      <sub><b>原生 TeamSpeak 客户端实景</b>：独立频道身份、网页上传头像与实时客户端简介</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/ts-native-channel-chat.webp" alt="原生 TeamSpeak 频道聊天直接发送点歌指令" /><br />
      <sub><b>频道聊天直接点歌</b>：游戏不切屏，直接发 <code>状态</code> / <code>歌单 日系</code> / <code>b站</code> / <code>yt</code></sub>
    </td>
  </tr>
</table>

<table>
  <tr>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-search-bilibili.webp" alt="B 站多 P、合集与收藏夹聚合搜索" /><br />
      <sub><b>B 站搜索 · 分P / 合集 / 一键导入</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-queue.webp" alt="网易云与 B 站混合播放队列" /><br />
      <sub><b>跨平台混合队列 · 实时播控栏</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-themes-sunset.webp" alt="16 套高对比度主题商店（落日深色主题）" /><br />
      <sub><b>主题商店 · 16 套主题（落日）</b></sub>
    </td>
  </tr>
</table>

<details>
<summary>🖼️ 查看更多实机截图（三平台搜索 / Web 系统配置 / WebSpeak 浏览器端 / 移动端）</summary>

<br />

<table>
  <tr>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-search-multi.webp" alt="三平台聚合搜索" /><br />
      <sub><b>三平台聚合搜索（网易云 / QQ / B 站）</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-settings-ts.webp" alt="Web 系统配置与头像上传" /><br />
      <sub><b>全 Web 系统配置 · 一键热重连</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/ts3-webspeak-live.webp" alt="WebSpeak 浏览器端实景" /><br />
      <sub><b>配合 WebSpeak 浏览器直连听歌</b></sub>
    </td>
  </tr>
</table>

<div align="center">
  <br />
  <img src="docs/screenshots/v1.2/player-mobile.png" width="280" alt="TSBot 移动端全景播放页" />
  <br />
  <sub><b>移动端全景播放页</b> — 底部贴合播控栏与自适应布局</sub>
</div>

</details>

## 核心亮点

| 能力维度 | 说明 |
| --- | --- |
| **TeamSpeak 语音支持** | 通过独立的 Rust `voice-service` 原生连接 **TS3 / TS6** 频道播放立体声音频、收发聊天指令，并支持可选 **人声闪避（Voice Ducking）** 与 **频道无人自动暂停/恢复** |
| **多平台音乐源** | **网易云音乐**（外接 `NeteaseCloudMusicApi`）、**QQ 音乐**（内建，含 24h 托管自动续期）、**酷狗音乐**（内建直连 + KRC 歌词解码）、**Jellyfin 私有曲库**（可选，支持电台与同步歌词）与 **Bilibili 音频**（内建，含分 P / 合集 / 收藏夹 / AI 字幕） |
| **全景播放页** | **5 套可切换布局**（经典两栏 / 居中画板 / 逐字流体 / 黑胶唱机 / Hi-Fi 磁带机）+ **4 种动态渲染背景** + **24 组预设** + **OKLab 封面自动取色** |
| **16 套高对比度主题** | 内置 **8 浅 8 深**共 16 套控制台主题（通过 WCAG 对比度校验）、**中英双语界面（i18n，支持 `?lang=en` 与一键切换）**、自适应 4 柱声波 Logo |
| **通用音源与快捷点歌** | 内建 **`yt-dlp`**（YouTube / SoundCloud / 播客等千余站点）、**直链 / 网络电台**（SSRF 防护）、**本地音频库**、可选 **网页拖拽上传音视频临时播歌**（视频自动抽音轨、播完自动清理），以及 **App 分享文案/短链自动识别**与聊天 `!play #序号` |
| **队列清单与续播** | 支持可选 **保存/替换/追加已存队列清单**（Web + `!save` / `!load` / `!queues`）及 **服务重启自动恢复队列播放** |
| **可选 Discord 驱动** | 复用同一 gRPC 语音契约，搭配 `docker-compose.discord.yml` 即可接入 Discord（支持强制 **DAVE 端到端语音加密**、原生 `/slash` 斜杠指令、原地更新交互式 Embed 播控卡片、自动跟随/空频道暂停与退频道、语音频道状态栏） |
| **NAS / 面板商店** | [deploy/appstores/](deploy/appstores/README.md) 内置 **1Panel / CasaOS / Unraid / 飞牛 fnOS / 绿联 / 群晖** 粘贴即用模板 |
| **播控、预设与响度均衡** | 四态播控循环、滚轮微调音量、Web 可视化自定义聊天指令前缀与别名、毛玻璃「输出音效」与 7 档一键预设（Nightcore / Slowed+Reverb / 8D / 重低音 / Karaoke / 蒸汽波）、可选 Loudnorm 自动响度均衡、Spotify 链接桥接与 YouTube SponsorBlock |
| **多服务器单入口** | 一个 Compose 项目、一个 Web 入口管理多台独立 TSBot 实例，支持顶部切换、个人 Cookie 隔离、健康检查与日志轮转 |
| **外部集成 API** | 稳定的 `/external/*` 接口（搜索 / 入队 / 状态 / 历史 / 重播）与完整 OpenAPI 文档 |

> 历史版本说明：[CHANGELOG.md](CHANGELOG.md) · [v1.4.1 7 语种 i18n、全平台聚合搜索、Web 效率套件与设置开关补齐](docs/releases/v1.4.1.md) · [v1.4.0 语音行为、Jellyfin/酷狗/Spotify、Web 指令自定义、Discord 深度升级与一键预设](docs/releases/v1.4.0.md) · [v1.3.1 1Panel/CasaOS 模板修复](docs/releases/v1.3.1.md) · [v1.3.0 通用音源、中英双语、Discord 驱动与 ARM64](docs/releases/v1.3.0.md) · [v1.2.0 主题系统与全景播放页](docs/releases/v1.2.0.md) · [v1.1.0 B 站深度适配与播放模式对齐](docs/releases/v1.1.0.md) · [v1.0.0 初始化版本发布说明](docs/releases/v1.0.0.md)

## 对比传统方案

| 对比维度 | TSBot（NeteaseTSBot） | 传统 `TS3AudioBot` + 第三方插件 |
| --- | --- | --- |
| **架构解耦** | Rust 语音服务 + FastAPI 后端 + Vue 3 前端三服务拆分，独立升级 | 主体、插件与音乐 API 强耦合，版本变动易整条链路失效 |
| **TS3 / TS6 支持** | 原生 Rust 客户端直连，免老旧 C++ SDK，同时适配 TS3 / TS6 | 需额外折腾补丁或兼容配置 |
| **音乐源维护** | **内建** QQ 音乐与 B 站（含分 P / 合集 / 收藏夹 / AI 字幕），外接标准网易云 API | 依赖社区第三方插件，关键网易云插件易停更失联 |
| **交互与可视化** | 聊天指令 + 现代 Web 控制台、16 套主题、黑胶/磁带/AMLL 全景播放页与实时音效 | 以命令行盲敲指令为主，缺少可视化搜歌、歌词与音效调节 |
| **多服与运维** | 全 Web 配置与扫码授权、单入口管理多台 TS 服务器、一键热重连 | 多靠手改配置文件与多套独立进程 |

<a id="先把机器人跑起来"></a>

## 快速部署

> 完整图文教程与避坑手册请见 **[NeteaseTSBot 在线文档站](https://yichen11818.github.io/NeteaseTSBot/guide/getting-started)**。已有部署升级请保留原来的 `tsbot.env`、`data/` 与加密密钥（推荐使用 `./update.sh` 安全升级）。

### 方式一：一行命令交互式一键部署（推荐新手）

```bash
# Linux / macOS（自动检查 Docker、选择 TS/Discord、可选一键启动并对接网易云 API、支持国内镜像加速）
curl -fsSL https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.sh | bash
```

```powershell
# Windows PowerShell（需已运行 Docker Desktop）
irm https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.ps1 | iex
```

### 方式二：All-in-One 单容器一条命令启动（免 Compose，含可选内置网易云 API）

```bash
# 双架构 linux/amd64 + linux/arm64；仅暴露 8080 端口，自动生成持久化加密密钥
docker run -d --name tsbot --restart unless-stopped \
  -p 8080:8080 \
  -v ./data:/app/data \
  -v ./logs:/app/logs \
  -v ./music:/app/music:ro \
  -e TSBOT_ENABLE_NCM_API=true \
  yumi118/neteasetsbot-aio:latest
```

> 也可用单服务编排 `TSBOT_ENABLE_NCM_API=true docker compose -f docker-compose.aio.yml up -d`（支持 `-e TSBOT_VOICE_DRIVER=discord` 切换 Discord 驱动，GHCR 地址 `ghcr.io/yichen11818/neteasetsbot-aio:latest`）。

### 方式三：手动多容器 Docker Compose（预构建双架构 `amd64/arm64` 镜像）

```bash
git clone https://github.com/yichen11818/NeteaseTSBot.git
cd NeteaseTSBot
cp tsbot.env.example tsbot.env

# 默认 TeamSpeak 启动（若未手动修改 TSBOT_COOKIE_KEY，首次启动会自动生成并持久化到 ./data/.cookie_key）
docker compose -f docker-compose.prebuilt.yml up -d

# 可选：同时一键拉起网易云 API 容器（moefurina/ncm-api:latest），后端自动探测对接 http://ncm-api:3000/
# docker compose -f docker-compose.prebuilt.yml --profile netease up -d

# 可选：改用 Discord 语音驱动（支持 DAVE E2EE，可叠加 --profile netease）
# docker compose -f docker-compose.prebuilt.yml -f docker-compose.discord.yml up -d

docker compose -f docker-compose.prebuilt.yml ps
```

> **一键安全升级**：在部署目录运行 `./scripts/update.sh`（或安装目录生成的 `./update.sh`），自动备份 `data/tsbot.db`、拉取最新镜像并保留现有配置与密钥。  
> **NAS / 面板用户**（1Panel、CasaOS / ZimaOS、Unraid、飞牛 fnOS、绿联、群晖）：无需 `git clone`，直接使用 [deploy/appstores/](deploy/appstores/README.md) 中的对应模板即可一键部署；本地音频放入 `./music`（只读挂载 `/app/music`）即刻在网页浏览播放。

1. 打开 `http://<服务器地址>:8080`。
2. 在服务器的 `logs/initial-admin-password.txt` 读取初始密码，以 `admin` 登录并修改密码。
3. 首次登录改密后进入“系统配置”，按“TeamSpeak 连接”“音乐账号登录”等分类填写服务器、频道和音乐源配置（每类均附用途说明），点击“应用配置”确认机器人进入频道。
4. 在 Web 控制台搜索并加入一首歌曲，或在 TeamSpeak 发送 `帮助` 查看聊天指令。

> 网易云功能需自行部署 `NeteaseCloudMusicApi`；QQ 音乐和 B 站适配已内建。部分播放和账号功能需要对应平台登录态，实际可播放内容受账号权限及平台限制影响。

遇到问题可先查看日志：`docker compose -f docker-compose.prebuilt.yml logs --tail=100 backend voice-service`。更多部署方式见 [源码安装与本地开发](#快速开始推荐)、[Docker 部署](#docker-部署) 与 [运行指南](HOWTOSTART.md)。

<a id="功能一览"></a>

## 功能特性

### TeamSpeak / TS6 支持

- `voice-service` 主客户端连接已适配 TeamSpeak 服务器登录、进频道、收发文字消息和音频播放，当前可用于 **TS3 / TS6** 服务器（历史环境变量名仍保留 `TSBOT_TS3_*`）。
- TeamSpeak / TS6 连接信息在 Web 控制台的“系统配置”中维护；升级时仍会一次性导入旧的 `TSBOT_TS3_*` 环境变量。
- 代码中保留一条可选的 legacy `ServerQuery` fallback，仅用于旧式 `client_description` 更新；它不是 TS6 的 HTTP(S) Query 接口。
- 如需让机器人直接以“模拟客户端”方式更新自身简介，可在系统配置中开启“允许直接更新客户端简介”。

### Web 控制台与全景播放页

- **播放队列与四种播放模式**：支持暂停/继续/上一下一首、拖拽排序与管理；控制栏通过**单键循环切换**四种模式（顺序播放 / 随机播放 / 列表循环 / 单曲循环），其中**顺序播放播完保留队列并在末尾停止**，列表循环回到第一首，单曲循环重复当前曲目（API 仍保留 `repeat_mode=none` 供脚本调用）。
- **精细音量与输出音效**：音量条支持拖拽、方向键与鼠标滚轮微调（每格约 2%）、数字滚动动画，静音时准确显示 `0%`。控制台底栏与全屏播放页两侧均提供一致的毛玻璃「输出音效」悬浮窗（低音、混响、声像、立体声宽度、左右声道互换），并在「设置 → 输出音效」集中调整；管理员可开启 `audio_fx_admin_only` 限制仅管理员调节。
- **全景播放页与「氛围工坊」**：支持「经典两栏」「居中画板」「逐字流体（AMLL Liquid Glass）」「黑胶唱机」「Hi-Fi 磁带机」五套可切换布局，搭配 WebGL1 / Canvas2D 驱动的「流光 / 晴空 / 极光 / 柔雾」动态背景与「经典」专辑封面模糊模式，内置 24 组原创配色预设及 OKLab 专辑封面自动取色（封面图床不支持跨域像素读取时自动回退至预设配色）；歌词支持双语译文与点击任意歌词行跳转进度。
- **16 套控制台主题与统一布局**：8 浅 8 深共 16 套主题（浅色 / 深色 / 苔原 / 午夜 / 莲 / 余烬 / 靛蓝 / 港湾 / 樱 / 蛋白石 / 翡翠 / 蜜桃 / 潮汐 / 兰花 / 落日 / 午夜绽放），「主题与外观」页提供「全部 / 浅色 / 深色」筛选与 3 列控制台缩略预览，4 柱声波 `BrandLogo` 随主题实时变色；`≥ 768px` 侧栏常驻、全宽底部播放器与「我的音乐」四页列表网格统一对齐。

### 多音乐源支持

#### 网易云音乐（可选，外接 `NeteaseCloudMusicApi` 一键启动）

本项目 **不直接** 调用网易云官方接口，而是对接第三方开源网易云 API 服务。详细说明、代理避坑与海外风控方案请见 **[网易云 API 专页](https://yichen11818.github.io/NeteaseTSBot/config/netease-api)** 与 [deploy/ncm-api/README.md](deploy/ncm-api/README.md)：

- **Enhanced 增强版（默认推荐）**：[NeteaseCloudMusicApiEnhanced/api-enhanced](https://github.com/NeteaseCloudMusicApiEnhanced/api-enhanced) · 镜像 `moefurina/ncm-api:latest`
- **Binaryify 原版**：[Binaryify/NeteaseCloudMusicApi](https://github.com/Binaryify/NeteaseCloudMusicApi) · 镜像 `binaryify/netease_cloud_music_api:latest`

```bash
# 方式 A：与 TSBot 同栈一键启动（后端自动探测并对接 http://ncm-api:3000/）
docker compose -f docker-compose.prebuilt.yml --profile netease up -d

# 方式 B：使用仓库内置独立 Compose（适合 NAS / 异地部署 / 源码部署，已清空代理环境变量）
cd deploy/ncm-api && docker compose up -d

# 方式 C：本机 Node.js 一行启动
npx @neteasecloudmusicapienhanced/api
```

#### QQ 音乐（内建 + 托管自动续期）

- 后端直接提供搜索、歌曲详情、歌单详情、歌词、专辑/歌手/MV 信息与播放链接，无需额外部署独立 QQ 音乐 API 服务。
- 播放链接、用户歌单等依赖登录态的能力通常需要管理员 QQ 音乐 Cookie，可在 Web 控制台扫码登录或通过 `/admin/qqmusic/*` 接口写入。
- **托管自动续期状态面板**：通过扫码登录拿到 OAuth 续期凭据后，后端会每 24 小时或在到期前自动续期；授权页实时展示续期状态（运行中 / 重试中 / 需重新扫码 / 仅手动 Cookie）、上次与下次续期时间，并提供「立即续期」按钮。

#### 酷狗音乐（内建直连）

- 内建纯 Python 酷狗直连适配器，**无需额外部署 API 容器**，支持搜索、播放、推荐歌单、私人电台 FM、KRC 加密歌词解码为 LRC，以及可选的扫码/Cookie 登录。

#### Jellyfin 私有音乐库（可选）

- 在「系统配置 → 音乐接口配置 → Jellyfin」中开启，支持 **API Key + User ID** 或 **用户名密码** 两种认证方式与「测试连接」按钮。
- 支持搜索曲目、浏览专辑与歌单、Instant Mix 电台、直连或转码串流、同步歌词、封面后端代理（不向浏览器暴露 API Key）与播放进度回传。

#### 网页拖拽上传本地音视频临时播歌（可选）

- 在「系统配置 → 队列与上传」开启后，搜索页新增「拖拽上传」标签，支持拖拽音频或视频文件（视频自动通过 FFmpeg 无损抽音轨，支持立即播放 / 下一首 / 加入队尾），歌曲播放结束、停止、移除或清空队列后自动清理临时文件。

#### Bilibili 音频（内建）

- 后端直接适配搜索、音频下载与本地缓存（默认保留 72 小时、上限 2 GiB，可在“音乐接口配置”调整），支持展示 UP 主、分区、简介、点赞/收藏/投币与原视频链接，并支持限制可点播的最长视频时长。
- **高音质与风控回退**：接入 WBI 签名与搜索 `v_voucher` 风控自动回退；音频按最高档自动择优（Hi-Res > 杜比 > 192K > 132K > 64K），配合管理员 Cookie 可获取大会员音质并自动降级匿名请求。
- **多 P、合集与收藏夹**：支持按 `BV` / `av` / 视频 URL（含 `?p=N`）入队，多 P 独立队列与缓存（`NP` 徽标与选 P 交互）；支持一次导入最多 100 条的 UGC 合集与收藏夹。
- **三段字幕回退**：登录态播放器接口（`/x/player/wbi/v2`）→ 匿名弹幕接口（`/x/v2/dm/view`，免登录即可取中文 AI 字幕）→ 可选 Playwright Chromium 页面补抓（默认关闭，不装不影响搜索、播放与分 P）。

### TeamSpeak 聊天指令

指令可使用中文或英文，并可选择添加 `!` 前缀。以下播放列表指令根据 [PR #10](https://github.com/yichen11818/NeteaseTSBot/pull/10) 的提案重新实现并补充了隔离、过期和队列状态测试，感谢 @yume2017cn 的贡献；B 站合集/收藏夹与点播详见 [B 站聊天点播说明](docs/chat-bilibili.md)，可选用户权限等级详见 [用户等级系统](docs/levels.md)。

| 中文指令 | 英文指令 | 行为说明 |
| --- | --- | --- |
| `歌单 <关键词>` | `playlist <keywords>` | 检索网易云歌单并显示前 5 个结果；结果按 TeamSpeak 用户隔离并保留 5 分钟。 |
| `歌单 id:<ID>` | `playlist id:<ID>` | 直接按网易云歌单 ID 加入队列，无需先搜索（如 `歌单 id:123456789`，ID 须为正整数）。 |
| `选择 <编号>` | `select <number>` | 从最近一次歌单搜索结果中选择歌单并加入可用曲目；空闲时自动播放。 |
| `播放` | `play` | 无参数时立即播放队列中的第一首歌曲。 |
| `播放 <ID/关键词/分享链接/#序号>` | `play <ID / keywords / share URL / #N>` | 检索并立即播放；支持直接粘贴网易云/QQ/B站/酷狗 App 分享文案或短链（`163cn.tv`、`c*.y.qq.com`、`b23.tv`、`t*.kugou.com`），或配合搜索缓存使用 `#1`～`#10` 快捷选曲。 |
| `搜索 [-n\|-q\|-k\|-j] <关键词>` | `search [-n\|-q\|-k\|-j] <keywords>` | 按平台检索歌曲（网易云 / QQ / 酷狗 / Jellyfin）并缓存结果供 `#序号` 点播；长消息自动按 UTF-8 字节分段防截断。 |
| `酷狗 <关键词>` / `jellyfin <关键词>` | `kg <keywords>` / `jf <keywords>` | 直接点播酷狗或 Jellyfin 曲目（对应 `kgadd` / `jfadd` 仅加入队尾）。 |
| `保存队列 <名称>` / `加载队列 [-a] <名称>` / `队列清单` | `save <name>` / `load [-a] <name>` / `queues` | 保存当前队列为清单、替换或追加（`-a`）已存清单、列出所有已存清单（需开启队列清单开关）。 |
| `清空` | `clear` | 清空播放队列、停止当前播放、取消正在加载的曲目并重置随机队列。 |
| `随机` / `随机播放` | `random` / `shuffle` | 切换为随机播放；空闲时立即从当前队列随机选曲。 |
| `顺序` / `顺序播放` | `order` | 切换回顺序播放。 |
| `合集 <合集或视频链接>` | — | 导入 B 站 UGC 合集（自动剥离 TS 的 `[URL]` 标记，先判多 P 再判合集）并播放首条。 |
| `收藏夹 <收藏夹链接或 media_id>` | — | 导入 B 站公开收藏夹（最多 100 条，超长自动跳过提示）并播放首条。 |

> 发送 `帮助`、`菜单`、`指令`、`help` 或 `?` 可查看机器人返回的完整指令帮助。纯数字参数（如 `歌单 123456789`）仍按关键词搜索，直接按 ID 导入请加 `id:` 前缀；直接导入不会覆盖上一次搜索结果，之后仍可用 `选择 <编号>`。

## 多服务器部署

支持在**一个 Compose 项目、一个 Web 入口**下连接多台 TeamSpeak 服务器：

- 各服务器独立运行 `backend` 与 `voice-service`，分别管理播放队列、音量、频道、管理员、音乐账号与持久化数据，在网页顶部切换服务器（支持键盘导航、窄屏与深色模式）。
- 生成配置包含健康检查、进程退出重启和日志轮转；共享 Web 网关不等待所有实例健康，单组实例故障不会阻塞管理入口启动。
- 已有单服务器脚本仍保持单服务器入口。完整步骤、旧数据迁移及验证范围见 [多服务器运行指南](HOWTOSTART.md#一个项目连接多个-teamspeak-服务器)。

```bash
cp servers.example.json servers.json
python scripts/multi_server.py --init-env
# 生成 env 与 docker-compose.multi.json 后按指南构建启动
```

## 架构与设计理念

```text
   [web (Vue3)]  <--HTTP-->  [backend (FastAPI)]  <--gRPC-->  [voice-service (Rust)]  -->  TeamSpeak (TS3/TS6)
                                 |
                                 ├── HTTP (可选) --> [NeteaseCloudMusicApi]
                                 └── 内建适配   --> QQ 音乐 / Bilibili
```

| 组件 | 技术栈 | 职责 |
| --- | --- | --- |
| `backend/` | Python · FastAPI | 播放队列、权限鉴权、网易云/QQ/B 站适配、音频缓存与外部集成 API |
| `voice-service/` | Rust · gRPC | 连接 TeamSpeak 服务器、音频解码与推流、接收/发送频道聊天消息 |
| `web/` | Vue 3 · Vite | Web 控制台、主题商店、全景播放页、设置向导与多服务器切换 |

<details>
<summary>Why TSBot：为什么放弃 TS3AudioBot 传统组合并拆分为三服务架构？</summary>

旧常见方案组合（`TS3AudioBot` + `NeteaseCloudMusicApi` + `TS3AudioBot-NetEaseCloudmusic-plugin`）在实践中常遇到三类问题：

1. **依赖耦合严重**：三者版本、接口与运行方式强绑定，部署和排障成本高。
2. **API 难以更新替换**：网易云相关接口变化频繁，调整接口逻辑容易蔓延到机器人主体或插件。
3. **关键插件项目丢失**：`TS3AudioBot-NetEaseCloudmusic-plugin` 在不可获取或停止维护后，整条链路直接断裂。

**TSBot 重新划清边界**：`voice-service` 专职语音连接与播放并通过 gRPC 暴露稳定接口；`NeteaseCloudMusicApi` 作为可替换外部依赖收敛在后端适配层；前后端与语音服务三模块独立演进。

</details>

### 文档导航

| 文档 | 内容说明 |
| --- | --- |
| [HOWTOSTART.md](HOWTOSTART.md) | 完整运维与部署指南（源码 / Docker / 多服务器 / 调试） |
| [docs/LOGGING.md](docs/LOGGING.md) | 统一日志系统与 `log-viewer.sh` 使用说明 |
| [docs/API.md](docs/API.md) | 后端与 `/external/*` 外部集成 API 文档 |
| [docs/DEMO.md](docs/DEMO.md) | 离线演示构建与 GitHub Pages 部署说明 |
| [docs/MUSIC_QUALITY.md](docs/MUSIC_QUALITY.md) | 网易云 / QQ / B 站各来源音质档位与自动降级逻辑 |
| [docs/PLAYBACK_RECOVERY.md](docs/PLAYBACK_RECOVERY.md) | 播放异常恢复与冷却机制 |
| [docs/chat-bilibili.md](docs/chat-bilibili.md) | B 站聊天点播、分 P、合集与收藏夹说明 |
| [docs/levels.md](docs/levels.md) | TeamSpeak 用户等级与指令权限系统（PR #19） |
| [web/README.md](web/README.md) | 前端构建、开发代理与页面说明 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 贡献流程、代码规范与新手任务推荐 |
| [CHANGELOG.md](CHANGELOG.md) | 版本发布历史索引 |
| [SECURITY.md](SECURITY.md) | 安全模型、密钥管理与漏洞上报说明 |

<a id="快速开始推荐"></a>

## 源码安装与本地开发

### 系统要求与依赖

- **Linux**（推荐 Ubuntu 20.04+）
- **Python**: `3.8+`
- **Node.js**: `18+`（推荐 `20+`）
- **Rust**: `1.70+`（用于构建 `voice-service`）
- **音乐源依赖**：`NeteaseCloudMusicApi`（仅网易云需要）、QQ 音乐（内建，用户歌单和稳定流常需管理员 Cookie）、Playwright Chromium（可选，仅 B 站 AI 字幕兜底需要，默认关闭，可在控制台一键下载或执行 `pip install -r backend/requirements-optional.txt && python -m playwright install chromium`）。

<details>
<summary>🤖 使用 OpenAI Codex 一键安装（可选）</summary>

如果你正在使用 OpenAI Codex，可以在空目录或目标部署目录中让 Codex 代劳克隆、安装依赖、构建并启动项目，粘贴下面这段提示词即可：

```text
请帮我一键安装并启动 TSBot：

1. 如果当前目录还没有项目代码，请执行：
   git clone ssh://git@ssh.github.com:443/yichen11818/NeteaseTSBot.git tsbot
   cd tsbot
   如果 SSH 拉取失败，请改用：
   git clone https://github.com/yichen11818/NeteaseTSBot.git tsbot
2. 检查 Linux 环境是否具备 python3、pip、venv、node/npm、rust/cargo、cmake、build-essential、ffmpeg。
3. 在项目根目录执行 chmod +x scripts/local/*.sh。
4. 执行 ./scripts/local/setup.sh 安装后端、前端和 voice-service 依赖并完成构建。
5. 如果 tsbot.env 不存在，请从 tsbot.env.example 复制；如果已存在，不要覆盖。
6. 提醒我只填写 tsbot.env 中的 TSBOT_COOKIE_KEY（留空也可自动持久化生成），并执行 ./scripts/local/nohup-start.sh 启动服务。
7. 从后端日志或 logs/initial-admin-password.txt 读取一次性管理员密码，登录 Web 控制台并修改密码。
8. 在 Web 系统配置中填写 TeamSpeak、音乐源等运行配置，上传界面图标和机器人头像，点击“应用配置”并确认 Voice 重启成功。
9. 最后告诉我 Web 控制台地址、后端 OpenAPI 地址和日志文件位置。
```

如果你已经手动克隆到了本仓库目录，可以把第 1 步改成“使用当前目录，不要重新 clone”。Codex 执行到需要填写 `tsbot.env` 时应暂停并让你补齐配置；**不要把真实 Cookie、token 或服务器密码直接发给 Codex**，建议在本机编辑器里修改 `tsbot.env`。

</details>

### 1) 配置环境变量

```bash
cp tsbot.env.example tsbot.env
```

新部署只需确认数据库、监听地址并设置 `TSBOT_COOKIE_KEY`。首次启动时，后端会为 `admin` 生成随机初始密码并同时打印到日志、写入 `logs/initial-admin-password.txt`（首次改密后自动删除）。忘记密码可在项目根目录执行：

```bash
.venv/bin/python -m backend.admin_cli reset-password
```

<details>
<summary>展开配置机制、头像上传与 PCM 预缓冲说明</summary>

- **保存与应用流程**：设置页右上角「保存配置」仅把当前表单持久化到数据库；「应用配置」会合并所有已保存但未应用的改动并更新运行中服务。当 TeamSpeak 或 Voice 配置变更时，`voice-service` 会自动断开并用新配置重启，Web 会等待新进程返回配置版本后提示重启成功（无需 Docker Socket 或 systemd 权限）。
- **PCM 预缓冲上限**：在「系统配置 → 高级设置 → 服务与日志」调整（默认 `5` 秒，范围 `1–30` 秒），控制 Voice 提前解码的音频量，满缓冲时读取端等待消耗而不截断长曲或受音质等级影响；应用时会重启 Voice 并中断当前播放。`TSBOT_VOICE_PCM_BUFFER_SECONDS` 仅用于首次导入或独立运行 Voice（缺失、非整数或越界时回落默认值 `5` 秒，不支持无限缓冲）；该限制控制读取通道本身，并非进程总内存限制。
- **集中分类与上传目录**：「TeamSpeak 配置」合并了连接、频道、身份与客户端简介；「Voice 服务」合并了连接与运行参数；网易云个人/后台授权、QQ 音乐、B 站后台授权统一位于「系统配置 → 音乐会员登录」（旧 `/cookie` 自动跳转）。界面图标与机器人头像直接通过网页上传/清除，文件保存在 SQLite 所在目录的 `uploads/` 下（Docker Compose 默认为 `data/uploads/`），变更头像也会触发 Voice 自动重启。
- **只读启动参数**：`TSBOT_WEB_HOST`、`TSBOT_WEB_PORT`、Web 反向代理目标、允许访问的域名和开发端口决定进程启动方式，在系统配置中只读展示。

</details>

### 2) 安装依赖

```bash
# 后端（Python）
cd backend && python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# 可选：B 站 AI 字幕兜底（默认关闭，也可在控制台“B 站后台授权”一键安装）
# pip install -r requirements-optional.txt && python -m playwright install chromium
cd ..

# 前端（Node）
cd web && npm install && cd ..

# 语音服务（Rust，需先安装 https://rustup.rs/）
make voice-build
```

也可以使用仓库预设目标一次完成环境准备与构建：

```bash
make backend-setup
make web-build
make all
```

### 3) 启动方式

- **前台启动（生产方式，开 3 个终端）**：

  ```bash
  ./scripts/local/run-voicemake.sh
  ./scripts/local/run-backend.sh
  ./scripts/local/run-web.sh
  ```

  脚本自动读取根目录 `tsbot.env`；`scripts/local/run-web.sh` 会构建前端产物并以 preview 监听 `TSBOT_WEB_PORT`（默认 `8080`）。

- **一键后台启动（`nohup`，远程部署推荐；也可用 `make start` / `make status` / `make stop`）**：

  ```bash
  chmod +x ./scripts/local/*.sh
  ./scripts/local/nohup-start.sh   # 分别启动 voice/backend/web 并写日志到 logs/
  ./scripts/local/nohup-status.sh  # 查看端口与日志路径
  ./scripts/local/nohup-stop.sh    # 停止全部进程
  ```

- **本地开发启动（带 reload / dev server，开 3 个终端）**：

  ```bash
  ./scripts/local/run-voicemake.sh
  backend/.venv/bin/uvicorn backend.main:app --reload --reload-exclude "backend/_generated/*" --host 127.0.0.1 --port 8009
  npm --prefix web run dev
  ```

  本地开发默认访问 `http://127.0.0.1:5173`，并通过 `/api` 代理到后端。

---

<p align="center">
  <b>🌟 推荐项目 / Related Project</b><br><br>
  <a href="https://github.com/EchoSixHIYA/WebSpeak-client-for-TeamSpeak">
    <img src="https://gh-card.dev/repos/EchoSixHIYA/WebSpeak-client-for-TeamSpeak.svg?fullname=true" alt="WebSpeak-client-for-TeamSpeak" />
  </a><br />
  <sub><a href="https://github.com/EchoSixHIYA/WebSpeak-client-for-TeamSpeak">EchoSixHIYA/WebSpeak-client-for-TeamSpeak</a> — 开源 TeamSpeak 浏览器语音客户端</sub>
</p>

## Docker 部署

### 1) 准备环境变量

```bash
cp tsbot.env.example tsbot.env
```

至少确认 `TSBOT_COOKIE_KEY`。若 `NeteaseCloudMusicApi` 运行在宿主机，容器启动后可在 Web 控制台将网易云 API 地址设为 `http://host.docker.internal:3000/`。

### 2) 本地构建并启动

```bash
docker compose up -d --build
```

> 内置 `backend` 镜像默认**不安装** Playwright Chromium，以减小体积并加快启动。需要字幕兜底时，可在控制台「B 站后台授权 → AI 字幕兜底」点击“一键下载 Chromium”（写入容器内 `PLAYWRIGHT_BROWSERS_PATH`），或在构建时加 `--build-arg INSTALL_PLAYWRIGHT=1`。不装不影响搜索、播放与分 P。

### 3) 查看状态与停止

```bash
docker compose ps
docker compose logs -f backend
docker compose logs -f web
docker compose down
```

Compose 默认启动 3 个服务：

| 服务 | 默认端口 | 说明 |
| --- | --- | --- |
| `voice-service` | `50051`（仅容器内网） | Rust 语音客户端；宿主机调试方式见 [Docker 调试指南](HOWTOSTART.md#docker-运行) |
| `backend` | `8009` | Python / FastAPI 后端 |
| `web` | `8080` | Nginx 托管生产前端并将 `/api/*` 反向代理至 `backend` |

### 4) 直接使用已发布镜像（Docker Hub / GHCR）

仓库提供 `docker-compose.prebuilt.yml`，默认拉取 GitHub Actions 构建好的官方 Docker Hub 镜像：

```bash
# Docker Hub（默认 latest）
docker compose -f docker-compose.prebuilt.yml up -d

# 固定版本，例如 v1.4.1
TSBOT_IMAGE_TAG=v1.4.1 docker compose -f docker-compose.prebuilt.yml up -d

# 切换到 GHCR
TSBOT_IMAGE_REGISTRY=ghcr.io \
TSBOT_IMAGE_NAMESPACE=yichen11818 \
docker compose -f docker-compose.prebuilt.yml up -d
```

镜像命名格式（Docker Hub 默认 namespace 为 `yumi118`，当前 GHCR owner 为 `yichen11818`，fork 可通过环境变量覆盖）：

- `docker.io/<namespace>/neteasetsbot-backend:<tag>`
- `docker.io/<namespace>/neteasetsbot-web:<tag>`
- `docker.io/<namespace>/neteasetsbot-voice-service:<tag>`
- `docker.io/<namespace>/neteasetsbot-discord-voice:<tag>`（可选，Discord DAVE E2EE 驱动）
- `ghcr.io/<owner>/neteasetsbot-backend:<tag>`
- `ghcr.io/<owner>/neteasetsbot-web:<tag>`
- `ghcr.io/<owner>/neteasetsbot-voice-service:<tag>`
- `ghcr.io/<owner>/neteasetsbot-discord-voice:<tag>`（可选）

> 说明：预构建镜像工作流面向 `linux/amd64` 与 `linux/arm64` 发布（自 **`v1.3.0`** 与 `latest` 起提供双架构 manifest；历史 `v1.2.0` 及更早 tag 仅含 `amd64`）；GitHub **Packages** 页仅展示 GHCR 包；拆分为 **4 个独立镜像仓库** 属于正常结构；GitHub **Releases** 另提供 `tsbot-<version>-linux-amd64.tar.gz` 与 `SHA256SUMS.txt` 软件包（自 v1.0.0 起包含完整源码、多服务器部署工具、预编译 Voice 二进制与 Web 产物，具体用法见 [HOWTOSTART.md](HOWTOSTART.md)）。

## 默认端口与日志

| 服务 | 默认地址 | 相关环境变量 / 说明 |
| --- | --- | --- |
| `voice-service` gRPC | `127.0.0.1:50051` | `TSBOT_VOICE_GRPC_ADDR` |
| `backend` (API & OpenAPI) | `127.0.0.1:8009` | `TSBOT_PORT` · 文档位于 `http://127.0.0.1:8009/docs` |
| `web`（生产脚本 / Docker） | `127.0.0.1:8080` | `TSBOT_WEB_PORT` |
| `web`（本地 dev server） | `127.0.0.1:5173` | `VITE_DEV_PORT` |

日志默认写入 `logs/backend.log`、`logs/voice.log` 与 `logs/web.log`，详见 [docs/LOGGING.md](docs/LOGGING.md)（含 `scripts/log-viewer.sh` / `scripts/unified-logger.sh`）。

## 外部 API Token

如需把后端能力开放给外部脚本、面板或其它机器人，可在 Web 控制台的「外部 API」中配置单个或逗号/空白分隔的多个 Token（也对应 `TSBOT_API_TOKEN` / `TSBOT_API_TOKENS`）。启用后，请求稳定的 `/external/*` 接口时支持两种鉴权请求头（详见 [docs/API.md](docs/API.md)）：

- `Authorization: Bearer <token>`
- `x-api-token: <token>`

常用 `/external/*` 路由：

- `/external/status`：读取当前播放状态与队列预览
- `/external/search`：统一搜索 `netease` / `qqmusic` / `bilibili`
- `/external/queue`：按 ID 或关键词点歌
- `/external/history`：读取最近播放
- `/external/history/{history_id}/replay`：按历史记录重新加入队列或立即播放

## 平台授权（网易云 / QQ 音乐 / B 站）

所有后台平台账号与授权入口统一位于 **「系统配置 → 音乐会员登录」**（旧 `/cookie` 页面会自动跳转至此），管理员凭证使用 `TSBOT_COOKIE_KEY` 加密存储于 `tsbot.db` 中。

<details>
<summary>查看网易云 / QQ 音乐 / B 站授权机制与接口详情</summary>

### 网易云 Cookie

- **个人账号隔离与收藏列表**：个人账号 Cookie 保存在浏览器中并按服务器隔离（账户页与“我喜欢的”共用同一存储入口；旧版全局 Cookie 仅迁移一次，已有独立凭证时保留当前凭证并清理旧项）。“我喜欢的”支持按歌名、歌手或专辑搜索，并按原顺序、添加时间（新→旧）或名称排序；首屏渲染 200 首、滚动到底部自动追加 200 首（搜索与排序覆盖全部已加载收藏，刷新按钮可强制重拉，缺少收藏时间的曲目排在时间排序末尾）。
- **音质风控回退**：`auto` 音质遇到 `-460` 风控时先尝试标准音质，仍受限才尝试旧接口以 `320000 bps` 取流；显式选定音质不自动降级。详见 [各来源音质说明](docs/MUSIC_QUALITY.md)。
- **管理员接口**（需 `/auth/login` 管理员会话，Web 控制台自动处理）：`POST /admin/cookie`、`GET /admin/status`、`GET /admin/account`、`GET /admin/qr/key` / `/create` / `/check`。

### QQ 音乐 Cookie

- 用于获取更稳定的 QQ 音乐播放链接以及访问用户歌单、账号信息等登录态能力。
- Web 控制台内置 QQ 音乐扫码登录；对应管理员接口为 `GET /admin/qqmusic/status`、`POST /admin/qqmusic/cookie`、`POST /admin/qqmusic/qr/confirm`。

### B 站 Cookie

- 支持 Web 扫码登录或手动录入 Cookie 并验证有效性；带 Cookie 时播放器接口直接返回 AI 字幕轨与更高大会员音频档位。
- Playwright Chromium 页面兜底默认关闭，仅在播放器接口无字幕且启用开关后触发，可在同一授权卡片按需一键下载。

</details>

## 项目结构

```text
.
├── backend/         # FastAPI 后端
├── web/             # Vue3 前端
├── voice-service/   # Rust 语音服务（gRPC + TeamSpeak）
├── discord_voice/   # 可选 Discord 语音驱动（DAVE E2EE）
├── proto/           # gRPC proto 定义
├── docker/          # 全部 Dockerfile、Nginx 配置与 AIO 进程管理
├── deploy/          # 应用商店模板（1Panel/CasaOS/NAS/Unraid）、独立 ncm-api 与辅助 Compose
├── scripts/         # 一键安装/升级脚本、多服务器生成器与 local/ 本地启停脚本
├── docs-site/       # VitePress 中英双语文档站
├── docs/            # API、日志、版本说明与实机截图
├── tests/           # 后端与部署回归测试
├── docker-compose*.yml
├── HOWTOSTART.md
└── tsbot.env.example
```

## 常见问题

- **Web 端口到底是 5173 还是 8080？**
  `5173` 是本地开发时的 Vite dev server（`npm --prefix web run dev` / `VITE_DEV_PORT`）；`8080` 是生产前台脚本与 Docker 的默认端口（`scripts/local/run-web.sh` / `scripts/local/nohup-start.sh` / `TSBOT_WEB_PORT`）。
- **前端请求报错或连不上后端？**
  推荐保持默认 `VITE_API_BASE=/api`，由 dev server / preview / Docker Nginx 反向代理到后端；不走同源代理时可显式设置 `VITE_API_BASE` 或调整 `TSBOT_WEB_API_PROXY_TARGET`。
- **通过域名访问 Vite dev / preview 报安全错误？**
  在 `tsbot.env` 中通过 `TSBOT_WEB_ALLOWED_HOSTS="dev.example.com,.example.com"` 按需加入白名单，不要直接全放开。
- **后端连不上 voice-service？**
  检查 `TSBOT_VOICE_GRPC_ADDR` 是否为 `127.0.0.1:50051`，并确认 `make voice-run` / `scripts/local/run-voicemake.sh` 处于运行状态。
- **TS6 是否已经完全支持？**
  主客户端连接已支持 TS6（连接参数沿用 `TSBOT_TS3_*` 命名）；legacy `TSBOT_TS3_SERVERQUERY_*` 仍对应旧式 ServerQuery fallback，并非 TS6 的 HTTP(S) Query 接口。

<a id="贡献者与致谢"></a>

## 参与贡献与致谢

欢迎贡献部署经验、问题复现、文档、翻译和代码！第一次参与可以从 [贡献指南中的小任务](CONTRIBUTING.md#适合第一次贡献的任务--starter-tasks) 开始，无需一次性读懂 Python、Vue 和 Rust 全部模块。

如果 TSBot 帮到了你，欢迎点亮右上角 **Star**；想及时收到新版本提醒，可使用 GitHub **Watch → Custom → Releases**。

感谢每一位通过代码、文档、功能提案、问题报告和真实环境验证帮助项目改进的朋友（以下依据提交记录、PR 与 Issue 历史整理；未合并提案同样感谢，具体状态以对应 PR 为准）：

### 代码贡献与维护

| 贡献者 | 贡献 |
| --- | --- |
| [@yichen11818](https://github.com/yichen11818) | 项目发起与维护、核心功能开发、部署支持、文档和社区反馈处理。 |
| [@BreadAira](https://github.com/BreadAira) | 修复网易云 Cookie 解析、B 站封面加载和 Docker 环境音频共享、Chromium 等问题（[PR #9](https://github.com/yichen11818/NeteaseTSBot/pull/9)、[Issue #8](https://github.com/yichen11818/NeteaseTSBot/issues/8)）。 |
| [@Marius128](https://github.com/Marius128) | 贡献可选的 TeamSpeak 用户等级系统、B 站聊天点播，以及相应文档和测试（[PR #19](https://github.com/yichen11818/NeteaseTSBot/pull/19)）。 |
| [@nitonitori](https://github.com/nitonitori) | 贡献网易云风控时的自动音质回退、按 ID 直接导入歌单、可配置的播放恢复与冷却、网易云与 QQ 音乐独立默认音质，可配置 PCM 预缓冲与背压，后端 Playwright 镜像构建修复，以及 TeamSpeak 聊天与 Web 分享的 QQ 音乐歌单导入修复（[PR #22](https://github.com/yichen11818/NeteaseTSBot/pull/22)、[#23](https://github.com/yichen11818/NeteaseTSBot/pull/23)、[#26](https://github.com/yichen11818/NeteaseTSBot/pull/26)、[#27](https://github.com/yichen11818/NeteaseTSBot/pull/27)、[#29](https://github.com/yichen11818/NeteaseTSBot/pull/29)、[#31](https://github.com/yichen11818/NeteaseTSBot/pull/31)、[#44](https://github.com/yichen11818/NeteaseTSBot/pull/44)，均已合并）。感谢同步完善文档与回归测试，并根据评审修复边界问题。 |
| [@ZhuMengMeng666](https://github.com/ZhuMengMeng666) | 贡献多服务器网易云个人 Cookie 隔离、自动音质风控后的旧码率接口回退，多服务器健康检查、重启策略与日志轮转，喜欢列表搜索、排序、自动追加和服务器切换器改进，以及音量条样式和鼠标滚轮调节支持（[PR #32](https://github.com/yichen11818/NeteaseTSBot/pull/32)、[#33](https://github.com/yichen11818/NeteaseTSBot/pull/33)、[#34](https://github.com/yichen11818/NeteaseTSBot/pull/34)、[#35](https://github.com/yichen11818/NeteaseTSBot/pull/35)、[#40](https://github.com/yichen11818/NeteaseTSBot/pull/40)，均已合并）。感谢完善多服务器运维与前端交互体验。 |
| [@JCXYOZH](https://github.com/JCXYOZH) | 修复登录、改密、CSRF 与 API Token 常量时间比较在非 ASCII 输入下抛出 500 的问题，并补充完整回归测试（[PR #43](https://github.com/yichen11818/NeteaseTSBot/pull/43)，已合并）。 |

### 功能提案、问题反馈与验证

| 贡献者 | 贡献 |
| --- | --- |
| [@yume2017cn](https://github.com/yume2017cn) | 提交随机播放、歌单选择、清空队列等聊天指令方案，并参与搜索显示与播放状态排查；相关聊天需求后续由维护者重新实现（[PR #10](https://github.com/yichen11818/NeteaseTSBot/pull/10)）。 |
| [@Yz017](https://github.com/Yz017) | 提交项目梳理提案（[PR #12](https://github.com/yichen11818/NeteaseTSBot/pull/12)，未合并）。 |
| [@Ideenaster](https://github.com/Ideenaster) | 提供列表循环清空队列问题的详细复现、原因分析、修复建议和实际播放验证（[Issue #13](https://github.com/yichen11818/NeteaseTSBot/issues/13)）。 |
| [@TICK077](https://github.com/TICK077) | 协助排查网易云与 QQ 音乐的部署、搜索和登录问题，并持续补充日志与接口结果（[Issue #11](https://github.com/yichen11818/NeteaseTSBot/issues/11)）。 |
| [@screamingshark](https://github.com/screamingshark) | 反馈并验证 Docker 前后端通信问题，补充网易云会员播放与 API 使用情况（[Issue #4](https://github.com/yichen11818/NeteaseTSBot/issues/4)、[#7](https://github.com/yichen11818/NeteaseTSBot/issues/7)）。 |
| [@liufeng7375-spec](https://github.com/liufeng7375-spec) | 提出 TS6 支持和多机器人管理需求，并反馈网易云扫码风控问题（[Issue #1](https://github.com/yichen11818/NeteaseTSBot/issues/1)、[#3](https://github.com/yichen11818/NeteaseTSBot/issues/3)、[#5](https://github.com/yichen11818/NeteaseTSBot/issues/5)、[#6](https://github.com/yichen11818/NeteaseTSBot/issues/6)）。 |
| [@ZhuMengMeng666](https://github.com/ZhuMengMeng666) | 补充单次部署连接多个 TeamSpeak 服务器的多机器人使用需求（[Issue #18](https://github.com/yichen11818/NeteaseTSBot/issues/18)）。 |

也感谢所有试用、讨论和分享项目的朋友。欢迎通过 [贡献指南](CONTRIBUTING.md) 继续参与，或提交 PR 补充遗漏的贡献记录。

### 开源借鉴与特别致谢

- **[ZHANGTIANYAO1/teamspeak-music-bot](https://github.com/ZHANGTIANYAO1/teamspeak-music-bot)**（MIT）— 人声闪避、频道无人自动暂停、已存队列清单与重启续播、Jellyfin 曲库适配、拖拽上传临时音视频、QQ 音乐托管自动续期、App 分享短链解析与酷狗直连等能力参考了该项目的思路与实现。
- **[MakcRe/KuGouMusicApi](https://github.com/MakcRe/KuGouMusicApi)**（MIT）— 酷狗音乐客户端加密、签名与 KRC 歌词解码协议参考。
- **[Jellyfin](https://jellyfin.org/)** — 开源媒体服务器，提供开放的音乐库与播放汇报 API。
- **[ChocoMeow/Vocard](https://github.com/ChocoMeow/Vocard)** / **[museofficial/muse](https://github.com/museofficial/muse)** / **[Ariastarcos/mirasaki-music-bot](https://github.com/Ariastarcos/mirasaki-music-bot)** — Discord 交互式 Embed 播控卡片、原生 Slash Commands、Spotify 桥接、SponsorBlock、Loudnorm 响度均衡与一键音效预设等交互体验参考。

### 社区支持与友情链接

- **[LINUX DO](https://linux.do/)** — 新的理想型社区（真诚、友善、团结、专业），感谢社区与各位佬友对开源项目的交流与支持。
- **[GitHub Discussions](https://github.com/yichen11818/NeteaseTSBot/discussions)** — 使用交流、经验分享与功能建议。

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

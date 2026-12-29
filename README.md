<div align="center">

<img src="web/public/favicon.svg" width="68" height="68" alt="TSBot Logo" />

<h1>TSBot</h1>

<p><strong>开源自托管 TeamSpeak 3 / 6 &amp; Discord 多平台音乐机器人</strong></p>

<p>
通过聊天指令或 7 语种现代 Web 控制台点播 <b>网易云音乐、QQ 音乐、酷狗直连、Jellyfin 私有曲库、Bilibili、YouTube (yt-dlp)、Spotify 桥接、直链电台、本地音频与拖拽上传临时音视频</b>，<br />
内置人声闪避、自动响度均衡、频道无人自动暂停、队列清单与重启续播、逐字双语歌词、5 套全景播放页、16 套主题、实时音效与多架构 Docker / NAS 应用商店模板。
</p>

[![Release](https://img.shields.io/github/v/release/yichen11818/NeteaseTSBot?style=flat-square&color=2563eb)](https://github.com/yichen11818/NeteaseTSBot/releases/latest) [![CI](https://img.shields.io/github/actions/workflow/status/yichen11818/NeteaseTSBot/checks.yml?branch=main&style=flat-square&label=CI)](https://github.com/yichen11818/NeteaseTSBot/actions/workflows/checks.yml) [![Docker Pulls](https://img.shields.io/docker/pulls/yumi118/neteasetsbot-backend?style=flat-square&logo=docker&logoColor=white&label=Docker%20Pulls&color=0ea5e9)](https://hub.docker.com/r/yumi118/neteasetsbot-backend) [![License](https://img.shields.io/badge/license-MIT-blue?style=flat-square)](LICENSE) ![Platform](https://img.shields.io/badge/platform-Linux%20amd64%20%7C%20arm64-informational?style=flat-square) [![Stars](https://img.shields.io/github/stars/yichen11818/NeteaseTSBot?style=flat-square&color=f59e0b)](https://github.com/yichen11818/NeteaseTSBot/stargazers) [![Discussions](https://img.shields.io/badge/community-Discussions-8b5cf6?style=flat-square)](https://github.com/yichen11818/NeteaseTSBot/discussions) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen?style=flat-square)](CONTRIBUTING.md) [![English README](https://img.shields.io/badge/README-English-2563eb?style=flat-square)](README.en.md)

<p>
  <a href="https://yichen11818.github.io/NeteaseTSBot/"><b>📖 在线文档站</b></a> ·
  <a href="https://yichen11818.github.io/NeteaseTSBot/demo/"><b>🎧 在线体验 Demo</b></a> ·
  <a href="https://yichen11818.github.io/NeteaseTSBot/config/netease-api">🎵 网易云 API</a> ·
  <a href="#界面预览">界面预览</a> ·
  <a href="#功能特性">功能特性</a> ·
  <a href="#部署与使用教程">部署文档</a> ·
  <a href="#架构与设计理念">架构设计</a> ·
  <a href="CHANGELOG.md">更新日志</a> ·
  <a href="https://github.com/yichen11818/NeteaseTSBot/discussions">社区讨论</a> ·
  <a href="https://github.com/yichen11818/NeteaseTSBot/issues/new/choose">反馈问题</a>
</p>

</div>

---

## 界面预览

> 以下均为真实部署环境（TeamSpeak Server + `voice-service` + `backend` + `web` + 原生 TeamSpeak 客户端）实机运行截图。全景播放页的 5 套布局均为**独立可一键切换的主题**，非拼接页面。

<div align="center">
  <img src="docs/screenshots/v1.2-live/player-amll.webp" alt="TSBot 全景播放页 - 逐字流体 AMLL Liquid Glass" />
  <br />
  <sub><b>全景播放页 · 逐字流体（AMLL Liquid Glass）</b> — 逐字卡拉 OK 歌词、罗马音/翻译双轨、流光动态背景与毛玻璃播控栏</sub>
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
<summary>🖼️ 查看更多实机截图（全平台聚合搜索 / Web 系统配置 / WebSpeak 浏览器端 / 移动端）</summary>

<br />

<table>
  <tr>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-search-multi.webp" alt="全平台聚合搜索" /><br />
      <sub><b>全平台聚合搜索（网易云 / QQ / 酷狗 / B 站 / yt-dlp）</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-settings-ts.webp" alt="Web 系统配置与头像上传" /><br />
      <sub><b>全 Web 系统配置 · 3 步新手向导与热重连</b></sub>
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
| **TeamSpeak 语音支持** | 通过独立的 Rust `voice-service` 原生连接 **TS3 / TS6** 频道播放立体声音频、收发聊天指令，支持动态专辑封面头像、可选 **人声闪避（Voice Ducking）**、**频道无人自动暂停/恢复** 与 **TS6 在线时长等级** |
| **多平台音乐源** | **网易云音乐**（一键自动对接 [`MFC-Creations/NeteaseCloudMusicApi`](https://github.com/MFC-Creations/NeteaseCloudMusicApi)，支持 YRC 逐字歌词、`/cloudsearch`、臻音全景声 `vivid`、随机国内 IP、灰歌/VIP 试听自动解灰、官方榜单/每日推荐/私人 FM）、**QQ 音乐**（内建，含 24h 托管自动续期）、**酷狗音乐**（内建直连 + KRC 歌词解码）、**Jellyfin 私有曲库**（可选，支持电台与同步歌词）与 **Bilibili 音频**（内建，含分 P / 合集 / 收藏夹 / AI 字幕） |
| **全景播放页** | **5 套可切换布局**（经典两栏 / 居中画板 / 逐字流体 / 黑胶唱机 / Hi-Fi 磁带机）+ **4 种动态渲染背景** + **24 组预设** + **OKLab 封面自动取色** + **逐字歌词与罗马音/翻译双轨** |
| **16 套主题与 7 国语言** | 内置 **8 浅 8 深**共 16 套控制台主题（通过 WCAG 对比度校验）、**7 语种界面（简中 / 繁中 / English / 日本語 / 한국어 / Deutsch / Русский）**、自适应 4 柱声波 Logo 与全平台聚合搜索 |
| **通用音源与快捷点歌** | 内建 **`yt-dlp`**（YouTube / SoundCloud / 播客等千余站点）、**直链 / 网络电台**（SSRF 防护）、**本地音频库**、可选 **网页拖拽上传音视频临时播歌**（视频自动抽音轨、播完自动清理），以及 **App 分享文案/短链自动识别**与聊天 `!play #序号` |
| **队列清单与续播** | 支持可选 **保存/替换/追加已存队列清单**（Web + `!save` / `!load` / `!queues`）及 **服务重启自动恢复队列播放** |
| **可选 Discord 驱动** | 复用同一 gRPC 语音契约，接入 Discord 支持强制 **DAVE 端到端语音加密**、原生 `/slash` 斜杠指令、原地更新交互式 Embed 播控卡片、自动跟随/空频道暂停与退频道、语音频道状态栏 |
| **NAS / 面板与 AIO 镜像** | 双架构 `linux/amd64` + `linux/arm64` 预构建与单容器 All-in-One 镜像；[deploy/appstores/](deploy/appstores/README.md) 内置 **1Panel / CasaOS / Unraid / 飞牛 fnOS / 绿联 / 群晖** 模板 |
| **播控、预设与响度均衡** | 四态播控循环、滚轮微调音量、Web 可视化自定义聊天指令前缀与别名、毛玻璃「输出音效」与 7 档一键预设（Nightcore / Slowed+Reverb / 8D / 重低音 / Karaoke / 蒸汽波）、可选 EBU R128 Loudnorm 自动响度均衡、Spotify 链接桥接与 YouTube SponsorBlock |
| **多服务器单入口** | 一个 Compose 项目、一个 Web 入口管理多台独立 TSBot 实例，支持顶部切换、个人 Cookie 隔离、健康检查与日志轮转 |
| **外部集成 API** | 稳定的 `/external/*` 接口（搜索 / 入队 / 状态 / 历史 / 重播）与完整 OpenAPI 文档 |

> 历史版本说明：[CHANGELOG.md](CHANGELOG.md) · [v1.4.8 Web 端歌单关键词搜索、网易云个人歌单查看（多用户隔离）与暗色详情优化](docs/releases/v1.4.8.md) · [v1.4.7 全站点歌/收藏即时反馈、设置页精简与 TeamSpeak 踢禁详情诊断](docs/releases/v1.4.7.md) · [v1.4.6 多机器人 GZip 代理修复、代理/压缩加固、语音真实拒绝原因智能诊断与文档版本对比](docs/releases/v1.4.6.md) · [v1.4.5 个人多平台收藏隔离、QQ OAuth 个人续期、内置跨源解灰、本地收藏自愈与语音重连加固](docs/releases/v1.4.5.md) · [v1.4.4 播完自动移出队列、设置页重构与单实例 405 修复](docs/releases/v1.4.4.md) · [v1.4.3 WebUI 多机器人管理、永不断歌电台、一键备份迁移与部署加固](docs/releases/v1.4.3.md) · [v1.4.2 Windows 绿色一键包、网易云 6 项增强、AIO 单容器与新手开箱体系](docs/releases/v1.4.2.md) · [v1.4.1 7 语种 i18n、全平台聚合搜索、Web 效率套件与设置开关补齐](docs/releases/v1.4.1.md) · [v1.4.0 语音行为、Jellyfin/酷狗/Spotify、Web 指令自定义、Discord 深度升级与一键预设](docs/releases/v1.4.0.md) · [v1.3.1 1Panel/CasaOS 模板修复](docs/releases/v1.3.1.md) · [v1.3.0 通用音源、中英双语、Discord 驱动与 ARM64](docs/releases/v1.3.0.md) · [v1.2.0 主题系统与全景播放页](docs/releases/v1.2.0.md) · [v1.1.0 B 站深度适配与播放模式对齐](docs/releases/v1.1.0.md) · [v1.0.0 初始化版本发布说明](docs/releases/v1.0.0.md)

## 对比传统方案

| 对比维度 | TSBot（NeteaseTSBot） | 传统 `TS3AudioBot` + 第三方插件 |
| --- | --- | --- |
| **架构解耦** | Rust 语音服务 + FastAPI 后端 + Vue 3 前端三服务拆分，独立升级 | 主体、插件与音乐 API 强耦合，版本变动易整条链路失效 |
| **TS3 / TS6 / Discord** | 原生 Rust 客户端直连 TS3/TS6（免老旧 C++ SDK），可选 Discord DAVE 语音驱动 | 需额外折腾补丁或兼容配置，不支持 Discord |
| **音乐源维护** | **内建** QQ 音乐、酷狗直连、B 站（分 P / 合集 / 收藏夹 / AI 字幕）、yt-dlp、Spotify 桥接与 Jellyfin；一键自动对接活跃版网易云 API | 依赖社区第三方插件，关键网易云插件易停更失联 |
| **交互与可视化** | 聊天指令 + 现代 Web 控制台、16 套主题、黑胶/磁带/AMLL 逐字全景播放页与实时音效 | 以命令行盲敲指令为主，缺少可视化搜歌、歌词与音效调节 |
| **多服与运维** | 全 Web 配置、3 步向导、扫码授权、单入口管理多台 TS 服务器、一键热重连 | 多靠手改配置文件与多套独立进程 |

<a id="先把机器人跑起来"></a>

## 部署与使用教程

> 为保持 README 专注项目介绍与展示，**所有安装、部署、配置与排错教程均已收纳至中英双语在线文档站**：
>
> 👉 **[进入 NeteaseTSBot 在线文档站 →](https://yichen11818.github.io/NeteaseTSBot/)**（涵盖 [5 分钟快速上手](https://yichen11818.github.io/NeteaseTSBot/guide/getting-started) · [一键脚本安装与安全升级](https://yichen11818.github.io/NeteaseTSBot/guide/install-script) · [Docker / All-in-One 单容器 / Discord](https://yichen11818.github.io/NeteaseTSBot/guide/docker) · [NAS 与面板商店模板](https://yichen11818.github.io/NeteaseTSBot/guide/nas) · [网易云 API 仓库与一键启动](https://yichen11818.github.io/NeteaseTSBot/config/netease-api) · [源码编译与本地开发](https://yichen11818.github.io/NeteaseTSBot/guide/source) · [多服务器部署](https://yichen11818.github.io/NeteaseTSBot/guide/multi-server) · [常见问题 FAQ](https://yichen11818.github.io/NeteaseTSBot/faq/)）
>
> 需要离线查阅或查看仓库本地运维说明，可直接打开 [HOWTOSTART.md](HOWTOSTART.md)；想零部署先体验界面，欢迎访问 **[在线交互 Demo](https://yichen11818.github.io/NeteaseTSBot/demo/)**（[演示说明](docs/DEMO.md)）。

<a id="功能一览"></a>

## 功能特性

### TeamSpeak / TS6 与 Discord 支持

- `voice-service` 主客户端连接已适配 TeamSpeak 服务器登录、进频道、收发文字消息和音频播放，当前可用于 **TS3 / TS6** 服务器（历史环境变量名仍保留 `TSBOT_TS3_*`）。
- 支持网页上传机器人头像、可选切歌自动同步专辑封面为头像、人声闪避、频道无人自动暂停/恢复，以及可选的 TS6 在线时长等级系统与 legacy `ServerQuery` 简介更新兼容。
- 可选 `discord_voice` 驱动无缝复用同一套后端与队列：支持强制 DAVE 端到端语音加密、原生 `/slash` 斜杠指令、原地刷新的交互式 Embed 播控卡片、自动进出语音频道与频道状态栏同步。

### Web 控制台与全景播放页

- **播放队列与四种播放模式**：支持暂停/继续/上一下一首、拖拽排序、去重与打乱；控制栏通过**单键循环切换**四种模式（顺序播放 / 随机播放 / 列表循环 / 单曲循环），其中**顺序播放播完保留队列并在末尾停止**，列表循环回到第一首，单曲循环重复当前曲目（API 仍保留 `repeat_mode=none` 供脚本调用）。
- **精细音量与输出音效**：音量条支持拖拽、方向键与鼠标滚轮微调（每格约 2%）、数字滚动动画，静音时准确显示 `0%`。控制台底栏与全屏播放页两侧均提供一致的毛玻璃「输出音效」悬浮窗（低音、混响、声像、立体声宽度、左右声道互换 + 7 档一键预设），管理员可开启 `audio_fx_admin_only` 限制仅管理员调节。
- **全景播放页与「氛围工坊」**：支持「经典两栏」「居中画板」「逐字流体（AMLL Liquid Glass）」「黑胶唱机」「Hi-Fi 磁带机」五套可切换布局，搭配 WebGL1 / Canvas2D 驱动的「流光 / 晴空 / 极光 / 柔雾」动态背景与「经典」专辑封面模糊模式，内置 24 组原创配色预设及 OKLab 专辑封面自动取色；支持网易云 YRC 逐字卡拉 OK 歌词、罗马音一键开关、双语译文、逐曲歌词偏移微调与点击任意歌词行跳转进度。
- **16 套控制台主题与 7 语种**：8 浅 8 深共 16 套 WCAG 高对比度主题（浅色 / 深色 / 苔原 / 午夜 / 莲 / 余烬 / 靛蓝 / 港湾 / 樱 / 蛋白石 / 翡翠 / 蜜桃 / 潮汐 / 兰花 / 落日 / 午夜绽放），支持「全部 / 浅色 / 深色」筛选与 3 列缩略预览，4 柱声波 `BrandLogo` 随主题实时变色；内建 3 步新手向导、3 秒音频测试与脱敏诊断报告导出。

### 多音乐源支持

#### 网易云音乐（外接 `MFC-Creations/NeteaseCloudMusicApi` 自动对接）

- 对接活跃维护的 [`MFC-Creations/NeteaseCloudMusicApi`](https://github.com/MFC-Creations/NeteaseCloudMusicApi)（默认镜像 `moefurina/neteasecloudmusicapi:latest`，亦兼容 `Binaryify/NeteaseCloudMusicApi`），后端自动探测同栈 `ncm-api` 并免手配对接。
- 支持 **云搜索 (`/cloudsearch`)** 与 VIP 标识展示、**逐字 YRC 歌词 + 罗马音/双语翻译 (`/lyric/new`)**、标准至超清母带 / **臻音全景声 (`vivid`)** 全档位音质与风控自动回退、**官方排行榜 / 每日推荐 / 私人 FM** 发现页，以及 Web 端一键开关的 **海外随机国内 IP (`randomCNIP`)** 与 **灰歌 / 30 秒 VIP 试听自动解灰 (`/song/url/match`)**。部署方式见 **[网易云 API 专页](https://yichen11818.github.io/NeteaseTSBot/config/netease-api)**。

#### QQ 音乐（内建 + 托管自动续期）

- 后端直接提供搜索、歌曲详情、歌单详情、歌词、专辑/歌手/MV 信息与播放链接，无需额外部署独立 QQ 音乐 API 服务。
- **托管自动续期状态面板**：通过 Web 扫码登录拿到 OAuth 续期凭据后，后端会每 24 小时或在到期前自动续期；授权页实时展示续期状态（运行中 / 重试中 / 需重新扫码 / 仅手动 Cookie）、上次与下次续期时间，并提供「立即续期」按钮。

#### 酷狗音乐（内建直连）

- 内建纯 Python 酷狗直连适配器，**无需额外部署 API 容器**，支持搜索、播放、推荐歌单、私人电台 FM、KRC 加密歌词解码为 LRC，以及可选的扫码/Cookie 登录。

#### Jellyfin 私有音乐库（可选）

- 支持 **API Key + User ID** 或 **用户名密码** 两种认证方式与「测试连接」按钮，支持搜索曲目、浏览专辑与歌单、Instant Mix 电台、直连或转码串流、同步歌词、封面后端代理（不向浏览器暴露 API Key）与播放进度回传。

#### Bilibili 音频（内建）

- 后端直接适配搜索、音频下载与本地缓存（默认保留 72 小时、上限 2 GiB），支持展示 UP 主、分区、简介、点赞/收藏/投币与原视频链接，并支持限制可点播的最长视频时长。
- **高音质与风控回退**：接入 WBI 签名与搜索 `v_voucher` 风控自动回退；音频按最高档自动择优（Hi-Res > 杜比 > 192K > 132K > 64K），配合管理员 Cookie 可获取大会员音质并自动降级匿名请求。
- **多 P、合集、收藏夹与三段字幕回退**：支持按 `BV` / `av` / 视频 URL（含 `?p=N`）入队与一次导入最多 100 条 UGC 合集/收藏夹；支持登录态播放器字幕 → 匿名弹幕 AI 字幕 → 可选 Playwright 页面补抓三段回退。

#### 通用音源与拖拽临时上传（内建）

- 内建 **`yt-dlp`**（YouTube / SoundCloud 等千余站点，支持代理、加密 `cookies.txt` 与 **SponsorBlock** 自动跳过广告/非音乐片段）、**Spotify 链接桥接**（免 API Key 自动匹配现有音源）、**直链 / 网络电台**（默认 SSRF 防护）、**本地音频库**（支持同名 `.lrc` 歌词）及可选 **网页拖拽上传本地音视频临时播歌**（视频自动抽音轨，播完或清空队列自动清理）。

### TeamSpeak / Discord 聊天指令

指令支持中文或英文，可在 Web 控制台可视化自定义命令前缀、启用状态与别名，并一键复制群公告指令速查表。以下播放列表指令根据 [PR #10](https://github.com/yichen11818/NeteaseTSBot/pull/10) 的提案重新实现并补充了隔离、过期和队列状态测试，感谢 @yume2017cn 的贡献；B 站合集/收藏夹与点播详见 [B 站聊天点播说明](docs/chat-bilibili.md)，可选用户权限等级详见 [用户等级系统](docs/levels.md)。

| 中文指令 | 英文指令 | 行为说明 |
| --- | --- | --- |
| `歌单 <关键词>` | `playlist <keywords>` | 检索网易云歌单并显示前 5 个结果；结果按用户隔离并保留 5 分钟。 |
| `歌单 id:<ID>` | `playlist id:<ID>` | 直接按网易云歌单 ID 加入队列，无需先搜索（如 `歌单 id:123456789`，ID 须为正整数）。 |
| `选择 <编号>` | `select <number>` | 从最近一次歌单搜索结果中选择歌单并加入可用曲目；空闲时自动播放。 |
| `播放` | `play` | 无参数时立即播放队列中的第一首歌曲。 |
| `播放 <ID/关键词/分享链接/#序号>` | `play <ID / keywords / share URL / #N>` | 检索并立即播放；支持直接粘贴网易云/QQ/B站/酷狗/Spotify App 分享文案或短链（`163cn.tv`、`c*.y.qq.com`、`b23.tv`、`t*.kugou.com`、`spotify.link`），或配合搜索缓存使用 `#1`～`#10` 快捷选曲。 |
| `搜索 [-n\|-q\|-k\|-j] <关键词>` | `search [-n\|-q\|-k\|-j] <keywords>` | 按平台检索歌曲（网易云 / QQ / 酷狗 / Jellyfin）并缓存结果供 `#序号` 点播；长消息自动按 UTF-8 字节分段防截断。 |
| `酷狗 <关键词>` / `jellyfin <关键词>` | `kg <keywords>` / `jf <keywords>` | 直接点播酷狗或 Jellyfin 曲目（对应 `kgadd` / `jfadd` 仅加入队尾）。 |
| `保存队列 <名称>` / `加载队列 [-a] <名称>` / `队列清单` | `save <name>` / `load [-a] <name>` / `queues` | 保存当前队列为清单、替换或追加（`-a`）已存清单、列出所有已存清单（需开启队列清单开关）。 |
| `清空` | `clear` | 清空播放队列、停止当前播放、取消正在加载的曲目并重置随机队列。 |
| `随机` / `随机播放` | `random` / `shuffle` | 切换为随机播放；空闲时立即从当前队列随机选曲。 |
| `顺序` / `顺序播放` | `order` | 切换回顺序播放。 |
| `合集 <合集或视频链接>` | — | 导入 B 站 UGC 合集（自动剥离 TS 的 `[URL]` 标记，先判多 P 再判合集）并播放首条。 |
| `收藏夹 <收藏夹链接或 media_id>` | — | 导入 B 站公开收藏夹（最多 100 条，超长自动跳过提示）并播放首条。 |

> 发送 `帮助`、`菜单`、`指令`、`help` 或 `?` 可查看机器人返回的完整指令帮助；Discord 端另提供原生 `/play`、`/skip`、`/queue`、`/fx`、`/volume` 等斜杠命令与交互式 Embed 播控卡片。完整指令说明见 **[在线文档：聊天指令](https://yichen11818.github.io/NeteaseTSBot/config/commands)**。

### 多服务器单入口支持

支持在**一个 Compose 项目、一个 Web 入口**下连接多台独立 TeamSpeak 服务器：各实例分别运行独立的 `backend` 与 `voice-service`，彻底隔离队列、音量、频道、管理员、音乐 Cookie 与持久化数据，在网页顶部自由切换，且单组实例异常不会阻塞共享管理入口。详细步骤见 **[多服务器部署文档](https://yichen11818.github.io/NeteaseTSBot/guide/multi-server)** 或 [HOWTOSTART.md](HOWTOSTART.md#一个项目连接多个-teamspeak-服务器)。

## 架构与设计理念

```text
   [web (Vue3)]  <--HTTP-->  [backend (FastAPI)]  <--gRPC-->  [voice-service (Rust)]   -->  TeamSpeak (TS3/TS6)
                                 |                <--gRPC-->  [discord_voice (DAVE)]   -->  Discord
                                 ├── HTTP (可选) --> [MFC-Creations/NeteaseCloudMusicApi]
                                 └── 内建适配   --> QQ / 酷狗 / Bilibili / yt-dlp / Spotify / Jellyfin / 本地库
```

| 组件 | 技术栈 | 职责 |
| --- | --- | --- |
| `backend/` | Python · FastAPI | 播放队列、权限鉴权、多平台音源适配、音频缓存、WebSocket 推送与 `/external/*` API |
| `voice-service/` | Rust · gRPC | 原生连接 TeamSpeak 3/6、FFmpeg 音频解码与音效/闪避推流、收发频道聊天消息 |
| `discord_voice/` | Python · `discord.py` + `davey` | 可选 Discord 语音驱动（强制 DAVE E2EE、`/slash` 指令与 Embed 播控卡片） |
| `web/` | Vue 3 · Vite | 7 语种 Web 控制台、16 套主题商店、5 套全景播放页、3 步向导与多服务器切换 |

<details>
<summary>Why TSBot：为什么放弃 TS3AudioBot 传统组合并拆分为解耦架构？</summary>

旧常见方案组合（`TS3AudioBot` + `NeteaseCloudMusicApi` + `TS3AudioBot-NetEaseCloudmusic-plugin`）在实践中常遇到三类问题：

1. **依赖耦合严重**：三者版本、接口与运行方式强绑定，部署和排障成本高。
2. **API 难以更新替换**：网易云相关接口变化频繁，调整接口逻辑容易蔓延到机器人主体或插件。
3. **关键插件项目丢失**：`TS3AudioBot-NetEaseCloudmusic-plugin` 在不可获取或停止维护后，整条链路直接断裂。

**TSBot 重新划清边界**：`voice-service` / `discord_voice` 专职语音连接与播放并通过 gRPC 暴露稳定契约；`NeteaseCloudMusicApi` 作为可替换外部依赖收敛在后端适配层；前后端与语音服务独立演进。

</details>

### 文档导航

| 文档 | 内容说明 |
| --- | --- |
| **[在线文档站（推荐）](https://yichen11818.github.io/NeteaseTSBot/)** | VitePress 中英双语完整教程（一键脚本 / AIO / Docker / NAS / 网易云 API / 配置 / FAQ） |
| [HOWTOSTART.md](HOWTOSTART.md) | 仓库内离线运维与部署指南（源码 / Docker / 多服务器 / 调试） |
| [docs/LOGGING.md](docs/LOGGING.md) | 统一日志系统与日志查看脚本说明 |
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

## 项目结构

```text
.
├── backend/         # FastAPI 后端（多音源适配、队列、鉴权、REST API、WebSocket）
├── web/             # Vue 3 前端（7 语种、16 主题、5 套全景播放页、向导与诊断）
├── voice-service/   # Rust 语音服务（gRPC + 原生 TeamSpeak 3/6）
├── discord_voice/   # 可选 Discord 语音驱动（DAVE E2EE）
├── proto/           # 共享 gRPC proto 定义
├── docker/          # 全部 Dockerfile（含 AIO 单容器）、Nginx 配置与进程管理
├── deploy/          # 应用商店模板（1Panel/CasaOS/NAS/Unraid）、独立 ncm-api 与辅助 Compose
├── scripts/         # 一键安装/升级脚本、多服务器生成器与 local/ 本地启停脚本
├── docs-site/       # VitePress 中英双语文档站
├── docs/            # API、日志、版本说明与实机截图
├── tests/           # 后端、部署与脚本回归测试
├── docker-compose*.yml
├── HOWTOSTART.md
└── tsbot.env.example
```

## 周边生态

- **[yichen11818/webspeak-plugin-tsbot](https://github.com/yichen11818/webspeak-plugin-tsbot)** — 将 TSBot WebUI 打包为 WebSpeak API v2 客户端内嵌插件（`.wplugin`），自动同步最新版。
- **[Dr1mH4X/TeamSpeakClaw](https://github.com/Dr1mH4X/TeamSpeakClaw)** — LLM 驱动的 TeamSpeak AI Agent，已原生支持 NeteaseTSBot 全套播控动作。
- **[EchoSixHIYA/WebSpeak-client-for-TeamSpeak](https://github.com/EchoSixHIYA/WebSpeak-client-for-TeamSpeak)** — 开源 TeamSpeak 浏览器语音客户端，配合 TSBot 开箱畅听。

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
- **[MFC-Creations/NeteaseCloudMusicApi](https://github.com/MFC-Creations/NeteaseCloudMusicApi)**（MIT）— 活跃维护的网易云音乐 Node.js API 服务。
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

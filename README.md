<div align="center">

<img src="web/public/favicon.svg" width="76" height="76" alt="TSBot Logo" />

<h1>TSBot (NeteaseTSBot)</h1>

<p><strong>开源自托管 TeamSpeak 3 / 6 &amp; Discord 多音源音乐机器人</strong></p>

<p>
开源解耦 · 原生 Rust 语音直连 · 10+ 音源聚合 · 逐字双语全景播放页 · 全可视化 Web 控制台
</p>

[![Release](https://img.shields.io/github/v/release/yichen11818/NeteaseTSBot?style=flat-square&color=5f67ee)](https://github.com/yichen11818/NeteaseTSBot/releases/latest) [![Docker Pulls](https://img.shields.io/docker/pulls/yumi118/neteasetsbot-backend?style=flat-square&logo=docker&logoColor=white&label=Docker%20Pulls&color=0ea5e9)](https://hub.docker.com/r/yumi118/neteasetsbot-backend) [![CI](https://img.shields.io/github/actions/workflow/status/yichen11818/NeteaseTSBot/checks.yml?branch=main&style=flat-square&label=CI)](https://github.com/yichen11818/NeteaseTSBot/actions/workflows/checks.yml) [![Platform](https://img.shields.io/badge/platform-amd64%20%7C%20arm64-informational?style=flat-square)](https://hub.docker.com/r/yumi118/neteasetsbot-aio) [![License](https://img.shields.io/badge/license-MIT-blue?style=flat-square)](LICENSE) [![English README](https://img.shields.io/badge/README-English-64748b?style=flat-square)](README.en.md)

<p>
  <a href="https://yichen11818.github.io/NeteaseTSBot/"><b>📖 在线文档站</b></a> ·
  <a href="https://yichen11818.github.io/NeteaseTSBot/demo/"><b>🎧 交互 Demo</b></a> ·
  <a href="https://yichen11818.github.io/NeteaseTSBot/config/netease-api">🎵 网易云 API</a> ·
  <a href="CHANGELOG.md">更新日志</a> ·
  <a href="https://github.com/yichen11818/NeteaseTSBot/discussions">社区讨论</a> ·
  <a href="https://github.com/yichen11818/NeteaseTSBot/issues/new/choose">反馈问题</a>
</p>

<br />

<img src="docs/screenshots/v1.2-live/player-amll.webp" alt="TSBot 全景播放页 - 逐字流体 AMLL Liquid Glass" />
<br />
<sub><b>全景播放页 · 逐字流体（AMLL Liquid Glass）</b> — 实时逐字卡拉 OK 歌词、罗马音/翻译双轨、动态流光背景与毛玻璃播控栏</sub>

</div>

---

## 界面展示

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/player-vinyl-studio.webp" alt="黑胶唱机、极光背景与氛围工坊调参面板" /><br />
      <sub><b>黑胶唱机 + 「氛围工坊」</b>：5 套独立全景播放页、极光着色器与封面动态取色</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/player-cassette-fx.webp" alt="Hi-Fi 磁带机、晴空背景与毛玻璃输出音效浮层" /><br />
      <sub><b>Hi-Fi 磁带机 + 「输出音效」</b>：7 档一键音效预设、实时频道调音与 EBU R128 响度均衡</sub>
    </td>
  </tr>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/ts-native-bot-profile.webp" alt="原生 TeamSpeak 客户端中的 TSBot 音乐机器人" /><br />
      <sub><b>原生 TeamSpeak 3 / 6 实景</b>：独立 Rust 直连、动态封面头像、人声闪避与无人自动暂停</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/v1.2-live/ts-native-channel-chat.webp" alt="原生 TeamSpeak 频道聊天直接发送点歌指令" /><br />
      <sub><b>频道聊天与 Discord 双栖</b>：Web 可视化自定义指令、Discord 原生斜杠命令与交互式 Embed 卡片</sub>
    </td>
  </tr>
</table>

<details>
<summary>🖼️ 查看更多实机截图（多源聚合搜索 / 混合队列 / 16 套主题 / Web 向导 / WebSpeak 插件 / 移动端）</summary>

<br />

<table>
  <tr>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-search-bilibili.webp" alt="B 站多 P、合集与收藏夹搜索" /><br />
      <sub><b>B 站搜索 · 分P / 合集 / 收藏夹</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-queue.webp" alt="跨平台混合播放队列" /><br />
      <sub><b>跨平台混合队列 · 实时播控</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/console-themes-sunset.webp" alt="16 套 WCAG 高对比度主题商店" /><br />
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
      <sub><b>全 Web 配置 · 3 步新手向导与试音</b></sub>
    </td>
    <td width="33.3%" align="center">
      <img src="docs/screenshots/v1.2-live/ts3-webspeak-live.webp" alt="WebSpeak 客户端内嵌插件实景" /><br />
      <sub><b>WebSpeak 客户端内嵌插件</b></sub>
    </td>
  </tr>
</table>

<div align="center">
  <br />
  <img src="docs/screenshots/v1.2/player-mobile.png" width="260" alt="TSBot 移动端全景播放页" />
</div>

</details>

---

## 核心亮点

- **双平台原生语音引擎** — 独立 Rust 语音服务原生直连 **TeamSpeak 3 / 6**（免旧 C++ SDK），内置人声闪避、自动响度均衡、频道无人暂停、动态专辑封面头像与 TS6 在线等级；可选 **Discord 语音驱动** 原生支持强制 **DAVE E2EE**、`/slash` 斜杠指令与原地刷新 Embed 播控卡片。
- **10+ 音源一站聚合** — **QQ 音乐**（扫码 24h 自动续期）、**酷狗直连**（KRC 歌词）、**B 站**（多 P / 合集 / 收藏夹 / AI 字幕）、**YouTube (`yt-dlp` + SponsorBlock)**、**Spotify 链接桥接**、**Jellyfin 私有库**、**直链电台**、**本地曲库** 与 **网页拖拽临时上传** 开箱即用。
- **网易云深度增强** — 一键自动对接活跃维护的 [`MFC-Creations/NeteaseCloudMusicApi`](https://github.com/MFC-Creations/NeteaseCloudMusicApi)，支持 **逐字 YRC 歌词 + 罗马音/翻译**、**云搜索 (`/cloudsearch`)**、**官方排行榜 / 每日推荐 / 私人 FM**、**臻音全景声 (`vivid`) 音质**、**海外随机国内 IP 防风控** 及 **灰歌/30 秒试听自动解灰**。
- **现代控制台体验** — 7 国语言、16 套主题、5 套全景播放页、全平台聚合搜索、WebSocket 实时同步、7 档实时音效、队列持久化与自动恢复，配合 3 步新手向导、3 秒测试音与脱敏诊断报告。
- **零门槛部署与多服管理** — 首次启动自动生成持久化加密密钥，覆盖一键脚本、单容器 All-in-One（`amd64`/`arm64`）、Docker Compose、1Panel / CasaOS / NAS 商店模板及单入口多服务器隔离部署。

---

<a id="先把机器人跑起来"></a>

## 文档与部署

> **部署教程、一键脚本、单容器 AIO、NAS 模板、网易云 API 启动、全音源配置、聊天指令、多服务器、外部 API 与常见问题，已全部整理至在线文档站：**
>
> 👉 **[进入 NeteaseTSBot 在线文档站 →](https://yichen11818.github.io/NeteaseTSBot/)** · **[免安装交互式 Demo →](https://yichen11818.github.io/NeteaseTSBot/demo/)** · 离线查阅 [HOWTOSTART.md](HOWTOSTART.md)

---

## 周边生态

- **[yichen11818/webspeak-plugin-tsbot](https://github.com/yichen11818/webspeak-plugin-tsbot)** — WebSpeak 语音客户端内嵌插件（`.wplugin`），自动同步最新版
- **[Dr1mH4X/TeamSpeakClaw](https://github.com/Dr1mH4X/TeamSpeakClaw)** — LLM 驱动的 TeamSpeak AI Agent（已完整适配全套播控动作）
- **[EchoSixHIYA/WebSpeak-client-for-TeamSpeak](https://github.com/EchoSixHIYA/WebSpeak-client-for-TeamSpeak)** — 开源浏览器 TeamSpeak 语音客户端

---

<a id="贡献者与致谢"></a>

## 贡献与致谢

欢迎通过 [CONTRIBUTING.md](CONTRIBUTING.md) 参与贡献！感谢每一位贡献者与社区伙伴：
[@yichen11818](https://github.com/yichen11818) · [@BreadAira](https://github.com/BreadAira)（[#9](https://github.com/yichen11818/NeteaseTSBot/pull/9)） · [@Marius128](https://github.com/Marius128)（[#19](https://github.com/yichen11818/NeteaseTSBot/pull/19)） · [@nitonitori](https://github.com/nitonitori)（[#22](https://github.com/yichen11818/NeteaseTSBot/pull/22), [#23](https://github.com/yichen11818/NeteaseTSBot/pull/23), [#26](https://github.com/yichen11818/NeteaseTSBot/pull/26), [#27](https://github.com/yichen11818/NeteaseTSBot/pull/27), [#29](https://github.com/yichen11818/NeteaseTSBot/pull/29), [#31](https://github.com/yichen11818/NeteaseTSBot/pull/31), [#44](https://github.com/yichen11818/NeteaseTSBot/pull/44)） · [@ZhuMengMeng666](https://github.com/ZhuMengMeng666)（[#32](https://github.com/yichen11818/NeteaseTSBot/pull/32), [#33](https://github.com/yichen11818/NeteaseTSBot/pull/33), [#34](https://github.com/yichen11818/NeteaseTSBot/pull/34), [#35](https://github.com/yichen11818/NeteaseTSBot/pull/35), [#40](https://github.com/yichen11818/NeteaseTSBot/pull/40)） · [@JCXYOZH](https://github.com/JCXYOZH)（[#43](https://github.com/yichen11818/NeteaseTSBot/pull/43)） · [@yume2017cn](https://github.com/yume2017cn) · [@Yz017](https://github.com/Yz017) · [@Ideenaster](https://github.com/Ideenaster) · [@TICK077](https://github.com/TICK077) · [@screamingshark](https://github.com/screamingshark) · [@liufeng7375-spec](https://github.com/liufeng7375-spec)。

特别致谢以下开源项目与社区：
- **[ZHANGTIANYAO1/teamspeak-music-bot](https://github.com/ZHANGTIANYAO1/teamspeak-music-bot)**（MIT）— 人声闪避、频道无人自动暂停、队列清单与重启续播、Jellyfin 适配、拖拽上传、QQ 音乐托管自动续期、短链识别与酷狗直连实现思路参考
- **[MFC-Creations/NeteaseCloudMusicApi](https://github.com/MFC-Creations/NeteaseCloudMusicApi)**（MIT）— 活跃维护的网易云音乐 Node API 服务
- **[MakcRe/KuGouMusicApi](https://github.com/MakcRe/KuGouMusicApi)**（MIT）— 酷狗客户端协议与 KRC 歌词解码参考
- **[Jellyfin](https://jellyfin.org/)** · **[Vocard](https://github.com/ChocoMeow/Vocard)** / **[muse](https://github.com/museofficial/muse)** / **[mirasaki-music-bot](https://github.com/Ariastarcos/mirasaki-music-bot)** · **[LINUX DO](https://linux.do/)**

<details>
<summary>📈 Star History</summary>

<br />

<a href="https://www.star-history.com/#yichen11818/NeteaseTSBot&Date">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=yichen11818/NeteaseTSBot&type=Date&theme=dark" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=yichen11818/NeteaseTSBot&type=Date" />
   <img alt="Star History Chart" src="https://api.star-history.com/svg?repos=yichen11818/NeteaseTSBot&type=Date" />
 </picture>
</a>

</details>

基于 [MIT License](LICENSE) 开源。

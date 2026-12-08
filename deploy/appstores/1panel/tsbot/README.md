# TSBot (NeteaseTSBot)

开源自托管的 **TeamSpeak 3 / 6 与 Discord 多平台音乐机器人**（MIT 协议，原生支持 `linux/amd64` 与 `linux/arm64`）。

## 核心特性

- **多音源支持**：内建 QQ 音乐、Bilibili（多 P / 合集 / 收藏夹一键导入）、`yt-dlp`（YouTube / SoundCloud / 1000+ 站点）、直链电台与本地音频库（支持同名 `.lrc` 歌词）；可选对接 `NeteaseCloudMusicApi` 使用网易云音乐。
- **全景播放页与 16 套主题**：5 套独立可切换全屏布局（经典两栏 / 居中画板 / 逐字流体 AMLL / 旋转黑胶唱机 / Hi-Fi 磁带机 VU 电平表），WebGL 动态背景 + 实时输出音效（低音 / 混响 / 声像 / 立体声宽度）。
- **全 Web 化运维**：首次登录读取 `./logs/initial-admin-password.txt`，网页内直接配置服务器地址、上传机器人头像、扫码授权并一键热重启语音服务。
- **在线体验 Demo**：<https://yichen11818.github.io/NeteaseTSBot/>

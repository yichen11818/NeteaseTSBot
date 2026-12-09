# Changelog / 更新日志

本文件汇总 TSBot（NeteaseTSBot）的主要版本发布记录，完整发行包与校验文件见 [GitHub Releases](https://github.com/yichen11818/NeteaseTSBot/releases)。

## [v1.3.1](docs/releases/v1.3.1.md) - 2026-12-09

- **修复 1Panel 应用模板内网反代解析**：在 `deploy/appstores/1panel/tsbot/` 中增加每实例独立的 `tsbot-internal` 桥接网络与 `backend` / `voice-service` 别名（与 `1panel-network` 并存），避免 Nginx `/api/` 转发失败或多实例 DNS 冲突，并补齐 10 语种表单/简介与 `.gitkeep` 目录
- **升级 CasaOS / ZimaOS v2 应用模板**：补齐 `x-casaos.id`（`io.github.yichen11818.tsbot`）与 `en_US` / `zh_CN` 字段，移除硬编码默认密钥改为纯 Python 入口首次启动自动生成并持久化 256-bit `TSBOT_COOKIE_KEY`（`/app/data/.cookie_key`，`0600`），避免 ZimaOS 二次变量插值；同步加固 `tests/test_appstore_manifests.py` 校验

## [v1.3.0](docs/releases/v1.3.0.md) - 2026-12-09

- **通用音源（`yt-dlp` / 本地音频 / 直链电台）**：新增 `backend/universal_sources.py`、`UniversalSourcePanel.vue`、聊天指令（`yt`/`ytadd`/`url`/`local`）及 Web 控制台「通用音源」设置项；支持 YouTube/SoundCloud 等千余站点搜索与歌单解析、本地音频库目录浏览与同名 `.lrc` 歌词加载（默认只读挂载 `./music:/app/music:ro` + 严格路径越界防护）、HTTP/HTTPS 直链与电台流（默认 SSRF 内网/回环拦截）
- **Discord 语音驱动（DAVE E2EE）**：新增独立 `discord_voice/` 服务、`Dockerfile.discord-voice` 与 `docker-compose.discord.yml` 覆盖配置，完整复用 `proto/voice.proto` gRPC 契约与 FFmpeg 实时输出音效，基于 `discord.py >= 2.7` + `davey` 适配 Discord 强制端到端语音加密，支持 `!join` / `!leave` 跟随频道与 `voice-service.json` 热重载；纳入 `docker-publish.yml` 双架构镜像发布
- **Web UI 完整中英双语国际化（i18n）**：新增 `web/src/i18n/`（支持 `?lang=en|zh`、浏览器语言自动识别、`localStorage` 持久化与顶栏/登录页/全屏播放页一键切换），覆盖全部视图、组件、16 套主题、5 套全景播放布局、氛围工坊、设置项与在线 Demo
- **NAS / 面板应用商店包**：新增 `deploy/appstores/`（1Panel 官方规范包 + `logo.png`、CasaOS / ZimaOS 双语 `x-casaos` Compose、Unraid Compose Manager、飞牛 fnOS / 绿联 / 群晖通用粘贴即用 Compose）及自动化校验测试
- 修复全屏播放页与控制台底部「输出音效」悬浮窗的层级堆叠与紧凑视口高度布局（[PR #41](https://github.com/yichen11818/NeteaseTSBot/pull/41)）
- 新增 1280×640 自定义 GitHub Social Preview 与在线 Demo Open Graph / Twitter Card 元标签
- 中英文 README 换入无横幅实机 WebP 截图（含原生 TeamSpeak 客户端实景与 B 站搜索），新增 Docker Pulls 徽章、传统方案对比表与 Star History；修复 `binaryify/netease_cloud_music_api` 镜像名拼写及 `HOWTOSTART.md` GHCR namespace 说明
- `docker-compose.prebuilt.yml` 新增 `restart: unless-stopped`、`json-file` 日志轮转与可选 `--profile netease` 内置 `ncm-api` 服务
- `docker-publish.yml` 升级为 `linux/amd64` + `linux/arm64` 多架构发布（`v1.3.0` 起首个双架构正式版本），并自动同步 Docker Hub 仓库简介
- 补齐 `SECURITY.md`、`CODE_OF_CONDUCT.md`、`CHANGELOG.md`，清理根目录空壳 `package-lock.json`

## [v1.2.0](docs/releases/v1.2.0.md) - 2026-12-05

- **主题系统与品牌图标**：8 浅 8 深共 16 套 WCAG 对比度校验主题、自适应 4 柱声波 `BrandLogo`、3 列缩略预览主题商店
- **全景播放页与氛围工坊**：5 套可切换布局（经典两栏 / 居中画板 / 逐字流体 AMLL / 黑胶唱机 / Hi-Fi 磁带机）、4 种 WebGL/Canvas 动态背景、24 组原创配色预设、OKLab 封面自动取色、全中文调参面板
- **播控与输出音效**：四态播控单键循环、鼠标滚轮精细调音量与数字滚动动画、毛玻璃实时「输出音效」浮层与 `audio_fx_admin_only` 权限锁定

## [v1.1.0](docs/releases/v1.1.0.md) - 2026-12-02

- **B 站深度适配**：多 P 选集、UGC 合集与公开收藏夹批量导入（单次最多 100 条）、WBI 签名与风控回退、最高音质择优、三段字幕回退
- **播放模式对齐**：顺序 / 随机 / 列表循环 / 单曲循环行为与队列状态统一

## [v1.0.0](docs/releases/v1.0.0.md) - 2026-11-16

- **多服务器独立播放**：单 Compose 项目、单 Web 入口管理多台独立 TSBot 实例，支持个人网易云 Cookie 隔离、健康检查、重启策略与日志轮转
- **三服务正式发行**：提供 Docker Hub / GHCR 预构建镜像与 `linux-amd64` 发行归档包

## Early Releases / 早期版本

- **v0.8.0** (2026-10-21) — 在线体验 Demo 与系统设置优化
- **v0.7.1** (2026-10-14) — 播放循环与控制稳定性修复
- **v0.7.0** (2026-08-04) — Web 配置中心与 TeamSpeak 播放列表指令
- **v0.6.2** (2026-07-25) — 部署与稳定性修复
- **v0.6.1** (2026-04-12) — B 站歌词与夜间模式
- **v0.6.0** (2026-04-09) — Bilibili 音频支持
- **v0.5.1** (2026-04-06) — 维护修复
- **v0.5.0** (2026-03-27) — External API (`/external/*`) 与 Token 鉴权
- **v0.4.1 / v0.4.0 / v0.3.0** (2026-03-17) — 功能迭代与接口完善
- **v0.2.0** (2026-03-09) — Windows 启动支持与 TS6 语音服务改进
- **v0.1.0** (2026-03-08) — 首个公开版本

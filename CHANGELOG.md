# Changelog / 更新日志

本文件汇总 TSBot（NeteaseTSBot）的主要版本发布记录，完整发行包与校验文件见 [GitHub Releases](https://github.com/yichen11818/NeteaseTSBot/releases)。

## [Unreleased]

- 修复全屏播放页与控制台底部「输出音效」悬浮窗的层级堆叠与紧凑视口高度布局（[PR #41](https://github.com/yichen11818/NeteaseTSBot/pull/41)）
- 新增 1280×640 自定义 GitHub Social Preview 与在线 Demo Open Graph / Twitter Card 元标签
- 中英文 README 换入无横幅实机 WebP 截图（含原生 TeamSpeak 客户端实景与 B 站搜索），新增 Docker Pulls 徽章、传统方案对比表与 Star History；修复 `binaryify/netease_cloud_music_api` 镜像名拼写及 `HOWTOSTART.md` GHCR namespace 说明
- `docker-compose.prebuilt.yml` 新增 `restart: unless-stopped`、`json-file` 日志轮转与可选 `--profile netease` 内置 `ncm-api` 服务
- `docker-publish.yml` 升级为 `linux/amd64` + `linux/arm64` 多架构发布，并自动同步 Docker Hub 仓库简介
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

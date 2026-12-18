# 5 分钟快速上手

本指南帮助新手在 **5 分钟内** 把 NeteaseTSBot 部署上线、连接 TeamSpeak（或 Discord）并放出第一首歌。

## 先了解 3 件最重要的事

1. **所有运行参数都在 Web 控制台里配置**  
   你不需要去手改几十个环境变量。部署启动后打开浏览器 `http://<服务器IP>:8080`，即可图形化填写 TeamSpeak 服务器地址、频道、Discord Bot Token、网易云/QQ/B站登录以及聊天指令。
2. **绝大多数音源开箱即用，只有网易云需要外置 API 容器**  
   - **无需额外服务**：QQ 音乐、酷狗直连、B 站、YouTube (`yt-dlp`)、Spotify 链接桥接、Jellyfin、直链电台、本地音频库。
   - **需要网易云 API**：网易云音乐（本仓库已集成 `--profile netease` 一键启动与自动对接，详见 [网易云 API 一键启动](/config/netease-api)）。
3. **加密密钥自动生成并持久化**  
   如果你没有手动配置 `TSBOT_COOKIE_KEY`，后端首次启动会自动生成 256-bit 随机密钥并保存到 `./data/.cookie_key`（权限 `0600`），重启或升级时自动复用，不会丢失已保存的凭据。

## 选择最适合你的部署方式（各版本区别对比）

第一次接触可能会被 **Windows 全功能版 / 轻量版、Docker 单容器 AIO / Compose 分离式、Linux 预编译包** 绕晕。先看下面的 **3 秒选型指南**，再对照详细区别表即可快速拍板。

### 3 秒怎么选？

- **Windows 电脑双击即用、不想装 Docker** → 选 **[Windows 全功能一键包 (`windows-x64-full.zip`)](/guide/windows-portable)**（不用网易云或已有远程网易云 API，则选更小巧的 **Windows 轻量版 `windows-x64-portable.zip`**）。
- **Linux VPS / NAS / 树莓派，想一条命令一把梭 + 网页里热增删多台机器人** → 选 **[Docker 单容器 AIO](/guide/docker)**（`neteasetsbot-aio`，仅暴露一个 `8080` 端口）。
- **Linux 服务器，想要服务解耦、独立查日志、带自动备份升级脚本** → 选 **[一键脚本 / Docker Compose 分离式](/guide/install-script)**（`install.sh` 默认标准模式）。
- **没有 Docker 的低配 Linux / ARM 裸机** → 选 **[Linux 预编译裸机包 (`amd64` / `arm64`)](/guide/windows-portable)**。
- **1Panel / CasaOS / 飞牛 / 群晖 / Unraid 面板用户** → 选 **[NAS 应用商店模板](/guide/nas)**。
- **二次开发 / 修改源码调试** → 选 **[源码安装与开发](/guide/source)**。

### 各部署方式与发行版本详细对比

| 部署方式 / 版本 | 适用平台与前置依赖 | 内置网易云 API | 语音平台支持 | Web 热增删多机器人 | 端口与运行形态 | 升级与迁移方式 | 入口 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Windows 全功能一键包**<br>`windows-x64-full.zip` | Windows 10/11 (64 位)<br>**零依赖**（免 Docker / Python / Node / FFmpeg） | ✅ **开箱内置**<br>自带便携 Node 22，自动启动 `127.0.0.1:3000` 并对接 | ✅ TS3 / TS6 & Discord (DAVE E2EE) | ✅ **支持**<br>Web 界面直接新增/启停 | 单端口 `8080`，支持端口冲突自动避让，双击 `启动TSBot.bat` | Web **一键迁移包 (.zip)** 或保留 `data/`、`logs/` | [Windows 一键包](/guide/windows-portable) |
| **Windows 轻量一键包**<br>`windows-x64-portable.zip` | Windows 10/11 (64 位)<br>**零依赖**（免 Docker / Python / FFmpeg） | ❌ **不内置**<br>体积更小、内存更低（QQ / 酷狗 / B 站 / YouTube 等免配置，可外接远程网易云 API） | ✅ TS3 / TS6 & Discord (DAVE E2EE) | ✅ **支持**<br>Web 界面直接新增/启停 | 单端口 `8080`，支持端口冲突自动避让，双击 `启动TSBot.bat` | 同上（Web 一键迁移或保留 `data/`、`logs/`） | [Windows 一键包](/guide/windows-portable) |
| **Docker 单容器 AIO**<br>`neteasetsbot-aio` | Linux / macOS / Windows / NAS (`amd64` & `arm64`)<br>仅需 Docker（免 Compose） | ⚙️ **按开关内置**<br>设 `-e TSBOT_ENABLE_NCM_API=true` 同容器拉起并自动对接 | ✅ TS3 / TS6 & Discord (DAVE E2EE)<br>同一镜像内置双引擎 | ✅ **支持**<br>原生内置多机器人托管，免改 Compose | **单容器一把梭**，仅暴露 `8080` 一个端口 | 拉取新版镜像重建容器（数据保存在挂载卷） | [Docker 方案 C](/guide/docker) |
| **Docker Compose 分离式**<br>`install.sh` / `prebuilt.yml` | Linux / macOS / Windows (`amd64` & `arm64`)<br>Docker + Compose v2 | ⚙️ **按 Profile 拉起**<br>加 `--profile netease` 启动独立内网 `ncm-api` 容器 | ✅ TS3 / TS6 & Discord (DAVE E2EE)<br>叠加 `docker-compose.discord.yml` | 🧩 编排扩展<br>多台独立服务器见 [多服务器指南](/guide/multi-server) | `web` / `backend` / `voice` / `ncm-api` 独立容器，易隔离、好查日志 | 运行 `./update.sh`（升级前自动备份 DB）或 `compose pull` | [一键脚本](/guide/install-script) · [Compose](/guide/docker) |
| **Linux 预编译裸机包**<br>`linux-amd64 / arm64.tar.gz` | Linux 裸机 / 树莓派 / ARM VPS<br>需系统安装 Python 3.11+ 与 FFmpeg（免 Docker / Rust / Node） | ❌ **不内置**<br>可外接远程网易云 API 或搭配 `deploy/ncm-api` | ✅ TS3 / TS6 原生内置<br>（Discord 需在 `.venv` 安装 `discord_voice/requirements.txt`） | ✅ **支持**<br>内置单机多机器人托管 | 无容器开销，解压即带原生 `voice-service` 与 `web/dist`，单端口 `./start.sh` | Web 一键迁移或保留 `data/` 覆盖新版 | [发行包下载](/guide/windows-portable) |
| **NAS 应用商店模板**<br>`deploy-bundle.zip` / `appstore/` | 1Panel / CasaOS / 飞牛 fnOS / 群晖 / Unraid<br>面板自带 Docker | ⚙️ **按模板选项开启**<br>免手写配置 | ✅ 视所选模板支持 TS3 / TS6 / Discord | 选用 AIO 模板时原生支持 | 免 `git clone`，图形化填写参数即部署 | 在 NAS 面板内拉取新版镜像更新 | [NAS 与面板](/guide/nas) |
| **源码编译部署**<br>`git clone` | Linux / macOS / Windows<br>Python 3.11+、Node 20+、Rust、FFmpeg | ⚙️ 需单独启动<br>详见 [网易云 API 指南](/config/netease-api) | ✅ TS3 / TS6 & Discord 全支持 | ✅ 支持（单机模式或 `multi_server.py`） | 本地编译前端与 Rust 语音引擎，适合二次开发与调试 | `git pull` 后重新构建 | [源码安装](/guide/source) |

::: tip 新手最常纠结的两组区别
1. **Windows 全功能版 (`full.zip`) vs 轻量版 (`portable.zip`)**：功能与体验几乎完全一致（都零依赖、都支持 TS3/TS6 & Discord 与 Web 多机器人），**唯一区别在于 `full.zip` 额外打包了便携 Node.js 22 和本地网易云 API**，解压双击就能直接播网易云；如果你主要听 QQ 音乐 / 酷狗 / B 站 / YouTube，或已经有远程网易云 API，选 `portable.zip` 体积更小、内存更省。
2. **Docker 单容器 AIO vs Docker Compose 分离式**：**AIO** 把 Web、后端、双语音引擎和可选网易云 API 整合在一个容器里，一条 `docker run` 就能跑，且原生支持 **Web 页面热增删多台机器人**；**Compose 分离式**把每个服务拆成独立容器，更适合习惯编排管理、想按服务看日志或独立限制内存的进阶用户。
:::

## 三步完成首播

### 第 1 步：一键启动服务

在 Linux / macOS 服务器上运行：

```bash
curl -fsSL https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.sh | bash
```

或在 Windows PowerShell 中运行：

```powershell
irm https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.ps1 | iex
```

向导会自动检测 Docker、询问语音平台（TeamSpeak 或 Discord）、是否同时启动网易云 API 容器以及镜像源（Docker Hub / GHCR / 国内加速域名），启动完成后直接打印 Web 地址与首次登录密码。

### 第 2 步：登录 Web 控制台并改密

1. 浏览器访问 `http://<你的服务器IP>:8080`。
2. 点击右上角 **管理员登录**，用户名填 `admin`，密码填安装脚本打印出的初始密码（或查看部署目录下的 `logs/initial-admin-password.txt`）。
3. 按提示修改成你自己的管理员密码（改密成功后初始密码文件会自动删除）。

### 第 3 步：连接语音频道并试播

- **TeamSpeak 用户**：进入 **系统配置 → TeamSpeak 连接**，填入服务器地址（IP 或域名）、语音端口（默认 `9987`）、机器人昵称（如 `Yumi TSBot`），如有服务器密码或目标频道密码一并填写 → 点击 **应用并检查**。
- **Discord 用户**：进入 **系统配置 → Discord 语音驱动**，填入 Discord Bot Token（需在开发者后台开启 `Message Content Intent`）→ 点击 **应用并检查**。

等待右侧状态灯变为绿色（已连接）后，切到 **搜索** 页输入任意歌名点击播放，或在语音频道聊天栏发送 `!play 晴天` 即可听到音乐！

## 接下来推荐阅读

- [网易云 API 仓库与一键启动](/config/netease-api) — 了解上游仓库、自动对接、代理避坑与风控处理
- [全音源支持与音质配置](/config/sources) — 配置 QQ 音乐扫码托管续期、酷狗、B 站、YouTube、Jellyfin 等
- [常见问题与排错](/faq/) — 忘记密码、连不上 TS、海外 VPS 风控等一站解决

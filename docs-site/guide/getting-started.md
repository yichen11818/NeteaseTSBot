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

## 选择最适合你的部署方式

| 部署场景 | 推荐方式 | 难度 | 入口 |
| --- | --- | --- | --- |
| Linux VPS / 云服务器 / macOS | 一键安装脚本 `install.sh` | ⭐ 最简单 | [一键脚本部署](/guide/install-script) |
| Windows 10/11（免 Docker 双击即用） | Windows 绿色一键包（标准版 / 含网易云全功能版） | ⭐ 最简单 | [Windows 绿色一键包](/guide/windows-portable) |
| Windows 10/11（已装 Docker Desktop） | PowerShell 脚本 `install.ps1` | ⭐ 最简单 | [一键脚本部署](/guide/install-script) |
| 已有 Docker 环境、想手动掌控 Compose | `docker-compose.prebuilt.yml` | ⭐⭐ 简单 | [Docker Compose 部署](/guide/docker) |
| 1Panel / CasaOS / 飞牛 fnOS / 群晖 / Unraid | 应用商店模板或零 clone Compose | ⭐ 简单 | [NAS 与面板部署](/guide/nas) |
| 二次开发 / 无 Docker 环境 | Python + Node + Rust 源码编译 | ⭐⭐⭐ 进阶 | [源码安装与开发](/guide/source) |
| 一套 Web 管理多台 TeamSpeak 服务器 | `servers.json` + `multi_server.py` | ⭐⭐⭐ 进阶 | [多服务器统一管理](/guide/multi-server) |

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

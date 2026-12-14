# 一键脚本部署（推荐）

面向新手的最快部署路径，全程自动检测环境、生成随机加密密钥、可选自动拉起并对接网易云 API 容器，并附带安全升级脚本。

## Linux / macOS（`install.sh`）

### 交互式一键安装

```bash
curl -fsSL https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.sh | bash
```

脚本会依次引导完成：
1. **环境预检**：检测 `docker`、`docker compose`（v2）、Docker 守护进程权限，以及 `8080` / `8009` 端口是否被占用。
2. **安装目录**：默认 `./neteasetsbot`（若当前目录已有 `docker-compose.prebuilt.yml` 则直接使用当前目录）。
3. **语音驱动**：`1) TeamSpeak 3/6` 或 `2) Discord (DAVE E2EE)`。
4. **网易云音乐 API**：询问是否同时拉起 `moefurina/neteasecloudmusicapi:latest` 容器，选择「是」后会自动写入 `TSBOT_NETEASE_API_BASE=http://ncm-api:3000/` 并随栈启动。
5. **镜像源选择**：支持 Docker Hub（`docker.io/yumi118`）、GHCR（`ghcr.io/yichen11818`）或自定义国内 Docker Hub 镜像加速域名（如 `docker.1ms.run`）。
6. **自动启动并打印凭据**：等待后端 `/health` 就绪后，直接展示 Web 访问地址与 `logs/initial-admin-password.txt` 里的初始密码。

### 非交互式参数（适合自动化 / 云主机脚本）

```bash
curl -fsSL https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.sh | bash -s -- \
  --yes \
  --dir /opt/neteasetsbot \
  --driver teamspeak \
  --with-netease \
  --registry dockerhub
```

| 参数 | 说明 |
| --- | --- |
| `--dir <path>` | 指定部署目录（默认 `./neteasetsbot`） |
| `--driver <teamspeak\|discord>` | 指定语音驱动（默认 `teamspeak`） |
| `--with-netease` / `--without-netease` | 是否同时启动网易云 API 容器 |
| `--registry <dockerhub\|ghcr\|镜像域名>` | 镜像仓库或国内加速域名 |
| `--tag <version>` | 锁定特定镜像标签（默认 `latest`，如 `v1.4.1`） |
| `--yes` / `--non-interactive` | 跳过交互确认 |
| `--no-start` | 仅下载 Compose 与生成 `tsbot.env`，暂不启动容器 |

::: tip 国内服务器下载脚本较慢？
可通过环境变量 `TSBOT_GITHUB_RAW_BASE` 替换 GitHub Raw 镜像地址，例如：
```bash
TSBOT_GITHUB_RAW_BASE="https://ghfast.top/https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main" \
  curl -fsSL https://ghfast.top/https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.sh | bash
```
:::

---

## Windows PowerShell（`install.ps1`）

需先安装并启动 [Docker Desktop for Windows](https://docs.docker.com/desktop/install/windows-install/)。

### 交互式一键安装

打开 **PowerShell** 执行：

```powershell
irm https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.ps1 | iex
```

### 非交互式调用（克隆仓库或下载脚本后）

```powershell
.\scripts\install.ps1 -InstallDir .\neteasetsbot -Driver teamspeak -WithNetease $true -Registry dockerhub -NonInteractive
```

---

## 一键安全升级（`update.sh`）

使用 `install.sh` 部署后，安装目录内会自动附带 `./update.sh`（也可从仓库 `scripts/update.sh` 直接执行）：

```bash
cd /opt/neteasetsbot
./update.sh
```

`update.sh` 会自动完成以下安全动作：
1. 读取 `.tsbot-install.conf` 记住你原本选择的驱动（TeamSpeak/Discord）与是否启用了 `--profile netease`。
2. 升级前自动把 `./data/tsbot.db` 备份到 `./data/backups/tsbot.db.<时间戳>.bak`（可用 `--skip-backup` 跳过）。
3. 保留原有的 `tsbot.env`、`data/`、`logs/`、`music/`，**绝不覆盖加密密钥或数据库**。
4. 拉取最新镜像、重建容器并检查后端 `/health` 是否恢复正常。

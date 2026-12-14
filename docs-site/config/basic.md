# 首次登录与基础设置

部署启动后，几乎所有运行配置都在 Web 控制台完成，无需反复改环境变量或手动重启容器。

## 1. 获取初始管理员密码

首次启动时，后端会为默认管理员 `admin` 生成随机一次性密码，同时输出到：

- 文件：`./logs/initial-admin-password.txt`
- 日志：`docker compose -f docker-compose.prebuilt.yml logs backend | grep 初始密码`

::: code-group

```bash [Linux / macOS 查看密码]
cat ./logs/initial-admin-password.txt
```

```powershell [Windows PowerShell 查看密码]
Get-Content .\logs\initial-admin-password.txt
```

:::

首次登录后系统会**强制要求修改密码**，修改成功后 `initial-admin-password.txt` 会自动删除。

::: tip 忘记管理员密码怎么办？
在宿主机执行密码重置命令（重置后重新生成一次性密码或按提示设置新密码）：
```bash
# Docker 部署
docker compose -f docker-compose.prebuilt.yml exec backend python -m backend.admin_cli reset-password

# 源码部署
backend/.venv/bin/python -m backend.admin_cli reset-password
```
:::

## 2. 加密密钥（`TSBOT_COOKIE_KEY`）自动持久化机制

数据库中保存的平台 Cookie、TeamSpeak 服务器/频道密码、Discord Bot Token、Jellyfin 凭据、API Token 等敏感项均使用 Fernet 对称加密存储。

- **新部署免手填**：如果未在 `tsbot.env` 中配置 `TSBOT_COOKIE_KEY`（或保留默认占位符），后端首次启动会自动生成 256-bit 随机十六进制密钥，写入 `./data/.cookie_key`（权限 `0600`）并在后续重启中自动加载。
- **已有部署升级安全**：请务必保留原有的 `tsbot.env` 与 `./data/`（包含 `tsbot.db` 与 `.cookie_key`），**切勿随意更换已有数据库的加密密钥**，否则旧密文无法解密。

## 3. 连接 TeamSpeak 3 / 6 服务器

打开 Web 控制台 **系统配置 → TeamSpeak 连接**：

| 字段 | 填写说明 |
| --- | --- |
| TeamSpeak 服务器 | 服务器 IP 或域名（不带端口，如 `ts.example.com`） |
| TeamSpeak 端口 | 语音 UDP 端口，默认 `9987` |
| 机器人昵称 | 机器人在频道内显示的名称，例如 `Yumi TSBot` |
| 服务器密码 | 服务器有密码时填写，无则留空 |
| 频道 ID / 频道路径 | 指定启动后自动进入的频道（二选一，如 `音乐区/点歌房` 或直接填数字频道 ID） |
| 频道密码 | 目标频道有密码时填写 |
| Identity 文件 | 机器人身份凭据路径，默认 `./logs/identity.json`（首次连接自动生成，可用于在 TS 中给机器人授予固定服务器组权限） |

::: info 「保存配置」与「应用并检查」的区别
- **保存配置**：仅把修改写入数据库，暂不重启语音进程。
- **应用并检查**：立即写入共享配置 `logs/voice-service.json`，触发 `voice-service` 优雅重连，并自动运行一次全链路连接诊断。
:::

## 4. 连接 Discord 服务器（需搭配 `docker-compose.discord.yml`）

如果你使用 Discord 语音驱动启动容器，请在 **系统配置 → Discord 语音驱动** 填写：

1. 前往 [Discord Developer Portal](https://discord.com/developers/applications) 创建 Application → **Bot**。
2. 在 **Privileged Gateway Intents** 中开启 **`MESSAGE CONTENT INTENT`**（用于识别 `!play` 等聊天指令）。
3. 复制 Bot Token 填入 Web 控制台的 **Discord Bot Token**。
4. 通过 OAuth2 URL Generator 勾选 `bot` 与 `applications.commands`，授予语音连接、发言、发消息与 Embed 权限后邀请机器人进服。
5. 点击 **应用并检查**，在语音频道对应文字频道发送 `/play 晴天` 或 `!join` 即可开始使用。

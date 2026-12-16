# 常见问题与排错速查手册

按新手部署和使用过程中最常遇到的问题归类整理，按表排查即可快速定位。

## 部署与启动类

### 1. 找不到初始密码，或忘记了管理员密码怎么办？

- **首次启动**：初始密码保存在部署目录的 `./logs/initial-admin-password.txt`，同时打印在后端日志中（`docker compose -f docker-compose.prebuilt.yml logs backend | grep 初始密码`）。首次改密成功后该文件会自动删除。
- **忘记密码**：在部署目录执行重置命令：
  ```bash
  # Docker 部署
  docker compose -f docker-compose.prebuilt.yml exec backend python -m backend.admin_cli reset-password

  # 源码部署
  backend/.venv/bin/python -m backend.admin_cli reset-password
  ```

### 2. 启动后报端口 `8080` 或 `8009` 已被占用？

- **Windows / Linux 绿色一键包**：启动器已内置**端口冲突自动避让**，检测到 `8080`、`8009`、`50051` 或 `3000` 被占用时会自动顺延至空闲端口并打印实际访问地址。
- **Docker 部署**：检查宿主机已有服务（`ss -tlnp | grep -E '8080|8009'`），或编辑 `docker-compose.prebuilt.yml` 中 `web` 的端口映射（如改为 `"18080:8080"`），然后重新执行 `docker compose -f docker-compose.prebuilt.yml up -d`。

### 3. Docker 拉取镜像很慢或超时？

- 切换至 GHCR：`TSBOT_IMAGE_REGISTRY=ghcr.io TSBOT_IMAGE_NAMESPACE=yichen11818`
- 或使用国内 Docker Hub 镜像加速域名：`TSBOT_IMAGE_REGISTRY=docker.1ms.run TSBOT_IMAGE_NAMESPACE=yumi118`
- 使用 `scripts/install.sh` / `scripts/install.ps1` 时可直接交互选择加速源。

### 4. 升级后提示「无法读取配置 / 解密失败」，或如何跨设备迁移？

这是因为更换或丢失了原来的加密密钥（`TSBOT_COOKIE_KEY` 或 `./data/.cookie_key`）。  
**解决方法**：
- **推荐跨设备迁移方式**：在旧环境 Web 控制台进入 **设置 → 备份迁移与更新**，勾选「包含敏感凭证与加密密钥」一键导出 `.zip` 迁移包（支持单机与多机器人全量导出），在新环境（Windows 绿色包 ↔ NAS / Docker 均可）同页面上传校验并恢复，恢复前会自动留存快照。
- **手动恢复密钥**：恢复升级前备份的 `tsbot.env` 中的 `TSBOT_COOKIE_KEY`（或 `./data/.cookie_key`），重启容器即可恢复读取。推荐使用 `./update.sh` 升级，它会自动保留原配置并备份数据库。

---

## 语音连接类（TeamSpeak & Discord）

### 5. Web 控制台打开正常，但机器人连不上 TeamSpeak 服务器？

先进入网页 **设置 → 连接诊断与试音** 点击 **重新检查**，系统会自动检测 Docker `127.0.0.1` 误填、DNS 解析、Voice 服务与网易云状态并给出编号式**中文一键排查清单**。常见原因如下：
1. **地址与端口**：确认填写的是服务器 IP/域名和 **UDP 语音端口**（默认 `9987`，不要填 `10011` ServerQuery 端口）。
2. **服务器/频道密码**：确认是否需要填写服务器密码或目标频道密码。
3. **点击「应用并检查」**：仅点「保存配置」不会重启语音进程，必须点击 **应用并检查** 让 `voice-service` 生效。
4. **查看日志**：执行 `docker compose -f docker-compose.prebuilt.yml logs --tail=100 voice-service` 查看具体握手报错（如安全等级不足、频道满员、被封禁等）。

### 6. Discord 机器人在线但收不到 `!play` 指令或进不了语音频道？

1. 确认在 [Discord Developer Portal](https://discord.com/developers/applications) 开启了 **`MESSAGE CONTENT INTENT`**。
2. 确认启动时叠加了 `-f docker-compose.discord.yml`（默认 `docker-compose.prebuilt.yml` 启动的是 TeamSpeak Rust 引擎）。
3. 确认机器人在目标语音频道拥有 **连接（Connect）** 和 **说话（Speak）** 权限；可先尝试原生斜杠命令 `/join` 与 `/play`。

---

## 音乐源与播放类

### 7. 网易云音乐搜索失败、提示 API 不可达或报 `-462` 风控？

1. **检查是否启动了 `ncm-api`**：使用 Docker 时需加上 `--profile netease`，或独立运行 `deploy/ncm-api/docker-compose.yml`。
2. **检查地址是否误填 `127.0.0.1`**：Docker 环境下同栈请填 `http://ncm-api:3000/`（默认会自动探测），宿主机运行请填 `http://host.docker.internal:3000/`。
3. **代理冲突**：确认 `ncm-api` 容器清空了 `http_proxy` / `https_proxy` 等环境变量（本仓库模板已默认清空）。
4. **海外 VPS 风控**：海外机房 IP 访问网易云容易触发 `-462`，建议把 `ncm-api` 单独部署在中国大陆网络/NAS 上并在 Web 扫码登录网易云账号。详情见 [网易云 API 专页](/config/netease-api)。

### 8. YouTube (`yt-dlp`) 提示需要验证 / 429 Too Many Requests？

海外数据中心 IP 常被 YouTube 要求人机验证。进入 Web **系统配置 → 通用音源**：
- 从浏览器导出 Netscape 格式的 `cookies.txt` 粘贴到 **yt-dlp Cookies 内容**（加密存储），或配置 **yt-dlp 代理地址**。

### 9. 歌曲明明在队列里，为什么一直提示播放失败或只有 30 秒试听？

- **30 秒试听**：未登录对应平台 VIP 账号时，网易云 / QQ 音乐 / 酷狗的 VIP 曲目仅返回试听片段。请在 **系统配置 → 音乐会员登录** 扫码登录。
- **QQ 音乐过几天失效**：手动粘贴 Cookie 容易过期，请改用网页 **QQ 音乐扫码登录**，系统会开启每 24 小时自动续期。

### 10. 还是没解决？如何高效反馈 Issue

提交 [GitHub Issue](https://github.com/yichen11818/NeteaseTSBot/issues/new/choose) 时请附上：
1. 部署方式（一键脚本 / Docker / 1Panel / CasaOS / 源码）与镜像版本号；
2. 脱敏后的后端和语音日志片段（`docker compose logs --tail=100 backend voice-service`，注意去掉 Cookie、Token 和密码）；
3. 复现步骤与具体音源名称。

# Windows 绿色免安装一键包与发行包下载

不想装 Docker Desktop、不想折腾 Python / Node / Rust / FFmpeg？直接下载 **Windows 绿色免安装一键包**，解压双击 **`启动TSBot.bat`** 即可在几秒内打开 Web 控制台并连入 TeamSpeak / Discord。

## GitHub Releases 下载与包选型

前往 **[GitHub Releases 最新版本](https://github.com/yichen11818/NeteaseTSBot/releases/latest)**，按需选择对应发行包：

| 发行包文件名 | 适用平台 | 包含内容与特点 |
| --- | --- | --- |
| `tsbot-v*-windows-x64-full.zip` | **Windows 10/11 (64 位) · 全功能推荐** | 内置 `voice-service.exe` + `ffmpeg.exe` + 嵌入式 Python 3.11 + **便携 Node.js 22 与网易云 API（`@mf-creations/neteasecloudmusicapi`）** + Web 前端；**零依赖**，解压双击即用，网易云自动对接 `127.0.0.1:3000` |
| `tsbot-v*-windows-x64-portable.zip` | **Windows 10/11 (64 位) · 标准轻量版** | 内置 `voice-service.exe` + `ffmpeg.exe` + 嵌入式 Python 3.11 + Web 前端；体积更小，不含内置网易云 API（QQ / 酷狗 / B 站 / YouTube / Spotify / Jellyfin / 本地库开箱即用，也可外接远程网易云 API） |
| `tsbot-v*-linux-amd64.tar.gz` | **Linux x86_64 裸机** | 内置原生 `bin/voice-service` + 预构建 `web/dist` + 单端口 `./start.sh`（自动建 venv，免 Nginx / Node / Rust） |
| `tsbot-v*-linux-arm64.tar.gz` | **Linux ARM64 裸机** | 适用于树莓派、飞牛、群晖、甲骨文 ARM 等 `aarch64` 设备 |
| `tsbot-v*-deploy-bundle.zip` | **Docker / NAS 轻量部署** | 免 `git clone`，仅含 Compose、一键安装/升级脚本、NAS 商店模板与 `deploy/ncm-api` |
| `SHA256SUMS.txt` | **全平台校验** | 全部发行包的 SHA-256 校验值 |

## Windows 绿色一键包 3 步上手

1. **解压压缩包**  
   下载 `windows-x64-full.zip`（推荐）或 `windows-x64-portable.zip`，完整解压到本地目录（例如 `D:\TSBot\`）。
2. **双击运行 `启动TSBot.bat`**  
   - 程序会自动以单端口 `8080` 启动后端与 Web 控制台、拉起 `voice-service.exe`（全功能版同时在 `127.0.0.1:3000` 启动内置网易云 API），并自动弹出浏览器打开 `http://127.0.0.1:8080`。
   - 首次登录管理员账号为 `admin`，随机初始密码会直接打印在命令行窗口中，并同步写入 `logs\initial-admin-password.txt`（首次改密后自动删除）。
3. **完成 3 步新手向导并试音**  
   在网页填写 TeamSpeak 服务器地址与频道（或切换为 Discord 驱动），点击 **应用并检查** 与 **播放 3 秒测试音** 即可开始点歌。

::: tip 局域网/手机控制、端口自动避让与安全停止
- 默认监听 `0.0.0.0:8080`，Windows 防火墙弹窗点「允许」后，局域网内的手机或其他电脑也能直接访问控制台。
- **端口冲突自动避让**：若 `8080`、`8009`、`50051` 或内置网易云 `3000` 端口已被电脑上其他软件占用，启动器会自动向上顺延寻找空闲端口（如 `8081` / `3001`），并在命令行窗口打印实际访问地址与自动打开浏览器。
- 关闭运行窗口或双击 **`停止TSBot.bat`** 即可安全终止全部后台子进程，不会残留后台进程。
- 如需固定自定义端口（例如改为 `9090`），在解压目录新建 `tsbot.env` 写入 `TSBOT_WEB_PORT=9090` 后重启即可。
:::

## 如何安全升级或跨设备迁移？

- **方式一（推荐 · Web 一键迁移包）**：在旧版 Web 控制台进入 **设置 → 备份迁移与更新**，勾选「包含敏感凭证、Cookie 与加密密钥」并点击 **一键导出备份 (.zip)**；解压新版（或在 NAS / Docker 上新部署 TSBot）后，在同一页面上传该 `.zip` 恢复即可无损迁移全部配置、多机器人实例、TS 身份与队列。
- **方式二（手动复制目录）**：下载新版压缩包解压到新目录，把旧目录下的 **`data\`** 与 **`logs\`** 两个文件夹（以及自定义的 `music\`、`tsbot.env`）原样复制到新目录，再双击新版 `启动TSBot.bat` 即可。

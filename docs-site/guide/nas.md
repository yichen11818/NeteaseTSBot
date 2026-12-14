# NAS 与面板应用商店部署

项目在 [`deploy/appstores/`](https://github.com/yichen11818/NeteaseTSBot/tree/main/deploy/appstores) 目录下为常见 NAS 与服务器面板维护了开箱即用的双架构（`amd64` + `arm64`）部署模板，**无需 `git clone` 整个源码仓库**。

## 飞牛 fnOS / 绿联 / 群晖 / Portainer（通用零 Clone）

直接复制仓库中的 [`deploy/appstores/nas/docker-compose.nas.yml`](https://github.com/yichen11818/NeteaseTSBot/blob/main/deploy/appstores/nas/docker-compose.nas.yml) 到面板的 Docker Compose 编辑器即可部署：

1. 在 NAS 新建数据目录（如 `/volume1/docker/tsbot`），或按面板提示调整 `volumes` 映射路径。
2. 如需网易云音乐 API，可取消该 Compose 文件底部 `ncm-api` 注释（使用 `moefurina/neteasecloudmusicapi:latest` 并清空代理变量），或参考 [独立网易云 API 启动](/config/netease-api)。
3. 启动后访问 `http://<NAS局域网IP>:8080`，在映射出来的 `logs/initial-admin-password.txt` 中查看 `admin` 初始密码。

## 1Panel 本地应用商店

1. 将仓库中的 `deploy/appstores/1panel/tsbot` 目录复制到宿主机 1Panel 本地应用目录（通常为 `/opt/1panel/resource/apps/local/tsbot`）。
2. 在 1Panel 面板进入 **应用商店 → 更新应用列表**，即可搜索到 **TSBot**。
3. 安装表单已内置自动生成 `TSBOT_COOKIE_KEY`、选择 TeamSpeak / Discord 驱动与自定义端口。

## CasaOS / ZimaOS

1. 打开 CasaOS / ZimaOS 应用商店 → **自定义安装（Custom Install）** → 点击右上角 **导入（Import）**。
2. 导入 [`deploy/appstores/casaos/tsbot/docker-compose.yml`](https://github.com/yichen11818/NeteaseTSBot/blob/main/deploy/appstores/casaos/tsbot/docker-compose.yml)。
3. `TSBOT_COOKIE_KEY` 留空即可——首次启动时会自动生成 256-bit 随机密钥并持久化保存到 `/DATA/AppData/tsbot/data/.cookie_key`（权限 `0600`）。

## Unraid

1. 安装 Community Applications 中的 **Docker Compose Manager** 插件。
2. 新建 Stack 并粘贴 [`deploy/appstores/unraid/docker-compose.unraid.yml`](https://github.com/yichen11818/NeteaseTSBot/blob/main/deploy/appstores/unraid/docker-compose.unraid.yml)。
3. 详细路径说明见仓库内 [`deploy/appstores/unraid/README.md`](https://github.com/yichen11818/NeteaseTSBot/blob/main/deploy/appstores/unraid/README.md)。

::: tip NAS 用户特别提示
- 所有面板模板均保持 `voice-service` 仅内网通信，不暴露 `50051` 端口。
- 映射本地音乐库时可将 NAS 曲库目录以只读方式挂载到 `/app/music`，即可在 TSBot 搜索页的「本地音频库」标签直接播放（支持同目录同名 `.lrc` 歌词）。
- 家庭宽带 NAS 部署 `ncm-api` 天然具备国内家宽 IP，相比海外 VPS 极少触发网易云风控。
:::

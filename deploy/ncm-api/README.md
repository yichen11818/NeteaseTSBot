# 网易云音乐 API 一键启动指南（NetEase Cloud Music API）

NeteaseTSBot 的 **QQ 音乐、B 站、酷狗直连、YouTube (`yt-dlp`)、Jellyfin、直链电台、本地音频库** 均已开箱即用，无需外部 API。  
如果需要使用 **网易云音乐** 搜索、歌单导入、VIP 登录与播歌，需要搭配一个外部网易云音乐 Node API 服务。

---

## 上游仓库与镜像说明

| 版本 | 上游 GitHub 仓库 | Docker 镜像 | npm 一键运行 | 说明 |
| --- | --- | --- | --- | --- |
| **Re-Enhanced 活跃增强版（默认推荐）** | [MFC-Creations/NeteaseCloudMusicApi](https://github.com/MFC-Creations/NeteaseCloudMusicApi) | `moefurina/neteasecloudmusicapi:latest`（`amd64/arm64`） | `npx @mf-creations/neteasecloudmusicapi`（需 Node ≥ 22） | 活跃续更版（由 MFC-Creations & MoeFurina 维护），推荐默认使用 |
| **Binaryify 原版** | [Binaryify/NeteaseCloudMusicApi](https://github.com/Binaryify/NeteaseCloudMusicApi) | `binaryify/netease_cloud_music_api:latest` | `npx NeteaseCloudMusicApi@latest` | 经典原版仓库（已归档，可作备用） |

> 提示：两个上游仓库均为第三方开源项目，与 NeteaseTSBot 相互独立。

---

## 三种一键启动方式

### 方式一：与 NeteaseTSBot 同栈一键启动（最推荐，自动对接）

直接在 NeteaseTSBot 项目根目录执行：

```bash
docker compose -f docker-compose.prebuilt.yml --profile netease up -d
```

- 与 `backend` 共享同一 Docker 内网，无需对外暴露 `3000` 端口。
- 当 Web 端「网易云 API 地址」仍为默认值 `http://127.0.0.1:3000/` 时，后端启动后会自动探测并对接到 **`http://ncm-api:3000/`**，无需手动填写。
- 如需改用原版镜像，可在 `tsbot.env` 设置 `TSBOT_NCM_API_IMAGE=binaryify/netease_cloud_music_api:latest`。

---

### 方式二：使用本目录独立 Docker Compose 启动（适合 NAS / 分离部署 / 源码部署）

```bash
cd deploy/ncm-api
docker compose up -d
```

- 默认仅监听本机 `127.0.0.1:3000`。
- 若需要让局域网或另一台服务器上的 TSBot 访问，请指定监听地址：

```bash
NCM_API_BIND=0.0.0.0 NCM_API_PORT=3000 docker compose up -d
```

- 如需切换原版镜像：

```bash
NCM_API_IMAGE=binaryify/netease_cloud_music_api:latest docker compose up -d
```

---

### 方式三：一行命令直接运行（Docker / npx）

**Docker 一行命令：**

```bash
docker run -d --name tsbot-ncm-api --restart unless-stopped \
  -p 127.0.0.1:3000:3000 \
  -e http_proxy= -e https_proxy= -e no_proxy= \
  -e HTTP_PROXY= -e HTTPS_PROXY= -e NO_PROXY= \
  moefurina/neteasecloudmusicapi:latest
```

**本机 Node.js（无需 Docker，需 Node.js ≥ 22）：**

```bash
npx @mf-creations/neteasecloudmusicapi
```

---

## 在 TSBot Web 控制台填写哪个地址？

打开 Web 控制台 **「系统配置 → 音乐接口配置 → 网易云 API 地址」**：

| 你的部署方式 | 填写的地址 |
| --- | --- |
| 同栈 `--profile netease` 启动 | `http://ncm-api:3000/`（自动探测，一般无需手动改） |
| 源码运行 TSBot + 本机运行 ncm-api | `http://127.0.0.1:3000/` |
| TSBot 在 Docker 内 + ncm-api 在宿主机 | `http://host.docker.internal:3000/`（Linux 可用宿主机局域网 IP） |
| ncm-api 部署在另一台服务器 / NAS | `http://<服务器IP>:3000/`（需确保 `NCM_API_BIND=0.0.0.0` 并放行内网防火墙） |

---

## 常见问题与避坑

1. **为什么本 Compose 清空了 `http_proxy` / `https_proxy`？**  
   NeteaseCloudMusicApi 底层依赖的 Node `request` 库会自动继承系统代理环境变量；如果宿主机或 Docker 配置了全局代理，极易导致接口返回超时或异常错误。本模板已默认清空这些变量。
2. **海外 VPS 报 `-460` / `-462` / 风控 / 无法搜索？**  
   网易云对常见海外机房 IP 存在严格风控，建议：
   - 使用默认的 `moefurina/neteasecloudmusicapi:latest` 时，可在启动命令附加 `ENABLE_RANDOM_CN_IP=true docker compose up -d`，或在 TSBot Web 控制台 **「系统配置 → 网易云音乐」** 开启 **「海外防风控：随机国内 IP（randomCNIP）」**；
   - 如仍受限，优先将 `ncm-api` 部署在中国大陆网络环境（或家庭宽带/NAS），并在 TSBot Web 控制台 **「系统配置 → 音乐会员登录」** 扫码登录网易云账号。
3. **验证服务是否正常：**

```bash
curl -s http://127.0.0.1:3000/search/default | head -c 200
```

返回包含 `"code":200` 的 JSON 即表示启动成功。

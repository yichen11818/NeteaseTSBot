# 网易云音乐 API 仓库与一键启动指南

NeteaseTSBot 的 **QQ 音乐、酷狗直连、B 站、YouTube (`yt-dlp`)、Spotify 桥接、Jellyfin、直链电台、本地音频库** 均由后端内建支持，**无需外置容器**。  
仅当你需要使用 **网易云音乐** 搜索、VIP 歌曲播放、歌单导入与「我喜欢的音乐」同步时，才需要部署一个网易云音乐 Node API 服务。

## 上游开源仓库与镜像对照

| 发行版本 | 上游 GitHub 仓库 | 推荐 Docker 镜像 | npm 一键运行 | 说明 |
| --- | --- | --- | --- | --- |
| **Re-Enhanced 活跃增强版（默认推荐）** | [MFC-Creations/NeteaseCloudMusicApi](https://github.com/MFC-Creations/NeteaseCloudMusicApi) | `moefurina/neteasecloudmusicapi:latest`（`amd64/arm64`） | `npx @mf-creations/neteasecloudmusicapi`（Node ≥ 22） | 活跃续更维护（MFC-Creations & MoeFurina），NeteaseTSBot 默认采用 |
| **Binaryify 原版** | [Binaryify/NeteaseCloudMusicApi](https://github.com/Binaryify/NeteaseCloudMusicApi) | `binaryify/netease_cloud_music_api:latest` | `npx NeteaseCloudMusicApi@latest` | 经典原版实现（已归档，仍可作为备用镜像） |

::: info 说明
两个上游仓库均为独立第三方开源项目。NeteaseTSBot 仅通过标准 HTTP 接口与你的自建实例通信，不内置公共共享地址，避免连带风控。
:::

---

## 四种一键启动方式（任选其一）

### 方式一：一键安装脚本自动勾选（最推荐）

运行官方一键安装脚本并在提示「是否同时启动网易云 API？」时直接回车选择 **Y**：

::: code-group

```bash [Linux / macOS]
curl -fsSL https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.sh | bash
```

```powershell [Windows PowerShell]
irm https://raw.githubusercontent.com/yichen11818/NeteaseTSBot/main/scripts/install.ps1 | iex
```

:::

脚本会自动启用 `--profile netease` 并在 `tsbot.env` 中写入 `TSBOT_NETEASE_API_BASE=http://ncm-api:3000/`，启动即用。

### 方式二：与 NeteaseTSBot 同栈 Compose 启动（自动探测对接）

在 NeteaseTSBot 根目录执行：

```bash
docker compose -f docker-compose.prebuilt.yml --profile netease up -d
```

- 仅在 Docker 内网通信，不对外暴露 `3000` 端口，更安全。
- 当 Web 端「网易云 API 地址」仍为默认值 `http://127.0.0.1:3000/` 时，后端启动后会自动探测 `http://ncm-api:3000/search/default` 并自动对接完成，无需手动修改配置！
- 若想改用原版镜像，可在 `tsbot.env` 中设置：
  ```ini
  TSBOT_NCM_API_IMAGE=binaryify/netease_cloud_music_api:latest
  ```

### 方式三：独立目录 Docker Compose 启动（适合 NAS / 异地分流 / 源码部署）

仓库已内置独立的 [`deploy/ncm-api/docker-compose.yml`](https://github.com/yichen11818/NeteaseTSBot/blob/main/deploy/ncm-api/docker-compose.yml)（内置清空代理环境变量与健康检查）：

```bash
cd deploy/ncm-api

# 仅本机访问（127.0.0.1:3000）
docker compose up -d

# 需要局域网或远程服务器上的 TSBot 访问时，显式绑定 0.0.0.0
NCM_API_BIND=0.0.0.0 NCM_API_PORT=3000 docker compose up -d
```

### 方式四：单行命令启动（Docker / Node.js / AIO 单容器内置）

::: code-group

```bash [AIO 单容器内置开启（最省事）]
docker run -d --name tsbot --restart unless-stopped \
  -p 8080:8080 \
  -v ./data:/app/data -v ./logs:/app/logs -v ./music:/app/music:ro \
  -e TSBOT_ENABLE_NCM_API=true \
  yumi118/neteasetsbot-aio:latest
```

```bash [Docker 独立容器单行启动]
docker run -d --name tsbot-ncm-api --restart unless-stopped \
  -p 127.0.0.1:3000:3000 \
  -e http_proxy= -e https_proxy= -e no_proxy= \
  -e HTTP_PROXY= -e HTTPS_PROXY= -e NO_PROXY= \
  moefurina/neteasecloudmusicapi:latest
```

```bash [本机 Node.js（无需 Docker，需 Node ≥ 22）]
npx @mf-creations/neteasecloudmusicapi
```

:::

---

## Web 控制台「网易云 API 地址」应该填什么？

进入 **系统配置 → 音乐接口配置 → 网易云 API 地址**：

| 部署拓扑 | 应填地址 | 说明 |
| --- | --- | --- |
| 与 TSBot 同栈 `--profile netease` 启动 | `http://ncm-api:3000/` | 后端会自动探测填写，无需手动改 |
| 源码运行 TSBot + 本机运行 ncm-api | `http://127.0.0.1:3000/` | 本机回环通信 |
| TSBot 在 Docker 内 + ncm-api 跑在宿主机 | `http://host.docker.internal:3000/` | Linux Docker 可改填宿主机局域网 IP |
| TSBot 在海外 VPS + ncm-api 在国内 NAS/服务器 | `http://<国内主机IP或内网穿透地址>:3000/` | 彻底规避海外机房 IP 风控的最佳实践 |

::: danger 重要避坑：容器内千万不要填 `http://127.0.0.1:3000/` 去连外部服务
在 Docker 容器里，`127.0.0.1` 指的是 `backend` 容器自己，而不是宿主机或其他容器！同栈请填 `http://ncm-api:3000/`，宿主机请填 `http://host.docker.internal:3000/` 或宿主机 IP。
:::

## 验证 API 是否正常工作

```bash
curl -s http://127.0.0.1:3000/search/default | head -c 200
```

若返回包含 `"code":200` 和 `"data":{...}` 的 JSON，即说明服务运行正常。之后进入 Web 控制台 **系统配置 → 音乐会员登录**，使用网易云手机 App 扫码登录即可解锁完整曲库与高音质。

## 常见避坑：代理环境变量、海外风控与增强特性

1. **为什么我们的 Compose 显式清空了 `http_proxy` / `https_proxy`？**  
   NeteaseCloudMusicApi 底层使用的 Node `request` 库会自动继承系统代理环境变量；宿主机存在全局代理时，极易出现 `502` / 超时 / 证书错误。我们的 `docker-compose.prebuilt.yml` 与 `deploy/ncm-api/docker-compose.yml` 均已自动清空全部 6 个大小写代理变量。
2. **海外 VPS 频繁报 `-460` / `-462` 风控拦截？**  
   使用默认的 `MFC-Creations/NeteaseCloudMusicApi` 镜像时，可直接进入 Web 控制台 **系统配置 → 网易云音乐** 开启 **「海外防风控：随机国内 IP（`randomCNIP`）」**（或在环境变量中设置 `TSBOT_NETEASE_RANDOM_CN_IP=true` / `ENABLE_RANDOM_CN_IP=true`）；如仍受限，可将 `ncm-api` 单独跑在中国大陆服务器或家中 NAS 上，并登录自己的网易云账号。

## 搭配 `MFC-Creations/NeteaseCloudMusicApi` 专享增强能力

当后端对接 `MFC-Creations/NeteaseCloudMusicApi`（`moefurina/neteasecloudmusicapi:latest` 或 AIO 单容器内置）时，NeteaseTSBot 会自动启用以下增强特性（旧版 API 自动平滑回退，不破坏兼容性）：

- **海外防风控（`randomCNIP`）**：在 **系统配置 → 网易云音乐** 一键开启，请求自动携带 `randomCNIP=true`。
- **灰歌与 30 秒 VIP 试听自动解灰（`/song/url/match`）**：在 **系统配置 → 网易云音乐** 开启「灰歌与 30 秒 VIP 试听自动解灰」，可选填解灰音源优先级（如 `pyncmd,kuwo,kugou,qq,migu`）。遇无版权灰歌或 30 秒试听片段时自动匹配完整可播音源。
- **逐字卡拉 OK 歌词 + 罗马音 / 翻译（`/lyric/new`）**：自动解析网易云 YRC 逐字时间戳、`romalrc` 罗马音与 `tlyric` 双语翻译，并在全景播放页（AMLL Liquid Glass 等）呈现逐字推进效果与一键开关罗马音。
- **云搜索（`/cloudsearch`）**：搜索结果直接携带高清专辑封面、完整歌手与 VIP 徽章，显著减少二次详情请求并降低限流风险。
- **臻音全景声（`vivid`）**：音质选择器与服务器默认音质新增 `vivid`（臻音全景声）档位。
- **官方排行榜 / 每日推荐 / 私人 FM**：在搜索页「网易云音乐」标签页首页即可直接浏览官方榜单（点击进入歌单详情）、一键导入每日推荐或播放私人 FM。

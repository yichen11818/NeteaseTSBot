# 多服务器与多机器人统一管理

NeteaseTSBot 提供两种多机器人部署方式，均支持 **单一 Web 入口、顶部自由切换（`/s/<id>/search`）、完全独立的数据/Cookie/队列与故障隔离**：

## 方式一：WebUI 界面一键动态管理多机器人（推荐 · 免改 Compose）

如果你使用的是 **All-in-One 单容器镜像（`yumi118/neteasetsbot-aio`）** 或 **Windows / Linux 绿色免安装一键包**，已经原生内置了轻量 **Bot Manager 实例控制面**，无需修改 `docker-compose.yml`、无需重启容器、也无需挂载宿主机 `docker.sock`：

1. 启动单个 AIO 容器（或双击 Windows 绿色包的 `启动TSBot.bat`）并登录主机器人管理员账号；
2. 打开 **系统配置 → 多机器人管理**（顶部服务器切换器底部亦有快捷入口）；
3. 点击 **「新增机器人实例」**：
   - 输入显示名称（如 `开黑二号房`），可选自定义 ID 与语音驱动（支持在同一容器内**混跑 TeamSpeak 3 / TS6 与 Discord 机器人**）；
   - 可选直接填写服务器地址 / 频道 / Discord Token，并默认勾选 **「复用主管理员密码」**（免去查找新初始密码文件）；
4. 创建完成后，顶部栏自动出现服务器切换器，支持随时在网页上对每个实例执行 **进入控制台 / 启动 / 停止 / 重启 / 开关自启 / 重命名 / 删除（可选清理数据）**。

::: info 数据隔离与内置共享
- 每个新增实例的独立数据持久化在 `./data/bots/<id>/{data,logs,tmp}`（包含独立 SQLite 数据库、自动持久化加密密钥、独立 `identity.json` 与独立会话 Cookie `tsbot_admin_session_<id>`）；
- 当 AIO / 便携全功能版启用内置网易云 API（`127.0.0.1:3000`）时，所有新增机器人会自动共享同一套网易云接口，无需重复启动。
- 支持通过 `TSBOT_MANAGER_MAX_BOTS` 调整最大托管实例上限（默认 `20`）。
:::

---

## 方式二：多容器 Docker Compose 静态编排（适合大型独立容器隔离）

当你需要用 **每个机器人独立 Docker 容器与网络** 的方式同时服务多台 TeamSpeak 服务器时，可使用内置的多服务器生成器。

## 核心隔离机制

- **单一 Web 入口**：浏览器顶部栏一键切换服务器，也支持直接访问 `/s/<id>/search`，不同标签页可同时操作不同服务器。
- **实例完全隔离**：每台服务器拥有独立的 `backend-<id>` 与 `voice-<id>` 容器、独立的 Docker 网络、独立的 `instances/<id>/data/` 与 `instances/<id>/logs/`、独立的加密密钥、管理员账号与机器人 Identity。
- **登录 Cookie 隔离**：会话 Cookie 同时按名称与 `/api/servers/<id>/` 路径隔离；个人网易云 Cookie 与喜欢列表缓存同样按服务器隔离。
- **故障隔离**：某一台服务器对应的后端离线时，其余服务器及切换页不受影响。

## 快速创建多服务器部署

需要 Python 3.10+、Docker Engine 与 Docker Compose v2：

```bash
cp servers.example.json servers.json
```

编辑 `servers.json`，为每台服务器指定稳定、简短的 `id`（仅小写字母、数字和单个连字符）和展示名 `name`：

```json
{
  "web_port": 8080,
  "servers": [
    { "id": "home", "name": "自家服务器" },
    { "id": "friends", "name": "好友开黑服" }
  ]
}
```

生成配置并启动：

```bash
python scripts/multi_server.py --init-env
docker compose -f docker-compose.multi.json config --quiet
docker compose -f docker-compose.multi.json up -d --build
```

::: info 生成的文件说明（均已加入 `.gitignore` 与 `.dockerignore`）
- `docker-compose.multi.json` — 多实例编排配置（固定项目名 `tsbot-multi`）
- `.multi-server/` — Nginx 网关配置与公开服务器清单
- `instances/<id>/tsbot.env` — 每组独立启动配置与随机 `TSBOT_COOKIE_KEY`
- `instances/<id>/data/` — 各自独立的 SQLite 数据库、上传资源与等级库
- `instances/<id>/logs/` — 各自独立的日志、初始管理员密码与 TS 身份文件
:::

启动后访问 `http://<主机IP>:8080`，每台服务器的初始密码分别位于 `instances/<id>/logs/initial-admin-password.txt`。

## 新增、改名与单组启停

```bash
# 修改 servers.json 后重新生成并刷新网关
python scripts/multi_server.py --init-env
docker compose -f docker-compose.multi.json up -d --build
docker compose -f docker-compose.multi.json up -d --force-recreate web

# 单独停止某一组服务器
docker compose -f docker-compose.multi.json stop backend-friends voice-friends
```

## 从单服务器迁入多服务器

1. 停止旧单机服务并完整备份 `tsbot.env`、`data/`、`logs/`（源码模式还需备份根目录 `tsbot.db`）。
2. 复制原 `tsbot.env` 到 `instances/home/tsbot.env`，复制 `data/` 和 `logs/` 到 `instances/home/` 下（源码模式将 `tsbot.db` 放至 `instances/home/data/tsbot.db`）。**务必保留原 `TSBOT_COOKIE_KEY`！**
3. 运行 `python scripts/multi_server.py --init-env` 并启动多服务器栈。
4. 登录 `home` 的 Web 设置页，确认「Voice gRPC 地址」已更新为 `voice-home:50051` 并点击应用。

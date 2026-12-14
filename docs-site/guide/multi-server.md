# 多服务器统一管理

当你需要用 **同一台宿主机、同一个 Web 入口** 同时服务多台 TeamSpeak 服务器时，可以使用内置的多服务器生成器。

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

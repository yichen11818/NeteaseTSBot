# 外部 REST API 与鉴权

NeteaseTSBot 为机器人联动、桌面插件、AI Agent、Home Assistant 与自定义脚本提供完整的 REST API，并在运行中的后端提供交互式 OpenAPI 文档：

- Swagger UI：`http://<后端地址>:8009/docs`
- OpenAPI Schema：`http://<后端地址>:8009/openapi.json`
- 完整接口字段参考见仓库 [`docs/API.md`](https://github.com/yichen11818/NeteaseTSBot/blob/main/docs/API.md)。

## 鉴权方式

在 Web 控制台 **系统配置 → 外部访问 → 外部 API Token** 中配置一个或多个 Token（英文逗号分隔；也可通过环境变量 `TSBOT_API_TOKENS` 初始化）。

配置 Token 后，所有业务及 `/external/*` 接口需在请求头中携带：

```http
Authorization: Bearer <your-token>
```

或：

```http
x-api-token: <your-token>
```

::: tip 多服务器模式路径
在多服务器部署中，将路由前缀由 `/external/...` 替换为 `/api/servers/<server-id>/external/...`，并使用对应服务器各自的 API Token。
:::

## 常用外部集成端点速览

| 方法与路径 | 用途 |
| --- | --- |
| `GET /external/status` | 获取当前播放曲目、进度、音量、循环模式、音频特效、休眠定时与待播队列预览 |
| `GET /external/queue` | 获取完整待播队列 |
| `POST /external/play` | 按关键词、曲目 ID 或链接点播（支持网易云/QQ/B站/酷狗/YouTube/Jellyfin/Spotify/直链） |
| `POST /external/control` | 执行 `pause` / `resume` / `skip` / `stop` / `prev` / `seek` / `volume` / `mode` / `shuffle` / `deduplicate` / `clear` 等控制动作 |
| `POST /external/fx` | 读取或切换一键音效预设与均衡器参数 |
| `GET /external/lyrics` | 获取当前曲目同步歌词 |
| `GET /external/history` | 查询播放历史与统计 |

### `curl` 调用示例

```bash
# 查询当前播放状态
curl -H "Authorization: Bearer YOUR_TOKEN" \
  http://127.0.0.1:8009/external/status

# 点播一首歌
curl -X POST \
  -H "Authorization: Bearer YOUR_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"query": "周杰伦 晴天"}' \
  http://127.0.0.1:8009/external/play
```

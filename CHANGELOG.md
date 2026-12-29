# Changelog / 更新日志

本文件汇总 TSBot（NeteaseTSBot）的主要版本发布记录，完整发行包与校验文件见 [GitHub Releases](https://github.com/yichen11818/NeteaseTSBot/releases)。

## [v1.4.8](docs/releases/v1.4.8.md) - 2026-12-29

- **Web 端歌单关键词搜索与网易云个人歌单查看（[#51](https://github.com/yichen11818/NeteaseTSBot/issues/51)，感谢 `@KurisuNya`）**：
  - 新增 `GET /netease/playlist/search` 歌单搜索接口（复用 `/cloudsearch` `type=1000` 自动回退 `/search`，支持分页与去重）；「发现歌单」页顶部新增歌单搜索栏，支持关键词检索、加载更多、查看详情返回保留搜索结果、悬浮一键入队与本地收藏，顺带去重分类栏重复的「全部」标签；
  - 升级 `GET /netease/playlists`（严格按个人浏览器 `X-Netease-Cookie` 隔离不回退管理员 Cookie，支持多页拉取最多 500 个歌单并归类为「我喜欢 / 自建 / 收藏」及私密标注，附 `Cache-Control: no-store, private`）与 `GET /netease/playlist/{id}/detail`（优先透传个人 `X-Netease-Cookie` 访问自建/私密歌单完整曲目）；
  - 「我的喜欢 → 网易云音乐」新增 **「红心歌曲 / 我的歌单」** 切换与 **「全部 / 我创建的 / 我收藏的」** 筛选，支持个人账号 IndexedDB 隔离缓存、查看详情、一键播放/入队绿勾反馈与本地收藏；同步修复暗色主题下歌单详情顶栏渐变遮罩发白问题

## [v1.4.7](docs/releases/v1.4.7.md) - 2026-12-28

- **全站入队、播放与收藏按钮即时反馈升级（[#50](https://github.com/yichen11818/NeteaseTSBot/issues/50)，感谢 `@ZhuMengMeng666`）**：新增 `useActionFeedback` 按行独立状态管理与 `QueueActionButton` 统一交互组件，覆盖「我喜欢的」「本地收藏」「最近播放（时间轴 + 统计 Top 10）」「搜索（聚合 / 单平台 / B 站分 P 弹窗）」「歌单广场 / 歌单详情」「网易云发现」「酷狗 / Jellyfin / yt-dlp / 直链 / 本地库」「命令面板（`Ctrl+K`）」「播放队列」「底栏播放器与全屏歌词页」共 12 处入口；点击 `+`/`▶` 后按行独立呈现旋转加载 → 高对比实心翠绿白勾过渡（同键防连点、异行不互锁），并联动全局底部气泡提示与底栏队列按钮弹跳累计徽章（`+1` → `+2` → `+N`），同步修复暗色模式下列表行悬停发灰问题
- **设置页与全局 UI 精简降噪（[#49](https://github.com/yichen11818/NeteaseTSBot/issues/49)）**：精简系统设置页冗余说明与提示文案，移除界面中散落的装饰性 emoji，统一卡片留白与视觉层级
- **TeamSpeak 踢出 / 封禁来源详情捕获与精准诊断**：在内置 `vendor/tsclientlib-0.2.0` 与 Rust `voice-service` 中补齐服务端踢出 / 封禁事件的操作者昵称、UID、封禁时长与原因捕获并落盘记录，同步透传至 `connection_error` 与诊断中心，直接提示封禁/踢人操作信息及 `i_client_needed_ban_power` / `i_client_needed_kick_from_server_power` 权限防护建议

## [v1.4.6](docs/releases/v1.4.6.md) - 2026-12-20

- **修复 AIO / 便携版多机器人代理 GZip 响应导致 `Failed to fetch`（[#48](https://github.com/yichen11818/NeteaseTSBot/pull/48)，感谢 `@ZhuMengMeng666`）**：`backend/bot_manager.py` 反向代理改用 `upstream.aiter_raw()` 直接透传上游原始压缩字节，解决响应头与响应体不一致导致大响应接口（扫码、队列、设置等）在浏览器解码失败的问题
- **反向代理、GZip 中间件与多服 SSE 全面加固**：入站缺失 `Accept-Encoding` 时代理显式向下游请求 `identity` 避免不支持压缩的客户端收到乱码；剔除动态 `Connection` hop-by-hop 头并去重 SSE 响应头；`_SafeGZipMiddleware` 绕过 `.zip` 备份导出与图片资源避免无效二次压缩；为 `scripts/multi_server_render.py` 补齐多服 Nginx 的 SSE `/events` 无缓冲长连接配置
- **语音真实拒绝原因透传与精准中文诊断**：`proto/voice.proto` 新增向后兼容字段 `StatusResponse.connection_error`，Rust `voice-service` 与 `discord_voice` 捕获并透传真实握手/登录失败原因；后端脱敏后暴露至 `/voice/status` 与试音接口，并在诊断中心针对 `ConnectFailedBanned`、密码错误、克隆超限、安全等级不足及 Discord Token/Intent/权限问题给出精准排查清单
- **文档站「5 分钟快速上手」版本对比**：中英文快速上手页新增「3 秒怎么选？」及 7 种部署方式 / 发行包的横向详细对比表

## [v1.4.5](docs/releases/v1.4.5.md) - 2026-12-17

- **个人多平台喜欢/收藏隔离与 QQ/B 站扩展**：在「我的喜欢」「本地收藏」与统一歌单详情页新增 QQ 音乐喜欢/歌单及 B 站收藏夹/合集/分 P 支持；个人喜欢接口严格按浏览器请求头隔离，新增免管理员登录的个人扫码与 Cookie 弹窗，遗留 `/qqmusic/user/{info,playlists}` 彻底杜绝回退或污染全局管理员 Cookie
- **QQ 音乐个人 OAuth 扫码修复与自动续 Key**：修复 `/qqmusic/user/qr/check` 补全 OAuth 重定向换取 `musickey` 与 Fernet 加密 `session_bundle`，新增 `POST /qqmusic/user/refresh` 及失效自动无感续期
- **网易云内置跨源解灰与本地收藏自愈**：外置 `/song/url/match` 失效时，后端经 `/song/detail` 校验真曲目后自动回退本机已启用的 QQ 音乐 / 酷狗严格匹配取流（配 `O(1)` 有界引用缓存）；前端本地收藏自动跨源修复失效旧 ID / 误归类 QQ 封面并原地更新 `localStorage`，同步修复 `buildNeteaseQueuePayload` 规范 ID 优先级与 `HistoryView` Top 重播参数错误
- **语音重连防崩溃与防闪烁加固**：修复 `vendor/tsclientlib-0.2.0` 重连二次 poll panic 与通道关闭误报播完；保留握手失败指数退避并对 `ConnectFailedBanned` 强制 ≥ 30s 退避；后端永不断歌电台新增断连门禁、最小触发间隔与极短播完熔断
- **安全性与 O(1) 缓存/传输性能优化**：新增个人认证 IP 限流、`no-store` 响应头、B 站扫码会话池上限/作用域隔离、绕过 SSE `/events` 的 GZip 压缩、后端 `BoundedTTLCache`（`O(1)` LRU / 8 MiB 上限）、无状态 `httpx` 连接池与前端 IndexedDB 紧凑缓存 / `WeakMap` 搜索 / 120ms 防抖

## [v1.4.4](docs/releases/v1.4.4.md) - 2026-12-16

- **播放完成后自动移出队列（`backend.remove_played_from_queue`）**：在设置页「队列与播控行为」新增独立开关（默认关闭，支持 `TSBOT_REMOVE_PLAYED_FROM_QUEUE` 环境变量，即时生效）；顺序 / 随机播放下自然切歌、睡眠定时结束或自动衔接永不断歌电台时自动移出已播曲目，单曲/列表循环模式自动保护且保留历史记录；新增队列删除 SSE 实时广播与队列页「播完自动移出」状态胶囊
- **Web 设置页全面重构与新手向导弹窗化**：将新手 3 步快速开播向导改为右上角按需呼出的居中弹窗（不再顶走设置正文），抽离 `SettingsFieldRow.vue` 统一参数排版、优化悬浮保存栏与深色/16 套主题对比度，完善内嵌 Cookie 面板、版本检查、备份迁移卡片与 422 表单错误提示
- **修复单实例部署下 `405 Method Not Allowed` 报错**：移除 `backend/main.py` 中误拦所有未知路由的全局 `OPTIONS` 处理函数并补齐 `PATCH` CORS，新增单实例 `GET /manager/capabilities` 降级响应，消除独立部署进入「多机器人管理」时的红色 405 报错

## [v1.4.3](docs/releases/v1.4.3.md) - 2026-12-16

- **WebUI 内置多机器人动态管理（[#47](https://github.com/yichen11818/NeteaseTSBot/issues/47)）**：在 AIO 单容器与 Windows/Linux 绿色一键包内建 `backend/bot_manager.py` 动态控制面与流式反代，支持在网页「设置 → 多机器人管理」一键热增删、启停、重启 TS3 / TS6 / Discord 独立实例（`data/bots/<id>/` 全隔离 + 复用主管理员密码 + 共享内置网易云 API），免改 Compose 与 `docker.sock`
- **永不断歌电台模式（默认关闭）**：新增 `backend/radio.py` 与设置页「永不断歌电台」分组，队列自然放空时自动按 **相似歌曲（`/simi/song`） / 网易云私人 FM / 指定兜底歌单** 接管续播，支持去重窗口、自动回退、失败熔断与立即试播测试
- **Web 端新版本检测与升级提示**：增强 `GET /admin/version` 返回更新摘要、发布时间、资产清单与部署模式识别；设置页新增「备份迁移与更新」版本卡片与顶栏可忽略新版本提示胶囊
- **配置与多机器人一键备份 / 导出恢复**：新增 `backend/backup.py`、`GET/POST /admin/backup/*` 与 `/api/manager/backup/*`，基于 SQLite 在线热备份 API 支持单实例与多机器人全量导出 `.zip`（完整迁移含 `.cookie_key`/身份/Cookie，或脱敏合并模式），恢复前强校验 SHA-256 与 SQLite 完整性并自动留存恢复前快照
- **一键部署体验加固与自诊断**：跨平台绿色包启动器新增 Web / 后端 / gRPC / 内置网易云 API 端口冲突自动避让与中文启动/崩溃排查提示；诊断中心新增 TeamSpeak DNS/Docker `127.0.0.1` 误填检查、网易云延迟与风控/连接排错清单、FFmpeg 与磁盘空间检测
- **WebSpeak 插件同步兼容性加固**：抽离 `web/src/utils/apiError.ts` 消除 `BotInstancesManager.vue` 对 `../demo/api` 的直接依赖，新增自动化防回归测试

## [v1.4.2](docs/releases/v1.4.2.md) - 2026-12-15

- **Windows 绿色免安装一键包 & 全平台发行体系**：新增单端口独立 ASGI 模式（`backend/standalone_app.py`）与跨平台守护启动器（`scripts/portable_launcher.py`），自动发布 Windows 64 位 **全功能版（内置便携 Node 22 + 网易云 API）** 与 **标准轻量版** 免 Docker 双击一键包、`linux-amd64` / `linux-arm64` 预编译包、轻量 `deploy-bundle.zip`、多架构 All-in-One 单容器镜像（`yumi118/neteasetsbot-aio`）及自动生成的标准化 Release 下载导航页
- **网易云音乐上游升级与 6 项深度适配**：默认上游切换至活跃维护的 `MFC-Creations/NeteaseCloudMusicApi`（`moefurina/neteasecloudmusicapi:latest`），新增海外防风控 `randomCNIP` 开关、灰歌与 30 秒 VIP 试听自动解灰（`/song/url/match`）、逐字 YRC 卡拉 OK 歌词 + 罗马音/翻译（`/lyric/new`）、`/cloudsearch` 云搜索与 VIP 徽章、`vivid` 臻音全景声音质，以及官方排行榜 / 每日推荐 / 私人 FM 发现面板
- **零门槛新手体验、双语文档站与架构整理**：新增首次启动自动生成持久化 `TSBOT_COOKIE_KEY`、`--profile netease` 自动探测对接、`install.sh`/`install.ps1`/`update.sh` 一键脚本、VitePress 中英双语文档站、3 步新手向导 + 3 秒测试音 + 脱敏诊断报告、群公告指令速查表一键复制、`hostRuntime.ts` 嵌入式宿主适配、QQ 音乐托管续期加固与仓库目录规范化

## [v1.4.1](docs/releases/v1.4.1.md) - 2026-12-12

- **全平台「聚合搜索」与搜索列表布局重构**：当已启用 ≥ 2 个可搜索音源时，搜索页首位展示 **聚合搜索**，一次搜索并行检索所有已启用音源（网易云 / QQ 音乐 / 酷狗 / Jellyfin / B 站 / yt-dlp / 本地音频），支持轮询混排、彩色来源徽章、按平台数量筛选胶囊与一键播控/收藏；搜索列表重构为固定比例自适应行布局，彻底解决长标题截断与右侧留白问题
- **7 语种国际化（i18n）升级**：前端从双语扩展至 **简体中文 / 繁體中文 / English / 日本語 / 한국어 / Deutsch / Русский** 7 套完整语言包，主界面顶栏与登录页升级为多语言下拉选择器（`LocaleSwitcher`），全屏播放页精简顶栏移除语言按钮，多语种 `bi()` 短语引擎自动屏蔽非中文环境中文回退；新增 `backend.bot_locale` 配置
- **开屏动画 & 全屏播放页上滑动效**：新增主题自适应开屏动画（`SplashOverlay`，按会话展示、支持点击跳过与 `prefers-reduced-motion`）与点开全屏播放页时的自底向上滑入/滑回动效（`player-sheet`，底栏与主界面同步景深缩放），移动端底栏支持上滑展开全屏播放页、左右滑动切歌
- **Web 控制台效率与互动升级**：
  - **全局快捷键 + `Ctrl+K` 命令面板**：支持 `Ctrl+K` 跨页面即搜即播/切预设/切 16 套主题/快速导航，`Space`/`N`/`M`/`Shift+↑↓`/`L`/`Q`/`?` 快捷键与 `?` 帮助弹窗
  - **SSE 实时推送（`GET /events`）**：多端控制台毫秒级同步播放状态、队列、音效与配置变更（Nginx 独立无缓冲路由，断线自动回退轮询）
  - **右侧「快捷队列抽屉」、队列去重/打乱/总时长与睡眠定时器**：支持任意页面呼出毛玻璃队列抽屉，队列新增一键去重（`POST /queue/deduplicate`）、打乱顺序（`POST /queue/shuffle-order`）与剩余总时长，底栏新增睡眠定时器（`15/30/45/60/90` 分钟、自定义或「播完当前曲目后停止」）
  - **开黑群听歌统计看板、合并式歌词偏移浮层、缓存运行面板与 PWA**：历史页新增「听歌统计」看板（`GET /history/stats`：最常播 Top 10、点歌达人榜、音源分布、24 小时活跃图）；全屏歌词页将时间偏移合并为单枚紧凑按钮移至播控栏「输出音效」旁并支持 `±0.5s` / `-15s ~ +15s` 滑块调节与按曲目记忆；设置页新增「缓存与运行状态」面板（`GET /admin/cache` + 一键清理保护播放中文件）并补齐在线 Demo 全部设置分组；支持 PWA 添加到主屏幕（`manifest.webmanifest` + 不缓存 API/SSE 的极简 `sw.js`）
- **Web 设置开关全面补齐**：
  - **TeamSpeak 机器人头像开关与动态专辑封面头像**：新增 `voice.ts3_avatar_enabled`（可一键停用上传而不删除已传静态图）与可选 `voice.ts3_dynamic_cover_avatar`（切歌自动下载校验封面并经 `VoiceService.SetAvatar` 更新为 TS 机器人头像，2s 节流 + MD5 去重，停播恢复静态头像）
  - **TS6 在线等级系统接入 Web 高级设置**：将全部 10 项 `backend.levels_*` 参数纳入「高级设置 → TS6 等级系统」，支持密钥加密存储、阈值 JSON 校验与保存应用后热启停（免重启后端）
  - **频道播报、简介同步与 Discord 行为开关**：新增 `backend.chat_announce_enabled`（频道自动文字播报）、`backend.ts_description_sync_enabled`（TS 客户端简介自动同步）、`voice.discord_auto_join_enabled`（Discord 点歌自动跟进语音频道）与 `voice.discord_voice_status_enabled`（Discord 语音频道状态栏同步）
  - **全部音乐源独立总开关与搜索页联动**：补齐 `netease_enabled`、`qqmusic_enabled`、`bilibili_enabled`、`ytdlp_enabled`、`direct_url_enabled`、`local_music_enabled` 并透出到 `/features`，关闭后后端接口返回 403、搜索页与通用音源面板自动隐藏对应标签并切换至首个可用音源
- **社区 PR 修复**：合并 [PR #45](https://github.com/yichen11818/NeteaseTSBot/pull/45)（网易云 v1 取流默认采用桌面端 User-Agent，感谢 [@nitonitori](https://github.com/nitonitori)）与 [PR #46](https://github.com/yichen11818/NeteaseTSBot/pull/46)（Rust `voice-service` 忽略机器人自身发出的 TeamSpeak 聊天回显并加固断连态转发，感谢 [@nitonitori](https://github.com/nitonitori)）

## [v1.4.0](docs/releases/v1.4.0.md) - 2026-12-10

- **Web 可视化聊天指令配置与 Discord 原生斜杠指令**：新增 `backend/chat_commands.py`、`GET/PUT /admin/commands` 与设置页「聊天指令」可视化编辑器，支持自定义全局与 Discord 多前缀（如 `!,.,/`）、按需开启前缀强制校验、逐条开关命令与自定义别名（自动检测冲突）；Discord 新增原生 Slash Commands（`/play` `/add` `/search` `/skip` `/pause` `/resume` `/stop` `/queue` `/now` `/volume` `/mode` `/fx` `/save` `/load` `/join` `/leave` `/help`）与自动跟进点歌者所在语音频道
- **Discord 交互式 Embed 播控卡片与语音状态完善**：新增原地编辑不刷屏的 Now Playing Embed 卡片（含封面、歌手、时长、来源徽章、8 枚播控按钮，按钮经专用 `TARGET_MODE_INTERNAL_UI` 隔离防伪造）；新增 `on_voice_state_update` 监听（被踢状态同步、空频道 1.5s 防抖自动暂停/恢复、可选空频道自动退频道 `discord_auto_leave_seconds`）；语音频道状态栏显示当前曲目、停播清空 Bot Presence、捕获 FFmpeg 非零退出并触发后端自动恢复
- **Spotify 链接自动桥接播放（免额外容器）**：新增 `backend/spotify_bridge.py`，支持 `open.spotify.com/(intl-xx/)?(track|playlist|album)/...`、`spotify:` URI 与 `spotify.link` / `spoti.fi` 短链，自动提取曲名与歌手并按配置（`auto` / `ytdlp` / `netease` / `qqmusic` / `kugou`）桥接播放
- **自动响度均衡（Loudnorm）与一键音效预设（TS + Discord + Web）**：Rust `voice-service` 与 `discord_voice` 同步支持可选 EBU R128 响度均衡（`voice.loudnorm_enabled`），并在 `proto/voice.proto`、`/voice/fx`、`AudioEffectsCard.vue` 与聊天 `fx` 指令中新增 7 档一键音效预设（`none` / `bass_boost` / `nightcore` / `slowed_reverb` / `8d` / `karaoke` / `vaporwave`），切换预设时原地无缝重启解码生效
- **YouTube SponsorBlock 自动跳过广告/非音乐片段（可选开关）**：`yt-dlp` 缓存下载可选启用 `SponsorBlock` + `ModifyChapters` 后处理（独立缓存键隔离，API 不可达时自动回退原音频）

- **人声闪避（Voice Ducking，可选开关）**：在 Rust `voice-service` 实时 PCM 管线中新增平滑 Attack / Hold / Release 音量包络，检测到频道内其他成员发言时自动压低背景音乐，发言结束后平滑恢复（默认关闭，可在「系统配置 → 语音与频道行为」调节目标比例与三段时长）
- **频道无人自动暂停与恢复（可选开关）**：`voice-service` 监听频道成员进出事件，当频道内无其他成员时自动暂停播放、有人重新进入时自动恢复，且不会覆盖用户手动暂停状态（默认关闭）
- **保存/加载队列清单与重启自动恢复队列（可选开关）**：新增 `SavedQueue` 持久化表、Web 队列页「清单」弹窗与聊天指令（`!save` / `!load [-a]` / `!queues`），支持一键替换或追加已存队列；并新增可选「重启后自动恢复队列播放」开关（默认关闭）
- **Jellyfin 私有音乐库适配（可选开关）**：新增 `backend/jellyfin.py` 与前端 Jellyfin 面板，支持 `apikey` 与 `userpass` 两种认证方式、「测试连接」、搜索/专辑/歌单浏览、Instant Mix 电台、直连或转码播放、同步歌词、封面代理（隐藏 API Key）与播放进度回传
- **网页拖拽上传本地音视频临时播歌（可选开关）**：新增 `backend/upload_media.py` 与前端拖拽上传面板（原始流式上传 + FFmpeg 自动无损抽取视频音轨 + 立即播放/下一首/加入队尾），曲目播放结束、停止、移除或清空队列后自动清理临时文件（默认关闭，大小上限可配置）
- **QQ 音乐托管自动续期状态面板**：新增 `backend/qqmusic_session.py` 后台 24 小时/到期前自动续期调度器与状态机，Web 授权页新增托管状态卡片（状态徽章、UIN、上次/下次续期时间、失效提醒与「立即续期」按钮）
- **App 分享文案 / 短链解析与 `!play #序号`**：新增 `backend/song_ref.py`（白名单短链解析 `163cn.tv` / `c*.y.qq.com` / `b23.tv` / `t*.kugou.com`、搜索结果缓存供 `#N` 选曲、UTF-8 字节安全聊天分段）及 Web 搜索框自动识别点歌
- **酷狗音乐直连音源**：内建纯 Python 酷狗适配器 `backend/kugou.py`（免额外 API 容器），支持搜索、播放（透出 `20028` 风控提示）、KRC 歌词解码、推荐歌单、私人 FM 与可选扫码/Cookie 登录
- **修复 TeamSpeak 聊天与 Web 分享的 QQ 音乐歌单导入**（[PR #44](https://github.com/yichen11818/NeteaseTSBot/pull/44)，感谢 [@nitonitori](https://github.com/nitonitori)）：改用 `get_song_list()` 解析嵌套 `cdlist[0].songlist`，延迟到播放时按配置音质取流避免单曲受限阻断整单导入，并区分导入结果与首曲起播错误
- **修复认证常量时间比较在非 ASCII 输入下报 500 的问题**（[PR #43](https://github.com/yichen11818/NeteaseTSBot/pull/43)，感谢 [@JCXYOZH](https://github.com/JCXYOZH)）：改用 UTF-8 字节做 `hmac.compare_digest`，支持中文密码改密并避免非 ASCII 用户名/Token 触发 500
- **修复「我的喜欢」曲目过多时 `localStorage` 溢出问题**（[#42](https://github.com/yichen11818/NeteaseTSBot/issues/42)）：网易云喜欢列表缓存迁移至 IndexedDB + 精简载荷 + 内存降级并清理旧缓存
- **开源致谢**：上述语音行为、队列、音源与 Discord 体验扩展参考了 [ZHANGTIANYAO1/teamspeak-music-bot](https://github.com/ZHANGTIANYAO1/teamspeak-music-bot)（MIT）、[MakcRe/KuGouMusicApi](https://github.com/MakcRe/KuGouMusicApi)（MIT）、[ChocoMeow/Vocard](https://github.com/ChocoMeow/Vocard)、[museofficial/muse](https://github.com/museofficial/muse) 与 [Ariastarcos/mirasaki-music-bot](https://github.com/Ariastarcos/mirasaki-music-bot) 的设计与实现思路。

## [v1.3.1](docs/releases/v1.3.1.md) - 2026-12-09

- **修复 1Panel 应用模板内网反代解析**：在 `deploy/appstores/1panel/tsbot/` 中增加每实例独立的 `tsbot-internal` 桥接网络与 `backend` / `voice-service` 别名（与 `1panel-network` 并存），避免 Nginx `/api/` 转发失败或多实例 DNS 冲突，并补齐 10 语种表单/简介与 `.gitkeep` 目录
- **升级 CasaOS / ZimaOS v2 应用模板**：补齐 `x-casaos.id`（`io.github.yichen11818.tsbot`）与 `en_US` / `zh_CN` 字段，移除硬编码默认密钥改为纯 Python 入口首次启动自动生成并持久化 256-bit `TSBOT_COOKIE_KEY`（`/app/data/.cookie_key`，`0600`），避免 ZimaOS 二次变量插值；同步加固 `tests/test_appstore_manifests.py` 校验

## [v1.3.0](docs/releases/v1.3.0.md) - 2026-12-09

- **通用音源（`yt-dlp` / 本地音频 / 直链电台）**：新增 `backend/universal_sources.py`、`UniversalSourcePanel.vue`、聊天指令（`yt`/`ytadd`/`url`/`local`）及 Web 控制台「通用音源」设置项；支持 YouTube/SoundCloud 等千余站点搜索与歌单解析、本地音频库目录浏览与同名 `.lrc` 歌词加载（默认只读挂载 `./music:/app/music:ro` + 严格路径越界防护）、HTTP/HTTPS 直链与电台流（默认 SSRF 内网/回环拦截）
- **Discord 语音驱动（DAVE E2EE）**：新增独立 `discord_voice/` 服务、`Dockerfile.discord-voice` 与 `docker-compose.discord.yml` 覆盖配置，完整复用 `proto/voice.proto` gRPC 契约与 FFmpeg 实时输出音效，基于 `discord.py >= 2.7` + `davey` 适配 Discord 强制端到端语音加密，支持 `!join` / `!leave` 跟随频道与 `voice-service.json` 热重载；纳入 `docker-publish.yml` 双架构镜像发布
- **Web UI 完整中英双语国际化（i18n）**：新增 `web/src/i18n/`（支持 `?lang=en|zh`、浏览器语言自动识别、`localStorage` 持久化与顶栏/登录页/全屏播放页一键切换），覆盖全部视图、组件、16 套主题、5 套全景播放布局、氛围工坊、设置项与在线 Demo
- **NAS / 面板应用商店包**：新增 `deploy/appstores/`（1Panel 官方规范包 + `logo.png`、CasaOS / ZimaOS 双语 `x-casaos` Compose、Unraid Compose Manager、飞牛 fnOS / 绿联 / 群晖通用粘贴即用 Compose）及自动化校验测试
- 修复全屏播放页与控制台底部「输出音效」悬浮窗的层级堆叠与紧凑视口高度布局（[PR #41](https://github.com/yichen11818/NeteaseTSBot/pull/41)）
- 新增 1280×640 自定义 GitHub Social Preview 与在线 Demo Open Graph / Twitter Card 元标签
- 中英文 README 换入无横幅实机 WebP 截图（含原生 TeamSpeak 客户端实景与 B 站搜索），新增 Docker Pulls 徽章、传统方案对比表与 Star History；修复 `binaryify/netease_cloud_music_api` 镜像名拼写及 `HOWTOSTART.md` GHCR namespace 说明
- `docker-compose.prebuilt.yml` 新增 `restart: unless-stopped`、`json-file` 日志轮转与可选 `--profile netease` 内置 `ncm-api` 服务
- `docker-publish.yml` 升级为 `linux/amd64` + `linux/arm64` 多架构发布（`v1.3.0` 起首个双架构正式版本），并自动同步 Docker Hub 仓库简介
- 补齐 `SECURITY.md`、`CODE_OF_CONDUCT.md`、`CHANGELOG.md`，清理根目录空壳 `package-lock.json`

## [v1.2.0](docs/releases/v1.2.0.md) - 2026-12-05

- **主题系统与品牌图标**：8 浅 8 深共 16 套 WCAG 对比度校验主题、自适应 4 柱声波 `BrandLogo`、3 列缩略预览主题商店
- **全景播放页与氛围工坊**：5 套可切换布局（经典两栏 / 居中画板 / 逐字流体 AMLL / 黑胶唱机 / Hi-Fi 磁带机）、4 种 WebGL/Canvas 动态背景、24 组原创配色预设、OKLab 封面自动取色、全中文调参面板
- **播控与输出音效**：四态播控单键循环、鼠标滚轮精细调音量与数字滚动动画、毛玻璃实时「输出音效」浮层与 `audio_fx_admin_only` 权限锁定

## [v1.1.0](docs/releases/v1.1.0.md) - 2026-12-02

- **B 站深度适配**：多 P 选集、UGC 合集与公开收藏夹批量导入（单次最多 100 条）、WBI 签名与风控回退、最高音质择优、三段字幕回退
- **播放模式对齐**：顺序 / 随机 / 列表循环 / 单曲循环行为与队列状态统一

## [v1.0.0](docs/releases/v1.0.0.md) - 2026-11-16

- **多服务器独立播放**：单 Compose 项目、单 Web 入口管理多台独立 TSBot 实例，支持个人网易云 Cookie 隔离、健康检查、重启策略与日志轮转
- **三服务正式发行**：提供 Docker Hub / GHCR 预构建镜像与 `linux-amd64` 发行归档包

## Early Releases / 早期版本

- **v0.8.0** (2026-10-21) — 在线体验 Demo 与系统设置优化
- **v0.7.1** (2026-10-14) — 播放循环与控制稳定性修复
- **v0.7.0** (2026-08-04) — Web 配置中心与 TeamSpeak 播放列表指令
- **v0.6.2** (2026-07-25) — 部署与稳定性修复
- **v0.6.1** (2026-04-12) — B 站歌词与夜间模式
- **v0.6.0** (2026-04-09) — Bilibili 音频支持
- **v0.5.1** (2026-04-06) — 维护修复
- **v0.5.0** (2026-03-27) — External API (`/external/*`) 与 Token 鉴权
- **v0.4.1 / v0.4.0 / v0.3.0** (2026-03-17) — 功能迭代与接口完善
- **v0.2.0** (2026-03-09) — Windows 启动支持与 TS6 语音服务改进
- **v0.1.0** (2026-03-08) — 首个公开版本

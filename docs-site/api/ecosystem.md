# 生态集成（WebSpeak / TeamSpeakClaw）

除了独立的 Web 控制台外，NeteaseTSBot 已经与周边开源社区项目深度打通，可以在客户端内直接操作或交给 AI Agent 自然语言控歌。

## 1. WebSpeak 客户端内嵌插件（`webspeak-plugin-tsbot`）

- 仓库地址：[yichen11818/webspeak-plugin-tsbot](https://github.com/yichen11818/webspeak-plugin-tsbot)
- 能力说明：将 NeteaseTSBot WebUI 打包为 WebSpeak API v2 应用（`.wplugin`），通过 `web/src/hostRuntime.ts` 宿主运行时桥接与安全代理，让你**无需离开 WebSpeak 语音客户端**即可直接搜歌、看 AMLL 歌词、拖拽队列和调音效。
- 自动同步：插件仓库已接入 GitHub Actions 自动跟踪 NeteaseTSBot 最新版本构建并发布 `.wplugin` 安装包。

<div class="tsbot-showcase-grid">
  <div class="tsbot-showcase-card">
    <img src="/screenshots/ts3-webspeak-live.webp" alt="WebSpeak 内嵌 TSBot 插件实景" loading="lazy" />
    <p>在 WebSpeak 客户端内嵌运行 NeteaseTSBot 插件实景</p>
  </div>
</div>

## 2. TeamSpeakClaw（LLM 驱动的 TeamSpeak AI Agent）

- 仓库地址：[Dr1mH4X/TeamSpeakClaw](https://github.com/Dr1mH4X/TeamSpeakClaw)
- 官方文档：[tsclaw.dreamhax.cc/docs/usage](https://tsclaw.dreamhax.cc/docs/usage)
- 能力说明：TeamSpeakClaw 内置 `tsbot_backend` 工具插件，**已完整适配 NeteaseTSBot v1.4 全部 39 个动作**（含多音源点播、聚合搜索、音效预设、队列去重/洗牌/保存与加载清单、休眠定时、播放统计、音频缓存清理等）。
- 配置方式：
  1. 在 NeteaseTSBot Web 控制台 **系统配置 → 外部访问** 设置 `外部 API Token`。
  2. 在 TeamSpeakClaw 配置文件中启用 `[tsbot_backend]`，填入 `base_url` 与同一个 Token。
  3. 之后即可在 TeamSpeak 频道直接用自然语言让 AI 帮你搜歌、开夜店音效、建歌单或设定 30 分钟后停播！

::: tip 想把 NeteaseTSBot 接入你自己的项目？
参考 [外部 REST API 与鉴权](/api/external-api)，只需配置一个 API Token 即可通过标准 HTTP JSON 接口完成全部播控集成。
:::

import { defineConfig } from 'vitepress'

const BASE_PATH = process.env.DOCS_BASE_PATH || '/NeteaseTSBot/'
const DEMO_URL = 'https://yichen11818.github.io/NeteaseTSBot/demo/'
const REPO_URL = 'https://github.com/yichen11818/NeteaseTSBot'

export default defineConfig({
  base: BASE_PATH,
  title: 'NeteaseTSBot',
  description: '开源自托管 TeamSpeak 3/6 & Discord 多音源音乐机器人文档站',
  lastUpdated: true,
  cleanUrls: true,
  head: [
    ['link', { rel: 'icon', type: 'image/svg+xml', href: `${BASE_PATH}logo.svg` }],
    ['meta', { name: 'theme-color', content: '#5f67ee' }],
    ['meta', { property: 'og:type', content: 'website' }],
    ['meta', { property: 'og:title', content: 'NeteaseTSBot 文档中心' }],
    ['meta', { property: 'og:description', content: '支持 TeamSpeak 3/6 与 Discord DAVE 的开源多音源音乐机器人，一键部署、开箱即用。' }],
    ['meta', { property: 'og:image', content: 'https://yichen11818.github.io/NeteaseTSBot/social-preview.jpg' }],
  ],

  markdown: {
    lineNumbers: true,
    config: (md) => {
      const defaultFence = md.renderer.rules.fence!
      md.renderer.rules.fence = (tokens, idx, options, env, self) => {
        const token = tokens[idx]
        if (token.info.trim().toLowerCase() === 'mermaid') {
          const encoded = encodeURIComponent(token.content)
          return `<MermaidDiagram code="${encoded}" />`
        }
        return defaultFence(tokens, idx, options, env, self)
      }
    },
  },

  themeConfig: {
    logo: '/logo.svg',
    siteTitle: 'NeteaseTSBot',
    socialLinks: [
      { icon: 'github', link: REPO_URL },
    ],
    search: {
      provider: 'local',
      options: {
        locales: {
          root: {
            translations: {
              button: { buttonText: '搜索文档', buttonAriaLabel: '搜索文档' },
              modal: {
                noResultsText: '未找到相关文档',
                resetButtonTitle: '清除查询条件',
                footer: { selectText: '选择', navigateText: '切换', closeText: '关闭' },
              },
            },
          },
          en: {
            translations: {
              button: { buttonText: 'Search docs', buttonAriaLabel: 'Search docs' },
              modal: {
                noResultsText: 'No matching results',
                resetButtonTitle: 'Clear query',
                footer: { selectText: 'select', navigateText: 'navigate', closeText: 'close' },
              },
            },
          },
        },
      },
    },
    editLink: {
      pattern: `${REPO_URL}/edit/main/docs-site/:path`,
      text: '在 GitHub 上改进此页',
    },
  },

  locales: {
    root: {
      label: '简体中文',
      lang: 'zh-CN',
      themeConfig: {
        nav: [
          { text: '快速开始', link: '/guide/getting-started', activeMatch: '/guide/' },
          { text: '网易云 API', link: '/config/netease-api', activeMatch: '/config/netease-api' },
          { text: '配置手册', link: '/config/basic', activeMatch: '/config/' },
          { text: '接口与生态', link: '/api/architecture', activeMatch: '/api/' },
          { text: '常见问题', link: '/faq/', activeMatch: '/faq/' },
          { text: '在线 Demo', link: DEMO_URL },
        ],
        sidebar: {
          '/guide/': [
            {
              text: '开始使用',
              items: [
                { text: '5 分钟快速上手', link: '/guide/getting-started' },
                { text: 'Windows 绿色一键包与下载', link: '/guide/windows-portable' },
                { text: '一键脚本部署（推荐）', link: '/guide/install-script' },
                { text: 'Docker Compose 部署', link: '/guide/docker' },
                { text: 'NAS / 面板应用商店', link: '/guide/nas' },
                { text: '源码安装与开发', link: '/guide/source' },
                { text: '多服务器统一管理', link: '/guide/multi-server' },
              ],
            },
            {
              text: '下一步配置',
              items: [
                { text: '首次登录与基础设置', link: '/config/basic' },
                { text: '网易云 API 仓库与一键启动', link: '/config/netease-api' },
                { text: '常见问题与排错', link: '/faq/' },
              ],
            },
          ],
          '/config/': [
            {
              text: '核心配置',
              items: [
                { text: '首次登录与基础设置', link: '/config/basic' },
                { text: '网易云 API 仓库与一键启动', link: '/config/netease-api' },
                { text: '全音源支持与音质配置', link: '/config/sources' },
                { text: '音效、闪避与语音行为', link: '/config/audio-and-voice' },
                { text: '聊天指令与 Discord 交互', link: '/config/commands' },
              ],
            },
          ],
          '/api/': [
            {
              text: '接口与生态',
              items: [
                { text: '系统架构与数据流', link: '/api/architecture' },
                { text: '外部 REST API 与鉴权', link: '/api/external-api' },
                { text: '生态集成（WebSpeak / TeamSpeakClaw）', link: '/api/ecosystem' },
              ],
            },
          ],
          '/faq/': [
            {
              text: '故障排查',
              items: [
                { text: '常见问题速查手册', link: '/faq/' },
                { text: '网易云 API 避坑与风控', link: '/config/netease-api' },
              ],
            },
          ],
        },
        outline: { label: '本页目录', level: [2, 3] },
        docFooter: { prev: '上一页', next: '下一页' },
        lastUpdated: { text: '最后更新于' },
        darkModeSwitchLabel: '主题切换',
        sidebarMenuLabel: '目录菜单',
        returnToTopLabel: '返回顶部',
        footer: {
          message: '基于 MIT 协议开源发布 · 文档站使用 VitePress 构建',
          copyright: 'Copyright © NeteaseTSBot Contributors',
        },
      },
    },
    en: {
      label: 'English',
      lang: 'en-US',
      link: '/en/',
      description: 'Open-source self-hosted TeamSpeak 3/6 & Discord multi-source music bot documentation',
      themeConfig: {
        nav: [
          { text: 'Guide', link: '/en/guide/getting-started', activeMatch: '/en/guide/' },
          { text: 'NetEase API', link: '/en/config/netease-api', activeMatch: '/en/config/netease-api' },
          { text: 'Configuration', link: '/en/config/basic', activeMatch: '/en/config/' },
          { text: 'API & Ecosystem', link: '/en/api/architecture', activeMatch: '/en/api/' },
          { text: 'FAQ', link: '/en/faq/', activeMatch: '/en/faq/' },
          { text: 'Live Demo', link: DEMO_URL },
        ],
        sidebar: {
          '/en/guide/': [
            {
              text: 'Getting Started',
              items: [
                { text: '5-Minute Quick Start', link: '/en/guide/getting-started' },
                { text: 'Windows Portable & Downloads', link: '/en/guide/windows-portable' },
                { text: 'One-Click Install Script', link: '/en/guide/install-script' },
                { text: 'Docker Compose Guide', link: '/en/guide/docker' },
                { text: 'NAS & App Stores', link: '/en/guide/nas' },
                { text: 'Source Build & Local Dev', link: '/en/guide/source' },
                { text: 'Multi-Server Deployment', link: '/en/guide/multi-server' },
              ],
            },
          ],
          '/en/config/': [
            {
              text: 'Configuration',
              items: [
                { text: 'First Login & Basic Setup', link: '/en/config/basic' },
                { text: 'NetEase API Repos & Launch', link: '/en/config/netease-api' },
                { text: 'Music Sources & Quality', link: '/en/config/sources' },
                { text: 'Audio FX & Voice Behavior', link: '/en/config/audio-and-voice' },
                { text: 'Chat Commands & Discord', link: '/en/config/commands' },
              ],
            },
          ],
          '/en/api/': [
            {
              text: 'API & Ecosystem',
              items: [
                { text: 'System Architecture', link: '/en/api/architecture' },
                { text: 'External REST API', link: '/en/api/external-api' },
                { text: 'Ecosystem (WebSpeak / TeamSpeakClaw)', link: '/en/api/ecosystem' },
              ],
            },
          ],
          '/en/faq/': [
            {
              text: 'Troubleshooting',
              items: [
                { text: 'FAQ & Troubleshooting', link: '/en/faq/' },
                { text: 'NetEase API Pitfalls', link: '/en/config/netease-api' },
              ],
            },
          ],
        },
        editLink: {
          pattern: `${REPO_URL}/edit/main/docs-site/:path`,
          text: 'Edit this page on GitHub',
        },
        outline: { label: 'On this page', level: [2, 3] },
        footer: {
          message: 'Released under the MIT License · Powered by VitePress',
          copyright: 'Copyright © NeteaseTSBot Contributors',
        },
      },
    },
  },
})

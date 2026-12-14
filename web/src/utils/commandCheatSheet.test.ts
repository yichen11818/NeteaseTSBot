import { describe, expect, it } from 'vitest'
import { buildCommandCheatSheet, primaryCommandPrefix } from './commandCheatSheet'

describe('commandCheatSheet', () => {
  it('resolves primary command prefix from comma-separated prefixes or requirePrefix flag', () => {
    expect(primaryCommandPrefix('!,.,/', false)).toBe('!')
    expect(primaryCommandPrefix(' . , / ', true)).toBe('.')
    expect(primaryCommandPrefix('', true)).toBe('!')
    expect(primaryCommandPrefix('', false)).toBe('')
  })

  it('builds Chinese announcement cheat sheet excluding disabled commands and honoring custom prefix', () => {
    const text = buildCommandCheatSheet({
      appName: 'Yumi TSBot',
      prefix: '!,/',
      requirePrefix: true,
      discordPrefix: '!',
      isEn: false,
      commands: [
        {
          id: 'play',
          category: 'playback',
          label_zh: '点歌播放',
          label_en: 'Play track',
          aliases: ['play', '点歌', 'p', 'extra'],
          enabled: true,
        },
        {
          id: 'disabled_cmd',
          category: 'system',
          label_zh: '禁用测试',
          label_en: 'Disabled',
          aliases: ['secret'],
          enabled: false,
        },
        {
          id: 'queue',
          category: 'queue',
          label_zh: '查看队列',
          label_en: 'Show queue',
          aliases: ['queue', '队列'],
          enabled: true,
        },
      ],
    })

    expect(text).toContain('=== Yumi TSBot 频道点歌指令速查表 ===')
    expect(text).toContain('必须携带前缀「!」')
    expect(text).toContain('!play / !点歌 / !p — 点歌播放')
    expect(text).not.toContain('!extra')
    expect(text).not.toContain('secret')
    expect(text).toContain('!queue / !队列 — 查看队列')
  })

  it('builds English announcement cheat sheet when isEn is true', () => {
    const text = buildCommandCheatSheet({
      appName: 'TSBot',
      prefix: '',
      requirePrefix: false,
      discordPrefix: '!',
      isEn: true,
      commands: [
        {
          id: 'skip',
          category: 'playback',
          label_zh: '切歌',
          label_en: 'Skip track',
          aliases: ['skip', 'next'],
          enabled: true,
        },
      ],
    })

    expect(text).toContain('=== TSBot Channel Music Command Cheat Sheet ===')
    expect(text).toContain('• skip / next — Skip track')
    expect(text).toContain('Spotify links')
  })
})

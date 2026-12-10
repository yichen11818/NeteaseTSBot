import { describe, expect, it } from 'vitest'
import { zhCN, type MessageKey } from './zh-CN'
import { enUS } from './en-US'
import {
  detectInitialLocale,
  normalizeLocale,
  setLocale,
  t,
  THEME_EN,
  SKIN_EN,
  LAYOUT_EN,
  SETTINGS_GROUP_EN,
  SETTINGS_FIELD_EN,
  formatSettingOption,
} from './index'
import { THEMES } from '../theme'
import { PLAYER_LAYOUTS, PLAYER_SKINS } from '../playerSkin'

function placeholders(text: string): string[] {
  return [...text.matchAll(/\{([a-zA-Z0-9_]+)\}/g)].map((m) => m[1]).sort()
}

describe('Web UI i18n', () => {
  it('has complete key and placeholder parity between zh-CN and en-US', () => {
    const zhKeys = Object.keys(zhCN).sort() as MessageKey[]
    const enKeys = Object.keys(enUS).sort() as MessageKey[]
    expect(enKeys).toEqual(zhKeys)
    for (const key of zhKeys) {
      expect(enUS[key].trim().length, `empty en-US value for ${key}`).toBeGreaterThan(0)
      expect(zhCN[key].trim().length, `empty zh-CN value for ${key}`).toBeGreaterThan(0)
      expect(placeholders(enUS[key]), `placeholder mismatch for ${key}`).toEqual(placeholders(zhCN[key]))
    }
  })

  it('covers every console theme, player skin, and layout in English', () => {
    for (const theme of THEMES) {
      expect(THEME_EN[theme.id], `missing theme EN: ${theme.id}`).toBeDefined()
    }
    for (const skin of PLAYER_SKINS) {
      expect(SKIN_EN[skin.id], `missing skin EN: ${skin.id}`).toBeDefined()
    }
    for (const layout of PLAYER_LAYOUTS) {
      expect(LAYOUT_EN[layout.id], `missing layout EN: ${layout.id}`).toBeDefined()
    }
  })

  it('detects locale with query > stored > navigator priority', () => {
    expect(normalizeLocale('en')).toBe('en-US')
    expect(normalizeLocale('zh-Hans-CN')).toBe('zh-CN')
    expect(detectInitialLocale('?lang=en', 'zh-CN', 'zh-CN')).toBe('en-US')
    expect(detectInitialLocale('?lang=zh', 'en-US', 'en-US')).toBe('zh-CN')
    expect(detectInitialLocale('', 'en-US', 'zh-CN')).toBe('en-US')
    expect(detectInitialLocale('', null, 'en-GB')).toBe('en-US')
    expect(detectInitialLocale('', null, 'zh-CN')).toBe('zh-CN')
    expect(detectInitialLocale('', null, 'fr-FR')).toBe('en-US')
  })

  it('interpolates parameters cleanly after switching locale', () => {
    setLocale('en-US')
    expect(t('queue.count', { count: 12 })).toBe('12 tracks')
    setLocale('zh-CN')
    expect(t('queue.count', { count: 12 })).toBe('共 12 首')
  })

  it('covers new runtime settings groups, fields, and spotify bridge target option labels', () => {
    expect(SETTINGS_GROUP_EN.commands?.label).toBe('Chat Commands')
    for (const key of [
      'voice.loudnorm_enabled',
      'voice.discord_slash_commands_enabled',
      'voice.discord_embed_player_enabled',
      'voice.discord_auto_leave_seconds',
      'backend.spotify_bridge_enabled',
      'backend.spotify_bridge_target',
      'backend.ytdlp_sponsorblock_enabled',
      'backend.ytdlp_sponsorblock_categories',
    ]) {
      expect(SETTINGS_FIELD_EN[key]?.label, `missing EN label for ${key}`).toBeTruthy()
      expect(SETTINGS_FIELD_EN[key]?.help, `missing EN help for ${key}`).toBeTruthy()
    }
    setLocale('zh-CN')
    expect(formatSettingOption('backend.spotify_bridge_target', 'netease')).toContain('网易云')
    expect(formatSettingOption('backend.spotify_bridge_target', 'auto')).toContain('自动')
    setLocale('en-US')
    expect(formatSettingOption('backend.spotify_bridge_target', 'netease')).toContain('Netease')
    expect(formatSettingOption('backend.spotify_bridge_target', 'kugou')).toContain('Kugou')
    setLocale('zh-CN')
  })
})

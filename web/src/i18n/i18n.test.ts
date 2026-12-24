import { describe, expect, it } from 'vitest'
import { zhCN, type MessageKey } from './zh-CN'
import { zhTW } from './zh-TW'
import { enUS } from './en-US'
import { jaJP } from './ja-JP'
import { koKR } from './ko-KR'
import { deDE } from './de-DE'
import { ruRU } from './ru-RU'
import {
  bi,
  detectInitialLocale,
  DICTIONARIES,
  formatSettingOption,
  formatSourceBadge,
  getSettingsFieldText,
  getSettingsGroupText,
  getThemeLabel,
  isEn,
  isZh,
  LAYOUT_EN,
  LOCALE_OPTIONS,
  localeMeta,
  normalizeLocale,
  PHRASE_TRANSLATIONS,
  setLocale,
  SETTINGS_FIELD_EN,
  SETTINGS_GROUP_EN,
  SKIN_EN,
  t,
  THEME_EN,
  toTraditionalZh,
  translateLayout,
  translateSkin,
  translateTheme,
  type LocaleId,
} from './index'
import { THEMES } from '../theme'
import { PLAYER_LAYOUTS, PLAYER_SKINS } from '../playerSkin'

function placeholders(text: string): string[] {
  return [...text.matchAll(/\{([a-zA-Z0-9_]+)\}/g)].map((m) => m[1]).sort()
}

const CJK_HAN_RE = /[\u4e00-\u9fff]/

const ALL_DICTIONARIES: Record<LocaleId, Record<MessageKey, string>> = {
  'zh-CN': zhCN,
  'zh-TW': zhTW,
  'en-US': enUS,
  'ja-JP': jaJP,
  'ko-KR': koKR,
  'de-DE': deDE,
  'ru-RU': ruRU,
}

describe('Web UI i18n (7 locales)', () => {
  it('has complete key, non-empty value, and placeholder parity across all 7 locales', () => {
    const zhKeys = Object.keys(zhCN).sort() as MessageKey[]
    expect(LOCALE_OPTIONS.map((item) => item.id)).toEqual([
      'zh-CN',
      'zh-TW',
      'en-US',
      'ja-JP',
      'ko-KR',
      'de-DE',
      'ru-RU',
    ])

    for (const [localeId, dict] of Object.entries(ALL_DICTIONARIES) as [LocaleId, Record<MessageKey, string>][]) {
      expect(DICTIONARIES[localeId]).toBe(dict)
      const keys = Object.keys(dict).sort() as MessageKey[]
      expect(keys, `key mismatch for ${localeId}`).toEqual(zhKeys)
      for (const key of zhKeys) {
        expect(dict[key].trim().length, `empty ${localeId} value for ${key}`).toBeGreaterThan(0)
        expect(placeholders(dict[key]), `placeholder mismatch for ${localeId}.${key}`).toEqual(placeholders(zhCN[key]))
      }
    }

    // Verify new feature keys exist
    for (const key of [
      'common.close',
      'nav.commandPalette',
      'nav.queueDrawer',
      'nav.shortcuts',
      'player.sleepTimer',
      'player.sleepOff',
      'player.sleepAfterTrack',
      'player.lyricOffset',
      'queue.deduplicate',
      'queue.shuffleOrder',
      'queue.totalDuration',
      'history.timeline',
      'history.insights',
      'settings.cachePanel',
      'settings.clearCache',
    ] as MessageKey[]) {
      expect(zhCN[key]).toBeTruthy()
    }
  })

  it('covers every console theme, player skin, and layout in English and all 7 locales', () => {
    for (const theme of THEMES) {
      expect(THEME_EN[theme.id], `missing theme EN: ${theme.id}`).toBeDefined()
    }
    for (const skin of PLAYER_SKINS) {
      expect(SKIN_EN[skin.id], `missing skin EN: ${skin.id}`).toBeDefined()
    }
    for (const layout of PLAYER_LAYOUTS) {
      expect(LAYOUT_EN[layout.id], `missing layout EN: ${layout.id}`).toBeDefined()
    }

    setLocale('zh-TW')
    expect(getThemeLabel('light', '浅色', '清爽的云白界面').name).toBe('淺色')
    expect(translateSkin('aurora', '极光', '深邃夜空上的流动极光').name).toBe('極光')
    expect(translateLayout('vinyl', '黑胶唱机', '黑胶', '模拟黑胶唱片').name).toBe('黑膠唱機')

    for (const loc of ['en-US', 'ja-JP', 'ko-KR', 'de-DE', 'ru-RU'] as LocaleId[]) {
      setLocale(loc)
      const themeLabel = getThemeLabel('midnight', '午夜', '深邃夜蓝紫底')
      expect(themeLabel.name).toBeTruthy()
      expect(themeLabel.summary).not.toMatch(CJK_HAN_RE)
      const skinLabel = translateSkin('flow', '流光', '流动渐变背景')
      expect(skinLabel.name).toBeTruthy()
      expect(skinLabel.summary).not.toMatch(CJK_HAN_RE)
      const layoutLabel = translateLayout('deck', '卡座磁带', '磁带', '透明磁带')
      expect(layoutLabel.name).toBeTruthy()
      expect(layoutLabel.summary).not.toMatch(CJK_HAN_RE)
    }

    setLocale('zh-CN')
  })

  it('normalizes and detects all 7 locales and aliases with query > stored > navigator priority', () => {
    // Simplified Chinese aliases
    expect(normalizeLocale('zh')).toBe('zh-CN')
    expect(normalizeLocale('zh-CN')).toBe('zh-CN')
    expect(normalizeLocale('zh_CN')).toBe('zh-CN')
    expect(normalizeLocale('zh-SG')).toBe('zh-CN')
    expect(normalizeLocale('zh-Hans')).toBe('zh-CN')
    expect(normalizeLocale('zh-Hans-CN')).toBe('zh-CN')

    // Traditional Chinese aliases
    expect(normalizeLocale('zh-TW')).toBe('zh-TW')
    expect(normalizeLocale('zh-HK')).toBe('zh-TW')
    expect(normalizeLocale('zh-MO')).toBe('zh-TW')
    expect(normalizeLocale('zh-Hant')).toBe('zh-TW')
    expect(normalizeLocale('zh-Hant-HK')).toBe('zh-TW')
    expect(normalizeLocale('tw')).toBe('zh-TW')

    // Japanese, Korean, German, Russian, English aliases
    expect(normalizeLocale('ja')).toBe('ja-JP')
    expect(normalizeLocale('ja-JP')).toBe('ja-JP')
    expect(normalizeLocale('jp')).toBe('ja-JP')
    expect(normalizeLocale('ko')).toBe('ko-KR')
    expect(normalizeLocale('ko-KR')).toBe('ko-KR')
    expect(normalizeLocale('kr')).toBe('ko-KR')
    expect(normalizeLocale('de')).toBe('de-DE')
    expect(normalizeLocale('de-DE')).toBe('de-DE')
    expect(normalizeLocale('de-AT')).toBe('de-DE')
    expect(normalizeLocale('de-CH')).toBe('de-DE')
    expect(normalizeLocale('ru')).toBe('ru-RU')
    expect(normalizeLocale('ru-RU')).toBe('ru-RU')
    expect(normalizeLocale('en')).toBe('en-US')
    expect(normalizeLocale('en-GB')).toBe('en-US')
    expect(normalizeLocale('fr-FR')).toBeNull()

    // Detection priority
    expect(detectInitialLocale('?lang=zh-HK', 'en-US', 'en-US')).toBe('zh-TW')
    expect(detectInitialLocale('?lang=jp', 'zh-CN', 'zh-CN')).toBe('ja-JP')
    expect(detectInitialLocale('?locale=kr', 'zh-CN', 'zh-CN')).toBe('ko-KR')
    expect(detectInitialLocale('?lang=de-AT', 'zh-CN', 'zh-CN')).toBe('de-DE')
    expect(detectInitialLocale('?lang=ru-RU', 'zh-CN', 'zh-CN')).toBe('ru-RU')
    expect(detectInitialLocale('?lang=en', 'zh-CN', 'zh-CN')).toBe('en-US')
    expect(detectInitialLocale('?lang=zh', 'en-US', 'en-US')).toBe('zh-CN')
    expect(detectInitialLocale('', 'de-DE', 'zh-CN')).toBe('de-DE')
    expect(detectInitialLocale('', null, 'zh-HK')).toBe('zh-TW')
    expect(detectInitialLocale('', null, 'ja-JP')).toBe('ja-JP')
    expect(detectInitialLocale('', null, 'ko-KR')).toBe('ko-KR')
    expect(detectInitialLocale('', null, 'de-AT')).toBe('de-DE')
    expect(detectInitialLocale('', null, 'ru-RU')).toBe('ru-RU')
    expect(detectInitialLocale('', null, 'en-GB')).toBe('en-US')
    expect(detectInitialLocale('', null, 'zh-CN')).toBe('zh-CN')
    expect(detectInitialLocale('', null, 'fr-FR')).toBe('en-US')
  })

  it('interpolates parameters cleanly and updates locale metadata across all 7 locales', () => {
    setLocale('zh-CN')
    expect(isZh.value).toBe(true)
    expect(isEn.value).toBe(false)
    expect(localeMeta.value.shortLabel).toBe('简中')
    expect(t('queue.count', { count: 12 })).toBe('共 12 首')

    setLocale('zh-TW')
    expect(isZh.value).toBe(true)
    expect(isEn.value).toBe(false)
    expect(localeMeta.value.shortLabel).toBe('繁中')
    expect(t('nav.queue')).toBe('播放佇列')

    setLocale('en-US')
    expect(isZh.value).toBe(false)
    expect(isEn.value).toBe(true)
    expect(localeMeta.value.shortLabel).toBe('EN')
    expect(t('queue.count', { count: 12 })).toBe('12 tracks')

    setLocale('ja-JP')
    expect(isZh.value).toBe(false)
    expect(isEn.value).toBe(true)
    expect(localeMeta.value.htmlLang).toBe('ja')
    expect(t('queue.count', { count: 12 })).toBe('全 12 曲')

    setLocale('ko-KR')
    expect(isEn.value).toBe(true)
    expect(localeMeta.value.htmlLang).toBe('ko')
    expect(t('queue.count', { count: 12 })).toBe('총 12곡')

    setLocale('de-DE')
    expect(isEn.value).toBe(true)
    expect(localeMeta.value.htmlLang).toBe('de')
    expect(t('queue.count', { count: 12 })).toBe('12 Titel')

    setLocale('ru-RU')
    expect(isEn.value).toBe(true)
    expect(localeMeta.value.htmlLang).toBe('ru')
    expect(t('queue.count', { count: 12 })).toBe('Треков: 12')

    setLocale('zh-CN')
  })

  it('localizes bi(zh, en) across all 7 locales without leaking Chinese into non-Chinese locales', () => {
    // Simplified -> Traditional conversion accuracy
    expect(toTraditionalZh('设置队列音频服务器缓存')).toBe('設定佇列音訊伺服器快取')
    expect(toTraditionalZh('恢复默认控制台连接')).toBe('恢復預設控制台連線')

    // Verify rich phrase dictionaries for ja/ko/de/ru
    for (const loc of ['ja-JP', 'ko-KR', 'de-DE', 'ru-RU'] as const) {
      const entries = Object.entries(PHRASE_TRANSLATIONS[loc])
      expect(entries.length, `${loc} phrase table too small`).toBeGreaterThanOrEqual(120)
      for (const [enKey, translated] of entries) {
        expect(translated.trim().length, `empty phrase translation for ${loc}:${enKey}`).toBeGreaterThan(0)
      }
    }

    const sampleZh = '输出音效'
    const sampleEn = 'Output Audio FX'
    const longZh = '这是仅用于测试的长说明文字，请查看服务器日志。'
    const longEn = 'Long technical diagnostic description for fallback verification.'

    setLocale('zh-CN')
    expect(bi(sampleZh, sampleEn)).toBe('输出音效')
    expect(bi('播放队列', 'Queue')).toBe('播放队列')

    setLocale('zh-TW')
    expect(bi('播放队列', 'Queue')).toBe('播放佇列')
    expect(bi('音频缓存设置', 'Audio Cache')).toBe('音訊快取設定')

    setLocale('en-US')
    expect(bi(sampleZh, sampleEn)).toBe('Output Audio FX')
    expect(bi(longZh, longEn)).toBe(longEn)

    for (const [loc, expectedFx] of [
      ['ja-JP', '出力オーディオ FX'],
      ['ko-KR', '출력 오디오 FX'],
      ['de-DE', 'Ausgabe-Audio-FX'],
      ['ru-RU', 'Выходные аудиоэффекты'],
    ] as const) {
      setLocale(loc)
      expect(bi(sampleZh, sampleEn)).toBe(expectedFx)
      // Unmapped prose falls back to English and NEVER leaks Chinese
      expect(bi(longZh, longEn)).toBe(longEn)
      expect(bi(longZh, longEn)).not.toMatch(CJK_HAN_RE)
    }

    setLocale('zh-CN')
  })

  it('covers runtime settings groups, fields (including bot_locale), source badges, and option labels', () => {
    expect(SETTINGS_GROUP_EN.commands?.label).toBe('Chat Commands')
    expect(SETTINGS_GROUP_EN.levels?.label).toBe('TS6 Level System')
    expect(SETTINGS_GROUP_EN.levels?.summary).toBeTruthy()
    expect(typeof SETTINGS_GROUP_EN.levels?.description).toBe('string')
    const EMOJI_RE = /[\u{1F300}-\u{1FAFF}\u2600-\u27BF]/u
    for (const [gid, meta] of Object.entries(SETTINGS_GROUP_EN)) {
      expect(meta.label, `missing EN group label for ${gid}`).toBeTruthy()
      expect(meta.summary, `missing EN group summary for ${gid}`).toBeTruthy()
      expect(EMOJI_RE.test(`${meta.label}${meta.summary}${meta.description}`), `emoji found in group ${gid}`).toBe(false)
    }
    for (const key of [
      'backend.bot_locale',
      'voice.loudnorm_enabled',
      'voice.ts3_avatar_enabled',
      'voice.ts3_dynamic_cover_avatar',
      'backend.ts_description_sync_enabled',
      'backend.chat_announce_enabled',
      'voice.discord_auto_join_enabled',
      'voice.discord_voice_status_enabled',
      'voice.discord_slash_commands_enabled',
      'voice.discord_embed_player_enabled',
      'voice.discord_auto_leave_seconds',
      'backend.netease_enabled',
      'backend.qqmusic_enabled',
      'backend.bilibili_enabled',
      'backend.ytdlp_enabled',
      'backend.direct_url_enabled',
      'backend.local_music_enabled',
      'backend.remove_played_from_queue',
      'backend.spotify_bridge_enabled',
      'backend.spotify_bridge_target',
      'backend.ytdlp_sponsorblock_enabled',
      'backend.ytdlp_sponsorblock_categories',
      'backend.levels_enabled',
      'backend.levels_webquery_url',
      'backend.levels_api_key',
      'backend.levels_server_id',
      'backend.levels_poll_seconds',
      'backend.levels_db',
      'backend.levels_thresholds',
      'backend.levels_protected_groups',
      'backend.levels_excluded_uids',
      'backend.levels_afk_channels',
    ]) {
      expect(SETTINGS_FIELD_EN[key]?.label, `missing EN label for ${key}`).toBeTruthy()
      expect(EMOJI_RE.test(`${SETTINGS_FIELD_EN[key]?.label || ''}${SETTINGS_FIELD_EN[key]?.help || ''}`), `emoji found in field ${key}`).toBe(false)
    }

    setLocale('zh-CN')
    expect(formatSettingOption('backend.spotify_bridge_target', 'netease')).toContain('网易云')
    expect(formatSettingOption('backend.spotify_bridge_target', 'auto')).toContain('自动')
    expect(formatSourceBadge('local')).toBe('本地')

    setLocale('zh-TW')
    expect(formatSourceBadge('local')).toBe('本機')
    expect(
      getSettingsGroupText('teamspeak', {
        label: 'TeamSpeak 连接',
        summary: '服务器与频道',
        description: '设置语音服务器和频道',
      }).label,
    ).toBe('TeamSpeak 連線')
    expect(
      getSettingsFieldText('backend.bot_locale', {
        label: '机器人回复语言',
        help: '设置频道聊天回复使用的语言',
      }).label,
    ).toBe('機器人回覆語言')

    setLocale('en-US')
    expect(formatSettingOption('backend.spotify_bridge_target', 'netease')).toContain('Netease')
    expect(formatSettingOption('backend.spotify_bridge_target', 'kugou')).toContain('Kugou')
    expect(formatSourceBadge('local')).toBe('Local')

    setLocale('de-DE')
    expect(formatSourceBadge('local')).toBe('Lokal')
    const deGroup = getSettingsGroupText('commands', {
      label: '聊天指令',
      summary: '前缀与别名',
      description: '配置聊天指令',
    })
    expect(deGroup.label).toBe('Chat-Befehle')
    expect(deGroup.description).not.toMatch(CJK_HAN_RE)
    const deField = getSettingsFieldText('backend.bot_locale', {
      label: '机器人回复语言',
      help: '中文说明',
    })
    expect(deField.label).toBe('Sprache der Bot-Chatantworten')
    expect(deField.help).not.toMatch(CJK_HAN_RE)

    setLocale('zh-CN')
  })
})

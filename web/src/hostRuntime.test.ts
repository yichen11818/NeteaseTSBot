import { describe, expect, it } from 'vitest'
import {
  getHostPreferredLanguage,
  getHostPreferredTheme,
  hostCookieConfigRoute,
  hostDatabaseName,
  hostStorageKey,
  hostSupportsRealtimeEvents,
  onHostLanguageChange,
  onHostThemeChange,
  useHostStatusBanner,
} from './hostRuntime'

describe('hostRuntime standalone contract', () => {
  it('exposes stable no-op defaults for standalone builds without altering storage keys', () => {
    expect(hostStorageKey('tsbot-theme-mode')).toBe('tsbot-theme-mode')
    expect(hostDatabaseName('tsbot_likes_cache_db')).toBe('tsbot_likes_cache_db')
    expect(getHostPreferredTheme()).toBeNull()
    expect(getHostPreferredLanguage()).toBeNull()
    expect(hostSupportsRealtimeEvents()).toBe(true)
    expect(hostCookieConfigRoute((zh) => zh)).toBeNull()
    expect(useHostStatusBanner((zh) => zh).value).toBeNull()

    expect(() => onHostThemeChange(() => {})).not.toThrow()
    expect(() => onHostLanguageChange(() => {})).not.toThrow()
  })
})

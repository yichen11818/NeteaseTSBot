import { describe, expect, it } from 'vitest'
import {
  DEFAULT_SOURCE_FEATURES,
  getEnabledSearchPlatforms,
  getEnabledUniversalModes,
  hasAnyUniversalSource,
  parseSourceFeatures,
  resolveSelectedPlatform,
  resolveUniversalMode,
} from './sourceFeatures'

describe('sourceFeatures', () => {
  it('defaults omitted flags to backward-compatible values', () => {
    expect(parseSourceFeatures({})).toEqual(DEFAULT_SOURCE_FEATURES)
    expect(parseSourceFeatures(null)).toEqual(DEFAULT_SOURCE_FEATURES)
    expect(parseSourceFeatures({ kugou_enabled: true })).toMatchObject({
      netease_enabled: true,
      qqmusic_enabled: true,
      bilibili_enabled: true,
      kugou_enabled: true,
      jellyfin_enabled: false,
      ytdlp_enabled: true,
      direct_url_enabled: true,
      local_music_enabled: true,
      upload_media_enabled: false,
      spotify_bridge_enabled: true,
    })
  })

  it('hides disabled platforms and auto-switches active platform to the first enabled one', () => {
    const flags = parseSourceFeatures({
      netease_enabled: false,
      qqmusic_enabled: true,
      kugou_enabled: false,
      bilibili_enabled: true,
      ytdlp_enabled: false,
      direct_url_enabled: true,
      local_music_enabled: false,
    })
    expect(getEnabledSearchPlatforms(flags)).toEqual(['qqmusic', 'bilibili', 'url'])
    expect(hasAnyUniversalSource(flags)).toBe(true)
    expect(resolveSelectedPlatform('netease', flags)).toBe('qqmusic')
    expect(resolveSelectedPlatform('bilibili', flags)).toBe('bilibili')
    expect(resolveSelectedPlatform('ytdlp', flags)).toBe('qqmusic')
  })

  it('hides universal source only when all three universal flags are false', () => {
    const onlyLocal = parseSourceFeatures({
      ytdlp_enabled: false,
      direct_url_enabled: false,
      local_music_enabled: true,
    })
    expect(hasAnyUniversalSource(onlyLocal)).toBe(true)
    expect(
      getEnabledUniversalModes({
        ytdlpEnabled: false,
        directUrlEnabled: false,
        localMusicEnabled: true,
      }),
    ).toEqual(['local'])
    expect(
      resolveUniversalMode('ytdlp', {
        ytdlpEnabled: false,
        directUrlEnabled: false,
        localMusicEnabled: true,
      }),
    ).toBe('local')

    const noneUniversal = parseSourceFeatures({
      ytdlp_enabled: false,
      direct_url_enabled: false,
      local_music_enabled: false,
    })
    expect(hasAnyUniversalSource(noneUniversal)).toBe(false)
    expect(
      resolveUniversalMode('ytdlp', {
        ytdlpEnabled: false,
        directUrlEnabled: false,
        localMusicEnabled: false,
      }),
    ).toBeNull()
  })

  it('returns null when every source is disabled', () => {
    const allDisabled = parseSourceFeatures({
      netease_enabled: false,
      qqmusic_enabled: false,
      bilibili_enabled: false,
      kugou_enabled: false,
      jellyfin_enabled: false,
      ytdlp_enabled: false,
      direct_url_enabled: false,
      local_music_enabled: false,
      upload_media_enabled: false,
    })
    expect(getEnabledSearchPlatforms(allDisabled)).toEqual([])
    expect(resolveSelectedPlatform('netease', allDisabled)).toBeNull()
  })
})

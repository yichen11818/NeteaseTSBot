import { describe, expect, it } from 'vitest'
import { detectSharePlatform, isSharePlatformEnabled, looksLikeShareText } from './shareDetect'

describe('looksLikeShareText', () => {
  it('recognizes Netease, QQ Music, Bilibili, Kugou and YouTube share copy', () => {
    expect(looksLikeShareText('分享周杰伦的单曲《晴天》https://163cn.tv/abc123 (@网易云音乐)')).toBe(true)
    expect(looksLikeShareText('https://music.163.com/#/song?id=186016')).toBe(true)
    expect(looksLikeShareText('分享一首歌 https://c6.y.qq.com/base/fcgi-bin/u?__=xyz123')).toBe(true)
    expect(looksLikeShareText('【视频】https://b23.tv/BV1xx411c7mD')).toBe(true)
    expect(looksLikeShareText('酷狗分享 https://t1.kugou.com/song.html?id=abc')).toBe(true)
    expect(looksLikeShareText('https://youtu.be/dQw4w9WgXcQ')).toBe(true)
  })

  it('recognizes Spotify track, localized, playlist, album and spotify.link URLs', () => {
    expect(looksLikeShareText('https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT?si=abc123')).toBe(true)
    expect(looksLikeShareText('分享一首好歌 https://open.spotify.com/intl-zh/track/4cOdK2wGLETKBW3PvgPWqT')).toBe(true)
    expect(looksLikeShareText('https://open.spotify.com/intl-en-GB/playlist/37i9dQZF1DXcBWIGoYBM5M')).toBe(true)
    expect(looksLikeShareText('https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M?si=xyz')).toBe(true)
    expect(looksLikeShareText('https://open.spotify.com/album/1DFixLWuPkv3KT3TnV35m3')).toBe(true)
    expect(looksLikeShareText('Listen: https://spotify.link/aBcDeF123_45')).toBe(true)
  })

  it('rejects spoofed or unsupported Spotify-like URLs', () => {
    expect(looksLikeShareText('https://open.spotify.com.evil.com/track/4cOdK2wGLETKBW3PvgPWqT')).toBe(false)
    expect(looksLikeShareText('https://evil-open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT')).toBe(false)
    expect(looksLikeShareText('https://evil.spotify.link/abc123')).toBe(false)
    expect(looksLikeShareText('https://spotify.link.evil.com/abc123')).toBe(false)
    expect(looksLikeShareText('https://evil.com/?u=https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT')).toBe(false)
    expect(looksLikeShareText('https://open.spotify.com/user/someone')).toBe(false)
    expect(looksLikeShareText('https://open.spotify.com/artist/0OdUWJ0sBjDrqHygGUXeCF')).toBe(false)
    expect(looksLikeShareText('https://open.spotify.com/track/')).toBe(false)
    expect(looksLikeShareText('https://spotify.link/')).toBe(false)
  })

  it('does not treat plain keywords or unrelated text as share links', () => {
    expect(looksLikeShareText('')).toBe(false)
    expect(looksLikeShareText('周杰伦 晴天')).toBe(false)
    expect(looksLikeShareText('https://example.com/about')).toBe(false)
  })

  it('detects share platforms and respects disabled source / spotify bridge flags', () => {
    expect(detectSharePlatform('https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT')).toBe('spotify')
    expect(detectSharePlatform('https://music.163.com/#/song?id=186016')).toBe('netease')
    expect(detectSharePlatform('https://c6.y.qq.com/base/fcgi-bin/u?__=xyz123')).toBe('qqmusic')
    expect(detectSharePlatform('https://b23.tv/BV1xx411c7mD')).toBe('bilibili')
    expect(detectSharePlatform('https://t1.kugou.com/song.html?id=abc')).toBe('kugou')
    expect(detectSharePlatform('https://youtu.be/dQw4w9WgXcQ')).toBe('ytdlp')

    expect(
      looksLikeShareText('https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT', {
        spotifyBridgeEnabled: false,
      }),
    ).toBe(false)
    expect(
      looksLikeShareText('https://music.163.com/#/song?id=186016', {
        neteaseEnabled: false,
      }),
    ).toBe(false)
    expect(
      looksLikeShareText('https://youtu.be/dQw4w9WgXcQ', {
        ytdlpEnabled: false,
      }),
    ).toBe(false)
    expect(isSharePlatformEnabled('bilibili', { bilibiliEnabled: false })).toBe(false)
    expect(isSharePlatformEnabled('bilibili', { neteaseEnabled: false })).toBe(true)
  })
})

import { describe, expect, it } from 'vitest'
import { looksLikeShareText } from './shareDetect'

describe('looksLikeShareText', () => {
  it('recognizes Netease, QQ Music, Bilibili, Kugou and YouTube share copy', () => {
    expect(looksLikeShareText('分享周杰伦的单曲《晴天》https://163cn.tv/abc123 (@网易云音乐)')).toBe(true)
    expect(looksLikeShareText('https://music.163.com/#/song?id=186016')).toBe(true)
    expect(looksLikeShareText('分享一首歌 https://c6.y.qq.com/base/fcgi-bin/u?__=xyz123')).toBe(true)
    expect(looksLikeShareText('【视频】https://b23.tv/BV1xx411c7mD')).toBe(true)
    expect(looksLikeShareText('酷狗分享 https://t1.kugou.com/song.html?id=abc')).toBe(true)
    expect(looksLikeShareText('https://youtu.be/dQw4w9WgXcQ')).toBe(true)
  })

  it('does not treat plain keywords or unrelated text as share links', () => {
    expect(looksLikeShareText('')).toBe(false)
    expect(looksLikeShareText('周杰伦 晴天')).toBe(false)
    expect(looksLikeShareText('https://example.com/about')).toBe(false)
  })
})

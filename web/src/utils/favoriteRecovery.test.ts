import { describe, expect, it } from 'vitest'
import {
  isDeadTrackIdError,
  isRecoverablePlaybackError,
  scoreTrackMatch,
  shouldPreferQqFirst,
} from './favoriteRecovery'
import { buildNeteaseQueuePayload } from './queue'

describe('favoriteRecovery', () => {
  it('classifies recoverable playback errors vs non-recoverable system errors', () => {
    expect(isRecoverablePlaybackError(new Error('netease track not found (song removed/unavailable)'))).toBe(true)
    expect(isRecoverablePlaybackError(new Error('HTTP 404 Not Found'))).toBe(true)
    expect(isRecoverablePlaybackError(new Error('netease track requires VIP/paid account'))).toBe(true)
    expect(isRecoverablePlaybackError(new Error('酷狗未返回可播放链接（可能需要 VIP 或登录态）'))).toBe(true)

    expect(isRecoverablePlaybackError(new Error('HTTP 401 Unauthorized'))).toBe(false)
    expect(isRecoverablePlaybackError(new Error('409 playback request was superseded'))).toBe(false)
    expect(isRecoverablePlaybackError(new Error('429 操作过于频繁'))).toBe(false)
    expect(isRecoverablePlaybackError(new Error('Failed to fetch'))).toBe(false)
  })

  it('distinguishes dead track IDs (404/removed) from temporary VIP/403 errors', () => {
    expect(isDeadTrackIdError(new Error('netease track not found (song removed/unavailable)'))).toBe(true)
    expect(isDeadTrackIdError(new Error('HTTP 404'))).toBe(true)
    expect(isDeadTrackIdError(new Error('netease track requires VIP/paid account'))).toBe(false)
  })

  it('detects legacy QQ Music bookmarks by gtimg/y.qq.com artwork URLs', () => {
    expect(shouldPreferQqFirst({ artwork_url: 'https://y.gtimg.cn/music/photo_new/T002R300x300M000abc.jpg' })).toBe(true)
    expect(shouldPreferQqFirst({ al: { picUrl: 'https://p1.music.126.net/abc.jpg' } })).toBe(false)
  })

  it('scores track candidates accurately while rejecting instrumentals and wrong artists', () => {
    const exact = scoreTrackMatch({ title: '晴天', artist: '周杰伦' }, { title: '晴天', artist: '周杰伦' })
    const live = scoreTrackMatch({ title: '晴天', artist: '周杰伦' }, { title: '晴天 (Live)', artist: '周杰伦' })
    expect(exact).toBeGreaterThanOrEqual(150)
    expect(exact).toBeGreaterThan(live)

    expect(scoreTrackMatch({ title: '晴天', artist: '周杰伦' }, { title: '晴天 (伴奏)', artist: '周杰伦' })).toBe(-1)
    expect(scoreTrackMatch({ title: '晴天', artist: '周杰伦' }, { title: '晴天 (Instrumental)', artist: '周杰伦' })).toBe(-1)
    expect(scoreTrackMatch({ title: '晴天', artist: '周杰伦' }, { title: '晴天 (Live)', artist: '某翻唱' })).toBe(-1)
    expect(scoreTrackMatch({ title: '爱', artist: '周杰伦' }, { title: '爱', artist: '陌生歌手' })).toBe(-1)
  })

  it('buildNeteaseQueuePayload prefers canonical song_id or track_id over raw numeric id', () => {
    const bySongId = buildNeteaseQueuePayload({
      id: 12,
      song_id: '407450218',
      name: '有理想',
      ar: [{ name: '李荣浩' }],
    }, true)
    expect(bySongId.song_id).toBe('407450218')

    const byTrackId = buildNeteaseQueuePayload({
      id: 12,
      track_id: 'netease:186016',
      name: '晴天',
      ar: [{ name: '周杰伦' }],
    }, true)
    expect(byTrackId.song_id).toBe('186016')

    const byFallbackId = buildNeteaseQueuePayload({
      id: 1901371647,
      name: '孤勇者',
    }, false)
    expect(byFallbackId.song_id).toBe('1901371647')
  })
})

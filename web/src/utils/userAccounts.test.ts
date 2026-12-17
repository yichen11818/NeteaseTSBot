import { beforeEach, describe, expect, it } from 'vitest'
import {
  bilibiliUserHeaders,
  clearUserBilibiliCookie,
  clearUserNeteaseCookie,
  clearUserQqCookie,
  getUserBilibiliCookie,
  getUserNeteaseCookie,
  getUserQqCookie,
  getUserQqExpiresAt,
  getUserQqSession,
  hasUserQqRenewal,
  qqUserHeaders,
  sanitizeLocalNeteaseCookie,
  setUserBilibiliCookie,
  setUserNeteaseCookie,
  setUserQqCookie,
  setUserQqSession,
  shouldRefreshUserQqSession,
} from './userAccounts'
import {
  clearPlatformCache,
  compactQqLikesData,
  currentPlatformCacheKey,
  readPlatformCache,
  writePlatformCache,
} from './likesCache'
import { filterLikedSongs } from './likesSearch'

function createMemoryStorage(): Storage {
  const store = new Map<string, string>()
  return {
    get length() {
      return store.size
    },
    clear() {
      store.clear()
    },
    getItem(key: string) {
      return store.has(key) ? store.get(key)! : null
    },
    key(index: number) {
      return Array.from(store.keys())[index] ?? null
    },
    removeItem(key: string) {
      store.delete(key)
    },
    setItem(key: string, value: string) {
      store.set(key, String(value))
    },
  }
}

describe('userAccounts browser-local storage and renewal helpers', () => {
  beforeEach(() => {
    const storage = createMemoryStorage()
    Object.defineProperty(globalThis, 'localStorage', {
      value: storage,
      configurable: true,
      writable: true,
    })
  })

  it('stores, prunes, renews, and clears personal cookies independently per platform', () => {
    expect(getUserNeteaseCookie()).toBe('')
    expect(getUserQqCookie()).toBe('')
    expect(getUserBilibiliCookie()).toBe('')
    expect(qqUserHeaders()).toEqual({})
    expect(bilibiliUserHeaders()).toEqual({})
    expect(hasUserQqRenewal()).toBe(false)

    // Allowlist pruning strips irrelevant cookies for NetEase
    expect(sanitizeLocalNeteaseCookie('Cookie: MUSIC_U=ne-1; __csrf=c1; _ga=junk')).toBe('MUSIC_U=ne-1; __csrf=c1')

    setUserNeteaseCookie('  MUSIC_U=ne-user-1; junk=123  ')
    setUserQqCookie('  uin=o20002; qqmusic_key=qq-user-2  ')
    const nowSec = Math.floor(Date.now() / 1000)
    setUserQqSession('fernet_bundle_v1', nowSec + 12 * 3600)
    setUserBilibiliCookie('  SESSDATA=bili-user-3; DedeUserID=7788  ')

    expect(getUserNeteaseCookie()).toBe('MUSIC_U=ne-user-1')
    expect(getUserQqCookie()).toBe('uin=o20002; qqmusic_key=qq-user-2')
    expect(getUserQqSession()).toBe('fernet_bundle_v1')
    expect(hasUserQqRenewal()).toBe(true)
    expect(getUserQqExpiresAt()).toBe((nowSec + 12 * 3600) * 1000)
    // Within 24h lead time -> should proactively refresh
    expect(shouldRefreshUserQqSession(nowSec * 1000)).toBe(true)
    // Far future expiry (72h) -> no refresh needed yet
    setUserQqSession('fernet_bundle_v1', nowSec + 72 * 3600)
    expect(shouldRefreshUserQqSession(nowSec * 1000)).toBe(false)

    expect(qqUserHeaders()).toEqual({
      'X-QQMusic-Cookie': 'uin=o20002; qqmusic_key=qq-user-2',
      'X-QQMusic-Session': 'fernet_bundle_v1',
    })
    expect(bilibiliUserHeaders()).toEqual({ 'X-Bilibili-Cookie': 'SESSDATA=bili-user-3; DedeUserID=7788' })

    clearUserQqCookie()
    expect(getUserQqCookie()).toBe('')
    expect(getUserQqSession()).toBe('')
    expect(getUserQqExpiresAt()).toBeNull()
    expect(qqUserHeaders()).toEqual({})
    expect(getUserNeteaseCookie()).toBe('MUSIC_U=ne-user-1')
    expect(getUserBilibiliCookie()).toBe('SESSDATA=bili-user-3; DedeUserID=7788')

    setUserBilibiliCookie('   ')
    expect(getUserBilibiliCookie()).toBe('')
    expect(bilibiliUserHeaders()).toEqual({})

    clearUserNeteaseCookie()
    expect(getUserNeteaseCookie()).toBe('')
  })

  it('compacts QQ Music likes, caches per-cookie in platform cache, and filters via WeakMap haystack', async () => {
    const compacted = compactQqLikesData({
      logged_in: true,
      uin: '10001',
      nickname: 'Alice',
      liked_playlist_id: '6464',
      total: 2,
      songs: [
        {
          id: 1,
          song_mid: '001AAA',
          name: '晴天',
          title: '晴天',
          artist: '周杰伦',
          ar: [{ name: '周杰伦' }],
          album: '叶惠美',
          al: { name: '叶惠美', picUrl: 'https://img/1.jpg' },
          artwork_url: 'https://img/1.jpg',
          dt: 269000,
          duration_ms: 269000,
        },
        {
          id: 2,
          song_mid: '002BBB',
          name: '稻香',
          artist: '周杰伦',
          album: '魔杰座',
          artwork_url: 'https://img/2.jpg',
          dt: 223000,
        },
      ],
      playlists: [],
    })
    expect(compacted.songs).toHaveLength(2)
    expect(compacted.songs[0]).not.toHaveProperty('ar')
    expect(compacted.songs[0]).not.toHaveProperty('al')

    const key = currentPlatformCacheKey('qqmusic')
    await writePlatformCache(key, 'cookie-a', compacted)
    expect(await readPlatformCache(key, 'cookie-a')).toEqual(compacted)
    // Different cookie hash must miss cache
    expect(await readPlatformCache(key, 'cookie-b')).toBeNull()
    await clearPlatformCache(key)

    // Precomputed WeakMap haystack works with flat QQ fields (artist/album)
    expect(filterLikedSongs(compacted.songs, '叶惠美')).toHaveLength(1)
    expect(filterLikedSongs(compacted.songs, '周杰伦')).toHaveLength(2)
  })
})

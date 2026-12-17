import { beforeEach, describe, expect, it } from 'vitest'
import {
  bilibiliUserHeaders,
  clearUserBilibiliCookie,
  clearUserNeteaseCookie,
  clearUserQqCookie,
  getUserBilibiliCookie,
  getUserNeteaseCookie,
  getUserQqCookie,
  qqUserHeaders,
  setUserBilibiliCookie,
  setUserNeteaseCookie,
  setUserQqCookie,
} from './userAccounts'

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

describe('userAccounts browser-local storage helpers', () => {
  beforeEach(() => {
    const storage = createMemoryStorage()
    Object.defineProperty(globalThis, 'localStorage', {
      value: storage,
      configurable: true,
      writable: true,
    })
  })

  it('stores, trims, and clears personal cookies independently per platform', () => {
    expect(getUserNeteaseCookie()).toBe('')
    expect(getUserQqCookie()).toBe('')
    expect(getUserBilibiliCookie()).toBe('')
    expect(qqUserHeaders()).toEqual({})
    expect(bilibiliUserHeaders()).toEqual({})

    setUserNeteaseCookie('  MUSIC_U=ne-user-1  ')
    setUserQqCookie('  uin=o20002; qqmusic_key=qq-user-2  ')
    setUserBilibiliCookie('  SESSDATA=bili-user-3; DedeUserID=7788  ')

    expect(getUserNeteaseCookie()).toBe('MUSIC_U=ne-user-1')
    expect(getUserQqCookie()).toBe('uin=o20002; qqmusic_key=qq-user-2')
    expect(getUserBilibiliCookie()).toBe('SESSDATA=bili-user-3; DedeUserID=7788')
    expect(qqUserHeaders()).toEqual({ 'X-QQMusic-Cookie': 'uin=o20002; qqmusic_key=qq-user-2' })
    expect(bilibiliUserHeaders()).toEqual({ 'X-Bilibili-Cookie': 'SESSDATA=bili-user-3; DedeUserID=7788' })

    clearUserQqCookie()
    expect(getUserQqCookie()).toBe('')
    expect(qqUserHeaders()).toEqual({})
    expect(getUserNeteaseCookie()).toBe('MUSIC_U=ne-user-1')
    expect(getUserBilibiliCookie()).toBe('SESSDATA=bili-user-3; DedeUserID=7788')

    setUserBilibiliCookie('   ')
    expect(getUserBilibiliCookie()).toBe('')
    expect(bilibiliUserHeaders()).toEqual({})

    clearUserNeteaseCookie()
    expect(getUserNeteaseCookie()).toBe('')
  })
})

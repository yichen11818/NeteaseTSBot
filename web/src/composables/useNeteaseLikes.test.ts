import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const cacheKey = 'tsbot:server:local:tsbot_likes_cache'

interface FakeIdbOptions {
  failOpen?: boolean
  throwOnOpen?: boolean
  failPut?: boolean
  throwOnPut?: boolean
}

function createFakeIndexedDb(initialRecords: Record<string, any> = {}, options: FakeIdbOptions = {}) {
  const stores = new Map<string, Map<string, any>>()
  let initialized = false
  if (Object.keys(initialRecords).length > 0) {
    stores.set('likes', new Map(Object.entries(initialRecords)))
    initialized = true
  }

  const factory = {
    open: vi.fn((_name: string, _version?: number) => {
      if (options.throwOnOpen) {
        throw new DOMException('IndexedDB blocked in private mode', 'SecurityError')
      }
      const req: any = {
        result: null,
        error: null,
        onupgradeneeded: null,
        onsuccess: null,
        onerror: null,
        onblocked: null,
      }
      queueMicrotask(() => {
        if (options.failOpen) {
          req.error = new DOMException('Open failed', 'UnknownError')
          req.onerror?.({ target: req })
          return
        }
        const db: any = {
          onversionchange: null,
          onclose: null,
          close: vi.fn(),
          objectStoreNames: {
            contains: (name: string) => stores.has(name),
          },
          createObjectStore: (name: string) => {
            if (!stores.has(name)) stores.set(name, new Map())
            return {}
          },
          transaction: (storeName: string, _mode: string) => {
            const storeMap = stores.get(storeName)
            if (!storeMap) throw new DOMException('Store not found', 'NotFoundError')
            const tx: any = {
              oncomplete: null,
              onerror: null,
              onabort: null,
              objectStore: () => ({
                get: (key: string) => {
                  const getReq: any = { result: undefined, onsuccess: null, onerror: null }
                  queueMicrotask(() => {
                    const value = storeMap.get(key)
                    getReq.result = value ? structuredClone(value) : undefined
                    getReq.onsuccess?.({ target: getReq })
                    tx.oncomplete?.({ target: tx })
                  })
                  return getReq
                },
                put: (record: any) => {
                  if (options.throwOnPut) {
                    throw new DOMException('Quota exceeded', 'QuotaExceededError')
                  }
                  const putReq: any = { result: undefined, error: null, onsuccess: null, onerror: null }
                  queueMicrotask(() => {
                    if (options.failPut) {
                      putReq.error = new DOMException('Quota exceeded', 'QuotaExceededError')
                      putReq.onerror?.({ target: putReq })
                      tx.onabort?.({ target: tx })
                      return
                    }
                    storeMap.set(record.key, structuredClone(record))
                    putReq.result = record.key
                    putReq.onsuccess?.({ target: putReq })
                    tx.oncomplete?.({ target: tx })
                  })
                  return putReq
                },
                delete: (key: string) => {
                  const delReq: any = { result: undefined, onsuccess: null, onerror: null }
                  queueMicrotask(() => {
                    storeMap.delete(key)
                    delReq.onsuccess?.({ target: delReq })
                    tx.oncomplete?.({ target: tx })
                  })
                  return delReq
                },
              }),
            }
            return tx
          },
        }
        req.result = db
        if (!initialized) {
          initialized = true
          req.onupgradeneeded?.({ target: req })
        }
        req.onsuccess?.({ target: req })
      })
      return req
    }),
  }

  return { factory, stores }
}

function createLocalStorageMock(entries: Array<[string, string]>, options: { throwOnSet?: boolean } = {}) {
  const store = new Map<string, string>(entries)
  return {
    store,
    api: {
      get length() {
        return store.size
      },
      key: (index: number) => Array.from(store.keys())[index] ?? null,
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => {
        if (options.throwOnSet) {
          throw new DOMException(
            `Failed to execute 'setItem' on 'Storage': Setting the value of '${key}' exceeded the quota.`,
            'QuotaExceededError',
          )
        }
        store.set(key, value)
      },
      removeItem: (key: string) => store.delete(key),
    },
  }
}

beforeEach(() => {
  vi.stubEnv('VITE_DEMO_MODE', 'false')
  vi.stubGlobal('window', { location: { pathname: '/s/local/likes' } })
  const { api } = createLocalStorageMock([['tsbot:server:local:tsbot_user_netease_cookie', 'cookie']])
  vi.stubGlobal('localStorage', api)
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllEnvs()
  vi.unstubAllGlobals()
  vi.resetModules()
})

describe('Netease likes loading', () => {
  it('discards the old first-page localStorage cache before loading the full collection', async () => {
    localStorage.setItem(cacheKey, JSON.stringify({
      timestamp: Date.now(), data: { songs: [{ id: 1 }], total: 401, has_more: true, limit: 200 },
    }))
    const data = { songs: Array.from({ length: 401 }, (_, id) => ({ id })), has_more: false }
    const fetch = vi.fn().mockImplementation(() => Promise.resolve(new Response(JSON.stringify(data))))
    vi.stubGlobal('fetch', fetch)
    const { useNeteaseLikes } = await import('./useNeteaseLikes')
    const likes = useNeteaseLikes()
    await likes.load()
    expect(likes.likes.value?.songs).toHaveLength(401)
    expect(localStorage.getItem(cacheKey)).toBeNull()
    expect(fetch).toHaveBeenCalledOnce()
    await likes.load()
    expect(fetch).toHaveBeenCalledOnce()
    await likes.load(true)
    expect(fetch).toHaveBeenCalledTimes(2)
  })

  it('does not cache an incomplete response as a complete collection', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({
      songs: [{ id: 1 }], has_more: true,
    }))))
    const { useNeteaseLikes } = await import('./useNeteaseLikes')
    const likes = useNeteaseLikes()
    await likes.load()
    expect(likes.error.value).toContain('未完整加载')
    expect(likes.likes.value).toBeNull()
    expect(localStorage.getItem(cacheKey)).toBeNull()
  })

  it('does not reuse cached account data after logout', async () => {
    const fakeIdb = createFakeIndexedDb()
    vi.stubGlobal('indexedDB', fakeIdb.factory)
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({
      songs: [{ id: 1, name: 'Song 1' }], has_more: false,
    }))))
    const { useNeteaseLikes } = await import('./useNeteaseLikes')
    const likes = useNeteaseLikes()
    await likes.load()
    expect(likes.likes.value?.songs).toHaveLength(1)

    localStorage.removeItem('tsbot:server:local:tsbot_user_netease_cookie')
    await likes.load()
    expect(likes.error.value).toContain('Cookie')
    expect(likes.likes.value).toBeNull()
    expect(fakeIdb.stores.get('likes')?.has(cacheKey)).toBe(false)
  })

  it('loads the full collection for the current server so sorting applies to every favorite', async () => {
    vi.stubGlobal('window', { location: { pathname: '/s/local/search' } })
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      songs: [],
      offset: 0,
      limit: 0,
      has_more: false,
    }), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    vi.stubGlobal('fetch', fetchMock)

    const { useNeteaseLikes } = await import('./useNeteaseLikes')
    await useNeteaseLikes().load(false)

    expect(fetchMock).toHaveBeenCalledOnce()
    expect(fetchMock.mock.calls[0][0]).toContain('/api/servers/local/netease/likes?offset=0&limit=0')
  })

  it('loads 6000+ liked songs without touching localStorage quota and compacts redundant fields', async () => {
    const { api, store } = createLocalStorageMock(
      [
        ['tsbot:server:local:tsbot_user_netease_cookie', 'cookie'],
        [cacheKey, 'legacy-huge-cache'],
        ['tsbot_likes_cache', 'legacy-unscoped-cache'],
        ['tsbot:server:other:tsbot_likes_cache', 'legacy-other-server-cache'],
      ],
      { throwOnSet: true },
    )
    vi.stubGlobal('localStorage', api)
    const fakeIdb = createFakeIndexedDb()
    vi.stubGlobal('indexedDB', fakeIdb.factory)

    const bigPadding = 'x'.repeat(1200)
    const songs = Array.from({ length: 6200 }, (_, i) => ({
      id: i + 1,
      name: `歌曲 ${i + 1}`,
      ar: [{ id: 100 + i, name: `歌手 ${i}`, tns: [], alias: [bigPadding] }],
      al: { id: 200 + i, name: `专辑 ${i}`, picUrl: `https://img.example/${i}.jpg`, tns: [bigPadding] },
      dt: 210000 + i,
      added_at: 1700000000000 + i,
      privilege: { id: i + 1, fee: 8, blob: bigPadding },
      alia: [bigPadding],
    }))
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      ids: songs.map((s) => s.id),
      songs,
      total: songs.length,
      has_more: false,
    })))
    vi.stubGlobal('fetch', fetchMock)

    const { useNeteaseLikes } = await import('./useNeteaseLikes')
    const likes = useNeteaseLikes()
    await likes.load()

    expect(likes.error.value).toBe('')
    expect(likes.likes.value?.songs).toHaveLength(6200)
    expect(likes.likes.value?.total).toBe(6200)
    expect(likes.likes.value?.songs[0]).toEqual({
      id: 1,
      name: '歌曲 1',
      ar: [{ name: '歌手 0' }],
      al: { name: '专辑 0', picUrl: 'https://img.example/0.jpg' },
      dt: 210000,
      added_at: 1700000000000,
    })
    expect((likes.likes.value as any).ids).toBeUndefined()
    expect(store.has(cacheKey)).toBe(false)
    expect(store.has('tsbot_likes_cache')).toBe(false)
    expect(store.has('tsbot:server:other:tsbot_likes_cache')).toBe(false)

    // Simulate a page reload: memory cache is reset, IndexedDB cache serves the 6200 songs directly
    vi.resetModules()
    const reloaded = (await import('./useNeteaseLikes')).useNeteaseLikes()
    await reloaded.load()
    expect(fetchMock).toHaveBeenCalledOnce()
    expect(reloaded.error.value).toBe('')
    expect(reloaded.likes.value?.songs).toHaveLength(6200)
  })

  it('invalidates IndexedDB cache when switching to a different Netease account cookie', async () => {
    const fakeIdb = createFakeIndexedDb()
    vi.stubGlobal('indexedDB', fakeIdb.factory)

    let account = 'A'
    const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(new Response(JSON.stringify({
      songs: [{ id: account === 'A' ? 1 : 2, name: `Account ${account}` }],
      total: 1,
      has_more: false,
    }))))
    vi.stubGlobal('fetch', fetchMock)

    const { useNeteaseLikes } = await import('./useNeteaseLikes')
    const likes = useNeteaseLikes()
    await likes.load()
    expect(likes.likes.value?.songs[0].name).toBe('Account A')
    expect(fetchMock).toHaveBeenCalledOnce()

    // Switch cookie to another account
    account = 'B'
    localStorage.setItem('tsbot:server:local:tsbot_user_netease_cookie', 'MUSIC_U=another-user-cookie')
    vi.resetModules()
    const afterSwitch = (await import('./useNeteaseLikes')).useNeteaseLikes()
    await afterSwitch.load()
    expect(fetchMock).toHaveBeenCalledTimes(2)
    expect(afterSwitch.likes.value?.songs[0].name).toBe('Account B')
  })

  it('falls back gracefully to memory cache when IndexedDB fails or hits quota', async () => {
    const fakeIdb = createFakeIndexedDb({}, { failPut: true })
    vi.stubGlobal('indexedDB', fakeIdb.factory)
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      songs: [{ id: 7, name: 'Fallback Song', dt: 180000 }],
      total: 1,
      has_more: false,
    })))
    vi.stubGlobal('fetch', fetchMock)

    const { useNeteaseLikes } = await import('./useNeteaseLikes')
    const likes = useNeteaseLikes()
    await likes.load()

    expect(likes.error.value).toBe('')
    expect(likes.likes.value?.songs).toHaveLength(1)
    expect(fetchMock).toHaveBeenCalledOnce()

    // Same-session reload uses in-memory cache without re-fetching
    await likes.load()
    expect(fetchMock).toHaveBeenCalledOnce()
  })

  it('falls back gracefully when IndexedDB open throws synchronously', async () => {
    const fakeIdb = createFakeIndexedDb({}, { throwOnOpen: true })
    vi.stubGlobal('indexedDB', fakeIdb.factory)
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      songs: [{ id: 9, name: 'Private Mode Song' }],
      total: 1,
      has_more: false,
    })))
    vi.stubGlobal('fetch', fetchMock)

    const { useNeteaseLikes } = await import('./useNeteaseLikes')
    const likes = useNeteaseLikes()
    await likes.load()

    expect(likes.error.value).toBe('')
    expect(likes.likes.value?.songs[0].id).toBe(9)
  })

  it('discards corrupted or expired IndexedDB cache entries and refetches cleanly', async () => {
    const fakeIdb = createFakeIndexedDb({
      [cacheKey]: {
        key: cacheKey,
        version: 3,
        timestamp: Date.now() - 200 * 60 * 1000,
        cookieHash: 'stale',
        data: { songs: [{ id: 99, name: 'Old' }], total: 1, has_more: false },
      },
    })
    vi.stubGlobal('indexedDB', fakeIdb.factory)
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      songs: [{ id: 100, name: 'Fresh' }],
      total: 1,
      has_more: false,
    })))
    vi.stubGlobal('fetch', fetchMock)

    const { useNeteaseLikes } = await import('./useNeteaseLikes')
    const likes = useNeteaseLikes()
    await likes.load()

    expect(fetchMock).toHaveBeenCalledOnce()
    expect(likes.error.value).toBe('')
    expect(likes.likes.value?.songs[0].name).toBe('Fresh')
  })

  it('isolates IndexedDB likes cache across servers', async () => {
    const fakeIdb = createFakeIndexedDb()
    vi.stubGlobal('indexedDB', fakeIdb.factory)
    const { api } = createLocalStorageMock([
      ['tsbot:server:home:tsbot_user_netease_cookie', 'cookie-home'],
      ['tsbot:server:friends:tsbot_user_netease_cookie', 'cookie-friends'],
    ])
    vi.stubGlobal('localStorage', api)

    const fetchMock = vi.fn().mockImplementation((url: string) => Promise.resolve(new Response(JSON.stringify({
      songs: [{ id: url.includes('/home/') ? 1 : 2, name: url }],
      total: 1,
      has_more: false,
    }))))
    vi.stubGlobal('fetch', fetchMock)

    const { useNeteaseLikes } = await import('./useNeteaseLikes')
    vi.stubGlobal('window', { location: { pathname: '/s/home/likes' } })
    const homeLikes = useNeteaseLikes()
    await homeLikes.load()
    expect(homeLikes.likes.value?.songs[0].id).toBe(1)

    vi.stubGlobal('window', { location: { pathname: '/s/friends/likes' } })
    const friendsLikes = useNeteaseLikes()
    await friendsLikes.load()
    expect(friendsLikes.likes.value?.songs[0].id).toBe(2)
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })
})

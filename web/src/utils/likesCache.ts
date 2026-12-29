import { serverStorageKey } from '../servers'
import { hostDatabaseName } from '../hostRuntime'

export const LEGACY_LIKES_CACHE_KEY = 'tsbot_likes_cache'
export const LIKES_CACHE_DURATION_MS = 150 * 60 * 1000

const DB_NAME = hostDatabaseName('tsbot_likes_cache_db')
const DB_VERSION = 1
const STORE_NAME = 'likes'
const CACHE_VERSION = 3
const PLATFORM_CACHE_VERSION = 1
const IDB_OPEN_TIMEOUT_MS = 3000
const MAX_L1_MEMORY_ENTRIES = 6

export interface CompactLikedArtist {
  name: string
}

export interface CompactLikedAlbum {
  name?: string
  picUrl?: string
}

export interface CompactLikedSong {
  id: number | string
  name: string
  ar?: CompactLikedArtist[]
  al?: CompactLikedAlbum
  dt?: number
  added_at?: number
}

export interface CompactLikesData {
  songs: CompactLikedSong[]
  total: number
  has_more: false
}

interface LikesCacheRecord {
  key: string
  version: number
  timestamp: number
  cookieHash: string
  data: CompactLikesData
}

interface GenericCacheRecord<T = unknown> {
  key: string
  version: number
  timestamp: number
  ttlMs?: number
  cookieHash: string
  data: T
}

let dbPromise: Promise<IDBDatabase | null> | null = null
const memoryCache = new Map<string, LikesCacheRecord>()
const platformMemoryCache = new Map<string, GenericCacheRecord>()

function setBoundedMap<T>(map: Map<string, T>, key: string, value: T, maxSize = MAX_L1_MEMORY_ENTRIES): void {
  // O(1) LRU promotion + bounded eviction via Map insertion order.
  map.delete(key)
  map.set(key, value)
  while (map.size > maxSize) {
    const oldestKey = map.keys().next().value
    if (oldestKey === undefined) break
    map.delete(oldestKey)
  }
}

export function currentLikesCacheKey(): string {
  return serverStorageKey(LEGACY_LIKES_CACHE_KEY)
}

export function currentPlatformCacheKey(platform: 'netease' | 'qqmusic' | 'bilibili', suffix = ''): string {
  const cleanSuffix = suffix ? `:${suffix}` : ''
  return serverStorageKey(`tsbot_likes_cache:${platform}${cleanSuffix}`)
}

export function hashCookie(cookie: string): string {
  if (!cookie) return ''
  let h1 = 0x811c9dc5
  let h2 = 0x01000193
  for (let i = 0; i < cookie.length; i++) {
    const ch = cookie.charCodeAt(i)
    h1 ^= ch
    h1 = Math.imul(h1, 0x01000193)
    h2 ^= ch + ((i + 1) & 0xff)
    h2 = Math.imul(h2, 0x85ebca6b)
  }
  h1 ^= cookie.length
  h1 = Math.imul(h1, 0x01000193)
  h2 ^= cookie.length
  h2 = Math.imul(h2, 0xc2b2ae35)
  return `${(h1 >>> 0).toString(16).padStart(8, '0')}${(h2 >>> 0).toString(16).padStart(8, '0')}`
}

export function compactLikedSong(song: any): CompactLikedSong {
  const result: CompactLikedSong = {
    id: song?.id,
    name: typeof song?.name === 'string' ? song.name : '',
  }

  const rawArtists = Array.isArray(song?.ar)
    ? song.ar
    : Array.isArray(song?.artists)
      ? song.artists
      : []
  const ar: CompactLikedArtist[] = []
  for (const artist of rawArtists) {
    if (typeof artist?.name === 'string' && artist.name) {
      ar.push({ name: artist.name })
    }
  }
  if (ar.length > 0) {
    result.ar = ar
  }

  const albumObj = song?.al && typeof song.al === 'object'
    ? song.al
    : song?.album && typeof song.album === 'object'
      ? song.album
      : null
  const albumName = typeof albumObj?.name === 'string' && albumObj.name
    ? albumObj.name
    : typeof song?.album === 'string' && song.album
      ? song.album
      : undefined
  const picUrl = typeof albumObj?.picUrl === 'string' && albumObj.picUrl
    ? albumObj.picUrl
    : typeof albumObj?.pic_url === 'string' && albumObj.pic_url
      ? albumObj.pic_url
      : typeof song?.picUrl === 'string' && song.picUrl
        ? song.picUrl
        : undefined
  if (albumName !== undefined || picUrl !== undefined) {
    const al: CompactLikedAlbum = {}
    if (albumName !== undefined) al.name = albumName
    if (picUrl !== undefined) al.picUrl = picUrl
    result.al = al
  }

  const rawDuration = typeof song?.dt === 'number' && Number.isFinite(song.dt)
    ? song.dt
    : typeof song?.duration === 'number' && Number.isFinite(song.duration)
      ? song.duration
      : undefined
  if (rawDuration !== undefined) {
    result.dt = rawDuration
  }

  if (typeof song?.added_at === 'number' && Number.isFinite(song.added_at)) {
    result.added_at = song.added_at
  }

  return result
}

export function compactLikesData(data: any): CompactLikesData {
  const songs = (Array.isArray(data?.songs) ? data.songs : []).map(compactLikedSong)
  const total = typeof data?.total === 'number' && Number.isFinite(data.total)
    ? data.total
    : songs.length
  return {
    songs,
    total,
    has_more: false,
  }
}

export function clearLegacyLocalStorageLikesCache(cacheKey = currentLikesCacheKey()): void {
  if (typeof localStorage === 'undefined') return
  try {
    localStorage.removeItem(cacheKey)
    if (cacheKey !== LEGACY_LIKES_CACHE_KEY) {
      localStorage.removeItem(LEGACY_LIKES_CACHE_KEY)
    }
    if (typeof localStorage.length === 'number' && typeof localStorage.key === 'function') {
      const staleKeys: string[] = []
      for (let i = 0; i < localStorage.length; i++) {
        const key = localStorage.key(i)
        if (key && (key === LEGACY_LIKES_CACHE_KEY || key.endsWith(`:${LEGACY_LIKES_CACHE_KEY}`))) {
          staleKeys.push(key)
        }
      }
      for (const key of staleKeys) {
        localStorage.removeItem(key)
      }
    }
  } catch {
    // Ignore storage errors in restricted or private browsing environments
  }
}

function getIndexedDbFactory(): IDBFactory | null {
  try {
    if (typeof indexedDB === 'undefined' || !indexedDB) return null
    return indexedDB
  } catch {
    return null
  }
}

function openLikesDb(): Promise<IDBDatabase | null> {
  if (dbPromise) return dbPromise
  const factory = getIndexedDbFactory()
  if (!factory) return Promise.resolve(null)

  let pending: Promise<IDBDatabase | null> | null = null
  let failedSync = false

  pending = new Promise<IDBDatabase | null>((resolve) => {
    let settled = false
    const finish = (db: IDBDatabase | null) => {
      if (settled) return
      settled = true
      clearTimeout(timer)
      if (!db) {
        failedSync = true
        if (pending && dbPromise === pending) {
          dbPromise = null
        }
      }
      resolve(db)
    }

    const timer = setTimeout(() => finish(null), IDB_OPEN_TIMEOUT_MS)

    try {
      const request = factory.open(DB_NAME, DB_VERSION)
      request.onupgradeneeded = () => {
        const db = request.result
        if (!db.objectStoreNames.contains(STORE_NAME)) {
          db.createObjectStore(STORE_NAME, { keyPath: 'key' })
        }
      }
      request.onsuccess = () => {
        const db = request.result
        if (settled) {
          try {
            db.close()
          } catch {
            // ignore
          }
          return
        }
        db.onversionchange = () => {
          try {
            db.close()
          } catch {
            // ignore
          }
          if (pending && dbPromise === pending) dbPromise = null
        }
        db.onclose = () => {
          if (pending && dbPromise === pending) dbPromise = null
        }
        finish(db)
      }
      request.onerror = () => finish(null)
      request.onblocked = () => finish(null)
    } catch {
      finish(null)
    }
  })

  if (!failedSync) {
    dbPromise = pending
  }
  return pending
}

async function readIdbRecord(key: string): Promise<LikesCacheRecord | null> {
  const db = await openLikesDb()
  if (!db) return null
  return new Promise<LikesCacheRecord | null>((resolve) => {
    let settled = false
    const finish = (value: LikesCacheRecord | null) => {
      if (settled) return
      settled = true
      resolve(value)
    }
    try {
      const tx = db.transaction(STORE_NAME, 'readonly')
      const store = tx.objectStore(STORE_NAME)
      const request = store.get(key)
      request.onsuccess = () => finish((request.result as LikesCacheRecord | undefined) ?? null)
      request.onerror = () => finish(null)
      tx.onabort = () => finish(null)
      tx.onerror = () => finish(null)
    } catch {
      dbPromise = null
      finish(null)
    }
  })
}

async function writeIdbRecord(record: LikesCacheRecord): Promise<boolean> {
  const db = await openLikesDb()
  if (!db) return false
  return new Promise<boolean>((resolve) => {
    let settled = false
    const finish = (ok: boolean) => {
      if (settled) return
      settled = true
      resolve(ok)
    }
    try {
      const tx = db.transaction(STORE_NAME, 'readwrite')
      const store = tx.objectStore(STORE_NAME)
      const request = store.put(record)
      request.onerror = () => finish(false)
      tx.oncomplete = () => finish(true)
      tx.onabort = () => finish(false)
      tx.onerror = () => finish(false)
    } catch {
      dbPromise = null
      finish(false)
    }
  })
}

async function deleteIdbRecord(key: string): Promise<void> {
  const db = await openLikesDb()
  if (!db) return
  await new Promise<void>((resolve) => {
    let settled = false
    const finish = () => {
      if (settled) return
      settled = true
      resolve()
    }
    try {
      const tx = db.transaction(STORE_NAME, 'readwrite')
      const store = tx.objectStore(STORE_NAME)
      const request = store.delete(key)
      request.onerror = () => finish()
      tx.oncomplete = () => finish()
      tx.onabort = () => finish()
      tx.onerror = () => finish()
    } catch {
      dbPromise = null
      finish()
    }
  })
}

function isValidRecord(record: unknown, cookieHash: string, now = Date.now()): record is LikesCacheRecord {
  if (!record || typeof record !== 'object') return false
  const candidate = record as Partial<LikesCacheRecord>
  if (candidate.version !== CACHE_VERSION) return false
  if (candidate.cookieHash !== cookieHash) return false
  if (typeof candidate.timestamp !== 'number' || !Number.isFinite(candidate.timestamp)) return false
  if (now - candidate.timestamp > LIKES_CACHE_DURATION_MS) return false
  const data = candidate.data
  if (!data || typeof data !== 'object') return false
  return Array.isArray(data.songs) && data.has_more === false
}

export async function readLikesCache(cacheKey: string, cookie: string): Promise<CompactLikesData | null> {
  clearLegacyLocalStorageLikesCache(cacheKey)
  const cookieHash = hashCookie(cookie)

  const inMemory = memoryCache.get(cacheKey)
  if (inMemory) {
    if (isValidRecord(inMemory, cookieHash)) {
      return inMemory.data
    }
    memoryCache.delete(cacheKey)
  }

  const stored = await readIdbRecord(cacheKey)
  if (!stored) return null
  if (isValidRecord(stored, cookieHash)) {
    setBoundedMap(memoryCache, cacheKey, stored)
    return stored.data
  }

  await deleteIdbRecord(cacheKey)
  return null
}

export async function writeLikesCache(cacheKey: string, cookie: string, data: CompactLikesData): Promise<void> {
  clearLegacyLocalStorageLikesCache(cacheKey)
  const record: LikesCacheRecord = {
    key: cacheKey,
    version: CACHE_VERSION,
    timestamp: Date.now(),
    cookieHash: hashCookie(cookie),
    data,
  }
  setBoundedMap(memoryCache, cacheKey, record)
  await writeIdbRecord(record)
}

export async function clearLikesCache(cacheKey = currentLikesCacheKey()): Promise<void> {
  memoryCache.delete(cacheKey)
  clearLegacyLocalStorageLikesCache(cacheKey)
  await deleteIdbRecord(cacheKey)
}

export function compactQqLikesData(raw: any): any {
  const songs = (Array.isArray(raw?.songs) ? raw.songs : []).map((song: any) => {
    const songMid = String(song?.song_mid || song?.songmid || song?.mid || '').trim()
    const artist = String(
      song?.artist ||
        ((song?.ar || song?.artists || song?.singer || []) as any[])
          .map((a) => String(a?.name || '').trim())
          .filter(Boolean)
          .join(', '),
    ).trim()
    const album = typeof song?.album === 'string' && song.album
      ? song.album
      : String(song?.al?.name || song?.album?.name || '').trim()
    const cover = String(song?.artwork_url || song?.al?.picUrl || '').trim()
    const dt = Number(song?.dt || song?.duration_ms || 0) || 0
    return {
      id: song?.id ?? songMid,
      source: 'qqmusic',
      song_mid: songMid,
      name: String(song?.name || song?.title || ''),
      artist,
      album,
      album_mid: String(song?.album_mid || song?.albummid || ''),
      artwork_url: cover,
      dt,
    }
  })
  return {
    logged_in: Boolean(raw?.logged_in),
    uin: String(raw?.uin || ''),
    nickname: String(raw?.nickname || ''),
    liked_playlist_id: String(raw?.liked_playlist_id || ''),
    total: typeof raw?.total === 'number' && Number.isFinite(raw.total) ? raw.total : songs.length,
    songs,
    playlists: Array.isArray(raw?.playlists) ? raw.playlists : [],
  }
}

function isValidGenericRecord<T>(
  record: unknown,
  cookieHash: string,
  defaultTtlMs: number,
  now = Date.now(),
): record is GenericCacheRecord<T> {
  if (!record || typeof record !== 'object') return false
  const candidate = record as Partial<GenericCacheRecord<T>>
  if (candidate.version !== PLATFORM_CACHE_VERSION) return false
  if (candidate.cookieHash !== cookieHash) return false
  if (typeof candidate.timestamp !== 'number' || !Number.isFinite(candidate.timestamp)) return false
  const ttl = typeof candidate.ttlMs === 'number' && candidate.ttlMs > 0 ? candidate.ttlMs : defaultTtlMs
  if (now - candidate.timestamp > ttl) return false
  return candidate.data !== undefined && candidate.data !== null
}

export async function readPlatformCache<T = any>(
  cacheKey: string,
  secretKey: string,
  ttlMs = LIKES_CACHE_DURATION_MS,
): Promise<T | null> {
  const cookieHash = hashCookie(secretKey)
  const inMemory = platformMemoryCache.get(cacheKey)
  if (inMemory) {
    if (isValidGenericRecord<T>(inMemory, cookieHash, ttlMs)) {
      setBoundedMap(platformMemoryCache, cacheKey, inMemory)
      return inMemory.data as T
    }
    platformMemoryCache.delete(cacheKey)
  }

  const stored = (await readIdbRecord(cacheKey)) as unknown
  if (!stored) return null
  if (isValidGenericRecord<T>(stored, cookieHash, ttlMs)) {
    setBoundedMap(platformMemoryCache, cacheKey, stored)
    return stored.data
  }

  await deleteIdbRecord(cacheKey)
  return null
}

export async function writePlatformCache<T = any>(
  cacheKey: string,
  secretKey: string,
  data: T,
  ttlMs = LIKES_CACHE_DURATION_MS,
): Promise<void> {
  const record: GenericCacheRecord<T> = {
    key: cacheKey,
    version: PLATFORM_CACHE_VERSION,
    timestamp: Date.now(),
    ttlMs,
    cookieHash: hashCookie(secretKey),
    data,
  }
  setBoundedMap(platformMemoryCache, cacheKey, record)
  await writeIdbRecord(record as unknown as LikesCacheRecord)
}

export async function clearPlatformCache(cacheKey: string): Promise<void> {
  platformMemoryCache.delete(cacheKey)
  await deleteIdbRecord(cacheKey)
}

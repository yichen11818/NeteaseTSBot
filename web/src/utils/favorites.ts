type NeteaseArtist = { name: string }

type NeteaseAlbum = {
  name?: string
  picUrl?: string
}

export type FavoriteSong = {
  id: number
  name: string
  source?: string
  track_id?: string
  song_id?: string
  item_id?: string
  video_id?: string
  song_mid?: string
  album_mid?: string
  artist?: string
  album?: string
  artwork_url?: string
  webpage_url?: string
  source_url?: string
  path?: string
  description?: string
  ar?: NeteaseArtist[]
  al?: NeteaseAlbum
  dt?: number
  _fav_at?: number
}

export type ParsedTrackRef = {
  source?: string
  track_id?: string
  song_id?: string
  song_mid?: string
  video_id?: string
  item_id?: string
}

export type FavoritePlaylist = {
  id: number
  name: string
  coverImgUrl?: string
  picUrl?: string
  playCount?: number
  creator?: { nickname?: string }
  _fav_at?: number
}

import { hostStorageKey } from '../hostRuntime'

const SONGS_KEY = hostStorageKey('tsbot:fav:songs')
const PLAYLISTS_KEY = hostStorageKey('tsbot:fav:playlists')
const BILIBILI_VIDEO_ID_RE = /(BV[0-9A-Za-z]+|av\d+)/i

function safeParseJson<T>(raw: string | null, fallback: T): T {
  if (!raw) return fallback
  try {
    const obj = JSON.parse(raw)
    return (obj as T) ?? fallback
  } catch {
    return fallback
  }
}

function normalizeBilibiliVideoId(value: any): string {
  const raw = String(value ?? '').trim()
  if (!raw) return ''
  const match = raw.match(BILIBILI_VIDEO_ID_RE)
  if (!match) return ''
  const token = match[1]
  if (token.toLowerCase().startsWith('bv')) {
    return `BV${token.slice(2)}`
  }
  return token.toLowerCase()
}

function isBilibiliUrl(value: any): boolean {
  const raw = String(value ?? '').trim()
  if (!raw) return false
  return /(?:^|\/\/|\.)(?:bilibili\.com|b23\.tv)(?:\/|$|\?)/i.test(raw)
}

function extractBilibiliVideoId(input: any, parsedRef?: ParsedTrackRef): string {
  const rawTrackId = typeof input === 'string' ? input.trim() : String(input?.track_id ?? '').trim()
  const ref = parsedRef ?? parseTrackRef(rawTrackId)
  const biliTrackId = rawTrackId.toLowerCase().startsWith('bilibili:') ? rawTrackId : ''
  const biliWebUrl = isBilibiliUrl(input?.webpage_url) ? input.webpage_url : ''
  const biliArcUrl = isBilibiliUrl(input?.arcurl) ? input.arcurl : ''

  return (
    normalizeBilibiliVideoId(input?.video_id)
    || normalizeBilibiliVideoId(input?.bvid)
    || normalizeBilibiliVideoId(ref.video_id)
    || normalizeBilibiliVideoId(biliTrackId)
    || normalizeBilibiliVideoId(biliWebUrl)
    || normalizeBilibiliVideoId(biliArcUrl)
  )
}

function normalizeProtocolUrl(value: any): string {
  const raw = String(value ?? '').trim()
  if (!raw) return ''
  if (raw.startsWith('//')) return `https:${raw}`
  return raw
}

function parseDurationMs(value: any): number | undefined {
  if (typeof value === 'number' && Number.isFinite(value) && value > 0) {
    return value > 1000 ? value : value * 1000
  }

  const raw = String(value ?? '').replace(/,/g, '').trim()
  if (!raw) return undefined

  if (/^\d+$/.test(raw)) {
    const numeric = Number(raw)
    if (!Number.isFinite(numeric) || numeric <= 0) return undefined
    return numeric > 1000 ? numeric : numeric * 1000
  }

  const parts = raw.split(':').map((part) => Number(part))
  if (!parts.length || parts.some((part) => !Number.isFinite(part) || part < 0)) {
    return undefined
  }

  let seconds = 0
  for (const part of parts) {
    seconds = seconds * 60 + part
  }
  return seconds > 0 ? seconds * 1000 : undefined
}

function hashToPositiveInt(value: string): number {
  let hash = 2166136261
  for (let i = 0; i < value.length; i++) {
    hash ^= value.charCodeAt(i)
    hash = Math.imul(hash, 16777619)
  }
  const normalized = hash >>> 0
  return normalized > 0 ? normalized : 1
}

function stripSourcePrefix(value: string, prefix: string): string {
  const trimmed = String(value || '').trim()
  const tag = `${prefix.toLowerCase()}:`
  return trimmed.toLowerCase().startsWith(tag) ? trimmed.slice(tag.length).trim() : trimmed
}

export function parseTrackRef(trackId?: string | null): ParsedTrackRef {
  const raw = String(trackId ?? '').trim()
  if (!raw) return {}
  const colonIdx = raw.indexOf(':')
  if (colonIdx <= 0) return {}

  const source = raw.slice(0, colonIdx).trim().toLowerCase()
  const suffix = raw.slice(colonIdx + 1).trim()
  if (!source || !suffix) return source ? { source } : {}

  if (source === 'qqmusic') {
    return { source, track_id: `qqmusic:${suffix}`, song_mid: suffix }
  }
  if (source === 'bilibili') {
    const videoId = normalizeBilibiliVideoId(suffix)
    return {
      source,
      track_id: videoId ? `bilibili:${videoId}` : `bilibili:${suffix}`,
      video_id: videoId || undefined,
    }
  }
  if (source === 'kugou') {
    return { source, track_id: `kugou:${suffix}`, song_id: suffix }
  }
  if (source === 'jellyfin') {
    return { source, track_id: `jellyfin:${suffix}`, item_id: suffix }
  }
  if (source === 'netease') {
    return { source, track_id: `netease:${suffix}`, song_id: suffix }
  }
  return { source, track_id: `${source}:${suffix}` }
}

export function buildTrackFavoritePayload(track: {
  id?: number
  track_id?: string
  source?: string
  song_id?: string
  song_mid?: string
  video_id?: string
  item_id?: string
  webpage_url?: string
  source_url?: string
  path?: string
  title?: string
  name?: string
  artist?: string
  album?: string
  artwork?: string
  artwork_url?: string
  duration?: number
  duration_ms?: number
  dt?: number
}) {
  const parsed = parseTrackRef(track.track_id)
  const source = String(track.source || parsed.source || '').trim().toLowerCase() || undefined
  const trackId = String(parsed.track_id || track.track_id || '').trim() || undefined
  const artwork = String(track.artwork_url || track.artwork || '').trim() || undefined
  const durationMs =
    typeof track.dt === 'number' && Number.isFinite(track.dt) && track.dt > 0
      ? Math.round(track.dt)
      : typeof track.duration_ms === 'number' && Number.isFinite(track.duration_ms) && track.duration_ms > 0
        ? Math.round(track.duration_ms)
        : typeof track.duration === 'number' && Number.isFinite(track.duration) && track.duration > 0
          ? Math.round(track.duration * 1000)
          : undefined
  const rawSourceUrl = String(track.source_url || '').trim()
  const rawWebpageUrl = String(track.webpage_url || '').trim()
  const rawPath = String(track.path || '').trim()
  const keepSourceUrl = source === 'ytdlp' || source === 'url' || source === 'local'
  const sourceUrl = keepSourceUrl ? (rawSourceUrl || (source === 'local' ? rawPath : rawWebpageUrl) || undefined) : undefined
  const webpageUrl = source === 'ytdlp' || source === 'url'
    ? (rawWebpageUrl || rawSourceUrl || undefined)
    : (rawWebpageUrl || undefined)
  const path = source === 'local' ? (rawPath || rawSourceUrl || undefined) : (rawPath || undefined)

  return {
    ...(trackId ? {} : { id: track.id }),
    track_id: trackId,
    source,
    song_id: track.song_id || parsed.song_id,
    song_mid: track.song_mid || parsed.song_mid,
    video_id: !source || source === 'bilibili' ? (track.video_id || parsed.video_id) : undefined,
    item_id: track.item_id || parsed.item_id,
    webpage_url: webpageUrl,
    source_url: sourceUrl,
    path,
    name: track.title || track.name || '',
    artist: track.artist || '',
    album: track.album || '',
    artwork_url: artwork,
    ar: track.artist ? [{ name: track.artist }] : undefined,
    al: {
      name: track.album || undefined,
      picUrl: artwork,
    },
    dt: durationMs,
  }
}

function inferSongSource(input: any): string {
  const explicit = String(input?.source ?? '').trim().toLowerCase()
  if (explicit) return explicit

  const rawTrackId = typeof input === 'string' ? input.trim() : String(input?.track_id ?? '').trim()
  const parsed = parseTrackRef(rawTrackId)
  if (parsed.source) return parsed.source

  if (String(input?.song_mid || input?.songmid || input?.mid || '').trim()) {
    return 'qqmusic'
  }

  if (String(input?.item_id || '').trim()) {
    return 'jellyfin'
  }

  if (extractBilibiliVideoId(input, parsed)) {
    return 'bilibili'
  }

  if (String(input?.path || '').trim()) {
    return 'local'
  }

  return 'netease'
}

function buildFavoriteSongKey(input: any, source = inferSongSource(input)): string {
  const rawTrackId = typeof input === 'string' ? input.trim() : String(input?.track_id || '').trim()
  const parsedRef = parseTrackRef(rawTrackId)

  if (source === 'bilibili') {
    const videoId = extractBilibiliVideoId(input, parsedRef)
    if (videoId) return `bilibili:${videoId}`
  }

  if (source === 'qqmusic') {
    const songMid = String(
      input?.song_mid || input?.songmid || input?.mid || parsedRef.song_mid || '',
    ).trim()
    if (songMid) return `qqmusic:${songMid}`
  }

  if (source === 'kugou') {
    const songId = String(
      input?.song_id
      || parsedRef.song_id
      || (typeof input?.id === 'string' ? stripSourcePrefix(input.id, 'kugou') : ''),
    ).trim()
    if (songId) return `kugou:${songId}`
  }

  if (source === 'jellyfin') {
    const itemId = String(
      input?.item_id
      || parsedRef.item_id
      || (typeof input?.id === 'string' ? stripSourcePrefix(input.id, 'jellyfin') : ''),
    ).trim()
    if (itemId) return `jellyfin:${itemId}`
  }

  if (source === 'netease') {
    const songId = String(parsedRef.song_id || input?.song_id || '').trim()
    if (songId) return `netease:${songId}`
  }

  if (parsedRef.track_id) return parsedRef.track_id
  if (rawTrackId && rawTrackId.includes(':')) return rawTrackId

  const id = Number(input?.id ?? input)
  if (Number.isFinite(id) && id > 0) {
    return `${source || 'netease'}:${id}`
  }

  return ''
}

function extractNumericTrackId(trackKey: string, prefix: string): number | null {
  const normalized = String(trackKey || '').trim()
  if (!normalized.startsWith(`${prefix}:`)) return null
  const raw = normalized.slice(prefix.length + 1).trim()
  const parsed = Number(raw)
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null
}

function getSongArtistName(input: any, source: string): string {
  if (source === 'bilibili') {
    return String(input?.artist || input?.author || input?.owner?.name || '').trim()
  }

  if (source === 'qqmusic') {
    const names = ((input?.singer || input?.ar || input?.artists) || [])
      .map((artist: any) => String(artist?.name || '').trim())
      .filter(Boolean)
    const joined = names.join(', ')
    return joined || String(input?.artist || '').trim()
  }

  const names = ((input?.ar || input?.artists || input?.singer) || [])
    .map((artist: any) => String(artist?.name || '').trim())
    .filter(Boolean)
  const joined = names.join(', ')
  return joined || String(input?.artist || '').trim()
}

function getSongAlbumName(input: any, source: string): string {
  if (source === 'bilibili') {
    return String(input?.album || input?.typename || '').trim()
  }

  if (source === 'qqmusic') {
    return String(
      (typeof input?.album === 'string' ? input.album : input?.album?.name)
      || input?.albumname
      || input?.al?.name
      || '',
    ).trim()
  }

  return String(
    input?.al?.name
    || (typeof input?.album === 'string' ? input.album : input?.album?.name)
    || '',
  ).trim()
}

function getSongArtworkUrl(input: any, source: string): string {
  if (source === 'bilibili') {
    return normalizeProtocolUrl(input?.artwork_url || input?.artwork || input?.pic || input?.thumbnail || input?.cover_url)
  }

  if (source === 'qqmusic') {
    const explicit = normalizeProtocolUrl(input?.artwork_url || input?.artwork || input?.cover_url || input?.al?.picUrl)
    if (explicit) return explicit
    const albumMid = String(input?.album?.pmid || input?.album?.mid || input?.albummid || input?.album_mid || '').trim()
    return albumMid ? `https://y.gtimg.cn/music/photo_new/T002R300x300M000${albumMid}.jpg` : ''
  }

  const raw = normalizeProtocolUrl(
    input?.artwork_url || input?.artwork || input?.cover_url || input?.al?.picUrl || input?.album?.picUrl || input?.artists?.[0]?.img1v1Url,
  )
  return raw ? raw.replace(/\?param=\d+y\d+$/, '') : ''
}

function getSongWebpageUrl(input: any, source: string): string {
  if (source === 'bilibili') {
    const explicit = normalizeProtocolUrl(input?.webpage_url || input?.arcurl || input?.url)
    if (explicit) return explicit

    const videoId = extractBilibiliVideoId(input)
    return videoId ? `https://www.bilibili.com/video/${videoId}` : ''
  }

  if (source === 'ytdlp' || source === 'url') {
    return normalizeProtocolUrl(input?.webpage_url || input?.source_url || input?.url)
  }

  return normalizeProtocolUrl(input?.webpage_url)
}

function getSongSourceUrl(input: any, source: string): string {
  if (source === 'ytdlp' || source === 'url') {
    return normalizeProtocolUrl(input?.source_url || input?.webpage_url || input?.url)
  }
  if (source === 'local') {
    return String(input?.source_url || input?.path || '').trim()
  }
  return ''
}

function getSongPath(input: any, source: string): string {
  if (source !== 'local') return ''
  return String(input?.path || input?.source_url || '').trim()
}

function normalizeArtistList(input: any, artistName: string): NeteaseArtist[] | undefined {
  const arRaw = input?.ar || input?.artists || input?.singer
  const normalized = Array.isArray(arRaw)
    ? arRaw
        .map((artist: any) => ({ name: String(artist?.name || '').trim() }))
        .filter((artist: NeteaseArtist) => artist.name)
    : []

  if (normalized.length > 0) return normalized
  if (!artistName) return undefined
  return [{ name: artistName }]
}

function normalizeAlbum(input: any, albumName: string, artworkUrl: string): NeteaseAlbum | undefined {
  const alRaw = input?.al
  if (alRaw && typeof alRaw === 'object') {
    return {
      name: alRaw?.name ? String(alRaw.name).trim() : (albumName || undefined),
      picUrl: alRaw?.picUrl ? normalizeProtocolUrl(alRaw.picUrl) : (artworkUrl || undefined),
    }
  }

  const albumRaw = input?.album
  if (albumRaw && typeof albumRaw === 'object') {
    return {
      name: albumRaw?.name ? String(albumRaw.name).trim() : (albumName || undefined),
      picUrl: albumRaw?.picUrl
        ? normalizeProtocolUrl(albumRaw.picUrl)
        : albumRaw?.pic_url
          ? normalizeProtocolUrl(albumRaw.pic_url)
          : (artworkUrl || undefined),
    }
  }

  if (!albumName && !artworkUrl) return undefined
  return {
    name: albumName || undefined,
    picUrl: artworkUrl || undefined,
  }
}

function normalizeSong(input: any): FavoriteSong | null {
  const source = inferSongSource(input)
  const trackKey = buildFavoriteSongKey(input, source)

  const derivedNeteaseId = extractNumericTrackId(trackKey, 'netease')
  const idValue = Number(input?.id)
  const id = derivedNeteaseId
    ?? (Number.isFinite(idValue) && idValue > 0 ? idValue : (trackKey ? hashToPositiveInt(trackKey) : NaN))
  if (!Number.isFinite(id) || id <= 0) return null

  const name = String(input?.name || input?.title || '').trim()
  if (!name) return null

  const artist = getSongArtistName(input, source)
  const album = getSongAlbumName(input, source)
  const artworkUrl = getSongArtworkUrl(input, source)
  const dt = parseDurationMs(input?.dt ?? input?.duration_ms ?? input?.duration)
  const parsedRef = parseTrackRef(trackKey || String(input?.track_id || ''))
  const videoId = source === 'bilibili' ? extractBilibiliVideoId(input, parsedRef) : ''
  const songMid = String(input?.song_mid || input?.songmid || input?.mid || parsedRef.song_mid || '').trim()
  const songId = String(
    input?.song_id
    || parsedRef.song_id
    || (source === 'netease' && derivedNeteaseId ? String(derivedNeteaseId) : ''),
  ).trim()
  const itemId = String(input?.item_id || parsedRef.item_id || '').trim()
  const albumMid = String(input?.album_mid || input?.album?.mid || input?.albummid || '').trim()
  const description = String(input?.description || input?.desc || '').trim()
  const webpageUrl = getSongWebpageUrl(input, source)
  const sourceUrl = getSongSourceUrl(input, source)
  const path = getSongPath(input, source)

  return {
    id,
    name,
    source,
    track_id: trackKey || (input?.track_id ? String(input.track_id).trim() : undefined),
    song_id: songId || undefined,
    item_id: itemId || undefined,
    video_id: videoId || undefined,
    song_mid: songMid || undefined,
    album_mid: albumMid || undefined,
    artist: artist || undefined,
    album: album || undefined,
    artwork_url: artworkUrl || undefined,
    webpage_url: webpageUrl || undefined,
    source_url: sourceUrl || undefined,
    path: path || undefined,
    description: description || undefined,
    ar: normalizeArtistList(input, artist),
    al: normalizeAlbum(input, album, artworkUrl),
    dt,
  }
}

function normalizePlaylist(input: any): FavoritePlaylist | null {
  const id = Number(input?.id)
  if (!Number.isFinite(id) || id <= 0) return null

  const name = String(input?.name || '').trim()
  if (!name) return null

  const coverImgUrl = input?.coverImgUrl ? String(input.coverImgUrl) : undefined
  const picUrl = input?.picUrl ? String(input.picUrl) : undefined
  const playCount = Number(input?.playCount)

  const creator = input?.creator && typeof input.creator === 'object'
    ? { nickname: input.creator.nickname ? String(input.creator.nickname) : undefined }
    : undefined

  return {
    id,
    name,
    coverImgUrl,
    picUrl,
    playCount: Number.isFinite(playCount) ? playCount : undefined,
    creator,
  }
}

function isSameFavoriteSong(a: any, b: any): boolean {
  const keyA = buildFavoriteSongKey(a)
  const keyB = buildFavoriteSongKey(b)
  if (keyA && keyB) return keyA === keyB

  const idA = Number(a?.id ?? a)
  const idB = Number(b?.id ?? b)
  return Number.isFinite(idA) && idA > 0 && idA === idB
}

export function getFavoriteSongKey(songLike: any): string {
  return buildFavoriteSongKey(songLike)
}

export function getFavoriteSongs(): FavoriteSong[] {
  const raw = localStorage.getItem(SONGS_KEY)
  const arr = safeParseJson<any[]>(raw, [])
  if (!Array.isArray(arr)) return []

  return arr
    .map((item): FavoriteSong | null => {
      const normalized = normalizeSong(item)
      if (!normalized) return null
      const favAt = Number(item?._fav_at)
      return {
        ...normalized,
        _fav_at: Number.isFinite(favAt) && favAt > 0 ? favAt : undefined,
      }
    })
    .filter((item): item is FavoriteSong => Boolean(item))
}

export function isFavoriteSong(songLike: any): boolean {
  return getFavoriteSongs().some((song) => isSameFavoriteSong(song, songLike))
}

export function toggleFavoriteSong(songLike: any): boolean {
  const song = normalizeSong(songLike)
  if (!song) return false

  const list = getFavoriteSongs()
  const idx = list.findIndex((item) => isSameFavoriteSong(item, song))

  if (idx >= 0) {
    list.splice(idx, 1)
    localStorage.setItem(SONGS_KEY, JSON.stringify(list))
    return false
  }

  const now = Date.now()
  const next: FavoriteSong = { ...song, _fav_at: now }
  const out = [next, ...list]
  localStorage.setItem(SONGS_KEY, JSON.stringify(out))
  return true
}

export function removeFavoriteSong(songLike: any): void {
  const list = getFavoriteSongs().filter((song) => !isSameFavoriteSong(song, songLike))
  localStorage.setItem(SONGS_KEY, JSON.stringify(list))
}

export function getFavoritePlaylists(): FavoritePlaylist[] {
  const raw = localStorage.getItem(PLAYLISTS_KEY)
  const arr = safeParseJson<any[]>(raw, [])
  if (!Array.isArray(arr)) return []
  return arr.filter(Boolean)
}

export function isFavoritePlaylist(playlistId: number | string): boolean {
  const id = Number(playlistId)
  if (!Number.isFinite(id) || id <= 0) return false
  return getFavoritePlaylists().some((playlist) => Number(playlist?.id) === id)
}

export function toggleFavoritePlaylist(playlistLike: any): boolean {
  const playlist = normalizePlaylist(playlistLike)
  if (!playlist) return false

  const list = getFavoritePlaylists()
  const idx = list.findIndex((item) => Number(item?.id) === playlist.id)

  if (idx >= 0) {
    list.splice(idx, 1)
    localStorage.setItem(PLAYLISTS_KEY, JSON.stringify(list))
    return false
  }

  const now = Date.now()
  const next: FavoritePlaylist = { ...playlist, _fav_at: now }
  const out = [next, ...list]
  localStorage.setItem(PLAYLISTS_KEY, JSON.stringify(out))
  return true
}

export function removeFavoritePlaylist(playlistId: number | string): void {
  const id = Number(playlistId)
  if (!Number.isFinite(id) || id <= 0) return
  const list = getFavoritePlaylists().filter((playlist) => Number(playlist?.id) !== id)
  localStorage.setItem(PLAYLISTS_KEY, JSON.stringify(list))
}

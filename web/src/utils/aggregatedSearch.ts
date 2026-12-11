import { buildTrackFavoritePayload } from './favorites'
import { buildNeteaseQueuePayload } from './queue'
import { qqmusicQualityPayload } from './qqmusicQuality'
import type { AggregatedSourceId } from './sourceFeatures'

export interface AggregatedTrack {
  uid: string
  source: AggregatedSourceId
  title: string
  artist: string
  album: string
  durationMs?: number
  artworkUrl: string
  webpageUrl?: string
  badgeExtra?: string
  favoritePayload: Record<string, any>
  raw: any
}

export interface AggregatedSourceSummary {
  source: AggregatedSourceId
  status: 'ok' | 'error'
  count: number
  error?: string
}

export interface AggregatedEnqueueRequest {
  endpoint: string
  payload: Record<string, any>
}

export function buildAggregatedSearchUrl(source: AggregatedSourceId, keyword: string, perSourceLimit = 8): string {
  const q = encodeURIComponent(keyword.trim())
  switch (source) {
    case 'netease':
      return `/search?keywords=${q}&limit=${perSourceLimit}&offset=0`
    case 'qqmusic':
      return `/qqmusic/search/songs?keywords=${q}&limit=${perSourceLimit}&page=1`
    case 'kugou':
      return `/kugou/search?keywords=${q}&limit=${perSourceLimit}&page=1`
    case 'jellyfin':
      return `/jellyfin/search?keywords=${q}&limit=${perSourceLimit}`
    case 'bilibili':
      return `/bilibili/search/videos?keywords=${q}&limit=${perSourceLimit}&page=1`
    case 'ytdlp':
      return `/sources/ytdlp/search?keywords=${q}&limit=${Math.min(perSourceLimit, 6)}`
    case 'local':
      return `/sources/local?q=${q}&limit=${perSourceLimit}`
  }
}

function parseDurationMs(value: unknown): number | undefined {
  if (typeof value === 'number' && Number.isFinite(value) && value > 0) {
    return value > 1000 ? Math.round(value) : Math.round(value * 1000)
  }
  const raw = String(value ?? '').trim()
  if (!raw) return undefined
  if (/^\d+$/.test(raw)) {
    const num = Number(raw)
    return Number.isFinite(num) && num > 0 ? Math.round(num * 1000) : undefined
  }
  const parts = raw.split(':').map((p) => Number(p))
  if (!parts.length || parts.some((p) => !Number.isFinite(p) || p < 0)) return undefined
  let seconds = 0
  for (const part of parts) seconds = seconds * 60 + part
  return seconds > 0 ? Math.round(seconds * 1000) : undefined
}

function extractBilibiliVideoId(song: any): string {
  const raw = String(song?.video_id || song?.bvid || song?.track_id || song?.arcurl || '').trim()
  const match = raw.match(/(BV[0-9A-Za-z]+|av\d+)/i)
  if (!match) return ''
  const value = match[1]
  return value.toLowerCase().startsWith('bv') ? `BV${value.slice(2)}` : value.toLowerCase()
}

function normalizeUrl(raw: unknown): string {
  const val = String(raw ?? '').trim()
  if (!val) return ''
  if (val.startsWith('//')) return `https:${val}`
  return val
}

export function normalizeAggregatedSourceItems(
  source: AggregatedSourceId,
  response: any,
  opts: { demoMode?: boolean; demoCoverUrl?: string } = {},
): AggregatedTrack[] {
  const demoMode = Boolean(opts.demoMode)
  const demoCover = opts.demoCoverUrl || ''

  if (source === 'netease') {
    const list: any[] = Array.isArray(response?.raw?.result?.songs) ? response.raw.result.songs : []
    return list.map((song, idx) => {
      const id = String(song?.id ?? idx)
      const title = String(song?.name || song?.title || '').trim()
      const artist = ((song?.ar || song?.artists) || [])
        .map((a: any) => a?.name)
        .filter(Boolean)
        .join(', ')
      const album = String(song?.al?.name || song?.album?.name || '').trim()
      const durationMs = parseDurationMs(song?.dt ?? song?.duration)
      const rawArt = normalizeUrl(song?.al?.picUrl || song?.album?.picUrl || song?.artists?.[0]?.img1v1Url)
      const artworkUrl = demoMode ? demoCover : rawArt ? `${rawArt}?param=100y100` : ''
      return {
        uid: `netease:${id}`,
        source,
        title,
        artist,
        album,
        durationMs,
        artworkUrl,
        favoritePayload: song,
        raw: song,
      }
    })
  }

  if (source === 'qqmusic') {
    const list: any[] = Array.isArray(response?.songs) ? response.songs : []
    return list.map((song, idx) => {
      const mid = String(song?.mid || song?.songmid || song?.id || idx)
      const title = String(song?.name || song?.title || '').trim()
      const artist = ((song?.singer || song?.artists) || [])
        .map((a: any) => a?.name)
        .filter(Boolean)
        .join(', ')
      const album = String(song?.album?.name || song?.albumname || '').trim()
      const durationMs =
        typeof song?.interval === 'number' && Number.isFinite(song.interval) && song.interval > 0
          ? Math.round(song.interval * 1000)
          : parseDurationMs(song?.duration)
      const albumMid = String(song?.album?.pmid || song?.album?.mid || song?.albummid || '').trim()
      const artworkUrl = demoMode
        ? demoCover
        : albumMid
          ? `https://y.gtimg.cn/music/photo_new/T002R300x300M000${albumMid}.jpg`
          : ''
      return {
        uid: `qqmusic:${mid}`,
        source,
        title,
        artist,
        album,
        durationMs,
        artworkUrl,
        favoritePayload: buildTrackFavoritePayload({
          source: 'qqmusic',
          track_id: `qqmusic:${mid}`,
          song_mid: mid,
          title,
          artist,
          album,
          artwork_url: artworkUrl,
          duration_ms: durationMs,
        }),
        raw: song,
      }
    })
  }

  if (source === 'kugou') {
    const list: any[] = Array.isArray(response?.songs) ? response.songs : []
    return list.map((song, idx) => {
      const songId = String(song?.id ?? idx)
      const title = String(song?.name || song?.title || '').trim()
      const artist = String(song?.artist || '').trim()
      const album = String(song?.album || '').trim()
      const durationMs = parseDurationMs(song?.duration_ms ?? song?.duration)
      const artworkUrl = demoMode ? demoCover : normalizeUrl(song?.cover_url)
      return {
        uid: `kugou:${songId}`,
        source,
        title,
        artist,
        album,
        durationMs,
        artworkUrl,
        favoritePayload: buildTrackFavoritePayload({
          source: 'kugou',
          track_id: `kugou:${songId}`,
          song_id: songId,
          title,
          artist,
          album,
          artwork_url: artworkUrl,
          duration_ms: durationMs,
        }),
        raw: song,
      }
    })
  }

  if (source === 'jellyfin') {
    const list: any[] = Array.isArray(response?.songs) ? response.songs : []
    return list.map((song, idx) => {
      const itemId = String(song?.id ?? idx)
      const title = String(song?.name || song?.title || '').trim()
      const artist = String(song?.artist || '').trim()
      const album = String(song?.album || '').trim()
      const durationMs = parseDurationMs(song?.duration_ms ?? song?.duration)
      const artworkUrl = demoMode ? demoCover : normalizeUrl(song?.cover_url)
      return {
        uid: `jellyfin:${itemId}`,
        source,
        title,
        artist,
        album,
        durationMs,
        artworkUrl,
        favoritePayload: buildTrackFavoritePayload({
          source: 'jellyfin',
          track_id: `jellyfin:${itemId}`,
          item_id: itemId,
          title,
          artist,
          album,
          artwork_url: artworkUrl,
          duration_ms: durationMs,
        }),
        raw: song,
      }
    })
  }

  if (source === 'bilibili') {
    const list: any[] = Array.isArray(response?.items) ? response.items : []
    return list.map((song, idx) => {
      const videoId = extractBilibiliVideoId(song) || String(song?.video_id || song?.bvid || idx)
      const title = String(song?.title || song?.name || '').trim()
      const artist = String(song?.artist || song?.author || song?.owner?.name || '').trim()
      const album = String(song?.album || song?.typename || '').trim()
      const durationMs = parseDurationMs(song?.duration_ms ?? song?.duration)
      const artworkUrl = demoMode ? demoCover : normalizeUrl(song?.artwork_url || song?.pic || song?.thumbnail)
      const rawUrl = normalizeUrl(song?.webpage_url || song?.arcurl || song?.url)
      const webpageUrl = demoMode
        ? ''
        : rawUrl.startsWith('http://') || rawUrl.startsWith('https://')
          ? rawUrl
          : videoId
            ? `https://www.bilibili.com/video/${videoId}`
            : ''
      const pageCount = Number(song?.page_count || 0)
      return {
        uid: `bilibili:${videoId}`,
        source,
        title,
        artist,
        album,
        durationMs,
        artworkUrl,
        webpageUrl,
        badgeExtra: pageCount > 1 ? `${pageCount}P` : undefined,
        favoritePayload: buildTrackFavoritePayload({
          source: 'bilibili',
          track_id: `bilibili:${videoId}`,
          video_id: videoId,
          title,
          artist,
          album,
          artwork_url: artworkUrl,
          webpage_url: webpageUrl,
          duration_ms: durationMs,
        }),
        raw: song,
      }
    })
  }

  if (source === 'ytdlp') {
    const list: any[] = Array.isArray(response?.items) ? response.items : []
    return list.map((item, idx) => {
      const id = String(item?.track_id || item?.video_id || item?.webpage_url || idx)
      const title = String(item?.title || '').trim()
      const artist = String(item?.artist || '').trim()
      const album = String(item?.album || item?.extractor || 'yt-dlp').trim()
      const durationMs = item?.is_live ? undefined : parseDurationMs(item?.duration_ms)
      const artworkUrl = demoMode ? demoCover : normalizeUrl(item?.cover_url)
      const webpageUrl = demoMode ? '' : normalizeUrl(item?.webpage_url || item?.source_url)
      return {
        uid: `ytdlp:${id}`,
        source,
        title,
        artist,
        album,
        durationMs,
        artworkUrl,
        webpageUrl,
        badgeExtra: item?.is_live ? 'LIVE' : String(item?.extractor || '').trim() || undefined,
        favoritePayload: buildTrackFavoritePayload({
          source: 'ytdlp',
          track_id: String(item?.track_id || `ytdlp:${id}`),
          title,
          artist,
          album,
          artwork_url: artworkUrl,
          webpage_url: normalizeUrl(item?.webpage_url || item?.source_url),
          source_url: normalizeUrl(item?.webpage_url || item?.source_url),
          duration_ms: durationMs,
        }),
        raw: item,
      }
    })
  }

  // local
  const list: any[] = Array.isArray(response?.items) ? response.items : []
  return list.map((item, idx) => {
    const path = String(item?.path || item?.filename || idx)
    const title = String(item?.title || item?.filename || path).trim()
    const artist = String(item?.artist || '').trim()
    const album = String(item?.album || '').trim()
    const durationMs = parseDurationMs(item?.duration_ms)
    const ext = String(item?.ext || '').trim().toUpperCase()
    return {
      uid: `local:${path}`,
      source: 'local',
      title,
      artist,
      album,
      durationMs,
      artworkUrl: '',
      badgeExtra: ext || undefined,
      favoritePayload: buildTrackFavoritePayload({
        source: 'local',
        track_id: String(item?.track_id || `local:${path}`),
        path,
        source_url: path,
        title,
        artist,
        album,
        duration_ms: durationMs,
      }),
      raw: item,
    }
  })
}

export function interleaveAggregatedResults(
  buckets: Partial<Record<AggregatedSourceId, AggregatedTrack[]>>,
  order: AggregatedSourceId[],
): AggregatedTrack[] {
  const out: AggregatedTrack[] = []
  const seen = new Set<string>()
  const maxLen = order.reduce((acc, src) => Math.max(acc, buckets[src]?.length ?? 0), 0)
  for (let i = 0; i < maxLen; i++) {
    for (const src of order) {
      const item = buckets[src]?.[i]
      if (!item) continue
      if (seen.has(item.uid)) continue
      seen.add(item.uid)
      out.push(item)
    }
  }
  return out
}

export function buildAggregatedEnqueueRequest(track: AggregatedTrack, playNow: boolean): AggregatedEnqueueRequest {
  const raw = track.raw || {}
  switch (track.source) {
    case 'netease':
      return {
        endpoint: '/queue/netease',
        payload: { ...buildNeteaseQueuePayload(raw, playNow) },
      }
    case 'qqmusic':
      return {
        endpoint: '/queue/qqmusic',
        payload: {
          song_mid: String(raw.mid || raw.songmid || ''),
          title: track.title,
          artist: track.artist,
          play_now: playNow,
          ...qqmusicQualityPayload(),
          album_mid: String(raw.album?.mid || raw.albummid || ''),
          duration_ms: track.durationMs,
        },
      }
    case 'kugou':
      return {
        endpoint: '/queue/kugou',
        payload: {
          song_id: raw.id,
          title: track.title,
          artist: track.artist,
          album: track.album,
          duration_ms: track.durationMs,
          cover_url: raw.cover_url || '',
          play_now: playNow,
        },
      }
    case 'jellyfin':
      return {
        endpoint: '/queue/jellyfin',
        payload: {
          item_id: raw.id,
          title: track.title,
          artist: track.artist,
          album: track.album,
          duration_ms: track.durationMs,
          cover_url: raw.cover_url || '',
          play_now: playNow,
        },
      }
    case 'bilibili': {
      const videoId = extractBilibiliVideoId(raw)
      const pageCount = Number(raw?.page_count || 0)
      const queueVideoId = pageCount > 1 ? `${videoId}?p=1` : videoId
      return {
        endpoint: '/queue/bilibili',
        payload: {
          video_id: queueVideoId,
          include_all_pages: false,
          title: track.title || videoId,
          artist: track.artist,
          album: track.album,
          play_now: playNow,
          cover_url: track.artworkUrl,
          duration_ms: track.durationMs,
        },
      }
    }
    case 'ytdlp':
      return {
        endpoint: '/queue/ytdlp',
        payload: {
          url: raw.webpage_url || raw.source_url || '',
          title: track.title,
          artist: track.artist,
          album: track.album || raw.extractor || 'yt-dlp',
          duration_ms: raw.duration_ms ?? null,
          cover_url: raw.cover_url || '',
          allow_playlist: false,
          play_now: playNow,
        },
      }
    case 'local':
      return {
        endpoint: '/queue/local',
        payload: {
          path: raw.path || '',
          recursive: false,
          play_now: playNow,
        },
      }
  }
}

<script setup lang="ts">
import { artworkUrl, playlistCoverUrl } from '../utils/artwork'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  Bookmark,
  Music,
  ListMusic,
  Trash2,
  Play,
  Plus,
  ExternalLink,
  Link2,
  Loader2,
  Tv,
} from 'lucide-vue-next'
import EmptyState from '../components/EmptyState.vue'
import FloatingErrorToast from '../components/FloatingErrorToast.vue'
import FloatingToast from '../components/FloatingToast.vue'
import QueueActionButton from '../components/QueueActionButton.vue'
import { apiGet, apiPost } from '../api'
import { useTransientMessage } from '../composables/useTransientMessage'
import { emitActionFeedback, useActionFeedback } from '../composables/useActionFeedback'
import { buildNeteaseQueuePayload, enqueueNeteaseTracks } from '../utils/queue'
import { qqmusicQualityPayload } from '../utils/qqmusicQuality'
import {
  buildFavoritePlaylistRoute,
  buildTrackFavoritePayload,
  getFavoritePlaylistKey,
  getFavoritePlaylistKind,
  getFavoritePlaylistSource,
  getFavoriteSongKey,
  getFavoritePlaylists,
  getFavoriteSongs,
  parseTrackRef,
  removeFavoritePlaylist,
  removeFavoriteSong,
  replaceFavoriteSong,
  toggleFavoritePlaylist,
  type FavoritePlaylist,
  type FavoritePlaylistSource,
  type FavoriteSong,
} from '../utils/favorites'
import {
  isDeadTrackIdError,
  isRecoverablePlaybackError,
  scoreTrackMatch,
  shouldPreferQqFirst,
} from '../utils/favoriteRecovery'
import { formatSourceBadge, useI18n } from '../i18n'
import { bilibiliUserHeaders, qqUserHeaders } from '../utils/userAccounts'

const { t, bi } = useI18n()
const router = useRouter()

const activeTab = ref<'songs' | 'playlists'>('songs')
const songSourceFilter = ref<string>('all')
const playlistSourceFilter = ref<'all' | FavoritePlaylistSource>('all')
const songs = ref<FavoriteSong[]>([])
const playlists = ref<FavoritePlaylist[]>([])

const quickAddSource = ref<'auto' | FavoritePlaylistSource>('auto')
const quickAddInput = ref('')
const quickAddBusy = ref(false)
const actionFeedback = useActionFeedback()

const { message: actionError, showMessage: showActionError } = useTransientMessage()
const { message: actionNotice, showMessage: showActionNotice } = useTransientMessage()

function refresh() {
  songs.value = getFavoriteSongs()
  playlists.value = getFavoritePlaylists()
}

const sortedSongs = computed(() => {
  return [...songs.value].sort((a, b) => Number(b._fav_at || 0) - Number(a._fav_at || 0))
})

const songSourceOptions = computed(() => {
  const counts = new Map<string, number>()
  for (const song of sortedSongs.value) {
    const src = getSongSource(song)
    counts.set(src, (counts.get(src) || 0) + 1)
  }
  return Array.from(counts.entries()).map(([source, count]) => ({
    source,
    label: formatSourceBadge(source),
    count,
  }))
})

const filteredSongs = computed(() => {
  if (songSourceFilter.value === 'all') return sortedSongs.value
  return sortedSongs.value.filter((song) => getSongSource(song) === songSourceFilter.value)
})

const sortedPlaylists = computed(() => {
  return [...playlists.value].sort((a, b) => Number(b._fav_at || 0) - Number(a._fav_at || 0))
})

const playlistCounts = computed(() => {
  const counts = { netease: 0, qqmusic: 0, bilibili: 0 }
  for (const pl of sortedPlaylists.value) {
    const src = getFavoritePlaylistSource(pl)
    counts[src] += 1
  }
  return counts
})

const filteredPlaylists = computed(() => {
  if (playlistSourceFilter.value === 'all') return sortedPlaylists.value
  return sortedPlaylists.value.filter((pl) => getFavoritePlaylistSource(pl) === playlistSourceFilter.value)
})

function formatDuration(durationMs?: number): string {
  const ms = Number(durationMs)
  if (!Number.isFinite(ms) || ms <= 0) return '--:--'
  const minutes = Math.floor(ms / 60000)
  const seconds = Math.floor((ms % 60000) / 1000)
  return `${minutes}:${seconds.toString().padStart(2, '0')}`
}

const EXPLICIT_NON_BILIBILI_SOURCES = new Set([
  'qqmusic',
  'kugou',
  'jellyfin',
  'ytdlp',
  'url',
  'local',
  'upload',
  'netease',
])

function isBilibiliSong(song: FavoriteSong): boolean {
  const parsed = parseTrackRef(song.track_id)
  const explicit = String(song.source || parsed.source || '').trim().toLowerCase()
  if (explicit && explicit !== 'bilibili') return false
  return explicit === 'bilibili' || String(song.track_id || '').toLowerCase().startsWith('bilibili:') || !!song.video_id
}

function getSongSource(song: FavoriteSong): string {
  const parsed = parseTrackRef(song.track_id)
  const explicit = String(song.source || parsed.source || '').trim().toLowerCase()
  if (explicit === 'bilibili') return 'bilibili'
  if (EXPLICIT_NON_BILIBILI_SOURCES.has(explicit)) return explicit
  if (explicit) return explicit
  if (song.song_mid) return 'qqmusic'
  if (song.item_id) return 'jellyfin'
  if (song.path) return 'local'
  if (isBilibiliSong(song)) return 'bilibili'
  return 'netease'
}

function getSongArtists(song: FavoriteSong): string {
  if (song.artist) return song.artist
  return (song.ar || []).map((artist) => artist.name).join(', ')
}

function getSongAlbum(song: FavoriteSong): string {
  return song.album || song.al?.name || ''
}

function getSongArtwork(song: FavoriteSong): string {
  return song.artwork_url || song.al?.picUrl || ''
}

function getSongWebpageUrl(song: FavoriteSong): string {
  const source = getSongSource(song)
  const raw = String(
    song.webpage_url
    || (source === 'ytdlp' || source === 'url' ? song.source_url : '')
    || '',
  ).trim()
  return /^https?:\/\//i.test(raw) ? raw : ''
}

function extractLocalPath(trackId?: string): string {
  const raw = String(trackId || '').trim()
  if (!raw.toLowerCase().startsWith('local:')) return ''
  const suffix = raw.slice('local:'.length).trim()
  if (!suffix || /^[0-9a-f]{16}$/i.test(suffix)) return ''
  return suffix
}

function getSongSourceLabel(song: FavoriteSong): string {
  return formatSourceBadge(getSongSource(song))
}

function getBilibiliVideoId(song: FavoriteSong): string {
  const raw = String(song.video_id || song.track_id || song.webpage_url || '').trim()
  const match = raw.match(/(BV[0-9A-Za-z]+|av\d+)/i)
  if (!match) return ''
  const token = match[1]
  return token.toLowerCase().startsWith('bv') ? `BV${token.slice(2)}` : token.toLowerCase()
}

function getPlaylistBadge(pl: FavoritePlaylist): { label: string; cls: string } {
  const src = getFavoritePlaylistSource(pl)
  if (src === 'qqmusic') {
    return { label: bi('QQ音乐', 'QQ Music'), cls: 'bg-emerald-600/85 text-white' }
  }
  if (src === 'bilibili') {
    const kind = getFavoritePlaylistKind(pl, src)
    if (kind === 'season') {
      return { label: bi('B站合集', 'Bili Series'), cls: 'bg-purple-600/85 text-white' }
    }
    if (kind === 'pages') {
      return { label: bi('B站分P', 'Bili Multi-P'), cls: 'bg-pink-600/85 text-white' }
    }
    return { label: bi('B站收藏夹', 'Bili Folder'), cls: 'bg-pink-600/85 text-white' }
  }
  return { label: bi('网易云', 'NetEase'), cls: 'bg-red-600/85 text-white' }
}

type RecoverableCatalogSource = 'netease' | 'qqmusic' | 'kugou'

function extractFailedCatalogId(song: FavoriteSong, source: RecoverableCatalogSource): string {
  const parsed = parseTrackRef(song.track_id)
  if (source === 'qqmusic') {
    return String(song.song_mid || parsed.song_mid || '').trim()
  }
  if (source === 'kugou') {
    return String(song.song_id || parsed.song_id || '').trim()
  }
  return String(song.song_id || parsed.song_id || song.id || '').trim()
}

function getRecoverySourceOrder(song: FavoriteSong, originalSource: RecoverableCatalogSource): RecoverableCatalogSource[] {
  if (originalSource === 'netease') {
    return shouldPreferQqFirst(song) ? ['qqmusic', 'netease', 'kugou'] : ['netease', 'qqmusic', 'kugou']
  }
  if (originalSource === 'qqmusic') {
    return ['qqmusic', 'netease', 'kugou']
  }
  return ['kugou', 'netease', 'qqmusic']
}

async function tryRecoverAndEnqueueSong(
  song: FavoriteSong,
  originalSource: RecoverableCatalogSource,
  playNow: boolean,
  primaryError: unknown,
): Promise<boolean> {
  const title = String(song.name || '').trim()
  if (!title) return false

  const artist = getSongArtists(song)
  const query = `${title} ${artist}`.trim()
  const failedOriginalId = extractFailedCatalogId(song, originalSource)
  const shouldRepair =
    isDeadTrackIdError(primaryError)
    || !failedOriginalId
    || (originalSource === 'netease' && shouldPreferQqFirst(song))

  for (const candSource of getRecoverySourceOrder(song, originalSource)) {
    if (candSource === 'netease') {
      let candidates: any[] = []
      try {
        const res = await apiGet<any>(`/search?keywords=${encodeURIComponent(query)}&limit=6`)
        candidates = res?.raw?.result?.songs || []
      } catch {
        continue
      }
      const ranked = candidates
        .map((item: any) => {
          const id = String(item?.id ?? '').trim()
          const candArtist = (item?.ar || item?.artists || [])
            .map((a: any) => String(a?.name || '').trim())
            .filter(Boolean)
            .join(', ')
          const score = id && !(originalSource === 'netease' && id === failedOriginalId)
            ? scoreTrackMatch({ title, artist }, { title: String(item?.name || ''), artist: candArtist })
            : -1
          return { item, score }
        })
        .filter((entry) => entry.score >= 70)
        .sort((a, b) => b.score - a.score)
        .slice(0, 2)

      for (const { item } of ranked) {
        try {
          await apiPost('/queue/netease', buildNeteaseQueuePayload(item, playNow))
          const repaired = shouldRepair || originalSource === 'netease'
          if (repaired) {
            replaceFavoriteSong(song, item)
            refresh()
          }
          const badge = formatSourceBadge('netease')
          emitActionFeedback({
            action: playNow ? 'play' : 'queue',
            title,
            count: 1,
            message: repaired
              ? bi(
                  `原收藏记录已失效，已自动修复并${playNow ? '播放' : '加入队列'}《${title}》（${badge}）`,
                  `Repaired stale bookmark and ${playNow ? 'playing' : 'queued'} "${title}" (${badge})`,
                )
              : bi(
                  `原音源暂不可播，已自动切换 ${badge} ${playNow ? '播放' : '加入队列'}《${title}》`,
                  `Fallback to ${badge} for "${title}"`,
                ),
          })
          return true
        } catch {
          // Try next candidate
        }
      }
      continue
    }

    if (candSource === 'qqmusic') {
      let candidates: any[] = []
      try {
        const res = await apiGet<any>(`/qqmusic/search/songs?keywords=${encodeURIComponent(query)}&limit=6`)
        candidates = res?.songs || []
      } catch {
        continue
      }
      const ranked = candidates
        .map((item: any) => {
          const mid = String(item?.mid || item?.songmid || item?.song_mid || '').trim()
          const candArtist = (item?.singer || [])
            .map((s: any) => String(s?.name || '').trim())
            .filter(Boolean)
            .join(', ')
          const score = mid && !(originalSource === 'qqmusic' && mid === failedOriginalId)
            ? scoreTrackMatch({ title, artist }, { title: String(item?.name || item?.title || ''), artist: candArtist })
            : -1
          return { item, mid, candArtist, score }
        })
        .filter((entry) => entry.score >= 70)
        .sort((a, b) => b.score - a.score)
        .slice(0, 2)

      for (const { item, mid, candArtist } of ranked) {
        const albumMid = String(item?.album?.mid || item?.albummid || item?.album_mid || '').trim()
        const albumName = String(item?.album?.name || item?.albumname || '').trim()
        const rawInterval = Number(item?.interval || 0)
        const durationMs = rawInterval > 0 ? rawInterval * 1000 : (Number(item?.dt || item?.duration_ms || 0) || song.dt)
        const coverUrl = albumMid
          ? `https://y.gtimg.cn/music/photo_new/T002R300x300M000${albumMid}.jpg`
          : getSongArtwork(song)
        try {
          await apiPost('/queue/qqmusic', {
            song_mid: mid,
            title: String(item?.name || item?.title || title),
            artist: candArtist || artist,
            album_mid: albumMid,
            play_now: playNow,
            ...qqmusicQualityPayload(),
            duration_ms: durationMs,
          })
          const repaired = shouldRepair || originalSource === 'qqmusic'
          if (repaired) {
            replaceFavoriteSong(
              song,
              buildTrackFavoritePayload({
                source: 'qqmusic',
                track_id: `qqmusic:${mid}`,
                song_mid: mid,
                title: String(item?.name || item?.title || title),
                artist: candArtist || artist,
                album: albumName || getSongAlbum(song),
                artwork_url: coverUrl,
                duration_ms: durationMs,
              }),
            )
            refresh()
          }
          const badge = formatSourceBadge('qqmusic')
          emitActionFeedback({
            action: playNow ? 'play' : 'queue',
            title,
            count: 1,
            message: repaired
              ? bi(
                  `原收藏记录已失效，已自动修复并${playNow ? '播放' : '加入队列'}《${title}》（${badge}）`,
                  `Repaired stale bookmark and ${playNow ? 'playing' : 'queued'} "${title}" (${badge})`,
                )
              : bi(
                  `原音源暂不可播，已自动切换 ${badge} ${playNow ? '播放' : '加入队列'}《${title}》`,
                  `Fallback to ${badge} for "${title}"`,
                ),
          })
          return true
        } catch {
          // Try next candidate
        }
      }
      continue
    }

    if (candSource === 'kugou') {
      let candidates: any[] = []
      try {
        const res = await apiGet<any>(`/kugou/search?keywords=${encodeURIComponent(query)}&limit=6`)
        candidates = res?.songs || []
      } catch {
        continue
      }
      const ranked = candidates
        .map((item: any) => {
          const kgId = String(item?.id || '').trim()
          const candArtist = String(item?.artist || '').trim()
          const score = kgId && !(originalSource === 'kugou' && kgId === failedOriginalId)
            ? scoreTrackMatch({ title, artist }, { title: String(item?.name || ''), artist: candArtist })
            : -1
          return { item, kgId, candArtist, score }
        })
        .filter((entry) => entry.score >= 70)
        .sort((a, b) => b.score - a.score)
        .slice(0, 2)

      for (const { item, kgId, candArtist } of ranked) {
        const durationMs = Number(item?.duration_ms || 0) || song.dt
        const coverUrl = String(item?.cover_url || '').trim() || getSongArtwork(song)
        try {
          await apiPost('/queue/kugou', {
            song_id: kgId,
            title: String(item?.name || title),
            artist: candArtist || artist,
            album: String(item?.album || getSongAlbum(song) || ''),
            duration_ms: durationMs,
            cover_url: coverUrl,
            play_now: playNow,
          })
          const repaired = shouldRepair || originalSource === 'kugou'
          if (repaired) {
            replaceFavoriteSong(
              song,
              buildTrackFavoritePayload({
                source: 'kugou',
                track_id: `kugou:${kgId}`,
                song_id: kgId,
                title: String(item?.name || title),
                artist: candArtist || artist,
                album: String(item?.album || getSongAlbum(song) || ''),
                artwork_url: coverUrl,
                duration_ms: durationMs,
              }),
            )
            refresh()
          }
          const badge = formatSourceBadge('kugou')
          emitActionFeedback({
            action: playNow ? 'play' : 'queue',
            title,
            count: 1,
            message: repaired
              ? bi(
                  `原收藏记录已失效，已自动修复并${playNow ? '播放' : '加入队列'}《${title}》（${badge}）`,
                  `Repaired stale bookmark and ${playNow ? 'playing' : 'queued'} "${title}" (${badge})`,
                )
              : bi(
                  `原音源暂不可播，已自动切换 ${badge} ${playNow ? '播放' : '加入队列'}《${title}》`,
                  `Fallback to ${badge} for "${title}"`,
                ),
          })
          return true
        } catch {
          // Try next candidate
        }
      }
    }
  }

  return false
}

async function enqueueFavoriteSong(song: FavoriteSong, playNow: boolean): Promise<{ recovered: boolean }> {
  const source = getSongSource(song)
  const parsed = parseTrackRef(song.track_id)

  if (source === 'bilibili') {
    const videoId = getBilibiliVideoId(song)
    if (!videoId) {
      throw new Error(bi('未找到 B 站视频 ID', 'Bilibili video ID not found'))
    }
    await apiPost('/queue/bilibili', {
      video_id: videoId,
      title: song.name,
      artist: getSongArtists(song),
      album: getSongAlbum(song),
      play_now: playNow,
      cover_url: getSongArtwork(song),
      duration_ms: song.dt,
    })
    return { recovered: false }
  }

  if (source === 'qqmusic') {
    const songMid = String(song.song_mid || parsed.song_mid || '').trim()
    try {
      if (!songMid) {
        throw new Error(bi('未找到 QQ 音乐歌曲 MID', 'QQ Music song MID not found'))
      }
      await apiPost('/queue/qqmusic', {
        song_mid: songMid,
        title: song.name,
        artist: getSongArtists(song),
        album_mid: String(song.album_mid || ''),
        play_now: playNow,
        ...qqmusicQualityPayload(),
        duration_ms: song.dt,
      })
      return { recovered: false }
    } catch (err) {
      if ((!songMid || isRecoverablePlaybackError(err)) && await tryRecoverAndEnqueueSong(song, 'qqmusic', playNow, err)) {
        return { recovered: true }
      }
      if (isRecoverablePlaybackError(err)) {
        throw new Error(
          bi(
            '原收藏曲目暂不可播（可能是旧版收藏 ID 失效或原音源已下架/无版权），自动跨源匹配未找到可用版本，建议删除后重新搜索收藏',
            'Saved track is unavailable (stale bookmark ID or removed/no-copyright track) and cross-source recovery found no playable match.',
          ),
        )
      }
      throw err
    }
  }

  if (source === 'kugou') {
    const songId = String(song.song_id || parsed.song_id || '').trim()
    try {
      if (!songId) {
        throw new Error(bi('未找到酷狗歌曲 ID', 'Kugou song ID not found'))
      }
      await apiPost('/queue/kugou', {
        song_id: songId,
        title: song.name,
        artist: getSongArtists(song),
        album: getSongAlbum(song),
        duration_ms: song.dt,
        cover_url: getSongArtwork(song),
        play_now: playNow,
      })
      return { recovered: false }
    } catch (err) {
      if ((!songId || isRecoverablePlaybackError(err)) && await tryRecoverAndEnqueueSong(song, 'kugou', playNow, err)) {
        return { recovered: true }
      }
      if (isRecoverablePlaybackError(err)) {
        throw new Error(
          bi(
            '原收藏曲目暂不可播（可能是旧版收藏 ID 失效或原音源已下架/无版权），自动跨源匹配未找到可用版本，建议删除后重新搜索收藏',
            'Saved track is unavailable (stale bookmark ID or removed/no-copyright track) and cross-source recovery found no playable match.',
          ),
        )
      }
      throw err
    }
  }

  if (source === 'jellyfin') {
    const itemId = String(song.item_id || parsed.item_id || '').trim()
    if (!itemId) {
      throw new Error(bi('未找到 Jellyfin 曲目 ID', 'Jellyfin item ID not found'))
    }
    await apiPost('/queue/jellyfin', {
      item_id: itemId,
      title: song.name,
      artist: getSongArtists(song),
      album: getSongAlbum(song),
      duration_ms: song.dt,
      cover_url: getSongArtwork(song),
      play_now: playNow,
    })
    return { recovered: false }
  }

  if (source === 'ytdlp') {
    const targetUrl = String(song.webpage_url || song.source_url || '').trim()
    if (!targetUrl) {
      throw new Error(bi('未找到原视频链接', 'Original media URL not found'))
    }
    await apiPost('/queue/ytdlp', {
      url: targetUrl,
      title: song.name,
      artist: getSongArtists(song),
      album: getSongAlbum(song),
      cover_url: getSongArtwork(song),
      duration_ms: song.dt,
      play_now: playNow,
    })
    return { recovered: false }
  }

  if (source === 'url') {
    const streamUrl = String(song.source_url || song.webpage_url || '').trim()
    if (!streamUrl) {
      throw new Error(bi('未找到直链音频地址', 'Direct stream URL not found'))
    }
    await apiPost('/queue/url', {
      url: streamUrl,
      title: song.name,
      artist: getSongArtists(song),
      play_now: playNow,
    })
    return { recovered: false }
  }

  if (source === 'local') {
    const localPath = String(song.path || song.source_url || extractLocalPath(song.track_id)).trim()
    if (!localPath) {
      throw new Error(bi('未找到本地音频路径', 'Local audio path not found'))
    }
    await apiPost('/queue/local', {
      path: localPath,
      play_now: playNow,
    })
    return { recovered: false }
  }

  if (source === 'upload') {
    throw new Error(bi('临时上传曲目不支持从收藏重播', 'Temporary uploads cannot be replayed from bookmarks'))
  }

  try {
    await apiPost('/queue/netease', buildNeteaseQueuePayload(song, playNow))
    return { recovered: false }
  } catch (err) {
    if (isRecoverablePlaybackError(err) && await tryRecoverAndEnqueueSong(song, 'netease', playNow, err)) {
      return { recovered: true }
    }
    if (isRecoverablePlaybackError(err)) {
      throw new Error(
        bi(
          '原收藏曲目暂不可播（可能是旧版收藏 ID 失效或原音源已下架/无版权），自动跨源匹配未找到可用版本，建议删除后重新搜索收藏',
          'Saved track is unavailable (stale bookmark ID or removed/no-copyright track) and cross-source recovery found no playable match.',
        ),
      )
    }
    throw err
  }
}

async function playSong(song: FavoriteSong) {
  const key = `${getFavoriteSongKey(song) || String(song.id)}:play`
  await actionFeedback.run(
    key,
    () => enqueueFavoriteSong(song, true),
    {
      onSuccess: (res) => {
        if (!res.recovered) {
          emitActionFeedback({
            action: 'play',
            title: song.name,
            count: 1,
            message: bi(`正在播放「${song.name}」`, `Now playing "${song.name}"`),
          })
        }
      },
      onError: (e: any) => {
        const msg = String(e?.message ?? e)
        showActionError(bi(`点歌失败: ${msg}`, `Failed to play track: ${msg}`))
      },
    },
  )
}

async function addToQueue(song: FavoriteSong) {
  const key = `${getFavoriteSongKey(song) || String(song.id)}:queue`
  await actionFeedback.run(
    key,
    () => enqueueFavoriteSong(song, false),
    {
      onSuccess: (res) => {
        if (!res.recovered) {
          emitActionFeedback({
            action: 'queue',
            title: song.name,
            count: 1,
            message: bi(`已加入播放队列「${song.name}」`, `Added "${song.name}" to queue`),
          })
        }
      },
      onError: (e: any) => {
        const msg = String(e?.message ?? e)
        showActionError(bi(`添加到队列失败: ${msg}`, `Failed to add to queue: ${msg}`))
      },
    },
  )
}

function openPlaylist(playlist: FavoritePlaylist) {
  void router.push(buildFavoritePlaylistRoute(playlist))
}

async function enqueueSavedPlaylist(pl: FavoritePlaylist) {
  const plKey = getFavoritePlaylistKey(pl)
  if (!plKey) return
  const key = `pl:${plKey}`
  await actionFeedback.run(
    key,
    async () => {
      const src = getFavoritePlaylistSource(pl)
      if (src === 'qqmusic') {
        const res = await apiPost<any>(
          '/queue/qqmusic/playlist',
          {
            playlist_id: String(pl.id),
            play_first: false,
          },
          qqUserHeaders(),
        )
        const added = Number(res?.added ?? 0)
        return {
          count: added || 1,
          message: bi(`已加入《${res?.title || pl.name}》共 ${added} 首曲目`, `Queued ${added} track(s) from "${res?.title || pl.name}"`),
        }
      }
      if (src === 'bilibili') {
        const kind = getFavoritePlaylistKind(pl, src)
        if (kind === 'pages') {
          const res = await apiPost<any>('/queue/bilibili', {
            video_id: String(pl.id),
            include_all_pages: true,
            title: pl.name,
            artist: pl.creator?.nickname || '',
            album: '',
            play_now: false,
            cover_url: pl.coverImgUrl || '',
          })
          const count = Number(res?.count ?? 0)
          return {
            count: count || 1,
            message: bi(`已加入《${pl.name}》共 ${count} 个分P`, `Queued ${count} parts from "${pl.name}"`),
          }
        }
        const res = await apiPost<any>('/queue/bilibili/collection', {
          url: pl.url || '',
          kind,
          collection_id: /^\d+$/.test(String(pl.id)) ? Number(pl.id) : undefined,
          mid: pl.mid && /^\d+$/.test(String(pl.mid)) ? Number(pl.mid) : undefined,
          limit: 100,
          play_now: false,
        }, bilibiliUserHeaders())
        const count = Number(res?.count ?? 0)
        return {
          count: count || 1,
          message: bi(`已加入《${res?.title || pl.name}》共 ${count} 个视频`, `Queued ${count} video(s) from "${res?.title || pl.name}"`),
        }
      }
      const detailRes = await apiGet<any>(`/netease/playlist/${encodeURIComponent(String(pl.id))}/detail`)
      const tracks = detailRes?.playlist?.tracks || []
      if (!tracks.length) {
        throw new Error(bi('歌单为空或无法获取歌曲', 'Playlist is empty or could not be loaded'))
      }
      const res = await enqueueNeteaseTracks(tracks)
      return {
        count: res.addedCount || 1,
        message: bi(`已加入《${pl.name}》共 ${res.addedCount} 首曲目`, `Queued ${res.addedCount} track(s) from "${pl.name}"`),
      }
    },
    {
      onSuccess: (info) => {
        emitActionFeedback({
          action: 'queue',
          count: info.count,
          message: info.message,
        })
      },
      onError: (e: any) => {
        showActionError(bi(`批量加入队列失败: ${String(e?.message ?? e)}`, `Failed to queue playlist: ${String(e?.message ?? e)}`))
      },
    },
  )
}

function parseQuickAddTarget(rawInput: string, mode: 'auto' | FavoritePlaylistSource): { source: FavoritePlaylistSource; value: string } | null {
  const text = rawInput.trim()
  if (!text) return null

  const extractUrl = (s: string) => {
    const m = s.match(/https?:\/\/[^\s]+/i)
    return m ? m[0] : s
  }
  const cleaned = extractUrl(text)

  if (mode === 'bilibili' || (mode === 'auto' && /(?:bilibili\.com|b23\.tv|\bBV[0-9A-Za-z]+\b|\bav\d+\b)/i.test(cleaned))) {
    return { source: 'bilibili', value: cleaned }
  }

  const qqMatch = cleaned.match(/(?:y\.qq\.com\/n\/ryqq\/playlist\/|y\.qq\.com\/.*?[?&](?:id|disstid)=|qq(?:music)?:)(\d+)/i)
  if (qqMatch) {
    return { source: 'qqmusic', value: qqMatch[1] }
  }
  if (mode === 'qqmusic') {
    const digits = cleaned.match(/(\d{4,})/)
    return digits ? { source: 'qqmusic', value: digits[1] } : null
  }

  const neteaseMatch = cleaned.match(/(?:music\.163\.com\/.*?playlist(?:\?id=|\/)|netease:)(\d+)/i)
  if (neteaseMatch) {
    return { source: 'netease', value: neteaseMatch[1] }
  }
  if (/^\d{4,}$/.test(cleaned)) {
    return { source: 'netease', value: cleaned }
  }

  return null
}

async function handleQuickAddPlaylist() {
  const raw = quickAddInput.value.trim()
  if (!raw || quickAddBusy.value) return
  const target = parseQuickAddTarget(raw, quickAddSource.value)
  if (!target) {
    showActionError(
      bi(
        '无法识别链接或 ID，请粘贴网易云歌单、QQ 音乐歌单或 B 站收藏夹/合集链接',
        'Could not recognize URL or ID. Paste a NetEase playlist, QQ Music playlist, or Bilibili folder/series link.',
      ),
    )
    return
  }

  quickAddBusy.value = true
  try {
    let bookmarkPayload: FavoritePlaylist | null = null
    if (target.source === 'bilibili') {
      const res = await apiGet<any>(
        `/bilibili/collections/resolve?url=${encodeURIComponent(target.value)}&limit=12`,
        bilibiliUserHeaders(),
      )
      const kind = res?.kind === 'season' ? 'season' : res?.kind === 'pages' ? 'pages' : 'fav'
      const id = kind === 'pages' ? String(res?.items?.[0]?.video_id || '') : res?.id
      bookmarkPayload = {
        id,
        source: 'bilibili',
        kind,
        mid: res?.mid ?? undefined,
        url: res?.url || target.value,
        name: res?.title || bi('B站收藏夹 / 合集', 'Bilibili Collection'),
        coverImgUrl: res?.cover || res?.items?.[0]?.artwork_url || undefined,
        trackCount: Number(res?.total || 0) || undefined,
        creator: res?.creator ? { nickname: res.creator } : undefined,
      }
    } else if (target.source === 'qqmusic') {
      const res = await apiGet<any>(`/qqmusic/playlist/${encodeURIComponent(target.value)}/detail`, qqUserHeaders())
      const pl = res?.playlist
      if (!pl) throw new Error(bi('未找到 QQ 音乐歌单', 'QQ Music playlist not found'))
      bookmarkPayload = {
        id: String(pl.id || target.value),
        source: 'qqmusic',
        kind: 'playlist',
        name: pl.name,
        coverImgUrl: pl.coverImgUrl || undefined,
        playCount: pl.playCount,
        trackCount: pl.trackCount,
        creator: pl.creator,
        url: pl.url,
      }
    } else {
      const res = await apiGet<any>(`/netease/playlist/${encodeURIComponent(target.value)}/detail`)
      const pl = res?.playlist
      if (!pl) throw new Error(bi('未找到网易云歌单', 'NetEase playlist not found'))
      bookmarkPayload = {
        id: Number(pl.id),
        source: 'netease',
        kind: 'playlist',
        name: pl.name,
        coverImgUrl: pl.coverImgUrl || undefined,
        playCount: pl.playCount,
        trackCount: Array.isArray(pl.tracks) ? pl.tracks.length : pl.trackCount,
        creator: pl.creator,
      }
    }

    if (bookmarkPayload) {
      const key = getFavoritePlaylistKey(bookmarkPayload)
      const alreadySaved = playlists.value.some((p) => getFavoritePlaylistKey(p) === key)
      if (!alreadySaved) {
        toggleFavoritePlaylist(bookmarkPayload)
        refresh()
        showActionNotice(bi(`已收藏《${bookmarkPayload.name}》到本地`, `Bookmarked "${bookmarkPayload.name}" locally`))
      } else {
        showActionNotice(bi(`《${bookmarkPayload.name}》已在本地收藏中`, `"${bookmarkPayload.name}" is already bookmarked`))
      }
      quickAddInput.value = ''
    }
  } catch (e: any) {
    showActionError(bi(`添加收藏失败: ${String(e?.message ?? e)}`, `Failed to add bookmark: ${String(e?.message ?? e)}`))
  } finally {
    quickAddBusy.value = false
  }
}

function unfavSong(song: FavoriteSong) {
  removeFavoriteSong(song)
  refresh()
  emitActionFeedback({
    action: 'unbookmark',
    message: bi(`已移除本地收藏「${song.name}」`, `Removed "${song.name}" from bookmarks`),
  })
}

function unfavPlaylist(pl: FavoritePlaylist) {
  removeFavoritePlaylist(pl)
  refresh()
  emitActionFeedback({
    action: 'unbookmark',
    message: bi(`已移除本地收藏《${pl.name}》`, `Removed "${pl.name}" from bookmarks`),
  })
}

onMounted(refresh)
</script>

<template>
  <div class="h-full flex flex-col bg-gray-50">
    <div class="bg-white border-b border-gray-200 px-4 md:px-6 py-4 sticky top-0 z-20 transition-colors">
      <div class="max-w-6xl mx-auto flex items-center justify-between gap-3">
        <div class="flex items-center gap-3 min-w-0">
          <div class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-blue-200 bg-blue-50 text-blue-600">
            <Bookmark :size="18" />
          </div>
          <div class="flex items-center gap-3 min-w-0">
            <h1 class="text-lg sm:text-xl font-semibold text-gray-900 tracking-tight whitespace-nowrap">{{ t('nav.favorites') }}</h1>
            <span class="hidden md:inline-block border-l border-gray-200 pl-3 text-xs text-gray-500 truncate">
              {{ bi('仅保存在当前浏览器本地的歌曲、歌单与 B 站收藏夹 / 合集', 'Songs, playlists, and Bilibili collections saved locally in this browser') }}
            </span>
          </div>
        </div>

        <div class="theme-filter-group inline-flex shrink-0 rounded-xl p-1" role="tablist" :aria-label="bi('本地收藏分类', 'Bookmark categories')">
          <button
            type="button"
            role="tab"
            :aria-selected="activeTab === 'songs'"
            class="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all whitespace-nowrap"
            :class="activeTab === 'songs' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
            @click="activeTab = 'songs'"
          >
            <Music :size="14" />
            <span>{{ bi('歌曲', 'Songs') }}</span>
            <span class="opacity-60">{{ sortedSongs.length }}</span>
          </button>

          <button
            type="button"
            role="tab"
            :aria-selected="activeTab === 'playlists'"
            class="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all whitespace-nowrap"
            :class="activeTab === 'playlists' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
            @click="activeTab = 'playlists'"
          >
            <ListMusic :size="14" />
            <span>{{ bi('歌单 / 合集', 'Lists') }}</span>
            <span class="opacity-60">{{ sortedPlaylists.length }}</span>
          </button>
        </div>
      </div>
    </div>

    <div class="flex-1 overflow-y-auto px-4 md:px-6 py-5 pb-8 scrollbar-thin">
      <!-- ==================== SONGS TAB ==================== -->
      <template v-if="activeTab === 'songs'">
        <EmptyState
          v-if="sortedSongs.length === 0"
          :icon="Music"
          :title="bi('暂无本地收藏歌曲', 'No bookmarked songs yet')"
          :description="bi('你可以在网易云、QQ音乐或 B 站搜索与喜欢列表里点击心形收藏到本地', 'Click the heart icon on NetEase, QQ Music, or Bilibili results to bookmark tracks locally')"
        />

        <div v-else class="max-w-6xl mx-auto space-y-4 fade-in">
          <div v-if="songSourceOptions.length > 1" class="theme-filter-group inline-flex flex-wrap rounded-xl p-1">
            <button
              type="button"
              class="rounded-lg px-2.5 py-1 text-xs font-medium transition-all"
              :class="songSourceFilter === 'all' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
              @click="songSourceFilter = 'all'"
            >
              {{ bi('全部', 'All') }} {{ sortedSongs.length }}
            </button>
            <button
              v-for="opt in songSourceOptions"
              :key="opt.source"
              type="button"
              class="rounded-lg px-2.5 py-1 text-xs font-medium transition-all"
              :class="songSourceFilter === opt.source ? 'theme-filter-tab-active' : 'theme-filter-tab'"
              @click="songSourceFilter = opt.source"
            >
              {{ opt.label }} {{ opt.count }}
            </button>
          </div>

          <div class="music-list-card bg-white rounded-2xl border border-gray-200 shadow-sm overflow-hidden">
            <div class="music-list-head hidden lg:grid music-grid-std px-4 py-3 text-xs font-medium border-b border-gray-100 whitespace-nowrap">
              <span class="text-center">#</span>
              <span>{{ bi('标题', 'Title') }}</span>
              <span>{{ bi('歌手', 'Artist') }}</span>
              <span>{{ bi('专辑', 'Album') }}</span>
              <span class="text-right">{{ bi('时长', 'Duration') }}</span>
              <span class="text-right">{{ bi('操作', 'Actions') }}</span>
            </div>

            <div class="divide-y divide-gray-100">
              <div
                v-for="(song, index) in filteredSongs"
                :key="getFavoriteSongKey(song) || song.id"
                class="grid music-grid-std group px-4 py-2.5 music-list-row"
              >
                <div class="music-list-index hidden lg:block text-center text-xs text-gray-400 font-mono tabular-nums font-medium">
                  {{ index + 1 }}
                </div>

                <div class="flex items-center gap-3 min-w-0">
                  <div class="w-10 h-10 rounded-lg overflow-hidden flex-shrink-0 relative group/cover shadow-sm bg-gray-100">
                    <img
                      v-if="getSongArtwork(song)"
                      referrerpolicy="no-referrer"
                      :src="artworkUrl(getSongArtwork(song))"
                      :alt="song.name"
                      class="w-full h-full object-cover"
                    />
                    <div v-else class="theme-accent-gradient w-full h-full flex items-center justify-center">
                      <Music :size="16" class="opacity-80" />
                    </div>
                    <div
                      class="absolute inset-0 bg-black/35 opacity-0 group-hover/cover:opacity-100 flex items-center justify-center transition-all cursor-pointer backdrop-blur-[1px]"
                      @click="playSong(song)"
                    >
                      <Play :size="16" class="text-white drop-shadow-md" fill="currentColor" />
                    </div>
                  </div>

                  <div class="min-w-0 flex-1">
                    <div class="flex items-center gap-1.5 min-w-0">
                      <span class="music-list-title font-semibold text-gray-900 truncate text-sm transition-colors" :title="song.name">
                        {{ song.name }}
                      </span>
                      <span class="shrink-0 whitespace-nowrap rounded-md bg-gray-100 px-1.5 py-0.5 text-[10px] font-medium text-gray-500">
                        {{ getSongSourceLabel(song) }}
                      </span>
                    </div>
                    <div class="text-xs text-gray-500 lg:hidden truncate mt-0.5">
                      {{ getSongArtists(song) || bi('未知作者', 'Unknown artist') }}
                    </div>
                  </div>
                </div>

                <div class="hidden lg:block text-[13px] text-gray-600 truncate" :title="getSongArtists(song)">
                  {{ getSongArtists(song) || bi('未知作者', 'Unknown artist') }}
                </div>

                <div class="hidden lg:block text-[13px] text-gray-500 truncate" :title="getSongAlbum(song)">
                  {{ getSongAlbum(song) || '—' }}
                </div>

                <div class="hidden lg:block text-right text-xs text-gray-400 font-mono tabular-nums whitespace-nowrap">
                  {{ formatDuration(song.dt) }}
                </div>

                <div class="flex items-center justify-end gap-1">
                  <a
                    v-if="(isBilibiliSong(song) || getSongSource(song) === 'ytdlp' || getSongSource(song) === 'url') && getSongWebpageUrl(song)"
                    :href="getSongWebpageUrl(song)"
                    target="_blank"
                    rel="noreferrer noopener"
                    class="music-list-action"
                    :title="isBilibiliSong(song) ? bi('打开原视频', 'Open original video') : bi('打开原链接', 'Open original link')"
                  >
                    <ExternalLink :size="16" />
                  </a>

                  <QueueActionButton
                    kind="queue"
                    :state="actionFeedback.stateOf(`${getFavoriteSongKey(song) || String(song.id)}:queue`)"
                    :title="bi('添加到队列', 'Add to queue')"
                    :done-title="bi('已加入队列', 'Added to queue')"
                    @click="addToQueue(song)"
                  />

                  <QueueActionButton
                    kind="play"
                    :state="actionFeedback.stateOf(`${getFavoriteSongKey(song) || String(song.id)}:play`)"
                    :title="bi('立即播放', 'Play now')"
                    :done-title="bi('已开始播放', 'Playing')"
                    @click="playSong(song)"
                  />

                  <button
                    type="button"
                    class="music-list-action music-list-action--danger"
                    :title="bi('取消收藏', 'Remove bookmark')"
                    @click="unfavSong(song)"
                  >
                    <Trash2 :size="16" />
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </template>

      <!-- ==================== PLAYLISTS & COLLECTIONS TAB ==================== -->
      <template v-else>
        <div class="max-w-6xl mx-auto space-y-5 fade-in">
          <!-- Quick-Add Bar for NetEase / QQ Music / Bilibili Collections -->
          <div class="bg-white rounded-2xl border border-gray-200 p-3.5 shadow-sm flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5">
            <select
              v-model="quickAddSource"
              :aria-label="bi('选择链接来源', 'Select link source')"
              class="px-2.5 py-2 bg-gray-100 border border-transparent focus:bg-white focus:border-blue-500 rounded-lg text-xs font-medium text-gray-700 outline-none shrink-0"
            >
              <option value="auto">{{ bi('自动识别', 'Auto Detect') }}</option>
              <option value="netease">{{ bi('网易云歌单', 'NetEase Playlist') }}</option>
              <option value="qqmusic">{{ bi('QQ音乐歌单', 'QQ Music Playlist') }}</option>
              <option value="bilibili">{{ bi('B站收藏 / 合集', 'Bilibili Folder/Series') }}</option>
            </select>

            <div class="relative flex-1 min-w-0">
              <Link2 :size="15" class="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
              <input
                v-model="quickAddInput"
                type="text"
                :placeholder="bi('粘贴网易云歌单、QQ音乐歌单或 B 站收藏夹 / 合集链接直接收藏...', 'Paste a NetEase playlist, QQ Music playlist, or Bilibili folder / series link...')"
                class="w-full pl-9 pr-3 py-2 bg-gray-100 border border-transparent focus:bg-white focus:border-blue-500 rounded-lg text-xs sm:text-sm outline-none transition-all"
                @keyup.enter="handleQuickAddPlaylist"
              />
            </div>

            <button
              type="button"
              class="btn-primary text-xs py-2 px-3.5 shrink-0 justify-center"
              :disabled="quickAddBusy || !quickAddInput.trim()"
              @click="handleQuickAddPlaylist"
            >
              <Loader2 v-if="quickAddBusy" :size="14" class="animate-spin" />
              <Plus v-else :size="14" />
              <span>{{ bi('添加到本地收藏', 'Add Bookmark') }}</span>
            </button>
          </div>

          <!-- Source Filter Pills -->
          <div v-if="sortedPlaylists.length > 0" class="theme-filter-group inline-flex flex-wrap rounded-xl p-1">
            <button
              type="button"
              class="rounded-lg px-2.5 py-1 text-xs font-medium transition-all"
              :class="playlistSourceFilter === 'all' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
              @click="playlistSourceFilter = 'all'"
            >
              {{ bi('全部', 'All') }} {{ sortedPlaylists.length }}
            </button>
            <button
              type="button"
              class="rounded-lg px-2.5 py-1 text-xs font-medium transition-all"
              :class="playlistSourceFilter === 'netease' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
              @click="playlistSourceFilter = 'netease'"
            >
              {{ bi('网易云', 'NetEase') }} {{ playlistCounts.netease }}
            </button>
            <button
              type="button"
              class="rounded-lg px-2.5 py-1 text-xs font-medium transition-all"
              :class="playlistSourceFilter === 'qqmusic' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
              @click="playlistSourceFilter = 'qqmusic'"
            >
              {{ bi('QQ音乐', 'QQ Music') }} {{ playlistCounts.qqmusic }}
            </button>
            <button
              type="button"
              class="rounded-lg px-2.5 py-1 text-xs font-medium transition-all"
              :class="playlistSourceFilter === 'bilibili' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
              @click="playlistSourceFilter = 'bilibili'"
            >
              {{ bi('B站收藏 / 合集', 'Bilibili') }} {{ playlistCounts.bilibili }}
            </button>
          </div>

          <EmptyState
            v-if="sortedPlaylists.length === 0"
            :icon="ListMusic"
            :title="bi('暂无本地收藏歌单或合集', 'No bookmarked playlists or collections yet')"
            :description="bi('可以在「我的喜欢」「歌单广场」或上方输入框粘贴网易云 / QQ音乐歌单、B站收藏夹与合集收藏到本地', 'Bookmark NetEase playlists, QQ Music playlists, or Bilibili folders & series from Liked, Playlists, or the quick-add box above')"
          />

          <EmptyState
            v-else-if="filteredPlaylists.length === 0"
            :icon="ListMusic"
            :title="bi('当前分类暂无收藏', 'No bookmarks in this category')"
            :description="bi('切换其他分类，或在上方直接粘贴对应平台的链接添加收藏', 'Switch categories or paste a link above to add one')"
          />

          <div v-else class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-3 sm:gap-4 md:gap-5">
            <div
              v-for="pl in filteredPlaylists"
              :key="getFavoritePlaylistKey(pl)"
              class="group relative flex flex-col gap-2.5 bg-white rounded-2xl border border-gray-200/80 p-2.5 shadow-sm hover:shadow-md transition-all"
            >
              <div
                class="relative aspect-square rounded-xl overflow-hidden shadow-sm bg-gray-100 cursor-pointer"
                @click="openPlaylist(pl)"
              >
                <img
                  v-if="playlistCoverUrl(pl.coverImgUrl || pl.picUrl, '300y300')"
                  referrerpolicy="no-referrer"
                  :src="playlistCoverUrl(pl.coverImgUrl || pl.picUrl, '300y300')"
                  :alt="pl.name"
                  class="w-full h-full object-cover transition-transform duration-500 group-hover:scale-105"
                />
                <div v-else class="theme-accent-gradient w-full h-full flex items-center justify-center">
                  <Tv v-if="getFavoritePlaylistSource(pl) === 'bilibili'" :size="26" class="opacity-85" />
                  <ListMusic v-else :size="26" class="opacity-85" />
                </div>

                <!-- Source / Type Badge -->
                <span
                  class="absolute top-2 left-2 rounded-md px-1.5 py-0.5 text-[10px] font-semibold backdrop-blur-md shadow-sm"
                  :class="getPlaylistBadge(pl).cls"
                >
                  {{ getPlaylistBadge(pl).label }}
                </span>

                <span
                  v-if="pl.trackCount && pl.trackCount > 0"
                  class="absolute bottom-2 right-2 rounded-md bg-black/60 text-white px-1.5 py-0.5 text-[10px] font-medium backdrop-blur-md tabular-nums"
                >
                  {{ getFavoritePlaylistSource(pl) === 'bilibili' ? bi(`${pl.trackCount} 个视频`, `${pl.trackCount}`) : bi(`${pl.trackCount} 首`, `${pl.trackCount}`) }}
                </span>
              </div>

              <div class="min-w-0 flex-1">
                <h3
                  class="font-bold text-gray-900 text-sm line-clamp-2 leading-snug group-hover:text-blue-600 transition-colors cursor-pointer mb-0.5"
                  :title="pl.name"
                  @click="openPlaylist(pl)"
                >
                  {{ pl.name }}
                </h3>
                <p v-if="pl.creator?.nickname" class="text-xs text-gray-500 truncate">{{ pl.creator.nickname }}</p>
              </div>

              <div class="flex items-center gap-1.5">
                <button
                  type="button"
                  class="btn-secondary text-xs py-1 px-2 flex-1 justify-center"
                  @click="openPlaylist(pl)"
                >
                  {{ bi('查看', 'View') }}
                </button>
                <QueueActionButton
                  kind="queue-all"
                  unstyled
                  :size="14"
                  class="btn-secondary text-xs py-1 px-2"
                  :state="actionFeedback.stateOf(`pl:${getFavoritePlaylistKey(pl)}`)"
                  :title="bi('全部加入队列', 'Queue all')"
                  :done-title="bi('已加入队列', 'Queued')"
                  @click="enqueueSavedPlaylist(pl)"
                />
                <button
                  type="button"
                  class="btn-secondary text-xs py-1 px-2 text-red-500 hover:bg-red-50 hover:border-red-200"
                  :title="bi('取消收藏', 'Remove bookmark')"
                  @click="unfavPlaylist(pl)"
                >
                  <Trash2 :size="14" />
                </button>
              </div>
            </div>
          </div>
        </div>
      </template>
    </div>
  </div>
  <FloatingErrorToast :message="actionError" />
  <FloatingToast :message="actionNotice" type="success" @close="actionNotice = ''" />
</template>

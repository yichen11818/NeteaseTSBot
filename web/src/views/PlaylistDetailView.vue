<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { apiGet, apiPost } from '../api'
import { buildNeteaseQueuePayload, enqueueNeteaseTracks, summarizeBulkEnqueueFailures } from '../utils/queue'
import { qqmusicQualityPayload } from '../utils/qqmusicQuality'
import { artworkUrl, playlistCoverUrl } from '../utils/artwork'
import {
  ArrowLeft,
  Play,
  Music,
  Heart,
  Search,
  ExternalLink,
} from 'lucide-vue-next'
import LoadingSpinner from '../components/LoadingSpinner.vue'
import FloatingErrorToast from '../components/FloatingErrorToast.vue'
import QueueActionButton from '../components/QueueActionButton.vue'
import { emitActionFeedback, useActionFeedback } from '../composables/useActionFeedback'
import {
  buildTrackFavoritePayload,
  getFavoriteSongKey,
  getFavoriteSongs,
  isFavoritePlaylist,
  toggleFavoritePlaylist,
  toggleFavoriteSong,
  type FavoritePlaylistKind,
  type FavoritePlaylistSource,
} from '../utils/favorites'
import { useTransientMessage } from '../composables/useTransientMessage'
import { useI18n } from '../i18n'
import { bilibiliUserHeaders, neteaseUserHeaders, qqUserHeaders } from '../utils/userAccounts'

const { t, bi, isEn, locale } = useI18n()
const route = useRoute()
const router = useRouter()

const playlistId = computed(() => String(route.params.id || '').trim())
const playlistSource = computed<FavoritePlaylistSource>(() => {
  const raw = String(route.query.source || '').trim().toLowerCase()
  if (raw === 'qqmusic' || raw === 'bilibili') return raw
  return 'netease'
})
const playlistKind = computed<FavoritePlaylistKind>(() => {
  if (playlistSource.value !== 'bilibili') return 'playlist'
  const raw = String(route.query.kind || '').trim().toLowerCase()
  if (raw === 'season' || raw === 'pages') return raw
  return 'fav'
})
const playlistMid = computed(() => String(route.query.mid || '').trim())
const playlistUrlParam = computed(() => String(route.query.url || '').trim())

const loading = ref(true)
const bulkBusy = ref(false)
const error = ref('')
const status = ref('')
const playlist = ref<any>(null)
const tracks = ref<any[]>([])
const searchQuery = ref('')
const { message: actionError, showMessage: showActionError } = useTransientMessage()
const actionFeedback = useActionFeedback()

function trackActionKey(track: any, playNow: boolean): string {
  const id = String(track?.id || track?.song_mid || track?.songmid || track?.track_id || track?.name || '').trim()
  return `${id}:${playNow ? 'play' : 'queue'}`
}

const isFavPlaylist = ref(false)
const favSongKeys = ref<Set<string>>(new Set())

const sourceBadgeLabel = computed(() => {
  if (playlistSource.value === 'qqmusic') return bi('QQ音乐歌单', 'QQ Music Playlist')
  if (playlistSource.value === 'bilibili') {
    if (playlistKind.value === 'season') return bi('B站合集', 'Bilibili Series')
    if (playlistKind.value === 'pages') return bi('B站分P', 'Bilibili Multi-P')
    return bi('B站收藏夹', 'Bilibili Folder')
  }
  return bi('网易云歌单', 'NetEase Playlist')
})

const sourceBadgeClass = computed(() => {
  if (playlistSource.value === 'qqmusic') {
    return 'bg-emerald-50 text-emerald-700 border-emerald-200'
  }
  if (playlistSource.value === 'bilibili') {
    return 'bg-pink-50 text-pink-700 border-pink-200'
  }
  return 'bg-red-50 text-red-700 border-red-200'
})

const filteredTracks = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  if (!q) return tracks.value
  return tracks.value.filter((track) => {
    const title = String(track?.name || track?.title || '').toLowerCase()
    const artist = getTrackArtist(track).toLowerCase()
    const album = getTrackAlbum(track).toLowerCase()
    return title.includes(q) || artist.includes(q) || album.includes(q)
  })
})

function getTrackArtist(track: any): string {
  if (track?.artist) return String(track.artist)
  return (track?.ar || track?.artists || track?.singer || [])
    .map((a: any) => String(a?.name || '').trim())
    .filter(Boolean)
    .join(', ')
}

function getTrackAlbum(track: any): string {
  if (typeof track?.album === 'string' && track.album) return track.album
  return String(track?.al?.name || track?.album?.name || '')
}

function getTrackDuration(track: any): number {
  const raw = Number(track?.dt ?? track?.duration_ms ?? 0)
  return Number.isFinite(raw) && raw > 0 ? raw : 0
}

function buildTrackFavInput(track: any) {
  if (playlistSource.value === 'qqmusic') {
    const songMid = String(track?.song_mid || track?.songmid || track?.mid || '').trim()
    return buildTrackFavoritePayload({
      source: 'qqmusic',
      track_id: songMid ? `qqmusic:${songMid}` : undefined,
      song_mid: songMid,
      title: String(track?.name || track?.title || ''),
      artist: getTrackArtist(track),
      album: getTrackAlbum(track),
      artwork_url: String(track?.artwork_url || track?.al?.picUrl || ''),
      duration_ms: getTrackDuration(track) || undefined,
    })
  }
  if (playlistSource.value === 'bilibili') {
    const videoId = String(track?.video_id || '').trim()
    const trackId = String(track?.track_id || (videoId ? `bilibili:${videoId}` : '')).trim()
    return buildTrackFavoritePayload({
      source: 'bilibili',
      track_id: trackId || undefined,
      video_id: videoId || undefined,
      title: String(track?.name || track?.title || ''),
      artist: getTrackArtist(track),
      album: getTrackAlbum(track) || String(playlist.value?.name || ''),
      artwork_url: String(track?.artwork_url || ''),
      webpage_url: videoId ? `https://www.bilibili.com/video/${videoId}` : undefined,
      duration_ms: getTrackDuration(track) || undefined,
    })
  }
  return track
}

function refreshFavSongs() {
  favSongKeys.value = new Set(getFavoriteSongs().map((s) => getFavoriteSongKey(s)).filter(Boolean))
}

function isFavSong(track: any): boolean {
  const key = getFavoriteSongKey(buildTrackFavInput(track))
  return Boolean(key) && favSongKeys.value.has(key)
}

function toggleSong(track: any) {
  const liked = toggleFavoriteSong(buildTrackFavInput(track))
  refreshFavSongs()
  const title = String(track?.name || track?.title || '').trim()
  emitActionFeedback({
    action: liked ? 'bookmark' : 'unbookmark',
    title,
    message: liked
      ? bi(`已收藏「${title}」`, `Bookmarked "${title}"`)
      : bi(`已取消收藏「${title}」`, `Removed "${title}" from bookmarks`),
    toastType: liked ? 'success' : 'info',
  })
}

function buildPlaylistBookmarkPayload() {
  if (!playlist.value) return null
  return {
    id: playlist.value.id || playlistId.value,
    source: playlistSource.value,
    kind: playlistKind.value,
    mid: playlist.value.mid ?? (playlistMid.value || undefined),
    url: playlist.value.url || playlistUrlParam.value || undefined,
    name: playlist.value.name,
    coverImgUrl: playlist.value.coverImgUrl,
    playCount: playlist.value.playCount,
    trackCount: playlist.value.trackCount ?? tracks.value.length,
    creator: playlist.value.creator,
  }
}

function refreshFavPlaylist() {
  const payload = buildPlaylistBookmarkPayload()
  if (payload) {
    isFavPlaylist.value = isFavoritePlaylist(payload)
  } else {
    isFavPlaylist.value = isFavoritePlaylist({
      id: playlistId.value,
      source: playlistSource.value,
      kind: playlistKind.value,
    })
  }
}

function togglePlaylist() {
  const payload = buildPlaylistBookmarkPayload()
  if (!payload) return
  const liked = toggleFavoritePlaylist(payload)
  refreshFavPlaylist()
  const name = String(payload.name || '').trim()
  emitActionFeedback({
    action: liked ? 'bookmark' : 'unbookmark',
    title: name,
    message: liked
      ? bi(`已本地收藏「${name}」`, `Bookmarked "${name}"`)
      : bi(`已取消收藏「${name}」`, `Removed "${name}" from bookmarks`),
    toastType: liked ? 'success' : 'info',
  })
}

async function loadPlaylistDetail() {
  loading.value = true
  error.value = ''
  status.value = ''
  searchQuery.value = ''
  playlist.value = null
  tracks.value = []

  try {
    if (playlistSource.value === 'qqmusic') {
      const res = await apiGet<any>(`/qqmusic/playlist/${encodeURIComponent(playlistId.value)}/detail`, qqUserHeaders())
      if (res?.playlist) {
        playlist.value = res.playlist
        tracks.value = Array.isArray(res.playlist.tracks) ? res.playlist.tracks : []
      } else {
        error.value = bi('未找到 QQ 音乐歌单信息', 'QQ Music playlist not found')
      }
    } else if (playlistSource.value === 'bilibili') {
      const params = new URLSearchParams()
      params.set('limit', '200')
      if (playlistUrlParam.value) {
        params.set('url', playlistUrlParam.value)
      }
      if (playlistKind.value === 'fav' || playlistKind.value === 'season') {
        params.set('kind', playlistKind.value)
        if (/^\d+$/.test(playlistId.value)) {
          params.set('collection_id', playlistId.value)
        }
        if (playlistMid.value && /^\d+$/.test(playlistMid.value)) {
          params.set('mid', playlistMid.value)
        }
      } else if (!playlistUrlParam.value && playlistId.value) {
        params.set('url', `https://www.bilibili.com/video/${playlistId.value}`)
      }
      const res = await apiGet<any>(`/bilibili/collections/resolve?${params.toString()}`, bilibiliUserHeaders())
      const items = Array.isArray(res?.items) ? res.items : []
      const firstVideoId = String(items[0]?.video_id || playlistId.value || '').trim()
      const normalizedId = res?.kind === 'pages' ? firstVideoId : (res?.id || playlistId.value)
      playlist.value = {
        id: normalizedId,
        source: 'bilibili',
        kind: res?.kind || playlistKind.value,
        mid: res?.mid ?? (playlistMid.value || undefined),
        url: res?.url || playlistUrlParam.value || '',
        name: res?.title || bi('B站收藏夹 / 合集', 'Bilibili Collection'),
        coverImgUrl: res?.cover || items[0]?.artwork_url || '',
        description: res?.description || '',
        playCount: 0,
        trackCount: Number(res?.total || items.length),
        truncated: Boolean(res?.truncated),
        creator: res?.creator ? { nickname: res.creator } : undefined,
      }
      tracks.value = items.map((item: any, idx: number) => ({
        id: item.track_id || `${item.video_id}:${idx}`,
        source: 'bilibili',
        video_id: item.video_id,
        track_id: item.track_id || `bilibili:${item.video_id}`,
        name: item.title || item.video_id,
        artist: item.artist || res?.creator || '',
        album: res?.title || '',
        artwork_url: item.artwork_url || '',
        dt: item.duration_ms || 0,
      }))
    } else {
      const res = await apiGet<any>(`/netease/playlist/${encodeURIComponent(playlistId.value)}/detail`, neteaseUserHeaders())
      if (res?.playlist) {
        playlist.value = res.playlist
        tracks.value = res.playlist.tracks || []
      } else {
        error.value = bi('未找到歌单信息', 'Playlist not found')
      }
    }
    refreshFavSongs()
    refreshFavPlaylist()
  } catch (e: any) {
    error.value = String(e?.message ?? e)
  } finally {
    loading.value = false
  }
}

async function enqueueAll(playFirst: boolean) {
  if (!tracks.value.length || bulkBusy.value) return

  error.value = ''
  status.value = ''

  const playlistName = playlist.value?.name || bi('未知列表', 'Untitled List')
  const countLabel = playlist.value?.trackCount || tracks.value.length
  const confirmed = confirm(
    playFirst
      ? bi(
          `确定要将《${playlistName}》的全部 ${countLabel} 条内容添加到播放队列并开始播放吗？\n\n第一首会立即开始播放，其余将依次加入队列。`,
          `Add all ${countLabel} items from "${playlistName}" to the queue and start playing?\n\nThe first item will play immediately and the rest will be queued in order.`,
        )
      : bi(
          `确定要将《${playlistName}》的全部 ${countLabel} 条内容添加到播放队列吗？`,
          `Add all ${countLabel} items from "${playlistName}" to the play queue?`,
        ),
  )

  if (!confirmed) return

  const actionKey = playFirst ? 'bulk:play' : 'bulk:queue'
  bulkBusy.value = true
  try {
    await actionFeedback.run(actionKey, async () => {
      if (playlistSource.value === 'qqmusic') {
        const res = await apiPost<any>(
          '/queue/qqmusic/playlist',
          {
            playlist_id: String(playlist.value?.id || playlistId.value),
            play_first: playFirst,
          },
          qqUserHeaders(),
        )
        const added = Number(res?.added ?? tracks.value.length)
        const failPart = res?.failed
          ? bi(`，${res.failed} 首跳过`, `, ${res.failed} skipped`)
          : ''
        const errPart = res?.playback_error ? `（${res.playback_error}）` : ''
        emitActionFeedback({
          action: playFirst ? 'play' : 'queue',
          count: added,
          message: bi(
            `已加入 ${added} 首 QQ 音乐曲目${failPart}${errPart}`,
            `Added ${added} QQ Music track(s)${failPart}${errPart}`,
          ),
        })
        return
      }

      if (playlistSource.value === 'bilibili') {
        if (playlist.value?.kind === 'pages') {
          const videoId = String(tracks.value[0]?.video_id || playlist.value?.id || '').trim()
          const res = await apiPost<any>('/queue/bilibili', {
            video_id: videoId,
            include_all_pages: true,
            title: playlist.value?.name || videoId,
            artist: playlist.value?.creator?.nickname || '',
            album: '',
            play_now: playFirst,
            cover_url: playlist.value?.coverImgUrl || '',
          })
          const count = Number(res?.count ?? tracks.value.length)
          emitActionFeedback({
            action: playFirst ? 'play' : 'queue',
            count,
            message: bi(`已加入 ${count} 个分P`, `Queued ${count} parts`),
          })
        } else {
          const body: Record<string, any> = {
            limit: 200,
            play_now: playFirst,
          }
          if (playlist.value?.url) {
            body.url = playlist.value.url
          } else {
            body.kind = playlist.value?.kind || playlistKind.value
            if (/^\d+$/.test(String(playlist.value?.id || ''))) {
              body.collection_id = Number(playlist.value.id)
            }
            if (playlist.value?.mid && /^\d+$/.test(String(playlist.value.mid))) {
              body.mid = Number(playlist.value.mid)
            }
          }
          const res = await apiPost<any>('/queue/bilibili/collection', body, bilibiliUserHeaders())
          const count = Number(res?.count ?? tracks.value.length)
          const skipPart = res?.skipped ? bi(`，${res.skipped} 条超时长跳过`, `, ${res.skipped} skipped over duration limit`) : ''
          emitActionFeedback({
            action: playFirst ? 'play' : 'queue',
            count,
            message: bi(
              `已加入 ${count} 个 B 站视频${skipPart}`,
              `Queued ${count} Bilibili video(s)${skipPart}`,
            ),
          })
        }
        return
      }

      const result = await enqueueNeteaseTracks(tracks.value, {
        playFirst,
        onProgress(current, total, title) {
          status.value = bi(`正在添加 ${current}/${total}：${title}`, `Adding ${current}/${total}: ${title}`)
        },
      })

      status.value = ''
      if (result.failed.length > 0) {
        error.value = bi(
          `有 ${result.failed.length} 首歌曲添加失败：${summarizeBulkEnqueueFailures(result.failed)}`,
          `Failed to add ${result.failed.length} track(s): ${summarizeBulkEnqueueFailures(result.failed)}`,
        )
      }

      emitActionFeedback({
        action: playFirst ? 'play' : 'queue',
        count: result.addedCount,
        message: result.failed.length > 0
          ? bi(
              `已添加 ${result.addedCount} 首歌曲到播放队列，${result.failed.length} 首失败`,
              `Added ${result.addedCount} track(s) to queue, ${result.failed.length} failed`,
            )
          : bi(
              `已添加 ${result.addedCount} 首歌曲到播放队列`,
              `Added ${result.addedCount} track(s) to queue`,
            ),
      })
    })
  } catch (e: any) {
    status.value = ''
    const msg = String(e?.message ?? e)
    showActionError(bi(`批量入队失败: ${msg}`, `Bulk enqueue failed: ${msg}`))
  } finally {
    bulkBusy.value = false
  }
}

async function enqueue(track: any, playNow: boolean = false) {
  const key = trackActionKey(track, playNow)
  const title = String(track?.name || track?.title || '').trim()
  await actionFeedback.run(
    key,
    async () => {
      if (playlistSource.value === 'qqmusic') {
        const songMid = String(track?.song_mid || track?.songmid || track?.mid || '').trim()
        if (!songMid) throw new Error(bi('未找到 QQ 音乐歌曲 MID', 'QQ Music song MID not found'))
        await apiPost('/queue/qqmusic', {
          song_mid: songMid,
          title: title || songMid,
          artist: getTrackArtist(track),
          album_mid: String(track?.album_mid || track?.albummid || ''),
          play_now: playNow,
          ...qqmusicQualityPayload(),
          duration_ms: getTrackDuration(track) || undefined,
        })
      } else if (playlistSource.value === 'bilibili') {
        const rawTrackId = String(track?.track_id || '').trim()
        const videoRef = rawTrackId.toLowerCase().startsWith('bilibili:')
          ? rawTrackId.slice('bilibili:'.length)
          : String(track?.video_id || '').trim()
        if (!videoRef) throw new Error(bi('未找到 B 站视频 ID', 'Bilibili video ID not found'))
        await apiPost('/queue/bilibili', {
          video_id: videoRef,
          include_all_pages: false,
          title: title || videoRef,
          artist: getTrackArtist(track),
          album: getTrackAlbum(track),
          play_now: playNow,
          cover_url: String(track?.artwork_url || ''),
          duration_ms: getTrackDuration(track) || undefined,
        })
      } else {
        await apiPost('/queue/netease', buildNeteaseQueuePayload(track, playNow))
      }

      emitActionFeedback({
        action: playNow ? 'play' : 'queue',
        title,
        count: 1,
        message: playNow
          ? bi(`正在播放「${title}」`, `Now playing "${title}"`)
          : bi(`已加入队列「${title}」`, `Added "${title}" to queue`),
      })
    },
    {
      onError(e: any) {
        console.error('Failed to enqueue:', e)
        const msg = String(e?.message ?? e)
        showActionError(playNow ? bi(`点歌失败: ${msg}`, `Failed to play track: ${msg}`) : bi(`添加到队列失败: ${msg}`, `Failed to add to queue: ${msg}`))
      },
    },
  )
}

function formatDuration(dt: number): string {
  if (!dt || !Number.isFinite(dt)) return '--:--'
  const totalSec = Math.floor(dt / 1000)
  const minutes = Math.floor(totalSec / 60)
  const seconds = totalSec % 60
  return `${minutes}:${seconds.toString().padStart(2, '0')}`
}

function formatDate(timestamp: number): string {
  if (!timestamp) return ''
  return new Date(timestamp).toLocaleDateString(locale.value)
}

function formatCount(count: number): string {
  if (isEn.value) {
    if (count >= 1_000_000_000) return `${(count / 1_000_000_000).toFixed(1)}B`
    if (count >= 1_000_000) return `${(count / 1_000_000).toFixed(1)}M`
    if (count >= 1_000) return `${(count / 1_000).toFixed(1)}K`
    return String(count)
  }
  if (count > 100000000) return `${(count / 100000000).toFixed(1)}亿`
  if (count > 10000) return `${(count / 10000).toFixed(1)}万`
  return String(count)
}

watch(
  () => [route.params.id, route.query.source, route.query.kind, route.query.mid, route.query.url],
  () => {
    void loadPlaylistDetail()
  },
)

onMounted(() => {
  void loadPlaylistDetail()
})
</script>

<template>
  <div class="h-full flex flex-col bg-gray-50 overflow-hidden relative">
    <!-- Hero Background (Blurred) -->
    <div
      v-if="playlist && playlistCoverUrl(playlist.coverImgUrl, '400y400')"
      class="absolute top-0 left-0 right-0 h-[400px] z-0 overflow-hidden pointer-events-none"
    >
      <div
        class="absolute inset-0 bg-cover bg-center blur-3xl opacity-30 scale-110"
        :style="{ backgroundImage: `url(${playlistCoverUrl(playlist.coverImgUrl, '400y400')})` }"
      ></div>
      <div
        class="absolute inset-0"
        style="background: linear-gradient(to bottom, transparent 0%, color-mix(in srgb, var(--t-page, #f6f7fb) 82%, transparent) 58%, var(--t-page, #f6f7fb) 100%);"
      ></div>
    </div>

    <!-- Header / Nav (Transparent) -->
    <div class="relative z-10 px-6 py-4 flex items-center gap-3">
      <button
        @click="router.back()"
        class="p-2 bg-white/60 hover:bg-white/90 backdrop-blur-md rounded-full transition-all text-gray-700 shadow-sm"
        :title="bi('返回', 'Back')"
      >
        <ArrowLeft :size="20" />
      </button>

      <div class="ml-auto flex items-center gap-2">
        <a
          v-if="playlist?.url"
          :href="playlist.url"
          target="_blank"
          rel="noreferrer noopener"
          class="p-2 rounded-full bg-white/60 text-gray-600 hover:bg-white hover:text-blue-600 backdrop-blur-md shadow-sm transition-colors"
          :title="bi('打开原页面', 'Open original page')"
        >
          <ExternalLink :size="18" />
        </a>

        <button
          v-if="playlist"
          class="p-2 rounded-full backdrop-blur-md shadow-sm transition-colors"
          :class="isFavPlaylist ? 'bg-pink-50 text-pink-600 hover:bg-pink-100' : 'bg-white/60 text-gray-600 hover:bg-pink-50 hover:text-pink-600'"
          :title="isFavPlaylist ? bi('取消本地收藏', 'Remove bookmark') : bi('本地收藏', 'Bookmark locally')"
          @click="togglePlaylist"
        >
          <Heart :size="20" :fill="isFavPlaylist ? 'currentColor' : 'none'" />
        </button>
      </div>
    </div>

    <div class="relative z-10 flex-1 overflow-y-auto scrollbar-thin px-4 md:px-6 pb-24">
      <div v-if="loading" class="h-64 flex items-center justify-center">
        <LoadingSpinner :text="bi('加载列表中...', 'Loading list...')" />
      </div>

      <div v-else-if="error && !playlist" class="h-64 flex items-center justify-center">
        <div class="bg-red-50 border border-red-200 rounded-xl p-6 text-center max-w-md mx-auto">
          <div class="text-red-800 font-medium mb-2">{{ bi('加载失败', 'Failed to load') }}</div>
          <div class="text-red-600 text-sm mb-4">{{ error }}</div>
          <button @click="loadPlaylistDetail" class="btn-secondary">{{ t('common.retry') }}</button>
        </div>
      </div>

      <div v-else-if="playlist" class="max-w-6xl mx-auto">
        <!-- Playlist Info Header -->
        <div class="flex flex-col md:flex-row gap-6 md:gap-8 items-center md:items-end mb-8 md:mb-10 pt-2">
          <!-- Cover -->
          <div class="w-40 h-40 md:w-52 md:h-52 flex-shrink-0 shadow-2xl rounded-2xl overflow-hidden relative group ring-1 ring-black/5 bg-gray-100">
            <img
              v-if="playlistCoverUrl(playlist.coverImgUrl, '400y400')"
              referrerpolicy="no-referrer"
              :src="playlistCoverUrl(playlist.coverImgUrl, '400y400')"
              :alt="playlist.name"
              class="w-full h-full object-cover"
            />
            <div v-else class="theme-accent-gradient w-full h-full flex items-center justify-center">
              <Music :size="40" class="opacity-80" />
            </div>
            <div class="absolute inset-0 bg-black/0 group-hover:bg-black/10 transition-colors duration-300"></div>
            <div
              v-if="playlist.playCount > 0"
              class="absolute top-3 right-3 bg-black/60 backdrop-blur-md text-white text-xs px-2.5 py-1 rounded-full flex items-center gap-1 font-medium shadow-sm"
            >
              <Play :size="10" fill="currentColor" />
              {{ formatCount(playlist.playCount) }}
            </div>
          </div>

          <!-- Info -->
          <div class="flex-1 flex flex-col items-center md:items-start text-center md:text-left min-w-0">
            <span
              class="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold border mb-2.5"
              :class="sourceBadgeClass"
            >
              {{ sourceBadgeLabel }}
            </span>

            <h2 class="text-2xl md:text-4xl font-black text-gray-900 mb-3 leading-tight tracking-tight">
              {{ playlist.name }}
            </h2>

            <div class="flex flex-wrap items-center justify-center md:justify-start gap-2 mb-4 text-gray-600 text-sm">
              <img
                v-if="artworkUrl(playlist.creator?.avatarUrl)"
                referrerpolicy="no-referrer"
                :src="playlistCoverUrl(playlist.creator.avatarUrl, '50y50')"
                class="w-6 h-6 rounded-full shadow-sm"
              />
              <span v-if="playlist.creator?.nickname" class="font-semibold text-gray-800">{{ playlist.creator.nickname }}</span>
              <span v-if="playlist.creator?.nickname && playlist.createTime" class="text-gray-300">•</span>
              <span v-if="playlist.createTime" class="text-gray-500">{{ bi(`${formatDate(playlist.createTime)} 创建`, `Created ${formatDate(playlist.createTime)}`) }}</span>
              <span v-if="playlist.creator?.nickname || playlist.createTime" class="text-gray-300">•</span>
              <span class="text-gray-500">
                {{ bi(`${tracks.length} 条内容`, tracks.length === 1 ? '1 item' : `${tracks.length} items`) }}
                <template v-if="playlist.truncated && playlist.trackCount > tracks.length">
                  {{ bi(`（共 ${playlist.trackCount} 条，最多展示 200 条）`, ` (${playlist.trackCount} total, showing up to 200)`) }}
                </template>
              </span>
            </div>

            <p v-if="playlist.description" class="text-sm text-gray-500 mb-5 line-clamp-2 max-w-2xl leading-relaxed">
              {{ playlist.description }}
            </p>

            <div class="flex flex-wrap items-center justify-center md:justify-start gap-3">
              <QueueActionButton
                kind="play"
                filled
                unstyled
                :size="18"
                :state="actionFeedback.stateOf('bulk:play')"
                :disabled="bulkBusy || !tracks.length"
                :title="bi('播放全部', 'Play All')"
                :done-title="bi('已开始播放', 'Playback started')"
                class="btn-primary px-6 py-2.5 text-sm shadow-lg shadow-blue-500/25 hover:shadow-blue-500/35 transition-all"
                @click="enqueueAll(true)"
              >
                {{ bi('播放全部', 'Play All') }}
                <template #done-label>{{ bi('已开始播放', 'Started') }}</template>
              </QueueActionButton>
              <QueueActionButton
                kind="queue-all"
                unstyled
                :size="18"
                :state="actionFeedback.stateOf('bulk:queue')"
                :disabled="bulkBusy || !tracks.length"
                :title="bi('全部加入队列', 'Queue All')"
                :done-title="bi('已全部加入队列', 'All added to queue')"
                class="btn-secondary px-4 py-2.5 text-sm shadow-sm"
                @click="enqueueAll(false)"
              >
                {{ bi('全部加入队列', 'Queue All') }}
                <template #done-label>{{ bi('已全部加入', 'Queued All') }}</template>
              </QueueActionButton>
              <button
                @click="togglePlaylist"
                class="btn-secondary px-4 py-2.5 text-sm shadow-sm"
                :class="isFavPlaylist ? 'bg-pink-50 text-pink-700 border-pink-200' : ''"
              >
                <Heart :size="18" :fill="isFavPlaylist ? 'currentColor' : 'none'" />
                {{ isFavPlaylist ? bi('已本地收藏', 'Bookmarked') : bi('本地收藏', 'Bookmark') }}
              </button>
            </div>
          </div>
        </div>

        <!-- Inline Filter for large lists -->
        <div v-if="tracks.length > 15" class="relative mb-4 max-w-md">
          <Search :size="16" class="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input
            v-model="searchQuery"
            type="text"
            :placeholder="bi('在当前列表中筛选标题、歌手或 UP 主...', 'Filter items by title or artist...')"
            class="w-full pl-9 pr-4 py-2 bg-white border border-gray-200 focus:border-blue-500 focus:ring-2 focus:ring-blue-100 rounded-xl text-sm outline-none transition-all"
          />
        </div>

        <!-- Track List -->
        <div class="music-list-card bg-white/80 backdrop-blur-xl rounded-2xl border border-gray-200/80 shadow-sm overflow-hidden">
          <div v-if="error" class="m-4 mb-0 rounded-xl bg-red-50 border border-red-200 px-4 py-2.5 text-sm text-red-700">
            {{ error }}
          </div>
          <div v-if="status" class="status-success m-4 mb-0 shadow-sm">
            {{ status }}
          </div>

          <table class="w-full text-left border-collapse">
            <thead class="text-gray-400 text-xs uppercase font-semibold border-b border-gray-100 hidden md:table-header-group">
              <tr>
                <th class="px-3 md:px-5 py-3.5 w-14 text-center font-medium">#</th>
                <th class="px-3 md:px-5 py-3.5 font-medium">{{ bi('标题', 'Title') }}</th>
                <th class="px-3 md:px-5 py-3.5 hidden md:table-cell font-medium">{{ playlistSource === 'bilibili' ? bi('UP 主', 'Uploader') : bi('歌手', 'Artist') }}</th>
                <th v-if="playlistSource !== 'bilibili'" class="px-3 md:px-5 py-3.5 hidden lg:table-cell font-medium">{{ bi('专辑', 'Album') }}</th>
                <th class="px-3 md:px-5 py-3.5 w-24 text-right font-medium">{{ bi('时长', 'Duration') }}</th>
                <th class="px-3 md:px-5 py-3.5 w-32"></th>
              </tr>
            </thead>
            <tbody class="divide-y divide-gray-100">
              <tr
                v-for="(track, index) in filteredTracks"
                :key="track.id || track.song_mid || track.track_id || index"
                class="group hover:bg-blue-50/40 transition-colors duration-200"
              >
                <td class="px-3 md:px-5 py-3 text-center text-gray-400 text-xs font-mono tabular-nums group-hover:text-blue-600 font-medium w-10 md:w-14">
                  {{ index + 1 }}
                </td>
                <td class="px-3 md:px-5 py-3">
                  <div class="flex items-center gap-3 min-w-0">
                    <div
                      v-if="playlistSource === 'bilibili' && artworkUrl(track.artwork_url)"
                      class="w-12 h-8 rounded-md overflow-hidden shrink-0 bg-gray-100 relative cursor-pointer"
                      @click="enqueue(track, true)"
                    >
                      <img
                        referrerpolicy="no-referrer"
                        :src="artworkUrl(track.artwork_url)"
                        :alt="track.name"
                        class="w-full h-full object-cover"
                      />
                    </div>
                    <div class="min-w-0">
                      <div class="font-semibold text-gray-900 line-clamp-1 text-sm">{{ track.name }}</div>
                      <div class="text-xs text-gray-500 md:hidden line-clamp-1 mt-0.5">
                        {{ getTrackArtist(track) }}
                      </div>
                    </div>
                  </div>
                </td>
                <td class="px-3 md:px-5 py-3 text-sm text-gray-600 hidden md:table-cell max-w-[200px]">
                  <div class="truncate">{{ getTrackArtist(track) || '—' }}</div>
                </td>
                <td v-if="playlistSource !== 'bilibili'" class="px-3 md:px-5 py-3 text-sm text-gray-500 hidden lg:table-cell max-w-[200px]">
                  <div class="truncate">{{ getTrackAlbum(track) || '—' }}</div>
                </td>
                <td class="px-3 md:px-5 py-3 text-right text-xs text-gray-400 font-mono tabular-nums whitespace-nowrap">
                  {{ formatDuration(getTrackDuration(track)) }}
                </td>
                <td class="px-3 md:px-5 py-3 text-right">
                  <div class="flex items-center justify-end gap-1">
                    <a
                      v-if="playlistSource === 'bilibili' && track.video_id"
                      :href="`https://www.bilibili.com/video/${track.video_id}`"
                      target="_blank"
                      rel="noreferrer noopener"
                      class="music-list-action"
                      :title="bi('打开原视频', 'Open original video')"
                    >
                      <ExternalLink :size="15" />
                    </a>
                    <QueueActionButton
                      kind="play"
                      :state="actionFeedback.stateOf(trackActionKey(track, true))"
                      :title="bi('立即播放', 'Play now')"
                      :done-title="bi('已开始播放', 'Playing now')"
                      @click="enqueue(track, true)"
                    />
                    <QueueActionButton
                      kind="queue"
                      :state="actionFeedback.stateOf(trackActionKey(track, false))"
                      :title="bi('添加到队列', 'Add to queue')"
                      :done-title="bi('已加入队列', 'Added to queue')"
                      @click="enqueue(track, false)"
                    />
                    <button
                      @click="toggleSong(track)"
                      class="music-list-action"
                      :class="isFavSong(track) ? 'music-list-action--liked' : ''"
                      :title="isFavSong(track) ? bi('取消本地收藏', 'Remove bookmark') : bi('本地收藏', 'Bookmark locally')"
                    >
                      <Heart :size="16" :fill="isFavSong(track) ? 'currentColor' : 'none'" />
                    </button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>

          <div v-if="!filteredTracks.length" class="p-16 text-center text-gray-400">
            <Music :size="48" class="mx-auto mb-4 opacity-20" />
            <p>{{ searchQuery ? bi('没有匹配的曲目', 'No matching tracks') : bi('暂无内容', 'No items yet') }}</p>
          </div>
        </div>
      </div>
    </div>
  </div>
  <FloatingErrorToast :message="actionError" />
</template>

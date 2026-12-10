<script setup lang="ts">
import { artworkUrl } from '../utils/artwork'
import { onMounted, ref } from 'vue'
import { apiGet, apiPost } from '../api'
import { neteaseQualityPayload } from '../utils/neteaseQuality'
import { qqmusicQualityPayload } from '../utils/qqmusicQuality'
import { 
  Clock, 
  Play, 
  Plus, 
  RefreshCw, 
  AlertCircle,
  Music,
  Heart,
  ExternalLink,
} from 'lucide-vue-next'
import FloatingErrorToast from '../components/FloatingErrorToast.vue'
import { useTransientMessage } from '../composables/useTransientMessage'
import {
  buildTrackFavoritePayload,
  getFavoriteSongKey,
  getFavoriteSongs,
  isFavoriteSong,
  toggleFavoriteSong,
} from '../utils/favorites'
import { useI18n } from '../i18n'

const { bi, isEn, locale } = useI18n()
const error = ref('')
const history = ref<any[]>([])
const loading = ref(false)
const { message: actionError, showMessage: showActionError } = useTransientMessage()
const favoriteSongKeys = ref<Set<string>>(new Set())

function refreshFavoriteSongIds() {
  favoriteSongKeys.value = new Set(getFavoriteSongs().map((song) => getFavoriteSongKey(song)).filter(Boolean))
}

async function load() {
  loading.value = true
  error.value = ''
  
  try {
    history.value = await apiGet<any[]>('/history')
  } catch (e: any) {
    error.value = String(e?.message ?? e)
  } finally {
    loading.value = false
    refreshFavoriteSongIds()
  }
}

function replayQuery(track: any, playNow: boolean): string {
  const quality = String(track.track_id).startsWith('netease:') ? neteaseQualityPayload()
    : String(track.track_id).startsWith('qqmusic:') ? qqmusicQualityPayload() : {}
  return new URLSearchParams({ play_now: String(playNow), ...quality }).toString()
}

async function playTrack(track: any) {
  try {
    await apiPost(`/history/${track.id}/replay?${replayQuery(track, true)}`, {})
  } catch (e: any) {
    const msg = String(e?.message ?? e)
    showActionError(bi(`点歌失败: ${msg}`, `Failed to play track: ${msg}`))
  }
}

async function addToQueue(track: any) {
  try {
    await apiPost(`/history/${track.id}/replay?${replayQuery(track, false)}`, {})
  } catch (e: any) {
    const msg = String(e?.message ?? e)
    showActionError(bi(`添加到队列失败: ${msg}`, `Failed to add to queue: ${msg}`))
  }
}

function formatDateTime(dateString: string): string {
  const date = new Date(dateString)
  return date.toLocaleString(locale.value, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit'
  })
}

function formatTime(dateString: string): string {
  if (!isEn.value) {
    return formatDateTime(dateString).split(' ')[1] || ''
  }
  const date = new Date(dateString)
  return date.toLocaleTimeString('en-US', {
    hour: '2-digit',
    minute: '2-digit'
  })
}

function getRelativeTime(dateString: string): string {
  const date = new Date(dateString)
  const now = new Date()
  const diffMs = now.getTime() - date.getTime()
  const diffHours = Math.floor(diffMs / (1000 * 60 * 60))
  const diffDays = Math.floor(diffHours / 24)
  
  if (diffHours < 1) return bi('刚刚', 'Just now')
  if (diffHours < 24) return bi(`${diffHours}小时前`, `${diffHours}h ago`)
  if (diffDays < 7) return bi(`${diffDays}天前`, `${diffDays}d ago`)
  return formatDateTime(dateString)
}

function isBilibiliTrack(track: any): boolean {
  return String(track?.track_id || '').startsWith('bilibili:')
}

function getTrackArtwork(track: any): string {
  const raw = String(track?.artwork || '').trim()
  return raw || ''
}

function getTrackWebpageUrl(track: any): string {
  const trackId = String(track?.track_id || '').trim()
  const match = trackId.match(/bilibili:(BV[0-9A-Za-z]+|av\d+)/i)
  if (!match) return ''
  const token = match[1]
  const videoId = token.toLowerCase().startsWith('bv') ? `BV${token.slice(2)}` : token.toLowerCase()
  return `https://www.bilibili.com/video/${videoId}`
}

function toFavoritePayload(track: any) {
  return buildTrackFavoritePayload({ ...track, duration: track?.duration })
}

function isLocalFav(track: any): boolean {
  const payload = toFavoritePayload(track)
  const key = getFavoriteSongKey(payload)
  if (!key) return false
  return favoriteSongKeys.value.has(key) || isFavoriteSong(payload)
}

function toggleLocalFav(track: any) {
  toggleFavoriteSong(toFavoritePayload(track))
  refreshFavoriteSongIds()
}

onMounted(() => {
  refreshFavoriteSongIds()
  load()
})
</script>

<template>
  <div class="h-full flex flex-col bg-gray-50">
    <!-- Header -->
    <div class="bg-white border-b border-gray-200 px-4 md:px-6 py-4 sticky top-0 z-20 transition-colors">
      <div class="max-w-6xl mx-auto flex items-center justify-between gap-3">
        <div class="flex items-center gap-3 min-w-0">
          <div class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-blue-200 bg-blue-50 text-blue-600">
            <Clock :size="18" />
          </div>
          <div class="flex items-center gap-3 min-w-0">
            <h1 class="text-lg sm:text-xl font-semibold text-gray-900 tracking-tight whitespace-nowrap">{{ bi('最近播放', 'Recently Played') }}</h1>
            <span class="hidden md:inline-block border-l border-gray-200 pl-3 text-xs text-gray-500 truncate">
              {{ bi('记录您最近收听的 200 首歌曲', 'Your 200 most recently played tracks') }}
            </span>
          </div>
        </div>
        <button
          @click="load"
          :disabled="loading"
          class="btn-secondary text-sm py-1.5 px-3 shrink-0"
        >
          <RefreshCw :size="16" :class="{ 'animate-spin': loading }" />
          <span class="hidden sm:inline">{{ bi('刷新', 'Refresh') }}</span>
        </button>
      </div>
    </div>

    <!-- Content -->
    <div class="flex-1 overflow-y-auto px-4 md:px-6 py-5 pb-8 scrollbar-thin">
      <!-- Loading state -->
      <div v-if="loading && !history.length" class="h-64 flex items-center justify-center">
        <div class="flex flex-col items-center gap-3">
          <div class="animate-spin rounded-full h-8 w-8 border-2 border-blue-600 border-t-transparent"></div>
          <div class="text-sm text-gray-500 font-medium">{{ bi('加载记录中...', 'Loading history...') }}</div>
        </div>
      </div>

      <!-- Error state -->
      <div v-else-if="error" class="bg-red-50 border border-red-200 rounded-xl p-4 text-center max-w-lg mx-auto my-8">
        <div class="flex items-center justify-center gap-2 text-red-800 font-medium mb-1">
          <AlertCircle :size="18" />
          {{ bi('加载失败', 'Failed to load') }}
        </div>
        <div class="text-red-600 text-sm">{{ error }}</div>
      </div>

      <!-- Empty state -->
      <div v-else-if="!history.length" class="empty-state">
        <div class="w-16 h-16 bg-blue-50 rounded-2xl flex items-center justify-center mb-5 text-blue-600 border border-blue-200">
          <Clock :size="30" />
        </div>
        <div class="text-gray-900 text-lg font-semibold mb-1.5">{{ bi('暂无播放记录', 'No playback history yet') }}</div>
        <div class="text-sm text-gray-500">{{ bi('开始播放音乐后，这里会显示您的播放历史', 'Tracks you play will appear here') }}</div>
      </div>

      <!-- History content -->
      <div v-else class="max-w-6xl mx-auto space-y-4 fade-in">
        <div class="music-list-card bg-white rounded-2xl border border-gray-200 shadow-sm overflow-hidden">
          <div class="music-list-head hidden lg:grid music-grid-history px-4 py-3 text-xs font-medium border-b border-gray-100 whitespace-nowrap">
            <span class="text-center">#</span>
            <span>{{ bi('标题', 'Title') }}</span>
            <span>{{ bi('歌手', 'Artist') }}</span>
            <span>{{ bi('专辑', 'Album') }}</span>
            <span class="text-right">{{ bi('播放时间', 'Played') }}</span>
            <span class="text-right">{{ bi('操作', 'Actions') }}</span>
          </div>

          <div class="divide-y divide-gray-100">
            <div
              v-for="(track, index) in history"
              :key="track.id"
              class="grid music-grid-history group px-4 py-2.5 music-list-row"
            >
              <div class="music-list-index hidden lg:block text-center text-xs text-gray-400 font-mono tabular-nums font-medium">
                {{ index + 1 }}
              </div>

              <div class="flex items-center gap-3 min-w-0">
                <!-- Thumbnail -->
                <div class="w-10 h-10 rounded-lg overflow-hidden flex-shrink-0 relative group/cover shadow-sm">
                  <img
                    v-if="getTrackArtwork(track)"
                    referrerpolicy="no-referrer"
                    :src="artworkUrl(getTrackArtwork(track))"
                    :alt="track.title"
                    class="w-full h-full object-cover"
                  />
                  <div v-else class="theme-accent-gradient w-full h-full flex items-center justify-center">
                    <Music :size="16" class="opacity-80" />
                  </div>
                  <div
                    class="absolute inset-0 bg-black/35 opacity-0 group-hover/cover:opacity-100 flex items-center justify-center transition-all cursor-pointer backdrop-blur-[1px]"
                    @click="playTrack(track)"
                  >
                    <Play :size="16" class="text-white drop-shadow-md" fill="currentColor" />
                  </div>
                </div>

                <div class="min-w-0 flex-1">
                  <div class="music-list-title font-semibold text-gray-900 truncate text-sm transition-colors" :title="track.title">
                    {{ track.title }}
                  </div>
                  <div class="text-xs text-gray-500 lg:hidden truncate mt-0.5">
                    {{ track.artist }}
                  </div>
                </div>
              </div>

              <div class="hidden lg:block text-[13px] text-gray-600 truncate" :title="track.artist">
                {{ track.artist }}
              </div>

              <div class="hidden lg:block text-[13px] text-gray-500 truncate" :title="track.album">
                {{ track.album || '—' }}
              </div>

              <div class="hidden lg:flex flex-col items-end whitespace-nowrap">
                <span class="text-xs font-medium text-gray-600">{{ getRelativeTime(track.played_at) }}</span>
                <span class="text-[10px] text-gray-400 font-mono mt-0.5">{{ formatTime(track.played_at) }}</span>
              </div>

              <div class="flex items-center justify-end gap-1">
                <a
                  v-if="isBilibiliTrack(track) && getTrackWebpageUrl(track)"
                  :href="getTrackWebpageUrl(track)"
                  target="_blank"
                  rel="noreferrer noopener"
                  class="music-list-action"
                  :title="bi('查看原视频', 'Open original video')"
                >
                  <ExternalLink :size="16" />
                </a>
                <button
                  type="button"
                  @click="addToQueue(track)"
                  class="music-list-action"
                  :title="bi('添加到队列', 'Add to queue')"
                >
                  <Plus :size="16" />
                </button>
                <button
                  type="button"
                  @click="playTrack(track)"
                  class="music-list-action"
                  :title="bi('立即播放', 'Play now')"
                >
                  <Play :size="16" />
                </button>
                <button
                  type="button"
                  @click="toggleLocalFav(track)"
                  :class="[
                    'music-list-action',
                    isLocalFav(track) ? 'music-list-action--liked' : ''
                  ]"
                  :title="isLocalFav(track) ? bi('取消本地收藏', 'Remove bookmark') : bi('本地收藏', 'Bookmark locally')"
                >
                  <Heart :size="16" :fill="isLocalFav(track) ? 'currentColor' : 'none'" />
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
  <FloatingErrorToast :message="actionError" />
</template>

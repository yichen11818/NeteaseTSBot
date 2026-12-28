<script setup lang="ts">
import { artworkUrl } from '../utils/artwork'
import { onMounted, ref } from 'vue'
import { apiGet, apiPost } from '../api'
import { neteaseQualityPayload } from '../utils/neteaseQuality'
import { qqmusicQualityPayload } from '../utils/qqmusicQuality'
import { 
  BarChart3,
  Clock, 
  Play, 
  RefreshCw, 
  AlertCircle,
  Music,
  Heart,
  ExternalLink,
} from 'lucide-vue-next'
import FloatingErrorToast from '../components/FloatingErrorToast.vue'
import HistoryStatsPanel, { type HistoryStatsTopTrack } from '../components/HistoryStatsPanel.vue'
import QueueActionButton from '../components/QueueActionButton.vue'
import { useTransientMessage } from '../composables/useTransientMessage'
import { emitActionFeedback, useActionFeedback } from '../composables/useActionFeedback'
import {
  buildTrackFavoritePayload,
  getFavoriteSongKey,
  getFavoriteSongs,
  isFavoriteSong,
  parseTrackRef,
  toggleFavoriteSong,
} from '../utils/favorites'
import { useI18n } from '../i18n'

const { bi, isEn, locale } = useI18n()
const activeTab = ref<'timeline' | 'insights'>('timeline')
const statsPanelRef = ref<InstanceType<typeof HistoryStatsPanel> | null>(null)
const actionFeedback = useActionFeedback()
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
  const key = `hist:${track.id}:play`
  await actionFeedback.run(
    key,
    async () => {
      await apiPost(`/history/${track.id}/replay?${replayQuery(track, true)}`, {})
    },
    {
      onSuccess: () => {
        emitActionFeedback({
          action: 'play',
          title: track.title,
          count: 1,
          message: bi(`正在重播「${track.title}」`, `Replaying "${track.title}"`),
        })
      },
      onError: (e: any) => {
        const msg = String(e?.message ?? e)
        showActionError(bi(`点歌失败: ${msg}`, `Failed to play track: ${msg}`))
      },
    },
  )
}

async function addToQueue(track: any) {
  const key = `hist:${track.id}:queue`
  await actionFeedback.run(
    key,
    async () => {
      await apiPost(`/history/${track.id}/replay?${replayQuery(track, false)}`, {})
    },
    {
      onSuccess: () => {
        emitActionFeedback({
          action: 'queue',
          title: track.title,
          count: 1,
          message: bi(`已加入播放队列「${track.title}」`, `Added "${track.title}" to queue`),
        })
      },
      onError: (e: any) => {
        const msg = String(e?.message ?? e)
        showActionError(bi(`添加到队列失败: ${msg}`, `Failed to add to queue: ${msg}`))
      },
    },
  )
}

function getTopTrackState(trackId: string, playNow: boolean) {
  return actionFeedback.stateOf(`top:${trackId}:${playNow ? 'play' : 'queue'}`)
}

async function replayTopTrack(track: HistoryStatsTopTrack, playNow: boolean) {
  const tid = String(track?.track_id || '').trim()
  if (!tid) return
  const key = `top:${tid}:${playNow ? 'play' : 'queue'}`
  await actionFeedback.run(
    key,
    async () => {
      const matchedHistory = history.value.find((row) => String(row?.track_id || '').trim() === tid)
      if (matchedHistory?.id) {
        await apiPost(`/history/${matchedHistory.id}/replay?${replayQuery(matchedHistory, playNow)}`, {})
      } else {
        const parsed = parseTrackRef(tid)
        const source = String(track.source || parsed.source || '').trim().toLowerCase()
        if (source === 'netease' && parsed.song_id) {
          await apiPost('/queue/netease', {
            song_id: parsed.song_id,
            title: track.title,
            artist: track.artist,
            cover_url: track.cover_url || '',
            play_now: playNow,
            ...neteaseQualityPayload(),
          })
        } else if (source === 'qqmusic' && parsed.song_mid) {
          await apiPost('/queue/qqmusic', {
            song_mid: parsed.song_mid,
            title: track.title,
            artist: track.artist,
            play_now: playNow,
            ...qqmusicQualityPayload(),
          })
        } else if (source === 'bilibili' && parsed.video_id) {
          await apiPost('/queue/bilibili', {
            video_id: parsed.video_id,
            title: track.title,
            artist: track.artist,
            cover_url: track.cover_url || '',
            play_now: playNow,
          })
        } else if (source === 'kugou' && parsed.song_id) {
          await apiPost('/queue/kugou', {
            song_id: parsed.song_id,
            title: track.title,
            artist: track.artist,
            cover_url: track.cover_url || '',
            play_now: playNow,
          })
        } else if (source === 'jellyfin' && parsed.item_id) {
          await apiPost('/queue/jellyfin', {
            item_id: parsed.item_id,
            title: track.title,
            artist: track.artist,
            cover_url: track.cover_url || '',
            play_now: playNow,
          })
        } else if (source === 'local') {
          const pathSuffix = tid.slice('local:'.length).trim()
          if (!pathSuffix) {
            throw new Error(bi('该本地曲目缺少路径信息，请从最近播放列表重播', 'Missing local file path'))
          }
          await apiPost('/queue/local', { path: pathSuffix, play_now: playNow })
        } else {
          throw new Error(bi('该曲目不在最近播放记录中，暂不支持直接重播', 'Track is no longer in recent history and cannot be replayed directly'))
        }
      }
    },
    {
      onSuccess: () => {
        emitActionFeedback({
          action: playNow ? 'play' : 'queue',
          title: track.title,
          count: 1,
          message: playNow
            ? bi(`正在重播「${track.title}」`, `Replaying "${track.title}"`)
            : bi(`已加入播放队列「${track.title}」`, `Added "${track.title}" to queue`),
        })
      },
      onError: (e: any) => {
        const msg = String(e?.message ?? e)
        showActionError(
          playNow
            ? bi(`点歌失败: ${msg}`, `Failed to play track: ${msg}`)
            : bi(`添加到队列失败: ${msg}`, `Failed to add to queue: ${msg}`),
        )
      },
    },
  )
}

function refreshCurrentTab() {
  if (activeTab.value === 'insights') {
    void statsPanelRef.value?.reload()
  } else {
    void load()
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
  const added = toggleFavoriteSong(toFavoritePayload(track))
  refreshFavoriteSongIds()
  emitActionFeedback({
    action: added ? 'bookmark' : 'unbookmark',
    message: added
      ? bi(`已加入本地收藏「${track.title}」`, `Bookmarked "${track.title}"`)
      : bi(`已取消本地收藏「${track.title}」`, `Removed "${track.title}" from bookmarks`),
  })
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
      <div class="max-w-6xl mx-auto flex flex-wrap items-center justify-between gap-3">
        <div class="flex items-center gap-3 min-w-0">
          <div class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-blue-200 bg-blue-50 text-blue-600">
            <Clock v-if="activeTab === 'timeline'" :size="18" />
            <BarChart3 v-else :size="18" />
          </div>
          <div class="flex items-center gap-3 min-w-0">
            <h1 class="text-lg sm:text-xl font-semibold text-gray-900 tracking-tight whitespace-nowrap">{{ bi('最近播放', 'Recently Played') }}</h1>
            <span class="hidden lg:inline-block border-l border-gray-200 pl-3 text-xs text-gray-500 truncate">
              {{
                activeTab === 'timeline'
                  ? bi('记录您最近收听的 200 首歌曲', 'Your 200 most recently played tracks')
                  : bi('查看热门曲目、点歌排行与活跃时段', 'Top tracks, requester leaderboard & peak hours')
              }}
            </span>
          </div>
        </div>

        <div class="flex items-center gap-2 shrink-0 ml-auto">
          <div
            class="theme-filter-group inline-flex items-center rounded-xl p-1 gap-0.5"
            role="tablist"
            :aria-label="bi('历史视图切换', 'History view tabs')"
          >
            <button
              type="button"
              role="tab"
              :aria-selected="activeTab === 'timeline'"
              :class="[
                'inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-all whitespace-nowrap',
                activeTab === 'timeline' ? 'theme-filter-tab-active' : 'theme-filter-tab',
              ]"
              @click="activeTab = 'timeline'"
            >
              <Clock :size="14" />
              <span>{{ bi('播放记录', 'Timeline') }}</span>
            </button>
            <button
              type="button"
              role="tab"
              :aria-selected="activeTab === 'insights'"
              :class="[
                'inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-all whitespace-nowrap',
                activeTab === 'insights' ? 'theme-filter-tab-active' : 'theme-filter-tab',
              ]"
              @click="activeTab = 'insights'"
            >
              <BarChart3 :size="14" />
              <span>{{ bi('听歌统计', 'Insights') }}</span>
            </button>
          </div>

          <button
            @click="refreshCurrentTab"
            :disabled="activeTab === 'timeline' && loading"
            class="btn-secondary text-sm py-1.5 px-3 shrink-0"
          >
            <RefreshCw :size="16" :class="{ 'animate-spin': activeTab === 'timeline' && loading }" />
            <span class="hidden sm:inline">{{ bi('刷新', 'Refresh') }}</span>
          </button>
        </div>
      </div>
    </div>

    <!-- Content -->
    <div class="flex-1 overflow-y-auto px-4 md:px-6 py-5 pb-8 scrollbar-thin">
      <HistoryStatsPanel
        v-if="activeTab === 'insights'"
        ref="statsPanelRef"
        :get-action-state="getTopTrackState"
        @replay="replayTopTrack"
      />

      <!-- Loading state -->
      <div v-else-if="loading && !history.length" class="h-64 flex items-center justify-center">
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
                <QueueActionButton
                  kind="queue"
                  :state="actionFeedback.stateOf(`hist:${track.id}:queue`)"
                  :title="bi('添加到队列', 'Add to queue')"
                  :done-title="bi('已加入队列', 'Added to queue')"
                  @click="addToQueue(track)"
                />
                <QueueActionButton
                  kind="play"
                  :state="actionFeedback.stateOf(`hist:${track.id}:play`)"
                  :title="bi('立即播放', 'Play now')"
                  :done-title="bi('已开始播放', 'Playing')"
                  @click="playTrack(track)"
                />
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

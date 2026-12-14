<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { apiPost } from '../api'
import { buildNeteaseQueuePayload } from '../utils/queue'
import {
  Heart,
  Play,
  Plus,
  Music,
  RefreshCw,
  AlertCircle,
  Search
} from 'lucide-vue-next'
import { getFavoriteSongs, isFavoriteSong, toggleFavoriteSong } from '../utils/favorites'
import FloatingErrorToast from '../components/FloatingErrorToast.vue'
import { useTransientMessage } from '../composables/useTransientMessage'
import { useNeteaseLikes } from '../composables/useNeteaseLikes'
import LikesSortSelector from '../components/LikesSortSelector.vue'
import { isNearLikesBottom, useLikesDisplay, type LikesSortMode } from '../composables/useLikesDisplay'
import { useI18n } from '../i18n'
import { serverStorageKey } from '../servers'

const { bi } = useI18n()
const SORT_STORAGE_KEY = serverStorageKey('tsbot:likes:sort')

type SortMode = LikesSortMode

const { error, likes, loading, load } = useNeteaseLikes()
const sortMode = ref<SortMode>(loadSortMode())
const searchQuery = ref('')
const songList = computed<any[]>(() => Array.isArray(likes.value?.songs) ? likes.value.songs : [])
const { visibleSongs, hasMore, loadMore } = useLikesDisplay(songList, searchQuery, sortMode)
const loadingMore = ref(false)
let loadMoreFrame = 0
const { message: actionError, showMessage: showActionError } = useTransientMessage()

function loadSortMode(): SortMode {
  try {
    const raw = localStorage.getItem(SORT_STORAGE_KEY)
    return raw === 'added' || raw === 'name' ? raw : 'default'
  } catch {
    return 'default'
  }
}

function selectSort(value: SortMode) {
  sortMode.value = value
  try {
    localStorage.setItem(SORT_STORAGE_KEY, value)
  } catch {
    // Ignore storage quota or privacy mode errors so sorting still updates in memory
  }
}

function handleScroll(event: Event) {
  if (loadingMore.value || !hasMore.value) return
  const target = event.currentTarget as HTMLElement | null
  if (!target || !isNearLikesBottom(target)) return

  loadingMore.value = true
  loadMoreFrame = requestAnimationFrame(() => {
    loadMore()
    loadingMore.value = false
    loadMoreFrame = 0
  })
}

const favoriteSongIds = ref<Set<number>>(new Set())

function refreshFavoriteSongIds() {
  favoriteSongIds.value = new Set(getFavoriteSongs().map((s) => Number(s.id)))
}

function isLocalFavorite(song: any): boolean {
  const id = Number(song?.id)
  if (!Number.isFinite(id) || id <= 0) return false
  return favoriteSongIds.value.has(id) || isFavoriteSong(id)
}

function toggleLocalFavorite(song: any) {
  toggleFavoriteSong(song)
  refreshFavoriteSongIds()
}

async function playTrack(song: any) {
  try {
    await apiPost('/queue/netease', buildNeteaseQueuePayload(song, true))
  } catch (e: any) {
    const msg = String(e?.message ?? e)
    showActionError(bi(`点歌失败: ${msg}`, `Failed to play track: ${msg}`))
  }
}

async function addToQueue(song: any) {
  try {
    await apiPost('/queue/netease', buildNeteaseQueuePayload(song, false))
  } catch (e: any) {
    const msg = String(e?.message ?? e)
    showActionError(bi(`添加到队列失败: ${msg}`, `Failed to add to queue: ${msg}`))
  }
}

function formatDuration(duration?: number): string {
  if (typeof duration !== 'number' || !Number.isFinite(duration) || duration < 0) return '—'
  const minutes = Math.floor(duration / 60000)
  const seconds = Math.floor((duration % 60000) / 1000)
  return `${minutes}:${seconds.toString().padStart(2, '0')}`
}

onMounted(() => {
  refreshFavoriteSongIds()
  load(false)
})

onUnmounted(() => {
  if (loadMoreFrame) cancelAnimationFrame(loadMoreFrame)
})
</script>

<template>
  <div class="h-full flex flex-col bg-gray-50">
    <div class="bg-white border-b border-gray-200 px-4 md:px-6 py-4 sticky top-0 z-20 transition-colors">
      <div class="max-w-6xl mx-auto">
        <div class="flex items-center justify-between gap-3">
          <div class="flex items-center gap-3 min-w-0">
            <div class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-blue-200 bg-blue-50 text-blue-600">
              <Heart :size="18" />
            </div>
            <div class="flex items-center gap-3 min-w-0">
              <h1 class="text-lg sm:text-xl font-semibold text-gray-900 tracking-tight whitespace-nowrap">{{ bi('我的喜欢', 'Liked Songs') }}</h1>
              <span class="hidden md:inline-block border-l border-gray-200 pl-3 text-xs text-gray-500 truncate">
                {{ bi('显示您在网易云音乐中收藏的歌曲', 'Songs liked in your Netease Cloud Music account') }}
              </span>
            </div>
          </div>
          <div class="flex items-center gap-2 shrink-0">
            <LikesSortSelector :model-value="sortMode" @update:model-value="selectSort" />
            <button
              @click="() => load(true)"
              :aria-label="bi('刷新', 'Refresh')"
              :disabled="loading"
              class="btn-secondary text-sm py-1.5 px-3"
            >
              <RefreshCw :size="16" :class="{ 'animate-spin': loading }" />
              <span class="hidden sm:inline">{{ bi('刷新', 'Refresh') }}</span>
            </button>
          </div>
        </div>

        <div class="relative mt-3">
          <Search :size="17" class="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input
            v-model="searchQuery"
            type="text"
            :aria-label="bi('搜索我的喜欢', 'Search liked songs')"
            :placeholder="bi('在我喜欢中搜索...', 'Search in liked songs...')"
            class="w-full pl-10 pr-4 py-2 bg-gray-100 border border-transparent focus:bg-white focus:border-blue-500 focus:ring-2 focus:ring-blue-100 rounded-lg text-sm transition-all duration-200 outline-none"
          />
        </div>
      </div>
    </div>

    <div
      class="flex-1 overflow-y-auto px-4 md:px-6 py-5 pb-8 scrollbar-thin"
      @scroll.passive="handleScroll"
    >
      <div v-if="loading && (!likes || !likes.songs)" class="h-64 flex items-center justify-center">
        <div class="flex flex-col items-center gap-3">
          <div class="animate-spin rounded-full h-8 w-8 border-2 border-blue-500 border-t-transparent"></div>
          <div class="text-sm text-gray-500 font-medium">{{ bi('加载收藏中...', 'Loading liked songs...') }}</div>
        </div>
      </div>

      <div v-else-if="error" class="bg-red-50 border border-red-200 rounded-xl p-4 text-center max-w-lg mx-auto my-8">
        <div class="flex items-center justify-center gap-2 text-red-800 font-medium mb-1">
          <AlertCircle :size="18" />
          {{ bi('加载失败', 'Failed to load') }}
        </div>
        <div class="text-red-600 text-sm">{{ error }}</div>
        <div v-if="error.includes('Cookie')" class="mt-3">
          <RouterLink to="/cookie" class="btn-secondary text-xs bg-white text-red-600 border-red-200 hover:bg-red-50">{{ bi('前往设置页面配置 Cookie', 'Go to Settings to configure Cookie') }}</RouterLink>
        </div>
      </div>

      <div v-else-if="likes && (!likes.songs || likes.songs.length === 0)" class="empty-state">
        <div class="w-16 h-16 bg-blue-50 rounded-2xl flex items-center justify-center mb-5 text-blue-600 border border-blue-200">
          <Heart :size="30" />
        </div>
        <div class="text-gray-900 text-lg font-semibold mb-1.5">{{ bi('暂无收藏歌曲', 'No liked songs yet') }}</div>
        <div class="text-sm text-gray-500">{{ bi('去搜索页面发现更多音乐吧', 'Head to Search to discover more music') }}</div>
      </div>

      <div v-else-if="likes?.songs && visibleSongs.length === 0" class="empty-state">
        <div class="w-16 h-16 bg-gray-100 rounded-2xl flex items-center justify-center mb-5 text-gray-400">
          <Search :size="30" />
        </div>
        <div class="text-gray-900 text-lg font-semibold mb-1.5">{{ bi('没有找到匹配的收藏歌曲', 'No matching liked songs') }}</div>
        <div class="text-sm text-gray-500">{{ bi('换个关键词试试', 'Try a different keyword') }}</div>
      </div>

      <div v-else-if="likes?.songs" class="max-w-6xl mx-auto space-y-4 fade-in">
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
              v-for="(song, index) in visibleSongs"
              :key="song.id"
              class="grid music-grid-std group px-4 py-2.5 music-list-row"
            >
              <div class="music-list-index hidden lg:block text-center text-xs text-gray-400 font-mono tabular-nums font-medium">
                {{ Number(index) + 1 }}
              </div>

              <div class="flex items-center gap-3 min-w-0">
                <div class="w-10 h-10 rounded-lg overflow-hidden flex-shrink-0 relative group/cover shadow-sm">
                  <img
                    v-if="song.al?.picUrl"
                    referrerpolicy="no-referrer"
                    :src="song.al.picUrl + '?param=100y100'"
                    :alt="song.name"
                    class="w-full h-full object-cover"
                  />
                  <div v-else class="theme-accent-gradient w-full h-full flex items-center justify-center">
                    <Music :size="16" class="opacity-80" />
                  </div>
                  <div
                    class="absolute inset-0 bg-black/35 opacity-0 group-hover/cover:opacity-100 flex items-center justify-center transition-all cursor-pointer backdrop-blur-[1px]"
                    @click="playTrack(song)"
                  >
                    <Play :size="16" class="text-white drop-shadow-md" fill="currentColor" />
                  </div>
                </div>

                <div class="min-w-0 flex-1">
                  <div class="music-list-title font-semibold text-gray-900 truncate text-sm transition-colors" :title="song.name">
                    {{ song.name }}
                  </div>
                  <div class="text-xs text-gray-500 lg:hidden truncate mt-0.5">
                    {{ (song.ar || []).map((a: any) => a.name).join(', ') }}
                  </div>
                </div>
              </div>

              <div class="hidden lg:block text-[13px] text-gray-600 truncate" :title="(song.ar || []).map((a: any) => a.name).join(', ')">
                {{ (song.ar || []).map((a: any) => a.name).join(', ') }}
              </div>

              <div class="hidden lg:block text-[13px] text-gray-500 truncate" :title="song.al?.name">
                {{ song.al?.name || '—' }}
              </div>

              <div class="hidden lg:block text-right text-xs text-gray-400 font-mono tabular-nums whitespace-nowrap">
                {{ formatDuration(song.dt) }}
              </div>

              <div class="flex items-center justify-end gap-1">
                <button
                  type="button"
                  @click="addToQueue(song)"
                  class="music-list-action"
                  :title="bi('添加到队列', 'Add to queue')"
                >
                  <Plus :size="16" />
                </button>

                <button
                  type="button"
                  @click="playTrack(song)"
                  class="music-list-action"
                  :title="bi('立即播放', 'Play now')"
                >
                  <Play :size="16" />
                </button>

                <button
                  type="button"
                  @click="toggleLocalFavorite(song)"
                  :class="[
                    'music-list-action',
                    isLocalFavorite(song) ? 'music-list-action--liked' : ''
                  ]"
                  :title="isLocalFavorite(song) ? bi('取消本地收藏', 'Remove bookmark') : bi('本地收藏', 'Bookmark locally')"
                >
                  <Heart :size="16" :fill="isLocalFavorite(song) ? 'currentColor' : 'none'" />
                </button>
              </div>
            </div>
          </div>
        </div>

        <div class="flex items-center justify-center py-4">
          <div v-if="hasMore" class="flex items-center gap-2 text-xs text-gray-400">
            <RefreshCw :size="14" :class="{ 'animate-spin': loadingMore }" />
            <span>{{ loadingMore ? bi('正在加载更多...', 'Loading more...') : bi('继续下拉加载更多', 'Scroll down to load more') }}</span>
          </div>
          <div v-else class="text-xs text-gray-400">
            {{ bi(`已加载全部（${likes?.total ?? (likes?.songs?.length ?? 0)}）`, `All loaded (${likes?.total ?? (likes?.songs?.length ?? 0)})`) }}
          </div>
        </div>
      </div>
    </div>
  </div>
  <FloatingErrorToast :message="actionError" />
</template>

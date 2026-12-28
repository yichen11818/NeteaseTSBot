<template>
  <div class="h-full flex flex-col bg-gray-50">
    <!-- Header -->
    <div class="bg-white border-b border-gray-200 px-4 md:px-6 py-4 sticky top-0 z-20 transition-colors">
      <div class="max-w-6xl mx-auto">
        <div class="flex items-center justify-between gap-3">
          <div class="flex items-center gap-3 min-w-0">
            <div class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-blue-200 bg-blue-50 text-blue-600">
              <ListMusic :size="18" />
            </div>
            <div class="flex items-center gap-3 min-w-0">
              <h1 class="text-lg sm:text-xl font-semibold text-gray-900 tracking-tight whitespace-nowrap">{{ t('queue.title') }}</h1>
              <span class="hidden md:inline-block border-l border-gray-200 pl-3 text-xs text-gray-500 whitespace-nowrap">
                {{ bi('拖拽排序并管理当前频道待播曲目', 'Drag to reorder and manage upcoming tracks for this channel') }}
              </span>
            </div>
          </div>
          <div class="flex items-center gap-2 shrink-0">
            <button
              v-if="savedQueuesEnabled"
              @click="showSavedQueues = true"
              class="btn-secondary text-sm py-1.5 px-3"
              :title="bi('已存队列清单', 'Saved Queues')"
            >
              <Bookmark :size="16" />
              <span class="hidden sm:inline">{{ bi('清单', 'Saved') }}</span>
            </button>
            <button
              @click="loadTracks"
              class="btn-secondary text-sm py-1.5 px-3"
              :disabled="loading"
            >
              <RefreshCw :size="16" :class="{ 'animate-spin': loading }" />
              <span class="hidden sm:inline">{{ bi('刷新', 'Refresh') }}</span>
            </button>
            <button
              @click="clearAllTracks"
              class="text-sm py-1.5 px-3 rounded-lg border border-red-200 bg-white text-red-600 hover:bg-red-50 hover:text-red-700 transition-colors flex items-center gap-2 shadow-sm disabled:opacity-50 disabled:cursor-not-allowed"
              :disabled="loading || !tracks.length"
            >
              <Trash2 :size="16" />
              <span class="hidden sm:inline">{{ bi('全部删除', 'Clear All') }}</span>
            </button>
            <RouterLink to="/search" class="btn-primary text-sm py-1.5 px-3 shadow-sm">
              <Plus :size="16" />
              <span class="hidden sm:inline">{{ bi('添加歌曲', 'Add Tracks') }}</span>
            </RouterLink>
          </div>
        </div>

        <!-- Search bar -->
        <div class="relative mt-3">
          <Search :size="17" class="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input
            v-model="searchQuery"
            type="text"
            :aria-label="bi('在队列中搜索', 'Search in queue')"
            :placeholder="bi('在队列中搜索...', 'Search in queue...')"
            class="w-full pl-10 pr-4 py-2 bg-gray-100 border border-transparent focus:bg-white focus:border-blue-500 focus:ring-2 focus:ring-blue-100 rounded-lg text-sm transition-all duration-200 outline-none"
          />
        </div>
      </div>
    </div>

    <!-- Content -->
    <div class="flex-1 overflow-y-auto px-4 md:px-6 py-5 pb-8 scrollbar-thin">
      <div
        v-if="actionStatus"
        class="max-w-6xl mx-auto mb-4 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-800"
      >
        {{ actionStatus }}
      </div>
      <!-- Loading state -->
      <div v-if="loading && !tracks.length" class="flex items-center justify-center h-64">
        <LoadingSpinner :text="bi('加载队列中...', 'Loading queue...')" />
      </div>

      <!-- Error state -->
      <div v-else-if="error" class="max-w-lg mx-auto my-8">
        <div class="bg-red-50 border border-red-200 rounded-xl p-4 flex items-center gap-3 text-red-700">
          <AlertCircle :size="20" />
          <div>
            <div class="font-medium">{{ bi('加载失败', 'Failed to load') }}</div>
            <div class="text-sm mt-1 opacity-90">{{ error }}</div>
          </div>
        </div>
      </div>

      <!-- Empty state -->
      <EmptyState
        v-else-if="!tracks.length"
        :icon="Music"
        :title="bi('播放列表为空', 'Queue is empty')"
        :description="bi('添加一些歌曲开始播放吧', 'Add some tracks to start playing')"
      />

      <!-- Empty search result -->
      <EmptyState
        v-else-if="!filteredTracks.length"
        :icon="Search"
        :title="bi('没有找到匹配的歌曲', 'No matching tracks')"
        :description="bi('换个关键词试试', 'Try a different keyword')"
      />

      <!-- Playlist card -->
      <div v-else class="music-list-card max-w-6xl mx-auto bg-white rounded-2xl border border-gray-200 shadow-sm overflow-hidden fade-in">
        <!-- Controls bar -->
        <div class="border-b border-gray-100 px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-gray-500">
          <div class="flex flex-wrap items-center gap-y-1.5 gap-x-3">
            <button
              type="button"
              @click="selectAll"
              class="hover:text-blue-600 transition-colors font-medium"
            >
              {{ selectedTracks.size === filteredTracks.length ? bi('取消全选', 'Deselect all') : bi('全选', 'Select all') }}
            </button>
            <span class="border-l border-gray-200 pl-3">
              {{ bi(`共 ${filteredTracks.length} 首歌曲`, filteredTracks.length === 1 ? '1 track' : `${filteredTracks.length} tracks`) }}
            </span>
            <span
              v-if="formattedTotalDuration"
              class="inline-flex items-center gap-1 border-l border-gray-200 pl-3 font-mono tabular-nums text-gray-500"
              :title="bi('当前列表曲目总时长', 'Total duration of listed tracks')"
            >
              <Clock :size="13" class="shrink-0 opacity-75" />
              <span>{{ bi(`剩余总时长 ${formattedTotalDuration}`, `Total: ${formattedTotalDuration}`) }}</span>
            </span>
            <RouterLink
              v-if="removePlayedFromQueue"
              to="/settings?group=queue_behavior"
              class="inline-flex items-center gap-1 rounded-full border border-blue-200 bg-blue-50 px-2 py-0.5 text-[11px] font-medium text-blue-700 hover:bg-blue-100 transition-colors"
              :title="bi('歌曲播完或切歌后将自动移出队列（点击前往设置调整）', 'Finished/skipped tracks are automatically removed from the queue (click to configure)')"
            >
              <span>{{ bi('播完自动移出', 'Auto-remove played') }}</span>
            </RouterLink>
          </div>

          <div class="flex flex-wrap items-center gap-2 ml-auto">
            <div v-if="selectedTracks.size > 0" class="flex items-center gap-2 pr-2 border-r border-gray-200 animate-fade-in">
              <span class="font-medium text-gray-700">{{ bi(`已选择 ${selectedTracks.size} 首`, `${selectedTracks.size} selected`) }}</span>
              <button
                type="button"
                @click.stop="deleteSelected"
                class="text-red-600 hover:text-red-700 hover:bg-red-50 px-2 py-1 rounded transition-colors flex items-center gap-1"
              >
                <Trash2 :size="14" />
                {{ t('common.delete') }}
              </button>
            </div>

            <button
              type="button"
              @click="deduplicateQueue"
              :disabled="tracks.length < 2 || loading || savingOrder || deduplicating || shuffling"
              class="btn-secondary !py-1 !px-2.5 text-xs shadow-none disabled:opacity-45 disabled:cursor-not-allowed"
              :title="bi('移除队列中重复的曲目', 'Remove duplicate tracks from the queue')"
            >
              <Filter :size="13" :class="{ 'animate-pulse': deduplicating }" />
              <span>{{ deduplicating ? bi('去重中...', 'Deduplicating...') : bi('一键去重', 'Deduplicate') }}</span>
            </button>

            <button
              type="button"
              @click="shuffleQueueOrder"
              :disabled="tracks.length < 2 || loading || savingOrder || deduplicating || shuffling"
              class="btn-secondary !py-1 !px-2.5 text-xs shadow-none disabled:opacity-45 disabled:cursor-not-allowed"
              :title="bi('随机打乱当前队列的播放顺序', 'Physically randomize queue order')"
            >
              <Shuffle :size="13" :class="{ 'animate-spin': shuffling }" />
              <span>{{ shuffling ? bi('打乱中...', 'Shuffling...') : bi('打乱队列', 'Shuffle Order') }}</span>
            </button>
          </div>
        </div>

        <!-- Column Header -->
        <div class="music-list-head hidden lg:grid music-grid-queue px-4 py-2.5 text-xs font-medium border-b border-gray-100 whitespace-nowrap">
          <span class="text-center">#</span>
          <span>{{ bi('标题', 'Title') }}</span>
          <span>{{ bi('歌手', 'Artist') }}</span>
          <span>{{ bi('专辑', 'Album') }}</span>
          <span class="text-right">{{ bi('时长', 'Duration') }}</span>
          <span class="text-right">{{ bi('操作', 'Actions') }}</span>
        </div>

        <!-- Track rows -->
        <VueDraggable
          v-model="displayOrder"
          :disabled="savingOrder"
          @start="onDragStart"
          @end="onDragEnd"
          class="divide-y divide-gray-100"
          handle=".drag-handle"
        >
          <div
            v-for="track in filteredTracks"
            :key="track.id"
            :class="[
              'grid music-grid-queue group px-4 py-2.5 cursor-pointer music-list-row',
              currentPlayingId === track.id ? 'music-list-row-active' : '',
              selectedTracks.has(track.id) ? 'music-list-row-selected' : ''
            ]"
            @click="toggleTrackSelection(track.id)"
          >
            <!-- Drag handle & checkbox -->
            <div class="flex items-center justify-center gap-1.5" @click.stop>
              <div class="drag-handle cursor-grab active:cursor-grabbing text-gray-300 hover:text-gray-500 p-0.5">
                <GripVertical :size="15" />
              </div>
              <input
                type="checkbox"
                :checked="selectedTracks.has(track.id)"
                :aria-label="bi(`选择 ${track.title}`, `Select ${track.title}`)"
                class="rounded border-gray-300 text-blue-600 focus:ring-blue-500 w-3.5 h-3.5 cursor-pointer"
                @change="toggleTrackSelection(track.id)"
              />
            </div>

            <!-- Title & artwork -->
            <div class="flex items-center gap-3 min-w-0">
              <div class="w-10 h-10 rounded-lg flex-shrink-0 overflow-hidden relative shadow-sm group/cover">
                <img
                  v-if="track.artwork"
                  referrerpolicy="no-referrer"
                  :src="artworkUrl(track.artwork)"
                  :alt="track.title"
                  class="w-full h-full object-cover"
                />
                <div v-else class="theme-accent-gradient w-full h-full flex items-center justify-center">
                  <Music :size="16" class="opacity-80" />
                </div>

                <!-- Play Overlay -->
                <div
                  class="absolute inset-0 bg-black/35 opacity-0 group-hover/cover:opacity-100 flex items-center justify-center transition-all cursor-pointer backdrop-blur-[1px]"
                  @click.stop="playTrack(track)"
                >
                  <Play v-if="currentPlayingId !== track.id" :size="16" class="text-white drop-shadow-md" fill="currentColor" />
                  <div v-else class="flex gap-0.5 items-end h-3">
                    <div class="w-1 bg-white animate-music-bar-1"></div>
                    <div class="w-1 bg-white animate-music-bar-2"></div>
                    <div class="w-1 bg-white animate-music-bar-3"></div>
                  </div>
                </div>
              </div>

              <div class="min-w-0 flex-1">
                <div
                  :class="[
                    'music-list-title font-semibold truncate text-sm transition-colors',
                    currentPlayingId === track.id ? 'text-blue-600' : 'text-gray-900'
                  ]"
                  :title="track.title"
                >
                  {{ track.title }}
                </div>
                <div class="text-xs text-gray-500 truncate lg:hidden mt-0.5">
                  {{ track.artist }}
                </div>
              </div>
            </div>

            <!-- Artist -->
            <div class="hidden lg:block text-[13px] text-gray-600 truncate" :title="track.artist">
              {{ track.artist }}
            </div>

            <!-- Album -->
            <div class="hidden lg:block text-[13px] text-gray-500 truncate" :title="track.album">
              {{ track.album || '—' }}
            </div>

            <!-- Duration -->
            <div class="hidden lg:block text-right text-xs text-gray-400 font-mono tabular-nums whitespace-nowrap">
              {{ formatDuration(track.duration) }}
            </div>

            <!-- Actions -->
            <div class="flex items-center justify-end gap-1" @click.stop>
              <QueueActionButton
                kind="play"
                :state="actionFeedback.stateOf(`play:${track.id}`)"
                :title="bi('立即播放', 'Play now')"
                :done-title="bi('正在播放', 'Playing now')"
                @click="playTrack(track)"
              />

              <button
                type="button"
                @click.stop="toggleLike(track)"
                :class="[
                  'music-list-action',
                  track.isLiked ? 'music-list-action--liked' : ''
                ]"
                :title="track.isLiked ? bi('取消本地收藏', 'Remove bookmark') : bi('本地收藏', 'Bookmark locally')"
              >
                <Heart :size="16" :fill="track.isLiked ? 'currentColor' : 'none'" />
              </button>

              <button
                type="button"
                @click.stop="removeTrack(track.id)"
                class="music-list-action music-list-action--danger"
                :title="bi('从队列移除', 'Remove from queue')"
              >
                <Trash2 :size="16" />
              </button>
            </div>
          </div>
        </VueDraggable>
      </div>
    </div>
  </div>
  <SavedQueuesModal
    :visible="showSavedQueues"
    :has-tracks="tracks.length > 0"
    @close="showSavedQueues = false"
    @loaded="onSavedQueueLoaded"
    @error="showActionError"
  />
  <FloatingToast :message="toastMessage" :type="toastType" @close="closeToast" />
  <FloatingErrorToast :message="actionError" />
</template>

<script setup lang="ts">
import { artworkUrl } from '../utils/artwork'
import { ref, onMounted, onUnmounted, computed, nextTick } from 'vue'
import { RouterLink } from 'vue-router'
import { VueDraggable } from 'vue-draggable-plus'
import { replaceVisibleOrder } from '../utils/queueOrder'
import { 
  Play, 
  Heart, 
  Music,
  Plus,
  Search,
  RefreshCw,
  AlertCircle,
  GripVertical,
  Trash2,
  ListMusic,
  Bookmark,
  Clock,
  Filter,
  Shuffle,
} from 'lucide-vue-next'
import { apiGet, apiPost, apiDelete } from '../api'
import LoadingSpinner from './LoadingSpinner.vue'
import EmptyState from './EmptyState.vue'
import FloatingErrorToast from './FloatingErrorToast.vue'
import FloatingToast from './FloatingToast.vue'
import QueueActionButton from './QueueActionButton.vue'
import SavedQueuesModal from './SavedQueuesModal.vue'
import { buildTrackFavoritePayload, isFavoriteSong, toggleFavoriteSong } from '../utils/favorites'
import { emitActionFeedback, useActionFeedback } from '../composables/useActionFeedback'
import { useTransientMessage } from '../composables/useTransientMessage'
import { useI18n } from '../i18n'

const { t, bi } = useI18n()

interface Track {
  id: number
  track_id?: string
  source?: string
  song_id?: string
  song_mid?: string
  video_id?: string
  item_id?: string
  webpage_url?: string
  source_url?: string
  path?: string
  title: string
  artist: string
  album?: string
  duration?: number
  artwork?: string
  isLiked?: boolean
}

const tracks = ref<Track[]>([])
const loading = ref(false)
const error = ref('')
const actionFeedback = useActionFeedback()
const { message: actionError, showMessage: showActionError } = useTransientMessage()
const { message: actionStatus, showMessage: showActionStatus } = useTransientMessage()
const toastMessage = ref('')
const toastType = ref<'success' | 'error' | 'info'>('info')
let toastTimer: number | null = null
const savedQueuesEnabled = ref(false)
const removePlayedFromQueue = ref(false)
const showSavedQueues = ref(false)
const searchQuery = ref('')
const selectedTracks = ref<Set<number>>(new Set())
const currentPlayingId = ref<number | null>(null)
const isDragging = ref(false)
const savingOrder = ref(false)
const deduplicating = ref(false)
const shuffling = ref(false)
let orderRevision = 0
let refreshTimer: number | null = null

function showToast(message: string, type: 'success' | 'error' | 'info' = 'info', duration = 3500) {
  if (toastTimer !== null) window.clearTimeout(toastTimer)
  toastMessage.value = message
  toastType.value = type
  if (duration > 0) {
    toastTimer = window.setTimeout(() => {
      toastMessage.value = ''
      toastTimer = null
    }, duration)
  }
}

function closeToast() {
  if (toastTimer !== null) {
    window.clearTimeout(toastTimer)
    toastTimer = null
  }
  toastMessage.value = ''
}

// Filter tracks based on search
const filteredTracks = computed(() => {
  if (!searchQuery.value) return tracks.value
  
  const query = searchQuery.value.toLowerCase()
  return tracks.value.filter(track => 
    track.title.toLowerCase().includes(query) ||
    track.artist.toLowerCase().includes(query) ||
    track.album?.toLowerCase().includes(query)
  )
})

const displayOrder = computed({
  get: () => filteredTracks.value,
  set: (ordered: Track[]) => {
    tracks.value = replaceVisibleOrder(tracks.value, ordered)
  },
})

const totalDurationSeconds = computed(() =>
  filteredTracks.value.reduce((sum, track) => {
    const dur = Number(track.duration)
    return Number.isFinite(dur) && dur > 0 ? sum + dur : sum
  }, 0),
)

const formattedTotalDuration = computed(() => {
  const total = Math.floor(totalDurationSeconds.value)
  if (total <= 0) return ''
  if (total >= 3600) {
    const hours = Math.floor(total / 3600)
    const minutes = Math.floor((total % 3600) / 60)
    return `${hours}h ${minutes}m`
  }
  const mins = Math.floor(total / 60)
  const secs = total % 60
  return `${mins}:${secs.toString().padStart(2, '0')}`
})

function pruneSelectedTracks() {
  const existing = new Set(tracks.value.map((t) => t.id))
  for (const id of Array.from(selectedTracks.value)) {
    if (!existing.has(id)) selectedTracks.value.delete(id)
  }
}

async function deduplicateQueue() {
  if (tracks.value.length < 2 || deduplicating.value || shuffling.value) return
  orderRevision++
  deduplicating.value = true
  try {
    const res = await apiPost<{ ok?: boolean; removed?: number; remaining?: number }>('/queue/deduplicate', {})
    const removed = Math.max(0, Number(res?.removed ?? 0))
    await loadTracks()
    pruneSelectedTracks()
    if (removed > 0) {
      showToast(
        bi(`已移除 ${removed} 首重复歌曲`, `Removed ${removed} duplicate ${removed === 1 ? 'track' : 'tracks'}`),
        'success',
      )
    } else {
      showToast(bi('队列中没有发现重复歌曲', 'No duplicates found'), 'info')
    }
  } catch (e: any) {
    const msg = String(e?.message ?? e)
    showActionError(bi(`队列去重失败: ${msg}`, `Failed to deduplicate queue: ${msg}`))
  } finally {
    deduplicating.value = false
  }
}

async function shuffleQueueOrder() {
  if (tracks.value.length < 2 || shuffling.value || deduplicating.value) return
  orderRevision++
  shuffling.value = true
  try {
    const res = await apiPost<{ ok?: boolean; count?: number }>('/queue/shuffle-order', {})
    const count = Math.max(0, Number(res?.count ?? tracks.value.length))
    await loadTracks()
    pruneSelectedTracks()
    showToast(
      bi(`已打乱队列顺序（共 ${count} 首）`, `Shuffled queue order (${count} tracks)`),
      'success',
    )
  } catch (e: any) {
    const msg = String(e?.message ?? e)
    showActionError(bi(`打乱队列失败: ${msg}`, `Failed to shuffle queue: ${msg}`))
  } finally {
    shuffling.value = false
  }
}

function handleSseEvent(event: Event) {
  if (isDragging.value || savingOrder.value) return
  const detail = (event as CustomEvent<{ type?: string } | string | null>).detail
  const type = typeof detail === 'string' ? detail : String(detail?.type || '')
  if (type === 'queue' || type === 'status') {
    void refreshTracksSilently()
  }
}

async function loadTracks() {
  const revision = orderRevision
  loading.value = true
  error.value = ''
  
  try {
    const next = await apiGet<Track[]>('/queue')
    if (revision === orderRevision) applyQueueUpdate(markQueueFavorites(next))
  } catch (e: any) {
    error.value = String(e?.message ?? e)
  } finally {
    loading.value = false
  }
}

function markQueueFavorites(list: Track[]): Track[] {
  return list.map((item) => ({
    ...item,
    isLiked: isFavoriteSong(buildTrackFavoritePayload(item)),
  }))
}

function applyQueueUpdate(next: Track[]) {
  const cur = tracks.value
  if (cur.length === next.length) {
    let same = true
    for (let i = 0; i < cur.length; i++) {
      if (cur[i]?.id !== next[i]?.id) {
        same = false
        break
      }
    }
    if (same) {
      for (let i = 0; i < cur.length; i++) {
        Object.assign(cur[i], next[i])
      }
      return
    }
  }
  tracks.value = next
}

async function refreshTracksSilently() {
  const revision = orderRevision
  try {
    const next = await apiGet<Track[]>('/queue')
    if (revision === orderRevision) applyQueueUpdate(markQueueFavorites(next))
  } catch {
    // ignore
  }
}

// Play specific track
async function playTrack(track: Track) {
  await actionFeedback.run(
    `play:${track.id}`,
    async () => {
      await apiPost(`/queue/${track.id}/play`, {})
      currentPlayingId.value = track.id
      emitActionFeedback({
        action: 'play',
        title: track.title,
        message: bi(`正在播放「${track.title}」`, `Now playing "${track.title}"`),
      })
    },
    {
      onError(e: any) {
        const msg = String(e?.message ?? e)
        showActionError(bi(`播放失败: ${msg}`, `Failed to play: ${msg}`))
      },
    },
  )
}

// Remove track from queue
async function removeTrack(trackId: number) {
  try {
    await apiDelete(`/queue/${trackId}`)
    tracks.value = tracks.value.filter(t => t.id !== trackId)
    if (selectedTracks.value.has(trackId)) {
        selectedTracks.value.delete(trackId)
    }
  } catch (e: any) {
    const msg = String(e?.message ?? e)
    showActionError(bi(`移除失败: ${msg}`, `Failed to remove: ${msg}`))
  }
}

async function deleteSelected() {
  const ids = Array.from(selectedTracks.value)
  if (!ids.length) return
  try {
    tracks.value = tracks.value.filter(t => !selectedTracks.value.has(t.id))
    selectedTracks.value.clear()
    
    await Promise.all(ids.map(id => apiDelete(`/queue/${id}`)))
  } catch (e: any) {
    const msg = String(e?.message ?? e)
    showActionError(bi(`批量删除失败: ${msg}`, `Failed to delete selected: ${msg}`))
    void loadTracks()
  }
}

async function clearAllTracks() {
  const total = tracks.value.length
  if (!total) return

  const confirmed = confirm(
    bi(
      `确定要删除播放队列中的全部 ${total} 首歌曲吗？\n\n当前播放中的歌曲也会停止。`,
      `Remove all ${total} tracks from the play queue?\n\nThe currently playing track will also stop.`,
    ),
  )
  if (!confirmed) {
    return
  }

  const previousTracks = [...tracks.value]
  const previousSelected = new Set(selectedTracks.value)
  const previousCurrentPlayingId = currentPlayingId.value

  try {
    tracks.value = []
    selectedTracks.value.clear()
    currentPlayingId.value = null
    await apiDelete('/queue')
  } catch (e: any) {
    tracks.value = previousTracks
    selectedTracks.value = previousSelected
    currentPlayingId.value = previousCurrentPlayingId
    const msg = String(e?.message ?? e)
    showActionError(bi(`清空队列失败: ${msg}`, `Failed to clear queue: ${msg}`))
  }
}

// Toggle track like status
async function toggleLike(track: Track) {
  const liked = toggleFavoriteSong(buildTrackFavoritePayload(track))
  track.isLiked = liked
  emitActionFeedback({
    action: liked ? 'bookmark' : 'unbookmark',
    title: track.title,
    message: liked
      ? bi(`已收藏「${track.title}」`, `Bookmarked "${track.title}"`)
      : bi(`已取消收藏「${track.title}」`, `Removed "${track.title}" from bookmarks`),
    toastType: liked ? 'success' : 'info',
  })
}

// Handle drag end - reorder tracks
function onDragStart() {
  orderRevision++
  isDragging.value = true
}

async function onDragEnd() {
  isDragging.value = false
  savingOrder.value = true
  try {
    await nextTick()
    const trackIds = tracks.value.map(t => t.id)
    await apiPost('/queue/reorder', { track_ids: trackIds })
  } catch (e: any) {
    const msg = String(e?.message ?? e)
    showActionError(bi(`保存顺序失败: ${msg}`, `Failed to save order: ${msg}`))
    await loadTracks()
  } finally {
    savingOrder.value = false
  }
}

// Select/deselect tracks
function toggleTrackSelection(trackId: number) {
  if (selectedTracks.value.has(trackId)) {
    selectedTracks.value.delete(trackId)
  } else {
    selectedTracks.value.add(trackId)
  }
}

// Select all tracks
function selectAll() {
  if (selectedTracks.value.size === filteredTracks.value.length) {
    selectedTracks.value.clear()
  } else {
    filteredTracks.value.forEach(track => selectedTracks.value.add(track.id))
  }
}

// Format duration
function formatDuration(seconds?: number): string {
  if (!seconds) return '--:--'
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

async function loadFeatureFlags() {
  try {
    const res = await apiGet<any>('/features')
    savedQueuesEnabled.value = Boolean(res?.saved_queues_enabled)
    removePlayedFromQueue.value = Boolean(res?.remove_played_from_queue)
  } catch {
    savedQueuesEnabled.value = false
    removePlayedFromQueue.value = false
  }
}

function onSavedQueueLoaded(msg: string) {
  showActionStatus(msg)
  void loadTracks()
}

onMounted(() => {
    void loadFeatureFlags()
    void loadTracks()
    window.addEventListener('tsbot:sse', handleSseEvent)
    refreshTimer = window.setInterval(() => {
        if (isDragging.value || savingOrder.value) return
        void refreshTracksSilently()
    }, 5000)
})

onUnmounted(() => {
  window.removeEventListener('tsbot:sse', handleSseEvent)
  if (refreshTimer !== null) {
    window.clearInterval(refreshTimer)
    refreshTimer = null
  }
  if (toastTimer !== null) {
    window.clearTimeout(toastTimer)
    toastTimer = null
  }
})
</script>

<style scoped>
@keyframes music-bar {
  0%, 100% { height: 20%; }
  50% { height: 80%; }
}

.animate-music-bar-1 {
  animation: music-bar 0.8s ease-in-out infinite;
}
.animate-music-bar-2 {
  animation: music-bar 0.8s ease-in-out infinite 0.2s;
}
.animate-music-bar-3 {
  animation: music-bar 0.8s ease-in-out infinite 0.4s;
}

.animate-fade-in {
  animation: fadeIn 0.2s ease-out;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(-5px); }
  to { opacity: 1; transform: translateY(0); }
}
</style>

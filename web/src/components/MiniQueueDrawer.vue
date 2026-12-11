<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import {
  ArrowUpToLine,
  CopyMinus,
  ExternalLink,
  ListMusic,
  Loader2,
  Music,
  Play,
  RefreshCw,
  Shuffle,
  Trash2,
  X,
} from 'lucide-vue-next'
import { apiDelete, apiGet, apiPost } from '../api'
import { onRealtimeEvent } from '../composables/useRealtimeEvents'
import { useTransientMessage } from '../composables/useTransientMessage'
import { useI18n } from '../i18n'
import { artworkUrl } from '../utils/artwork'

const props = defineProps<{
  open: boolean
}>()

const emit = defineEmits<{
  (e: 'close'): void
}>()

const { bi } = useI18n()

interface QueueTrack {
  id: number
  title: string
  artist: string
  album?: string
  duration?: number
  duration_ms?: number
  artwork?: string
  source?: string
}

interface NowPlayingSummary {
  id: number
  title: string
  artist: string
  artwork?: string
  duration: number
}

const tracks = ref<QueueTrack[]>([])
const loading = ref(false)
const actionBusy = ref('')
const currentTrackId = ref<number | null>(null)
const isPlaying = ref(false)
const currentTime = ref(0)
const statusDuration = ref(0)
const statusFallbackTrack = ref<NowPlayingSummary | null>(null)

const { message: statusNotice, showMessage: showNotice } = useTransientMessage(3000)
const { message: errorNotice, showMessage: showError } = useTransientMessage(4000)

let tickTimer: number | null = null
let refreshSeq = 0

function trackDurationSeconds(track: QueueTrack | null | undefined): number {
  if (!track) return 0
  if (typeof track.duration === 'number' && Number.isFinite(track.duration) && track.duration > 0) {
    return track.duration
  }
  if (typeof track.duration_ms === 'number' && Number.isFinite(track.duration_ms) && track.duration_ms > 0) {
    return track.duration_ms / 1000
  }
  return 0
}

function formatTrackDuration(seconds?: number): string {
  if (!seconds || !Number.isFinite(seconds) || seconds <= 0) return '--:--'
  const total = Math.floor(seconds)
  const mins = Math.floor(total / 60)
  const secs = total % 60
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

function formatTotalDuration(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds <= 0) return '0:00'
  const total = Math.floor(seconds)
  const hours = Math.floor(total / 3600)
  const mins = Math.floor((total % 3600) / 60)
  const secs = total % 60
  if (hours > 0) {
    return `${hours}:${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`
  }
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

const currentIndex = computed(() => {
  if (!currentTrackId.value) return -1
  return tracks.value.findIndex((item) => item.id === currentTrackId.value)
})

const nowPlaying = computed<NowPlayingSummary | null>(() => {
  if (currentIndex.value >= 0) {
    const item = tracks.value[currentIndex.value]
    return {
      id: item.id,
      title: item.title,
      artist: item.artist || bi('未知歌手', 'Unknown Artist'),
      artwork: item.artwork || statusFallbackTrack.value?.artwork,
      duration: statusDuration.value || trackDurationSeconds(item),
    }
  }
  return statusFallbackTrack.value
})

const upcomingTracks = computed<QueueTrack[]>(() => {
  if (currentIndex.value >= 0) {
    return tracks.value.slice(currentIndex.value + 1)
  }
  return tracks.value
})

const earlierTracks = computed<QueueTrack[]>(() => {
  if (currentIndex.value > 0) {
    return tracks.value.slice(0, currentIndex.value)
  }
  return []
})

const remainingDurationSec = computed(() => {
  let total = 0
  if (nowPlaying.value && nowPlaying.value.duration > 0) {
    total += Math.max(0, nowPlaying.value.duration - currentTime.value)
  }
  for (const track of upcomingTracks.value) {
    total += trackDurationSeconds(track)
  }
  return total
})

const nowPlayingProgress = computed(() => {
  const dur = nowPlaying.value?.duration || 0
  if (dur <= 0) return 0
  return Math.min(100, Math.max(0, (currentTime.value / dur) * 100))
})

function isAlreadyNext(trackId: number): boolean {
  if (upcomingTracks.value.length > 0 && upcomingTracks.value[0].id === trackId) {
    return true
  }
  return false
}

function applyVoiceStatus(state: any) {
  if (!state || typeof state !== 'object') return
  isPlaying.value = state.state === 'playing'
  currentTime.value = Math.max(0, Number(state.current_time ?? 0))
  statusDuration.value = Math.max(0, Number(state.duration ?? 0))
  const tid = Number(state.track_id || 0)
  currentTrackId.value = tid > 0 ? tid : null
  if (tid > 0 && state.now_playing_title) {
    statusFallbackTrack.value = {
      id: tid,
      title: String(state.now_playing_title),
      artist: String(state.now_playing_artist || bi('未知歌手', 'Unknown Artist')),
      artwork: state.artwork_url ? String(state.artwork_url) : undefined,
      duration: statusDuration.value,
    }
  } else {
    statusFallbackTrack.value = null
  }
}

async function refresh(showSpinner = false) {
  const seq = ++refreshSeq
  if (showSpinner) loading.value = true
  try {
    const [queueList, voiceStatus] = await Promise.all([
      apiGet<QueueTrack[]>('/queue'),
      apiGet<any>('/voice/status').catch(() => null),
    ])
    if (seq !== refreshSeq) return
    tracks.value = Array.isArray(queueList) ? queueList : []
    if (voiceStatus) applyVoiceStatus(voiceStatus)
  } catch (err: any) {
    if (seq === refreshSeq) {
      showError(String(err?.message ?? err))
    }
  } finally {
    if (seq === refreshSeq && showSpinner) {
      loading.value = false
    }
  }
}

async function playTrack(track: QueueTrack) {
  if (actionBusy.value) return
  actionBusy.value = `play:${track.id}`
  try {
    await apiPost(`/queue/${track.id}/play`, {})
    currentTrackId.value = track.id
    isPlaying.value = true
    currentTime.value = 0
    void refresh(false)
  } catch (err: any) {
    showError(bi(`播放失败: ${String(err?.message ?? err)}`, `Failed to play: ${String(err?.message ?? err)}`))
  } finally {
    actionBusy.value = ''
  }
}

async function moveToNext(track: QueueTrack) {
  if (actionBusy.value || isAlreadyNext(track.id)) return
  actionBusy.value = `next:${track.id}`

  const previous = [...tracks.value]
  const remaining = tracks.value.filter((item) => item.id !== track.id)
  const curIdx = currentTrackId.value
    ? remaining.findIndex((item) => item.id === currentTrackId.value)
    : -1
  const insertAt = curIdx >= 0 ? curIdx + 1 : 0
  remaining.splice(insertAt, 0, track)
  tracks.value = remaining

  try {
    await apiPost('/queue/reorder', { track_ids: remaining.map((item) => item.id) })
    showNotice(bi(`已设为下一首播放：${track.title}`, `Moved to play next: ${track.title}`))
  } catch (err: any) {
    tracks.value = previous
    showError(bi(`置顶下一首失败: ${String(err?.message ?? err)}`, `Failed to move next: ${String(err?.message ?? err)}`))
  } finally {
    actionBusy.value = ''
  }
}

async function removeTrack(track: QueueTrack) {
  if (actionBusy.value) return
  actionBusy.value = `remove:${track.id}`
  const previous = [...tracks.value]
  tracks.value = tracks.value.filter((item) => item.id !== track.id)
  try {
    await apiDelete(`/queue/${track.id}`)
  } catch (err: any) {
    tracks.value = previous
    showError(bi(`移除失败: ${String(err?.message ?? err)}`, `Failed to remove: ${String(err?.message ?? err)}`))
  } finally {
    actionBusy.value = ''
  }
}

async function deduplicateQueue() {
  if (actionBusy.value || tracks.value.length < 2) return
  actionBusy.value = 'deduplicate'
  try {
    const res = await apiPost<any>('/queue/deduplicate', {})
    const removed = Number(res?.removed ?? res?.removed_count ?? res?.duplicates_removed ?? 0)
    showNotice(
      removed > 0
        ? bi(`已移除 ${removed} 首重复曲目`, `Removed ${removed} duplicate track(s)`)
        : bi('队列中没有重复曲目', 'No duplicate tracks found'),
    )
    await refresh(false)
  } catch (err: any) {
    showError(bi(`去重失败: ${String(err?.message ?? err)}`, `Deduplicate failed: ${String(err?.message ?? err)}`))
  } finally {
    actionBusy.value = ''
  }
}

async function shuffleQueueOrder() {
  if (actionBusy.value || tracks.value.length < 2) return
  actionBusy.value = 'shuffle'
  try {
    await apiPost<any>('/queue/shuffle-order', {})
    showNotice(bi('已随机打乱待播顺序', 'Shuffled queue order'))
    await refresh(false)
  } catch (err: any) {
    showError(bi(`打乱顺序失败: ${String(err?.message ?? err)}`, `Shuffle failed: ${String(err?.message ?? err)}`))
  } finally {
    actionBusy.value = ''
  }
}

function startTick() {
  stopTick()
  if (typeof window === 'undefined') return
  tickTimer = window.setInterval(() => {
    if (!props.open || !isPlaying.value) return
    const dur = nowPlaying.value?.duration || 0
    if (dur > 0 && currentTime.value < dur) {
      currentTime.value = Math.min(dur, currentTime.value + 1)
    }
  }, 1000)
}

function stopTick() {
  if (tickTimer !== null) {
    window.clearInterval(tickTimer)
    tickTimer = null
  }
}

function onWindowKeydown(event: KeyboardEvent) {
  if (!props.open) return
  if (event.key === 'Escape') {
    event.preventDefault()
    event.stopPropagation()
    emit('close')
  }
}

onRealtimeEvent(['queue', 'status'], (data, type) => {
  if (!props.open) return
  if (type === 'status' && data && typeof data === 'object' && ('state' in data || 'track_id' in data)) {
    applyVoiceStatus(data)
  }
  void refresh(false)
})

watch(
  () => props.open,
  (isOpen) => {
    if (typeof window !== 'undefined') {
      if (isOpen) {
        window.addEventListener('keydown', onWindowKeydown, true)
      } else {
        window.removeEventListener('keydown', onWindowKeydown, true)
      }
    }
    if (isOpen) {
      void refresh(tracks.value.length === 0)
      startTick()
    } else {
      stopTick()
    }
  },
  { immediate: true },
)

onUnmounted(() => {
  stopTick()
  if (typeof window !== 'undefined') {
    window.removeEventListener('keydown', onWindowKeydown, true)
  }
})
</script>

<template>
  <Teleport to="body">
    <Transition name="drawer-backdrop">
      <div
        v-if="open"
        class="fixed inset-0 z-[91] bg-black/45 backdrop-blur-[2px]"
        aria-hidden="true"
        @click="emit('close')"
      />
    </Transition>

    <Transition name="drawer-slide">
      <aside
        v-if="open"
        class="console-studio-panel fixed inset-y-0 right-0 z-[92] flex w-full max-w-md flex-col shadow-2xl"
        role="dialog"
        aria-modal="true"
        :aria-label="bi('迷你播放队列', 'Mini Play Queue')"
      >
        <!-- Header -->
        <header
          class="flex flex-col gap-3 border-b px-4 py-4 sm:px-5"
          style="border-color: var(--t-border, #e5e7eb);"
        >
          <div class="flex items-start justify-between gap-3">
            <div class="flex min-w-0 items-center gap-2.5">
              <div
                class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl"
                style="background: var(--t-accent-soft, #ecf3ff); color: var(--t-accent, #2563eb);"
              >
                <ListMusic :size="18" />
              </div>
              <div class="min-w-0">
                <h2 class="truncate text-base font-semibold leading-tight">
                  {{ bi('播放队列', 'Up Next Queue') }}
                </h2>
                <div class="mt-0.5 flex items-center gap-2 text-xs opacity-70">
                  <span>{{ bi(`${tracks.length} 首曲目`, `${tracks.length} track(s)`) }}</span>
                  <span aria-hidden="true">·</span>
                  <span class="font-mono tabular-nums">
                    {{ bi(`剩余 ${formatTotalDuration(remainingDurationSec)}`, `${formatTotalDuration(remainingDurationSec)} left`) }}
                  </span>
                </div>
              </div>
            </div>

            <div class="flex shrink-0 items-center gap-1">
              <button
                type="button"
                class="rounded-lg p-1.5 opacity-70 transition-opacity hover:opacity-100 disabled:opacity-40"
                style="background: var(--t-subtle, #eef1f6);"
                :disabled="loading"
                :title="bi('刷新队列', 'Refresh queue')"
                :aria-label="bi('刷新队列', 'Refresh queue')"
                @click="refresh(true)"
              >
                <RefreshCw :size="15" :class="{ 'animate-spin': loading }" />
              </button>
              <button
                type="button"
                class="rounded-lg p-1.5 opacity-70 transition-opacity hover:opacity-100"
                style="background: var(--t-subtle, #eef1f6);"
                :title="bi('关闭队列抽屉 (Esc)', 'Close queue drawer (Esc)')"
                :aria-label="bi('关闭队列抽屉', 'Close queue drawer')"
                @click="emit('close')"
              >
                <X :size="16" />
              </button>
            </div>
          </div>

          <!-- Quick actions toolbar -->
          <div class="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              class="console-studio-pill inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition-all disabled:cursor-not-allowed disabled:opacity-45"
              :disabled="Boolean(actionBusy) || tracks.length < 2"
              :title="bi('移除队列中的重复曲目', 'Remove duplicate tracks in queue')"
              @click="deduplicateQueue"
            >
              <Loader2 v-if="actionBusy === 'deduplicate'" :size="13" class="animate-spin" />
              <CopyMinus v-else :size="13" />
              <span>{{ bi('一键去重', 'Deduplicate') }}</span>
            </button>

            <button
              type="button"
              class="console-studio-pill inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition-all disabled:cursor-not-allowed disabled:opacity-45"
              :disabled="Boolean(actionBusy) || tracks.length < 2"
              :title="bi('随机打乱当前待播队列顺序', 'Randomly shuffle queue order')"
              @click="shuffleQueueOrder"
            >
              <Loader2 v-if="actionBusy === 'shuffle'" :size="13" class="animate-spin" />
              <Shuffle v-else :size="13" />
              <span>{{ bi('打乱顺序', 'Shuffle Order') }}</span>
            </button>

            <RouterLink
              to="/queue"
              class="console-studio-pill ml-auto inline-flex items-center gap-1 rounded-full px-3 py-1.5 text-xs font-medium transition-all"
              @click="emit('close')"
            >
              <span>{{ bi('完整队列', 'Full Queue') }}</span>
              <ExternalLink :size="12" />
            </RouterLink>
          </div>
        </header>

        <!-- Notices -->
        <div
          v-if="errorNotice"
          class="border-b bg-red-500/10 px-4 py-2 text-xs text-red-500"
          style="border-color: var(--t-border, #e5e7eb);"
        >
          {{ errorNotice }}
        </div>
        <div
          v-else-if="statusNotice"
          class="border-b px-4 py-2 text-xs font-medium"
          style="border-color: var(--t-border, #e5e7eb); background: var(--t-accent-soft, #ecf3ff); color: var(--t-accent, #2563eb);"
        >
          {{ statusNotice }}
        </div>

        <!-- Scrollable body -->
        <div class="studio-drawer-scroll flex-1 space-y-4 overflow-y-auto px-4 py-4 sm:px-5">
          <!-- Highlighted Now Playing -->
          <section v-if="nowPlaying" class="space-y-1.5">
            <div
              class="text-[11px] font-semibold uppercase tracking-wider"
              style="color: var(--t-muted, #6b7280);"
            >
              {{ bi('正在播放', 'Now Playing') }}
            </div>
            <div
              class="relative overflow-hidden rounded-2xl border p-3"
              style="border-color: var(--t-accent-line, #c2d8fe); background: var(--t-accent-soft, #ecf3ff);"
            >
              <div class="flex items-center gap-3">
                <div
                  class="relative h-12 w-12 shrink-0 overflow-hidden rounded-xl shadow-sm"
                  style="background: var(--t-subtle, #eef1f6);"
                >
                  <img
                    v-if="nowPlaying.artwork"
                    referrerpolicy="no-referrer"
                    :src="artworkUrl(nowPlaying.artwork)"
                    :alt="nowPlaying.title"
                    class="h-full w-full object-cover"
                  />
                  <div v-else class="flex h-full w-full items-center justify-center opacity-70">
                    <Music :size="18" />
                  </div>
                  <div
                    v-if="isPlaying"
                    class="absolute inset-0 flex items-end justify-center gap-0.5 bg-black/25 pb-2"
                  >
                    <span class="mini-eq-bar mini-eq-bar-1 w-1 rounded-full bg-white" />
                    <span class="mini-eq-bar mini-eq-bar-2 w-1 rounded-full bg-white" />
                    <span class="mini-eq-bar mini-eq-bar-3 w-1 rounded-full bg-white" />
                  </div>
                </div>

                <div class="min-w-0 flex-1">
                  <div
                    class="truncate text-sm font-semibold"
                    style="color: var(--t-accent-strong, var(--t-accent, #1d4ed8));"
                    :title="nowPlaying.title"
                  >
                    {{ nowPlaying.title }}
                  </div>
                  <div class="mt-0.5 truncate text-xs opacity-75">
                    {{ nowPlaying.artist }}
                  </div>
                  <div class="mt-1.5 flex items-center gap-2">
                    <div
                      class="h-1 flex-1 overflow-hidden rounded-full"
                      style="background: var(--t-border, #d1d5db);"
                    >
                      <div
                        class="h-full rounded-full transition-all duration-300"
                        :style="{
                          width: `${nowPlayingProgress}%`,
                          background: 'var(--t-accent, #2563eb)',
                        }"
                      />
                    </div>
                    <span class="shrink-0 font-mono text-[10px] tabular-nums opacity-70">
                      {{ formatTrackDuration(currentTime) }} / {{ formatTrackDuration(nowPlaying.duration) }}
                    </span>
                  </div>
                </div>
              </div>
            </div>
          </section>

          <!-- Loading state -->
          <div
            v-if="loading && !tracks.length"
            class="flex flex-col items-center justify-center gap-2 py-16 text-sm opacity-65"
          >
            <Loader2 :size="22" class="animate-spin" />
            <span>{{ bi('加载队列中...', 'Loading queue...') }}</span>
          </div>

          <!-- Empty state -->
          <div
            v-else-if="!tracks.length"
            class="flex flex-col items-center justify-center gap-2 rounded-2xl border border-dashed py-14 text-center"
            style="border-color: var(--t-border, #e5e7eb); color: var(--t-muted, #6b7280);"
          >
            <Music :size="26" class="opacity-45" />
            <div class="text-sm font-medium">{{ bi('当前播放队列为空', 'Queue is empty') }}</div>
            <div class="text-xs opacity-75">
              {{ bi('按 Ctrl+K 或前往搜索页添加歌曲', 'Press Ctrl+K or visit Search to queue tracks') }}
            </div>
          </div>

          <!-- Upcoming list -->
          <section v-else class="space-y-2">
            <div class="flex items-center justify-between">
              <span
                class="text-[11px] font-semibold uppercase tracking-wider"
                style="color: var(--t-muted, #6b7280);"
              >
                {{ bi('接下来播放', 'Up Next') }} ({{ upcomingTracks.length }})
              </span>
            </div>

            <div
              v-if="!upcomingTracks.length"
              class="rounded-xl border border-dashed px-4 py-6 text-center text-xs opacity-65"
              style="border-color: var(--t-border, #e5e7eb);"
            >
              {{ bi('后面暂无待播曲目', 'No more tracks queued after this one') }}
            </div>

            <ul v-else class="space-y-1.5">
              <li
                v-for="(track, idx) in upcomingTracks"
                :key="track.id"
                class="queue-row group flex items-center gap-2.5 rounded-xl border px-2.5 py-2 transition-colors"
                style="border-color: var(--t-border, #e5e7eb);"
              >
                <span class="w-4 shrink-0 text-center font-mono text-[11px] tabular-nums opacity-45">
                  {{ idx + 1 }}
                </span>

                <div
                  class="relative h-10 w-10 shrink-0 overflow-hidden rounded-lg"
                  style="background: var(--t-subtle, #eef1f6);"
                >
                  <img
                    v-if="track.artwork"
                    referrerpolicy="no-referrer"
                    :src="artworkUrl(track.artwork)"
                    :alt="track.title"
                    class="h-full w-full object-cover"
                  />
                  <div v-else class="flex h-full w-full items-center justify-center opacity-55">
                    <Music :size="15" />
                  </div>
                  <button
                    type="button"
                    class="absolute inset-0 flex items-center justify-center bg-black/45 text-white opacity-0 transition-opacity group-hover:opacity-100"
                    :title="bi('立即播放', 'Play Now')"
                    :aria-label="bi(`立即播放 ${track.title}`, `Play ${track.title} now`)"
                    @click="playTrack(track)"
                  >
                    <Play :size="14" fill="currentColor" />
                  </button>
                </div>

                <div class="min-w-0 flex-1">
                  <div class="truncate text-sm font-medium leading-tight" :title="track.title">
                    {{ track.title }}
                  </div>
                  <div class="mt-0.5 flex items-center gap-1.5 text-xs opacity-65">
                    <span class="truncate">{{ track.artist || bi('未知歌手', 'Unknown Artist') }}</span>
                    <span v-if="trackDurationSeconds(track)" class="shrink-0 font-mono text-[11px] tabular-nums opacity-80">
                      · {{ formatTrackDuration(trackDurationSeconds(track)) }}
                    </span>
                  </div>
                </div>

                <div class="flex shrink-0 items-center gap-0.5">
                  <button
                    type="button"
                    class="queue-action-btn"
                    :disabled="Boolean(actionBusy)"
                    :title="bi('立即播放', 'Play Now')"
                    :aria-label="bi(`立即播放 ${track.title}`, `Play ${track.title} now`)"
                    @click="playTrack(track)"
                  >
                    <Loader2 v-if="actionBusy === `play:${track.id}`" :size="14" class="animate-spin" />
                    <Play v-else :size="14" />
                  </button>

                  <button
                    type="button"
                    class="queue-action-btn"
                    :disabled="Boolean(actionBusy) || isAlreadyNext(track.id)"
                    :title="bi('移至下一首播放', 'Move to Play Next')"
                    :aria-label="bi(`将 ${track.title} 移至下一首`, `Move ${track.title} to next`)"
                    @click="moveToNext(track)"
                  >
                    <Loader2 v-if="actionBusy === `next:${track.id}`" :size="14" class="animate-spin" />
                    <ArrowUpToLine v-else :size="14" />
                  </button>

                  <button
                    type="button"
                    class="queue-action-btn queue-action-btn--danger"
                    :disabled="Boolean(actionBusy)"
                    :title="bi('从队列移除', 'Remove from Queue')"
                    :aria-label="bi(`移除 ${track.title}`, `Remove ${track.title}`)"
                    @click="removeTrack(track)"
                  >
                    <Loader2 v-if="actionBusy === `remove:${track.id}`" :size="14" class="animate-spin" />
                    <Trash2 v-else :size="14" />
                  </button>
                </div>
              </li>
            </ul>

            <!-- Earlier tracks in queue (when playing mid-queue) -->
            <div v-if="earlierTracks.length" class="space-y-1.5 pt-3">
              <div
                class="text-[11px] font-semibold uppercase tracking-wider"
                style="color: var(--t-muted, #6b7280);"
              >
                {{ bi('队列前序', 'Earlier in Queue') }} ({{ earlierTracks.length }})
              </div>
              <ul class="space-y-1.5 opacity-80">
                <li
                  v-for="track in earlierTracks"
                  :key="track.id"
                  class="queue-row group flex items-center gap-2.5 rounded-xl border px-2.5 py-2 transition-colors"
                  style="border-color: var(--t-border, #e5e7eb);"
                >
                  <div
                    class="relative h-9 w-9 shrink-0 overflow-hidden rounded-lg"
                    style="background: var(--t-subtle, #eef1f6);"
                  >
                    <img
                      v-if="track.artwork"
                      referrerpolicy="no-referrer"
                      :src="artworkUrl(track.artwork)"
                      :alt="track.title"
                      class="h-full w-full object-cover"
                    />
                    <div v-else class="flex h-full w-full items-center justify-center opacity-55">
                      <Music :size="14" />
                    </div>
                  </div>
                  <div class="min-w-0 flex-1">
                    <div class="truncate text-sm font-medium leading-tight" :title="track.title">
                      {{ track.title }}
                    </div>
                    <div class="mt-0.5 truncate text-xs opacity-65">
                      {{ track.artist || bi('未知歌手', 'Unknown Artist') }}
                      <span v-if="trackDurationSeconds(track)" class="font-mono text-[11px] tabular-nums">
                        · {{ formatTrackDuration(trackDurationSeconds(track)) }}
                      </span>
                    </div>
                  </div>
                  <div class="flex shrink-0 items-center gap-0.5">
                    <button
                      type="button"
                      class="queue-action-btn"
                      :disabled="Boolean(actionBusy)"
                      :title="bi('立即播放', 'Play Now')"
                      @click="playTrack(track)"
                    >
                      <Play :size="14" />
                    </button>
                    <button
                      type="button"
                      class="queue-action-btn"
                      :disabled="Boolean(actionBusy)"
                      :title="bi('移至下一首播放', 'Move to Play Next')"
                      @click="moveToNext(track)"
                    >
                      <ArrowUpToLine :size="14" />
                    </button>
                    <button
                      type="button"
                      class="queue-action-btn queue-action-btn--danger"
                      :disabled="Boolean(actionBusy)"
                      :title="bi('从队列移除', 'Remove from Queue')"
                      @click="removeTrack(track)"
                    >
                      <Trash2 :size="14" />
                    </button>
                  </div>
                </li>
              </ul>
            </div>
          </section>
        </div>
      </aside>
    </Transition>
  </Teleport>
</template>

<style scoped>
.queue-row:hover {
  background-color: var(--t-subtle, #f3f4f6);
}

.queue-action-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.75rem;
  height: 1.75rem;
  border-radius: 0.5rem;
  color: var(--t-muted, #6b7280);
  transition: background-color 140ms ease, color 140ms ease, opacity 140ms ease;
}

.queue-action-btn:hover:not(:disabled) {
  background-color: var(--t-panel, #ffffff);
  color: var(--t-accent, #2563eb);
}

.queue-action-btn--danger:hover:not(:disabled) {
  color: #ef4444;
}

.queue-action-btn:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}

.drawer-backdrop-enter-active,
.drawer-backdrop-leave-active {
  transition: opacity 200ms ease;
}
.drawer-backdrop-enter-from,
.drawer-backdrop-leave-to {
  opacity: 0;
}

.drawer-slide-enter-active,
.drawer-slide-leave-active {
  transition: transform 240ms cubic-bezier(0.22, 1, 0.36, 1);
}
.drawer-slide-enter-from,
.drawer-slide-leave-to {
  transform: translateX(100%);
}

@keyframes mini-eq {
  0%, 100% { height: 22%; }
  50% { height: 78%; }
}

.mini-eq-bar {
  height: 50%;
}
.mini-eq-bar-1 { animation: mini-eq 0.75s ease-in-out infinite; }
.mini-eq-bar-2 { animation: mini-eq 0.75s ease-in-out infinite 0.18s; }
.mini-eq-bar-3 { animation: mini-eq 0.75s ease-in-out infinite 0.36s; }
</style>

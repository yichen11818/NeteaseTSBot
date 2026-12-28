<template>
  <div class="theme-player-shell select-none fixed bottom-0 left-0 right-0 min-h-[5rem] bg-white/90 backdrop-blur-lg border-t border-gray-200 shadow-[0_-4px_20px_rgba(0,0,0,0.05)] z-50 transition-all duration-300">
    <!-- Progress Bar (Floating on top or integrated) -->
    <div 
      class="absolute -top-px left-0 right-0 h-[3px] bg-transparent group cursor-pointer"
      @click="handleProgressClick"
    >
      <div class="theme-progress-track absolute inset-0 bg-gray-200/50 group-hover:h-1.5 transition-all duration-200"></div>
      <div 
        class="absolute top-0 left-0 h-full bg-blue-600 group-hover:h-1.5 transition-all duration-200"
        :style="{ width: `${progressPercent}%` }"
      >
        <div class="absolute right-0 top-1/2 -translate-y-1/2 w-3 h-3 bg-white border border-gray-200 rounded-full shadow-md opacity-0 group-hover:opacity-100 transition-opacity transform translate-x-1/2 scale-0 group-hover:scale-100"></div>
      </div>
    </div>

    <div class="w-full px-4 sm:px-5 lg:px-6">
      <!-- Error display -->
      <div v-if="error" class="absolute bottom-full left-1/2 -translate-x-1/2 mb-4 px-4 py-2 bg-red-500 text-white rounded-lg text-sm shadow-lg animate-fade-in-up">
        {{ error }}
      </div>
      
      <div v-if="recovery.pending" role="status" aria-live="polite" class="mt-2 mb-1 flex flex-wrap items-center justify-between gap-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
        <span>{{ pendingRecoveryMessage }}</span>
        <button class="rounded border border-amber-300 px-2 py-1 hover:bg-amber-100" @click="stopRecovery">{{ bi('停止并取消重试', 'Stop & cancel retry') }}</button>
      </div>

      <!-- Main player content -->
      <div
        class="ts-player-row flex items-center justify-between gap-2 sm:gap-4 h-[79px]"
        @touchstart.passive="onPlayerTouchStart"
        @touchend.passive="onPlayerTouchEnd"
      >
        <!-- Track info -->
        <div class="flex items-center gap-3 min-w-0 flex-1 sm:basis-0">
          <button
            @click="openLyrics"
            class="relative w-10 h-10 sm:w-12 sm:h-12 rounded-lg flex-shrink-0 overflow-hidden group shadow-sm ring-1 ring-black/5"
            :title="bi('查看歌词', 'View lyrics')"
          >
            <img 
              v-if="currentTrack?.artwork" 
              referrerpolicy="no-referrer"
              :src="artworkUrl(currentTrack.artwork)"
              :alt="currentTrack.title"
              class="w-full h-full object-cover transition-transform duration-500 group-hover:scale-110"
            />
            <div v-else class="theme-accent-gradient w-full h-full flex items-center justify-center">
              <Music :size="18" class="opacity-85" />
            </div>
            
            <!-- Hover overlay -->
            <div class="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center backdrop-blur-[1px]">
              <Maximize2 :size="16" class="text-white drop-shadow-md" />
            </div>
          </button>
          
          <div class="min-w-0 flex-1 flex flex-col justify-center">
            <div class="font-semibold text-gray-900 truncate text-sm leading-tight hover:underline cursor-pointer" @click="openLyrics">
              {{ currentTrack?.title || bi('未播放', 'Not playing') }}
            </div>
            <div class="text-xs text-gray-500 truncate mt-0.5">
              {{ currentTrack?.artist || 'Ready to play' }}
            </div>
          </div>
          
          <button 
            @click="toggleLike"
            :class="[
              'p-2 rounded-full transition-all duration-200 hidden sm:block shrink-0',
              isLiked 
                ? 'text-red-500 hover:bg-red-50' 
                : 'text-gray-400 hover:text-gray-600 hover:bg-gray-100'
            ]"
            :disabled="!currentTrack"
          >
            <Heart :size="18" :fill="isLiked ? 'currentColor' : 'none'" />
          </button>
        </div>
        
        <!-- Player controls (Center) -->
        <div class="flex flex-col items-center justify-center gap-1 shrink-0">
          <div class="flex items-center gap-1.5 sm:gap-2.5">
            <button
              @click="cyclePlaybackMode"
              :class="[
                'inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2 py-2 transition-all duration-200 sm:px-2.5',
                playbackMode === 'list'
                  ? 'text-gray-500 hover:bg-gray-100 hover:text-gray-700'
                  : 'bg-blue-50 text-blue-600 hover:bg-blue-100'
              ]"
              :title="playbackModeTitle"
              :aria-label="bi('播放模式', 'Playback mode')"
            >
              <component :is="playbackModeIcon" :size="18" />
              <span class="hidden text-xs font-semibold xl:inline">{{ playbackModeLabel }}</span>
            </button>
            
            <button 
              @click="skipBackward"
              :aria-label="t('player.prev')"
              class="p-1.5 sm:p-2 text-gray-700 hover:text-blue-600 transition-colors hover:bg-gray-100 rounded-full"
            >
              <SkipBack :size="20" class="sm:w-[21px] sm:h-[21px]" fill="currentColor" />
            </button>
            
            <button 
              @click="togglePlayPause"
              :aria-label="playerState.isPlaying ? t('player.pause') : t('player.play')"
              class="theme-player-play-btn p-2 sm:p-2.5 bg-gray-900 hover:bg-gray-800 text-white rounded-full transition-all duration-200 shadow-md hover:shadow-lg hover:scale-105 active:scale-95 flex items-center justify-center w-10 h-10 sm:w-11 sm:h-11"
            >
              <Play v-if="!playerState.isPlaying" :size="18" class="sm:w-5 sm:h-5 ml-0.5" fill="currentColor" />
              <Pause v-else :size="18" class="sm:w-5 sm:h-5" fill="currentColor" />
            </button>
            
            <button 
              @click="skipForward"
              :aria-label="t('player.next')"
              class="p-1.5 sm:p-2 text-gray-700 hover:text-blue-600 transition-colors hover:bg-gray-100 rounded-full"
            >
              <SkipForward :size="20" class="sm:w-[21px] sm:h-[21px]" fill="currentColor" />
            </button>
          </div>
        </div>
        
        <!-- Volume and additional controls (Right) -->
        <div class="flex items-center gap-2 xl:gap-3 justify-end flex-none sm:flex-1 sm:basis-0 min-w-0 relative">
          <span class="text-xs text-gray-400 font-mono hidden lg:inline-block whitespace-nowrap tabular-nums shrink-0">
            {{ formattedCurrentTime }} / {{ formattedDuration }}
          </span>
          <div class="items-center gap-2 group/volume hidden sm:flex">
            <button 
              @click="toggleMute"
              :aria-label="bi('静音切换', 'Toggle mute')"
              class="p-1.5 text-gray-500 hover:text-gray-800 transition-colors"
            >
              <VolumeX v-if="playerState.isMuted || playerState.volume === 0" :size="19" />
              <Volume2 v-else :size="19" />
            </button>

            <div class="hidden md:flex items-center gap-2">
              <div
                class="volume-track relative h-4 w-20 xl:w-24 cursor-pointer rounded-full transition-shadow"
                @wheel.prevent="adjustVolumeByWheel"
                @mouseleave="resetVolumeWheel"
              >
                <div class="theme-volume-fill absolute inset-x-0 top-1/2 h-1.5 -translate-y-1/2 overflow-hidden rounded-full">
                  <div
                    class="theme-volume-unfilled absolute inset-y-0 right-0"
                    :style="{ left: `${volumePercent}%` }"
                  ></div>
                </div>
                <span
                  class="theme-volume-thumb pointer-events-none absolute top-1/2 z-10 h-3 w-3 -translate-y-1/2 rounded-full shadow"
                  :style="{ left: volumeThumbLeft }"
                ></span>
                <input
                  type="range"
                  min="0"
                  max="100"
                  :value="volumePercent"
                  @input="setVolume(($event.target as HTMLInputElement).valueAsNumber)"
                  class="absolute inset-0 z-20 h-full w-full cursor-pointer opacity-0"
                  :aria-label="bi('音量', 'Volume')"
                  @focus="volumeFocused = true"
                  @blur="volumeFocused = false"
                />
              </div>
              <span
                class="hidden lg:inline-block w-9 text-right font-mono text-xs tabular-nums transition-opacity duration-200"
                :class="volumeInteracting ? 'text-gray-700 opacity-100' : 'text-gray-500 opacity-60'"
              >
                {{ displayVolume }}%
              </span>
            </div>
          </div>
          
          <SleepTimerPopover class="hidden sm:inline-flex shrink-0" />

          <button
            type="button"
            class="relative p-2 text-gray-500 hover:text-gray-900 transition-all rounded-lg shrink-0"
            :class="[
              props.queueDrawerOpen ? 'text-blue-600 bg-blue-50/70' : '',
              queuePulseActive ? 'ts-queue-btn-pulse' : '',
            ]"
            :title="t('nav.queueDrawer')"
            :aria-label="t('nav.queueDrawer')"
            :aria-expanded="props.queueDrawerOpen ? 'true' : 'false'"
            @click="emit('open-queue-drawer')"
          >
            <ListMusic :size="19" />
            <Transition name="queue-badge-float">
              <span
                v-if="queueBumpLabel"
                class="pointer-events-none absolute -top-2 -right-1.5 rounded-full bg-emerald-600 px-1.5 py-0.5 text-[10px] font-bold leading-none text-white shadow-md tabular-nums"
                :class="queueBadgePopping ? 'ts-queue-badge-pop' : ''"
              >
                {{ queueBumpLabel }}
              </span>
            </Transition>
          </button>

          <button
            v-if="canUseEffects"
            class="p-2 text-gray-500 hover:text-gray-900 transition-colors border-l border-gray-200 pl-3 ml-0.5 shrink-0"
            :class="showFxPanel ? 'text-blue-600' : ''"
            :title="t('player.fx')"
            @click="showFxPanel = !showFxPanel"
          >
            <MoreHorizontal :size="20" />
          </button>

          
        </div>
      </div>
    </div>
  </div>

  <Teleport to="body">
    <div
      v-if="showFxPanel"
      class="fixed inset-0 z-[65]"
      aria-hidden="true"
      @click="showFxPanel = false"
    />
    <Transition name="studio-drawer">
      <div
        v-if="showFxPanel"
        class="ts-fx-drawer studio-drawer-scroll fixed bottom-[5.25rem] right-3 z-[70] max-h-[min(calc(100dvh-6rem),540px)] w-[min(352px,calc(100vw-1.5rem))] overflow-y-auto rounded-2xl shadow-2xl sm:right-5"
      >
        <AudioEffectsCard
          compact
          closable
          surface="console"
          @close="showFxPanel = false"
        />
      </div>
    </Transition>
  </Teleport>
</template>

<script setup lang="ts">
import { artworkUrl } from '../utils/artwork'
import { ref, onMounted, computed, onUnmounted } from 'vue'
import { useRouter } from 'vue-router'
import { 
  Play, 
  Pause, 
  SkipBack, 
  SkipForward, 
  Volume2, 
  VolumeX, 
  Repeat, 
  Repeat1,
  Shuffle,
  ListMusic,
  Music,
  Heart,
  MoreHorizontal,
  Maximize2,
} from 'lucide-vue-next'
import { apiGet, apiPost, apiPut } from '../api'
import { recoveryMessage, type PlaybackRecoveryStatus } from '../utils/playbackRecovery'
import { shouldAcceptPolledVolume } from '../utils/volumeSync'
import AudioEffectsCard from './AudioEffectsCard.vue'
import SleepTimerPopover from './SleepTimerPopover.vue'
import { onRealtimeEvent, useRealtimeEvents } from '../composables/useRealtimeEvents'
import { emitActionFeedback, onActionFeedback } from '../composables/useActionFeedback'
import { buildTrackFavoritePayload, isFavoriteSong, parseTrackRef, toggleFavoriteSong } from '../utils/favorites'
import { useI18n } from '../i18n'

const props = withDefaults(defineProps<{ queueDrawerOpen?: boolean }>(), {
  queueDrawerOpen: false,
})
const emit = defineEmits<{ (e: 'open-queue-drawer'): void }>()

const router = useRouter()
const { t, bi, isEn } = useI18n()
const { sseConnected } = useRealtimeEvents()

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
}

type TrackRefMeta = Pick<
  Track,
  'track_id' | 'source' | 'song_id' | 'song_mid' | 'video_id' | 'item_id' | 'webpage_url' | 'source_url' | 'path'
>

function hasCanonicalTrackRef(meta: TrackRefMeta | null | undefined): boolean {
  return Boolean(meta?.track_id && meta.track_id.includes(':'))
}

function needsReplayMetaHydration(meta: TrackRefMeta | null | undefined): boolean {
  if (!meta) return false
  if (meta.source === 'ytdlp') return !meta.webpage_url && !meta.source_url
  if (meta.source === 'url') return !meta.source_url && !meta.webpage_url
  if (meta.source === 'local') return !meta.path && !meta.source_url
  return false
}

function extractStatusTrackMeta(state: any): TrackRefMeta {
  const rawRef = String(
    state?.source_track_id
    || state?.track_ref
    || (typeof state?.track_id === 'string' && state.track_id.includes(':') ? state.track_id : '')
    || '',
  ).trim()
  const parsed = parseTrackRef(rawRef)
  const source = String(state?.source || parsed.source || '').trim().toLowerCase() || undefined
  const explicitSourceUrl = String(state?.source_url || '').trim()
  const playingSourceUrl = String(state?.now_playing_source_url || '').trim()
  const explicitWebpageUrl = String(state?.webpage_url || '').trim()
  const webpageUrl = explicitWebpageUrl || (source === 'url' ? (explicitSourceUrl || playingSourceUrl) : '')
  const sourceUrl = source === 'ytdlp'
    ? (explicitSourceUrl || explicitWebpageUrl)
    : (source === 'url' || source === 'local')
      ? (explicitSourceUrl || playingSourceUrl)
      : ''
  const path = source === 'local'
    ? String(state?.path || explicitSourceUrl || playingSourceUrl || '').trim()
    : ''
  return {
    track_id: parsed.track_id || rawRef || undefined,
    source,
    song_id: state?.song_id || parsed.song_id,
    song_mid: state?.song_mid || parsed.song_mid,
    video_id: source === 'bilibili' ? (state?.video_id || parsed.video_id) : undefined,
    item_id: state?.item_id || parsed.item_id,
    webpage_url: webpageUrl || undefined,
    source_url: sourceUrl || undefined,
    path: path || undefined,
  }
}

function openLyrics() {
  void router.push('/lyrics')
}

interface PlayerState {
  isPlaying: boolean
  currentTime: number
  duration: number
  volume: number
  isMuted: boolean
  isShuffled: boolean
  repeatMode: 'none' | 'once' | 'one' | 'all'
}

type PlaybackMode = 'list' | 'shuffle' | 'repeat_all' | 'repeat_one'

const currentTrack = ref<Track | null>(null)
const playerState = ref<PlayerState>({
  isPlaying: false,
  currentTime: 0,
  duration: 0,
  volume: 100,
  isMuted: false,
  isShuffled: false,
  repeatMode: 'none'
})

const error = ref('')
const recovery = ref<PlaybackRecoveryStatus>({ pending: false })
const recoveryUpdatedAt = ref(Date.now())
const pendingRecoveryMessage = computed(() => {
  const status = recovery.value
  if (!status.pending) return ''
  if (!isEn.value) return recoveryMessage(status, recoveryUpdatedAt.value)
  const target = status.target_id ? `Track #${status.target_id}` : 'Queue'
  const seconds = Math.max(0, Math.ceil((status.next_retry_at ?? recoveryUpdatedAt.value / 1000) - recoveryUpdatedAt.value / 1000))
  const reasons: Record<string, string> = {
    network_timeout: 'Network timeout',
    network_error: 'Network error',
    rate_limited: 'Rate limited',
    upstream_unavailable: 'Source unavailable',
    upstream_risk: 'Platform restriction',
  }
  const reason = reasons[status.last_reason ?? '']
  const suffix = reason ? ` · ${reason}` : ''
  if (status.phase === 'cooldown') return `${target} temporarily unavailable; retrying after ${seconds}s cooldown${suffix}`
  if (status.phase === 'starting') return `Preparing to resume ${target}${suffix}`
  return `Retrying ${target} in ${seconds}s (${status.attempt ?? 0}/${status.retry_count ?? 0})${suffix}`
})

async function stopRecovery() {
  try {
    await apiPost('/voice/stop', {})
    await loadPlayerState()
  } catch (e: any) {
    error.value = e.message || bi('停止失败', 'Failed to stop')
  }
}
const isLiked = ref(false)
let resolvedQueueRowId = 0
let attemptedQueueRowId = 0
let resolvedQueueMeta: TrackRefMeta | null = null
let queueMetaReqToken = 0
let queueMetaRequest: { rowId: number; token: number; promise: Promise<TrackRefMeta | null> } | null = null
let timer: number | null = null
let pollInterval = 1000 // Dynamic polling interval
let lastUpdateTime = 0
let volumeWheelRemainder = 0
let volumeCommitTimer: number | null = null
let pendingVolume: number | null = null
let volumeRequestInFlight = false
let volumeAuthoritativeUntil = 0

// Computed properties
const formattedCurrentTime = computed(() => formatTime(playerState.value.currentTime))
const formattedDuration = computed(() => formatTime(playerState.value.duration))
const showFxPanel = ref(false)
const effectsAdminOnly = ref(false)
const isAdmin = ref(false)
const canUseEffects = computed(() => !effectsAdminOnly.value || isAdmin.value)

async function loadEffectsAccess() {
  try {
    const config = await apiGet<{ audio_fx_admin_only?: boolean }>('/config/public')
    effectsAdminOnly.value = Boolean(config?.audio_fx_admin_only ?? false)
  } catch {
    effectsAdminOnly.value = false
  }
  if (!effectsAdminOnly.value) return
  try {
    const status = await apiGet<{ authenticated?: boolean }>('/auth/status')
    isAdmin.value = Boolean(status?.authenticated ?? false)
  } catch {
    isAdmin.value = false
  }
  if (!canUseEffects.value) showFxPanel.value = false
}
const volumeFocused = ref(false)
const volumeInteracting = ref(false)
const displayVolume = ref(Math.round(playerState.value.volume))
let volumeTweenFrame = 0

/** Roll the readout toward the target; only user adjustments animate. */
function tweenVolumeTo(target: number) {
  const start = displayVolume.value
  if (start === target) return
  cancelAnimationFrame(volumeTweenFrame)
  const began = performance.now()
  const distance = target - start
  const step = (now: number) => {
    const progress = Math.min(1, (now - began) / 160)
    const eased = 1 - Math.pow(1 - progress, 3)
    displayVolume.value = Math.round(start + distance * eased)
    if (progress < 1) volumeTweenFrame = requestAnimationFrame(step)
  }
  volumeTweenFrame = requestAnimationFrame(step)
}
let volumeInteractTimer: number | null = null

function markVolumeInteracting() {
  volumeInteracting.value = true
  if (volumeInteractTimer) window.clearTimeout(volumeInteractTimer)
  volumeInteractTimer = window.setTimeout(() => {
    volumeInteracting.value = false
    volumeInteractTimer = null
  }, 1200)
}
const lastAudibleVolume = ref(100)
const volumePercent = computed(() => {
  if (playerState.value.isMuted) return 0
  return Math.min(100, Math.max(0, Math.round(playerState.value.volume)))
})
const volumeThumbLeft = computed(() => `clamp(0px, calc(${volumePercent.value}% - 6px), calc(100% - 12px))`)
const progressPercent = computed(() => {
  if (playerState.value.duration === 0) return 0
  return (playerState.value.currentTime / playerState.value.duration) * 100
})
const playbackMode = computed<PlaybackMode>(() => {
  if (playerState.value.repeatMode === 'one') return 'repeat_one'
  if (playerState.value.isShuffled) return 'shuffle'
  if (playerState.value.repeatMode === 'all') return 'repeat_all'
  return 'list'
})
const playbackModeLabel = computed(() => {
  switch (playbackMode.value) {
    case 'shuffle':
      return playerState.value.repeatMode === 'all' ? bi('随机循环', 'Shuffle loop') : t('player.modeShuffle')
    case 'repeat_all':
      return t('player.modeRepeatAll')
    case 'repeat_one':
      return t('player.modeRepeatOne')
    default:
      return t('player.modeOrder')
  }
})
const playbackModeTitle = computed(() =>
  bi(`播放模式：${playbackModeLabel.value}，点击切换`, `Playback mode: ${playbackModeLabel.value} (click to switch)`),
)
const playbackModeIcon = computed(() => {
  switch (playbackMode.value) {
    case 'shuffle':
      return Shuffle
    case 'repeat_all':
      return Repeat
    case 'repeat_one':
      return Repeat1
    default:
      return ListMusic
  }
})
const playbackModeOptions = computed<{ value: PlaybackMode; label: string; icon: unknown }[]>(() => [
  { value: 'list', label: t('player.modeOrder'), icon: ListMusic },
  { value: 'shuffle', label: t('player.modeShuffle'), icon: Shuffle },
  { value: 'repeat_all', label: t('player.modeRepeatAll'), icon: Repeat },
  { value: 'repeat_one', label: t('player.modeRepeatOne'), icon: Repeat1 },
])

// Format time in MM:SS format
function formatTime(seconds: number): string {
  if (!seconds || isNaN(seconds)) return '0:00'
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

// Player controls
async function togglePlayPause() {
  try {
    if (playerState.value.isPlaying) {
      await apiPost('/voice/pause', {})
    } else {
      await apiPost('/voice/play', {})
    }
    await loadPlayerState()
  } catch (e: any) {
    error.value = String(e?.message ?? e)
    setTimeout(() => error.value = '', 3000)
  }
}

function showError(msg: string) {
  error.value = msg
  setTimeout(() => error.value = '', 3000)
}

async function skipForward() {
  try {
    await apiPost('/voice/next', {})
    await loadPlayerState()
  } catch (e: any) {
    error.value = String(e?.message ?? e)
    setTimeout(() => error.value = '', 3000)
  }
}

async function skipBackward() {
  try {
    await apiPost('/voice/previous', {})
    await loadPlayerState()
  } catch (e: any) {
    error.value = String(e?.message ?? e)
    setTimeout(() => error.value = '', 3000)
  }
}

function setVolume(volume: number) {
  const nextVolume = Math.min(100, Math.max(0, Math.round(volume)))
  if (playerState.value.isMuted && nextVolume > 0) {
    playerState.value.isMuted = false
  }
  playerState.value.volume = nextVolume
  tweenVolumeTo(nextVolume)
  pendingVolume = nextVolume
  volumeAuthoritativeUntil = Date.now() + 1000
  markVolumeInteracting()
  scheduleVolumeCommit()
}

function scheduleVolumeCommit() {
  if (volumeCommitTimer) {
    window.clearTimeout(volumeCommitTimer)
  }
  volumeCommitTimer = window.setTimeout(() => {
    volumeCommitTimer = null
    void commitVolume()
  }, 80)
}

async function commitVolume() {
  if (volumeRequestInFlight || pendingVolume === null) return

  const committedVolume = pendingVolume
  pendingVolume = null
  volumeRequestInFlight = true
  try {
    await apiPut('/voice/volume', { volume_percent: committedVolume })
  } catch {
    // Keep the local value responsive; the next poll reconciles server state.
  } finally {
    volumeRequestInFlight = false
    volumeAuthoritativeUntil = Math.max(volumeAuthoritativeUntil, Date.now() + 500)
    if (pendingVolume !== null) {
      scheduleVolumeCommit()
    }
  }
}

function adjustVolumeByWheel(event: WheelEvent) {
  const lineHeight = 40
  const pageHeight = typeof window === "undefined" ? 800 : window.innerHeight
  const distance =
    event.deltaMode === WheelEvent.DOM_DELTA_LINE
      ? event.deltaY * lineHeight
      : event.deltaMode === WheelEvent.DOM_DELTA_PAGE
        ? event.deltaY * pageHeight
        : event.deltaY

  volumeWheelRemainder += distance
  const steps = Math.trunc(volumeWheelRemainder / 80)
  if (steps === 0) return

  volumeWheelRemainder -= steps * 80
  setVolume(playerState.value.volume - steps * 2)
}

function resetVolumeWheel() {
  volumeWheelRemainder = 0
}

async function toggleMute() {
  try {
    if (volumeCommitTimer) {
      window.clearTimeout(volumeCommitTimer)
      volumeCommitTimer = null
      pendingVolume = null
    }
    // A volume PUT already on the wire would otherwise land after the mute and
    // undo it; wait for it, bounded so a hung request cannot block the button.
    const deadline = Date.now() + 1000
    while (volumeRequestInFlight && Date.now() < deadline) {
      await new Promise((resolve) => setTimeout(resolve, 20))
    }
    volumeAuthoritativeUntil = Date.now() + 1000
    markVolumeInteracting()
    const wasMuted = playerState.value.isMuted
    if (!wasMuted) {
      // Polling writes the server's 0 back into playerState.volume, so the level
      // to restore has to live somewhere the poll cannot touch.
      lastAudibleVolume.value = playerState.value.volume || 50
    }
    const newVolume = wasMuted ? lastAudibleVolume.value : 0
    playerState.value.isMuted = !wasMuted
    tweenVolumeTo(playerState.value.isMuted ? 0 : newVolume)
    await apiPut('/voice/volume', { volume_percent: newVolume })
  } catch (e: any) {
    error.value = String(e?.message ?? e)
    setTimeout(() => error.value = '', 3000)
  }
}

async function seekTo(percent: number) {
  try {
    const seekTime = (percent / 100) * playerState.value.duration
    await apiPost('/voice/seek', { time: seekTime })
    playerState.value.currentTime = seekTime
  } catch (e: any) {
    error.value = String(e?.message ?? e)
    setTimeout(() => error.value = '', 3000)
  }
}

async function setShuffleEnabled(enabled: boolean) {
  await apiPost('/voice/shuffle', { enabled })
}

async function setRepeatMode(mode: PlayerState['repeatMode']) {
  await apiPost('/voice/repeat', { mode })
}

async function cyclePlaybackMode() {
  const modes = playbackModeOptions.value.map((option) => option.value)
  const index = modes.indexOf(playbackMode.value)
  await setPlaybackMode(modes[(index + 1) % modes.length])
}

async function setPlaybackMode(mode: PlaybackMode) {
  const nextShuffle = mode === 'shuffle'
  // Ordinary players keep the queue when playback ends; only an explicit
  // "none" (set through the API) consumes entries.
  const nextRepeatMode: PlayerState['repeatMode'] =
    mode === 'repeat_all' ? 'all' : mode === 'repeat_one' ? 'one' : 'once'

  const previousShuffle = playerState.value.isShuffled
  const previousRepeatMode = playerState.value.repeatMode

  playerState.value.isShuffled = nextShuffle
  playerState.value.repeatMode = nextRepeatMode

  try {
    if (previousShuffle !== nextShuffle) {
      await setShuffleEnabled(nextShuffle)
    }
    if (previousRepeatMode !== nextRepeatMode) {
      await setRepeatMode(nextRepeatMode)
    }
  } catch (e: any) {
    playerState.value.isShuffled = previousShuffle
    playerState.value.repeatMode = previousRepeatMode
    error.value = String(e?.message ?? e)
    setTimeout(() => error.value = '', 3000)
  }
}

async function resolveQueueTrackMeta(queueRowId: number, force = false): Promise<TrackRefMeta | null> {
  if (!queueRowId) return null
  if (!force && resolvedQueueRowId === queueRowId && hasCanonicalTrackRef(resolvedQueueMeta)) {
    return resolvedQueueMeta
  }
  if (!force && attemptedQueueRowId === queueRowId) {
    return resolvedQueueRowId === queueRowId ? resolvedQueueMeta : null
  }
  if (queueMetaRequest && queueMetaRequest.rowId === queueRowId) {
    return await queueMetaRequest.promise
  }

  attemptedQueueRowId = queueRowId
  const token = ++queueMetaReqToken
  const promise = (async (): Promise<TrackRefMeta | null> => {
    try {
      const list = await apiGet<any[]>('/queue')
      if (currentTrack.value?.id !== queueRowId) return null
      const match = Array.isArray(list) ? list.find((item) => Number(item?.id) === queueRowId) : null
      if (!match) return null
      const parsed = parseTrackRef(match.track_id)
      const source = String(match.source || parsed.source || '').trim().toLowerCase() || undefined
      const rawSourceUrl = String(match.source_url || '').trim()
      const isUrlLike = source === 'ytdlp' || source === 'url'
      const isLocal = source === 'local'
      const meta: TrackRefMeta = {
        track_id: parsed.track_id || (match.track_id ? String(match.track_id).trim() : undefined),
        source,
        song_id: match.song_id || parsed.song_id,
        song_mid: match.song_mid || parsed.song_mid,
        video_id: source === 'bilibili' ? (match.video_id || parsed.video_id) : undefined,
        item_id: match.item_id || parsed.item_id,
        webpage_url: match.webpage_url || (isUrlLike && rawSourceUrl ? rawSourceUrl : undefined),
        source_url: (isUrlLike || isLocal) && rawSourceUrl ? rawSourceUrl : undefined,
        path: isLocal ? (match.path || rawSourceUrl || undefined) : undefined,
      }
      if (currentTrack.value?.id !== queueRowId) return null
      if (hasCanonicalTrackRef(meta)) {
        resolvedQueueRowId = queueRowId
        resolvedQueueMeta = meta
        currentTrack.value = { ...currentTrack.value, ...meta }
        isLiked.value = isFavoriteSong(buildTrackFavoritePayload(currentTrack.value))
        return meta
      }
      return null
    } catch {
      return null
    } finally {
      if (queueMetaRequest?.token === token) {
        queueMetaRequest = null
      }
    }
  })()

  queueMetaRequest = { rowId: queueRowId, token, promise }
  return await promise
}

async function toggleLike() {
  if (!currentTrack.value) return
  const targetRowId = currentTrack.value.id
  if (targetRowId && (!hasCanonicalTrackRef(currentTrack.value) || needsReplayMetaHydration(currentTrack.value))) {
    const meta = await resolveQueueTrackMeta(targetRowId, true)
    if (!currentTrack.value || currentTrack.value.id !== targetRowId) return
    if (meta) {
      currentTrack.value = { ...currentTrack.value, ...meta }
    }
  }
  const track = currentTrack.value
  if (!track || track.id !== targetRowId) return
  if (!hasCanonicalTrackRef(track)) {
    showError(bi('曲目信息尚未同步完成，暂时无法收藏', 'Track metadata is not ready yet; cannot bookmark'))
    return
  }
  const liked = toggleFavoriteSong(
    buildTrackFavoritePayload({
      ...track,
      dt: playerState.value.duration > 0 ? Math.round(playerState.value.duration * 1000) : undefined,
    }),
  )
  isLiked.value = liked
  emitActionFeedback({
    action: liked ? 'bookmark' : 'unbookmark',
    title: track.title,
    message: liked
      ? bi(`已收藏「${track.title}」`, `Bookmarked "${track.title}"`)
      : bi(`已取消收藏「${track.title}」`, `Removed "${track.title}" from bookmarks`),
    toastType: liked ? 'success' : 'info',
  })
}

// Load current player state with adaptive polling
async function loadPlayerState() {
  try {
    const state = await apiGet<any>('/voice/status')
    recovery.value = state.recovery ?? { pending: false }
    recoveryUpdatedAt.value = Date.now()
    
    const wasPlaying = playerState.value.isPlaying
    const previousTrackId = currentTrack.value?.id
    
    playerState.value.isPlaying = state.state === 'playing'
    if (shouldAcceptPolledVolume({
      hasPendingValue: pendingVolume !== null,
      hasScheduledCommit: volumeCommitTimer !== null,
      requestInFlight: volumeRequestInFlight,
      authoritativeUntil: volumeAuthoritativeUntil,
    })) {
      playerState.value.volume = Number(state.volume_percent ?? 100)
      cancelAnimationFrame(volumeTweenFrame)
      displayVolume.value = Math.round(playerState.value.volume)
    }
    playerState.value.currentTime = Number(state.current_time ?? 0)
    playerState.value.duration = Number(state.duration ?? 0)
    playerState.value.isShuffled = Boolean(state.is_shuffled ?? false)
    playerState.value.repeatMode = state.repeat_mode ?? 'none'
    
    // Check if track changed to update local like status
    const nextTrackId = Number(state.track_id || 0)
    if (nextTrackId && state.now_playing_title) {
      const directMeta = extractStatusTrackMeta(state)
      if (hasCanonicalTrackRef(directMeta)) {
        const prevSameRow = resolvedQueueRowId === nextTrackId ? resolvedQueueMeta : null
        const mergedMeta: TrackRefMeta = {
          ...(prevSameRow || {}),
          ...directMeta,
          webpage_url: directMeta.webpage_url || prevSameRow?.webpage_url,
          source_url: directMeta.source_url || prevSameRow?.source_url,
          path: directMeta.path || prevSameRow?.path,
        }
        resolvedQueueRowId = nextTrackId
        attemptedQueueRowId = nextTrackId
        resolvedQueueMeta = mergedMeta
      } else if (resolvedQueueRowId !== nextTrackId) {
        resolvedQueueRowId = 0
        resolvedQueueMeta = null
      }

      const activeMeta = resolvedQueueRowId === nextTrackId ? resolvedQueueMeta : null

      currentTrack.value = {
        id: nextTrackId,
        ...(activeMeta || {}),
        title: state.now_playing_title,
        artist: state.now_playing_artist || 'Unknown Artist',
        album: state.now_playing_album,
        artwork: state.artwork_url,
      }

      if (hasCanonicalTrackRef(currentTrack.value)) {
        isLiked.value = isFavoriteSong(buildTrackFavoritePayload(currentTrack.value))
      } else {
        isLiked.value = false
        void resolveQueueTrackMeta(nextTrackId)
      }
    } else {
      currentTrack.value = null
      isLiked.value = false
      resolvedQueueRowId = 0
      attemptedQueueRowId = 0
      resolvedQueueMeta = null
    }
    
    // Adaptive polling logic
    updatePollInterval(wasPlaying, previousTrackId, state)
    
  } catch (e: any) {
    // Don't show error for status poll
    // Increase poll interval on error to reduce load
    pollInterval = Math.min(pollInterval * 1.5, 5000)
  }
}

function updatePollInterval(wasPlaying: boolean, previousTrackId: number | undefined, state: any) {
  const now = Date.now()
  const isPlaying = state.state === 'playing'
  const trackChanged = state.track_id !== previousTrackId
  
  // Fast polling when playing or track just changed (relaxed to 3s heartbeat while SSE is live)
  if (state.recovery?.pending || isPlaying || trackChanged || (wasPlaying !== isPlaying)) {
    pollInterval = sseConnected.value ? 3000 : 1000
  }
  // Slower polling when paused/idle for more than 30 seconds
  else if (!isPlaying && (now - lastUpdateTime > 30000)) {
    pollInterval = sseConnected.value ? 6000 : 3000
  }
  // Medium polling when recently paused
  else if (!isPlaying) {
    pollInterval = sseConnected.value ? 4000 : 2000
  }
  
  lastUpdateTime = now
  
  // Restart timer with new interval if it changed
  if (timer) {
    clearInterval(timer)
    timer = window.setInterval(() => {
      void loadPlayerState()
    }, pollInterval)
  }
}

// Progress bar click handler
function handleProgressClick(event: MouseEvent) {
  const progressBar = event.currentTarget as HTMLElement
  const rect = progressBar.getBoundingClientRect()
  const percent = ((event.clientX - rect.left) / rect.width) * 100
  seekTo(percent)
}

// Mobile touch gestures: swipe up to expand fullscreen player, swipe left/right to skip
let touchStartX = 0
let touchStartY = 0
let touchStartTargetInteractive = false

function onPlayerTouchStart(e: TouchEvent) {
  const touch = e.touches[0]
  if (!touch) return
  touchStartX = touch.clientX
  touchStartY = touch.clientY
  const el = e.target as HTMLElement | null
  touchStartTargetInteractive = Boolean(el && el.closest('input[type="range"]'))
}

function onPlayerTouchEnd(e: TouchEvent) {
  if (touchStartTargetInteractive) return
  const touch = e.changedTouches[0]
  if (!touch) return
  const dx = touch.clientX - touchStartX
  const dy = touch.clientY - touchStartY
  if (dy < -48 && Math.abs(dy) > Math.abs(dx) * 1.25) {
    openLyrics()
    return
  }
  if (Math.abs(dx) > 64 && Math.abs(dx) > Math.abs(dy) * 1.5) {
    if (dx < 0) void skipForward()
    else void skipBackward()
  }
}

function handleGlobalPlayerCmd(e: Event) {
  const cmd = (e as CustomEvent<{ command?: string }>).detail?.command
  if (cmd === 'toggle-play') void togglePlayPause()
  else if (cmd === 'next') void skipForward()
  else if (cmd === 'toggle-mute') void toggleMute()
  else if (cmd === 'vol-up') setVolume(Math.min(100, volumePercent.value + 5))
  else if (cmd === 'vol-down') setVolume(Math.max(0, volumePercent.value - 5))
}

const queuePulseActive = ref(false)
const queueBumpCount = ref(0)
const queueBadgePopping = ref(false)
const queueBumpLabel = computed(() => (queueBumpCount.value > 0 ? `+${queueBumpCount.value}` : ''))
let queuePulseTimer: number | null = null
let queueBumpTimer: number | null = null
let queueBadgePopTimer: number | null = null
let unsubscribeQueueFeedback: (() => void) | null = null

function triggerQueueButtonFeedback(count = 1) {
  const n = Math.max(1, Math.round(Number(count) || 1))
  queueBumpCount.value += n
  queuePulseActive.value = false
  queueBadgePopping.value = false
  requestAnimationFrame(() => {
    queuePulseActive.value = true
    queueBadgePopping.value = true
  })
  if (queuePulseTimer !== null) window.clearTimeout(queuePulseTimer)
  queuePulseTimer = window.setTimeout(() => {
    queuePulseActive.value = false
    queuePulseTimer = null
  }, 520)
  if (queueBadgePopTimer !== null) window.clearTimeout(queueBadgePopTimer)
  queueBadgePopTimer = window.setTimeout(() => {
    queueBadgePopping.value = false
    queueBadgePopTimer = null
  }, 260)
  if (queueBumpTimer !== null) window.clearTimeout(queueBumpTimer)
  queueBumpTimer = window.setTimeout(() => {
    queueBumpCount.value = 0
    queueBumpTimer = null
  }, 1150)
}

onRealtimeEvent(['status', 'queue', 'fx'], () => {
  void loadPlayerState()
})

onMounted(() => {
  void loadPlayerState()
  void loadEffectsAccess()
  window.addEventListener('tsbot:player-cmd', handleGlobalPlayerCmd)
  unsubscribeQueueFeedback = onActionFeedback((detail) => {
    if (detail.action === 'queue') {
      triggerQueueButtonFeedback(detail.count ?? 1)
    }
  })
  timer = window.setInterval(() => {
    void loadPlayerState()
  }, pollInterval)
})

onUnmounted(() => {
  window.removeEventListener('tsbot:player-cmd', handleGlobalPlayerCmd)
  unsubscribeQueueFeedback?.()
  if (queuePulseTimer !== null) window.clearTimeout(queuePulseTimer)
  if (queueBumpTimer !== null) window.clearTimeout(queueBumpTimer)
  if (queueBadgePopTimer !== null) window.clearTimeout(queueBadgePopTimer)
  if (timer) {
    clearInterval(timer)
    timer = null
  }
  if (volumeCommitTimer) {
    window.clearTimeout(volumeCommitTimer)
    volumeCommitTimer = null
  }
  if (volumeInteractTimer) {
    window.clearTimeout(volumeInteractTimer)
    volumeInteractTimer = null
  }
  cancelAnimationFrame(volumeTweenFrame)
})
</script>

<style scoped>
@keyframes fade-in-up {
  from { opacity: 0; transform: translate(-50%, 10px); }
  to { opacity: 1; transform: translate(-50%, 0); }
}
.animate-fade-in-up {
  animation: fade-in-up 0.3s ease-out forwards;
}

@keyframes queue-btn-bounce {
  0% { transform: scale(1); }
  35% { transform: scale(1.22); }
  65% { transform: scale(0.92); }
  100% { transform: scale(1); }
}

.ts-queue-btn-pulse {
  color: #059669 !important;
  background-color: rgb(16 185 129 / 0.14) !important;
  animation: queue-btn-bounce 460ms cubic-bezier(0.22, 1, 0.36, 1);
}

@keyframes queue-badge-pop {
  0% { transform: scale(1); }
  45% { transform: scale(1.24); }
  100% { transform: scale(1); }
}

.ts-queue-badge-pop {
  animation: queue-badge-pop 240ms cubic-bezier(0.22, 1, 0.36, 1);
}

.queue-badge-float-enter-active {
  transition: opacity 180ms ease, transform 320ms cubic-bezier(0.22, 1, 0.36, 1);
}

.queue-badge-float-leave-active {
  transition: opacity 280ms ease, transform 320ms ease-out;
}

.queue-badge-float-enter-from {
  opacity: 0;
  transform: translateY(6px) scale(0.65);
}

.queue-badge-float-leave-to {
  opacity: 0;
  transform: translateY(-10px) scale(0.9);
}

@media (prefers-reduced-motion: reduce) {
  .ts-queue-btn-pulse,
  .ts-queue-badge-pop {
    animation: none !important;
  }
}
</style>

<template>
  <div class="theme-player-shell select-none fixed bottom-0 left-0 right-0 bg-white/90 backdrop-blur-lg border-t border-gray-200 shadow-[0_-4px_20px_rgba(0,0,0,0.05)] z-50 transition-all duration-300">
    <!-- Progress Bar (Floating on top or integrated) -->
    <div 
      class="absolute top-0 left-0 right-0 h-1 bg-transparent group cursor-pointer"
      @click="handleProgressClick"
    >
      <div class="absolute inset-0 bg-gray-200/50 group-hover:h-2 transition-all duration-200"></div>
      <div 
        class="absolute top-0 left-0 h-full bg-blue-600 group-hover:h-2 transition-all duration-200"
        :style="{ width: `${progressPercent}%` }"
      >
        <div class="absolute right-0 top-1/2 -translate-y-1/2 w-3 h-3 bg-white border border-gray-200 rounded-full shadow-md opacity-0 group-hover:opacity-100 transition-opacity transform translate-x-1/2 scale-0 group-hover:scale-100"></div>
      </div>
    </div>

    <div class="max-w-screen-2xl mx-auto px-4 sm:px-6 py-3">
      <!-- Error display -->
      <div v-if="error" class="absolute bottom-full left-1/2 -translate-x-1/2 mb-4 px-4 py-2 bg-red-500 text-white rounded-lg text-sm shadow-lg animate-fade-in-up">
        {{ error }}
      </div>
      
      <div v-if="recovery.pending" role="status" aria-live="polite" class="mb-3 flex flex-wrap items-center justify-between gap-2 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">
        <span>{{ pendingRecoveryMessage }}</span>
        <button class="rounded border border-amber-300 px-2 py-1 hover:bg-amber-100" @click="stopRecovery">停止并取消重试</button>
      </div>

      <!-- Main player content -->
      <div class="flex items-center justify-between gap-2 sm:gap-4 h-14">
        <!-- Track info -->
        <div class="flex items-center gap-3 min-w-0 flex-1 sm:w-[30%] sm:flex-none">
          <button
            @click="openLyrics"
            class="relative w-10 h-10 sm:w-12 sm:h-12 rounded-lg flex-shrink-0 overflow-hidden group shadow-sm ring-1 ring-black/5"
            title="查看歌词"
          >
            <img 
              v-if="currentTrack?.artwork" 
              referrerpolicy="no-referrer"
              :src="artworkUrl(currentTrack.artwork)"
              :alt="currentTrack.title"
              class="w-full h-full object-cover transition-transform duration-500 group-hover:scale-110"
            />
            <div v-else class="w-full h-full bg-gradient-to-br from-blue-400 to-indigo-500 flex items-center justify-center">
              <div class="text-white/50">🎵</div>
            </div>
            
            <!-- Hover overlay -->
            <div class="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 transition-opacity flex items-center justify-center backdrop-blur-[1px]">
              <Maximize2 :size="16" class="text-white drop-shadow-md" />
            </div>
          </button>
          
          <div class="min-w-0 flex-1 flex flex-col justify-center">
            <div class="font-semibold text-gray-900 truncate text-sm leading-tight hover:underline cursor-pointer" @click="openLyrics">
              {{ currentTrack?.title || '未播放' }}
            </div>
            <div class="text-xs text-gray-500 truncate mt-0.5">
              {{ currentTrack?.artist || 'Ready to play' }}
            </div>
          </div>
          
          <button 
            @click="toggleLike"
            :class="[
              'p-2 rounded-full transition-all duration-200 hidden sm:block',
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
        <div class="flex flex-col items-center justify-center gap-1 flex-none sm:flex-1 max-w-xl">
          <div class="flex items-center gap-2 sm:gap-3">
            <button
              @click="cyclePlaybackMode"
              :class="[
                'inline-flex items-center gap-2 whitespace-nowrap rounded-full px-2.5 py-2 transition-all duration-200 sm:px-3',
                playbackMode === 'list'
                  ? 'text-gray-500 hover:bg-gray-100 hover:text-gray-700'
                  : 'bg-blue-50 text-blue-600 hover:bg-blue-100'
              ]"
              :title="playbackModeTitle"
              aria-label="播放模式"
            >
              <component :is="playbackModeIcon" :size="18" />
              <span class="hidden text-xs font-semibold xl:inline">{{ playbackModeLabel }}</span>
            </button>
            
            <button 
              @click="skipBackward"
              aria-label="上一首"
              class="p-1.5 sm:p-2 text-gray-700 hover:text-blue-600 transition-colors hover:bg-gray-100 rounded-full"
            >
              <SkipBack :size="20" class="sm:w-[22px] sm:h-[22px]" fill="currentColor" />
            </button>
            
            <button 
              @click="togglePlayPause"
              :aria-label="playerState.isPlaying ? '暂停' : '播放'"
              class="p-2 sm:p-3 bg-gray-900 hover:bg-gray-800 text-white rounded-full transition-all duration-200 shadow-md hover:shadow-lg hover:scale-105 active:scale-95 flex items-center justify-center w-10 h-10 sm:w-12 sm:h-12"
            >
              <Play v-if="!playerState.isPlaying" :size="18" class="sm:w-5 sm:h-5 ml-0.5" fill="currentColor" />
              <Pause v-else :size="18" class="sm:w-5 sm:h-5" fill="currentColor" />
            </button>
            
            <button 
              @click="skipForward"
              aria-label="下一首"
              class="p-1.5 sm:p-2 text-gray-700 hover:text-blue-600 transition-colors hover:bg-gray-100 rounded-full"
            >
              <SkipForward :size="20" class="sm:w-[22px] sm:h-[22px]" fill="currentColor" />
            </button>
          </div>
          
          <!-- Time info (Mobile hidden, shown on Desktop below controls if needed, but here we keep it simple) -->
        </div>
        
        <!-- Volume and additional controls (Right) -->
        <div class="flex items-center gap-3 justify-end w-auto sm:w-[30%] min-w-0 relative">
          <span class="text-xs text-gray-400 font-mono hidden lg:block w-20 text-right">
            {{ formattedCurrentTime }} / {{ formattedDuration }}
          </span>

          <div class="flex items-center gap-2 group/volume hidden sm:flex">
            <button 
              @click="toggleMute"
              aria-label="静音切换"
              class="p-1.5 text-gray-500 hover:text-gray-800 transition-colors"
            >
              <VolumeX v-if="playerState.isMuted || playerState.volume === 0" :size="20" />
              <Volume2 v-else :size="20" />
            </button>

            <div class="hidden md:flex items-center gap-2">
              <div
                class="volume-track relative h-4 w-24 cursor-pointer rounded-full transition-shadow"
                @wheel.prevent="adjustVolumeByWheel"
                @mouseleave="resetVolumeWheel"
              >
                <div class="absolute inset-x-0 top-1/2 h-1.5 -translate-y-1/2 overflow-hidden rounded-full bg-gradient-to-r from-sky-400 via-violet-500 to-pink-500">
                  <div
                    class="absolute inset-y-0 right-0 bg-gray-200"
                    :style="{ left: `${volumePercent}%` }"
                  ></div>
                </div>
                <span
                  class="pointer-events-none absolute top-1/2 z-10 h-3 w-3 -translate-y-1/2 rounded-full border-2 border-white bg-slate-700 shadow"
                  :style="{ left: volumeThumbLeft }"
                ></span>
                <input
                  type="range"
                  min="0"
                  max="100"
                  :value="playerState.volume"
                  @input="setVolume(($event.target as HTMLInputElement).valueAsNumber)"
                  class="absolute inset-0 z-20 h-full w-full cursor-pointer opacity-0"
                  aria-label="音量"
                  @focus="volumeFocused = true"
                  @blur="volumeFocused = false"
                />
              </div>
              <span
                class="w-9 text-right font-mono text-xs tabular-nums transition-opacity duration-200"
                :class="volumeInteracting ? 'text-gray-700 opacity-100' : 'text-gray-500 opacity-50'"
              >
                {{ displayVolume }}%
              </span>
            </div>
          </div>
          
          <button
            class="p-2 text-gray-500 hover:text-gray-900 transition-colors border-l border-gray-200 pl-4 ml-1"
            title="音效与音质偏好"
            @click="toggleFxPanel"
          >
            <MoreHorizontal :size="20" />
          </button>

          <div v-if="showFxPanel" class="theme-floating-panel absolute bottom-full right-4 mb-3 w-80 max-h-[80vh] overflow-y-auto bg-white border border-gray-200 rounded-xl shadow-xl p-4">
            <div class="flex items-center justify-between mb-3">
              <div class="text-sm font-semibold text-gray-900">音效与音质偏好</div>
              <button class="p-1 text-gray-400 hover:text-gray-700" @click="showFxPanel = false">✕</button>
            </div>

            <div class="space-y-4">
              <div>
                <div class="flex items-center justify-between text-xs text-gray-600 mb-1">
                  <div>低音 (dB)</div>
                  <div class="font-mono tabular-nums">{{ fxBassDb.toFixed(1) }}</div>
                </div>
                <input
                  type="range"
                  min="0"
                  max="18"
                  step="0.1"
                  :value="fxBassDb"
                  class="w-full"
                  @input="onFxBassDbInput(($event.target as HTMLInputElement).valueAsNumber)"
                />
              </div>

              <div>
                <div class="flex items-center justify-between text-xs text-gray-600 mb-1">
                  <div>混响</div>
                  <div class="font-mono tabular-nums">{{ fxReverbMix.toFixed(2) }}</div>
                </div>
                <input
                  type="range"
                  min="0"
                  max="1"
                  step="0.01"
                  :value="fxReverbMix"
                  class="w-full"
                  @input="onFxReverbMixInput(($event.target as HTMLInputElement).valueAsNumber)"
                />
              </div>

              <div>
                <div class="flex items-center justify-between text-xs text-gray-600 mb-1">
                  <div>声像 (L/R)</div>
                  <div class="font-mono tabular-nums">{{ fxPan.toFixed(2) }}</div>
                </div>
                <input
                  type="range"
                  min="-1"
                  max="1"
                  step="0.01"
                  :value="fxPan"
                  class="w-full"
                  @input="onFxPanInput(($event.target as HTMLInputElement).valueAsNumber)"
                />
              </div>

              <div>
                <div class="flex items-center justify-between text-xs text-gray-600 mb-1">
                  <div>立体声宽度</div>
                  <div class="font-mono tabular-nums">{{ fxWidth.toFixed(2) }}</div>
                </div>
                <input
                  type="range"
                  min="0"
                  max="3"
                  step="0.01"
                  :value="fxWidth"
                  class="w-full"
                  @input="onFxWidthInput(($event.target as HTMLInputElement).valueAsNumber)"
                />
              </div>

              <label class="flex items-center justify-between text-sm text-gray-700">
                <span>左右互换</span>
                <input type="checkbox" :checked="fxSwapLr" @change="onFxSwapChange(($event.target as HTMLInputElement).checked)" />
              </label>

              <!-- Netease Quality Setting -->
              <div class="pt-2 border-t border-gray-100">
                <div class="text-xs font-semibold text-gray-600 mb-1">网易云请求音质</div>
                <p class="text-xs text-gray-500 mb-2">服务器默认：{{ serverNeteaseLabel }}</p>
                <div class="grid grid-cols-2 gap-2">
                  <button
                    v-for="option in NETEASE_QUALITY_OPTIONS"
                    :key="option.value"
                    @click="updateNeteaseQuality(option.value)"
                    :class="[
                      'px-2 py-1.5 text-[11px] font-medium rounded-lg transition-all duration-200 border text-center',
                      neteaseQuality === option.value
                        ? 'bg-blue-50 border-blue-200 text-blue-600 shadow-sm'
                        : 'bg-white border-gray-100 text-gray-600 hover:border-gray-300'
                    ]"
                  >
                    {{ option.label }}
                  </button>
                </div>
              </div>

              <div class="pt-2 border-t border-gray-100">
                <label for="qqmusic-quality" class="text-xs font-semibold text-gray-600">QQ 音乐请求音质</label>
                <p class="text-xs text-gray-500 my-2">服务器默认：{{ serverQQMusicLabel }}</p>
                <select id="qqmusic-quality" class="w-full rounded border border-gray-200 px-2 py-2 text-sm" :value="qqmusicQuality" @change="updateQQMusicQuality(($event.target as HTMLSelectElement).value)">
                  <option v-for="option in QQMUSIC_QUALITY_OPTIONS" :key="option.value" :value="option.value">{{ option.label }}</option>
                </select>
                <p class="mt-2 text-xs text-gray-500">偏好仅用于此浏览器的新点播。跟随服务器使用平台各自的默认值；权限与试听限制仍适用。</p>
              </div>

              <div class="flex items-center justify-end gap-2 pt-2">
                <button
                  class="px-3 py-1.5 text-sm rounded-lg bg-gray-100 hover:bg-gray-200 text-gray-700"
                  @click="resetFx"
                  :disabled="fxLoading"
                >
                  重置
                </button>
                <button
                  class="px-3 py-1.5 text-sm rounded-lg bg-blue-600 hover:bg-blue-700 text-white"
                  @click="reloadFx"
                  :disabled="fxLoading"
                >
                  刷新
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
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
  Heart,
  MoreHorizontal,
  Maximize2,
  SlidersHorizontal,
} from 'lucide-vue-next'
import { apiGet, apiPost, apiPut } from '../api'
import { recoveryMessage, type PlaybackRecoveryStatus } from '../utils/playbackRecovery'
import { shouldAcceptPolledVolume } from '../utils/volumeSync'
import { isFavoriteSong, toggleFavoriteSong } from '../utils/favorites'
import { getQQMusicQuality, setQQMusicQuality, QQMUSIC_QUALITY_OPTIONS } from '../utils/qqmusicQuality'
import {
  NETEASE_QUALITY_OPTIONS,
  getNeteaseQualityLabel,
  getNeteaseQualityLevel,
  setNeteaseQualityLevel,
  type NeteaseQualityLevel,
} from '../utils/neteaseQuality'

const router = useRouter()

interface Track {
  id: number
  title: string
  artist: string
  album?: string
  duration?: number
  artwork?: string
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
const pendingRecoveryMessage = computed(() => recoveryMessage(recovery.value, recoveryUpdatedAt.value))

async function stopRecovery() {
  try {
    await apiPost('/voice/stop', {})
    await loadPlayerState()
  } catch (e: any) {
    error.value = e.message || '停止失败'
  }
}
const isLiked = ref(false)
const neteaseQuality = ref<NeteaseQualityLevel>(getNeteaseQualityLevel())
const qqmusicQuality = ref(getQQMusicQuality())
const serverQuality = ref<{ netease?: { default: string }; qqmusic?: { default: string } }>({})
const serverNeteaseLabel = computed(() => serverQuality.value.netease ? getNeteaseQualityLabel(serverQuality.value.netease.default) : '加载中')
const serverQQMusicLabel = computed(() => QQMUSIC_QUALITY_OPTIONS.find(option => option.value === serverQuality.value.qqmusic?.default)?.label ?? '加载中')

async function loadServerQuality() {
  try {
    const config = await apiGet<{ music_quality?: typeof serverQuality.value }>('/config/public')
    serverQuality.value = config.music_quality ?? {}
  } catch { /* The next opening refreshes server defaults. */ }
}

function updateQQMusicQuality(value: string) {
  qqmusicQuality.value = setQQMusicQuality(value)
}
const showQualityMenu = ref(false)
const qualityMenuRef = ref<HTMLElement | null>(null)

const showFxPanel = ref(false)
const fxLoading = ref(false)
const fxPan = ref(0)
const fxWidth = ref(1)
const fxSwapLr = ref(false)
const fxBassDb = ref(0)
const fxReverbMix = ref(0)
let fxDebounceTimer: number | null = null
let fxPending: { pan?: number; width?: number; swap_lr?: boolean; bass_db?: number; reverb_mix?: number } = {}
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
const volumePercent = computed(() => Math.min(100, Math.max(0, Math.round(playerState.value.volume))))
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
      return playerState.value.repeatMode === 'all' ? '随机循环' : '随机播放'
    case 'repeat_all':
      return '列表循环'
    case 'repeat_one':
      return '单曲循环'
    default:
      return '顺序播放'
  }
})
const playbackModeTitle = computed(() => `播放模式：${playbackModeLabel.value}，点击切换`)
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
const playbackModeOptions: { value: PlaybackMode; label: string; icon: unknown }[] = [
  { value: 'list', label: '顺序播放', icon: ListMusic },
  { value: 'shuffle', label: '随机播放', icon: Shuffle },
  { value: 'repeat_all', label: '列表循环', icon: Repeat },
  { value: 'repeat_one', label: '单曲循环', icon: Repeat1 },
]
const neteaseQualityButtonLabel = computed(() => {
  const label = getNeteaseQualityLabel(neteaseQuality.value)
  if (label === '自动最高') return '自动'
  if (label === '高清环绕声') return '环绕'
  if (label === '沉浸环绕声') return '沉浸'
  if (label === '杜比全景声') return '杜比'
  if (label === '超清母带') return '母带'
  return label
})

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

function toggleFxPanel() {
  showFxPanel.value = !showFxPanel.value
  if (showFxPanel.value) {
    void loadFx()
    void loadServerQuality()
  }
}

async function loadFx() {
  fxLoading.value = true
  try {
    const fx = await apiGet<any>('/voice/fx')
    fxPan.value = Number(fx?.pan ?? 0)
    fxWidth.value = Number(fx?.width ?? 1)
    fxSwapLr.value = Boolean(fx?.swap_lr ?? false)
    fxBassDb.value = Number(fx?.bass_db ?? 0)
    fxReverbMix.value = Number(fx?.reverb_mix ?? 0)
  } catch (e: any) {
    showError(String(e?.message ?? e))
  } finally {
    fxLoading.value = false
  }
}

async function pushFx(update: { pan?: number; width?: number; swap_lr?: boolean; bass_db?: number; reverb_mix?: number }) {
  try {
    await apiPut('/voice/fx', update)
  } catch (e: any) {
    showError(String(e?.message ?? e))
  }
}

function scheduleFxUpdate(update: { pan?: number; width?: number; swap_lr?: boolean; bass_db?: number; reverb_mix?: number }) {
  fxPending = { ...fxPending, ...update }
  if (fxDebounceTimer) {
    window.clearTimeout(fxDebounceTimer)
  }
  fxDebounceTimer = window.setTimeout(() => {
    const payload = fxPending
    fxPending = {}
    fxDebounceTimer = null
    void pushFx(payload)
  }, 50)
}

function onFxPanInput(v: number) {
  fxPan.value = v
  scheduleFxUpdate({ pan: v })
}

function onFxWidthInput(v: number) {
  fxWidth.value = v
  scheduleFxUpdate({ width: v })
}

function onFxSwapChange(v: boolean) {
  fxSwapLr.value = v
  scheduleFxUpdate({ swap_lr: v })
}

function onFxBassDbInput(v: number) {
  fxBassDb.value = v
  scheduleFxUpdate({ bass_db: v })
}

function onFxReverbMixInput(v: number) {
  fxReverbMix.value = v
  scheduleFxUpdate({ reverb_mix: v })
}

async function reloadFx() {
  await loadFx()
}

async function resetFx() {
  fxPan.value = 0
  fxWidth.value = 1
  fxSwapLr.value = false
  fxBassDb.value = 0
  fxReverbMix.value = 0
  await pushFx({ pan: 0, width: 1, swap_lr: false, bass_db: 0, reverb_mix: 0 })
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
    const newVolume = playerState.value.isMuted ? playerState.value.volume || 50 : 0
    playerState.value.isMuted = !playerState.value.isMuted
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
  const modes = playbackModeOptions.map((option) => option.value)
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

function toggleQualityMenu() {
  showQualityMenu.value = !showQualityMenu.value
}

function updateNeteaseQuality(value: NeteaseQualityLevel) {
  neteaseQuality.value = setNeteaseQualityLevel(value)
  showQualityMenu.value = false
}

function handleDocumentPointerDown(event: PointerEvent) {
  if (!showQualityMenu.value) return
  const target = event.target as Node | null
  if (!target) return
  if (qualityMenuRef.value?.contains(target)) return
  showQualityMenu.value = false
}

async function toggleLike() {
  if (!currentTrack.value) return
  const liked = toggleFavoriteSong({
    id: currentTrack.value.id,
    name: currentTrack.value.title,
    ar: [{ name: currentTrack.value.artist }],
    al: {
      name: currentTrack.value.album,
      picUrl: currentTrack.value.artwork,
    },
  })
  isLiked.value = liked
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
    if (nextTrackId && nextTrackId !== currentTrack.value?.id) {
      isLiked.value = isFavoriteSong(nextTrackId)

    }

    if (nextTrackId && state.now_playing_title) {
      currentTrack.value = {
        id: state.track_id || 0,
        title: state.now_playing_title,
        artist: state.now_playing_artist || 'Unknown Artist',
        album: state.now_playing_album,
        artwork: state.artwork_url
      }

      isLiked.value = isFavoriteSong(Number(currentTrack.value.id || 0))
    } else {
      currentTrack.value = null
      isLiked.value = false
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
  
  // Fast polling when playing or track just changed
  if (state.recovery?.pending || isPlaying || trackChanged || (wasPlaying !== isPlaying)) {
    pollInterval = 1000
  }
  // Slower polling when paused/idle for more than 30 seconds
  else if (!isPlaying && (now - lastUpdateTime > 30000)) {
    pollInterval = 3000
  }
  // Medium polling when recently paused
  else if (!isPlaying) {
    pollInterval = 2000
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

onMounted(() => {
  void loadPlayerState()
  document.addEventListener('pointerdown', handleDocumentPointerDown)
  timer = window.setInterval(() => {
    void loadPlayerState()
  }, pollInterval)
})

onUnmounted(() => {
  document.removeEventListener('pointerdown', handleDocumentPointerDown)
  if (timer) {
    clearInterval(timer)
    timer = null
  }
  if (fxDebounceTimer) {
    window.clearTimeout(fxDebounceTimer)
    fxDebounceTimer = null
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
</style>

<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { artworkUrl } from '../utils/artwork'
import { buildBandGradient } from '../utils/ambientCanvas'
import { useI18n } from '../i18n'

const { bi } = useI18n()

const props = defineProps<{
  artwork: string
  title: string
  artist: string
  album: string
  currentTime: number
  duration: number
  isPlaying: boolean
  lightText: boolean
  stopHexes: string[]
  fallbackCover: string
}>()

const emit = defineEmits<{
  'toggle-play': []
}>()

const imgFailed = ref(false)
watch(() => props.artwork, () => {
  imgFailed.value = false
})

const progress = computed(() => {
  if (!props.duration || props.duration <= 0) return 0
  return Math.max(0, Math.min(1, props.currentTime / props.duration))
})

// Constant-area tape pack radius transfer: r_left^2 + r_right^2 = const.
const REEL_MIN = 20
const REEL_MAX = 41
const leftTapeRadius = computed(() => {
  const r2 = REEL_MAX * REEL_MAX - progress.value * (REEL_MAX * REEL_MAX - REEL_MIN * REEL_MIN)
  return Math.sqrt(Math.max(REEL_MIN * REEL_MIN, r2))
})
const rightTapeRadius = computed(() => {
  const r2 = REEL_MIN * REEL_MIN + progress.value * (REEL_MAX * REEL_MAX - REEL_MIN * REEL_MIN)
  return Math.sqrt(Math.min(REEL_MAX * REEL_MAX, r2))
})

const labelBand = computed(() => buildBandGradient(props.stopHexes))

// Live L/R dual-channel LED VU levels when playing
const vuLeft = ref(1)
const vuRight = ref(1)
let vuTimer: number | null = null

function updateVu() {
  if (!props.isPlaying) {
    vuLeft.value = 1
    vuRight.value = 1
    return
  }
  const t = performance.now() / 160
  const l = 6 + Math.round((Math.sin(t * 1.9) * 0.5 + 0.5) * 4 + (Math.cos(t * 4.3) * 0.5 + 0.5) * 3)
  const r = 6 + Math.round((Math.cos(t * 2.1 + 0.8) * 0.5 + 0.5) * 4 + (Math.sin(t * 3.7) * 0.5 + 0.5) * 3)
  vuLeft.value = Math.min(14, Math.max(2, l))
  vuRight.value = Math.min(14, Math.max(2, r))
}

onMounted(() => {
  updateVu()
  vuTimer = window.setInterval(updateVu, 110)
})

onBeforeUnmount(() => {
  if (vuTimer !== null) {
    window.clearInterval(vuTimer)
    vuTimer = null
  }
})

watch(() => props.isPlaying, updateVu)

function ledColor(idx: number, activeCount: number): string {
  if (idx > activeCount) return props.lightText ? 'rgba(255,255,255,0.12)' : 'rgba(15,23,42,0.14)'
  if (idx >= 12) return '#f43f5e'
  if (idx >= 9) return '#f59e0b'
  return '#10b981'
}
</script>

<template>
  <div class="mx-auto flex w-full max-w-[300px] flex-col gap-2.5 select-none sm:max-w-[340px] lg:max-w-[460px] lg:gap-3">
    <!-- Transparent polycarbonate cassette shell -->
    <button
      type="button"
      class="cassette-shell group relative flex aspect-[1.58/1] w-full cursor-pointer flex-col justify-between overflow-hidden rounded-[20px] border p-3 text-left shadow-[0_24px_60px_rgba(0,0,0,0.34)] backdrop-blur-xl transition-transform hover:scale-[1.01] focus:outline-none sm:p-4"
      :aria-label="isPlaying ? bi('暂停磁带', 'Pause cassette') : bi('播放磁带', 'Play cassette')"
      :title="isPlaying ? bi('点击磁带暂停', 'Click cassette to pause') : bi('点击磁带播放', 'Click cassette to play')"
      @click="emit('toggle-play')"
    >
      <!-- Corner screws -->
      <span class="cassette-screw left-2.5 top-2.5" aria-hidden="true" />
      <span class="cassette-screw right-2.5 top-2.5" aria-hidden="true" />
      <span class="cassette-screw bottom-2.5 left-2.5" aria-hidden="true" />
      <span class="cassette-screw bottom-2.5 right-2.5" aria-hidden="true" />

      <!-- Top sticker label tinted by gradient palette -->
      <div class="relative w-full shrink-0 overflow-hidden rounded-xl border border-black/10 bg-[#FAF7F0] text-[#22201E] shadow-sm">
        <div class="h-2.5 w-full" :style="{ background: labelBand }" />
        <div class="flex items-center gap-3 px-3 py-2">
          <img
            v-if="artwork && !imgFailed"
            referrerpolicy="no-referrer"
            :src="artworkUrl(artwork)"
            :alt="title"
            class="h-10 w-10 shrink-0 rounded-md object-cover ring-1 ring-black/10"
            @error="imgFailed = true"
          />
          <img
            v-else
            :src="fallbackCover"
            alt=""
            class="h-10 w-10 shrink-0 rounded-md object-cover ring-1 ring-black/10"
          />
          <div class="min-w-0 flex-1">
            <div class="truncate font-serif text-base font-semibold leading-tight">
              {{ title || bi('暂无播放', 'Nothing playing') }}
            </div>
            <div class="mt-0.5 truncate text-[11px] opacity-70">
              {{ artist || 'Ready' }} <span v-if="album">· {{ album }}</span>
            </div>
          </div>
          <span class="shrink-0 rounded border border-black/20 px-1.5 py-0.5 font-mono text-[10px] font-bold tracking-wider">
            SIDE A
          </span>
        </div>
      </div>

      <!-- Recessed smoky tape window with dual reels & tape pack -->
      <div class="relative mt-2 flex min-h-0 w-full flex-1 items-center justify-center rounded-xl border border-black/25 bg-[#111319]/85 px-3 shadow-inner sm:mt-2.5 sm:px-4">
        <svg viewBox="0 0 260 92" class="h-full w-full" aria-hidden="true">
          <!-- Left tape pack (shrinks as progress increases) -->
          <circle cx="64" cy="46" :r="leftTapeRadius.toFixed(2)" fill="#2a1d19" stroke="#3f2b24" stroke-width="1" />
          <!-- Right tape pack (grows as progress increases) -->
          <circle cx="196" cy="46" :r="rightTapeRadius.toFixed(2)" fill="#2a1d19" stroke="#3f2b24" stroke-width="1" />

          <!-- Connecting tape ribbon across center guide -->
          <path
            d="M 48 76 L 212 76"
            stroke="#5c4237"
            stroke-width="2"
            stroke-linecap="round"
            opacity="0.7"
          />

          <!-- Center progress window ticks -->
          <rect x="108" y="34" width="44" height="24" rx="4" fill="#090b10" stroke="rgba(255,255,255,0.14)" />
          <line x1="114" y1="46" x2="146" y2="46" stroke="rgba(255,255,255,0.2)" stroke-width="2" stroke-linecap="round" />
          <line
            x1="114"
            y1="46"
            :x2="(114 + progress * 32).toFixed(1)"
            y2="46"
            stroke="#f8fafc"
            stroke-width="2.4"
            stroke-linecap="round"
          />
          <text x="130" y="54" text-anchor="middle" fill="rgba(255,255,255,0.58)" font-size="6.5" font-family="monospace">
            {{ Math.round(progress * 100) }}%
          </text>

          <!-- Left toothed reel -->
          <g transform="translate(64 46)">
            <g class="tape-reel" :class="isPlaying ? 'is-playing' : 'is-paused'">
              <circle cx="0" cy="0" r="17" fill="#e5e7eb" />
              <circle cx="0" cy="0" r="11" fill="#181a20" />
              <rect x="-2" y="-17" width="4" height="6" rx="1" fill="#181a20" />
              <rect x="-2" y="11" width="4" height="6" rx="1" fill="#181a20" />
              <rect x="-17" y="-2" width="6" height="4" rx="1" fill="#181a20" />
              <rect x="11" y="-2" width="6" height="4" rx="1" fill="#181a20" />
              <circle cx="0" cy="0" r="4.5" fill="#9ca3af" />
            </g>
          </g>

          <!-- Right toothed reel -->
          <g transform="translate(196 46)">
            <g class="tape-reel" :class="isPlaying ? 'is-playing' : 'is-paused'">
              <circle cx="0" cy="0" r="17" fill="#e5e7eb" />
              <circle cx="0" cy="0" r="11" fill="#181a20" />
              <rect x="-2" y="-17" width="4" height="6" rx="1" fill="#181a20" />
              <rect x="-2" y="11" width="4" height="6" rx="1" fill="#181a20" />
              <rect x="-17" y="-2" width="6" height="4" rx="1" fill="#181a20" />
              <rect x="11" y="-2" width="6" height="4" rx="1" fill="#181a20" />
              <circle cx="0" cy="0" r="4.5" fill="#9ca3af" />
            </g>
          </g>
        </svg>
      </div>

      <!-- Bottom cassette head bay trapezoid -->
      <div class="mx-auto mt-1.5 flex h-4 w-[74%] shrink-0 items-center justify-between rounded-t-lg border-x border-t border-black/20 bg-black/15 px-2.5 sm:mt-2 sm:h-5 sm:w-[58%] sm:px-4">
        <span class="h-1.5 w-1.5 rounded-full border border-current opacity-40 sm:h-2 sm:w-2" />
        <span class="whitespace-nowrap font-mono text-[8px] tracking-[0.14em] opacity-65 sm:text-[9px] sm:tracking-[0.24em]">HI-RES · CrO2 90</span>
        <span class="h-1.5 w-1.5 rounded-full border border-current opacity-40 sm:h-2 sm:w-2" />
      </div>
    </button>

    <!-- Dual-channel LED VU Meter deck footer -->
    <div class="canvas-glass-panel rounded-xl px-4 py-2.5">
      <div class="flex items-center justify-between font-mono text-[10px] tracking-widest opacity-70">
        <span>CH L/R VU METER</span>
        <span>{{ isPlaying ? 'DRIVE · STEREO' : 'STANDBY' }}</span>
      </div>
      <div class="mt-2 space-y-1.5">
        <div class="flex items-center gap-2">
          <span class="w-3 font-mono text-[10px] font-bold opacity-70">L</span>
          <div class="grid flex-1 grid-cols-14 gap-1">
            <span
              v-for="idx in 14"
              :key="`l-${idx}`"
              class="h-2 rounded-[2px] transition-colors duration-100"
              :style="{ backgroundColor: ledColor(idx, vuLeft) }"
            />
          </div>
        </div>
        <div class="flex items-center gap-2">
          <span class="w-3 font-mono text-[10px] font-bold opacity-70">R</span>
          <div class="grid flex-1 grid-cols-14 gap-1">
            <span
              v-for="idx in 14"
              :key="`r-${idx}`"
              class="h-2 rounded-[2px] transition-colors duration-100"
              :style="{ backgroundColor: ledColor(idx, vuRight) }"
            />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.cassette-screw {
  position: absolute;
  width: 8px;
  height: 8px;
  border-radius: 9999px;
  background: radial-gradient(circle at 35% 35%, #f1f5f9, #64748b);
  box-shadow: inset 0 1px 1px rgba(0, 0, 0, 0.45);
}

.tape-reel {
  transform-box: fill-box;
  transform-origin: center;
  animation: tape-spin 3.8s linear infinite;
}

.tape-reel.is-paused {
  animation-play-state: paused;
}

.tape-reel.is-playing {
  animation-play-state: running;
}

.grid-cols-14 {
  grid-template-columns: repeat(14, minmax(0, 1fr));
}
</style>

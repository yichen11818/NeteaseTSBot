<script setup lang="ts">
import { computed, ref } from 'vue'
import { Clock, Heart, ListMusic, Pause, Play, Repeat, Repeat1, Shuffle, SkipBack, SkipForward, SlidersHorizontal } from 'lucide-vue-next'
import { useI18n } from '../i18n'

const { t, bi } = useI18n()

const props = withDefaults(
  defineProps<{
    currentTime: number
    duration: number
    isPlaying: boolean
    isShuffled: boolean
    repeatMode: 'none' | 'once' | 'one' | 'all'
    isLiked: boolean
    hasTrack: boolean
    bandGradient: string
    lightText: boolean
    variant?: 'card' | 'bar'
    compact?: boolean
    showWaveform?: boolean
    showFx?: boolean
    fxOpen?: boolean
    lyricOffset?: number
    lyricOffsetLabel?: string
    lyricOffsetOpen?: boolean
  }>(),
  {
    variant: 'bar',
    compact: false,
    showWaveform: false,
    showFx: false,
    fxOpen: false,
    lyricOffset: 0,
    lyricOffsetLabel: '0.0s',
    lyricOffsetOpen: false,
  },
)

const emit = defineEmits<{
  seek: [time: number]
  'toggle-play': []
  prev: []
  next: []
  'cycle-mode': []
  'toggle-like': []
  'toggle-fx': []
  'toggle-lyric-offset': []
}>()

const scrubbing = ref(false)
const scrubValue = ref(0)

const safeDuration = computed(() => (props.duration > 0 && Number.isFinite(props.duration) ? props.duration : 0))
const shownTime = computed(() => (scrubbing.value ? scrubValue.value : Math.min(Math.max(0, props.currentTime || 0), safeDuration.value || props.currentTime || 0)))

const progressPercent = computed(() => {
  if (!safeDuration.value) return 0
  return Math.max(0, Math.min(100, (shownTime.value / safeDuration.value) * 100))
})

const playbackMode = computed<'list' | 'shuffle' | 'repeat_all' | 'repeat_one'>(() => {
  if (props.repeatMode === 'one') return 'repeat_one'
  if (props.isShuffled) return 'shuffle'
  if (props.repeatMode === 'all') return 'repeat_all'
  return 'list'
})

const playbackModeLabel = computed(() => {
  switch (playbackMode.value) {
    case 'shuffle':
      return props.repeatMode === 'all' ? bi('随机循环', 'Shuffle loop') : t('player.modeShuffle')
    case 'repeat_all':
      return t('player.modeRepeatAll')
    case 'repeat_one':
      return t('player.modeRepeatOne')
    default:
      return t('player.modeOrder')
  }
})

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

function formatTime(seconds: number): string {
  if (!seconds || !Number.isFinite(seconds) || seconds < 0) return '0:00'
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

function handleScrubInput(event: Event) {
  if (!safeDuration.value) return
  scrubbing.value = true
  scrubValue.value = Math.max(0, Math.min(safeDuration.value, (event.target as HTMLInputElement).valueAsNumber || 0))
}

function handleScrubCommit(event: Event) {
  if (!safeDuration.value) {
    scrubbing.value = false
    return
  }
  const targetTime = Math.max(0, Math.min(safeDuration.value, (event.target as HTMLInputElement).valueAsNumber || 0))
  scrubValue.value = targetTime
  scrubbing.value = false
  emit('seek', targetTime)
}

const WAVE_HEIGHTS = [34, 62, 48, 86, 54, 92, 40, 74, 66, 98, 52, 82, 44, 90, 58, 78, 42, 88, 60, 72, 46, 84, 52, 38]
</script>

<template>
  <div
    class="canvas-glass-panel"
    :class="[
      variant === 'card' ? 'rounded-2xl p-4 sm:p-5' : 'rounded-2xl px-4 py-3 sm:px-5 sm:py-3.5',
    ]"
  >
    <div v-if="showWaveform" class="mb-2.5 flex h-5 items-end justify-center gap-1" aria-hidden="true">
      <span
        v-for="(pct, idx) in WAVE_HEIGHTS"
        :key="idx"
        class="canvas-wave-bar w-1 rounded-full transition-all duration-300"
        :class="isPlaying ? 'is-playing' : ''"
        :style="{
          '--bar-h': `${pct}%`,
          '--bar-delay': `${(idx * 0.07).toFixed(2)}s`,
          height: isPlaying ? `${pct}%` : '22%',
          opacity: isPlaying ? 0.78 : 0.35,
        }"
      />
    </div>

    <div class="group relative flex h-5 items-center">
      <div class="canvas-scrub-track relative h-2 w-full overflow-hidden rounded-full">
        <div
          class="absolute inset-0 rounded-full opacity-35"
          :style="{ background: bandGradient }"
        />
        <div
          class="absolute inset-0 rounded-full transition-[clip-path] duration-75"
          :style="{
            background: bandGradient,
            clipPath: `inset(0 ${(100 - progressPercent).toFixed(2)}% 0 0 round 9999px)`,
          }"
        />
      </div>

      <span
        v-if="safeDuration > 0"
        class="pointer-events-none absolute top-1/2 z-10 h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-[#2A2622] shadow transition-transform duration-150 group-hover:scale-110"
        :class="scrubbing ? 'scale-125' : ''"
        :style="{ left: `${progressPercent}%` }"
      />

      <input
        type="range"
        min="0"
        :max="safeDuration"
        step="0.1"
        :value="shownTime"
        :disabled="safeDuration <= 0"
        :aria-label="bi('播放进度', 'Playback progress')"
        class="canvas-scrub-input absolute inset-0 z-20 h-full w-full cursor-pointer opacity-0 disabled:cursor-not-allowed"
        @input="handleScrubInput"
        @change="handleScrubCommit"
      />
    </div>

    <div
      class="mt-1 flex items-center justify-between font-mono text-[11px] tabular-nums"
      :class="lightText ? 'text-white/75' : 'text-[#2A2622]/75'"
    >
      <span>{{ formatTime(shownTime) }}</span>
      <span>{{ formatTime(safeDuration) }}</span>
    </div>

    <div class="mt-2.5 flex items-center justify-between gap-2">
      <div class="flex items-center gap-1.5">
        <button
          type="button"
          class="canvas-pill grid h-8 w-8 place-items-center rounded-full backdrop-blur transition-all active:scale-95"
          :data-active="playbackMode !== 'list' ? 'true' : undefined"
          :aria-pressed="playbackMode !== 'list'"
          :aria-label="bi('播放模式', 'Playback mode')"
          :title="bi(`播放模式：${playbackModeLabel}，点击切换`, `Playback mode: ${playbackModeLabel} (click to switch)`)"
          @click="emit('cycle-mode')"
        >
          <component :is="playbackModeIcon" :size="15" />
        </button>

        <button
          type="button"
          class="canvas-pill grid h-8 w-8 place-items-center rounded-full backdrop-blur transition-all active:scale-95 disabled:opacity-40"
          :data-liked="isLiked ? 'true' : undefined"
          :aria-pressed="isLiked"
          :disabled="!hasTrack"
          :aria-label="bi('收藏歌曲', 'Bookmark track')"
          :title="isLiked ? bi('取消本地收藏', 'Remove from local bookmarks') : bi('加入本地收藏', 'Add to local bookmarks')"
          @click="emit('toggle-like')"
        >
          <Heart :size="15" :fill="isLiked ? 'currentColor' : 'none'" />
        </button>
      </div>

      <div class="flex items-center gap-2.5 sm:gap-3">
        <button
          type="button"
          class="canvas-pill grid h-9 w-9 place-items-center rounded-full backdrop-blur transition-all hover:scale-105 active:scale-95"
          :aria-label="t('player.prev')"
          :title="t('player.prev')"
          @click="emit('prev')"
        >
          <SkipBack :size="16" fill="currentColor" />
        </button>

        <button
          type="button"
          class="lyrics-play-btn grid place-items-center rounded-full shadow-[0_10px_28px_rgba(0,0,0,0.2)] transition-transform hover:scale-[1.04] active:scale-95"
          :class="compact ? 'h-11 w-11' : 'h-12 w-12'"
          :aria-label="isPlaying ? t('player.pause') : t('player.play')"
          :title="isPlaying ? bi('暂停 (Space)', 'Pause (Space)') : bi('播放 (Space)', 'Play (Space)')"
          @click="emit('toggle-play')"
        >
          <Pause v-if="isPlaying" :size="compact ? 18 : 20" fill="currentColor" />
          <Play v-else :size="compact ? 18 : 20" class="ml-0.5" fill="currentColor" />
        </button>

        <button
          type="button"
          class="canvas-pill grid h-9 w-9 place-items-center rounded-full backdrop-blur transition-all hover:scale-105 active:scale-95"
          :aria-label="t('player.next')"
          :title="t('player.next')"
          @click="emit('next')"
        >
          <SkipForward :size="16" fill="currentColor" />
        </button>
      </div>

      <div class="flex min-w-[68px] items-center justify-end gap-1.5">
        <button
          v-if="hasTrack"
          type="button"
          class="canvas-pill inline-flex h-8 items-center justify-center rounded-full backdrop-blur transition-all active:scale-95"
          :class="lyricOffset !== 0 ? 'gap-1 px-2 text-[11px] font-mono font-semibold tabular-nums' : 'w-8'"
          :data-active="lyricOffsetOpen || lyricOffset !== 0 ? 'true' : undefined"
          :aria-expanded="lyricOffsetOpen"
          :aria-label="bi(`歌词时间偏移 (${lyricOffsetLabel})`, `Lyric timing offset (${lyricOffsetLabel})`)"
          :title="bi(`歌词时间偏移：${lyricOffsetLabel}`, `Lyric timing offset: ${lyricOffsetLabel}`)"
          @click="emit('toggle-lyric-offset')"
        >
          <Clock :size="14" class="shrink-0" />
          <span v-if="lyricOffset !== 0">{{ lyricOffsetLabel }}</span>
        </button>

        <button
          v-if="showFx"
          type="button"
          class="canvas-pill grid h-8 w-8 shrink-0 place-items-center rounded-full backdrop-blur transition-all active:scale-95"
          :data-active="fxOpen ? 'true' : undefined"
          :aria-expanded="fxOpen"
          :aria-label="t('player.fx')"
          :title="t('player.fx')"
          @click="emit('toggle-fx')"
        >
          <SlidersHorizontal :size="15" />
        </button>
      </div>
    </div>
  </div>
</template>

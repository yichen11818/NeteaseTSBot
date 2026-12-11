<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { apiGet } from '../api'
import { useI18n } from '../i18n'

const { bi } = useI18n()

export interface LyricLine {
  time: number
  text: string
  trans?: string
}

const props = defineProps<{
  trackId?: number | string
  currentTime: number
  isVisible: boolean
  showHeader?: boolean
  theme?: 'light' | 'dark' | 'apple-music' | 'canvas-light' | 'amll-light' | 'amll-dark'
  align?: 'center' | 'left'
}>()

const emit = defineEmits<{
  seek: [time: number]
}>()

const showHeader = computed(() => props.showHeader !== false)
const theme = computed(() => props.theme || 'light')
const isAmll = computed(() => theme.value === 'amll-light' || theme.value === 'amll-dark')
const isDarkSurface = computed(
  () => theme.value === 'dark' || theme.value === 'apple-music' || theme.value === 'amll-dark',
)
const isLeftAligned = computed(() => props.align === 'left' || isAmll.value)

const lyrics = ref<LyricLine[]>([])
const loading = ref(false)
const error = ref('')
const lyricsContainer = ref<HTMLElement>()
const isUserScrolling = ref(false)
let scrollTimeout: number | null = null
let programmaticScrollUntil = 0

const safeCurrentTime = computed(() => {
  const val = Number(props.currentTime)
  return Number.isFinite(val) ? Math.max(0, val) : 0
})

// Find current lyric line (props.currentTime is in seconds).
const currentLineIndex = computed(() => {
  if (!lyrics.value.length) return -1
  let index = -1
  for (let i = 0; i < lyrics.value.length; i++) {
    if (lyrics.value[i].time <= safeCurrentTime.value) {
      index = i
    } else {
      break
    }
  }
  return index
})

function lineSweepProgress(index: number): number {
  if (index < currentLineIndex.value) return 1
  if (index > currentLineIndex.value || currentLineIndex.value < 0) return 0
  const line = lyrics.value[index]
  if (!line) return 0
  const nextLine = lyrics.value[index + 1]
  const span = nextLine ? Math.max(0.8, nextLine.time - line.time) : 6
  return Math.max(0, Math.min(1, (safeCurrentTime.value - line.time) / span))
}

function parseTimeToSeconds(timeStr: string): number {
  if (!timeStr) return 0
  const parts = timeStr.split(':')
  if (parts.length !== 2) return 0
  const minutes = parseInt(parts[0], 10) || 0
  const seconds = parseFloat(parts[1]) || 0
  return minutes * 60 + seconds
}

async function loadLyrics(trackId: number | string) {
  if (!trackId) return
  loading.value = true
  error.value = ''

  try {
    if (typeof trackId === 'string' && trackId.includes('qqmusic')) {
      const songMid = trackId.replace('qqmusic:', '')
      const qqResponse = await apiGet<{ lyric: any }>(`/qqmusic/song/${songMid}/lyric?parse=true`)
      if (qqResponse.lyric && Array.isArray(qqResponse.lyric.lyric)) {
        lyrics.value = qqResponse.lyric.lyric
          .map((line: any) => ({
            time: typeof line.time === 'number' ? line.time : parseTimeToSeconds(String(line.time || '')),
            text: String(line.lyric || ''),
          }))
          .filter((line: LyricLine) => line.text.trim())
      } else {
        lyrics.value = []
      }
    } else {
      const numericId = typeof trackId === 'string' ? trackId.replace('netease:', '') : trackId
      const response = await apiGet<{ lyrics: LyricLine[] }>(`/lyrics/${numericId}`)
      lyrics.value = Array.isArray(response?.lyrics) ? response.lyrics : []
    }
    loading.value = false
    await nextTick()
    if (props.isVisible) {
      isUserScrolling.value = false
      scrollToCurrentLine('auto')
      requestAnimationFrame(() => scrollToCurrentLine('auto'))
    }
  } catch (e: any) {
    error.value = String(e?.message ?? e)
    lyrics.value = []
  } finally {
    loading.value = false
  }
}

function scrollToCurrentLine(behavior: ScrollBehavior = 'smooth') {
  if (!lyricsContainer.value || isUserScrolling.value) return
  const container = lyricsContainer.value
  if (currentLineIndex.value < 0) {
    programmaticScrollUntil = Date.now() + (behavior === 'auto' ? 120 : 950)
    container.scrollTo({ top: 0, behavior })
    return
  }
  const linesWrapper = container.children[0]
  if (!linesWrapper) return
  const currentLine = linesWrapper.children[currentLineIndex.value] as HTMLElement | undefined
  if (!currentLine) return

  const targetScroll = currentLine.offsetTop - container.clientHeight / 2 + currentLine.offsetHeight / 2
  programmaticScrollUntil = Date.now() + (behavior === 'auto' ? 120 : 950)
  container.scrollTo({
    top: Math.max(0, targetScroll),
    behavior,
  })
}

function markUserScrolling() {
  programmaticScrollUntil = 0
  isUserScrolling.value = true
  if (scrollTimeout !== null) clearTimeout(scrollTimeout)
  scrollTimeout = window.setTimeout(() => {
    isUserScrolling.value = false
    scrollToCurrentLine('smooth')
  }, 3000)
}

function handleScroll() {
  if (Date.now() < programmaticScrollUntil) return
  markUserScrolling()
}

function handleTouchEnd() {
  if (scrollTimeout !== null) clearTimeout(scrollTimeout)
  scrollTimeout = window.setTimeout(() => {
    isUserScrolling.value = false
    scrollToCurrentLine('smooth')
  }, 3000)
}

function handleLineClick(line: LyricLine) {
  isUserScrolling.value = false
  if (scrollTimeout !== null) {
    clearTimeout(scrollTimeout)
    scrollTimeout = null
  }
  emit('seek', line.time)
  void nextTick(() => scrollToCurrentLine('smooth'))
}

watch(
  () => props.trackId,
  (newTrackId) => {
    if (newTrackId) {
      void loadLyrics(newTrackId)
    } else {
      lyrics.value = []
    }
  },
  { immediate: true },
)

watch(currentLineIndex, (nextIdx, prevIdx) => {
  if (props.isVisible) {
    const jump = prevIdx < 0 || Math.abs(nextIdx - prevIdx) > 10
    void nextTick(() => scrollToCurrentLine(jump ? 'auto' : 'smooth'))
  }
})

watch(
  () => props.isVisible,
  (visible) => {
    if (visible) {
      void nextTick(() => scrollToCurrentLine('auto'))
    }
  },
)

onBeforeUnmount(() => {
  if (scrollTimeout !== null) {
    clearTimeout(scrollTimeout)
    scrollTimeout = null
  }
})

function getLineClass(index: number) {
  const isCurrent = index === currentLineIndex.value
  const isPast = index < currentLineIndex.value
  const alignClass = isLeftAligned.value ? 'text-left' : 'text-center'

  if (theme.value === 'amll-dark' || theme.value === 'amll-light') {
    return [
      alignClass,
      'amll-lyric-line font-bold tracking-tight text-2xl md:text-3xl lg:text-[2.1rem] leading-[1.22]',
      isCurrent
        ? 'amll-lyric-line--active scale-[1.02]'
        : isPast
          ? 'amll-lyric-line--past scale-[0.98]'
          : 'amll-lyric-line--upcoming scale-[0.98]',
    ]
  }

  if (theme.value === 'canvas-light') {
    return [
      alignClass,
      'leading-snug',
      isCurrent
        ? 'canvas-lyric-active text-2xl md:text-3xl font-semibold scale-[1.03]'
        : isPast
          ? 'canvas-lyric-past text-base md:text-lg'
          : 'canvas-lyric-upcoming text-lg md:text-xl hover:opacity-100',
    ]
  }

  if (theme.value === 'apple-music') {
    return [
      alignClass,
      'font-semibold tracking-wide text-xl md:text-3xl',
      isCurrent
        ? 'text-white opacity-100 scale-105 drop-shadow-[0_0_20px_rgba(255,255,255,0.28)]'
        : isPast
          ? 'text-white/40 opacity-35 scale-95 translate-y-0.5'
          : 'text-white/75 opacity-75 scale-98 hover:scale-100 hover:opacity-95',
    ]
  }

  if (theme.value === 'dark') {
    return [
      alignClass,
      isCurrent
        ? 'text-white font-bold text-2xl lg:text-3xl scale-105 opacity-100'
        : isPast
          ? 'text-white/25 text-lg lg:text-xl opacity-55 scale-95'
          : 'text-white/65 text-lg lg:text-xl opacity-75 hover:scale-[1.02] hover:text-white/90',
    ]
  }

  return [
    alignClass,
    isCurrent
      ? 'text-blue-600 font-bold text-2xl scale-105'
      : isPast
        ? 'text-gray-300 text-lg opacity-60'
        : 'text-gray-600 text-lg opacity-80 hover:scale-[1.02] hover:text-blue-500',
  ]
}

function getLineStyle(index: number) {
  const isCurrent = index === currentLineIndex.value
  const isPast = index < currentLineIndex.value
  const isNext = index === currentLineIndex.value + 1

  if (isAmll.value) {
    const dist = currentLineIndex.value < 0 ? 0 : Math.abs(index - currentLineIndex.value)
    const blurPx = isCurrent || dist <= 1 ? 0 : Math.min((dist - 1) * 0.75, 2.2)
    return {
      '--sweep': isCurrent ? lineSweepProgress(index).toFixed(4) : '0',
      '--amll-blur': `${blurPx.toFixed(2)}px`,
      opacity: isCurrent ? '1' : isPast ? '0.46' : isNext ? '0.84' : '0.62',
    } as Record<string, string>
  }

  if (theme.value === 'canvas-light') {
    return {
      opacity: isCurrent ? '1' : isPast ? '0.44' : isNext ? '0.82' : '0.68',
    }
  }

  if (theme.value === 'apple-music') {
    if (isCurrent) {
      return {
        textShadow: '0 0 36px rgba(255,255,255,0.45), 0 4px 12px rgba(0,0,0,0.28)',
        fontWeight: '700',
        letterSpacing: '-0.02em',
      }
    }
    if (isPast) {
      return { fontWeight: '400', opacity: '0.42', filter: 'blur(0.45px)' }
    }
    if (isNext) {
      return { fontWeight: '600', opacity: '0.82', textShadow: '0 0 18px rgba(255,255,255,0.2)' }
    }
    return { fontWeight: '500', opacity: '0.62' }
  }

  if (theme.value === 'dark') {
    return {
      textShadow: isCurrent ? '0 0 28px rgba(255,255,255,0.45)' : 'none',
    }
  }

  return {}
}
</script>

<template>
  <div class="flex h-full flex-col">
    <div v-if="showHeader" class="flex-shrink-0 border-b border-gray-200 p-4">
      <h3 class="text-lg font-semibold text-gray-900">{{ bi('歌词', 'Lyrics') }}</h3>
    </div>

    <div class="relative min-h-0 flex-1 overflow-hidden">
      <div
        v-if="theme === 'dark'"
        class="pointer-events-none absolute inset-x-0 top-0 z-10 h-12 bg-gradient-to-b from-black/50 to-transparent"
      />
      <div
        v-if="theme === 'dark'"
        class="pointer-events-none absolute inset-x-0 bottom-0 z-10 h-16 bg-gradient-to-t from-black/50 to-transparent"
      />

      <div v-if="loading" class="flex h-full items-center justify-center">
        <div
          class="h-8 w-8 animate-spin rounded-full border-b-2"
          :class="isDarkSurface ? 'border-white/80' : 'border-[#2A2622]'"
        />
      </div>

      <div v-else-if="error" class="flex h-full items-center justify-center p-4">
        <div class="text-center">
          <div :class="isDarkSurface ? 'text-white/85' : 'text-gray-600'" class="mb-2">{{ bi('无法加载歌词', 'Unable to load lyrics') }}</div>
          <div :class="isDarkSurface ? 'text-white/60' : 'text-gray-400'" class="text-sm">{{ error }}</div>
        </div>
      </div>

      <div v-else-if="!lyrics.length" class="flex h-full items-center justify-center">
        <div :class="isDarkSurface ? 'text-white/75' : 'text-gray-600'" class="text-center">
          <div class="mb-2">{{ bi('暂无歌词', 'No lyrics') }}</div>
          <div :class="isDarkSurface ? 'text-white/50' : 'text-gray-400'" class="text-sm">{{ bi('该歌曲暂时没有歌词信息', 'No lyrics are available for this track yet') }}</div>
        </div>
      </div>

      <div
        v-else
        ref="lyricsContainer"
        class="scrollbar-hide relative h-full overflow-x-hidden overflow-y-auto"
        :class="[
          theme === 'apple-music' || isAmll ? 'py-10 md:py-16' : 'py-8 md:py-12',
          isAmll ? 'amll-list' : '',
        ]"
        @scroll="handleScroll"
        @wheel.passive="markUserScrolling"
        @pointerdown.passive="markUserScrolling"
        @touchstart.passive="markUserScrolling"
        @touchend.passive="handleTouchEnd"
      >
        <div
          :class="[
            theme === 'apple-music' || isAmll
              ? 'space-y-6 md:space-y-8'
              : 'space-y-4 md:space-y-5',
            isLeftAligned ? 'px-2 md:px-6' : 'px-4 md:px-10',
          ]"
        >
          <button
            v-for="(line, index) in lyrics"
            :key="`${index}-${line.time}`"
            type="button"
            :data-active="index === currentLineIndex ? 'true' : undefined"
            class="lyric-row block w-full break-words cursor-pointer transition-all duration-500 ease-[cubic-bezier(0.22,1,0.36,1)]"
            :class="[isLeftAligned ? 'origin-left' : 'origin-center', ...getLineClass(index)]"
            :style="getLineStyle(index)"
            @click="handleLineClick(line)"
          >
            <span
              class="block"
              :class="isAmll && index === currentLineIndex ? 'amll-sweep-text' : ''"
            >
              {{ line.text }}
            </span>
            <span
              v-if="line.trans"
              class="mt-1 block font-normal tracking-normal"
              :class="[
                isAmll ? 'text-sm md:text-base' : 'text-xs md:text-sm',
                isDarkSurface ? 'text-white/65' : 'text-[#2A2622]/65',
              ]"
            >
              {{ line.trans }}
            </span>
          </button>

          <div :class="theme === 'apple-music' || isAmll ? 'h-48' : 'h-32'" />
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.scrollbar-hide {
  -ms-overflow-style: none;
  scrollbar-width: none;
}

.scrollbar-hide::-webkit-scrollbar {
  display: none;
}

.amll-lyric-line {
  filter: blur(var(--amll-blur, 0px));
}

.amll-list:hover .amll-lyric-line {
  filter: blur(0px) !important;
  opacity: 0.92 !important;
}

.amll-lyric-line--active {
  --amll-lit: #ffffff;
  --amll-unlit: rgba(255, 255, 255, 0.56);
}

.amll-sweep-text {
  background-image: linear-gradient(
    90deg,
    var(--amll-lit, #ffffff) calc(var(--sweep, 0) * 100%),
    var(--amll-unlit, rgba(255, 255, 255, 0.56)) calc(var(--sweep, 0) * 100% + 14%)
  );
  -webkit-background-clip: text;
  background-clip: text;
  -webkit-text-fill-color: transparent;
  color: transparent !important;
}
</style>

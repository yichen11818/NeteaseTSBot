<script setup lang="ts">
import { artworkUrl } from '../utils/artwork'
import { onMounted, onUnmounted, ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { apiGet, apiPost } from '../api'
import LyricsDisplay from '../components/LyricsDisplay.vue'
import { isFavoriteSong, toggleFavoriteSong } from '../utils/favorites'
import { 
  ArrowLeft, 
  Play, 
  Pause, 
  SkipBack, 
  SkipForward,
  Heart,
  MoreHorizontal,
  Shuffle,
  Repeat
} from 'lucide-vue-next'

const router = useRouter()

const trackId = ref<number>(0)
const currentTime = ref<number>(0)
const duration = ref<number>(0)
const artwork = ref<string>('')
const title = ref<string>('')
const artist = ref<string>('')
const album = ref<string>('')
const isPlaying = ref<boolean>(false)
const isLiked = ref<boolean>(false)
const isShuffled = ref<boolean>(false)
const repeatMode = ref<'none' | 'one' | 'all'>('none')

let timer: number | null = null

async function loadState() {
  try {
    const st = await apiGet<any>('/voice/status')
    trackId.value = Number(st?.track_id ?? 0)
    currentTime.value = Number(st?.current_time ?? 0)
    duration.value = Number(st?.duration ?? 0)
    artwork.value = String(st?.artwork_url || '')
    title.value = String(st?.now_playing_title || '')
    artist.value = String(st?.now_playing_artist || '')
    album.value = String(st?.now_playing_album || '')
    isPlaying.value = st?.state === 'playing'
    isShuffled.value = Boolean(st?.is_shuffled ?? false)
    repeatMode.value = st?.repeat_mode ?? 'none'
    isLiked.value = isFavoriteSong(trackId.value)
  } catch {
    // ignore
  }
}

const progressPercent = computed(() => {
  if (!duration.value) return 0
  return (currentTime.value / duration.value) * 100
})

function formatTime(seconds: number): string {
  if (!seconds || isNaN(seconds)) return '0:00'
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

function goBack() {
  router.back()
}

async function togglePlayPause() {
  try {
    if (isPlaying.value) {
      await apiPost('/voice/pause', {})
    } else {
      await apiPost('/voice/play', {})
    }
    await loadState()
  } catch (e) {
    console.error('Failed to toggle playback:', e)
  }
}

async function skipForward() {
  try {
    await apiPost('/voice/next', {})
    await loadState()
  } catch (e) {
    console.error('Failed to skip forward:', e)
  }
}

async function skipBackward() {
  try {
    await apiPost('/voice/previous', {})
    await loadState()
  } catch (e) {
    console.error('Failed to skip backward:', e)
  }
}

async function seekTo(event: MouseEvent) {
  try {
    const target = event.currentTarget as HTMLElement
    const rect = target.getBoundingClientRect()
    const percent = ((event.clientX - rect.left) / rect.width)
    const seekTime = percent * duration.value
    await apiPost('/voice/seek', { time: seekTime })
    currentTime.value = seekTime
  } catch (e) {
    console.error('Failed to seek:', e)
  }
}

async function toggleLike() {
  if (!trackId.value) return
  const liked = toggleFavoriteSong({
    id: trackId.value,
    name: title.value,
    ar: [{ name: artist.value }],
    al: {
      name: album.value,
      picUrl: artwork.value,
    },
  })
  isLiked.value = liked
}

async function toggleShuffle() {
  try {
    isShuffled.value = !isShuffled.value
    await apiPost('/voice/shuffle', { enabled: isShuffled.value })
    await loadState()
  } catch (e) {
    console.error('Failed to toggle shuffle:', e)
  }
}

async function toggleRepeat() {
  try {
    const modes: ('none' | 'one' | 'all')[] = ['none', 'all', 'one']
    const currentIndex = modes.indexOf(repeatMode.value)
    repeatMode.value = modes[(currentIndex + 1) % modes.length]
    await apiPost('/voice/repeat', { mode: repeatMode.value })
    await loadState()
  } catch (e) {
    console.error('Failed to toggle repeat:', e)
  }
}

onMounted(() => {
  void loadState()
  timer = window.setInterval(() => {
    void loadState()
  }, 1000)
})

onUnmounted(() => {
  if (timer !== null) {
    window.clearInterval(timer)
    timer = null
  }
})
// ── Playback page skins ──────────────────────────────────────────
import { onPlayerSkinChange, getCurrentPlayerSkin, playerSkinOption } from '../playerSkin'
import GradientCanvas from '../components/GradientCanvas.vue'
const playerSkin = ref(getCurrentPlayerSkin())
const isCanvasSkin = computed(() => playerSkin.value !== 'classic')
const activeSkin = computed(() => playerSkinOption(playerSkin.value))
const tagsHidden = ref(false)
const contrastBoost = ref(false)
const bandGradient = computed(() => {
  const stops = activeSkin.value.stops
  if (!stops.length) return 'linear-gradient(90deg, #cbd5e1, #94a3b8)'
  return `linear-gradient(90deg, ${stops.map((stop) => stop.hex).join(', ')})`
})
let stopSkinWatch: (() => void) | null = null
onMounted(() => {
  stopSkinWatch = onPlayerSkinChange((id) => {
    playerSkin.value = id
  })
})
onUnmounted(() => {
  stopSkinWatch?.()
})
</script>
<template>
  <div
    v-if="isCanvasSkin"
    class="lyrics-canvas relative h-full w-full overflow-hidden p-3 md:p-5"
    :style="{ backgroundColor: activeSkin.plate }"
  >
    <div class="relative h-full w-full overflow-hidden rounded-[26px]">
      <GradientCanvas :stops="activeSkin.stops" :plate="activeSkin.plate" />

      <div class="relative z-10 flex h-full flex-col">
        <div class="flex items-start justify-between px-4 pt-4 md:px-6">
          <div class="flex flex-wrap gap-2">
            <button
              class="rounded-full canvas-pill px-3 py-1.5 text-[11px] font-medium text-slate-700 shadow-sm backdrop-blur transition-colors "
              @click="tagsHidden = !tagsHidden"
            >
              {{ tagsHidden ? 'Show tags' : 'Hide tags' }}
            </button>
            <button
              class="rounded-full canvas-pill px-3 py-1.5 text-[11px] font-medium text-slate-700 shadow-sm backdrop-blur transition-colors "
              @click="contrastBoost = !contrastBoost"
            >
              Contrast
            </button>
            <RouterLink
              to="/themes"
              class="rounded-full canvas-pill px-3 py-1.5 text-[11px] font-medium text-slate-700 shadow-sm backdrop-blur transition-colors "
            >
              Frame
            </RouterLink>
          </div>

          <button
            class="grid h-9 w-9 place-items-center rounded-full canvas-pill text-slate-700 shadow-sm backdrop-blur transition-colors "
            aria-label="返回"
            @click="goBack"
          >
            <ArrowLeft :size="16" />
          </button>
        </div>

        <div
          v-if="!tagsHidden"
          class="pointer-events-none absolute right-5 top-[16%] hidden w-56 flex-col gap-7 md:flex"
        >
          <div
            v-for="(stop, index) in activeSkin.stops"
            :key="stop.hex"
            class="flex items-center justify-end gap-2 rounded-full canvas-pill px-3 py-1.5 shadow-sm backdrop-blur"
            :style="{ marginRight: `${(index % 2) * 22}px` }"
          >
            <span class="h-3 w-3 rounded-full ring-1 ring-black/10" :style="{ backgroundColor: stop.hex }"></span>
            <span class="text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-600">{{ stop.name }}</span>
            <span class="font-mono text-[10px] text-slate-400">{{ stop.hex.toUpperCase() }}</span>
          </div>
        </div>

        <main class="flex min-h-0 flex-1 flex-col items-center justify-center px-6 text-center">
          <h1
            class="max-w-4xl font-serif text-4xl leading-[1.05] tracking-tight text-slate-900 md:text-6xl lg:text-7xl"
            :class="contrastBoost ? 'font-medium' : ''"
          >
            {{ title || '暂无播放' }}
          </h1>
          <p class="mt-4 text-[11px] uppercase tracking-[0.28em] text-slate-500">
            {{ artist || '选择一首歌开始' }}
          </p>

          <div class="mt-8 w-full max-w-2xl">
            <LyricsDisplay
              v-if="trackId"
              :track-id="trackId"
              :current-time="currentTime"
              :is-visible="true"
              theme="light"
              class="selectable max-h-[28vh]"
            />
          </div>
        </main>

        <footer class="px-4 pb-4 md:px-6 md:pb-5">
          <div class="mx-auto w-full max-w-3xl">
            <div class="relative h-5 cursor-pointer" @click="seekTo">
              <div
                class="absolute inset-x-0 top-1/2 h-2.5 -translate-y-1/2 rounded-full"
                :style="{ background: bandGradient }"
              ></div>
              <span
                class="absolute top-1/2 h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-white bg-transparent shadow"
                :style="{ left: `${progressPercent}%` }"
              ></span>
            </div>

            <div class="mt-1 flex items-center justify-between text-[10px] font-mono tabular-nums text-slate-500">
              <span>{{ formatTime(currentTime) }}</span>
              <span>{{ formatTime(duration) }}</span>
            </div>

            <div class="mt-2 flex items-center justify-between">
              <button
                class="grid h-8 w-8 place-items-center rounded-full canvas-pill text-slate-600 shadow-sm backdrop-blur transition-colors "
                :class="isShuffled ? 'text-slate-900' : ''"
                aria-label="随机播放"
                @click="toggleShuffle"
              >
                <Shuffle :size="15" />
              </button>

              <div class="flex items-center gap-3">
                <button
                  class="grid h-9 w-9 place-items-center rounded-full canvas-pill text-slate-600 shadow-sm backdrop-blur transition-colors "
                  aria-label="上一首"
                  @click="skipBackward"
                >
                  <SkipBack :size="17" />
                </button>

                <button
                  class="lyrics-play-btn grid h-12 w-12 place-items-center rounded-full shadow-[0_10px_30px_rgba(0,0,0,0.18)] transition-transform hover:scale-[1.03]"
                  :aria-label="isPlaying ? '暂停' : '播放'"
                  @click="togglePlayPause"
                >
                  <Pause v-if="isPlaying" :size="20" />
                  <Play v-else :size="20" class="ml-0.5" />
                </button>

                <button
                  class="grid h-9 w-9 place-items-center rounded-full canvas-pill text-slate-600 shadow-sm backdrop-blur transition-colors "
                  aria-label="下一首"
                  @click="skipForward"
                >
                  <SkipForward :size="17" />
                </button>
              </div>

              <button
                class="grid h-8 w-8 place-items-center rounded-full canvas-pill text-slate-600 shadow-sm backdrop-blur transition-colors "
                :class="repeatMode !== 'none' ? 'text-slate-900' : ''"
                aria-label="循环模式"
                @click="toggleRepeat"
              >
                <Repeat1 v-if="repeatMode === 'one'" :size="15" />
                <Repeat v-else :size="15" />
              </button>
            </div>
          </div>
        </footer>
      </div>
    </div>
  </div>

  <div class="relative h-full w-full overflow-hidden bg-black" v-else>
    <!-- Dynamic fluid background (Simulated Color Extraction) -->
    <img
      v-if="artwork"
      referrerpolicy="no-referrer"
      :src="artworkUrl(artwork)"
      alt=""
      aria-hidden="true"
      class="absolute inset-0 h-full w-full object-cover transition-all duration-1000 ease-in-out transform scale-110 filter blur-[100px] opacity-60"
    />
    <div v-else class="absolute inset-0 bg-gradient-to-br from-[#667eea] to-[#764ba2] opacity-60"></div>
    
    <!-- Gradient Overlay: Shows color at top, fades to solid black at bottom -->
    <div class="absolute inset-0 bg-gradient-to-b from-black/10 via-black/40 to-black"></div>

    
    <!-- Animated background particles (enhanced) -->
    <div class="absolute inset-0 overflow-hidden opacity-40 pointer-events-none">
      <!-- Large floating orbs -->
      <div class="absolute top-1/4 left-1/4 w-[600px] h-[600px] bg-gradient-to-r from-blue-500/30 to-purple-500/30 rounded-full blur-[120px] animate-pulse"></div>
      <div class="absolute bottom-1/3 right-1/3 w-[500px] h-[500px] bg-gradient-to-r from-pink-500/30 to-orange-500/30 rounded-full blur-[100px] animate-pulse" style="animation-delay: 2s;"></div>
      <div class="absolute top-1/2 right-1/4 w-[400px] h-[400px] bg-gradient-to-r from-green-500/20 to-teal-500/20 rounded-full blur-[80px] animate-pulse" style="animation-delay: 4s;"></div>
      
      <!-- Small floating particles -->
      <div class="absolute top-1/3 left-1/2 w-20 h-20 bg-white/10 rounded-full blur-sm animate-bounce" style="animation-duration: 3s;"></div>
      <div class="absolute bottom-1/4 left-1/3 w-16 h-16 bg-white/8 rounded-full blur-sm animate-bounce" style="animation-duration: 4s; animation-delay: 1s;"></div>
      <div class="absolute top-2/3 right-1/2 w-24 h-24 bg-white/12 rounded-full blur-sm animate-bounce" style="animation-duration: 3.5s; animation-delay: 2s;"></div>
      
      <!-- Moving light beams -->
      <div class="absolute top-0 left-0 w-full h-1 bg-gradient-to-r from-transparent via-white/20 to-transparent animate-pulse"></div>
      <div class="absolute bottom-0 left-0 w-full h-1 bg-gradient-to-r from-transparent via-white/15 to-transparent animate-pulse" style="animation-delay: 1s;"></div>
      <div class="absolute top-0 left-0 w-1 h-full bg-gradient-to-b from-transparent via-white/10 to-transparent animate-pulse" style="animation-delay: 0.5s;"></div>
      <div class="absolute top-0 right-0 w-1 h-full bg-gradient-to-b from-transparent via-white/10 to-transparent animate-pulse" style="animation-delay: 1.5s;"></div>
    </div>

    <div class="relative h-full flex flex-col z-10">
      <!-- Minimal header -->
      <header class="flex-shrink-0 flex items-center justify-between px-6 py-6 md:px-10 md:py-8">
        <button
          @click="goBack"
          class="p-3 rounded-full bg-white/10 backdrop-blur-md text-white/90 hover:bg-white/20 hover:text-white transition-all duration-300 group"
        >
          <ArrowLeft :size="20" class="group-hover:-translate-x-0.5 transition-transform" />
        </button>
        
        <!-- Track Info (Mobile Only - Small) -->
        <div class="md:hidden flex flex-col items-center flex-1 mx-4 opacity-80">
          <div class="text-white text-xs font-semibold tracking-wider uppercase">Now Playing</div>
        </div>
        
        <div class="w-10 md:hidden"></div> <!-- Spacer -->
      </header>

      <!-- Main content -->
      <div class="flex-1 min-h-0 w-full max-w-7xl mx-auto px-4 md:px-10 pb-4 md:pb-8 flex flex-col md:flex-row gap-4 md:gap-16 items-center md:items-start justify-center">
        
        <!-- Left Side: Album Art & Info (Desktop) -->
        <div class="hidden md:flex flex-col gap-8 w-full max-w-sm lg:max-w-md sticky top-24 h-full max-h-[calc(100vh-8rem)]">
          <!-- Album Artwork -->
          <div class="relative aspect-square w-full rounded-2xl shadow-2xl overflow-hidden ring-1 ring-white/10 flex-shrink-0">
            <img 
              v-if="artwork" 
              referrerpolicy="no-referrer"
              :src="artworkUrl(artwork)"
              :alt="title" 
              class="w-full h-full object-cover transition-transform duration-700 hover:scale-105" 
            />
            <div v-else class="w-full h-full bg-gradient-to-br from-gray-800 to-gray-900 flex items-center justify-center">
              <div class="text-white/20 text-6xl">🎵</div>
            </div>
          </div>
          
          <!-- Track Details -->
          <div class="space-y-2 flex-shrink-0">
            <h1 class="text-3xl lg:text-4xl font-bold text-white tracking-tight leading-tight line-clamp-2">
              {{ title || '暂无播放' }}
            </h1>
            <div class="text-xl text-white/60 font-medium line-clamp-1">
              {{ artist }}
            </div>
            <div class="text-white/40 text-sm font-medium line-clamp-1">
              {{ album }}
            </div>
          </div>
          
          <!-- Desktop Controls -->
          <div class="flex-1"></div> <!-- Spacer to push controls down -->
          
          <!-- Integrated Player Controls -->
          <div class="bg-white/10 backdrop-blur-md rounded-2xl p-6 border border-white/5 shadow-xl">
            <!-- Progress Bar -->
            <div class="flex items-center gap-3 text-xs text-white/50 font-mono mb-4">
              <span class="w-10 text-right">{{ formatTime(currentTime) }}</span>
              <div 
                class="flex-1 h-1 bg-white/10 rounded-full cursor-pointer relative group"
                @click="seekTo"
              >
                <div 
                  class="absolute top-0 left-0 h-full bg-white rounded-full opacity-80 group-hover:opacity-100 transition-all"
                  :style="{ width: `${progressPercent}%` }"
                ></div>
                <div 
                  class="absolute top-1/2 -translate-y-1/2 w-3 h-3 bg-white rounded-full shadow-lg opacity-0 group-hover:opacity-100 transition-opacity"
                  :style="{ left: `${progressPercent}%`, transform: 'translate(-50%, -50%)' }"
                ></div>
              </div>
              <span class="w-10">{{ formatTime(duration) }}</span>
            </div>

            <!-- Buttons -->
            <div class="flex items-center justify-between">
              <button 
                @click="toggleShuffle"
                :class="[
                  'p-2 transition-colors rounded-full hover:bg-white/10 active:scale-95',
                  isShuffled ? 'text-blue-400 bg-white/10' : 'text-white/40 hover:text-white'
                ]"
                title="随机播放"
              >
                <Shuffle :size="20" />
              </button>
              
              <div class="flex items-center gap-6">
                <button 
                  @click="skipBackward"
                  class="text-white/70 hover:text-white transition-colors p-2 hover:scale-110 active:scale-95 transform duration-200"
                >
                  <SkipBack :size="28" fill="currentColor" />
                </button>
                
                <button 
                  @click="togglePlayPause"
                  class="bg-white text-black rounded-full p-4 hover:scale-105 active:scale-95 transition-all shadow-lg"
                >
                  <Play v-if="!isPlaying" :size="28" fill="currentColor" class="ml-1" />
                  <Pause v-else :size="28" fill="currentColor" />
                </button>
                
                <button 
                  @click="skipForward"
                  class="text-white/70 hover:text-white transition-colors p-2 hover:scale-110 active:scale-95 transform duration-200"
                >
                  <SkipForward :size="28" fill="currentColor" />
                </button>
              </div>
              
              <div class="flex items-center gap-2">
                <button 
                  @click="toggleRepeat"
                  :class="[
                    'p-2 transition-colors rounded-full relative hover:bg-white/10 active:scale-95',
                    repeatMode !== 'none' ? 'text-blue-400 bg-white/10' : 'text-white/40 hover:text-white'
                  ]"
                  title="循环播放"
                >
                  <Repeat :size="20" />
                  <span 
                    v-if="repeatMode === 'one'"
                    class="absolute top-1 right-1 w-2.5 h-2.5 bg-blue-500 text-white text-[8px] rounded-full flex items-center justify-center font-bold"
                  >1</span>
                </button>

                <button 
                  @click="toggleLike"
                  :class="[
                    'p-2 transition-colors active:scale-95',
                    isLiked ? 'text-red-500' : 'text-white/40 hover:text-white'
                  ]"
                  title="收藏"
                >
                  <Heart :size="20" :fill="isLiked ? 'currentColor' : 'none'" />
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- Right Side: Lyrics -->
        <div class="flex-1 h-full w-full max-w-5xl relative flex flex-col">
          <LyricsDisplay
            :key="trackId"
            :track-id="trackId"
            :current-time="currentTime"
            :is-visible="true"
            :show-header="false"
            theme="apple-music"
            class="selectable flex-1 mask-gradient pb-32 md:pb-0"
          />
          
          <!-- Mobile Player Controls (Fixed Bottom) -->
          <div class="md:hidden fixed bottom-0 left-0 right-0 p-4 pb-[calc(env(safe-area-inset-bottom)+1rem)] z-50 bg-gradient-to-t from-black via-black/80 to-transparent">
            <div class="bg-white/10 backdrop-blur-xl rounded-2xl p-4 border border-white/5 shadow-2xl">
              <!-- Mobile Track Info -->
              <div class="flex items-center justify-between mb-4">
                <div class="min-w-0 flex-1">
                  <div class="text-white font-bold truncate text-lg">{{ title }}</div>
                  <div class="text-white/60 text-sm truncate">{{ artist }}</div>
                </div>
                <button 
                  @click="toggleLike"
                  :class="[
                    'p-2 transition-colors',
                    isLiked ? 'text-red-500' : 'text-white/40 hover:text-white'
                  ]"
                >
                  <Heart :size="24" :fill="isLiked ? 'currentColor' : 'none'" />
                </button>
              </div>

              <!-- Mobile Progress -->
              <div 
                class="h-1 bg-white/10 rounded-full cursor-pointer relative mb-4"
                @click="seekTo"
              >
                <div 
                  class="absolute top-0 left-0 h-full bg-white rounded-full"
                  :style="{ width: `${progressPercent}%` }"
                ></div>
              </div>

              <!-- Mobile Buttons -->
              <div class="flex items-center justify-around">
                <button 
                  @click="toggleShuffle"
                  :class="[
                    'p-2 transition-colors rounded-full active:scale-95',
                    isShuffled ? 'text-blue-400 bg-white/10' : 'text-white/40 hover:text-white'
                  ]"
                >
                  <Shuffle :size="20" />
                </button>
                <button @click="skipBackward" class="text-white/80 p-2 active:scale-95 transition-transform">
                  <SkipBack :size="24" fill="currentColor" />
                </button>
                <button 
                  @click="togglePlayPause"
                  class="bg-white text-black rounded-full p-3 shadow-lg active:scale-95 transition-transform"
                >
                  <Play v-if="!isPlaying" :size="24" fill="currentColor" class="ml-0.5" />
                  <Pause v-else :size="24" fill="currentColor" />
                </button>
                <button @click="skipForward" class="text-white/80 p-2 active:scale-95 transition-transform">
                  <SkipForward :size="24" fill="currentColor" />
                </button>
                <button 
                  @click="toggleRepeat"
                  :class="[
                    'p-2 transition-colors rounded-full relative active:scale-95',
                    repeatMode !== 'none' ? 'text-blue-400 bg-white/10' : 'text-white/40 hover:text-white'
                  ]"
                >
                  <Repeat :size="20" />
                  <span 
                    v-if="repeatMode === 'one'"
                    class="absolute top-1 right-1 w-2.5 h-2.5 bg-blue-500 text-white text-[8px] rounded-full flex items-center justify-center font-bold"
                  >1</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

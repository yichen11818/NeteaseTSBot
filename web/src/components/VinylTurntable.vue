<script setup lang="ts">
import { ref, watch } from 'vue'
import { artworkUrl } from '../utils/artwork'
import { useI18n } from '../i18n'

const { bi } = useI18n()

const props = defineProps<{
  artwork: string
  title: string
  artist: string
  isPlaying: boolean
  lightText: boolean
  accentHex: string
  fallbackCover: string
}>()

const emit = defineEmits<{
  'toggle-play': []
}>()

const imgFailed = ref(false)
watch(() => props.artwork, () => {
  imgFailed.value = false
})
</script>

<template>
  <div class="relative mx-auto flex w-full max-w-[220px] flex-col items-center select-none sm:max-w-[250px] lg:max-w-[380px]">
    <!-- Subtle turntable plinth glow -->
    <div
      class="pointer-events-none absolute inset-4 rounded-full blur-2xl transition-opacity duration-700"
      :style="{
        background: accentHex,
        opacity: isPlaying ? 0.35 : 0.14,
      }"
    />

    <!-- Turntable platter + vinyl record -->
    <button
      type="button"
      class="group relative aspect-square w-full cursor-pointer rounded-full p-2.5 focus:outline-none"
      :aria-label="isPlaying ? bi('暂停黑胶播放', 'Pause vinyl playback') : bi('开始黑胶播放', 'Start vinyl playback')"
      :title="isPlaying ? bi('点击黑胶盘面暂停', 'Click record to pause') : bi('点击黑胶盘面播放', 'Click record to play')"
      @click="emit('toggle-play')"
    >
      <!-- Outer chrome bezel -->
      <span
        class="absolute inset-0 rounded-full shadow-[0_26px_64px_rgba(0,0,0,0.46)] ring-1"
        :class="lightText ? 'bg-gradient-to-br from-white/25 via-white/5 to-black/45 ring-white/25' : 'bg-gradient-to-br from-white/80 via-slate-200/70 to-slate-400/70 ring-black/15'"
      />

      <!-- Rotating vinyl platter -->
      <span
        class="vinyl-disc relative block h-full w-full overflow-hidden rounded-full shadow-inner"
        :class="isPlaying ? 'is-playing' : 'is-paused'"
      >
        <!-- Vinyl grooves + matte black lacquer -->
        <span class="vinyl-grooves absolute inset-0 rounded-full" />
        <!-- Anisotropic dual-lobe specular sheen -->
        <span class="vinyl-sheen absolute inset-0 rounded-full" />
        <!-- Inner rim highlight -->
        <span class="absolute inset-[18%] rounded-full border border-white/10" />

        <!-- Circular album center label -->
        <span class="absolute left-1/2 top-1/2 h-[42%] w-[42%] -translate-x-1/2 -translate-y-1/2 overflow-hidden rounded-full border-4 border-[#161618] bg-[#1e1e22] shadow-lg">
          <img
            v-if="artwork && !imgFailed"
            referrerpolicy="no-referrer"
            :src="artworkUrl(artwork)"
            :alt="title || 'Album cover'"
            class="h-full w-full object-cover"
            @error="imgFailed = true"
          />
          <img
            v-else
            :src="fallbackCover"
            alt=""
            class="h-full w-full object-cover"
          />
        </span>

        <!-- Spindle cap -->
        <span class="absolute left-1/2 top-1/2 h-4 w-4 -translate-x-1/2 -translate-y-1/2 rounded-full border border-white/40 bg-gradient-to-br from-zinc-200 via-zinc-400 to-zinc-700 shadow" />
        <span class="absolute left-1/2 top-1/2 h-1.5 w-1.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-black/75" />
      </span>
    </button>

    <!-- Articulated metallic tonearm -->
    <div
      class="vinyl-tonearm pointer-events-none absolute -right-1 -top-2 z-20 h-[56%] w-[36%]"
      :class="isPlaying ? 'is-engaged' : ''"
      aria-hidden="true"
    >
      <svg viewBox="0 0 120 190" class="h-full w-full drop-shadow-[0_10px_18px_rgba(0,0,0,0.45)]">
        <defs>
          <linearGradient id="armMetal" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stop-color="#f1f5f9" />
            <stop offset="50%" stop-color="#94a3b8" />
            <stop offset="100%" stop-color="#475569" />
          </linearGradient>
        </defs>
        <!-- Gimbal base -->
        <circle cx="88" cy="28" r="20" fill="#1e293b" stroke="rgba(255,255,255,0.28)" stroke-width="2" />
        <circle cx="88" cy="28" r="12" fill="url(#armMetal)" />
        <!-- Counterweight -->
        <rect x="81" y="4" width="14" height="14" rx="3" fill="#334155" stroke="rgba(255,255,255,0.25)" />
        <!-- S-shaped tonearm tube -->
        <path
          d="M 88 28 L 80 88 C 77 108 66 122 50 138 L 36 154"
          fill="none"
          stroke="url(#armMetal)"
          stroke-width="5.5"
          stroke-linecap="round"
        />
        <!-- Headshell + crimson stylus -->
        <g transform="translate(36 154) rotate(36)">
          <rect x="-7" y="-2" width="14" height="24" rx="2.5" fill="#111827" stroke="rgba(255,255,255,0.25)" stroke-width="1.2" />
          <circle cx="0" cy="18" r="2.2" fill="#f43f5e" />
        </g>
      </svg>
    </div>

    <div class="mt-2.5 text-center lg:mt-3">
      <div
        class="font-mono text-[10px] uppercase tracking-[0.26em]"
        :class="lightText ? 'text-white/75' : 'text-[#1F2329]/75'"
      >
        {{ isPlaying ? '33 1/3 RPM · PLAYING' : 'TONEARM PARKED · PAUSED' }}
      </div>
    </div>
  </div>
</template>

<style scoped>
.vinyl-disc {
  background: #0b0b0d;
  animation: vinyl-spin 18s linear infinite;
}

.vinyl-disc.is-paused {
  animation-play-state: paused;
}

.vinyl-disc.is-playing {
  animation-play-state: running;
}

.vinyl-grooves {
  background: repeating-radial-gradient(
    circle at 50% 50%,
    rgba(255, 255, 255, 0.05) 0px,
    rgba(255, 255, 255, 0.05) 1px,
    rgba(0, 0, 0, 0.72) 2px,
    rgba(16, 16, 20, 0.92) 3.4px
  );
}

.vinyl-sheen {
  background: conic-gradient(
    from 25deg at 50% 50%,
    rgba(255, 255, 255, 0) 0deg,
    rgba(255, 255, 255, 0.16) 24deg,
    rgba(255, 255, 255, 0) 56deg,
    rgba(255, 255, 255, 0) 170deg,
    rgba(255, 255, 255, 0.14) 200deg,
    rgba(255, 255, 255, 0) 238deg
  );
  mix-blend-mode: screen;
}

.vinyl-tonearm {
  transform-origin: 73.3% 14.7%;
  transform: rotate(-6deg);
  transition: transform 0.65s cubic-bezier(0.34, 1.35, 0.64, 1);
}

.vinyl-tonearm.is-engaged {
  transform: rotate(14deg);
}
</style>

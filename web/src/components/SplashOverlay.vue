<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { hostStorageKey } from '../hostRuntime'

const props = withDefaults(
  defineProps<{
    appName?: string
    appIcon?: string
    subtitle?: string
  }>(),
  {
    appName: 'Yumi TSBot',
    appIcon: '',
    subtitle: 'Music Console',
  },
)

const STORAGE_KEY = hostStorageKey('tsbot-splash-shown')
const visible = ref(false)
const exiting = ref(false)
let exitTimer: number | null = null
let removeTimer: number | null = null

function clearTimers() {
  if (exitTimer !== null) {
    window.clearTimeout(exitTimer)
    exitTimer = null
  }
  if (removeTimer !== null) {
    window.clearTimeout(removeTimer)
    removeTimer = null
  }
}

function dismissNow() {
  if (!visible.value || exiting.value) return
  clearTimers()
  exiting.value = true
  removeTimer = window.setTimeout(() => {
    visible.value = false
    exiting.value = false
  }, 420)
}

function playSplash(force = false) {
  if (typeof window === 'undefined') return
  const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches
  if (!force) {
    if (reducedMotion) return
    try {
      if (window.sessionStorage.getItem(STORAGE_KEY) === '1') return
      window.sessionStorage.setItem(STORAGE_KEY, '1')
    } catch {
      // Ignore storage restrictions
    }
  }
  clearTimers()
  exiting.value = false
  visible.value = true
  exitTimer = window.setTimeout(() => {
    dismissNow()
  }, reducedMotion ? 220 : 950)
}

function handleReplayEvent() {
  playSplash(true)
}

function handleKeydown(e: KeyboardEvent) {
  if (visible.value && (e.key === 'Escape' || e.key === 'Enter' || e.key === ' ')) {
    dismissNow()
  }
}

onMounted(() => {
  playSplash(false)
  window.addEventListener('tsbot:replay-splash', handleReplayEvent)
  window.addEventListener('keydown', handleKeydown)
})

onBeforeUnmount(() => {
  clearTimers()
  window.removeEventListener('tsbot:replay-splash', handleReplayEvent)
  window.removeEventListener('keydown', handleKeydown)
})
</script>

<template>
  <Teleport to="body">
    <div
      v-if="visible"
      class="tsbot-splash-overlay"
      :class="{ 'is-exiting': exiting }"
      role="status"
      aria-live="polite"
      :aria-label="props.appName"
      @click="dismissNow"
    >
      <div class="tsbot-splash-aura" aria-hidden="true" />
      <div class="tsbot-splash-content">
        <div class="tsbot-splash-badge">
          <img
            v-if="props.appIcon"
            :src="props.appIcon"
            alt=""
            class="h-full w-full rounded-[20px] object-cover"
          />
          <svg
            v-else
            viewBox="0 0 36 36"
            fill="none"
            xmlns="http://www.w3.org/2000/svg"
            class="h-full w-full"
            aria-hidden="true"
          >
            <defs>
              <linearGradient id="tsbot-splash-bg" x1="4" y1="2" x2="32" y2="34" gradientUnits="userSpaceOnUse">
                <stop offset="0%" style="stop-color: var(--t-accent, #2563eb)" />
                <stop offset="100%" style="stop-color: var(--t-accentStrong, #1d4ed8)" />
              </linearGradient>
              <linearGradient id="tsbot-splash-sheen" x1="18" y1="0.5" x2="18" y2="18" gradientUnits="userSpaceOnUse">
                <stop offset="0%" stop-color="#ffffff" stop-opacity="0.22" />
                <stop offset="100%" stop-color="#ffffff" stop-opacity="0" />
              </linearGradient>
            </defs>
            <rect x="0.5" y="0.5" width="35" height="35" rx="10" fill="url(#tsbot-splash-bg)" />
            <rect x="0.5" y="0.5" width="35" height="35" rx="10" fill="url(#tsbot-splash-sheen)" />
            <rect class="splash-bar splash-bar-1" x="8.4" y="14.6" width="3.4" height="6.8" rx="1.7" fill="currentColor" opacity="0.82" />
            <rect class="splash-bar splash-bar-2" x="13.67" y="9.6" width="3.4" height="16.8" rx="1.7" fill="currentColor" />
            <rect class="splash-bar splash-bar-3" x="18.93" y="12.2" width="3.4" height="11.6" rx="1.7" fill="currentColor" opacity="0.94" />
            <rect class="splash-bar splash-bar-4" x="24.2" y="15.1" width="3.4" height="5.8" rx="1.7" fill="currentColor" opacity="0.82" />
          </svg>
        </div>

        <h1 class="tsbot-splash-title">{{ props.appName }}</h1>
        <p class="tsbot-splash-sub">{{ props.subtitle }}</p>

        <div class="tsbot-splash-progress" aria-hidden="true">
          <div class="tsbot-splash-progress-fill" />
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.tsbot-splash-overlay {
  position: fixed;
  inset: 0;
  z-index: 9999;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--t-page, #f6f7fb);
  color: var(--t-text, #111827);
  overflow: hidden;
  cursor: pointer;
  transition:
    opacity 420ms cubic-bezier(0.22, 1, 0.36, 1),
    transform 420ms cubic-bezier(0.22, 1, 0.36, 1),
    filter 420ms cubic-bezier(0.22, 1, 0.36, 1);
}

.tsbot-splash-overlay.is-exiting {
  opacity: 0;
  transform: scale(1.035);
  filter: blur(8px);
  pointer-events: none;
}

.tsbot-splash-aura {
  position: absolute;
  width: min(560px, 90vw);
  height: min(560px, 90vw);
  border-radius: 9999px;
  background: radial-gradient(
    circle,
    color-mix(in srgb, var(--t-accent, #2563eb) 22%, transparent) 0%,
    color-mix(in srgb, var(--t-accentStrong, #1d4ed8) 8%, transparent) 42%,
    transparent 70%
  );
  animation: splash-aura-bloom 900ms cubic-bezier(0.22, 1, 0.36, 1) forwards;
  pointer-events: none;
}

.tsbot-splash-content {
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  text-align: center;
  gap: 12px;
  padding: 24px;
}

.tsbot-splash-badge {
  width: 78px;
  height: 78px;
  border-radius: 22px;
  color: var(--t-accentInk, #ffffff);
  box-shadow:
    0 20px 44px -16px color-mix(in srgb, var(--t-accent, #2563eb) 48%, transparent),
    0 4px 12px rgba(0, 0, 0, 0.12);
  animation: splash-badge-in 620ms cubic-bezier(0.16, 1, 0.3, 1) both;
}

.splash-bar {
  transform-box: fill-box;
  transform-origin: center;
  animation: splash-bar-pulse 720ms cubic-bezier(0.22, 1, 0.36, 1) both;
}
.splash-bar-1 { animation-delay: 80ms; }
.splash-bar-2 { animation-delay: 150ms; }
.splash-bar-3 { animation-delay: 220ms; }
.splash-bar-4 { animation-delay: 290ms; }

.tsbot-splash-title {
  margin-top: 6px;
  font-size: 1.4rem;
  font-weight: 700;
  letter-spacing: -0.02em;
  color: var(--t-text, #111827);
  animation: splash-text-up 560ms cubic-bezier(0.22, 1, 0.36, 1) 140ms both;
}

.tsbot-splash-sub {
  font-size: 0.85rem;
  color: var(--t-muted, #526071);
  letter-spacing: 0.04em;
  animation: splash-text-up 560ms cubic-bezier(0.22, 1, 0.36, 1) 210ms both;
}

.tsbot-splash-progress {
  margin-top: 10px;
  width: 132px;
  height: 3px;
  border-radius: 9999px;
  background: color-mix(in srgb, var(--t-border, #e1e6ef) 80%, transparent);
  overflow: hidden;
  animation: splash-text-up 500ms ease-out 220ms both;
}

.tsbot-splash-progress-fill {
  height: 100%;
  width: 100%;
  border-radius: 9999px;
  background: linear-gradient(90deg, var(--t-accent, #2563eb), var(--t-accentStrong, #1d4ed8));
  transform-origin: left center;
  animation: splash-progress-sweep 880ms cubic-bezier(0.22, 1, 0.36, 1) 80ms both;
}

@keyframes splash-aura-bloom {
  0% { opacity: 0; transform: scale(0.65); }
  55% { opacity: 1; transform: scale(1.04); }
  100% { opacity: 0.9; transform: scale(1); }
}

@keyframes splash-badge-in {
  0% { opacity: 0; transform: translateY(18px) scale(0.82); }
  100% { opacity: 1; transform: translateY(0) scale(1); }
}

@keyframes splash-bar-pulse {
  0% { transform: scaleY(0.25); opacity: 0.3; }
  55% { transform: scaleY(1.18); opacity: 1; }
  100% { transform: scaleY(1); }
}

@keyframes splash-text-up {
  0% { opacity: 0; transform: translateY(12px); }
  100% { opacity: 1; transform: translateY(0); }
}

@keyframes splash-progress-sweep {
  0% { transform: scaleX(0); }
  100% { transform: scaleX(1); }
}

@media (prefers-reduced-motion: reduce) {
  .tsbot-splash-overlay,
  .tsbot-splash-aura,
  .tsbot-splash-badge,
  .splash-bar,
  .tsbot-splash-title,
  .tsbot-splash-sub,
  .tsbot-splash-progress-fill {
    animation: none !important;
    transition-duration: 120ms !important;
  }
}
</style>

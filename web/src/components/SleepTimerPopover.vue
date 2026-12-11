<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { Check, Loader2, Moon, Timer, TimerOff, X } from 'lucide-vue-next'
import { apiDelete, apiGet, apiPut } from '../api'
import { onRealtimeEvent, sseConnected } from '../composables/useRealtimeEvents'
import { useI18n } from '../i18n'

const props = withDefaults(
  defineProps<{
    surface?: 'console' | 'canvas'
  }>(),
  {
    surface: 'console',
  },
)

const { bi } = useI18n()

type SleepMode = 'off' | 'minutes' | 'after_track'

const PRESET_MINUTES = [15, 30, 45, 60, 90] as const
const POPOVER_WIDTH_PX = 296

const triggerRef = ref<HTMLElement | null>(null)
const open = ref(false)
const loading = ref(false)
const busy = ref(false)
const active = ref(false)
const mode = ref<SleepMode>('off')
const remainingSeconds = ref(0)
const customMinutes = ref('')
const errorMessage = ref('')
const popoverStyle = ref<Record<string, string>>({})

let countdownTimer: number | null = null
let fallbackSyncTimer: number | null = null
let errorTimer: number | null = null

function formatCountdown(seconds: number): string {
  const safe = Math.max(0, Math.floor(seconds))
  const hours = Math.floor(safe / 3600)
  const mins = Math.floor((safe % 3600) / 60)
  const secs = safe % 60
  if (hours > 0) {
    return `${hours}:${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`
  }
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

const badgeText = computed(() => {
  if (!active.value) return ''
  if (mode.value === 'after_track') {
    return bi('1曲', '1 trk')
  }
  return formatCountdown(remainingSeconds.value)
})

const triggerTitle = computed(() => {
  if (!active.value) return bi('睡眠定时', 'Sleep Timer')
  if (mode.value === 'after_track') {
    return bi('睡眠定时：播完当前曲目后停止', 'Sleep timer: stop after current track')
  }
  return bi(`睡眠定时：剩余 ${formatCountdown(remainingSeconds.value)}`, `Sleep timer: ${formatCountdown(remainingSeconds.value)} remaining`)
})

function showError(message: string) {
  errorMessage.value = message
  if (errorTimer !== null) window.clearTimeout(errorTimer)
  errorTimer = window.setTimeout(() => {
    if (errorMessage.value === message) errorMessage.value = ''
    errorTimer = null
  }, 4000)
}

function parseEpochMs(raw: unknown): number | null {
  if (typeof raw === 'number' && Number.isFinite(raw) && raw > 0) {
    return raw < 1e12 ? raw * 1000 : raw
  }
  if (typeof raw === 'string' && raw.trim()) {
    const asNum = Number(raw)
    if (Number.isFinite(asNum) && asNum > 0) {
      return asNum < 1e12 ? asNum * 1000 : asNum
    }
    const parsed = Date.parse(raw)
    if (Number.isFinite(parsed)) return parsed
  }
  return null
}

function applyTimerPayload(payload: any) {
  if (!payload || typeof payload !== 'object') return
  const raw =
    payload.sleep_timer && typeof payload.sleep_timer === 'object'
      ? payload.sleep_timer
      : payload

  const rawMode = String(raw.mode ?? '').trim().toLowerCase()
  const isAfterTrack = rawMode === 'after_track' || raw.after_track === true
  const explicitActive =
    typeof raw.active === 'boolean'
      ? raw.active
      : typeof raw.enabled === 'boolean'
        ? raw.enabled
        : undefined

  let seconds = 0
  if (typeof raw.remaining_seconds === 'number' && Number.isFinite(raw.remaining_seconds)) {
    seconds = Math.max(0, Math.round(raw.remaining_seconds))
  } else if (typeof raw.remaining_sec === 'number' && Number.isFinite(raw.remaining_sec)) {
    seconds = Math.max(0, Math.round(raw.remaining_sec))
  } else if (typeof raw.seconds_remaining === 'number' && Number.isFinite(raw.seconds_remaining)) {
    seconds = Math.max(0, Math.round(raw.seconds_remaining))
  } else {
    const targetMs = parseEpochMs(raw.expires_at ?? raw.ends_at ?? raw.stop_at ?? raw.target_at)
    if (targetMs !== null) {
      seconds = Math.max(0, Math.round((targetMs - Date.now()) / 1000))
    } else if (typeof raw.minutes === 'number' && Number.isFinite(raw.minutes) && raw.minutes > 0) {
      seconds = Math.max(0, Math.round(raw.minutes * 60))
    }
  }

  const nextActive =
    explicitActive !== undefined
      ? explicitActive
      : isAfterTrack || (rawMode !== '' && rawMode !== 'off' && rawMode !== 'none' && seconds > 0) || seconds > 0

  active.value = nextActive
  if (!nextActive) {
    mode.value = 'off'
    remainingSeconds.value = 0
  } else if (isAfterTrack) {
    mode.value = 'after_track'
    remainingSeconds.value = 0
  } else {
    mode.value = 'minutes'
    remainingSeconds.value = seconds
  }

  syncCountdownTicker()
}

function syncCountdownTicker() {
  if (countdownTimer !== null) {
    window.clearInterval(countdownTimer)
    countdownTimer = null
  }
  if (typeof window === 'undefined') return
  if (!active.value || mode.value !== 'minutes' || remainingSeconds.value <= 0) return

  countdownTimer = window.setInterval(() => {
    if (!active.value || mode.value !== 'minutes') {
      syncCountdownTicker()
      return
    }
    if (remainingSeconds.value > 1) {
      remainingSeconds.value -= 1
    } else {
      remainingSeconds.value = 0
      syncCountdownTicker()
      void loadTimer(true)
    }
  }, 1000)
}

async function loadTimer(silent = false) {
  if (!silent) loading.value = true
  try {
    const res = await apiGet<any>('/voice/sleep-timer')
    applyTimerPayload(res)
  } catch (err: any) {
    if (!silent) {
      showError(String(err?.message ?? err))
    }
  } finally {
    if (!silent) loading.value = false
  }
}

async function setAfterTrack() {
  if (busy.value) return
  busy.value = true
  errorMessage.value = ''
  try {
    const res = await apiPut<any>('/voice/sleep-timer', { mode: 'after_track' })
    applyTimerPayload(res && typeof res === 'object' ? res : { active: true, mode: 'after_track' })
    open.value = false
  } catch (err: any) {
    showError(String(err?.message ?? err))
  } finally {
    busy.value = false
  }
}

async function setMinutes(minutes: number) {
  const clean = Math.round(minutes)
  if (!Number.isFinite(clean) || clean < 1 || clean > 720) {
    showError(bi('请输入 1 到 720 之间的分钟数', 'Enter a value between 1 and 720 minutes'))
    return
  }
  if (busy.value) return
  busy.value = true
  errorMessage.value = ''
  try {
    let res: any
    try {
      res = await apiPut<any>('/voice/sleep-timer', { mode: 'minutes', minutes: clean })
    } catch (firstErr: any) {
      const msg = String(firstErr?.message ?? firstErr)
      if (/mode/i.test(msg)) {
        res = await apiPut<any>('/voice/sleep-timer', { minutes: clean })
      } else {
        throw firstErr
      }
    }
    applyTimerPayload(
      res && typeof res === 'object'
        ? res
        : { active: true, mode: 'minutes', remaining_seconds: clean * 60 },
    )
    customMinutes.value = ''
    open.value = false
  } catch (err: any) {
    showError(String(err?.message ?? err))
  } finally {
    busy.value = false
  }
}

async function submitCustomMinutes() {
  const parsed = Number.parseInt(customMinutes.value.trim(), 10)
  await setMinutes(parsed)
}

async function cancelTimer() {
  if (busy.value) return
  busy.value = true
  errorMessage.value = ''
  try {
    const res = await apiDelete<any>('/voice/sleep-timer')
    if (res && typeof res === 'object' && ('active' in res || 'mode' in res || 'sleep_timer' in res)) {
      applyTimerPayload(res)
    } else {
      active.value = false
      mode.value = 'off'
      remainingSeconds.value = 0
      syncCountdownTicker()
    }
    open.value = false
  } catch (err: any) {
    showError(String(err?.message ?? err))
  } finally {
    busy.value = false
  }
}

function updatePopoverPosition() {
  if (typeof window === 'undefined' || !triggerRef.value) return
  const rect = triggerRef.value.getBoundingClientRect()
  const vw = window.innerWidth
  const vh = window.innerHeight
  const width = Math.min(POPOVER_WIDTH_PX, vw - 24)
  const left = Math.min(Math.max(12, rect.right - width), vw - width - 12)
  const openUpward = rect.top > vh * 0.45

  if (openUpward) {
    popoverStyle.value = {
      width: `${width}px`,
      left: `${left}px`,
      bottom: `${Math.max(12, vh - rect.top + 10)}px`,
    }
  } else {
    popoverStyle.value = {
      width: `${width}px`,
      left: `${left}px`,
      top: `${Math.max(12, rect.bottom + 10)}px`,
    }
  }
}

function togglePopover() {
  open.value = !open.value
}

function onWindowKeydown(event: KeyboardEvent) {
  if (!open.value) return
  if (event.key === 'Escape') {
    event.preventDefault()
    event.stopPropagation()
    open.value = false
  }
}

onRealtimeEvent(['status'], (data) => {
  if (data && typeof data === 'object' && 'sleep_timer' in data) {
    applyTimerPayload(data.sleep_timer)
    return
  }
  if (active.value) {
    void loadTimer(true)
  }
})

watch(open, (isOpen) => {
  if (typeof window === 'undefined') return
  if (isOpen) {
    void nextTick(updatePopoverPosition)
    window.addEventListener('resize', updatePopoverPosition)
    window.addEventListener('keydown', onWindowKeydown, true)
    void loadTimer(true)
  } else {
    window.removeEventListener('resize', updatePopoverPosition)
    window.removeEventListener('keydown', onWindowKeydown, true)
  }
})

onMounted(() => {
  void loadTimer(true)
  if (typeof window !== 'undefined') {
    fallbackSyncTimer = window.setInterval(() => {
      if (!active.value && !open.value) return
      if (sseConnected.value) return
      void loadTimer(true)
    }, 30_000)
  }
})

onUnmounted(() => {
  if (countdownTimer !== null) {
    window.clearInterval(countdownTimer)
    countdownTimer = null
  }
  if (fallbackSyncTimer !== null) {
    window.clearInterval(fallbackSyncTimer)
    fallbackSyncTimer = null
  }
  if (errorTimer !== null) {
    window.clearTimeout(errorTimer)
    errorTimer = null
  }
  if (typeof window !== 'undefined') {
    window.removeEventListener('resize', updatePopoverPosition)
    window.removeEventListener('keydown', onWindowKeydown, true)
  }
})

defineExpose({ reload: loadTimer })
</script>

<template>
  <div class="inline-flex items-center">
    <button
      ref="triggerRef"
      type="button"
      :class="[
        'inline-flex items-center gap-1.5 rounded-full transition-all duration-200',
        active
          ? 'px-2.5 py-1.5 text-xs font-semibold'
          : 'p-2',
        props.surface === 'canvas'
          ? 'canvas-pill'
          : active
            ? 'bg-blue-50 text-blue-600 hover:bg-blue-100'
            : 'text-gray-500 hover:bg-gray-100 hover:text-gray-900',
      ]"
      :data-active="active ? 'true' : undefined"
      :aria-expanded="open"
      aria-haspopup="dialog"
      :title="triggerTitle"
      :aria-label="triggerTitle"
      @click="togglePopover"
    >
      <Timer v-if="active" :size="16" class="shrink-0" />
      <Moon v-else :size="18" class="shrink-0" />
      <span
        v-if="active"
        class="font-mono text-[11px] font-semibold leading-none tabular-nums"
      >
        {{ badgeText }}
      </span>
    </button>

    <Teleport to="body">
      <div
        v-if="open"
        class="fixed inset-0 z-[88]"
        aria-hidden="true"
        @click="open = false"
      />
      <Transition name="sleep-popover">
        <div
          v-if="open"
          :style="popoverStyle"
          :class="
            props.surface === 'canvas'
              ? 'canvas-studio-panel fixed z-[89] rounded-2xl p-4 shadow-2xl'
              : 'console-studio-panel fixed z-[89] rounded-2xl p-4 shadow-2xl'
          "
          role="dialog"
          :aria-label="bi('睡眠定时设置', 'Sleep Timer Settings')"
        >
          <!-- Header -->
          <div class="mb-3 flex items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              <Moon :size="15" class="opacity-85" />
              <span class="text-xs font-semibold tracking-wide">
                {{ bi('睡眠定时', 'Sleep Timer') }}
              </span>
            </div>
            <div class="flex items-center gap-1.5">
              <span
                v-if="active"
                class="rounded-full px-2 py-0.5 font-mono text-[10px] font-semibold tabular-nums"
                style="background: var(--t-accent-soft, #ecf3ff); color: var(--t-accent, #2563eb);"
              >
                {{ mode === 'after_track' ? bi('当前曲目后', 'After track') : formatCountdown(remainingSeconds) }}
              </span>
              <button
                type="button"
                class="rounded-full p-1 opacity-65 transition-opacity hover:opacity-100"
                :aria-label="bi('关闭睡眠定时', 'Close sleep timer')"
                @click="open = false"
              >
                <X :size="14" />
              </button>
            </div>
          </div>

          <p
            v-if="errorMessage"
            class="mb-2.5 rounded-lg bg-red-500/10 px-2.5 py-1.5 text-[11px] text-red-500"
          >
            {{ errorMessage }}
          </p>

          <!-- Stop after current track -->
          <button
            type="button"
            class="mb-2.5 flex w-full items-center justify-between gap-2 rounded-xl border px-3 py-2 text-left text-xs font-medium transition-all disabled:opacity-50"
            :style="
              active && mode === 'after_track'
                ? {
                    borderColor: 'var(--t-accent-line, #c2d8fe)',
                    background: 'var(--t-accent-soft, #ecf3ff)',
                    color: 'var(--t-accent, #2563eb)',
                  }
                : {
                    borderColor: 'var(--t-border, #e5e7eb)',
                    background: 'var(--t-subtle, #f3f4f6)',
                  }
            "
            :disabled="busy || loading"
            @click="setAfterTrack"
          >
            <span>{{ bi('播完当前曲目后停止', 'Stop after current track') }}</span>
            <Check v-if="active && mode === 'after_track'" :size="14" class="shrink-0" />
          </button>

          <!-- Preset minutes -->
          <div class="mb-2.5">
            <div class="mb-1.5 text-[11px] opacity-65">
              {{ bi('倒计时停止', 'Stop after duration') }}
            </div>
            <div class="grid grid-cols-5 gap-1.5">
              <button
                v-for="mins in PRESET_MINUTES"
                :key="mins"
                type="button"
                :class="[
                  props.surface === 'canvas' ? 'canvas-pill' : 'console-studio-pill',
                  'rounded-lg py-1.5 text-center font-mono text-xs font-medium transition-all disabled:opacity-50',
                ]"
                :disabled="busy || loading"
                @click="setMinutes(mins)"
              >
                {{ mins }}m
              </button>
            </div>
          </div>

          <!-- Custom minutes -->
          <form class="flex items-center gap-1.5" @submit.prevent="submitCustomMinutes">
            <input
              v-model="customMinutes"
              type="number"
              min="1"
              max="720"
              inputmode="numeric"
              :placeholder="bi('自定义分钟 (1-720)', 'Custom min (1-720)')"
              class="min-w-0 flex-1 rounded-lg border px-2.5 py-1.5 text-xs outline-none"
              style="border-color: var(--t-border, #e5e7eb); background: var(--t-subtle, #f3f4f6); color: var(--t-text, #111827);"
              :disabled="busy || loading"
            />
            <button
              type="submit"
              class="inline-flex shrink-0 items-center justify-center rounded-lg px-3 py-1.5 text-xs font-semibold transition-opacity hover:opacity-90 disabled:opacity-45"
              style="background: var(--t-accent, #2563eb); color: var(--t-accent-ink, #ffffff);"
              :disabled="busy || loading || !customMinutes.trim()"
            >
              <Loader2 v-if="busy" :size="13" class="animate-spin" />
              <span v-else>{{ bi('设定', 'Set') }}</span>
            </button>
          </form>

          <!-- Cancel active timer -->
          <button
            v-if="active"
            type="button"
            class="mt-3 flex w-full items-center justify-center gap-1.5 rounded-xl border border-red-400/40 bg-red-500/10 px-3 py-2 text-xs font-semibold text-red-500 transition-colors hover:bg-red-500/15 disabled:opacity-50"
            :disabled="busy"
            @click="cancelTimer"
          >
            <TimerOff :size="14" />
            <span>{{ bi('取消睡眠定时', 'Cancel Timer') }}</span>
          </button>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>

<style scoped>
.sleep-popover-enter-active,
.sleep-popover-leave-active {
  transition: opacity 150ms ease, transform 180ms cubic-bezier(0.22, 1, 0.36, 1);
}
.sleep-popover-enter-from,
.sleep-popover-leave-to {
  opacity: 0;
  transform: translateY(6px) scale(0.97);
}
</style>

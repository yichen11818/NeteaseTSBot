<script setup lang="ts">
/**
 * Per-browser audio preferences: output effects and requested quality.
 *
 * Both are personal choices, so they live in localStorage and are applied
 * through the voice service only for this browser's new requests.
 */
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { apiGet, apiPut } from '../api'
import { getQQMusicQuality, setQQMusicQuality, QQMUSIC_QUALITY_OPTIONS } from '../utils/qqmusicQuality'
import {
  NETEASE_QUALITY_OPTIONS,
  getNeteaseQualityLabel,
  getNeteaseQualityLevel,
  setNeteaseQualityLevel,
  type NeteaseQualityLevel,
} from '../utils/neteaseQuality'

type FxUpdate = { pan?: number; width?: number; swap_lr?: boolean; bass_db?: number; reverb_mix?: number }

const fxLoading = ref(false)
const fxPan = ref(0)
const fxWidth = ref(1)
const fxSwapLr = ref(false)
const fxBassDb = ref(0)
const fxReverbMix = ref(0)
const errorMessage = ref('')

const neteaseQuality = ref<NeteaseQualityLevel>(getNeteaseQualityLevel())
const qqmusicQuality = ref(getQQMusicQuality())

const serverQuality = ref<{ netease?: { default: string }; qqmusic?: { default: string } }>({})
const serverNeteaseLabel = computed(() =>
  serverQuality.value.netease ? getNeteaseQualityLabel(serverQuality.value.netease.default) : '加载中',
)
const serverQQMusicLabel = computed(
  () => QQMUSIC_QUALITY_OPTIONS.find((option) => option.value === serverQuality.value.qqmusic?.default)?.label ?? '加载中',
)

let fxPending: FxUpdate = {}
let fxDebounceTimer: number | null = null

function showError(message: string) {
  errorMessage.value = message
  window.setTimeout(() => {
    if (errorMessage.value === message) errorMessage.value = ''
  }, 4000)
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

async function pushFx(update: FxUpdate) {
  try {
    await apiPut('/voice/fx', update)
  } catch (e: any) {
    showError(String(e?.message ?? e))
  }
}

function scheduleFxUpdate(update: FxUpdate) {
  fxPending = { ...fxPending, ...update }
  if (fxDebounceTimer) window.clearTimeout(fxDebounceTimer)
  fxDebounceTimer = window.setTimeout(() => {
    const payload = fxPending
    fxPending = {}
    fxDebounceTimer = null
    void pushFx(payload)
  }, 50)
}

function onFxPanInput(value: number) {
  fxPan.value = value
  scheduleFxUpdate({ pan: value })
}

function onFxWidthInput(value: number) {
  fxWidth.value = value
  scheduleFxUpdate({ width: value })
}

function onFxSwapChange(value: boolean) {
  fxSwapLr.value = value
  scheduleFxUpdate({ swap_lr: value })
}

function onFxBassDbInput(value: number) {
  fxBassDb.value = value
  scheduleFxUpdate({ bass_db: value })
}

function onFxReverbMixInput(value: number) {
  fxReverbMix.value = value
  scheduleFxUpdate({ reverb_mix: value })
}

async function resetFx() {
  fxPan.value = 0
  fxWidth.value = 1
  fxSwapLr.value = false
  fxBassDb.value = 0
  fxReverbMix.value = 0
  await pushFx({ pan: 0, width: 1, swap_lr: false, bass_db: 0, reverb_mix: 0 })
}

function updateNeteaseQuality(level: NeteaseQualityLevel) {
  neteaseQuality.value = setNeteaseQualityLevel(level)
}

function updateQQMusicQuality(value: string) {
  qqmusicQuality.value = setQQMusicQuality(value)
}

async function loadServerQuality() {
  try {
    const config = await apiGet<{ music_quality?: typeof serverQuality.value }>('/config/public')
    serverQuality.value = config.music_quality ?? {}
  } catch {
    /* keep the previous labels */
  }
}

onMounted(() => {
  void loadFx()
  void loadServerQuality()
})

onUnmounted(() => {
  if (fxDebounceTimer) {
    window.clearTimeout(fxDebounceTimer)
    fxDebounceTimer = null
  }
})
</script>

<template>
  <div class="space-y-6">
    <p v-if="errorMessage" class="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-600">
      {{ errorMessage }}
    </p>

    <section class="theme-settings-panel rounded-lg border border-gray-200 bg-white">
      <header class="flex items-center justify-between border-b border-gray-100 px-4 py-3 md:px-5">
        <div>
          <div class="text-sm font-medium text-gray-800">输出音效</div>
          <p class="mt-0.5 text-xs text-gray-500">作用于机器人正在发送的音频，立即生效。</p>
        </div>
        <button
          class="rounded-lg px-2.5 py-1.5 text-xs text-gray-600 transition-colors hover:bg-gray-100 disabled:opacity-50"
          :disabled="fxLoading"
          @click="resetFx"
        >
          重置
        </button>
      </header>

      <div class="divide-y divide-gray-100">
        <div class="grid gap-3 px-4 py-4 md:grid-cols-[160px_minmax(0,1fr)] md:items-center md:px-5">
          <div>
            <div class="text-xs text-gray-600">低音</div>
            <div class="font-mono text-xs tabular-nums text-gray-900">{{ fxBassDb.toFixed(1) }} dB</div>
          </div>
          <input
            type="range"
            min="0"
            max="18"
            step="0.1"
            :value="fxBassDb"
            class="fx-range w-full"
            aria-label="低音增益"
            @input="onFxBassDbInput(($event.target as HTMLInputElement).valueAsNumber)"
          />
        </div>

        <div class="grid gap-3 px-4 py-4 md:grid-cols-[160px_minmax(0,1fr)] md:items-center md:px-5">
          <div>
            <div class="text-xs text-gray-600">混响</div>
            <div class="font-mono text-xs tabular-nums text-gray-900">{{ fxReverbMix.toFixed(2) }}</div>
          </div>
          <input
            type="range"
            min="0"
            max="1"
            step="0.01"
            :value="fxReverbMix"
            class="fx-range w-full"
            aria-label="混响"
            @input="onFxReverbMixInput(($event.target as HTMLInputElement).valueAsNumber)"
          />
        </div>

        <div class="grid gap-3 px-4 py-4 md:grid-cols-[160px_minmax(0,1fr)] md:items-center md:px-5">
          <div>
            <div class="text-xs text-gray-600">声像 (L/R)</div>
            <div class="font-mono text-xs tabular-nums text-gray-900">{{ fxPan.toFixed(2) }}</div>
          </div>
          <input
            type="range"
            min="-1"
            max="1"
            step="0.01"
            :value="fxPan"
            class="fx-range w-full"
            aria-label="声像"
            @input="onFxPanInput(($event.target as HTMLInputElement).valueAsNumber)"
          />
        </div>

        <div class="grid gap-3 px-4 py-4 md:grid-cols-[160px_minmax(0,1fr)] md:items-center md:px-5">
          <div>
            <div class="text-xs text-gray-600">立体声宽度</div>
            <div class="font-mono text-xs tabular-nums text-gray-900">{{ fxWidth.toFixed(2) }}</div>
          </div>
          <input
            type="range"
            min="0"
            max="3"
            step="0.01"
            :value="fxWidth"
            class="fx-range w-full"
            aria-label="立体声宽度"
            @input="onFxWidthInput(($event.target as HTMLInputElement).valueAsNumber)"
          />
        </div>

        <label class="flex cursor-pointer items-center justify-between px-4 py-4 text-xs text-gray-600 md:px-5">
          <span>左右声道互换</span>
          <input
            type="checkbox"
            class="fx-switch"
            :checked="fxSwapLr"
            aria-label="左右声道互换"
            @change="onFxSwapChange(($event.target as HTMLInputElement).checked)"
          />
        </label>
      </div>
    </section>

    <section class="theme-settings-panel rounded-lg border border-gray-200 bg-white">
      <header class="border-b border-gray-100 px-4 py-3 md:px-5">
        <div class="text-sm font-medium text-gray-800">请求音质</div>
        <p class="mt-0.5 text-xs text-gray-500">
          仅用于此浏览器的新点播。跟随服务器使用平台各自的默认值；权限与试听限制仍适用。
        </p>
      </header>

      <div class="space-y-5 px-4 py-4 md:px-5">
        <div>
          <div class="mb-2 flex items-baseline justify-between">
            <span class="text-xs font-medium text-gray-700">网易云音乐</span>
            <span class="text-[11px] text-gray-400">服务器默认：{{ serverNeteaseLabel }}</span>
          </div>
          <div class="grid grid-cols-2 gap-1.5 sm:grid-cols-3">
            <button
              v-for="option in NETEASE_QUALITY_OPTIONS"
              :key="option.value"
              :class="[
                'h-9 rounded-lg border px-2 text-xs font-medium transition-colors',
                neteaseQuality === option.value
                  ? 'border-blue-500 bg-blue-500 text-white shadow-sm'
                  : 'border-gray-200 bg-white text-gray-600 hover:border-gray-300 hover:bg-gray-50',
              ]"
              :aria-pressed="neteaseQuality === option.value"
              @click="updateNeteaseQuality(option.value)"
            >
              {{ option.label }}
            </button>
          </div>
        </div>

        <div>
          <div class="mb-2 flex items-baseline justify-between">
            <span class="text-xs font-medium text-gray-700">QQ 音乐</span>
            <span class="text-[11px] text-gray-400">服务器默认：{{ serverQQMusicLabel }}</span>
          </div>
          <select
            id="qqmusic-quality"
            class="h-9 w-full rounded-lg border border-gray-200 bg-white px-2.5 text-xs text-gray-700 outline-none focus:border-blue-400 focus:ring-2 focus:ring-blue-100"
            :value="qqmusicQuality"
            @change="updateQQMusicQuality(($event.target as HTMLSelectElement).value)"
          >
            <option v-for="option in QQMUSIC_QUALITY_OPTIONS" :key="option.value" :value="option.value">
              {{ option.label }}
            </option>
          </select>
        </div>
      </div>
    </section>
  </div>
</template>

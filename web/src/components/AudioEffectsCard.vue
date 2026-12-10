<script setup lang="ts">
/** Output effects for the robot's audio. Applies to everyone listening. */
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { ArrowLeftRight, RotateCcw, Sparkles, X } from 'lucide-vue-next'
import { apiGet, apiPut } from '../api'
import { useI18n } from '../i18n'

const { bi } = useI18n()

const props = withDefaults(
  defineProps<{
    compact?: boolean
    surface?: 'console' | 'canvas'
    closable?: boolean
  }>(),
  {
    compact: false,
    surface: 'console',
    closable: false,
  },
)

const emit = defineEmits<{
  close: []
}>()

type FxPresetId = 'none' | 'bass_boost' | 'nightcore' | 'slowed_reverb' | '8d' | 'karaoke' | 'vaporwave'
type FxUpdate = {
  pan?: number
  width?: number
  swap_lr?: boolean
  bass_db?: number
  reverb_mix?: number
  preset?: FxPresetId
}

interface FxPresetOption {
  id: FxPresetId
  labelZh: string
  labelEn: string
  hintZh: string
  hintEn: string
}

const FX_PRESETS: readonly FxPresetOption[] = [
  { id: 'none', labelZh: '纯净', labelEn: 'Pure', hintZh: '无预设，仅保留下方手动微调', hintEn: 'Clean signal with manual controls only' },
  { id: 'bass_boost', labelZh: '重低音', labelEn: 'Bass Boost', hintZh: '强化低频下潜与鼓点冲击力', hintEn: 'Punchy low-end bass boost' },
  { id: 'nightcore', labelZh: 'Nightcore', labelEn: 'Nightcore', hintZh: '提高速度与音调，轻快动感', hintEn: 'Faster tempo & brighter pitch' },
  { id: 'slowed_reverb', labelZh: '慢放混响', labelEn: 'Slowed+Reverb', hintZh: '放慢节奏并叠加宽广混响', hintEn: 'Slower tempo with lush reverb' },
  { id: '8d', labelZh: '8D 环绕', labelEn: '8D Surround', hintZh: '左右声像自动环绕旋转', hintEn: 'Auto-rotating 8D surround pan' },
  { id: 'karaoke', labelZh: '消人声伴奏', labelEn: 'Karaoke', hintZh: '削弱居中人声，保留伴奏', hintEn: 'Attenuates center vocals for karaoke' },
  { id: 'vaporwave', labelZh: '蒸汽波', labelEn: 'Vaporwave', hintZh: '降速降调搭配复古氛围', hintEn: 'Retro slowed pitch & warm ambience' },
]

const loading = ref(false)
const presetBusy = ref(false)
const preset = ref<string>('none')
const pan = ref(0)
const width = ref(1)
const swapLr = ref(false)
const bassDb = ref(0)
const reverbMix = ref(0)
const errorMessage = ref('')

const activePresetMeta = computed(
  () => FX_PRESETS.find((item) => item.id === preset.value) ?? FX_PRESETS[0],
)

const hasChanges = computed(
  () =>
    preset.value !== 'none' ||
    Math.abs(bassDb.value) > 0.001 ||
    Math.abs(reverbMix.value) > 0.001 ||
    Math.abs(pan.value) > 0.001 ||
    Math.abs(width.value - 1) > 0.001 ||
    swapLr.value,
)

let pending: FxUpdate = {}
let debounceTimer: number | null = null

function showError(message: string) {
  errorMessage.value = message
  window.setTimeout(() => {
    if (errorMessage.value === message) errorMessage.value = ''
  }, 4000)
}

function applyFxPayload(fx: any) {
  if (!fx || typeof fx !== 'object') return
  if (fx.pan !== undefined) pan.value = Number(fx.pan)
  if (fx.width !== undefined) width.value = Number(fx.width)
  if (fx.swap_lr !== undefined) swapLr.value = Boolean(fx.swap_lr)
  if (fx.bass_db !== undefined) bassDb.value = Number(fx.bass_db)
  if (fx.reverb_mix !== undefined) reverbMix.value = Number(fx.reverb_mix)
  if (typeof fx.preset === 'string') preset.value = fx.preset || 'none'
}

async function load() {
  loading.value = true
  try {
    const fx = await apiGet<any>('/voice/fx')
    pan.value = Number(fx?.pan ?? 0)
    width.value = Number(fx?.width ?? 1)
    swapLr.value = Boolean(fx?.swap_lr ?? false)
    bassDb.value = Number(fx?.bass_db ?? 0)
    reverbMix.value = Number(fx?.reverb_mix ?? 0)
    preset.value = typeof fx?.preset === 'string' && fx.preset ? fx.preset : 'none'
  } catch (e: any) {
    showError(String(e?.message ?? e))
  } finally {
    loading.value = false
  }
}

async function push(update: FxUpdate): Promise<any | null> {
  try {
    return await apiPut<any>('/voice/fx', update)
  } catch (e: any) {
    showError(String(e?.message ?? e))
    return null
  }
}

function schedule(update: FxUpdate) {
  pending = { ...pending, ...update }
  if (debounceTimer) window.clearTimeout(debounceTimer)
  debounceTimer = window.setTimeout(() => {
    const payload = pending
    pending = {}
    debounceTimer = null
    void push(payload)
  }, 50)
}

function onPanInput(value: number) {
  pan.value = value
  schedule({ pan: value })
}

function onWidthInput(value: number) {
  width.value = value
  schedule({ width: value })
}

function onSwapChange(value: boolean) {
  swapLr.value = value
  schedule({ swap_lr: value })
}

function onBassInput(value: number) {
  bassDb.value = value
  schedule({ bass_db: value })
}

function onReverbInput(value: number) {
  reverbMix.value = value
  schedule({ reverb_mix: value })
}

async function selectPreset(nextPreset: FxPresetId) {
  if (loading.value || presetBusy.value) return
  if (debounceTimer) {
    window.clearTimeout(debounceTimer)
    debounceTimer = null
  }
  pending = {}
  const previous = preset.value
  preset.value = nextPreset
  presetBusy.value = true
  try {
    const res = await push({ preset: nextPreset })
    if (res) {
      applyFxPayload(res)
    } else {
      preset.value = previous
    }
  } finally {
    presetBusy.value = false
  }
}

async function reset() {
  if (debounceTimer) {
    window.clearTimeout(debounceTimer)
    debounceTimer = null
  }
  pending = {}
  pan.value = 0
  width.value = 1
  swapLr.value = false
  bassDb.value = 0
  reverbMix.value = 0
  preset.value = 'none'
  const res = await push({ pan: 0, width: 1, swap_lr: false, bass_db: 0, reverb_mix: 0, preset: 'none' })
  if (res) applyFxPayload(res)
}

onMounted(() => {
  void load()
})

onUnmounted(() => {
  if (debounceTimer) {
    window.clearTimeout(debounceTimer)
    debounceTimer = null
  }
})

defineExpose({ reload: load })
</script>

<template>
  <!-- Compact floating drawer matching Ambient Studio styling -->
  <aside
    v-if="props.compact"
    :class="
      props.surface === 'canvas'
        ? 'canvas-studio-panel flex flex-col gap-3.5 rounded-2xl p-4 shadow-2xl'
        : 'console-studio-panel flex flex-col gap-3.5 rounded-2xl p-4 shadow-2xl'
    "
  >
    <div class="flex items-start justify-between gap-2">
      <div class="min-w-0">
        <div class="text-xs font-semibold tracking-wide opacity-90">{{ bi('输出音效', 'Output Audio FX') }}</div>
        <div class="truncate text-[11px] opacity-60">{{ bi('实时作用于当前频道音频', 'Applies live to channel audio') }}</div>
      </div>
      <div class="flex shrink-0 items-center gap-1.5">
        <button
          type="button"
          :class="[
            props.surface === 'canvas' ? 'canvas-pill' : 'console-studio-pill',
            'inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-medium transition-opacity disabled:cursor-not-allowed disabled:opacity-40',
          ]"
          :disabled="loading || presetBusy || !hasChanges"
          @click="reset"
        >
          <RotateCcw :size="12" />
          {{ bi('恢复默认', 'Reset') }}
        </button>
        <button
          v-if="props.closable"
          type="button"
          :class="[
            props.surface === 'canvas' ? 'canvas-pill' : 'console-studio-pill',
            'grid h-7 w-7 place-items-center rounded-full',
          ]"
          :aria-label="bi('关闭音效面板', 'Close audio FX panel')"
          :title="bi('关闭', 'Close')"
          @click="emit('close')"
        >
          <X :size="14" />
        </button>
      </div>
    </div>

    <p
      v-if="errorMessage"
      class="status-error rounded-xl !px-3 !py-2 text-xs"
    >
      {{ errorMessage }}
    </p>

    <div class="space-y-2">
      <div class="flex items-center justify-between gap-2 text-[11px]">
        <span class="inline-flex items-center gap-1 font-medium tracking-wider opacity-65">
          <Sparkles :size="11" />
          {{ bi('一键预设', 'Quick Presets') }}
        </span>
        <span v-if="preset !== 'none'" class="truncate text-[10px] font-medium opacity-75">
          {{ bi(activePresetMeta.labelZh, activePresetMeta.labelEn) }}
        </span>
      </div>
      <div class="flex flex-wrap gap-1.5" role="group" :aria-label="bi('音效预设', 'Audio FX presets')">
        <button
          v-for="item in FX_PRESETS"
          :key="item.id"
          type="button"
          :class="[
            props.surface === 'canvas' ? 'canvas-pill' : 'console-studio-pill',
            'inline-flex items-center rounded-full px-2.5 py-1 text-[11px] font-medium transition-all disabled:cursor-not-allowed disabled:opacity-50',
          ]"
          :data-active="preset === item.id ? 'true' : undefined"
          :aria-pressed="preset === item.id"
          :title="bi(item.hintZh, item.hintEn)"
          :disabled="loading || presetBusy"
          @click="selectPreset(item.id)"
        >
          {{ bi(item.labelZh, item.labelEn) }}
        </button>
      </div>
    </div>

    <div class="space-y-2.5">
      <div class="text-[11px] font-medium tracking-wider opacity-65">{{ bi('频段与空间', 'Tone & Space') }}</div>

      <label class="grid grid-cols-[64px_1fr_50px] items-center gap-2 text-xs">
        <span class="opacity-75">{{ bi('低音', 'Bass') }}</span>
        <input
          type="range"
          min="0"
          max="18"
          step="0.1"
          :value="bassDb"
          :class="props.surface === 'canvas' ? 'canvas-studio-range' : 'console-studio-range'"
          :aria-label="bi('低音增益', 'Bass boost')"
          @input="onBassInput(($event.target as HTMLInputElement).valueAsNumber)"
        />
        <span class="text-right font-mono text-[11px] tabular-nums opacity-75">{{ bassDb.toFixed(1) }} dB</span>
      </label>

      <label class="grid grid-cols-[64px_1fr_50px] items-center gap-2 text-xs">
        <span class="opacity-75">{{ bi('混响', 'Reverb') }}</span>
        <input
          type="range"
          min="0"
          max="1"
          step="0.01"
          :value="reverbMix"
          :class="props.surface === 'canvas' ? 'canvas-studio-range' : 'console-studio-range'"
          :aria-label="bi('混响', 'Reverb mix')"
          @input="onReverbInput(($event.target as HTMLInputElement).valueAsNumber)"
        />
        <span class="text-right font-mono text-[11px] tabular-nums opacity-75">{{ reverbMix.toFixed(2) }}</span>
      </label>

      <label class="grid grid-cols-[64px_1fr_50px] items-center gap-2 text-xs">
        <span class="opacity-75">{{ bi('声像', 'Pan') }}</span>
        <input
          type="range"
          min="-1"
          max="1"
          step="0.01"
          :value="pan"
          :class="props.surface === 'canvas' ? 'canvas-studio-range' : 'console-studio-range'"
          :aria-label="bi('声像', 'Stereo pan')"
          @input="onPanInput(($event.target as HTMLInputElement).valueAsNumber)"
        />
        <span class="text-right font-mono text-[11px] tabular-nums opacity-75">{{ pan.toFixed(2) }}</span>
      </label>

      <label class="grid grid-cols-[64px_1fr_50px] items-center gap-2 text-xs">
        <span class="opacity-75">{{ bi('立体声宽', 'Width') }}</span>
        <input
          type="range"
          min="0"
          max="3"
          step="0.01"
          :value="width"
          :class="props.surface === 'canvas' ? 'canvas-studio-range' : 'console-studio-range'"
          :aria-label="bi('立体声宽度', 'Stereo width')"
          @input="onWidthInput(($event.target as HTMLInputElement).valueAsNumber)"
        />
        <span class="text-right font-mono text-[11px] tabular-nums opacity-75">{{ width.toFixed(2) }}</span>
      </label>
    </div>

    <div class="space-y-2">
      <div class="text-[11px] font-medium tracking-wider opacity-65">{{ bi('声道', 'Channels') }}</div>
      <button
        type="button"
        :class="[
          props.surface === 'canvas' ? 'canvas-studio-cover-sync' : 'console-studio-toggle',
          'flex w-full items-center justify-between gap-2 rounded-xl border px-3 py-2 text-left transition-all',
        ]"
        :data-active="swapLr ? 'true' : undefined"
        :aria-pressed="swapLr"
        :aria-label="bi('左右声道互换', 'Swap L/R channels')"
        @click="onSwapChange(!swapLr)"
      >
        <div class="flex min-w-0 items-center gap-2">
          <ArrowLeftRight :size="14" class="shrink-0 opacity-85" />
          <div class="min-w-0">
            <div class="text-xs font-semibold leading-tight">{{ bi('左右声道互换', 'Swap L / R') }}</div>
            <div class="truncate text-[10px] opacity-65">{{ bi('反转输出音频的左右声道', 'Invert left & right stereo channels') }}</div>
          </div>
        </div>
        <span
          :class="[
            props.surface === 'canvas' ? 'canvas-pill' : 'console-studio-pill',
            'shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold',
          ]"
          :data-active="swapLr ? 'true' : undefined"
        >
          {{ swapLr ? bi('已开启', 'On') : bi('关闭', 'Off') }}
        </span>
      </button>
    </div>
  </aside>

  <!-- Full Settings page card -->
  <section v-else class="theme-settings-panel rounded-lg border border-gray-200 bg-white">
    <header class="flex items-center justify-between border-b border-gray-100 px-4 py-3 md:px-5">
      <div>
        <div class="text-sm font-medium text-gray-800">{{ bi('输出音效', 'Output Audio FX') }}</div>
        <p class="mt-0.5 text-xs text-gray-500">{{ bi('作用于机器人正在发送的音频，对所有人生效。', 'Applies live to outgoing channel audio for all listeners.') }}</p>
      </div>
      <button
        class="shrink-0 whitespace-nowrap rounded-lg px-2.5 py-1.5 text-xs text-gray-600 transition-colors hover:bg-gray-100 disabled:opacity-50"
        :disabled="loading || presetBusy"
        @click="reset"
      >
        {{ bi('重置', 'Reset') }}
      </button>
    </header>

    <p
      v-if="errorMessage"
      class="status-error mx-4 mt-3 mb-1 rounded-lg !px-3 !py-2 text-xs md:mx-5"
    >
      {{ errorMessage }}
    </p>

    <div class="divide-y divide-gray-100">
      <div class="px-4 py-3.5 md:px-5 md:py-4">
        <div class="mb-2.5 flex flex-wrap items-center justify-between gap-2">
          <div class="inline-flex items-center gap-1.5 text-xs font-medium text-gray-700">
            <Sparkles :size="14" class="text-blue-600" />
            <span>{{ bi('一键音效预设', 'One-Click Presets') }}</span>
          </div>
          <span class="text-xs text-gray-500">
            {{ bi(activePresetMeta.hintZh, activePresetMeta.hintEn) }}
          </span>
        </div>
        <div class="flex flex-wrap gap-2" role="group" :aria-label="bi('音效预设', 'Audio FX presets')">
          <button
            v-for="item in FX_PRESETS"
            :key="item.id"
            type="button"
            class="console-studio-pill inline-flex items-center rounded-full px-3 py-1.5 text-xs font-medium transition-all disabled:cursor-not-allowed disabled:opacity-50"
            :data-active="preset === item.id ? 'true' : undefined"
            :aria-pressed="preset === item.id"
            :title="bi(item.hintZh, item.hintEn)"
            :disabled="loading || presetBusy"
            @click="selectPreset(item.id)"
          >
            {{ bi(item.labelZh, item.labelEn) }}
          </button>
        </div>
      </div>

      <div class="grid gap-1.5 px-4 py-3 md:grid-cols-[150px_minmax(0,1fr)] md:items-center md:px-5 md:py-4">
        <div class="block">
          <div class="text-xs text-gray-600">{{ bi('低音', 'Bass Boost') }}</div>
          <div class="font-mono text-xs tabular-nums text-gray-900">{{ bassDb.toFixed(1) }} dB</div>
        </div>
        <input
          type="range"
          min="0"
          max="18"
          step="0.1"
          :value="bassDb"
          class="fx-range w-full"
          :aria-label="bi('低音增益', 'Bass boost')"
          @input="onBassInput(($event.target as HTMLInputElement).valueAsNumber)"
        />
      </div>

      <div class="grid gap-1.5 px-4 py-3 md:grid-cols-[150px_minmax(0,1fr)] md:items-center md:px-5 md:py-4">
        <div class="block">
          <div class="text-xs text-gray-600">{{ bi('混响', 'Reverb') }}</div>
          <div class="font-mono text-xs tabular-nums text-gray-900">{{ reverbMix.toFixed(2) }}</div>
        </div>
        <input
          type="range"
          min="0"
          max="1"
          step="0.01"
          :value="reverbMix"
          class="fx-range w-full"
          :aria-label="bi('混响', 'Reverb mix')"
          @input="onReverbInput(($event.target as HTMLInputElement).valueAsNumber)"
        />
      </div>

      <div class="grid gap-1.5 px-4 py-3 md:grid-cols-[150px_minmax(0,1fr)] md:items-center md:px-5 md:py-4">
        <div class="block">
          <div class="text-xs text-gray-600">{{ bi('声像', 'Stereo Pan') }}</div>
          <div class="font-mono text-xs tabular-nums text-gray-900">{{ pan.toFixed(2) }}</div>
        </div>
        <input
          type="range"
          min="-1"
          max="1"
          step="0.01"
          :value="pan"
          class="fx-range w-full"
          :aria-label="bi('声像', 'Stereo pan')"
          @input="onPanInput(($event.target as HTMLInputElement).valueAsNumber)"
        />
      </div>

      <div class="grid gap-1.5 px-4 py-3 md:grid-cols-[150px_minmax(0,1fr)] md:items-center md:px-5 md:py-4">
        <div class="block">
          <div class="text-xs text-gray-600">{{ bi('立体声宽度', 'Stereo Width') }}</div>
          <div class="font-mono text-xs tabular-nums text-gray-900">{{ width.toFixed(2) }}</div>
        </div>
        <input
          type="range"
          min="0"
          max="3"
          step="0.01"
          :value="width"
          class="fx-range w-full"
          :aria-label="bi('立体声宽度', 'Stereo width')"
          @input="onWidthInput(($event.target as HTMLInputElement).valueAsNumber)"
        />
      </div>

      <label class="flex cursor-pointer items-center justify-between px-4 py-3 text-xs text-gray-600 md:px-5">
        <span>{{ bi('左右声道互换', 'Swap L / R Channels') }}</span>
        <input
          type="checkbox"
          class="fx-switch"
          :checked="swapLr"
          :aria-label="bi('左右声道互换', 'Swap L/R channels')"
          @change="onSwapChange(($event.target as HTMLInputElement).checked)"
        />
      </label>
    </div>
  </section>
</template>

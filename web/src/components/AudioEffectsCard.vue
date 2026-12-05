<script setup lang="ts">
/** Output effects for the robot's audio. Applies to everyone listening. */
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { ArrowLeftRight, RotateCcw, X } from 'lucide-vue-next'
import { apiGet, apiPut } from '../api'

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

type FxUpdate = { pan?: number; width?: number; swap_lr?: boolean; bass_db?: number; reverb_mix?: number }

const loading = ref(false)
const pan = ref(0)
const width = ref(1)
const swapLr = ref(false)
const bassDb = ref(0)
const reverbMix = ref(0)
const errorMessage = ref('')

const hasChanges = computed(
  () =>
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

async function load() {
  loading.value = true
  try {
    const fx = await apiGet<any>('/voice/fx')
    pan.value = Number(fx?.pan ?? 0)
    width.value = Number(fx?.width ?? 1)
    swapLr.value = Boolean(fx?.swap_lr ?? false)
    bassDb.value = Number(fx?.bass_db ?? 0)
    reverbMix.value = Number(fx?.reverb_mix ?? 0)
  } catch (e: any) {
    showError(String(e?.message ?? e))
  } finally {
    loading.value = false
  }
}

async function push(update: FxUpdate) {
  try {
    await apiPut('/voice/fx', update)
  } catch (e: any) {
    showError(String(e?.message ?? e))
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

async function reset() {
  pan.value = 0
  width.value = 1
  swapLr.value = false
  bassDb.value = 0
  reverbMix.value = 0
  await push({ pan: 0, width: 1, swap_lr: false, bass_db: 0, reverb_mix: 0 })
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
        <div class="text-xs font-semibold tracking-wide opacity-90">输出音效</div>
        <div class="truncate text-[11px] opacity-60">实时作用于当前频道音频</div>
      </div>
      <div class="flex shrink-0 items-center gap-1.5">
        <button
          type="button"
          :class="[
            props.surface === 'canvas' ? 'canvas-pill' : 'console-studio-pill',
            'inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-medium transition-opacity disabled:cursor-not-allowed disabled:opacity-40',
          ]"
          :disabled="loading || !hasChanges"
          @click="reset"
        >
          <RotateCcw :size="12" />
          恢复默认
        </button>
        <button
          v-if="props.closable"
          type="button"
          :class="[
            props.surface === 'canvas' ? 'canvas-pill' : 'console-studio-pill',
            'grid h-7 w-7 place-items-center rounded-full',
          ]"
          aria-label="关闭音效面板"
          title="关闭"
          @click="emit('close')"
        >
          <X :size="14" />
        </button>
      </div>
    </div>

    <p
      v-if="errorMessage"
      class="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-600"
    >
      {{ errorMessage }}
    </p>

    <div class="space-y-2.5">
      <div class="text-[11px] font-medium tracking-wider opacity-65">频段与空间</div>

      <label class="grid grid-cols-[64px_1fr_50px] items-center gap-2 text-xs">
        <span class="opacity-75">低音</span>
        <input
          type="range"
          min="0"
          max="18"
          step="0.1"
          :value="bassDb"
          :class="props.surface === 'canvas' ? 'canvas-studio-range' : 'console-studio-range'"
          aria-label="低音增益"
          @input="onBassInput(($event.target as HTMLInputElement).valueAsNumber)"
        />
        <span class="text-right font-mono text-[11px] tabular-nums opacity-75">{{ bassDb.toFixed(1) }} dB</span>
      </label>

      <label class="grid grid-cols-[64px_1fr_50px] items-center gap-2 text-xs">
        <span class="opacity-75">混响</span>
        <input
          type="range"
          min="0"
          max="1"
          step="0.01"
          :value="reverbMix"
          :class="props.surface === 'canvas' ? 'canvas-studio-range' : 'console-studio-range'"
          aria-label="混响"
          @input="onReverbInput(($event.target as HTMLInputElement).valueAsNumber)"
        />
        <span class="text-right font-mono text-[11px] tabular-nums opacity-75">{{ reverbMix.toFixed(2) }}</span>
      </label>

      <label class="grid grid-cols-[64px_1fr_50px] items-center gap-2 text-xs">
        <span class="opacity-75">声像</span>
        <input
          type="range"
          min="-1"
          max="1"
          step="0.01"
          :value="pan"
          :class="props.surface === 'canvas' ? 'canvas-studio-range' : 'console-studio-range'"
          aria-label="声像"
          @input="onPanInput(($event.target as HTMLInputElement).valueAsNumber)"
        />
        <span class="text-right font-mono text-[11px] tabular-nums opacity-75">{{ pan.toFixed(2) }}</span>
      </label>

      <label class="grid grid-cols-[64px_1fr_50px] items-center gap-2 text-xs">
        <span class="opacity-75">立体声宽</span>
        <input
          type="range"
          min="0"
          max="3"
          step="0.01"
          :value="width"
          :class="props.surface === 'canvas' ? 'canvas-studio-range' : 'console-studio-range'"
          aria-label="立体声宽度"
          @input="onWidthInput(($event.target as HTMLInputElement).valueAsNumber)"
        />
        <span class="text-right font-mono text-[11px] tabular-nums opacity-75">{{ width.toFixed(2) }}</span>
      </label>
    </div>

    <div class="space-y-2">
      <div class="text-[11px] font-medium tracking-wider opacity-65">声道</div>
      <button
        type="button"
        :class="[
          props.surface === 'canvas' ? 'canvas-studio-cover-sync' : 'console-studio-toggle',
          'flex w-full items-center justify-between gap-2 rounded-xl border px-3 py-2 text-left transition-all',
        ]"
        :data-active="swapLr ? 'true' : undefined"
        :aria-pressed="swapLr"
        aria-label="左右声道互换"
        @click="onSwapChange(!swapLr)"
      >
        <div class="flex min-w-0 items-center gap-2">
          <ArrowLeftRight :size="14" class="shrink-0 opacity-85" />
          <div class="min-w-0">
            <div class="text-xs font-semibold leading-tight">左右声道互换</div>
            <div class="truncate text-[10px] opacity-65">反转输出音频的左右声道</div>
          </div>
        </div>
        <span
          :class="[
            props.surface === 'canvas' ? 'canvas-pill' : 'console-studio-pill',
            'shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold',
          ]"
          :data-active="swapLr ? 'true' : undefined"
        >
          {{ swapLr ? '已开启' : '关闭' }}
        </span>
      </button>
    </div>
  </aside>

  <!-- Full Settings page card -->
  <section v-else class="theme-settings-panel rounded-lg border border-gray-200 bg-white">
    <header class="flex items-center justify-between border-b border-gray-100 px-4 py-3 md:px-5">
      <div>
        <div class="text-sm font-medium text-gray-800">输出音效</div>
        <p class="mt-0.5 text-xs text-gray-500">作用于机器人正在发送的音频，对所有人生效。</p>
      </div>
      <button
        class="shrink-0 whitespace-nowrap rounded-lg px-2.5 py-1.5 text-xs text-gray-600 transition-colors hover:bg-gray-100 disabled:opacity-50"
        :disabled="loading"
        @click="reset"
      >
        重置
      </button>
    </header>

    <p
      v-if="errorMessage"
      class="mx-4 mb-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-600 md:mx-5"
    >
      {{ errorMessage }}
    </p>

    <div class="divide-y divide-gray-100">
      <div class="grid gap-1.5 px-4 py-3 md:grid-cols-[150px_minmax(0,1fr)] md:items-center md:px-5 md:py-4">
        <div class="block">
          <div class="text-xs text-gray-600">低音</div>
          <div class="font-mono text-xs tabular-nums text-gray-900">{{ bassDb.toFixed(1) }} dB</div>
        </div>
        <input
          type="range"
          min="0"
          max="18"
          step="0.1"
          :value="bassDb"
          class="fx-range w-full"
          aria-label="低音增益"
          @input="onBassInput(($event.target as HTMLInputElement).valueAsNumber)"
        />
      </div>

      <div class="grid gap-1.5 px-4 py-3 md:grid-cols-[150px_minmax(0,1fr)] md:items-center md:px-5 md:py-4">
        <div class="block">
          <div class="text-xs text-gray-600">混响</div>
          <div class="font-mono text-xs tabular-nums text-gray-900">{{ reverbMix.toFixed(2) }}</div>
        </div>
        <input
          type="range"
          min="0"
          max="1"
          step="0.01"
          :value="reverbMix"
          class="fx-range w-full"
          aria-label="混响"
          @input="onReverbInput(($event.target as HTMLInputElement).valueAsNumber)"
        />
      </div>

      <div class="grid gap-1.5 px-4 py-3 md:grid-cols-[150px_minmax(0,1fr)] md:items-center md:px-5 md:py-4">
        <div class="block">
          <div class="text-xs text-gray-600">声像</div>
          <div class="font-mono text-xs tabular-nums text-gray-900">{{ pan.toFixed(2) }}</div>
        </div>
        <input
          type="range"
          min="-1"
          max="1"
          step="0.01"
          :value="pan"
          class="fx-range w-full"
          aria-label="声像"
          @input="onPanInput(($event.target as HTMLInputElement).valueAsNumber)"
        />
      </div>

      <div class="grid gap-1.5 px-4 py-3 md:grid-cols-[150px_minmax(0,1fr)] md:items-center md:px-5 md:py-4">
        <div class="block">
          <div class="text-xs text-gray-600">立体声宽度</div>
          <div class="font-mono text-xs tabular-nums text-gray-900">{{ width.toFixed(2) }}</div>
        </div>
        <input
          type="range"
          min="0"
          max="3"
          step="0.01"
          :value="width"
          class="fx-range w-full"
          aria-label="立体声宽度"
          @input="onWidthInput(($event.target as HTMLInputElement).valueAsNumber)"
        />
      </div>

      <label class="flex cursor-pointer items-center justify-between px-4 py-3 text-xs text-gray-600 md:px-5">
        <span>左右声道互换</span>
        <input
          type="checkbox"
          class="fx-switch"
          :checked="swapLr"
          aria-label="左右声道互换"
          @change="onSwapChange(($event.target as HTMLInputElement).checked)"
        />
      </label>
    </div>
  </section>
</template>

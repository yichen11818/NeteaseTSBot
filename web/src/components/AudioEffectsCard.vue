<script setup lang="ts">
/** Output effects for the robot's audio. Applies to everyone listening. */
import { onMounted, onUnmounted, ref } from 'vue'
import { apiGet, apiPut } from '../api'

const props = withDefaults(defineProps<{ compact?: boolean }>(), { compact: false })

type FxUpdate = { pan?: number; width?: number; swap_lr?: boolean; bass_db?: number; reverb_mix?: number }

const loading = ref(false)
const pan = ref(0)
const width = ref(1)
const swapLr = ref(false)
const bassDb = ref(0)
const reverbMix = ref(0)
const errorMessage = ref('')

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
  <section :class="props.compact ? '' : 'theme-settings-panel rounded-lg border border-gray-200 bg-white'">
    <header
      :class="[
        'flex items-center justify-between',
        props.compact ? 'pl-5 pr-11 pb-2 pt-4' : 'border-b border-gray-100 px-4 py-3 md:px-5',
      ]"
    >
      <div>
        <div class="text-sm font-medium text-gray-800">输出音效</div>
        <p v-if="!props.compact" class="mt-0.5 text-xs text-gray-500">作用于机器人正在发送的音频，对所有人生效。</p>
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

    <div :class="props.compact ? 'divide-y divide-gray-100 px-5 pb-4' : 'divide-y divide-gray-100'">
      <div
        :class="props.compact
          ? 'py-3'
          : 'grid gap-1.5 py-3 md:grid-cols-[150px_minmax(0,1fr)] md:items-center md:py-4 md:px-5'"
      >
        <div :class="props.compact ? 'flex items-baseline justify-between' : 'block'">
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

      <div
        :class="props.compact
          ? 'py-3'
          : 'grid gap-1.5 py-3 md:grid-cols-[150px_minmax(0,1fr)] md:items-center md:py-4 md:px-5'"
      >
        <div :class="props.compact ? 'flex items-baseline justify-between' : 'block'">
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

      <div
        :class="props.compact
          ? 'py-3'
          : 'grid gap-1.5 py-3 md:grid-cols-[150px_minmax(0,1fr)] md:items-center md:py-4 md:px-5'"
      >
        <div :class="props.compact ? 'flex items-baseline justify-between' : 'block'">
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

      <div
        :class="props.compact
          ? 'py-3'
          : 'grid gap-1.5 py-3 md:grid-cols-[150px_minmax(0,1fr)] md:items-center md:py-4 md:px-5'"
      >
        <div :class="props.compact ? 'flex items-baseline justify-between' : 'block'">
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

      <label class="flex cursor-pointer items-center justify-between py-3 text-xs text-gray-600 md:px-5">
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

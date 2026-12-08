<script setup lang="ts">
import { computed } from 'vue'
import { ArrowUpRight, Palette, RotateCcw, Sparkles, X } from 'lucide-vue-next'
import {
  PLAYER_LAYOUTS,
  type PlayerLayoutId,
  type PlayerSkin,
  type PlayerSkinId,
  type SkinCustomOverride,
  type SkinMode,
} from '../playerSkin'
import { AMBIENT_PRESETS, type AmbientSkinPreset } from '../utils/ambientPresets'
import type { AmbientFieldParams } from '../utils/ambientCanvas'
import { useI18n, translateLayout } from '../i18n'

const { bi, isEn } = useI18n()

const props = defineProps<{
  skinId: PlayerSkinId
  layoutId: PlayerLayoutId
  mode: SkinMode
  skin: PlayerSkin
  activePresetId?: string
  customized: boolean
  lightText: boolean
  coverSync?: boolean
  coverSyncStatus?: 'idle' | 'loading' | 'ready' | 'fallback'
}>()

const emit = defineEmits<{
  'select-skin': [id: PlayerSkinId]
  'select-layout': [id: PlayerLayoutId]
  'select-preset': [preset: AmbientSkinPreset]
  'update-override': [patch: SkinCustomOverride]
  'toggle-cover-sync': []
  'open-themes': []
  reset: []
  close: []
}>()

const SKINS = computed<Array<{ id: PlayerSkinId; label: string }>>(() => [
  { id: 'classic', label: bi('经典', 'Classic') },
  { id: 'flow', label: bi('流光', 'Flow') },
  { id: 'sky', label: bi('晴空', 'Sky') },
  { id: 'aurora', label: bi('极光', 'Aurora') },
  { id: 'mesh', label: bi('柔雾', 'Mesh') },
])

const DIRS = computed<Array<{ value: number; label: string }>>(() => [
  { value: 0, label: bi('上', 'Up') },
  { value: 1, label: bi('右', 'Right') },
  { value: 2, label: bi('下', 'Down') },
  { value: 3, label: bi('左', 'Left') },
])

const presets = computed(() => AMBIENT_PRESETS[props.mode] ?? [])

const distortionLabel = computed(() => {
  if (props.mode === 'sky') return bi('云层畸变', 'Cloud Warp')
  if (props.mode === 'aurora') return bi('光带折叠', 'Ribbon Fold')
  return bi('扭曲程度', 'Distortion')
})

const swirlLabel = computed(() => {
  if (props.mode === 'sky') return bi('风向扰动', 'Wind Drift')
  if (props.mode === 'aurora') return bi('漂移幅度', 'Drift')
  return bi('旋涡强度', 'Swirl')
})

const coverSyncHint = computed(() => {
  if (!props.coverSync) return bi('自动从当前专辑封面提取 4 色', 'Extract 4 colors from album cover')
  if (props.coverSyncStatus === 'loading') return bi('正在提取封面色板…', 'Extracting cover palette…')
  if (props.coverSyncStatus === 'fallback') return bi('当前封面不支持跨域取色，已回退预设', 'CORS blocked; using preset fallback')
  if (props.coverSyncStatus === 'ready') return bi('已提取当前封面 4 色', 'Synced 4 colors from cover')
  return bi('播放有封面的歌曲时自动适配配色', 'Auto-matches when artwork is loaded')
})

function presetDisplayName(preset: AmbientSkinPreset): string {
  if (!isEn.value) return preset.name
  const parts = String(preset.label || '').split('·')
  return (parts[1] || parts[0] || preset.name).trim()
}

function conicStyle(stops: Array<{ hex: string }>) {
  const n = stops.length || 1
  const slices = stops.map((s, i) => `${s.hex} ${((i / n) * 100).toFixed(1)}% ${(((i + 1) / n) * 100).toFixed(1)}%`).join(', ')
  return { background: `conic-gradient(from -90deg, ${slices})` }
}

function updateParam(key: keyof AmbientFieldParams, value: number) {
  const cur = props.skin.params ?? { scale: 50, distortion: 50, swirl: 30, dir: 0 }
  emit('update-override', { params: { ...cur, [key]: value } })
}

function readNum(e: Event): number {
  return (e.target as HTMLInputElement).valueAsNumber || 0
}
</script>

<template>
  <aside class="canvas-studio-panel flex flex-col gap-3.5 rounded-2xl p-4 shadow-2xl">
    <div class="flex items-start justify-between gap-2">
      <div class="min-w-0">
        <div class="text-xs font-semibold tracking-wide opacity-90">{{ bi('氛围工坊', 'Ambient Studio') }}</div>
        <div class="truncate text-[11px] opacity-60">
          {{ skinId === 'classic' ? bi('经典 · 专辑封面模糊光斑', 'Classic · Blurred Album Cover') : skin.presetName }}
        </div>
      </div>
      <div class="flex shrink-0 items-center gap-1.5">
        <button
          type="button"
          class="canvas-pill inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-medium transition-opacity disabled:cursor-not-allowed disabled:opacity-40"
          :disabled="skinId === 'classic' || !customized"
          @click="emit('reset')"
        >
          <RotateCcw :size="12" />
          {{ bi('恢复默认', 'Reset') }}
        </button>
        <button
          type="button"
          class="canvas-pill grid h-7 w-7 place-items-center rounded-full"
          :aria-label="bi('关闭主题面板', 'Close studio panel')"
          :title="bi('关闭', 'Close')"
          @click="emit('close')"
        >
          <X :size="14" />
        </button>
      </div>
    </div>

    <!-- Playback layout selector (consolidated into Studio) -->
    <div>
      <div class="mb-1.5 flex items-center justify-between text-[11px]">
        <span class="font-medium uppercase tracking-wider opacity-65">{{ bi('布局', 'Layout') }}</span>
        <span v-if="skinId === 'classic'" class="text-[10px] opacity-60">
          {{ bi('当前为经典原版，点选任意布局将切换至动态背景', 'Pick any layout to switch to a live shader backdrop') }}
        </span>
      </div>
      <div class="canvas-studio-group grid grid-cols-5 gap-1 rounded-xl p-1">
        <button
          v-for="layout in PLAYER_LAYOUTS"
          :key="layout.id"
          type="button"
          class="canvas-seg-btn rounded-lg py-1.5 text-[11px] font-medium transition-colors"
          :data-active="skinId !== 'classic' && layoutId === layout.id ? 'true' : undefined"
          :title="translateLayout(layout.id, layout.name, layout.shortName, layout.summary).summary"
          @click="emit('select-layout', layout.id)"
        >
          {{ translateLayout(layout.id, layout.name, layout.shortName, layout.summary).shortName }}
        </button>
      </div>
    </div>

    <!-- Skin / backdrop selector including classic -->
    <div>
      <div class="mb-1.5 text-[11px] font-medium uppercase tracking-wider opacity-65">{{ bi('背景皮肤', 'Backdrop') }}</div>
      <div class="canvas-studio-group grid grid-cols-5 gap-1 rounded-xl p-1">
        <button
          v-for="item in SKINS"
          :key="item.id"
          type="button"
          class="canvas-seg-btn rounded-lg py-1.5 text-[11px] font-medium transition-colors"
          :data-active="skinId === item.id ? 'true' : undefined"
          @click="emit('select-skin', item.id)"
        >
          {{ item.label }}
        </button>
      </div>
    </div>

    <div
      v-if="skinId === 'classic'"
      class="canvas-studio-swatch rounded-xl p-3 text-xs leading-relaxed opacity-85"
    >
      {{ bi('经典模式保留专辑封面模糊光斑背景；切换到「流光 / 晴空 / 极光 / 柔雾」可体验 24 组原创预设、封面自动取色与实时参数调节。', 'Classic keeps the blurred cover glow. Switch to Flow / Sky / Aurora / Mesh for 24 presets, cover color sync, and live shader sliders.') }}
    </div>

    <template v-else>
      <!-- Dynamic album cover color extraction toggle -->
      <button
        type="button"
        class="canvas-studio-cover-sync flex w-full items-center justify-between gap-2 rounded-xl border px-3 py-2 text-left transition-all"
        :data-active="coverSync ? 'true' : undefined"
        :aria-pressed="Boolean(coverSync)"
        @click="emit('toggle-cover-sync')"
      >
        <div class="flex min-w-0 items-center gap-2">
          <Sparkles :size="14" class="shrink-0 opacity-85" />
          <div class="min-w-0">
            <div class="text-xs font-semibold leading-tight">{{ bi('跟随封面取色', 'Cover Color Sync') }}</div>
            <div class="truncate text-[10px] opacity-65">{{ coverSyncHint }}</div>
          </div>
        </div>
        <span
          class="canvas-pill shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold"
          :data-active="coverSync ? 'true' : undefined"
        >
          {{ coverSync ? bi('已开启', 'On') : bi('关闭', 'Off') }}
        </span>
      </button>

      <div>
        <div class="mb-2 text-[11px] font-medium tracking-wider opacity-65">{{ bi('预设配色', 'Color Presets') }}</div>
        <div class="flex flex-wrap gap-1.5">
          <button
            v-for="preset in presets"
            :key="preset.id"
            type="button"
            class="canvas-pill inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-medium transition-all"
            :data-active="!coverSync && (activePresetId === preset.id || (!activePresetId && skin.presetName === preset.label)) ? 'true' : undefined"
            :title="preset.label"
            @click="emit('select-preset', preset)"
          >
            <span class="h-3 w-3 shrink-0 rounded-full border border-black/15" :style="conicStyle(preset.stops)" />
            <span>{{ presetDisplayName(preset) }}</span>
          </button>
        </div>
      </div>

      <div v-if="mode !== 'mesh' && skin.params" class="space-y-2">
        <div class="text-[11px] font-medium tracking-wider opacity-65">{{ bi('动态参数', 'Motion Parameters') }}</div>
        <label class="grid grid-cols-[72px_1fr_38px] items-center gap-2 text-xs">
          <span class="opacity-75">{{ bi('缩放比例', 'Scale') }}</span>
          <input
            type="range"
            min="0"
            max="100"
            step="1"
            :value="skin.params.scale"
            class="canvas-studio-range"
            @input="updateParam('scale', readNum($event))"
          />
          <span class="text-right font-mono text-[11px] opacity-75">{{ skin.params.scale }}%</span>
        </label>

        <label class="grid grid-cols-[72px_1fr_38px] items-center gap-2 text-xs">
          <span class="opacity-75">{{ distortionLabel }}</span>
          <input
            type="range"
            min="0"
            max="100"
            step="1"
            :value="skin.params.distortion"
            class="canvas-studio-range"
            @input="updateParam('distortion', readNum($event))"
          />
          <span class="text-right font-mono text-[11px] opacity-75">{{ skin.params.distortion }}%</span>
        </label>

        <label class="grid grid-cols-[72px_1fr_38px] items-center gap-2 text-xs">
          <span class="opacity-75">{{ swirlLabel }}</span>
          <input
            type="range"
            min="0"
            max="100"
            step="1"
            :value="skin.params.swirl"
            class="canvas-studio-range"
            @input="updateParam('swirl', readNum($event))"
          />
          <span class="text-right font-mono text-[11px] opacity-75">{{ skin.params.swirl }}%</span>
        </label>

        <label class="grid grid-cols-[72px_1fr_38px] items-center gap-2 text-xs">
          <span class="opacity-75">{{ bi('流动速度', 'Speed') }}</span>
          <input
            type="range"
            min="0"
            max="100"
            step="1"
            :value="skin.speed"
            class="canvas-studio-range"
            @input="emit('update-override', { speed: readNum($event) })"
          />
          <span class="text-right font-mono text-[11px] opacity-75">{{ skin.speed }}%</span>
        </label>

        <div v-if="mode === 'sky' || mode === 'aurora'" class="grid grid-cols-[72px_1fr] items-center gap-2 text-xs">
          <span class="opacity-75">{{ bi('流动方向', 'Direction') }}</span>
          <div class="canvas-studio-group grid grid-cols-4 gap-1 rounded-lg p-0.5">
            <button
              v-for="d in DIRS"
              :key="d.value"
              type="button"
              class="canvas-seg-btn rounded py-1 text-[11px] font-medium"
              :data-active="(skin.params.dir ?? 0) === d.value ? 'true' : undefined"
              @click="updateParam('dir', d.value)"
            >
              {{ d.label }}
            </button>
          </div>
        </div>
      </div>

      <div class="space-y-2">
        <div class="text-[11px] font-medium tracking-wider opacity-65">{{ bi('质感修饰', 'Texture') }}</div>
        <label class="grid grid-cols-[72px_1fr_38px] items-center gap-2 text-xs">
          <span class="opacity-75">{{ bi('柔和模糊', 'Soften') }}</span>
          <input
            type="range"
            min="0"
            max="48"
            step="1"
            :value="skin.soften"
            class="canvas-studio-range"
            @input="emit('update-override', { soften: readNum($event) })"
          />
          <span class="text-right font-mono text-[11px] opacity-75">{{ skin.soften }}px</span>
        </label>

        <label class="grid grid-cols-[72px_1fr_38px] items-center gap-2 text-xs">
          <span class="opacity-75">{{ bi('颗粒噪点', 'Film Grain') }}</span>
          <input
            type="range"
            min="0"
            max="100"
            step="1"
            :value="skin.grain"
            class="canvas-studio-range"
            @input="emit('update-override', { grain: readNum($event) })"
          />
          <span class="text-right font-mono text-[11px] opacity-75">{{ skin.grain }}%</span>
        </label>
      </div>

      <div>
        <div class="mb-1.5 text-[11px] font-medium tracking-wider opacity-65">{{ bi('色彩节点', 'Color Stops') }}</div>
        <div class="grid grid-cols-2 gap-1.5">
          <div
            v-for="(stop, idx) in skin.stops"
            :key="`${stop.hex}-${idx}`"
            class="canvas-studio-swatch flex items-center gap-2 rounded-lg px-2 py-1.5 text-[11px]"
          >
            <span class="h-3.5 w-3.5 shrink-0 rounded-full border border-black/15" :style="{ backgroundColor: stop.hex }" />
            <div class="min-w-0">
              <div class="truncate font-medium leading-tight">{{ stop.name }}</div>
              <div class="font-mono text-[10px] opacity-65">{{ stop.hex.toUpperCase() }}</div>
            </div>
          </div>
        </div>
      </div>
    </template>

    <button
      type="button"
      class="canvas-studio-swatch flex w-full items-center justify-between rounded-xl px-3 py-2 text-xs font-medium opacity-85 transition-opacity hover:opacity-100"
      @click="emit('open-themes')"
    >
      <span class="inline-flex items-center gap-2">
        <Palette :size="13" />
        {{ bi('控制台全局主题设置', 'Console Theme Settings') }}
      </span>
      <ArrowUpRight :size="13" class="opacity-70" />
    </button>
  </aside>
</template>

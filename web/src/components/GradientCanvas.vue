<script setup lang="ts">
/**
 * Multi-mode ambient backdrop surface:
 *  - flow:   WebGL1 OKLab silk domain-warp shader (+ Canvas2D fallback)
 *  - sky:    WebGL1 parallax fBm cloudscape shader (+ Canvas2D fallback)
 *  - aurora: WebGL1 twinkled starfield + 3-layer magnetic curtain shader (+ Canvas2D fallback)
 *  - mesh:   CSS multi-anchor radial gradients with adjustable soften blur
 *  - grain:  Deterministic monochrome film grain overlay
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch, type CSSProperties } from 'vue'
import type { PlayerSkinStop, SkinMode } from '../playerSkin'
import {
  AMBIENT_CLOCK_SCALE,
  AMBIENT_INIT_PHASE,
  AURORA_DEFAULTS,
  FLOW_DEFAULTS,
  GRAIN_TILE_SIZE,
  SKY_DEFAULTS,
  buildFallbackCssBackground,
  buildMeshCssBackground,
  grainDataUrl,
  grainOpacity,
  isWebGlAvailable,
  meshBlurPx,
  meshScale,
  renderAurora,
  renderFlow,
  renderSky,
  type AmbientFieldParams,
} from '../utils/ambientCanvas'

const props = withDefaults(
  defineProps<{
    stops: Array<string | PlayerSkinStop>
    mode: SkinMode
    plate: string
    params?: AmbientFieldParams
    speed?: number
    soften?: number
    grain?: number
    compact?: boolean
    animate?: boolean
  }>(),
  {
    speed: 0,
    soften: 0,
    grain: 0,
    compact: false,
    animate: true,
  },
)

const root = ref<HTMLDivElement | null>(null)
const canvas = ref<HTMLCanvasElement | null>(null)
const reducedMotion = ref(false)
const grainUrl = ref('')

let raf = 0
let running = false
let observer: ResizeObserver | null = null
let motionQuery: MediaQueryList | null = null
let clock = AMBIENT_INIT_PHASE
let lastNow = 0
let size = { w: 320, h: 210 }

const COMPACT_W = 320
const COMPACT_H = 210
const CPU_LIVE_W = 240
const CPU_LIVE_H = 160
const CPU_STATIC_W = 640
const CPU_STATIC_H = 420
const MAX_GPU_DIM = 1920

const hexStops = computed<string[]>(() =>
  props.stops.map((stop) => (typeof stop === 'string' ? stop : stop.hex)),
)

const shouldAnimate = computed(
  () =>
    props.animate &&
    !props.compact &&
    props.mode !== 'mesh' &&
    props.speed > 0 &&
    !reducedMotion.value,
)

const meshFillStyle = computed<CSSProperties>(() => {
  const blurPx = meshBlurPx(props.soften, props.compact)
  return {
    background: buildMeshCssBackground(hexStops.value),
    filter: `blur(${blurPx}px)`,
    transform: `scale(${meshScale(blurPx).toFixed(4)})`,
  }
})

const canvasFillStyle = computed<CSSProperties>(() => {
  const bg = buildFallbackCssBackground(props.mode, hexStops.value)
  if (!props.compact && props.soften > 0) {
    return {
      background: bg,
      filter: `blur(${props.soften}px)`,
      transform: `scale(${(1 + props.soften / 200).toFixed(4)})`,
    }
  }
  return { background: bg }
})

const grainStyle = computed<CSSProperties>(() => ({
  backgroundImage: `url(${grainUrl.value})`,
  backgroundSize: `${GRAIN_TILE_SIZE}px ${GRAIN_TILE_SIZE}px`,
  opacity: grainOpacity(props.grain),
}))

function computeBackingSize(): { w: number; h: number } {
  if (props.compact) {
    return { w: COMPACT_W, h: COMPACT_H }
  }
  if (props.mode === 'mesh') {
    return size
  }
  if (!isWebGlAvailable()) {
    return shouldAnimate.value ? { w: CPU_LIVE_W, h: CPU_LIVE_H } : { w: CPU_STATIC_W, h: CPU_STATIC_H }
  }
  const el = root.value
  if (!el) return { w: 640, h: 420 }
  const rect = el.getBoundingClientRect()
  if (rect.width < 2 || rect.height < 2) return size
  const dpr = Math.min(window.devicePixelRatio || 1, 2)
  const rawW = Math.round(rect.width * dpr)
  const rawH = Math.round(rect.height * dpr)
  const clampScale = Math.min(1, MAX_GPU_DIM / Math.max(1, rawW, rawH))
  return {
    w: Math.max(1, Math.round(rawW * clampScale)),
    h: Math.max(1, Math.round(rawH * clampScale)),
  }
}

function drawFrame(fast: boolean) {
  if (props.mode === 'mesh') return
  const el = canvas.value
  if (!el) return

  const next = computeBackingSize()
  if (el.width !== next.w || el.height !== next.h) {
    el.width = next.w
    el.height = next.h
  }
  size = next

  const stops = hexStops.value
  if (!stops.length) return

  if (props.mode === 'sky') {
    renderSky(el, stops, props.params ?? SKY_DEFAULTS, clock, fast)
  } else if (props.mode === 'aurora') {
    renderAurora(el, stops, props.params ?? AURORA_DEFAULTS, clock, fast)
  } else {
    renderFlow(el, stops, props.params ?? FLOW_DEFAULTS, clock, fast)
  }
}

function tick(now: number) {
  if (!running) return
  if (lastNow > 0) {
    const dtSec = Math.min(0.05, Math.max(0, (now - lastNow) / 1000))
    clock += (props.speed / 100) * AMBIENT_CLOCK_SCALE * dtSec
  }
  lastNow = now
  drawFrame(true)
  raf = requestAnimationFrame(tick)
}

function startLoop() {
  if (running || !shouldAnimate.value || document.hidden) return
  running = true
  lastNow = 0
  drawFrame(true)
  raf = requestAnimationFrame(tick)
}

function stopLoop() {
  running = false
  lastNow = 0
  if (raf) cancelAnimationFrame(raf)
  raf = 0
}

function syncRenderer() {
  stopLoop()
  if (props.mode === 'mesh') return
  if (shouldAnimate.value && !document.hidden) {
    startLoop()
  } else {
    if (reducedMotion.value || props.compact) {
      clock = AMBIENT_INIT_PHASE
    }
    drawFrame(false)
  }
}

function handleVisibility() {
  if (document.hidden) {
    stopLoop()
  } else {
    syncRenderer()
  }
}

function handleResize() {
  if (props.mode === 'mesh') return
  if (!running) {
    drawFrame(false)
  }
}

function handleMotionChange(e: MediaQueryListEvent) {
  reducedMotion.value = e.matches
}

onMounted(() => {
  grainUrl.value = grainDataUrl()
  if (typeof window !== 'undefined' && typeof window.matchMedia === 'function') {
    motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)')
    reducedMotion.value = motionQuery.matches
    motionQuery.addEventListener?.('change', handleMotionChange)
  }

  syncRenderer()

  if (root.value && typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(() => {
      handleResize()
    })
    observer.observe(root.value)
  }
  window.addEventListener('resize', handleResize)
  document.addEventListener('visibilitychange', handleVisibility)
})

onBeforeUnmount(() => {
  stopLoop()
  observer?.disconnect()
  window.removeEventListener('resize', handleResize)
  document.removeEventListener('visibilitychange', handleVisibility)
  motionQuery?.removeEventListener?.('change', handleMotionChange)
})

watch(
  () => props.mode,
  async () => {
    clock = AMBIENT_INIT_PHASE
    await nextTick()
    syncRenderer()
  },
)

watch(
  () => [props.stops, props.params, props.speed, props.soften, props.compact, props.animate, reducedMotion.value],
  async () => {
    await nextTick()
    syncRenderer()
  },
  { deep: true },
)
</script>

<template>
  <div ref="root" class="ambient-surface" :style="{ backgroundColor: plate }" aria-hidden="true">
    <div v-if="mode === 'mesh'" class="ambient-surface-fill" :style="meshFillStyle" />
    <div v-else class="ambient-surface-fill" :style="canvasFillStyle">
      <canvas ref="canvas" class="ambient-surface-canvas" />
    </div>
    <div v-if="grain > 0 && grainUrl" class="ambient-surface-grain" :style="grainStyle" />
  </div>
</template>

<style scoped>
.ambient-surface {
  position: absolute;
  inset: 0;
  overflow: hidden;
  isolation: isolate;
}

.ambient-surface-fill {
  position: absolute;
  inset: 0;
  will-change: transform;
}

.ambient-surface-canvas {
  display: block;
  width: 100%;
  height: 100%;
}

.ambient-surface-grain {
  position: absolute;
  inset: 0;
  pointer-events: none;
  mix-blend-mode: overlay;
  background-repeat: repeat;
  image-rendering: pixelated;
}
</style>

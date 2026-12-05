<script setup lang="ts">
/**
 * Animated mesh gradient, drawn the way the gradient builder does it: a few
 * colour spots painted as large radial gradients that drift slowly over the
 * plate, plus one cached grain pass on top.
 */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { PlayerSkinStop } from '../playerSkin'

const props = defineProps<{ stops: PlayerSkinStop[]; plate: string }>()

const canvas = ref<HTMLCanvasElement | null>(null)

let raf = 0
let observer: ResizeObserver | null = null
let grain: HTMLCanvasElement | null = null
let size = { w: 0, h: 0 }
let running = false

/** Roughly a 50 second lap, slow enough to read as ambience. */
const DRIFT_SPEED = 0.13
const DRIFT_AMPLITUDE = 0.055

function hexWithAlpha(hex: string, alpha: number): string {
  const match = /^#?([0-9a-f]{6})$/i.exec(hex.trim())
  if (!match) return `rgba(255,255,255,${alpha})`
  const value = parseInt(match[1], 16)
  return `rgba(${(value >> 16) & 255},${(value >> 8) & 255},${value & 255},${alpha})`
}

function grainTile(): HTMLCanvasElement {
  if (grain) return grain
  const tile = document.createElement('canvas')
  tile.width = 160
  tile.height = 160
  const ctx = tile.getContext('2d')
  if (ctx) {
    const image = ctx.createImageData(tile.width, tile.height)
    for (let i = 0; i < image.data.length; i += 4) {
      const value = 120 + Math.random() * 135
      image.data[i] = value
      image.data[i + 1] = value
      image.data[i + 2] = value
      image.data[i + 3] = 24
    }
    ctx.putImageData(image, 0, 0)
  }
  grain = tile
  return tile
}

function measure() {
  const el = canvas.value
  if (!el) return
  const rect = el.getBoundingClientRect()
  const width = Math.round(rect.width)
  const height = Math.round(rect.height)
  if (!width || !height) return
  // Half resolution: the art is soft gradients, so this halves the per-frame cost.
  const scale = Math.min(window.devicePixelRatio || 1, 2) * 0.6
  el.width = Math.max(320, Math.floor(width * scale))
  el.height = Math.max(240, Math.floor(height * scale))
  size = { w: el.width, h: el.height }
}

function paint(time: number) {
  const el = canvas.value
  const ctx = el?.getContext('2d')
  if (!el || !ctx || !size.w || !size.h) return

  const { w, h } = size
  const diagonal = Math.hypot(w, h)

  ctx.globalCompositeOperation = 'source-over'
  ctx.fillStyle = props.plate
  ctx.fillRect(0, 0, w, h)

  const first = props.stops[0]?.hex ?? '#ffffff'
  const last = props.stops[props.stops.length - 1]?.hex ?? '#ffffff'
  const base = ctx.createLinearGradient(0, 0, w, h)
  base.addColorStop(0, hexWithAlpha(first, 0.5))
  base.addColorStop(1, hexWithAlpha(last, 0.32))
  ctx.fillStyle = base
  ctx.fillRect(0, 0, w, h)

  props.stops.forEach((stop, index) => {
    const phase = index * 1.7
    const driftX = Math.sin(time * DRIFT_SPEED + phase) * DRIFT_AMPLITUDE
    const driftY = Math.cos(time * DRIFT_SPEED * 0.78 + phase * 1.3) * DRIFT_AMPLITUDE
    const x = (stop.x + driftX) * w
    const y = (stop.y + driftY) * h
    const radius = Math.max(60, (stop.size * diagonal) / 2)

    const gradient = ctx.createRadialGradient(x, y, 0, x, y, radius)
    gradient.addColorStop(0, hexWithAlpha(stop.hex, 0.95))
    gradient.addColorStop(0.45, hexWithAlpha(stop.hex, 0.55))
    gradient.addColorStop(0.75, hexWithAlpha(stop.hex, 0.18))
    gradient.addColorStop(1, hexWithAlpha(stop.hex, 0))
    ctx.fillStyle = gradient
    ctx.fillRect(0, 0, w, h)
  })

  const pulse = 0.5 + Math.sin(time * DRIFT_SPEED * 0.5) * 0.04
  const core = ctx.createRadialGradient(w * 0.5, h * 0.52, 0, w * 0.5, h * 0.52, diagonal * pulse)
  core.addColorStop(0, 'rgba(255,255,255,0.5)')
  core.addColorStop(0.6, 'rgba(255,255,255,0.1)')
  core.addColorStop(1, 'rgba(255,255,255,0)')
  ctx.fillStyle = core
  ctx.fillRect(0, 0, w, h)

  const pattern = ctx.createPattern(grainTile(), 'repeat')
  if (pattern) {
    ctx.save()
    ctx.globalAlpha = 0.3
    ctx.fillStyle = pattern
    ctx.fillRect(0, 0, w, h)
    ctx.restore()
  }
}

function loop(now: number) {
  if (!running) return
  paint(now / 1000)
  raf = requestAnimationFrame(loop)
}

function start() {
  if (running) return
  running = true
  raf = requestAnimationFrame(loop)
}

function stop() {
  running = false
  if (raf) cancelAnimationFrame(raf)
  raf = 0
}

function onVisibility() {
  if (document.hidden) stop()
  else start()
}

onMounted(() => {
  measure()
  start()
  const parent = canvas.value?.parentElement
  if (parent && typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(() => {
      measure()
    })
    observer.observe(parent)
  }
  window.addEventListener('resize', measure)
  document.addEventListener('visibilitychange', onVisibility)
})

onBeforeUnmount(() => {
  stop()
  observer?.disconnect()
  window.removeEventListener('resize', measure)
  document.removeEventListener('visibilitychange', onVisibility)
})

watch(
  () => [props.stops, props.plate],
  () => {
    measure()
  },
  { deep: true },
)
</script>

<template>
  <canvas ref="canvas" class="absolute inset-0 h-full w-full" aria-hidden="true" />
</template>

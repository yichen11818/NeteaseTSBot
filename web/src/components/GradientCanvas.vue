<script setup lang="ts">
/**
 * Playback-page gradient, rendered the way the gradient builder does it.
 *
 * The four styles are different algorithms, not just different palettes:
 *  - flow   soft drifting colour spots on a light plate
 *  - sky    a vertical sky wash with a horizon glow
 *  - aurora dark field with rippling light curtains
 *  - mesh   a warped grid of blended cells
 */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { PlayerSkinStop, SkinMode } from '../playerSkin'

const props = defineProps<{ stops: PlayerSkinStop[]; mode: SkinMode; plate: string }>()

const canvas = ref<HTMLCanvasElement | null>(null)

let raf = 0
let observer: ResizeObserver | null = null
let grain: HTMLCanvasElement | null = null
let curtain: HTMLCanvasElement | null = null
let size = { w: 0, h: 0 }
let running = false

const DRIFT_SPEED = 0.13
const DRIFT_AMPLITUDE = 0.055

function hexWithAlpha(hex: string, alpha: number): string {
  const match = /^#?([0-9a-f]{6})$/i.exec(hex.trim())
  if (!match) return `rgba(255,255,255,${alpha})`
  const value = parseInt(match[1], 16)
  return `rgba(${(value >> 16) & 255},${(value >> 8) & 255},${value & 255},${alpha})`
}

function lum(hex: string): number {
  const match = /^#?([0-9a-f]{6})$/i.exec(hex.trim())
  if (!match) return 0.5
  const v = parseInt(match[1], 16)
  return (0.2126 * ((v >> 16) & 255) + 0.7152 * ((v >> 8) & 255) + 0.0722 * (v & 255)) / 255
}

function byLightness(): string[] {
  return props.stops.map((stop) => stop.hex).sort((a, b) => lum(b) - lum(a))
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
  const scale = Math.min(window.devicePixelRatio || 1, 2) * 0.6
  el.width = Math.max(320, Math.floor(width * scale))
  el.height = Math.max(240, Math.floor(height * scale))
  size = { w: el.width, h: el.height }
}

/* ── flow ─────────────────────────────────────────────────────── */
function paintFlow(ctx: CanvasRenderingContext2D, time: number) {
  const { w, h } = size
  const diagonal = Math.hypot(w, h)

  ctx.fillStyle = props.plate
  ctx.fillRect(0, 0, w, h)

  const tones = byLightness()
  const base = ctx.createLinearGradient(0, 0, w, h)
  base.addColorStop(0, hexWithAlpha(tones[0] ?? '#fff', 0.5))
  base.addColorStop(1, hexWithAlpha(tones[tones.length - 1] ?? '#fff', 0.32))
  ctx.fillStyle = base
  ctx.fillRect(0, 0, w, h)

  props.stops.forEach((stop, index) => {
    const phase = index * 1.7
    const x = (stop.x + Math.sin(time * DRIFT_SPEED + phase) * DRIFT_AMPLITUDE) * w
    const y = (stop.y + Math.cos(time * DRIFT_SPEED * 0.78 + phase * 1.3) * DRIFT_AMPLITUDE) * h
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
}

/* ── sky ──────────────────────────────────────────────────────── */
function paintSky(ctx: CanvasRenderingContext2D, time: number) {
  const { w, h } = size
  const tones = byLightness()

  const sky = ctx.createLinearGradient(0, 0, 0, h)
  sky.addColorStop(0, tones[0] ?? '#e8f4ff')
  sky.addColorStop(0.45, tones[1] ?? tones[0] ?? '#cfe6ff')
  sky.addColorStop(0.72, tones[2] ?? tones[1] ?? '#7cb8f7')
  sky.addColorStop(1, tones[tones.length - 1] ?? '#2b77ea')
  ctx.fillStyle = sky
  ctx.fillRect(0, 0, w, h)

  // Horizon glow, drifting sideways.
  const horizonY = h * (0.62 + Math.sin(time * DRIFT_SPEED * 0.4) * 0.03)
  const glow = ctx.createRadialGradient(w * 0.5, horizonY, 0, w * 0.5, horizonY, w * 0.72)
  glow.addColorStop(0, 'rgba(255,255,255,0.45)')
  glow.addColorStop(0.5, 'rgba(255,255,255,0.12)')
  glow.addColorStop(1, 'rgba(255,255,255,0)')
  ctx.fillStyle = glow
  ctx.fillRect(0, 0, w, h)

  // Slow cloud bands.
  for (let i = 0; i < 3; i++) {
    const y = h * (0.22 + i * 0.16) + Math.sin(time * DRIFT_SPEED * (0.6 + i * 0.2) + i) * h * 0.02
    const band = ctx.createLinearGradient(0, y - h * 0.08, 0, y + h * 0.08)
    band.addColorStop(0, 'rgba(255,255,255,0)')
    band.addColorStop(0.5, `rgba(255,255,255,${0.16 - i * 0.03})`)
    band.addColorStop(1, 'rgba(255,255,255,0)')
    ctx.fillStyle = band
    ctx.fillRect(0, y - h * 0.08, w, h * 0.16)
  }
}

/* ── aurora ───────────────────────────────────────────────────── */
function paintAurora(ctx: CanvasRenderingContext2D, time: number) {
  const { w, h } = size
  const tones = byLightness()

  ctx.fillStyle = props.plate
  ctx.fillRect(0, 0, w, h)

  // Night wash.
  const night = ctx.createLinearGradient(0, 0, 0, h)
  night.addColorStop(0, hexWithAlpha(tones[tones.length - 1] ?? '#16224d', 0.95))
  night.addColorStop(0.55, hexWithAlpha(tones[tones.length - 2] ?? '#1c2e57', 0.9))
  night.addColorStop(1, hexWithAlpha(tones[tones.length - 1] ?? '#16224d', 0.98))
  ctx.fillStyle = night
  ctx.fillRect(0, 0, w, h)

  // Curtains: vertical strips drawn to an offscreen layer, then blurred so
  // they read as light rather than stripes.
  if (!curtain || curtain.width !== w || curtain.height !== h) {
    curtain = document.createElement('canvas')
    curtain.width = w
    curtain.height = h
  }
  const layer = curtain.getContext('2d')
  if (!layer) return
  layer.clearRect(0, 0, w, h)

  const strip = 12
  const bright = tones.slice(0, 3)
  for (let x = 0; x < w; x += strip) {
    const t = x / w
    for (let bandIndex = 0; bandIndex < 2; bandIndex++) {
      const phase = time * DRIFT_SPEED * (1.1 + bandIndex * 0.5) + bandIndex * 2.2
      const wave = Math.sin(t * 6.2 + phase) * 0.5 + 0.5
      const wave2 = Math.sin(t * 11 + phase * 0.7) * 0.5 + 0.5
      const strength = Math.pow(wave * 0.7 + wave2 * 0.3, 2.2)
      if (strength < 0.08) continue

      const top = h * (0.05 + bandIndex * 0.12) + Math.sin(t * 4 + phase) * h * 0.05
      const bottom = h * (0.72 + bandIndex * 0.1)
      const band = ctx.createLinearGradient(0, top, 0, bottom)
      const color = bright[bandIndex % bright.length] ?? '#b2ffff'
      band.addColorStop(0, hexWithAlpha(color, 0))
      band.addColorStop(0.3, hexWithAlpha(color, 0.35 * strength))
      band.addColorStop(0.65, hexWithAlpha(color, 0.16 * strength))
      band.addColorStop(1, hexWithAlpha(color, 0))
      layer.fillStyle = band
      layer.fillRect(x, top, strip + 2, bottom - top)
    }
  }

  ctx.save()
  ctx.filter = 'blur(26px)'
  ctx.drawImage(curtain!, 0, 0)
  ctx.filter = 'none'
  ctx.restore()

  // Vignette keeps the edges dark like the builder's aurora preset.
  const vignette = ctx.createRadialGradient(w * 0.5, h * 0.5, h * 0.25, w * 0.5, h * 0.5, Math.hypot(w, h) * 0.62)
  vignette.addColorStop(0, 'rgba(0,0,0,0)')
  vignette.addColorStop(1, 'rgba(0,0,0,0.45)')
  ctx.fillStyle = vignette
  ctx.fillRect(0, 0, w, h)
}

/* ── mesh ─────────────────────────────────────────────────────── */
function paintMesh(ctx: CanvasRenderingContext2D, time: number) {
  const { w, h } = size
  const cols = 5
  const rows = 4
  const tones = byLightness()

  ctx.fillStyle = props.plate
  ctx.fillRect(0, 0, w, h)

  const cellW = w / cols
  const cellH = h / rows

  for (let row = 0; row < rows; row++) {
    for (let col = 0; col < cols; col++) {
      const index = row * cols + col
      const color = tones[index % tones.length] ?? '#ffffff'
      const offsetX = Math.sin(time * DRIFT_SPEED * 0.8 + index) * cellW * 0.12
      const offsetY = Math.cos(time * DRIFT_SPEED * 0.7 + index * 1.4) * cellH * 0.12
      const x = col * cellW + offsetX - cellW * 0.15
      const y = row * cellH + offsetY - cellH * 0.15
      const wCell = cellW * 1.4
      const hCell = cellH * 1.4

      const blob = ctx.createRadialGradient(
        x + wCell / 2, y + hCell / 2, 0,
        x + wCell / 2, y + hCell / 2, Math.max(wCell, hCell) * 0.75,
      )
      blob.addColorStop(0, hexWithAlpha(color, 0.85))
      blob.addColorStop(0.6, hexWithAlpha(color, 0.45))
      blob.addColorStop(1, hexWithAlpha(color, 0))
      ctx.fillStyle = blob
      ctx.fillRect(x, y, wCell, hCell)
    }
  }

  // Warped grid lines give it the mesh read.
  ctx.save()
  ctx.globalAlpha = 0.12
  ctx.strokeStyle = '#ffffff'
  ctx.lineWidth = 1.5
  for (let col = 0; col <= cols; col++) {
    const x = (col * w) / cols
    ctx.beginPath()
    for (let y = 0; y <= h; y += 16) {
      const wx = x + Math.sin(y / h * Math.PI * 2 + time * DRIFT_SPEED + col) * w * 0.02
      if (y === 0) ctx.moveTo(wx, y)
      else ctx.lineTo(wx, y)
    }
    ctx.stroke()
  }
  for (let row = 0; row <= rows; row++) {
    const y = (row * h) / rows
    ctx.beginPath()
    for (let x = 0; x <= w; x += 16) {
      const wy = y + Math.cos(x / w * Math.PI * 2 + time * DRIFT_SPEED + row) * h * 0.02
      if (x === 0) ctx.moveTo(x, wy)
      else ctx.lineTo(x, wy)
    }
    ctx.stroke()
  }
  ctx.restore()
}

function paint(time: number) {
  const el = canvas.value
  const ctx = el?.getContext('2d')
  if (!el || !ctx) return
  // The first frame can run before layout settles; measure lazily then.
  if (!size.w || !size.h) measure()
  if (!size.w || !size.h) return

  ctx.globalCompositeOperation = 'source-over'
  switch (props.mode) {
    case 'sky':
      paintSky(ctx, time)
      break
    case 'aurora':
      paintAurora(ctx, time)
      break
    case 'mesh':
      paintMesh(ctx, time)
      break
    default:
      paintFlow(ctx, time)
  }

  const pattern = ctx.createPattern(grainTile(), 'repeat')
  if (pattern) {
    ctx.save()
    ctx.globalAlpha = props.mode === 'aurora' ? 0.18 : 0.3
    ctx.fillStyle = pattern
    ctx.fillRect(0, 0, size.w, size.h)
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
  () => [props.stops, props.plate, props.mode],
  () => {
    measure()
  },
  { deep: true },
)
</script>

<template>
  <canvas ref="canvas" class="absolute inset-0 h-full w-full" aria-hidden="true" />
</template>

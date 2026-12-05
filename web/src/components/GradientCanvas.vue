<script setup lang="ts">
/**
 * Mesh gradient canvas, drawn the way the gradient builder does it: a few
 * colour spots painted as large radial gradients over a base plate, then a
 * faint grain pass so the blend does not band on wide screens.
 */
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { PlayerSkinStop } from '../playerSkin'

const props = defineProps<{ stops: PlayerSkinStop[]; plate: string }>()

const canvas = ref<HTMLCanvasElement | null>(null)
let observer: ResizeObserver | null = null

function draw() {
  const el = canvas.value
  if (!el) return
  const parent = el.parentElement
  if (!parent) return

  const dpr = Math.min(window.devicePixelRatio || 1, 2)
  // Read the box the element already occupies; never write CSS sizes back, or
  // the canvas pins its own width and stops following the window.
  const rect = el.getBoundingClientRect()
  const width = Math.round(rect.width)
  const height = Math.round(rect.height)
  if (!width || !height) return

  el.width = Math.floor(width * dpr)
  el.height = Math.floor(height * dpr)

  const ctx = el.getContext('2d')
  if (!ctx) return
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)

  ctx.fillStyle = props.plate
  ctx.fillRect(0, 0, width, height)

  // Soft base wash so the plate is never flat.
  const base = ctx.createLinearGradient(0, 0, width, height)
  base.addColorStop(0, hexWithAlpha(props.stops[0]?.hex ?? '#ffffff', 0.55))
  base.addColorStop(1, hexWithAlpha(props.stops[props.stops.length - 1]?.hex ?? '#ffffff', 0.35))
  ctx.fillStyle = base
  ctx.fillRect(0, 0, width, height)

  const diagonal = Math.hypot(width, height)

  for (const stop of props.stops) {
    const x = stop.x * width
    const y = stop.y * height
    const radius = Math.max(80, (stop.size * diagonal) / 2)

    const gradient = ctx.createRadialGradient(x, y, 0, x, y, radius)
    gradient.addColorStop(0, hexWithAlpha(stop.hex, 0.95))
    gradient.addColorStop(0.45, hexWithAlpha(stop.hex, 0.55))
    gradient.addColorStop(0.75, hexWithAlpha(stop.hex, 0.18))
    gradient.addColorStop(1, hexWithAlpha(stop.hex, 0))
    ctx.fillStyle = gradient
    ctx.fillRect(0, 0, width, height)
  }

  // Centre bloom, matching the builder's bright core.
  const core = ctx.createRadialGradient(
    width * 0.5,
    height * 0.52,
    0,
    width * 0.5,
    height * 0.52,
    diagonal * 0.34,
  )
  core.addColorStop(0, 'rgba(255,255,255,0.55)')
  core.addColorStop(0.6, 'rgba(255,255,255,0.12)')
  core.addColorStop(1, 'rgba(255,255,255,0)')
  ctx.fillStyle = core
  ctx.fillRect(0, 0, width, height)

  drawGrain(ctx, width, height)
}

function hexWithAlpha(hex: string, alpha: number): string {
  const match = /^#?([0-9a-f]{6})$/i.exec(hex.trim())
  if (!match) return `rgba(255,255,255,${alpha})`
  const value = parseInt(match[1], 16)
  const r = (value >> 16) & 255
  const g = (value >> 8) & 255
  const b = value & 255
  return `rgba(${r},${g},${b},${alpha})`
}

function drawGrain(ctx: CanvasRenderingContext2D, width: number, height: number) {
  const tile = document.createElement('canvas')
  tile.width = 160
  tile.height = 160
  const tileCtx = tile.getContext('2d')
  if (!tileCtx) return
  const image = tileCtx.createImageData(tile.width, tile.height)
  for (let i = 0; i < image.data.length; i += 4) {
    const value = 120 + Math.random() * 135
    image.data[i] = value
    image.data[i + 1] = value
    image.data[i + 2] = value
    image.data[i + 3] = 26
  }
  tileCtx.putImageData(image, 0, 0)

  ctx.save()
  ctx.globalAlpha = 0.35
  const pattern = ctx.createPattern(tile, 'repeat')
  if (pattern) {
    ctx.fillStyle = pattern
    ctx.fillRect(0, 0, width, height)
  }
  ctx.restore()
}

function schedule() {
  window.requestAnimationFrame(draw)
}

onMounted(() => {
  schedule()
  const parent = canvas.value?.parentElement
  if (parent && typeof ResizeObserver !== 'undefined') {
    observer = new ResizeObserver(schedule)
    observer.observe(parent)
  }
  window.addEventListener('resize', schedule)
})

onBeforeUnmount(() => {
  observer?.disconnect()
  window.removeEventListener('resize', schedule)
})

watch(() => [props.stops, props.plate], schedule, { deep: true })
</script>

<template>
  <canvas ref="canvas" class="absolute inset-0 h-full w-full" aria-hidden="true" />
</template>

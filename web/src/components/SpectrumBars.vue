<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { apiUrl } from '../api'

const props = withDefaults(defineProps<{ active?: boolean; height?: number; bars?: number }>(), {
  active: true,
  height: 88,
  bars: 48,
})

const canvas = ref<HTMLCanvasElement | null>(null)
const connected = ref(false)

let source: EventSource | null = null
let target: number[] = []
let current: number[] = []
let raf = 0

function resize() {
  const el = canvas.value
  if (!el) return
  const dpr = window.devicePixelRatio || 1
  el.width = Math.max(1, Math.floor(el.clientWidth * dpr))
  el.height = Math.max(1, Math.floor(props.height * dpr))
  const ctx = el.getContext('2d')
  if (ctx) ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
}

/** Catmull-Rom through the band values so 16 samples read as a smooth ridge. */
function resample(values: number[], count: number): number[] {
  if (values.length < 2) return new Array(count).fill(0)
  const out: number[] = []
  const last = values.length - 1
  for (let i = 0; i < count; i++) {
    const t = (i / (count - 1)) * last
    const i0 = Math.floor(t)
    const i1 = Math.min(last, i0 + 1)
    const i2 = Math.min(last, i0 + 2)
    const i3 = Math.min(last, i0 + 3)
    const p0 = values[Math.max(0, i0 - 1)]
    const p1 = values[i0]
    const p2 = values[i1]
    const p3 = values[i2] ?? p2
    const f = t - i0
    const f2 = f * f
    const f3 = f2 * f
    out.push(
      0.5 *
        (2 * p1 +
          (-p0 + p2) * f +
          (2 * p0 - 5 * p1 + 4 * p2 - p3) * f2 +
          (-p0 + 3 * p1 - 3 * p2 + p3) * f3),
    )
  }
  return out
}

function draw() {
  const el = canvas.value
  const ctx = el?.getContext('2d')
  if (!el || !ctx) return

  const width = el.clientWidth
  const height = props.height
  ctx.clearRect(0, 0, width, height)

  const count = Math.max(8, props.bars)
  if (current.length !== count) current = new Array(count).fill(0)

  for (let i = 0; i < count; i++) {
    const next = target[i] ?? 0
    current[i] += (next - current[i]) * (next > current[i] ? 0.4 : 0.14)
  }

  const middle = height / 2
  const step = width / count
  const barWidth = Math.max(1.5, step * 0.45)

  const gradient = ctx.createLinearGradient(0, 0, 0, height)
  gradient.addColorStop(0, 'rgba(255, 255, 255, 0.0)')
  gradient.addColorStop(0.25, 'rgba(255, 255, 255, 0.75)')
  gradient.addColorStop(0.5, 'rgba(251, 114, 153, 0.95)')
  gradient.addColorStop(0.75, 'rgba(255, 255, 255, 0.75)')
  gradient.addColorStop(1, 'rgba(255, 255, 255, 0.0)')

  ctx.fillStyle = gradient
  ctx.shadowColor = 'rgba(251, 114, 153, 0.45)'
  ctx.shadowBlur = 8

  for (let i = 0; i < count; i++) {
    const value = Math.min(1, Math.max(0, current[i]))
    const half = Math.max(0.75, Math.pow(value, 1.25) * middle)
    const x = i * step + (step - barWidth) / 2
    ctx.beginPath()
    ctx.roundRect(x, middle - half, barWidth, half * 2, barWidth / 2)
    ctx.fill()
  }
  ctx.shadowBlur = 0
}

function loop() {
  draw()
  raf = window.requestAnimationFrame(loop)
}

function disconnect() {
  if (source) {
    source.close()
    source = null
  }
  connected.value = false
  target = []
}

function connect() {
  disconnect()
  if (typeof EventSource === 'undefined') return
  source = new EventSource(apiUrl('/voice/spectrum/stream'))
  source.onopen = () => {
    connected.value = true
  }
  source.onmessage = (event) => {
    try {
      const payload = JSON.parse(event.data)
      const bands = Array.isArray(payload?.bands) ? payload.bands : []
      target = bands.length ? resample(bands.map(Number), props.bars) : []
    } catch {
      target = []
    }
  }
  source.onerror = () => {
    connected.value = false
  }
}

function handleVisibility() {
  if (document.hidden) disconnect()
  else if (props.active) connect()
}

watch(
  () => props.active,
  (active) => {
    if (active && !document.hidden) connect()
    else disconnect()
  },
)

onMounted(() => {
  resize()
  loop()
  if (props.active) connect()
  document.addEventListener('visibilitychange', handleVisibility)
  window.addEventListener('resize', resize)
})

onUnmounted(() => {
  disconnect()
  window.cancelAnimationFrame(raf)
  document.removeEventListener('visibilitychange', handleVisibility)
  window.removeEventListener('resize', resize)
})
</script>

<template>
  <canvas
    ref="canvas"
    class="w-full block"
    :style="{ height: `${height}px` }"
    :class="connected ? 'opacity-100' : 'opacity-0'"
    aria-hidden="true"
  />
</template>

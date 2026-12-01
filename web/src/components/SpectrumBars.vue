<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { apiUrl } from '../api'

const props = withDefaults(defineProps<{ active?: boolean; height?: number; bars?: number }>(), {
  active: true,
  height: 96,
  bars: 16,
})

const canvas = ref<HTMLCanvasElement | null>(null)
const connected = ref(false)

let source: EventSource | null = null
let frame = 0
let target: number[] = []
let current: number[] = []
let raf = 0

function resize() {
  const el = canvas.value
  if (!el) return
  const dpr = window.devicePixelRatio || 1
  const width = el.clientWidth
  el.width = Math.max(1, Math.floor(width * dpr))
  el.height = Math.max(1, Math.floor(props.height * dpr))
  const ctx = el.getContext('2d')
  if (ctx) ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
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

  // Ease toward the latest frame so 10 Hz updates still look smooth at 60 fps.
  for (let i = 0; i < count; i++) {
    const next = target[i] ?? 0
    current[i] += (next - current[i]) * (next > current[i] ? 0.35 : 0.12)
  }

  const gap = 4
  const barWidth = Math.max(2, (width - gap * (count - 1)) / count)
  const gradient = ctx.createLinearGradient(0, height, 0, 0)
  gradient.addColorStop(0, 'rgba(251, 114, 153, 0.85)')
  gradient.addColorStop(0.6, 'rgba(139, 92, 246, 0.75)')
  gradient.addColorStop(1, 'rgba(255, 255, 255, 0.9)')
  ctx.fillStyle = gradient

  for (let i = 0; i < count; i++) {
    const value = Math.max(0.015, current[i])
    const barHeight = Math.pow(value, 1.4) * height
    const x = i * (barWidth + gap)
    const y = height - barHeight
    const radius = Math.min(barWidth / 2, 4)
    ctx.beginPath()
    ctx.roundRect(x, y, barWidth, barHeight, radius)
    ctx.fill()
  }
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
      target = bands.map((value: unknown) => Math.min(1, Math.max(0, Number(value) || 0)))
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
    :class="connected ? 'opacity-100' : 'opacity-40'"
    aria-hidden="true"
  />
</template>

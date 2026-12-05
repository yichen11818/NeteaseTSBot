<script lang="ts">
let logoInstanceSeq = 0
</script>

<script setup lang="ts">
const props = withDefaults(
  defineProps<{
    size?: number
    decorative?: boolean
  }>(),
  {
    size: 34,
    decorative: true,
  },
)

const instanceId = ++logoInstanceSeq
const bgGradId = `tsbot-logo-bg-${instanceId}`
const sheenGradId = `tsbot-logo-sheen-${instanceId}`
</script>

<template>
  <span
    class="brand-logo-mark inline-flex shrink-0 items-center justify-center rounded-[10px] select-none"
    :style="{ width: `${props.size}px`, height: `${props.size}px`, color: 'var(--t-accentInk, #ffffff)' }"
    :aria-hidden="props.decorative ? 'true' : undefined"
  >
    <svg
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      class="h-full w-full"
    >
      <defs>
        <linearGradient :id="bgGradId" x1="4" y1="2" x2="32" y2="34" gradientUnits="userSpaceOnUse">
          <stop offset="0%" style="stop-color: var(--t-accent, #2563eb)" />
          <stop offset="100%" style="stop-color: var(--t-accentStrong, #1d4ed8)" />
        </linearGradient>
        <linearGradient :id="sheenGradId" x1="18" y1="0.5" x2="18" y2="18" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stop-color="#ffffff" stop-opacity="0.18" />
          <stop offset="100%" stop-color="#ffffff" stop-opacity="0" />
        </linearGradient>
      </defs>

      <!-- Clean squircle driven by active theme accent -->
      <rect x="0.5" y="0.5" width="35" height="35" rx="10" :fill="`url(#${bgGradId})`" />
      <rect x="0.5" y="0.5" width="35" height="35" rx="10" :fill="`url(#${sheenGradId})`" />
      <rect
        x="1"
        y="1"
        width="34"
        height="34"
        rx="9.5"
        stroke="#ffffff"
        stroke-opacity="0.16"
        stroke-width="0.75"
      />

      <!-- Crisp 4-bar harmonic audio wave -->
      <rect x="8.4" y="14.6" width="3.4" height="6.8" rx="1.7" fill="currentColor" opacity="0.76" />
      <rect x="13.67" y="9.6" width="3.4" height="16.8" rx="1.7" fill="currentColor" />
      <rect x="18.93" y="12.2" width="3.4" height="11.6" rx="1.7" fill="currentColor" opacity="0.92" />
      <rect x="24.2" y="15.1" width="3.4" height="5.8" rx="1.7" fill="currentColor" opacity="0.76" />
    </svg>
  </span>
</template>

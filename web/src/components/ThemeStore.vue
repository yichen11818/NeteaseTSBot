<script setup lang="ts">
/** Theme store: every theme ships with the build, picking one applies it here. */
import { onMounted, onUnmounted, ref } from 'vue'
import { THEMES, applyTheme, getCurrentTheme, onThemeChange, type ThemeId } from '../theme'

const current = ref<ThemeId>(getCurrentTheme())
const justApplied = ref<ThemeId | null>(null)
let appliedTimer: number | null = null
let stopListening: (() => void) | null = null

function use(id: ThemeId) {
  applyTheme(id)
  current.value = id
  justApplied.value = id
  if (appliedTimer) window.clearTimeout(appliedTimer)
  appliedTimer = window.setTimeout(() => {
    justApplied.value = null
    appliedTimer = null
  }, 1600)
}

onMounted(() => {
  current.value = getCurrentTheme()
  stopListening = onThemeChange((mode) => {
    current.value = mode
  })
})

onUnmounted(() => {
  stopListening?.()
  if (appliedTimer) window.clearTimeout(appliedTimer)
})
</script>

<template>
  <section class="theme-settings-panel rounded-lg border border-gray-200 bg-white">
    <header class="border-b border-gray-100 px-4 py-3 md:px-5">
      <div class="text-sm font-medium text-gray-800">主题商店</div>
      <p class="mt-0.5 text-xs text-gray-500">
        主题随项目一起提供，选择后立即套用到当前浏览器；其他管理端各自选择。
      </p>
    </header>

    <div class="grid gap-3 px-4 py-4 sm:grid-cols-2 md:px-5">
      <button
        v-for="theme in THEMES"
        :key="theme.id"
        type="button"
        class="theme-store-card flex flex-col gap-3 rounded-xl border p-3 text-left"
        :class="
          current === theme.id
            ? 'border-blue-500 ring-2 ring-blue-100'
            : 'border-gray-200 hover:border-gray-300'
        "
        :aria-pressed="current === theme.id"
        @click="use(theme.id)"
      >
        <div class="flex overflow-hidden rounded-lg border border-black/5">
          <span
            v-for="(color, index) in theme.swatches"
            :key="index"
            class="h-10 flex-1"
            :style="{ backgroundColor: color }"
          />
        </div>

        <div class="flex items-start justify-between gap-2">
          <div class="min-w-0">
            <div class="flex items-center gap-1.5">
              <span class="text-sm font-medium text-gray-800">{{ theme.name }}</span>
              <span
                v-if="current === theme.id"
                class="rounded-full bg-blue-50 px-1.5 py-0.5 text-[10px] font-medium text-blue-600"
              >
                使用中
              </span>
            </div>
            <p class="mt-0.5 text-xs leading-5 text-gray-500">{{ theme.summary }}</p>
          </div>
        </div>

        <div class="mt-auto text-xs font-medium" :class="current === theme.id ? 'text-blue-600' : 'text-gray-500'">
          {{ current === theme.id ? (justApplied === theme.id ? '已应用' : '当前主题') : '应用' }}
        </div>
      </button>
    </div>
  </section>
</template>

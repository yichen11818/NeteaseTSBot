<script setup lang="ts">
/** Toolbar theme picker: available to everyone, no admin session needed. */
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { Palette } from 'lucide-vue-next'
import { THEMES, applyTheme, getCurrentTheme, onThemeChange, themeOption, type ThemeId } from '../theme'

const open = ref(false)
const current = ref<ThemeId>(getCurrentTheme())
const root = ref<HTMLElement | null>(null)
const currentName = computed(() => themeOption(current.value).name)
const isDark = computed(() => themeOption(current.value).darkChrome)

let stopListening: (() => void) | null = null

function choose(id: ThemeId) {
  applyTheme(id)
  current.value = id
  open.value = false
}

function onPointerDown(event: PointerEvent) {
  if (!open.value) return
  const target = event.target as Node | null
  if (target && root.value?.contains(target)) return
  open.value = false
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') open.value = false
}

onMounted(() => {
  current.value = getCurrentTheme()
  stopListening = onThemeChange((mode) => {
    current.value = mode
  })
  document.addEventListener('pointerdown', onPointerDown)
  document.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  stopListening?.()
  document.removeEventListener('pointerdown', onPointerDown)
  document.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <div ref="root" class="relative">
    <button
      type="button"
      :class="[
        'theme-toolbar-btn flex items-center gap-1.5 rounded-lg p-2 text-gray-500 transition-colors hover:bg-gray-100 hover:text-gray-900',
        open ? 'theme-toolbar-btn-active' : '',
      ]"
      :title="`主题：${currentName}`"
      :aria-expanded="open"
      aria-haspopup="listbox"
      aria-label="切换主题"
      @click="open = !open"
    >
      <Palette :size="20" />
    </button>

    <div
      v-if="open"
      role="listbox"
      aria-label="主题"
      class="theme-floating-panel absolute right-0 top-full z-50 mt-2 w-64 overflow-hidden rounded-xl border border-gray-200 bg-white p-1.5 shadow-xl"
    >
      <button
        v-for="theme in THEMES"
        :key="theme.id"
        type="button"
        role="option"
        :aria-selected="current === theme.id"
        class="flex w-full items-center gap-2.5 rounded-lg px-2 py-2 text-left transition-colors"
        :class="current === theme.id ? 'bg-blue-50' : 'hover:bg-gray-50'"
        @click="choose(theme.id)"
      >
        <span class="flex overflow-hidden rounded-md border border-black/5">
          <span
            v-for="(color, index) in theme.swatches"
            :key="index"
            class="h-6 w-3"
            :style="{ backgroundColor: color }"
          />
        </span>
        <span class="min-w-0 flex-1">
          <span
            class="block text-xs font-medium"
            :class="current === theme.id ? 'text-blue-600' : 'text-gray-700'"
          >
            {{ theme.name }}
          </span>
          <span class="block truncate text-[11px] text-gray-400">{{ theme.summary }}</span>
        </span>
        <span v-if="current === theme.id" class="text-[11px] font-medium text-blue-600">使用中</span>
      </button>
    </div>
  </div>
</template>

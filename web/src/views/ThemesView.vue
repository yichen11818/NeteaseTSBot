<script setup lang="ts">
/** Theme gallery. Every palette ships with the build; applying one is local. */
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { Check, Palette } from 'lucide-vue-next'
import { THEMES, applyTheme, getCurrentTheme, onThemeChange, themeOption, type ThemeId } from '../theme'
import {
  PLAYER_SKINS,
  applyPlayerSkin,
  getCurrentPlayerSkin,
  onPlayerSkinChange,
  type PlayerSkinId,
} from '../playerSkin'

const current = ref<ThemeId>(getCurrentTheme())
const confirming = ref<ThemeId | null>(null)
const activeName = computed(() => themeOption(current.value).name)
const currentSkin = ref<PlayerSkinId>(getCurrentPlayerSkin())
const confirmingSkin = ref<PlayerSkinId | null>(null)

let stopListening: (() => void) | null = null
let stopSkinListening: (() => void) | null = null
let confirmTimer: number | null = null

function use(id: ThemeId) {
  applyTheme(id)
  current.value = id
  confirming.value = id
  if (confirmTimer) window.clearTimeout(confirmTimer)
  confirmTimer = window.setTimeout(() => {
    confirming.value = null
    confirmTimer = null
  }, 1500)
}

function useSkin(id: PlayerSkinId) {
  applyPlayerSkin(id)
  currentSkin.value = id
  confirmingSkin.value = id
  if (confirmTimer) window.clearTimeout(confirmTimer)
  confirmTimer = window.setTimeout(() => {
    confirmingSkin.value = null
    confirmTimer = null
  }, 1500)
}

onMounted(() => {
  current.value = getCurrentTheme()
  currentSkin.value = getCurrentPlayerSkin()
  stopListening = onThemeChange((mode) => {
    current.value = mode
  })
  stopSkinListening = onPlayerSkinChange((id) => {
    currentSkin.value = id
  })
})

onUnmounted(() => {
  stopListening?.()
  stopSkinListening?.()
  if (confirmTimer) window.clearTimeout(confirmTimer)
})
</script>

<template>
  <div class="mx-auto max-w-5xl px-4 py-8 md:px-6">
    <header class="mb-6">
      <div class="flex items-center gap-2">
        <Palette :size="22" class="text-blue-600" />
        <h1 class="text-xl font-semibold text-gray-900">主题</h1>
      </div>
      <p class="mt-1 text-sm text-gray-500">
        主题随项目一起打包，选择后立即套用到当前浏览器，不影响其他管理端。当前：<span class="font-medium text-gray-700">{{ activeName }}</span>
      </p>
    </header>

    <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-2">
      <article
        v-for="theme in THEMES"
        :key="theme.id"
        class="theme-store-card overflow-hidden rounded-xl border bg-white"
        :class="current === theme.id ? 'border-blue-500 ring-2 ring-blue-100' : 'border-gray-200'"
      >
        <!-- miniature of the console in that palette -->
        <div class="p-3">
          <div
            class="flex h-28 overflow-hidden rounded-lg border border-black/5"
            :style="{ backgroundColor: theme.swatches[0] }"
          >
            <div class="w-1/4 border-r border-black/5" :style="{ backgroundColor: theme.swatches[1] }">
              <div class="mx-2 mt-3 h-1.5 w-3/4 rounded-full" :style="{ backgroundColor: theme.swatches[2], opacity: 0.85 }" />
              <div class="mx-2 mt-2 h-1 w-2/3 rounded-full bg-black/10" />
              <div class="mx-2 mt-1.5 h-1 w-1/2 rounded-full bg-black/10" />
            </div>
            <div class="flex-1 p-3">
              <div class="h-2 w-20 rounded-full" :style="{ backgroundColor: theme.swatches[2] }" />
              <div class="mt-2.5 h-6 rounded-md" :style="{ backgroundColor: theme.swatches[1] }" />
              <div class="mt-2 h-1.5 w-full rounded-full bg-black/10" />
              <div class="mt-1.5 h-1.5 w-4/5 rounded-full bg-black/10" />
            </div>
          </div>
        </div>

        <div class="flex items-start justify-between gap-3 border-t border-gray-100 px-4 py-3">
          <div class="min-w-0">
            <div class="flex items-center gap-1.5">
              <h2 class="text-sm font-medium text-gray-900">{{ theme.name }}</h2>
              <span
                v-if="current === theme.id"
                class="rounded-full bg-blue-50 px-1.5 py-0.5 text-[10px] font-medium text-blue-600"
              >
                使用中
              </span>
              <span
                v-else-if="confirming === theme.id"
                class="rounded-full bg-emerald-50 px-1.5 py-0.5 text-[10px] font-medium text-emerald-600"
              >
                已应用
              </span>
            </div>
            <p class="mt-1 text-xs leading-5 text-gray-500">{{ theme.summary }}</p>
            <div class="mt-2 flex items-center gap-1">
              <span
                v-for="(color, index) in theme.swatches"
                :key="index"
                class="h-3 w-3 rounded-full border border-black/5"
                :style="{ backgroundColor: color }"
              />
            </div>
          </div>

          <button
            type="button"
            class="shrink-0 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors"
            :class="
              current === theme.id
                ? 'cursor-default bg-gray-100 text-gray-500'
                : 'bg-blue-600 text-white hover:bg-blue-700'
            "
            :disabled="current === theme.id"
            @click="use(theme.id)"
          >
            <span class="inline-flex items-center gap-1">
              <Check v-if="current === theme.id" :size="12" />
              {{ current === theme.id ? '已启用' : '应用' }}
            </span>
          </button>
        </div>
      </article>
    </div>

        <section class="mt-10">
      <div class="mb-4">
        <h2 class="text-lg font-semibold text-gray-900">播放页皮肤</h2>
        <p class="mt-1 text-sm text-gray-500">
          只改全屏播放页（点开封面进入的那一页）的底色，和上面的主题互相独立，可以随意组合。
        </p>
      </div>

      <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <article
          v-for="skin in PLAYER_SKINS"
          :key="skin.id"
          class="theme-store-card overflow-hidden rounded-xl border bg-white"
          :class="currentSkin === skin.id ? 'border-blue-500 ring-2 ring-blue-100' : 'border-gray-200'"
        >
          <div class="p-3">
            <div class="relative h-20 overflow-hidden rounded-lg border border-black/5" :style="{ backgroundColor: skin.plate }">
              <span
                v-for="(stop, index) in skin.stops"
                :key="index"
                class="absolute h-16 w-16 -translate-x-1/2 -translate-y-1/2 rounded-full blur-xl"
                :style="{ left: `${stop.x * 100}%`, top: `${stop.y * 100}%`, backgroundColor: stop.hex }"
              />
              <span
                v-if="!skin.stops.length"
                class="absolute inset-0 bg-gradient-to-br from-slate-800 to-slate-950"
              />
            </div>
          </div>
          <div class="flex items-start justify-between gap-3 border-t border-gray-100 px-4 py-3">
            <div class="min-w-0">
              <div class="flex items-center gap-1.5">
                <h3 class="text-sm font-medium text-gray-900">{{ skin.name }}</h3>
                <span
                  v-if="currentSkin === skin.id"
                  class="rounded-full bg-blue-50 px-1.5 py-0.5 text-[10px] font-medium text-blue-600"
                >
                  使用中
                </span>
                <span
                  v-else-if="confirmingSkin === skin.id"
                  class="rounded-full bg-emerald-50 px-1.5 py-0.5 text-[10px] font-medium text-emerald-600"
                >
                  已应用
                </span>
              </div>
              <p class="mt-1 text-xs leading-5 text-gray-500">{{ skin.summary }}</p>
            </div>
            <button
              type="button"
              class="shrink-0 rounded-lg px-3 py-1.5 text-xs font-medium transition-colors"
              :class="
                currentSkin === skin.id
                  ? 'cursor-default bg-gray-100 text-gray-500'
                  : 'bg-blue-600 text-white hover:bg-blue-700'
              "
              :disabled="currentSkin === skin.id"
              @click="useSkin(skin.id)"
            >
              {{ currentSkin === skin.id ? '已启用' : '应用' }}
            </button>
          </div>
        </article>
      </div>
    </section>

<p class="mt-6 text-xs text-gray-400">
      主题只改变配色，不改变布局和功能。若想让所有访客统一使用同一套配色，可在「设置 → 界面外观」中调整品牌与图标后搭配使用。
    </p>
  </div>
</template>

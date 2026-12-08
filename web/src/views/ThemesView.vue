<script setup lang="ts">
/** Theme gallery. Every palette ships with the build; applying one is local. */
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { Check, Palette, Sparkles } from 'lucide-vue-next'
import GradientCanvas from '../components/GradientCanvas.vue'
import { useI18n, translateTheme, translateSkin, translateLayout } from '../i18n'
import { THEMES, applyTheme, getCurrentTheme, onThemeChange, themeOption, type ThemeId } from '../theme'
import {
  PLAYER_LAYOUTS,
  PLAYER_SKINS,
  applyCoverSync,
  applyPlayerLayout,
  applyPlayerSkin,
  getCurrentCoverSync,
  getCurrentPlayerLayout,
  getCurrentPlayerSkin,
  hasSkinOverride,
  onCoverSyncChange,
  onPlayerLayoutChange,
  onPlayerSkinChange,
  onSkinOverrideChange,
  resolvePlayerSkin,
  type PlayerLayoutId,
  type PlayerSkinId,
} from '../playerSkin'

type ToneFilter = 'all' | 'light' | 'dark'

const current = ref<ThemeId>(getCurrentTheme())
const confirming = ref<ThemeId | null>(null)
const toneFilter = ref<ToneFilter>('all')
const activeTheme = computed(() => themeOption(current.value))
const currentSkin = ref<PlayerSkinId>(getCurrentPlayerSkin())
const currentLayout = ref<PlayerLayoutId>(getCurrentPlayerLayout())
const coverSync = ref<boolean>(getCurrentCoverSync())
const confirmingSkin = ref<PlayerSkinId | null>(null)
const overrideTick = ref(0)

const lightCount = computed(() => THEMES.filter((theme) => !theme.darkChrome).length)
const darkCount = computed(() => THEMES.filter((theme) => theme.darkChrome).length)

const filteredThemes = computed(() => {
  if (toneFilter.value === 'light') return THEMES.filter((theme) => !theme.darkChrome)
  if (toneFilter.value === 'dark') return THEMES.filter((theme) => theme.darkChrome)
  return THEMES
})

const { bi, t } = useI18n()
const filterOptions = computed<Array<{ id: ToneFilter; label: string; count: number }>>(() => [
  { id: 'all', label: t('themes.filterAll'), count: THEMES.length },
  { id: 'light', label: t('themes.filterLight'), count: lightCount.value },
  { id: 'dark', label: t('themes.filterDark'), count: darkCount.value },
])

const resolvedSkins = computed(() => {
  void overrideTick.value
  return PLAYER_SKINS.map((skin) => ({
    ...resolvePlayerSkin(skin.id),
    customized: skin.id !== 'classic' && hasSkinOverride(skin.mode),
  }))
})

let stopListening: (() => void) | null = null
let stopSkinListening: (() => void) | null = null
let stopLayoutListening: (() => void) | null = null
let stopOverrideListening: (() => void) | null = null
let stopCoverSyncListening: (() => void) | null = null
let confirmTimer: number | null = null
let skinConfirmTimer: number | null = null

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
  if (skinConfirmTimer) window.clearTimeout(skinConfirmTimer)
  skinConfirmTimer = window.setTimeout(() => {
    confirmingSkin.value = null
    skinConfirmTimer = null
  }, 1500)
}

function useLayout(id: PlayerLayoutId) {
  applyPlayerLayout(id)
  currentLayout.value = id
}

function toggleCoverSyncSetting() {
  const next = !coverSync.value
  applyCoverSync(next)
  coverSync.value = next
}

onMounted(() => {
  current.value = getCurrentTheme()
  currentSkin.value = getCurrentPlayerSkin()
  currentLayout.value = getCurrentPlayerLayout()
  coverSync.value = getCurrentCoverSync()
  stopListening = onThemeChange((mode) => {
    current.value = mode
  })
  stopSkinListening = onPlayerSkinChange((id) => {
    currentSkin.value = id
  })
  stopLayoutListening = onPlayerLayoutChange((id) => {
    currentLayout.value = id
  })
  stopOverrideListening = onSkinOverrideChange(() => {
    overrideTick.value++
  })
  stopCoverSyncListening = onCoverSyncChange((enabled) => {
    coverSync.value = enabled
  })
})

onUnmounted(() => {
  stopListening?.()
  stopSkinListening?.()
  stopLayoutListening?.()
  stopOverrideListening?.()
  stopCoverSyncListening?.()
  if (confirmTimer) window.clearTimeout(confirmTimer)
  if (skinConfirmTimer) window.clearTimeout(skinConfirmTimer)
})
</script>

<template>
  <div class="h-full overflow-y-auto scrollbar-thin bg-gray-50">
    <div class="mx-auto max-w-5xl px-4 py-7 pb-10 md:px-7">
      <header class="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        <div class="flex items-start gap-3.5">
          <div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl border border-blue-200 bg-blue-50 text-blue-600">
            <Palette :size="20" />
          </div>
          <div class="min-w-0">
            <div class="flex flex-wrap items-center gap-2.5">
              <h1 class="text-xl font-semibold text-gray-900">{{ t('themes.title') }}</h1>
              <span class="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-blue-50 px-2.5 py-0.5 text-xs font-medium text-blue-600">
                <span class="inline-flex items-center -space-x-1">
                  <span
                    v-for="(swatch, idx) in activeTheme.swatches"
                    :key="idx"
                    class="h-2.5 w-2.5 rounded-full ring-1 ring-black/15"
                    :style="{ backgroundColor: swatch }"
                  />
                </span>
                {{ bi('当前：', 'Current: ') }}{{ translateTheme(activeTheme.id, activeTheme.name, activeTheme.summary).name }}
              </span>
            </div>
            <p class="mt-1 text-sm text-gray-500">
              {{ bi('主题随项目一起打包，选择后立即套用到当前浏览器，不影响其他管理端。', 'All 16 palettes ship built-in and apply immediately to this browser without affecting other clients.') }}
            </p>
          </div>
        </div>

        <div
          class="theme-filter-group inline-flex shrink-0 self-start rounded-xl p-1 sm:self-auto"
          role="tablist"
          :aria-label="bi('按明暗筛选控制台主题', 'Filter console themes by tone')"
        >
          <button
            v-for="tab in filterOptions"
            :key="tab.id"
            type="button"
            role="tab"
            :aria-selected="toneFilter === tab.id"
            class="rounded-lg px-3 py-1.5 text-xs font-medium transition-all"
            :class="toneFilter === tab.id ? 'theme-filter-tab-active' : 'theme-filter-tab'"
            @click="toneFilter = tab.id"
          >
            {{ tab.label }}
            <span class="ml-0.5 opacity-60">{{ tab.count }}</span>
          </button>
        </div>
      </header>

      <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <article
          v-for="theme in filteredThemes"
          :key="theme.id"
          class="theme-store-card flex flex-col overflow-hidden rounded-xl border bg-white"
          :class="
            current === theme.id
              ? 'border-blue-500 ring-2 ring-blue-100'
              : 'cursor-pointer border-gray-200 hover:border-blue-200'
          "
          @click="current !== theme.id && use(theme.id)"
        >
          <!-- Pure inline-styled miniature console preview (never use Tailwind bg-white/gray-* inside) -->
          <div class="p-3 pb-2.5">
            <div
              class="flex h-28 overflow-hidden rounded-lg"
              :style="{
                backgroundColor: theme.vars.page,
                border: `1px solid ${theme.vars.border}`,
              }"
            >
              <!-- Mini sidebar -->
              <div
                class="flex w-[27%] flex-col gap-1.5 p-2"
                :style="{
                  backgroundColor: theme.vars.panel,
                  borderRight: `1px solid ${theme.vars.border}`,
                }"
              >
                <div class="flex items-center gap-1.5">
                  <span
                    class="h-3.5 w-3.5 shrink-0 rounded-[4px]"
                    :style="{
                      background: `linear-gradient(135deg, ${theme.vars.accent}, ${theme.vars.accentStrong})`,
                    }"
                  />
                  <span
                    class="h-1.5 w-8 rounded-full"
                    :style="{ backgroundColor: theme.vars.text, opacity: 0.78 }"
                  />
                </div>
                <div
                  class="mt-1 flex items-center gap-1 rounded px-1.5 py-1"
                  :style="{
                    backgroundColor: theme.vars.accentSoft,
                    border: `1px solid ${theme.vars.accentLine}`,
                  }"
                >
                  <span class="h-1.5 w-1.5 rounded-full" :style="{ backgroundColor: theme.vars.accent }" />
                  <span class="h-1 w-6 rounded-full" :style="{ backgroundColor: theme.vars.accent }" />
                </div>
                <div class="px-1.5 py-0.5">
                  <span
                    class="block h-1 w-7 rounded-full"
                    :style="{ backgroundColor: theme.vars.muted, opacity: 0.45 }"
                  />
                </div>
                <div class="px-1.5 py-0.5">
                  <span
                    class="block h-1 w-5 rounded-full"
                    :style="{ backgroundColor: theme.vars.muted, opacity: 0.35 }"
                  />
                </div>
              </div>

              <!-- Mini workspace + topbar + bottom player bar -->
              <div class="flex min-w-0 flex-1 flex-col">
                <div
                  class="flex h-4 items-center justify-end gap-1 px-2"
                  :style="{
                    backgroundColor: theme.vars.panel,
                    borderBottom: `1px solid ${theme.vars.border}`,
                  }"
                >
                  <span
                    class="h-1.5 w-1.5 rounded-full"
                    :style="{ backgroundColor: theme.vars.muted, opacity: 0.4 }"
                  />
                  <span class="h-1.5 w-1.5 rounded-full" :style="{ backgroundColor: theme.vars.accent }" />
                </div>

                <div class="flex flex-1 flex-col justify-between gap-1.5 p-2">
                  <div
                    class="flex items-center justify-between gap-2 rounded-md px-2 py-1.5"
                    :style="{
                      backgroundColor: theme.vars.panel,
                      border: `1px solid ${theme.vars.border}`,
                    }"
                  >
                    <div class="space-y-1">
                      <span
                        class="block h-1.5 w-12 rounded-full"
                        :style="{ backgroundColor: theme.vars.text, opacity: 0.8 }"
                      />
                      <span
                        class="block h-1 w-16 rounded-full"
                        :style="{ backgroundColor: theme.vars.muted, opacity: 0.48 }"
                      />
                    </div>
                    <span
                      class="flex h-3.5 w-7 shrink-0 items-center justify-center rounded"
                      :style="{ backgroundColor: theme.vars.accent }"
                    >
                      <span
                        class="h-1 w-3.5 rounded-full"
                        :style="{ backgroundColor: theme.vars.accentInk, opacity: 0.92 }"
                      />
                    </span>
                  </div>

                  <div class="grid grid-cols-2 gap-1.5">
                    <div
                      class="h-3 rounded"
                      :style="{
                        backgroundColor: theme.vars.subtle,
                        border: `1px solid ${theme.vars.border}`,
                      }"
                    />
                    <div
                      class="h-3 rounded"
                      :style="{
                        backgroundColor: theme.vars.subtle,
                        border: `1px solid ${theme.vars.border}`,
                      }"
                    />
                  </div>
                </div>

                <!-- Mini bottom player bar -->
                <div
                  class="relative flex h-3.5 items-center justify-between px-2"
                  :style="{
                    backgroundColor: theme.vars.panel,
                    borderTop: `1px solid ${theme.vars.border}`,
                  }"
                >
                  <span
                    class="absolute -top-px left-0 h-[1.5px]"
                    :style="{ width: '46%', backgroundColor: theme.vars.accent }"
                  />
                  <span
                    class="h-1.5 w-1.5 rounded-[2px]"
                    :style="{ backgroundColor: theme.vars.accent, opacity: 0.85 }"
                  />
                  <span
                    class="h-2 w-2 rounded-full"
                    :style="{
                      backgroundColor: theme.darkChrome ? theme.vars.accent : theme.vars.text,
                    }"
                  />
                  <span
                    class="h-1 w-5 rounded-full"
                    :style="{ backgroundColor: theme.vars.accent, opacity: 0.65 }"
                  />
                </div>
              </div>
            </div>
          </div>

          <div class="flex flex-1 flex-col justify-between border-t border-gray-100 px-4 py-3">
            <div>
              <div class="flex items-center justify-between gap-2">
                <div class="flex min-w-0 items-center gap-1.5">
                  <h2 class="truncate text-sm font-semibold text-gray-900">{{ translateTheme(theme.id, theme.name, theme.summary).name }}</h2>
                  <span class="shrink-0 rounded bg-gray-100 px-1.5 py-0.5 text-[10px] font-medium text-gray-500">
                    {{ theme.darkChrome ? t('themes.darkTag') : t('themes.lightTag') }}
                  </span>
                </div>

                <span
                  v-if="current === theme.id"
                  class="inline-flex shrink-0 items-center gap-1 rounded-lg bg-blue-600 px-2.5 py-1 text-[11px] font-medium text-white"
                >
                  <Check :size="12" />
                  {{ confirming === theme.id ? bi('已应用', 'Applied') : t('themes.active') }}
                </span>
                <button
                  v-else
                  type="button"
                  class="theme-card-apply-btn shrink-0 rounded-lg px-2.5 py-1 text-[11px] font-medium transition-colors"
                  @click.stop="use(theme.id)"
                >
                  {{ bi('应用', 'Apply') }}
                </button>
              </div>

              <p class="mt-1.5 text-xs leading-5 text-gray-500">{{ translateTheme(theme.id, theme.name, theme.summary).summary }}</p>
            </div>

            <div class="mt-2.5 flex items-center gap-1.5">
              <span
                v-for="(color, index) in [theme.vars.page, theme.vars.panel, theme.vars.accentSoft, theme.vars.accent]"
                :key="index"
                class="h-3 w-3 rounded-full"
                :style="{ backgroundColor: color, border: `1px solid ${theme.vars.border}` }"
                :title="color"
              />
            </div>
          </div>
        </article>
      </div>

      <section class="mt-10">
        <div class="mb-4">
          <h2 class="text-lg font-semibold text-gray-900">{{ bi('播放页皮肤', 'Panoramic Player Skins') }}</h2>
          <p class="mt-1 text-sm text-gray-500">
            {{ bi('只改全屏播放页（点开封面进入的那一页）的底色与布局，和上面的主题互相独立，进入播放页后也可随时切换。', 'Applies exclusively to the full-screen player (independent from console themes). Switch anytime inside the player.') }}
          </p>
        </div>

        <!-- Playback Layout Selector -->
        <div class="mb-5">
          <div class="mb-2 flex flex-wrap items-center justify-between gap-1.5">
            <h3 class="text-xs font-semibold uppercase tracking-wider text-gray-500">{{ bi('全屏播放页布局', 'Full-Screen Layouts') }}</h3>
            <span class="text-xs text-gray-400">{{ bi('进入播放页点击「主题」按钮可在 Studio 面板实时切换与调参', 'Open the Theme button inside the player to live-tune layouts & shaders') }}</span>
          </div>
          <div class="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
            <button
              v-for="layout in PLAYER_LAYOUTS"
              :key="layout.id"
              type="button"
              class="theme-store-card flex flex-col items-start rounded-xl border bg-white p-3 text-left transition-colors"
              :class="currentLayout === layout.id ? 'border-blue-500 ring-2 ring-blue-100' : 'border-gray-200 hover:border-blue-200'"
              @click="useLayout(layout.id)"
            >
              <div class="flex w-full items-center justify-between gap-2">
                <div class="flex items-center gap-1.5">
                  <span class="text-sm font-medium text-gray-900">{{ translateLayout(layout.id, layout.name, layout.shortName, layout.summary).name }}</span>
                  <span
                    v-if="layout.badge"
                    class="rounded bg-blue-50 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-blue-600"
                  >
                    {{ layout.badge }}
                  </span>
                </div>
                <span
                  v-if="currentLayout === layout.id"
                  class="rounded-full bg-blue-50 px-1.5 py-0.5 text-[10px] font-medium text-blue-600"
                >
                  {{ t('themes.active') }}
                </span>
              </div>
              <p class="mt-1 text-xs leading-5 text-gray-500">{{ translateLayout(layout.id, layout.name, layout.shortName, layout.summary).summary }}</p>
            </button>
          </div>
        </div>

        <!-- Dynamic album cover color sync toggle -->
        <div class="theme-store-card mb-5 flex items-center justify-between gap-4 rounded-xl border border-gray-200 bg-white px-4 py-3">
          <div class="flex min-w-0 items-center gap-3">
            <div class="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-blue-50 text-blue-600">
              <Sparkles :size="18" />
            </div>
            <div class="min-w-0">
              <div class="text-sm font-medium text-gray-900">{{ bi('跟随专辑封面自动取色', 'OKLab Album Cover Color Sync') }}</div>
              <p class="mt-0.5 text-xs text-gray-500">
                {{ bi('开启后，切换歌曲时自动提取封面主色调适配「流光 / 晴空 / 极光 / 柔雾」皮肤；若封面图床不支持跨域取色则自动回退预设。', 'Automatically extracts dominant colors from album artwork for Flow / Sky / Aurora / Mesh backdrops (falls back to presets if CORS is blocked).') }}
              </p>
            </div>
          </div>
          <button
            type="button"
            class="shrink-0 rounded-lg px-3.5 py-1.5 text-xs font-medium transition-colors"
            :class="coverSync ? 'bg-blue-600 text-white hover:bg-blue-700' : 'bg-gray-100 text-gray-700 hover:bg-gray-200'"
            :aria-pressed="coverSync"
            @click="toggleCoverSyncSetting"
          >
            {{ coverSync ? bi('已开启', 'On') : bi('未开启', 'Off') }}
          </button>
        </div>

        <div class="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <article
            v-for="skin in resolvedSkins"
            :key="skin.id"
            class="theme-store-card flex flex-col overflow-hidden rounded-xl border bg-white"
            :class="
              currentSkin === skin.id
                ? 'border-blue-500 ring-2 ring-blue-100'
                : 'cursor-pointer border-gray-200 hover:border-blue-200'
            "
            @click="currentSkin !== skin.id && useSkin(skin.id)"
          >
            <div class="p-3 pb-2.5">
              <div class="relative h-24 overflow-hidden rounded-lg border border-black/5" :style="{ backgroundColor: skin.plate }">
                <GradientCanvas
                  v-if="skin.stops.length"
                  :stops="skin.stops"
                  :mode="skin.mode"
                  :plate="skin.plate"
                  :params="skin.params"
                  :speed="skin.speed"
                  :soften="skin.soften"
                  :grain="skin.grain"
                  :compact="true"
                  :animate="false"
                />
                <span
                  v-else
                  class="absolute inset-0"
                  style="background: radial-gradient(circle at 28% 35%, rgba(99, 102, 241, 0.55), transparent 58%), radial-gradient(circle at 75% 70%, rgba(236, 72, 153, 0.42), transparent 55%), linear-gradient(135deg, #171929, #090b12);"
                />
              </div>
            </div>
            <div class="flex flex-1 flex-col justify-between border-t border-gray-100 px-4 py-3">
              <div>
                <div class="flex items-center justify-between gap-2">
                  <div class="flex min-w-0 flex-wrap items-center gap-1.5">
                    <h3 class="text-sm font-semibold text-gray-900">{{ translateSkin(skin.id, skin.name, skin.summary).name }}</h3>
                    <span
                      v-if="skin.customized"
                      class="rounded-full bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-700"
                    >
                      {{ bi('已自定义', 'Custom') }}
                    </span>
                  </div>

                  <span
                    v-if="currentSkin === skin.id"
                    class="inline-flex shrink-0 items-center gap-1 rounded-lg bg-blue-600 px-2.5 py-1 text-[11px] font-medium text-white"
                  >
                    <Check :size="12" />
                    {{ confirmingSkin === skin.id ? bi('已应用', 'Applied') : t('themes.active') }}
                  </span>
                  <button
                    v-else
                    type="button"
                    class="theme-card-apply-btn shrink-0 rounded-lg px-2.5 py-1 text-[11px] font-medium transition-colors"
                    @click.stop="useSkin(skin.id)"
                  >
                    {{ bi('应用', 'Apply') }}
                  </button>
                </div>
                <p class="mt-1.5 text-xs leading-5 text-gray-500">{{ translateSkin(skin.id, skin.name, skin.summary).summary }}</p>
              </div>
              <div v-if="skin.stops.length" class="mt-2.5 flex items-center gap-1.5">
                <span
                  v-for="(stop, index) in skin.stops"
                  :key="`${skin.id}-${index}`"
                  class="h-3 w-3 rounded-full border border-black/10"
                  :style="{ backgroundColor: stop.hex }"
                  :title="`${stop.name} · ${stop.hex}`"
                />
              </div>
            </div>
          </article>
        </div>
      </section>

      <p class="mt-6 text-xs text-gray-400">
        {{ bi('主题只改变配色，不改变布局和功能。若想让所有访客统一使用同一套配色，可在「设置 → 界面外观」中调整品牌与图标后搭配使用。', 'Themes only adjust color palettes without altering layout or features. Configure shared branding and favicon under Settings → Branding.') }}
      </p>
    </div>
  </div>
</template>

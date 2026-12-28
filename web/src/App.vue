<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import MusicPlayer from './components/MusicPlayer.vue'
import BrandLogo from './components/BrandLogo.vue'
import ServerSelector from './components/ServerSelector.vue'
import LocaleSwitcher from './components/LocaleSwitcher.vue'
import SplashOverlay from './components/SplashOverlay.vue'
import CommandPaletteModal from './components/CommandPaletteModal.vue'
import ShortcutsHelpModal from './components/ShortcutsHelpModal.vue'
import MiniQueueDrawer from './components/MiniQueueDrawer.vue'
import FloatingToast from './components/FloatingToast.vue'
import LyricsView from './views/LyricsView.vue'
import { useRealtimeEvents } from './composables/useRealtimeEvents'
import { useGlobalShortcuts } from './composables/useGlobalShortcuts'
import { onActionFeedback, type ActionFeedbackEventDetail } from './composables/useActionFeedback'
import { currentServerId, type ServerEntry } from './servers'
import { appConfig } from './appConfig'
import { authState } from './auth'
import { apiGet } from './api'
import { DEMO_MODE } from './demoMode'
import { hostStorageKey, useHostStatusBanner } from './hostRuntime'
import { DOCS_URL, PROJECT_URL, INSTALL_URL } from './projectLinks'
import { useI18n } from './i18n'
import {
  ArrowUpCircle,
  BookOpen,
  Bookmark,
  Clock,
  Compass,
  Github,
  Heart,
  Keyboard,
  ListMusic,
  Menu,
  Palette,
  Search,
  Settings,
  X,
} from 'lucide-vue-next'

defineProps<{ servers: readonly ServerEntry[] }>()
const selectedServer = currentServerId()
const sidebarOpen = ref(false)
const commandPaletteOpen = ref(false)
const shortcutsOpen = ref(false)
const queueDrawerOpen = ref(false)
const lastConsolePath = ref('/search')
const globalToastMessage = ref('')
const globalToastType = ref<'success' | 'info' | 'error'>('success')
let globalToastTimer: number | null = null
let unsubscribeActionFeedback: (() => void) | null = null

function clearGlobalToast() {
  if (globalToastTimer !== null) {
    window.clearTimeout(globalToastTimer)
    globalToastTimer = null
  }
  globalToastMessage.value = ''
}

function showGlobalToast(detail: ActionFeedbackEventDetail) {
  const msg = String(detail.message || '').trim()
  if (!msg) return
  globalToastMessage.value = msg
  globalToastType.value = detail.toastType || (detail.action === 'unbookmark' ? 'info' : 'success')
  if (globalToastTimer !== null) window.clearTimeout(globalToastTimer)
  globalToastTimer = window.setTimeout(() => {
    globalToastMessage.value = ''
    globalToastTimer = null
  }, 2600)
}

const desktopQuery = window.matchMedia('(min-width: 768px)')
const isDesktop = ref(desktopQuery.matches)
function syncDesktop(event: MediaQueryListEvent) {
  isDesktop.value = event.matches
}
onMounted(() => {
  desktopQuery.addEventListener('change', syncDesktop)
  unsubscribeActionFeedback = onActionFeedback(showGlobalToast)
})
onBeforeUnmount(() => {
  desktopQuery.removeEventListener('change', syncDesktop)
  unsubscribeActionFeedback?.()
  clearGlobalToast()
})

const appName = computed(() => appConfig.name)
const { t, bi, isEn } = useI18n()

const docsHomeUrl = computed(() => (isEn.value ? `${DOCS_URL}en/` : DOCS_URL))
const upgradeDocsUrl = computed(() =>
  isEn.value ? `${DOCS_URL}en/guide/install-script` : `${DOCS_URL}guide/install-script`,
)

interface VersionCheckResult {
  current_version: string
  latest_version: string
  update_available: boolean
  release_url: string
  release_name?: string
}

const DISMISSED_UPDATE_KEY = hostStorageKey('tsbot:dismissed-update-version')
const updateInfo = ref<VersionCheckResult | null>(null)
const updateDismissed = ref(false)
let versionCheckedOnce = false

function readDismissedVersion(): string {
  try {
    return window.localStorage.getItem(DISMISSED_UPDATE_KEY) || ''
  } catch {
    return ''
  }
}

function dismissUpdateNotice() {
  updateDismissed.value = true
  if (updateInfo.value?.latest_version) {
    try {
      window.localStorage.setItem(DISMISSED_UPDATE_KEY, updateInfo.value.latest_version)
    } catch {
      // ignore storage errors
    }
  }
}

const showUpdateBanner = computed(() => {
  if (DEMO_MODE || updateDismissed.value || !authState.authenticated) return false
  const info = updateInfo.value
  if (!info || !info.update_available || !info.latest_version) return false
  return readDismissedVersion() !== info.latest_version
})

watch(
  () => authState.authenticated,
  async (authed) => {
    if (!authed || DEMO_MODE || versionCheckedOnce) return
    versionCheckedOnce = true
    try {
      const res = await apiGet<VersionCheckResult>('/admin/version')
      if (res && res.update_available && res.latest_version) {
        updateInfo.value = res
      }
    } catch {
      // Silent fallback when offline or behind proxy
    }
  },
  { immediate: true },
)

const route = useRoute()
const router = useRouter()
const isLyricsRoute = computed(() => route.name === 'lyrics' || route.path.startsWith('/lyrics'))
const isAuthRoute = computed(() => Boolean(route.meta.authPage))
const hostStatusBanner = useHostStatusBanner(bi)

watch(
  () => route.fullPath,
  (nextPath) => {
    sidebarOpen.value = false
    if (!nextPath.startsWith('/lyrics') && !route.meta.authPage) {
      lastConsolePath.value = nextPath || '/search'
    }
  },
  { immediate: true },
)

// Initialize singleton SSE realtime stream across the console
useRealtimeEvents()

function dispatchPlayerCommand(command: string) {
  window.dispatchEvent(new CustomEvent('tsbot:player-cmd', { detail: { command } }))
}

useGlobalShortcuts({
  toggleCommandPalette: () => {
    if (isAuthRoute.value) return
    commandPaletteOpen.value = !commandPaletteOpen.value
  },
  togglePlayPause: () => {
    if (isAuthRoute.value || isLyricsRoute.value || commandPaletteOpen.value) return
    dispatchPlayerCommand('toggle-play')
  },
  nextTrack: () => {
    if (isAuthRoute.value || isLyricsRoute.value || commandPaletteOpen.value) return
    dispatchPlayerCommand('next')
  },
  toggleMute: () => {
    if (isAuthRoute.value || isLyricsRoute.value || commandPaletteOpen.value) return
    dispatchPlayerCommand('toggle-mute')
  },
  volumeUp: () => {
    if (isAuthRoute.value || isLyricsRoute.value || commandPaletteOpen.value) return
    dispatchPlayerCommand('vol-up')
  },
  volumeDown: () => {
    if (isAuthRoute.value || isLyricsRoute.value || commandPaletteOpen.value) return
    dispatchPlayerCommand('vol-down')
  },
  toggleLyrics: () => {
    if (isAuthRoute.value || commandPaletteOpen.value) return
    if (isLyricsRoute.value) {
      void router.push(lastConsolePath.value || '/search')
    } else {
      void router.push('/lyrics')
    }
  },
  toggleQueueDrawer: () => {
    if (isAuthRoute.value || commandPaletteOpen.value) return
    queueDrawerOpen.value = !queueDrawerOpen.value
  },
  toggleShortcutsHelp: () => {
    if (isAuthRoute.value) return
    shortcutsOpen.value = !shortcutsOpen.value
  },
  escape: () => {
    if (commandPaletteOpen.value) {
      commandPaletteOpen.value = false
      return
    }
    if (shortcutsOpen.value) {
      shortcutsOpen.value = false
      return
    }
    if (queueDrawerOpen.value) {
      queueDrawerOpen.value = false
    }
  },
})

function toggleSidebar() {
  sidebarOpen.value = !sidebarOpen.value
}
</script>

<template>
  <div :class="['app-shell min-h-screen select-none transition-colors duration-300', isLyricsRoute ? 'bg-black h-[100dvh] overflow-hidden' : 'bg-gray-50']">
    <SplashOverlay
      :app-name="appName"
      :app-icon="appConfig.iconHref"
      :subtitle="bi('多平台音乐机器人控制台', 'Multi-Source Music Bot Console')"
    />

    <div v-if="(isAuthRoute || isLyricsRoute) && servers.length" class="fixed left-4 top-3 z-[80]">
      <ServerSelector :servers="servers" :selected="selectedServer" />
    </div>

    <RouterView v-if="isAuthRoute" />

    <template v-else>
      <!-- Underlying console shell subtly scales back while fullscreen player sheet rises -->
      <div
        :class="[
          'tsbot-console-backdrop transition-all duration-300 ease-out origin-center',
          isLyricsRoute ? 'scale-[0.975] opacity-70 pointer-events-none overflow-hidden h-[100dvh]' : 'scale-100 opacity-100',
        ]"
        :aria-hidden="isLyricsRoute ? 'true' : undefined"
      >
        <!-- Mobile sidebar backdrop -->
        <div
          v-if="sidebarOpen && !isLyricsRoute"
          class="fixed inset-x-0 top-0 bottom-20 bg-black bg-opacity-50 z-[55] md:hidden"
          @click="toggleSidebar"
        ></div>

        <!-- Sidebar -->
        <aside
          :inert="(!isDesktop && !sidebarOpen) || isLyricsRoute"
          :aria-hidden="(!isDesktop && !sidebarOpen) || isLyricsRoute"
          :class="[
            'theme-sidebar-shell fixed top-0 bottom-20 left-0 w-56 lg:w-64 bg-white/95 backdrop-blur-sm border-r border-gray-200 z-[60] md:z-40 transform transition-transform duration-300 ease-out shadow-[4px_0_24px_rgba(0,0,0,0.02)]',
            sidebarOpen ? 'translate-x-0' : '-translate-x-full md:translate-x-0',
          ]"
        >
          <div class="flex flex-col h-full">
            <!-- Logo/Brand -->
            <div class="ts-sidebar-brand flex h-16 flex-shrink-0 items-center justify-between border-b border-gray-200 px-5">
              <div class="flex min-w-0 items-center gap-3">
                <BrandLogo :size="34" />
                <h1 class="truncate text-[16px] font-bold text-gray-900 tracking-tight">{{ appName }}</h1>
              </div>
              <button
                @click="toggleSidebar"
                :aria-label="t('nav.closeNav')"
                class="md:hidden p-2 text-gray-400 hover:text-gray-700 hover:bg-gray-100 rounded-lg transition-colors"
              >
                <X :size="20" />
              </button>
            </div>

            <!-- Navigation -->
            <nav class="flex-1 px-3.5 py-5 overflow-y-auto scrollbar-thin">
              <div class="space-y-1">
                <div class="px-3 text-[11px] font-semibold text-gray-400 uppercase tracking-wider mb-2 mt-0.5">{{ t('nav.discover') }}</div>

                <RouterLink
                  to="/search"
                  class="nav-item"
                  active-class="nav-item-active"
                >
                  <Search :size="19" />
                  <span>{{ t('nav.search') }}</span>
                </RouterLink>

                <RouterLink
                  to="/playlists"
                  class="nav-item"
                  active-class="nav-item-active"
                >
                  <Compass :size="19" />
                  <span>{{ t('nav.playlists') }}</span>
                </RouterLink>
              </div>

              <div class="space-y-1 mt-7">
                <div class="px-3 text-[11px] font-semibold text-gray-400 uppercase tracking-wider mb-2">{{ t('nav.myMusic') }}</div>

                <RouterLink
                  to="/queue"
                  class="nav-item"
                  active-class="nav-item-active"
                >
                  <ListMusic :size="19" />
                  <span>{{ t('nav.queue') }}</span>
                </RouterLink>

                <RouterLink
                  to="/likes"
                  class="nav-item"
                  active-class="nav-item-active"
                >
                  <Heart :size="19" />
                  <span>{{ t('nav.likes') }}</span>
                </RouterLink>

                <RouterLink
                  to="/favorites"
                  class="nav-item"
                  active-class="nav-item-active"
                >
                  <Bookmark :size="19" />
                  <span>{{ t('nav.favorites') }}</span>
                </RouterLink>

                <RouterLink
                  to="/history"
                  class="nav-item"
                  active-class="nav-item-active"
                >
                  <Clock :size="19" />
                  <span>{{ t('nav.history') }}</span>
                </RouterLink>
              </div>
            </nav>
          </div>
        </aside>

        <!-- Main content -->
        <div class="ts-main-shell md:ml-56 lg:ml-64 flex flex-col h-[100dvh] pb-20">
          <!-- Top bar -->
          <header class="theme-topbar-shell relative z-40 flex h-16 flex-shrink-0 items-center justify-between border-b border-gray-200 bg-white px-4 md:px-6">
            <div class="flex items-center gap-3 min-w-0">
              <button
                @click="toggleSidebar"
                :aria-label="t('nav.openNav')"
                class="md:hidden p-2 text-gray-500 hover:text-gray-700 -ml-2"
              >
                <Menu :size="20" />
              </button>
              <ServerSelector :servers="servers" :selected="selectedServer" />
              <button
                type="button"
                class="tsbot-cmd-trigger theme-toolbar-btn hidden sm:inline-flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs transition-colors"
                :title="t('nav.commandPalette')"
                @click="commandPaletteOpen = true"
              >
                <Search :size="14" />
                <span class="hidden lg:inline">{{ bi('快捷搜歌 / 命令...', 'Quick search / commands...') }}</span>
                <kbd class="tsbot-cmd-kbd rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold">Ctrl K</kbd>
              </button>
            </div>

            <div class="flex items-center gap-1 sm:gap-1.5">
              <button
                type="button"
                class="theme-toolbar-btn sm:hidden p-2 text-gray-500 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-colors"
                :title="t('nav.commandPalette')"
                :aria-label="t('nav.commandPalette')"
                @click="commandPaletteOpen = true"
              >
                <Search :size="19" />
              </button>
              <button
                type="button"
                class="theme-toolbar-btn hidden md:inline-flex p-2 text-gray-500 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-colors"
                :title="t('nav.shortcuts')"
                :aria-label="t('nav.shortcuts')"
                @click="shortcutsOpen = true"
              >
                <Keyboard :size="19" />
              </button>
              <LocaleSwitcher variant="default" />
              <a
                :href="docsHomeUrl"
                target="_blank"
                rel="noreferrer"
                class="theme-toolbar-btn p-2 text-gray-500 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-colors"
                :title="bi('在线文档站', 'Documentation')"
                :aria-label="bi('在线文档站', 'Documentation')"
              >
                <BookOpen :size="19" />
              </a>
              <a
                :href="PROJECT_URL"
                target="_blank"
                rel="noreferrer"
                class="theme-toolbar-btn p-2 text-gray-500 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-colors"
                :title="t('nav.github')"
                :aria-label="t('nav.github')"
              >
                <Github :size="20" />
              </a>
              <RouterLink
                to="/themes"
                class="theme-toolbar-btn p-2 text-gray-500 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-colors"
                active-class="theme-toolbar-btn-active"
                :title="t('nav.themes')"
                :aria-label="t('nav.themes')"
              >
                <Palette :size="20" />
              </RouterLink>
              <RouterLink
                to="/settings"
                class="theme-toolbar-btn p-2 text-gray-500 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-colors"
                active-class="theme-toolbar-btn-active"
                :title="t('nav.settings')"
                :aria-label="t('nav.settings')"
              >
                <Settings :size="20" />
              </RouterLink>
            </div>
          </header>

          <div
            v-if="hostStatusBanner"
            role="status"
            class="demo-banner flex flex-wrap items-center justify-between gap-2 border-b border-blue-200 bg-blue-50 px-4 py-1.5 text-xs text-blue-900 md:px-6"
          >
            <span>{{ hostStatusBanner.text }}</span>
            <RouterLink
              v-if="hostStatusBanner.actionTo && hostStatusBanner.actionLabel"
              :to="hostStatusBanner.actionTo"
              class="font-semibold underline underline-offset-2"
            >
              {{ hostStatusBanner.actionLabel }}
            </RouterLink>
          </div>
          <div v-else-if="DEMO_MODE" role="note" class="demo-banner flex flex-wrap items-center justify-between gap-2 border-b border-blue-200 bg-blue-50 px-4 py-2 text-xs text-blue-900 md:px-6">
            <span><strong>{{ t('demo.bannerTitle') }}</strong> · {{ t('demo.bannerBody') }}</span>
            <a :href="INSTALL_URL" target="_blank" rel="noopener noreferrer" class="font-semibold underline underline-offset-2">{{ t('demo.deployCta') }}</a>
          </div>
          <div
            v-if="showUpdateBanner && updateInfo"
            role="status"
            class="flex flex-wrap items-center justify-between gap-2 border-b border-indigo-200 bg-indigo-50/90 px-4 py-1.5 text-xs text-indigo-900 md:px-6"
          >
            <span class="inline-flex items-center gap-1.5">
              <ArrowUpCircle :size="15" class="text-indigo-600 shrink-0" />
              {{
                bi(
                  `发现新版本 v${updateInfo.latest_version}（当前 v${updateInfo.current_version}）`,
                  `New version v${updateInfo.latest_version} available (current v${updateInfo.current_version})`,
                )
              }}
            </span>
            <div class="flex items-center gap-3">
              <a
                :href="updateInfo.release_url"
                target="_blank"
                rel="noopener noreferrer"
                class="font-semibold underline underline-offset-2 hover:text-indigo-700"
              >
                {{ bi('更新日志', 'Release Notes') }}
              </a>
              <a
                :href="upgradeDocsUrl"
                target="_blank"
                rel="noopener noreferrer"
                class="font-semibold underline underline-offset-2 hover:text-indigo-700"
              >
                {{ bi('一键升级指南', 'Upgrade Guide') }}
              </a>
              <button
                type="button"
                class="rounded p-0.5 text-indigo-500 hover:bg-indigo-100 hover:text-indigo-800"
                :title="bi('忽略此版本', 'Dismiss this version')"
                @click="dismissUpdateNotice"
              >
                <X :size="14" />
              </button>
            </div>
          </div>

          <!-- Content area -->
          <main class="flex-1 min-h-0 relative z-0">
            <RouterView v-if="!isLyricsRoute" v-slot="{ Component, route: currentRoute }">
              <Transition name="route-shell" mode="out-in">
                <div :key="currentRoute.path" class="route-shell-stage h-full min-h-0">
                  <component :is="Component" />
                </div>
              </Transition>
            </RouterView>
          </main>
        </div>
      </div>

      <!-- Bottom Music Player with smooth slide away when fullscreen sheet rises -->
      <Transition name="player-bar-slide">
        <MusicPlayer
          v-if="!isLyricsRoute"
          :queue-drawer-open="queueDrawerOpen"
          @open-queue-drawer="queueDrawerOpen = !queueDrawerOpen"
        />
      </Transition>

      <!-- Fullscreen Player Sheet sliding smoothly UP from bottom player bar -->
      <Transition name="player-sheet">
        <div
          v-if="isLyricsRoute"
          class="tsbot-player-sheet fixed inset-0 z-[70] h-[100dvh] w-full overflow-hidden bg-black shadow-2xl"
        >
          <div
            v-if="DEMO_MODE"
            class="pointer-events-none fixed left-1/2 top-[18px] z-[80] max-w-[calc(100vw-11.5rem)] -translate-x-1/2 truncate rounded-full bg-black/45 px-3 py-1 text-[11px] font-medium text-white/95 shadow-sm backdrop-blur-md sm:px-3.5 sm:text-xs md:top-5"
          >
            {{ t('demo.pill') }}
          </div>
          <LyricsView />
        </div>
      </Transition>

      <!-- Global overlays -->
      <CommandPaletteModal
        :open="commandPaletteOpen"
        @close="commandPaletteOpen = false"
        @open-queue-drawer="queueDrawerOpen = true"
        @open-shortcuts="shortcutsOpen = true"
      />
      <ShortcutsHelpModal
        :open="shortcutsOpen"
        @close="shortcutsOpen = false"
      />
      <MiniQueueDrawer
        :open="queueDrawerOpen"
        @close="queueDrawerOpen = false"
      />
      <FloatingToast
        :message="globalToastMessage"
        :type="globalToastType"
        @close="clearGlobalToast"
      />
    </template>
  </div>
</template>

<style scoped>
.tsbot-cmd-trigger {
  background: var(--t-subtle, #eef1f6);
  border: 1px solid var(--t-border, #e1e6ef);
  color: var(--t-muted, #526071);
}

.tsbot-cmd-trigger:hover {
  color: var(--t-text, #111827);
  border-color: var(--t-accentLine, #c2d8fe);
}

.tsbot-cmd-kbd {
  background: var(--t-panel, #ffffff);
  border: 1px solid var(--t-border, #e1e6ef);
  color: var(--t-muted, #526071);
}

/* Fullscreen Now-Playing sheet rising smoothly up from the bottom player bar */
.player-sheet-enter-active {
  transition:
    transform 440ms cubic-bezier(0.22, 1, 0.36, 1),
    border-radius 440ms cubic-bezier(0.22, 1, 0.36, 1),
    opacity 240ms ease-out;
  will-change: transform, border-radius, opacity;
}

.player-sheet-leave-active {
  transition:
    transform 360ms cubic-bezier(0.32, 0.72, 0, 1),
    border-radius 360ms cubic-bezier(0.32, 0.72, 0, 1),
    opacity 320ms ease-in;
  will-change: transform, border-radius, opacity;
}

.player-sheet-enter-from,
.player-sheet-leave-to {
  transform: translate3d(0, 100%, 0);
  border-radius: 28px 28px 0 0;
  opacity: 0.92;
}

.player-sheet-enter-to,
.player-sheet-leave-from {
  transform: translate3d(0, 0, 0);
  border-radius: 0;
  opacity: 1;
}

/* Bottom mini-player gently recedes downward as the fullscreen sheet takes over */
.player-bar-slide-enter-active,
.player-bar-slide-leave-active {
  transition: transform 280ms cubic-bezier(0.22, 1, 0.36, 1), opacity 220ms ease;
}

.player-bar-slide-enter-from,
.player-bar-slide-leave-to {
  transform: translate3d(0, 100%, 0);
  opacity: 0;
}

@media (prefers-reduced-motion: reduce) {
  .player-sheet-enter-active,
  .player-sheet-leave-active,
  .player-bar-slide-enter-active,
  .player-bar-slide-leave-active,
  .tsbot-console-backdrop {
    transition-duration: 120ms !important;
  }
  .player-sheet-enter-from,
  .player-sheet-leave-to {
    transform: none;
    border-radius: 0;
    opacity: 0;
  }
}
</style>

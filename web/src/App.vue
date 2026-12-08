<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import MusicPlayer from './components/MusicPlayer.vue'
import BrandLogo from './components/BrandLogo.vue'
import ServerSelector from './components/ServerSelector.vue'
import { currentServerId, type ServerEntry } from './servers'
import { appConfig } from './appConfig'
import { DEMO_MODE } from './demoMode'
import { PROJECT_URL, INSTALL_URL } from './projectLinks'
import { useI18n } from './i18n'
import { 
  Bookmark,
  Clock, 
  Compass,
  Github,
  Globe,
  Heart, 
  ListMusic, 
  Menu,
  Palette,
  Search, 
  Settings,
  X
} from 'lucide-vue-next'

defineProps<{ servers: readonly ServerEntry[] }>()
const selectedServer = currentServerId()
const sidebarOpen = ref(false)
const desktopQuery = window.matchMedia('(min-width: 768px)')
const isDesktop = ref(desktopQuery.matches)
function syncDesktop(event: MediaQueryListEvent) { isDesktop.value = event.matches }
onMounted(() => desktopQuery.addEventListener('change', syncDesktop))
onBeforeUnmount(() => desktopQuery.removeEventListener('change', syncDesktop))
const appName = computed(() => appConfig.name)
const { t, toggleLocale } = useI18n()

const route = useRoute()
watch(() => route.fullPath, () => { sidebarOpen.value = false })
const isLyricsRoute = computed(() => route.name === 'lyrics' || route.path.startsWith('/lyrics'))
const isAuthRoute = computed(() => Boolean(route.meta.authPage))

function toggleSidebar() {
  sidebarOpen.value = !sidebarOpen.value
}

</script>

<template>
  <div :class="['app-shell min-h-screen select-none transition-colors duration-300', isLyricsRoute ? 'bg-black h-[100dvh] overflow-hidden' : 'bg-gray-50']">
    <div v-if="(isAuthRoute || isLyricsRoute) && servers.length" class="fixed left-4 top-3 z-50">
      <ServerSelector :servers="servers" :selected="selectedServer" />
    </div>
    <RouterView v-if="isAuthRoute" />
    <template v-if="isLyricsRoute">
      <div v-if="DEMO_MODE" class="pointer-events-none fixed left-1/2 top-[18px] z-50 max-w-[calc(100vw-11.5rem)] -translate-x-1/2 truncate rounded-full bg-black/45 px-3 py-1 text-[11px] font-medium text-white/95 shadow-sm backdrop-blur-md sm:px-3.5 sm:text-xs md:top-5">{{ t('demo.pill') }}</div>
      <div class="h-full relative z-0">
        <RouterView v-slot="{ Component, route: currentRoute }">
          <Transition name="route-shell" mode="out-in">
            <div :key="currentRoute.fullPath" class="route-shell-stage h-full min-h-0">
              <component :is="Component" />
            </div>
          </Transition>
        </RouterView>
      </div>
    </template>

    <template v-else-if="!isAuthRoute">
      <!-- Mobile sidebar backdrop -->
      <div 
        v-if="sidebarOpen" 
        class="fixed inset-x-0 top-0 bottom-20 bg-black bg-opacity-50 z-[55] md:hidden"
        @click="toggleSidebar"
      ></div>
      
      <!-- Sidebar -->
      <aside 
        :inert="!isDesktop && !sidebarOpen"
        :aria-hidden="!isDesktop && !sidebarOpen"
        :class="[
          'theme-sidebar-shell fixed top-0 bottom-20 left-0 w-56 lg:w-64 bg-white/95 backdrop-blur-sm border-r border-gray-200 z-[60] md:z-40 transform transition-transform duration-300 ease-out shadow-[4px_0_24px_rgba(0,0,0,0.02)]',
          sidebarOpen ? 'translate-x-0' : '-translate-x-full md:translate-x-0'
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
          <div class="flex items-center gap-4">
            <button 
              @click="toggleSidebar"
              :aria-label="t('nav.openNav')"
              class="md:hidden p-2 text-gray-500 hover:text-gray-700 -ml-2"
            >
              <Menu :size="20" />
            </button>
            <ServerSelector :servers="servers" :selected="selectedServer" />
          </div>
          
          <div class="flex items-center gap-1.5 sm:gap-2">
            <button
              type="button"
              @click="toggleLocale"
              class="theme-toolbar-btn inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-semibold text-gray-600 hover:text-gray-900 hover:bg-gray-100 rounded-lg transition-colors"
              :title="t('lang.switchTo')"
              :aria-label="t('lang.switchTo')"
            >
              <Globe :size="15" />
              <span>{{ t('lang.shortSwitch') }}</span>
            </button>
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

        <div v-if="DEMO_MODE" role="note" class="demo-banner flex flex-wrap items-center justify-between gap-2 border-b border-blue-200 bg-blue-50 px-4 py-2 text-xs text-blue-900 md:px-6">
          <span><strong>{{ t('demo.bannerTitle') }}</strong> · {{ t('demo.bannerBody') }}</span>
          <a :href="INSTALL_URL" target="_blank" rel="noopener noreferrer" class="font-semibold underline underline-offset-2">{{ t('demo.deployCta') }}</a>
        </div>
        
        <!-- Content area -->
        <main class="flex-1 min-h-0 relative z-0">
          <RouterView v-slot="{ Component, route: currentRoute }">
            <Transition name="route-shell" mode="out-in">
              <div :key="currentRoute.fullPath" class="route-shell-stage h-full min-h-0">
                <component :is="Component" />
              </div>
            </Transition>
          </RouterView>
        </main>
      </div>
    </template>
    
    <!-- Music Player -->
    <MusicPlayer v-if="!isLyricsRoute && !isAuthRoute" />
  </div>
</template>

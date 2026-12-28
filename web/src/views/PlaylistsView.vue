<script setup lang="ts">
import { onMounted, ref, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { onBeforeRouteLeave } from 'vue-router'
import { apiGet } from '../api'
import { enqueueNeteaseTracks, summarizeBulkEnqueueFailures } from '../utils/queue'
import { getFavoritePlaylistSource, getFavoritePlaylists, toggleFavoritePlaylist } from '../utils/favorites'
import { 
  ListMusic, 
  RefreshCw, 
  AlertCircle,
  User,
  Play,
  Heart,
  TrendingUp,
  Star,
  Check,
  Loader2,
} from 'lucide-vue-next'
import EmptyState from '../components/EmptyState.vue'
import LoadingSpinner from '../components/LoadingSpinner.vue'
import { emitActionFeedback, useActionFeedback } from '../composables/useActionFeedback'
import { useI18n } from '../i18n'
import { hostStorageKey } from '../hostRuntime'

const { bi, isEn } = useI18n()
const router = useRouter()
const error = ref('')
const status = ref('')
const loading = ref(false)
const categories = ref<any[]>([])
const selectedCategory = ref('全部')
const playlists = ref<any[]>([])
const highQualityPlaylists = ref<any[]>([])
const recommendPlaylists = ref<any[]>([])

const scrollEl = ref<HTMLElement | null>(null)
const STATE_KEY = hostStorageKey('tsbot:state:/playlists')

const favoritePlaylistIds = ref<Set<number>>(new Set())
const actionFeedback = useActionFeedback()
const fetchingPlaylistId = ref<string>('')

function playlistActionState(id: number | string) {
  const key = `pl:${id}`
  if (fetchingPlaylistId.value === key) return 'pending'
  return actionFeedback.stateOf(key)
}

function refreshFavoritePlaylistIds() {
  favoritePlaylistIds.value = new Set(
    getFavoritePlaylists()
      .filter((p) => getFavoritePlaylistSource(p) === 'netease')
      .map((p) => Number(p.id))
      .filter((id) => Number.isFinite(id) && id > 0),
  )
}

function isLocalFavPlaylist(id: number | string): boolean {
  const n = Number(id)
  if (!Number.isFinite(n) || n <= 0) return false
  return favoritePlaylistIds.value.has(n)
}

function toggleLocalFavPlaylist(pl: any) {
  const liked = toggleFavoritePlaylist(pl)
  refreshFavoritePlaylistIds()
  const name = String(pl?.name || '').trim()
  emitActionFeedback({
    action: liked ? 'bookmark' : 'unbookmark',
    title: name,
    message: liked
      ? bi(`已本地收藏歌单「${name}」`, `Bookmarked playlist "${name}"`)
      : bi(`已取消收藏歌单「${name}」`, `Removed playlist "${name}" from bookmarks`),
    toastType: liked ? 'success' : 'info',
  })
}

async function loadCategories() {
  try {
    const res = await apiGet<any>('/netease/playlist/categories')
    categories.value = res?.sub || []
  } catch (e) {
    console.error('Failed to load categories:', e)
  }
}

async function loadPlaylists(cat: string = '全部') {
  loading.value = true
  error.value = ''
  
  try {
    const [topRes, highQualityRes, recommendRes] = await Promise.all([
      apiGet<any>(`/netease/playlist/top?cat=${encodeURIComponent(cat)}&limit=30`),
      apiGet<any>(`/netease/playlist/highquality?cat=${encodeURIComponent(cat)}&limit=10`),
      apiGet<any>('/netease/recommend/playlists?limit=10')
    ])
    
    playlists.value = topRes?.playlists || []
    highQualityPlaylists.value = highQualityRes?.playlists || []
    recommendPlaylists.value = recommendRes?.result || []
  } catch (e: any) {
    error.value = String(e?.message ?? e)
  } finally {
    loading.value = false
  }
}

async function selectCategory(cat: string) {
  selectedCategory.value = cat
  await loadPlaylists(cat)
}

function goToPlaylist(id: number | string) {
  saveState()
  router.push(`/playlist/${id}`)
}

function saveState() {
  const el = scrollEl.value
  if (!el) return
  sessionStorage.setItem(
    STATE_KEY,
    JSON.stringify({
      category: selectedCategory.value,
      scrollTop: el.scrollTop || 0,
    }),
  )
}

function loadSavedState(): { category?: string; scrollTop?: number } {
  try {
    const raw = sessionStorage.getItem(STATE_KEY)
    if (!raw) return {}
    const obj = JSON.parse(raw)
    return typeof obj === 'object' && obj ? obj : {}
  } catch {
    return {}
  }
}

async function restoreScroll(top: number) {
  const el = scrollEl.value
  if (!el) return
  if (!Number.isFinite(top) || top <= 0) return
  await nextTick()
  el.scrollTop = top
}

onBeforeRouteLeave(() => {
  saveState()
  return true
})

async function addPlaylistToQueue(playlist: any) {
  const key = `pl:${playlist.id}`
  if (fetchingPlaylistId.value === key || actionFeedback.isPending(key)) return
  error.value = ''
  status.value = ''

  let tracks: any[] = []
  fetchingPlaylistId.value = key
  try {
    const detailRes = await apiGet<any>(`/netease/playlist/${playlist.id}/detail`)
    tracks = detailRes?.playlist?.tracks || []
  } catch (e: any) {
    error.value = String(e?.message ?? e)
    actionFeedback.markError(key)
    return
  } finally {
    if (fetchingPlaylistId.value === key) fetchingPlaylistId.value = ''
  }

  if (tracks.length === 0) {
    error.value = bi('歌单为空或无法获取歌曲', 'Playlist is empty or tracks could not be loaded')
    actionFeedback.markError(key)
    return
  }

  const confirmed = confirm(
    bi(
      `确定要将歌单《${playlist.name}》的全部 ${tracks.length} 首歌曲添加到播放队列吗？\n\n歌单较大时可能需要一点时间，请耐心等待。`,
      `Add all ${tracks.length} tracks from "${playlist.name}" to the play queue?\n\nLarger playlists may take a moment to load.`,
    ),
  )

  if (!confirmed) {
    return
  }

  await actionFeedback.run(
    key,
    async () => {
      const result = await enqueueNeteaseTracks(tracks, {
        onProgress(current, total, title) {
          status.value = bi(`正在添加 ${current}/${total}：${title}`, `Adding ${current}/${total}: ${title}`)
        },
      })

      status.value = ''
      if (result.failed.length > 0) {
        error.value = bi(
          `有 ${result.failed.length} 首歌曲添加失败：${summarizeBulkEnqueueFailures(result.failed)}`,
          `Failed to add ${result.failed.length} track(s): ${summarizeBulkEnqueueFailures(result.failed)}`,
        )
      }

      emitActionFeedback({
        action: 'queue',
        count: result.addedCount,
        title: String(playlist.name || ''),
        message: result.failed.length > 0
          ? bi(
              `已添加 ${result.addedCount} 首歌曲到播放队列，${result.failed.length} 首失败`,
              `Added ${result.addedCount} track(s) to queue, ${result.failed.length} failed`,
            )
          : bi(
              `已将《${playlist.name}》的 ${result.addedCount} 首歌曲加入队列`,
              `Added ${result.addedCount} track(s) from "${playlist.name}" to queue`,
            ),
      })
    },
    {
      onError(e: any) {
        status.value = ''
        error.value = String(e?.message ?? e)
      },
    },
  )
}

function formatPlayCount(count: number): string {
  if (isEn.value) {
    if (count >= 1_000_000_000) return `${(count / 1_000_000_000).toFixed(1)}B`
    if (count >= 1_000_000) return `${(count / 1_000_000).toFixed(1)}M`
    if (count >= 1_000) return `${(count / 1_000).toFixed(1)}K`
    return count.toString()
  }
  if (count >= 100000000) {
    return `${(count / 100000000).toFixed(1)}亿`
  } else if (count >= 10000) {
    return `${(count / 10000).toFixed(1)}万`
  }
  return count.toString()
}

onMounted(() => {
  void (async () => {
    const saved = loadSavedState()
    const savedCategory = typeof saved.category === 'string' && saved.category ? saved.category : '全部'
    selectedCategory.value = savedCategory

    refreshFavoritePlaylistIds()
    await loadCategories()
    await loadPlaylists(selectedCategory.value)
    await restoreScroll(Number(saved.scrollTop ?? 0))
  })()
})
</script>

<template>
  <div class="h-full flex flex-col bg-gray-50">
    <!-- Header -->
    <div class="bg-white/80 backdrop-blur-md border-b border-gray-200 px-6 py-4 sticky top-0 z-20 shadow-sm transition-all duration-300">
      <div class="flex items-center justify-between mb-4">
        <h1 class="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <ListMusic :size="28" class="text-blue-600" />
          {{ bi('发现歌单', 'Discover Playlists') }}
        </h1>
        <button 
          @click="loadPlaylists(selectedCategory)"
          :disabled="loading"
          class="btn-secondary text-sm py-1.5 px-3"
        >
          <RefreshCw :size="16" :class="{ 'animate-spin': loading }" />
          <span class="hidden sm:inline">{{ bi('刷新', 'Refresh') }}</span>
        </button>
      </div>
      
      <!-- Category filter -->
      <div v-if="categories.length > 0" class="flex flex-wrap gap-2">
        <button
          @click="selectCategory('全部')"
          class="px-4 py-1.5 text-sm rounded-full transition-all duration-200 font-medium border"
          :class="[
            selectedCategory === '全部' 
              ? 'bg-blue-600 text-white border-blue-600 shadow-md shadow-blue-200' 
              : 'bg-white text-gray-600 border-gray-200 hover:bg-gray-50 hover:border-gray-300'
          ]"
        >
          {{ bi('全部', 'All') }}
        </button>
        <button
          v-for="category in categories.slice(0, 15)"
          :key="category.name"
          @click="selectCategory(category.name)"
          class="px-4 py-1.5 text-sm rounded-full transition-all duration-200 font-medium border"
          :class="[
            selectedCategory === category.name 
              ? 'bg-blue-600 text-white border-blue-600 shadow-md shadow-blue-200' 
              : 'bg-white text-gray-600 border-gray-200 hover:bg-gray-50 hover:border-gray-300'
          ]"
        >
          {{ category.name }}
        </button>
      </div>
    </div>

    <!-- Content -->
    <div ref="scrollEl" class="flex-1 overflow-y-auto px-4 py-4 md:px-6 md:py-6 pb-24 scrollbar-thin">
      <!-- Status messages -->
      <div v-if="error" class="mb-6 bg-red-50 border border-red-200 rounded-xl p-4 flex items-center gap-3 text-red-700">
        <AlertCircle :size="20" class="flex-shrink-0" />
        <div>
          <div class="font-medium">{{ bi('加载失败', 'Failed to load') }}</div>
          <div class="text-sm opacity-90">{{ error }}</div>
        </div>
      </div>
      
      <div v-if="status" class="mb-6 bg-green-50 border border-green-200 rounded-xl p-4 flex items-center gap-3 text-green-700 status-success shadow-sm">
        <div class="font-medium">{{ status }}</div>
      </div>
      
      <!-- Loading state -->
      <div v-if="loading && !playlists.length" class="h-64 flex items-center justify-center">
        <LoadingSpinner :text="bi('正在加载歌单...', 'Loading playlists...')" />
      </div>
      
      <!-- Content sections -->
      <div v-else class="space-y-10 max-w-[1600px] mx-auto">
        <!-- High quality playlists -->
        <section v-if="highQualityPlaylists.length > 0" class="fade-in">
          <h2 class="text-xl font-bold text-gray-900 mb-5 flex items-center gap-2">
            <Star :size="24" class="text-yellow-500 fill-yellow-500" />
            {{ bi('精品歌单', 'Featured Playlists') }}
          </h2>
          <div class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-3 sm:gap-4 md:gap-6">
            <div
              v-for="playlist in highQualityPlaylists"
              :key="playlist.id"
              class="group relative flex flex-col gap-3 cursor-pointer"
              @click="goToPlaylist(playlist.id)"
            >
              <div class="relative aspect-square rounded-xl overflow-hidden shadow-sm transition-all duration-300 group-hover:shadow-xl group-hover:-translate-y-1">
                <button
                  class="absolute top-2 left-2 z-10 p-1.5 rounded-full backdrop-blur-md transition-colors"
                  :class="isLocalFavPlaylist(playlist.id) ? 'bg-pink-50 text-pink-600' : 'bg-black/40 text-white/90 hover:bg-pink-50 hover:text-pink-600'"
                  @click.stop="toggleLocalFavPlaylist({ id: playlist.id, name: playlist.name, coverImgUrl: playlist.coverImgUrl, playCount: playlist.playCount, creator: playlist.creator })"
                  :title="isLocalFavPlaylist(playlist.id) ? bi('取消本地收藏', 'Remove bookmark') : bi('本地收藏', 'Bookmark locally')"
                >
                  <Heart :size="14" :fill="isLocalFavPlaylist(playlist.id) ? 'currentColor' : 'none'" />
                </button>
                <img 
                  :src="playlist.coverImgUrl + '?param=300y300'" 
                  :alt="playlist.name"
                  class="w-full h-full object-cover transition-transform duration-500 group-hover:scale-110"
                />
                <!-- Hover Overlay -->
                <!-- Hover Overlay -->
                <div
                  class="absolute inset-0 bg-black/20 transition-opacity duration-300 flex items-center justify-center backdrop-blur-[2px]"
                  :class="playlistActionState(playlist.id) !== 'idle' ? 'opacity-100' : 'opacity-0 group-hover:opacity-100'"
                >
                  <button
                    type="button"
                    class="w-12 h-12 rounded-full flex items-center justify-center shadow-lg transition-all duration-300"
                    :class="playlistActionState(playlist.id) === 'done'
                      ? 'bg-emerald-500 text-white scale-100'
                      : 'bg-white/90 text-blue-600 transform scale-50 group-hover:scale-100 hover:bg-white hover:scale-110'"
                    :disabled="playlistActionState(playlist.id) === 'pending'"
                    @click.stop="addPlaylistToQueue(playlist)"
                    :title="playlistActionState(playlist.id) === 'done' ? bi('已加入队列', 'Added to queue') : bi('添加到播放队列', 'Add to play queue')"
                  >
                    <Loader2 v-if="playlistActionState(playlist.id) === 'pending'" :size="22" class="animate-spin" />
                    <Check v-else-if="playlistActionState(playlist.id) === 'done'" :size="24" :stroke-width="2.5" />
                    <Play v-else :size="24" fill="currentColor" class="ml-1" />
                  </button>
                </div>
                <!-- Play Count Badge -->
                <div class="absolute top-2 right-2 bg-black/60 backdrop-blur-md text-white text-[10px] px-2 py-0.5 rounded-full flex items-center gap-1">
                  <Play :size="10" fill="currentColor" />
                  {{ formatPlayCount(playlist.playCount) }}
                </div>
              </div>
              
              <div class="min-w-0">
                <h3 class="font-bold text-gray-900 text-sm line-clamp-2 leading-snug group-hover:text-blue-600 transition-colors mb-1" :title="playlist.name">
                  {{ playlist.name }}
                </h3>
                <p class="text-xs text-gray-500 flex items-center gap-1 truncate">
                  <User :size="12" />
                  {{ playlist.creator?.nickname }}
                </p>
              </div>
            </div>
          </div>
        </section>

        <!-- Recommended playlists -->
        <section v-if="recommendPlaylists.length > 0" class="fade-in">
          <h2 class="text-xl font-bold text-gray-900 mb-5 flex items-center gap-2">
            <TrendingUp :size="24" class="text-green-500" />
            {{ bi('推荐歌单', 'Recommended Playlists') }}
          </h2>
          <div class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-3 sm:gap-4 md:gap-6">
            <div
              v-for="playlist in recommendPlaylists"
              :key="playlist.id"
              class="group relative flex flex-col gap-3 cursor-pointer"
              @click="goToPlaylist(playlist.id)"
            >
              <div class="relative aspect-square rounded-xl overflow-hidden shadow-sm transition-all duration-300 group-hover:shadow-xl group-hover:-translate-y-1">
                <button
                  class="absolute top-2 left-2 z-10 p-1.5 rounded-full backdrop-blur-md transition-colors"
                  :class="isLocalFavPlaylist(playlist.id) ? 'bg-pink-50 text-pink-600' : 'bg-black/40 text-white/90 hover:bg-pink-50 hover:text-pink-600'"
                  @click.stop="toggleLocalFavPlaylist({ id: playlist.id, name: playlist.name, picUrl: playlist.picUrl, playCount: playlist.playCount, creator: playlist.creator })"
                  :title="isLocalFavPlaylist(playlist.id) ? bi('取消本地收藏', 'Remove bookmark') : bi('本地收藏', 'Bookmark locally')"
                >
                  <Heart :size="14" :fill="isLocalFavPlaylist(playlist.id) ? 'currentColor' : 'none'" />
                </button>
                <img 
                  :src="playlist.picUrl + '?param=300y300'" 
                  :alt="playlist.name"
                  class="w-full h-full object-cover transition-transform duration-500 group-hover:scale-110"
                />
                 <!-- Hover Overlay -->
                <div
                  class="absolute inset-0 bg-black/20 transition-opacity duration-300 flex items-center justify-center backdrop-blur-[2px]"
                  :class="playlistActionState(playlist.id) !== 'idle' ? 'opacity-100' : 'opacity-0 group-hover:opacity-100'"
                >
                  <button
                    type="button"
                    class="w-12 h-12 rounded-full flex items-center justify-center shadow-lg transition-all duration-300"
                    :class="playlistActionState(playlist.id) === 'done'
                      ? 'bg-emerald-500 text-white scale-100'
                      : 'bg-white/90 text-green-600 transform scale-50 group-hover:scale-100 hover:bg-white hover:scale-110'"
                    :disabled="playlistActionState(playlist.id) === 'pending'"
                    @click.stop="addPlaylistToQueue(playlist)"
                    :title="playlistActionState(playlist.id) === 'done' ? bi('已加入队列', 'Added to queue') : bi('添加到播放队列', 'Add to play queue')"
                  >
                    <Loader2 v-if="playlistActionState(playlist.id) === 'pending'" :size="22" class="animate-spin" />
                    <Check v-else-if="playlistActionState(playlist.id) === 'done'" :size="24" :stroke-width="2.5" />
                    <Play v-else :size="24" fill="currentColor" class="ml-1" />
                  </button>
                </div>
                <div class="absolute top-2 right-2 bg-black/60 backdrop-blur-md text-white text-[10px] px-2 py-0.5 rounded-full flex items-center gap-1">
                  <Play :size="10" fill="currentColor" />
                  {{ formatPlayCount(playlist.playCount) }}
                </div>
              </div>
              <div class="min-w-0">
                <h3 class="font-bold text-gray-900 text-sm line-clamp-2 leading-snug group-hover:text-green-600 transition-colors mb-1" :title="playlist.name">
                  {{ playlist.name }}
                </h3>
              </div>
            </div>
          </div>
        </section>

        <!-- All playlists -->
        <section v-if="playlists.length > 0" class="fade-in">
          <h2 class="text-xl font-bold text-gray-900 mb-5 flex items-center gap-2">
            <ListMusic :size="24" class="text-blue-500" />
            {{ bi(`${selectedCategory} 歌单`, selectedCategory === '全部' ? 'All Playlists' : `${selectedCategory} Playlists`) }}
          </h2>
          <div class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-3 sm:gap-4 md:gap-6">
            <div
              v-for="playlist in playlists"
              :key="playlist.id"
              class="group relative flex flex-col gap-3 cursor-pointer"
              @click="goToPlaylist(playlist.id)"
            >
              <div class="relative aspect-square rounded-xl overflow-hidden shadow-sm transition-all duration-300 group-hover:shadow-xl group-hover:-translate-y-1">
                <button
                  class="absolute top-2 left-2 z-10 p-1.5 rounded-full backdrop-blur-md transition-colors"
                  :class="isLocalFavPlaylist(playlist.id) ? 'bg-pink-50 text-pink-600' : 'bg-black/40 text-white/90 hover:bg-pink-50 hover:text-pink-600'"
                  @click.stop="toggleLocalFavPlaylist({ id: playlist.id, name: playlist.name, coverImgUrl: playlist.coverImgUrl, playCount: playlist.playCount, creator: playlist.creator })"
                  :title="isLocalFavPlaylist(playlist.id) ? bi('取消本地收藏', 'Remove bookmark') : bi('本地收藏', 'Bookmark locally')"
                >
                  <Heart :size="14" :fill="isLocalFavPlaylist(playlist.id) ? 'currentColor' : 'none'" />
                </button>
                <img 
                  :src="playlist.coverImgUrl + '?param=300y300'" 
                  :alt="playlist.name"
                  class="w-full h-full object-cover transition-transform duration-500 group-hover:scale-110"
                />
                 <!-- Hover Overlay -->
                <!-- Hover Overlay -->
                <div
                  class="absolute inset-0 bg-black/20 transition-opacity duration-300 flex items-center justify-center backdrop-blur-[2px]"
                  :class="playlistActionState(playlist.id) !== 'idle' ? 'opacity-100' : 'opacity-0 group-hover:opacity-100'"
                >
                  <button
                    type="button"
                    class="w-12 h-12 rounded-full flex items-center justify-center shadow-lg transition-all duration-300"
                    :class="playlistActionState(playlist.id) === 'done'
                      ? 'bg-emerald-500 text-white scale-100'
                      : 'bg-white/90 text-blue-600 transform scale-50 group-hover:scale-100 hover:bg-white hover:scale-110'"
                    :disabled="playlistActionState(playlist.id) === 'pending'"
                    @click.stop="addPlaylistToQueue(playlist)"
                    :title="playlistActionState(playlist.id) === 'done' ? bi('已加入队列', 'Added to queue') : bi('添加到播放队列', 'Add to play queue')"
                  >
                    <Loader2 v-if="playlistActionState(playlist.id) === 'pending'" :size="22" class="animate-spin" />
                    <Check v-else-if="playlistActionState(playlist.id) === 'done'" :size="24" :stroke-width="2.5" />
                    <Play v-else :size="24" fill="currentColor" class="ml-1" />
                  </button>
                </div>
                <div class="absolute top-2 right-2 bg-black/60 backdrop-blur-md text-white text-[10px] px-2 py-0.5 rounded-full flex items-center gap-1">
                  <Play :size="10" fill="currentColor" />
                  {{ formatPlayCount(playlist.playCount) }}
                </div>
              </div>
              
              <div class="min-w-0">
                <h3 class="font-bold text-gray-900 text-sm line-clamp-2 leading-snug group-hover:text-blue-600 transition-colors mb-1" :title="playlist.name">
                  {{ playlist.name }}
                </h3>
                <p class="text-xs text-gray-500 flex items-center gap-1 truncate">
                  <User :size="12" />
                  {{ playlist.creator?.nickname }}
                </p>
              </div>
            </div>
          </div>
        </section>

        <!-- Empty state -->
        <EmptyState
          v-if="!loading && playlists.length === 0 && highQualityPlaylists.length === 0 && recommendPlaylists.length === 0"
          :icon="ListMusic"
          :title="bi('暂无歌单', 'No playlists found')"
          :description="bi('尝试选择其他分类或刷新页面', 'Try selecting another category or refreshing the page')"
        />
      </div>
    </div>
  </div>
</template>

<style scoped>
.line-clamp-2 {
  display: -webkit-box;
  line-clamp: 2;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>

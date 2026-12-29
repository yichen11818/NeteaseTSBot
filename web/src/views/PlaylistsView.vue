<script setup lang="ts">
import { computed, onMounted, ref, nextTick } from 'vue'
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
  Search,
  X,
} from 'lucide-vue-next'
import EmptyState from '../components/EmptyState.vue'
import LoadingSpinner from '../components/LoadingSpinner.vue'
import { emitActionFeedback, useActionFeedback } from '../composables/useActionFeedback'
import { useI18n } from '../i18n'
import { hostStorageKey } from '../hostRuntime'
import { neteaseUserHeaders } from '../utils/userAccounts'
import { playlistCoverUrl } from '../utils/artwork'

const { bi, isEn } = useI18n()
const router = useRouter()
const error = ref('')
const status = ref('')
const loading = ref(false)
const categories = ref<any[]>([])
const displayCategories = computed(() =>
  categories.value.filter((c) => c?.name && c.name !== '全部').slice(0, 15),
)
const selectedCategory = ref('全部')
const playlists = ref<any[]>([])
const highQualityPlaylists = ref<any[]>([])
const recommendPlaylists = ref<any[]>([])

// Keyword playlist search state
const searchInput = ref('')
const activeSearchKeyword = ref('')
const searchResults = ref<any[]>([])
const searchTotal = ref(0)
const searchHasMore = ref(false)
const searchLoading = ref(false)
const searchLoadingMore = ref(false)
const SEARCH_PAGE_SIZE = 30
let searchReqSeq = 0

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
  if (activeSearchKeyword.value) {
    activeSearchKeyword.value = ''
    searchInput.value = ''
    searchResults.value = []
    searchTotal.value = 0
    searchHasMore.value = false
  }
  selectedCategory.value = cat
  await loadPlaylists(cat)
}

async function searchPlaylists(isLoadMore = false) {
  const kw = (isLoadMore ? activeSearchKeyword.value : searchInput.value).trim()
  if (!kw) {
    clearSearch()
    return
  }
  const reqId = ++searchReqSeq
  const offset = isLoadMore ? searchResults.value.length : 0
  if (!isLoadMore) {
    activeSearchKeyword.value = kw
    searchLoading.value = true
    searchResults.value = []
    searchTotal.value = 0
    searchHasMore.value = false
    error.value = ''
  } else {
    if (searchLoadingMore.value || !searchHasMore.value) return
    searchLoadingMore.value = true
  }
  try {
    const res = await apiGet<any>(
      `/netease/playlist/search?keywords=${encodeURIComponent(kw)}&limit=${SEARCH_PAGE_SIZE}&offset=${offset}`,
    )
    if (reqId !== searchReqSeq) return
    const incoming: any[] = Array.isArray(res?.playlists)
      ? res.playlists
      : Array.isArray(res?.result?.playlists)
        ? res.result.playlists
        : []
    if (isLoadMore) {
      const existingIds = new Set(searchResults.value.map((p) => String(p.id)))
      const merged = [...searchResults.value]
      for (const item of incoming) {
        if (!existingIds.has(String(item.id))) {
          existingIds.add(String(item.id))
          merged.push(item)
        }
      }
      searchResults.value = merged
    } else {
      searchResults.value = incoming
    }
    const rawTotal = Number(res?.total ?? res?.result?.playlistCount ?? searchResults.value.length)
    searchTotal.value = Number.isFinite(rawTotal) && rawTotal >= searchResults.value.length
      ? rawTotal
      : searchResults.value.length
    if (typeof res?.has_more === 'boolean') {
      searchHasMore.value = res.has_more && incoming.length > 0
    } else {
      searchHasMore.value = incoming.length > 0 && searchResults.value.length < searchTotal.value
    }
  } catch (e: any) {
    if (reqId !== searchReqSeq) return
    error.value = String(e?.message ?? e)
  } finally {
    if (reqId === searchReqSeq) {
      searchLoading.value = false
      searchLoadingMore.value = false
    }
  }
}

function clearSearch() {
  searchReqSeq++
  searchInput.value = ''
  activeSearchKeyword.value = ''
  searchResults.value = []
  searchTotal.value = 0
  searchHasMore.value = false
  searchLoading.value = false
  searchLoadingMore.value = false
  error.value = ''
  if (!playlists.value.length && !loading.value) {
    void loadPlaylists(selectedCategory.value)
  }
}

function refreshCurrentView() {
  if (activeSearchKeyword.value) {
    void searchPlaylists(false)
  } else {
    void loadPlaylists(selectedCategory.value)
  }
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
      searchKeyword: activeSearchKeyword.value,
      scrollTop: el.scrollTop || 0,
    }),
  )
}

function loadSavedState(): { category?: string; searchKeyword?: string; scrollTop?: number } {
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
    const detailRes = await apiGet<any>(`/netease/playlist/${playlist.id}/detail`, neteaseUserHeaders())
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
    const savedKeyword = typeof saved.searchKeyword === 'string' ? saved.searchKeyword.trim() : ''
    selectedCategory.value = savedCategory

    refreshFavoritePlaylistIds()
    await loadCategories()
    if (savedKeyword) {
      searchInput.value = savedKeyword
      await searchPlaylists(false)
    } else {
      await loadPlaylists(selectedCategory.value)
    }
    await restoreScroll(Number(saved.scrollTop ?? 0))
  })()
})
</script>

<template>
  <div class="h-full flex flex-col bg-gray-50">
    <!-- Header -->
    <div class="bg-white/80 backdrop-blur-md border-b border-gray-200 px-6 py-4 sticky top-0 z-20 shadow-sm transition-all duration-300">
      <div class="flex flex-wrap items-center justify-between gap-3 mb-3">
        <h1 class="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <ListMusic :size="28" class="text-blue-600" />
          {{ bi('发现歌单', 'Discover Playlists') }}
        </h1>
        <button 
          @click="refreshCurrentView"
          :disabled="loading || searchLoading"
          class="btn-secondary text-sm py-1.5 px-3"
        >
          <RefreshCw :size="16" :class="{ 'animate-spin': loading || searchLoading }" />
          <span class="hidden sm:inline">{{ bi('刷新', 'Refresh') }}</span>
        </button>
      </div>

      <!-- Playlist Keyword Search Bar -->
      <div class="flex flex-wrap items-center gap-2 mb-3.5 max-w-2xl">
        <div class="relative flex-1 min-w-[200px] group">
          <Search :size="17" class="absolute left-3.5 top-1/2 -translate-y-1/2 text-gray-400 group-focus-within:text-blue-500 transition-colors" />
          <input
            v-model="searchInput"
            type="text"
            :aria-label="bi('按关键词搜索网易云歌单', 'Search NetEase playlists by keyword')"
            :placeholder="bi('按关键词搜索网易云歌单（如：纯音乐、工作学习、二次元、周杰伦）...', 'Search NetEase playlists by keyword (e.g. lo-fi, anime, study)...')"
            class="w-full pl-10 pr-9 py-2 bg-gray-100/70 border border-gray-200 rounded-xl text-sm text-gray-900 focus:bg-white focus:border-blue-500 focus:ring-2 focus:ring-blue-100 outline-none transition-all"
            @keyup.enter="searchPlaylists(false)"
          />
          <button
            v-if="searchInput || activeSearchKeyword"
            type="button"
            class="absolute right-2.5 top-1/2 -translate-y-1/2 p-1 rounded-md text-gray-400 hover:text-gray-700 transition-colors"
            :title="bi('清空搜索', 'Clear search')"
            :aria-label="bi('清空搜索', 'Clear search')"
            @click="clearSearch"
          >
            <X :size="15" />
          </button>
        </div>
        <button
          type="button"
          :disabled="searchLoading || !searchInput.trim()"
          class="btn-primary text-sm py-2 px-4 shrink-0"
          @click="searchPlaylists(false)"
        >
          <Loader2 v-if="searchLoading" :size="15" class="animate-spin" />
          <Search v-else :size="15" />
          <span>{{ bi('搜歌单', 'Search') }}</span>
        </button>
      </div>
      
      <!-- Category filter -->
      <div v-if="categories.length > 0" class="flex flex-wrap gap-2">
        <button
          @click="selectCategory('全部')"
          class="px-4 py-1.5 text-sm rounded-full transition-all duration-200 font-medium border"
          :class="[
            !activeSearchKeyword && selectedCategory === '全部' 
              ? 'bg-blue-600 text-white border-blue-600 shadow-md shadow-blue-200' 
              : 'bg-white text-gray-600 border-gray-200 hover:bg-gray-50 hover:border-gray-300'
          ]"
        >
          {{ bi('全部', 'All') }}
        </button>
        <button
          v-for="category in displayCategories"
          :key="category.name"
          @click="selectCategory(category.name)"
          class="px-4 py-1.5 text-sm rounded-full transition-all duration-200 font-medium border"
          :class="[
            !activeSearchKeyword && selectedCategory === category.name 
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
      
      <!-- Search Results Mode -->
      <div v-if="activeSearchKeyword" class="space-y-6 max-w-[1600px] mx-auto fade-in">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div class="flex flex-wrap items-center gap-2.5">
            <h2 class="text-xl font-bold text-gray-900 flex items-center gap-2">
              <Search :size="20" class="text-blue-600" />
              {{ bi(`「${activeSearchKeyword}」的歌单搜索结果`, `Playlists matching "${activeSearchKeyword}"`) }}
            </h2>
            <span
              v-if="!searchLoading && searchTotal > 0"
              class="rounded-full bg-gray-100 px-2.5 py-0.5 text-xs font-medium text-gray-600 tabular-nums"
            >
              {{ bi(`共 ${searchTotal} 个`, `${searchTotal} total`) }}
            </span>
          </div>
          <button
            type="button"
            class="btn-secondary text-xs py-1.5 px-3"
            @click="clearSearch"
          >
            {{ bi('返回分类广场', 'Back to Categories') }}
          </button>
        </div>

        <div v-if="searchLoading" class="h-64 flex items-center justify-center">
          <LoadingSpinner :text="bi('正在搜索歌单...', 'Searching playlists...')" />
        </div>

        <EmptyState
          v-else-if="searchResults.length === 0"
          :icon="ListMusic"
          :title="bi('没有找到匹配的歌单', 'No matching playlists found')"
          :description="bi('换个关键词试试，或返回分类广场浏览推荐歌单', 'Try another keyword or go back to browse featured playlists')"
          :action-text="bi('返回分类广场', 'Back to Categories')"
          @action="clearSearch"
        />

        <template v-else>
          <div class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-3 sm:gap-4 md:gap-6">
            <div
              v-for="playlist in searchResults"
              :key="playlist.id"
              class="group relative flex flex-col gap-3 cursor-pointer"
              @click="goToPlaylist(playlist.id)"
            >
              <div class="relative aspect-square rounded-xl overflow-hidden shadow-sm transition-all duration-300 group-hover:shadow-xl group-hover:-translate-y-1 bg-gray-100">
                <button
                  class="absolute top-2 left-2 z-10 p-1.5 rounded-full backdrop-blur-md transition-colors"
                  :class="isLocalFavPlaylist(playlist.id) ? 'bg-pink-50 text-pink-600' : 'bg-black/40 text-white/90 hover:bg-pink-50 hover:text-pink-600'"
                  @click.stop="toggleLocalFavPlaylist({ id: playlist.id, name: playlist.name, coverImgUrl: playlist.coverImgUrl, playCount: playlist.playCount, trackCount: playlist.trackCount, creator: playlist.creator })"
                  :title="isLocalFavPlaylist(playlist.id) ? bi('取消本地收藏', 'Remove bookmark') : bi('本地收藏', 'Bookmark locally')"
                >
                  <Heart :size="14" :fill="isLocalFavPlaylist(playlist.id) ? 'currentColor' : 'none'" />
                </button>
                <img
                  v-if="playlistCoverUrl(playlist.coverImgUrl, '300y300')"
                  referrerpolicy="no-referrer"
                  :src="playlistCoverUrl(playlist.coverImgUrl, '300y300')"
                  :alt="playlist.name"
                  class="w-full h-full object-cover transition-transform duration-500 group-hover:scale-110"
                />
                <div v-else class="theme-accent-gradient w-full h-full flex items-center justify-center">
                  <ListMusic :size="32" class="opacity-80" />
                </div>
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
                <div
                  v-if="playlist.playCount > 0"
                  class="absolute top-2 right-2 bg-black/60 backdrop-blur-md text-white text-[10px] px-2 py-0.5 rounded-full flex items-center gap-1"
                >
                  <Play :size="10" fill="currentColor" />
                  {{ formatPlayCount(playlist.playCount) }}
                </div>
                <!-- Track Count Badge -->
                <div
                  v-if="playlist.trackCount > 0"
                  class="absolute bottom-2 right-2 bg-black/60 backdrop-blur-md text-white text-[10px] px-2 py-0.5 rounded-md tabular-nums"
                >
                  {{ bi(`${playlist.trackCount} 首`, `${playlist.trackCount}`) }}
                </div>
              </div>

              <div class="min-w-0">
                <h3 class="font-bold text-gray-900 text-sm line-clamp-2 leading-snug group-hover:text-blue-600 transition-colors mb-1" :title="playlist.name">
                  {{ playlist.name }}
                </h3>
                <p v-if="playlist.creator?.nickname" class="text-xs text-gray-500 flex items-center gap-1 truncate">
                  <User :size="12" />
                  {{ playlist.creator.nickname }}
                </p>
              </div>
            </div>
          </div>

          <div v-if="searchHasMore" class="flex justify-center pt-2">
            <button
              type="button"
              :disabled="searchLoadingMore"
              class="btn-secondary px-6 py-2 text-sm"
              @click="searchPlaylists(true)"
            >
              <Loader2 v-if="searchLoadingMore" :size="15" class="animate-spin" />
              <span>{{ searchLoadingMore ? bi('正在加载更多...', 'Loading more...') : bi('加载更多歌单', 'Load More Playlists') }}</span>
            </button>
          </div>
          <div v-else class="text-center text-xs text-gray-400 pt-1">
            {{ bi(`已显示全部 ${searchResults.length} 个匹配歌单`, `Showing all ${searchResults.length} matching playlists`) }}
          </div>
        </template>
      </div>

      <!-- Loading state -->
      <div v-else-if="loading && !playlists.length" class="h-64 flex items-center justify-center">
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

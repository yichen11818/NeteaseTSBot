<script setup lang="ts">
import { artworkUrl } from '../utils/artwork'
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { apiGet, apiPost } from '../api'
import { 
  Search, 
  Play, 
  Plus, 
  ListPlus,
  Heart, 
  Clock,
  Music,
  Loader2,
  User,
  Settings,
  ExternalLink,
  Star,
  Tv,
  ThumbsUp,
  Coins,
  Library,
  Layers,
  AlertTriangle,
  Check,
  X
} from 'lucide-vue-next'
import EmptyState from '../components/EmptyState.vue'
import LoadingSpinner from '../components/LoadingSpinner.vue'
import FloatingErrorToast from '../components/FloatingErrorToast.vue'
import QueueActionButton from '../components/QueueActionButton.vue'
import UniversalSourcePanel from '../components/UniversalSourcePanel.vue'
import ExtendedSourcesPanel from '../components/ExtendedSourcesPanel.vue'
import NeteaseDiscoveryPanel from '../components/NeteaseDiscoveryPanel.vue'
import { emitActionFeedback, useActionFeedback } from '../composables/useActionFeedback'
import { detectSharePlatform, isSharePlatformEnabled, type ShareSourceFlags } from '../utils/shareDetect'
import {
  canUseAggregatedSearch,
  DEFAULT_SOURCE_FEATURES,
  getEnabledSearchableSources,
  getEnabledSearchPlatforms,
  hasAnyUniversalSource,
  parseSourceFeatures,
  resolveSelectedPlatform,
  type AggregatedSourceId,
  type SearchPlatformId,
  type SourceFeatureFlags,
} from '../utils/sourceFeatures'
import {
  buildAggregatedEnqueueRequest,
  buildAggregatedSearchUrl,
  interleaveAggregatedResults,
  normalizeAggregatedSourceItems,
  type AggregatedSourceSummary,
  type AggregatedTrack,
} from '../utils/aggregatedSearch'
import { DOCS_URL } from '../projectLinks'
import { useI18n } from '../i18n'
import { bilibiliUserHeaders } from '../utils/userAccounts'
import {
  buildFavoritePlaylistRoute,
  getFavoriteSongKey,
  getFavoriteSongs,
  isFavoritePlaylist,
  isFavoriteSong,
  toggleFavoritePlaylist,
  toggleFavoriteSong,
} from '../utils/favorites'
import { buildNeteaseQueuePayload } from '../utils/queue'
import { qqmusicQualityPayload } from '../utils/qqmusicQuality'
import { useTransientMessage } from '../composables/useTransientMessage'
import { DEMO_MODE } from '../demoMode'
import { serverStorageKey } from '../servers'
import { hostCookieConfigRoute } from '../hostRuntime'

const SEARCH_HISTORY_KEY = serverStorageKey('search-history')

const keywords = ref('')
const error = ref('')
const neteaseApiReachable = ref<boolean | null>(null)
const neteaseDocsUrl = computed(() =>
  isEn.value ? `${DOCS_URL}en/config/netease-api` : `${DOCS_URL}config/netease-api`,
)
const fallbackBuiltInPlatform = computed<SearchPlatformId | null>(() => {
  if (qqmusicEnabled.value) return 'qqmusic'
  if (bilibiliEnabled.value) return 'bilibili'
  if (kugouEnabled.value) return 'kugou'
  if (ytdlpEnabled.value) return 'ytdlp'
  return null
})
function switchToBuiltInFallback() {
  const next = fallbackBuiltInPlatform.value
  if (!next) return
  selectPlatform(next)
  if (keywords.value.trim() && (next === 'qqmusic' || next === 'bilibili')) {
    void search()
  }
}
const status = ref('')
const songs = ref<any[]>([])
const loading = ref(false)
const suggestions = ref<string[]>([])
const hotSearches = ref<any[]>([])
const showSuggestions = ref(false)
const isSearchFocused = ref(false)
const defaultKeyword = ref('')
const { t, bi, isEn } = useI18n()
const cookieConfigLink = computed(() => hostCookieConfigRoute(bi) ?? { to: '/cookie', label: t('search.configureQQ') })
const selectedPlatform = ref<SearchPlatformId>('all')
const sourceFeatures = ref<SourceFeatureFlags>({ ...DEFAULT_SOURCE_FEATURES })
const neteaseEnabled = computed(() => sourceFeatures.value.netease_enabled)
const qqmusicEnabled = computed(() => sourceFeatures.value.qqmusic_enabled)
const bilibiliEnabled = computed(() => sourceFeatures.value.bilibili_enabled)
const kugouEnabled = computed(() => sourceFeatures.value.kugou_enabled)
const jellyfinEnabled = computed(() => sourceFeatures.value.jellyfin_enabled)
const ytdlpEnabled = computed(() => sourceFeatures.value.ytdlp_enabled)
const directUrlEnabled = computed(() => sourceFeatures.value.direct_url_enabled)
const localMusicEnabled = computed(() => sourceFeatures.value.local_music_enabled)
const uploadMediaEnabled = computed(() => sourceFeatures.value.upload_media_enabled)
const spotifyBridgeEnabled = computed(() => sourceFeatures.value.spotify_bridge_enabled)
const enabledPlatforms = computed(() => getEnabledSearchPlatforms(sourceFeatures.value))
const enabledSearchableSources = computed(() => getEnabledSearchableSources(sourceFeatures.value))
const canAggregate = computed(() => canUseAggregatedSearch(sourceFeatures.value))
const hasEnabledPlatforms = computed(() => enabledPlatforms.value.length > 0)
const hasUniversalSource = computed(() => hasAnyUniversalSource(sourceFeatures.value))

// Aggregated multi-source search state
const aggregatedResults = ref<AggregatedTrack[]>([])
const aggregatedSummaries = ref<AggregatedSourceSummary[]>([])
const aggregatedFilter = ref<'all' | AggregatedSourceId>('all')
const actionFeedback = useActionFeedback()
let searchRequestSeq = 0

const filteredAggregatedResults = computed(() => {
  if (aggregatedFilter.value === 'all') return aggregatedResults.value
  return aggregatedResults.value.filter((item) => item.source === aggregatedFilter.value)
})

const hasSearchResults = computed(() =>
  selectedPlatform.value === 'all' ? aggregatedResults.value.length > 0 : songs.value.length > 0,
)

const SOURCE_BADGE_CLASS: Record<AggregatedSourceId, string> = {
  netease: 'bg-red-500/10 text-red-500 border-red-500/25',
  qqmusic: 'bg-emerald-500/10 text-emerald-500 border-emerald-500/25',
  kugou: 'bg-sky-500/10 text-sky-500 border-sky-500/25',
  jellyfin: 'bg-violet-500/10 text-violet-500 border-violet-500/25',
  bilibili: 'bg-[#fb7299]/12 text-[#fb7299] border-[#fb7299]/30',
  ytdlp: 'bg-amber-500/10 text-amber-500 border-amber-500/25',
  local: 'bg-slate-500/10 text-slate-500 border-slate-500/25',
}

const SOURCE_DOT_CLASS: Record<AggregatedSourceId, string> = {
  netease: 'bg-red-500',
  qqmusic: 'bg-emerald-500',
  kugou: 'bg-sky-500',
  jellyfin: 'bg-violet-500',
  bilibili: 'bg-[#fb7299]',
  ytdlp: 'bg-amber-500',
  local: 'bg-slate-500',
}

function sourceLabel(src: AggregatedSourceId): string {
  switch (src) {
    case 'netease': return t('source.netease')
    case 'qqmusic': return t('source.qqmusic')
    case 'kugou': return t('source.kugou')
    case 'jellyfin': return t('source.jellyfin')
    case 'bilibili': return t('source.bilibili')
    case 'ytdlp': return t('source.ytdlp')
    case 'local': return t('source.local')
  }
}

function selectPlatform(platform: SearchPlatformId) {
  if (selectedPlatform.value === platform) return
  selectedPlatform.value = platform
  searchRequestSeq++
  loading.value = false
  loadingMore.value = false
  songs.value = []
  aggregatedResults.value = []
  aggregatedSummaries.value = []
  aggregatedFilter.value = 'all'
  hasMore.value = false
  error.value = ''
  suggestions.value = []
  showSuggestions.value = false
  if (
    keywords.value.trim() &&
    (platform === 'all' || platform === 'netease' || platform === 'qqmusic' || platform === 'bilibili')
  ) {
    void search()
  }
}
const shareSourceFlags = computed<ShareSourceFlags>(() => ({
  neteaseEnabled: neteaseEnabled.value,
  qqmusicEnabled: qqmusicEnabled.value,
  bilibiliEnabled: bilibiliEnabled.value,
  kugouEnabled: kugouEnabled.value,
  ytdlpEnabled: ytdlpEnabled.value,
  spotifyBridgeEnabled: spotifyBridgeEnabled.value,
}))
const detectedSharePlatform = computed(() => detectSharePlatform(keywords.value))
const canResolveShareText = computed(() =>
  isSharePlatformEnabled(detectedSharePlatform.value, shareSourceFlags.value),
)
const isDetectedShareDisabled = computed(() =>
  detectedSharePlatform.value !== null && !canResolveShareText.value,
)
const uploadMediaMaxMb = ref(200)
const qqMusicConfigured = ref(false)
const isUniversalPlatform = () => selectedPlatform.value === 'ytdlp' || selectedPlatform.value === 'url' || selectedPlatform.value === 'local'
const isExtendedPlatform = () => selectedPlatform.value === 'kugou' || selectedPlatform.value === 'jellyfin' || selectedPlatform.value === 'upload'

function syncSelectedPlatform() {
  const next = resolveSelectedPlatform(selectedPlatform.value, sourceFeatures.value)
  if (next && next !== selectedPlatform.value) {
    selectedPlatform.value = next
    songs.value = []
    aggregatedResults.value = []
    aggregatedSummaries.value = []
    aggregatedFilter.value = 'all'
    error.value = ''
    suggestions.value = []
    showSuggestions.value = false
  }
}

async function loadFeatureFlags() {
  try {
    const res = await apiGet<any>('/features')
    sourceFeatures.value = parseSourceFeatures(res)
    qqMusicConfigured.value = Boolean(res?.qqmusic_configured)
    const maxMb = Number(res?.upload_media_max_mb)
    if (Number.isFinite(maxMb) && maxMb > 0) uploadMediaMaxMb.value = maxMb
  } catch {
    // Keep defaults on error
  } finally {
    syncSelectedPlatform()
  }
}
function onUniversalStatus(_msg: string) {
  error.value = ''
}
function onUniversalError(msg: string) {
  showActionError(msg)
}
const { message: actionError, showMessage: showActionError } = useTransientMessage()

// 搜索历史和分页
const searchHistory = ref<string[]>([])
const currentPage = ref(1)
const pageSize = ref(20)
const hasMore = ref(false)
const loadingMore = ref(false)

const favoriteSongKeys = ref<Set<string>>(new Set())

function refreshFavoriteSongIds() {
  favoriteSongKeys.value = new Set(getFavoriteSongs().map((song) => getFavoriteSongKey(song)).filter(Boolean))
}

function isLocalFav(song: any): boolean {
  const key = getFavoriteSongKey(song)
  if (!key) return false
  return favoriteSongKeys.value.has(key) || isFavoriteSong(song)
}

function toggleLocalFav(song: any) {
  const liked = toggleFavoriteSong(song)
  refreshFavoriteSongIds()
  const title = String(song?.title || song?.name || '').trim()
  emitActionFeedback({
    action: liked ? 'bookmark' : 'unbookmark',
    title,
    message: liked
      ? bi(`已收藏「${title}」`, `Bookmarked "${title}"`)
      : bi(`已取消收藏「${title}」`, `Removed "${title}" from bookmarks`),
    toastType: liked ? 'success' : 'info',
  })
}

// 搜索历史管理
function loadSearchHistory() {
  try {
    const history = localStorage.getItem(SEARCH_HISTORY_KEY)
    if (history) {
      searchHistory.value = JSON.parse(history)
    }
  } catch (e) {
    searchHistory.value = []
  }
}

function saveSearchHistory() {
  try {
    localStorage.setItem(SEARCH_HISTORY_KEY, JSON.stringify(searchHistory.value))
  } catch (e) {
    // 忽略存储错误
  }
}

function addToSearchHistory(keyword: string) {
  if (!keyword.trim()) return
  
  // 移除重复项
  const filtered = searchHistory.value.filter(item => item !== keyword)
  // 添加到开头
  searchHistory.value = [keyword, ...filtered].slice(0, 10) // 保留最近10条
  saveSearchHistory()
}

function clearSearchHistory() {
  searchHistory.value = []
  saveSearchHistory()
}

async function search(isLoadMore = false) {
  if (!hasEnabledPlatforms.value || !keywords.value.trim()) return

  const reqId = ++searchRequestSeq
  const activePlatform = selectedPlatform.value

  if (!isLoadMore) {
    loading.value = true
    error.value = ''
    status.value = ''
    songs.value = []
    aggregatedResults.value = []
    aggregatedSummaries.value = []
    aggregatedFilter.value = 'all'
    hasMore.value = false
    currentPage.value = 1
    // 添加到搜索历史
    addToSearchHistory(keywords.value.trim())
  } else {
    loadingMore.value = true
    // 加载更多时先增加页码
    currentPage.value++
  }
  
  showSuggestions.value = false

  // App share copy / short link auto-resolution
  if (!isLoadMore && canResolveShareText.value) {
    try {
      const resolved = await apiPost<any>('/resolve/share', {
        text: keywords.value.trim(),
        enqueue: true,
        play_now: true,
      })
      if (reqId !== searchRequestSeq) return
      if (resolved?.matched && resolved?.enqueued) {
        if (resolved.kind === 'playlist' || resolved.kind === 'album') {
          const added = Number(resolved.added || 0)
          const label = resolved.title ? `「${resolved.title}」` : ''
          const kindZh = resolved.kind === 'album' ? '专辑' : '歌单'
          const kindEn = resolved.kind === 'album' ? 'album' : 'playlist'
          const msg = bi(
            `已识别分享${kindZh}${label}并加入 ${added} 首歌曲`,
            `Resolved shared ${kindEn} ${resolved.title || ''} and queued ${added} track(s)`,
          )
          status.value = msg
          emitActionFeedback({ action: 'queue', count: added || 1, title: resolved.title || '', message: msg })
        } else {
          const label = resolved.title || resolved.id || ''
          const msg = bi(
            `已识别分享链接并开始点播：${label}`,
            `Resolved share link and queued: ${label}`,
          )
          status.value = msg
          emitActionFeedback({ action: 'play', count: 1, title: label, message: msg })
        }
        loading.value = false
        return
      }
    } catch (e: any) {
      if (reqId !== searchRequestSeq) return
      error.value = String(e?.message ?? e)
      loading.value = false
      return
    }
  }
  
  try {
    if (activePlatform === 'all') {
      const sources = [...enabledSearchableSources.value]
      const demoCoverUrl = `${import.meta.env.BASE_URL}demo-cover.svg`
      const settled = await Promise.allSettled(
        sources.map((src) => apiGet<any>(buildAggregatedSearchUrl(src, keywords.value, 8))),
      )
      if (reqId !== searchRequestSeq) return

      const buckets: Partial<Record<AggregatedSourceId, AggregatedTrack[]>> = {}
      const summaries: AggregatedSourceSummary[] = []
      let okSources = 0

      settled.forEach((outcome, idx) => {
        const src = sources[idx]
        if (outcome.status === 'fulfilled') {
          okSources++
          const normalized = normalizeAggregatedSourceItems(src, outcome.value, {
            demoMode: DEMO_MODE,
            demoCoverUrl,
          })
          buckets[src] = normalized
          summaries.push({ source: src, status: 'ok', count: normalized.length })
        } else {
          const reason = outcome.reason
          summaries.push({
            source: src,
            status: 'error',
            count: 0,
            error: String(reason?.message ?? reason ?? bi('请求失败', 'Request failed')),
          })
        }
      })

      aggregatedSummaries.value = summaries
      aggregatedResults.value = interleaveAggregatedResults(buckets, sources)
      hasMore.value = false
      if (okSources === 0 && summaries.length > 0) {
        error.value = summaries
          .map((s) => `${sourceLabel(s.source)}: ${s.error || bi('请求失败', 'Request failed')}`)
          .join('；')
      }
    } else if (activePlatform === 'bilibili') {
      const res = await apiGet<{ items: any[]; has_more: boolean }>(`/bilibili/search/videos?keywords=${encodeURIComponent(keywords.value)}&limit=${pageSize.value}&page=${currentPage.value}`)
      if (reqId !== searchRequestSeq) return
      const newSongs = res?.items || []

      if (isLoadMore) {
        songs.value = [...songs.value, ...newSongs]
      } else {
        songs.value = newSongs
      }

      hasMore.value = !!res?.has_more
    } else if (activePlatform === 'qqmusic') {
      const res = await apiGet<{ songs: any[] }>(`/qqmusic/search/songs?keywords=${encodeURIComponent(keywords.value)}&limit=${pageSize.value}&page=${currentPage.value}`)
      if (reqId !== searchRequestSeq) return
      const newSongs = res?.songs || []
      
      if (isLoadMore) {
        songs.value = [...songs.value, ...newSongs]
      } else {
        songs.value = newSongs
      }
      
      // QQ音乐判断是否还有更多
      hasMore.value = newSongs.length === pageSize.value
    } else {
      const offset = (currentPage.value - 1) * pageSize.value
      const res = await apiGet<{ raw: any }>(`/search?keywords=${encodeURIComponent(keywords.value)}&limit=${pageSize.value}&offset=${offset}`)
      if (reqId !== searchRequestSeq) return
      const newSongs = res?.raw?.result?.songs || []
      
      if (isLoadMore) {
        songs.value = [...songs.value, ...newSongs]
      } else {
        songs.value = newSongs
      }
      
      // 网易云音乐判断是否还有更多
      const total = res?.raw?.result?.songCount || 0
      hasMore.value = songs.value.length < total && newSongs.length === pageSize.value
    }
  } catch (e: any) {
    if (reqId !== searchRequestSeq) return
    error.value = String(e?.message ?? e)
    // 如果加载更多失败，回退页码
    if (isLoadMore) {
      currentPage.value--
    }
  } finally {
    if (reqId === searchRequestSeq) {
      loading.value = false
      loadingMore.value = false
    }
  }
}

async function loadMore() {
  if (loadingMore.value || !hasMore.value) return
  await search(true)
}

async function getSuggestions() {
  if (!(selectedPlatform.value === 'netease' || (selectedPlatform.value === 'all' && neteaseEnabled.value))) {
    suggestions.value = []
    showSuggestions.value = false
    return
  }

  if (!keywords.value.trim()) {
    suggestions.value = []
    showSuggestions.value = false
    return
  }
  
  try {
    const res = await apiGet<any>(`/netease/search/suggest?keywords=${encodeURIComponent(keywords.value)}`)
    const suggests = res?.result?.allMatch || []
    suggestions.value = suggests.map((item: any) => item.keyword || item.name || item).slice(0, 8)
    showSuggestions.value = suggestions.value.length > 0
  } catch (e) {
    suggestions.value = []
    showSuggestions.value = false
  }
}

async function loadHotSearches() {
  try {
    const res = await apiGet<any>('/netease/search/hot')
    hotSearches.value = res?.result?.hots || []
    neteaseApiReachable.value = true
  } catch (e) {
    hotSearches.value = []
    neteaseApiReachable.value = false
  }
}

async function loadDefaultKeyword() {
  try {
    const res = await apiGet<any>('/netease/search/default')
    defaultKeyword.value = res?.data?.showKeyword || res?.data?.realkeyword || ''
    neteaseApiReachable.value = true
  } catch (e) {
    defaultKeyword.value = ''
    if (neteaseApiReachable.value === null) neteaseApiReachable.value = false
  }
}

function selectSuggestion(suggestion: string) {
  keywords.value = suggestion
  showSuggestions.value = false
  search()
}

function selectHotSearch(hotItem: any) {
  keywords.value = hotItem.first || hotItem.keyword || hotItem
  search()
}

async function enqueueAggregated(track: AggregatedTrack, playNow: boolean) {
  if (track.source === 'bilibili') {
    const pages = Number(track.raw?.page_count || 0)
    if (pages > 1) {
      pageChoice.value = {
        song: track.raw,
        playNow,
        pages,
        title: track.title,
        durationMs: track.durationMs,
        forceBilibili: true,
      }
      return
    }
  }
  const key = `agg:${track.uid}:${playNow ? 'play' : 'queue'}`
  error.value = ''
  await actionFeedback.run(
    key,
    async () => {
      const { endpoint, payload } = buildAggregatedEnqueueRequest(track, playNow)
      const res = await apiPost<any>(endpoint, payload)
      const idLabel = res?.id ? ` #${res.id}` : ''
      emitActionFeedback({
        action: playNow ? 'play' : 'queue',
        title: track.title,
        count: 1,
        message: playNow
          ? bi(`正在播放「${track.title}」${idLabel}`, `Now playing "${track.title}"${idLabel}`)
          : bi(`已加入队列「${track.title}」${idLabel}`, `Queued "${track.title}"${idLabel}`),
      })
    },
    {
      onError(e: any) {
        const msg = String(e?.message ?? e)
        showActionError(playNow ? bi(`点歌失败: ${msg}`, `Failed to play track: ${msg}`) : bi(`添加到队列失败: ${msg}`, `Failed to add to queue: ${msg}`))
      },
    },
  )
}

async function enqueue(song: any, playNow: boolean, allPages = false) {
  if (selectedPlatform.value === 'bilibili' && !allPages) {
    const pages = Number(song?.page_count || 0)
    if (pages > 1) {
      pageChoice.value = {
        song,
        playNow,
        pages,
        title: getSongTitle(song),
        durationMs: getSongDurationMs(song),
      }
      return
    }
  }
  await runEnqueue(song, playNow, allPages)
}

async function runEnqueue(song: any, playNow: boolean, allPages = false, forceBilibili = false) {
  const key = `song:${getSongKey(song)}:${playNow ? 'play' : 'queue'}`
  const title = getSongTitle(song)
  error.value = ''
  await actionFeedback.run(
    key,
    async () => {
      if (forceBilibili || selectedPlatform.value === 'bilibili') {
        const videoId = getBilibiliVideoId(song)
        if (!videoId) {
          throw new Error(bi('未找到 B 站视频 ID', 'Bilibili video ID not found'))
        }
        // Multi-page search hits report the summed duration; queue page 1 so the
        // backend resolves the per-page duration instead. "All pages" must use
        // the bare id, otherwise the batch endpoint rejects the ?p= suffix.
        const pageCount = Number(song?.page_count || 0)
        const queueVideoId = pageCount > 1 && !allPages ? `${videoId}?p=1` : videoId

        const res = await apiPost<{ ok: boolean; id: number; count?: number }>('/queue/bilibili', {
          video_id: queueVideoId,
          include_all_pages: allPages,
          title: title || videoId,
          artist: getSongArtist(song),
          album: getSongAlbum(song),
          play_now: playNow,
          cover_url: getSongArtwork(song),
          duration_ms: getSongDurationMs(song),
        })
        const count = allPages ? Number(res.count ?? 1) : 1
        emitActionFeedback({
          action: playNow ? 'play' : 'queue',
          title: title || videoId,
          count,
          message: allPages
            ? bi(`已加入 ${count} 个分集`, `Queued ${count} parts`)
            : playNow
              ? bi(`正在播放「${title || videoId}」`, `Now playing "${title || videoId}"`)
              : bi(`已加入队列「${title || videoId}」`, `Added "${title || videoId}" to queue`),
        })
      } else if (selectedPlatform.value === 'qqmusic') {
        await apiPost<{ ok: boolean; id: number; source_url: string }>('/queue/qqmusic', {
          song_mid: String(song.mid || song.songmid),
          title,
          artist: getSongArtist(song),
          play_now: playNow,
          ...qqmusicQualityPayload(),
          album_mid: String(song.album?.mid || song.albummid || ""),
          duration_ms: getSongDurationMs(song),
        })
        emitActionFeedback({
          action: playNow ? 'play' : 'queue',
          title,
          count: 1,
          message: playNow
            ? bi(`正在播放「${title}」`, `Now playing "${title}"`)
            : bi(`已加入队列「${title}」`, `Added "${title}" to queue`),
        })
      } else {
        await apiPost<{ ok: boolean; id: number; source_url: string }>('/queue/netease', {
          ...buildNeteaseQueuePayload(song, playNow),
        })
        emitActionFeedback({
          action: playNow ? 'play' : 'queue',
          title,
          count: 1,
          message: playNow
            ? bi(`正在播放「${title}」`, `Now playing "${title}"`)
            : bi(`已加入队列「${title}」`, `Added "${title}" to queue`),
        })
      }
    },
    {
      onError(e: any) {
        const msg = String(e?.message ?? e)
        showActionError(playNow ? bi(`点歌失败: ${msg}`, `Failed to play track: ${msg}`) : bi(`添加到队列失败: ${msg}`, `Failed to add to queue: ${msg}`))
      },
    },
  )
}

const showImportPanel = ref(false)
const collectionUrl = ref('')
const collectionPreview = ref<any>(null)
const collectionBusy = ref(false)
const collectionStatus = ref('')

function seasonOf(song: any) {
  const id = Number(song?.season_id || 0)
  if (!id) return null
  return { id, title: String(song?.season_title || ''), count: Number(song?.season_ep_count || 0) }
}

function collectionBadgeLabel(song: any): string {
  const season = seasonOf(song)
  if (season) return season.count > 0 ? bi(`合集 ${season.count} 集`, `Series · ${season.count}`) : bi('合集', 'Series')
  const pages = Number(song?.page_count || 0)
  return pages > 1 ? `${pages}P` : ''
}

function collectionBadgeTitle(song: any): string {
  const season = seasonOf(song)
  if (season) return season.title ? bi(`加入合集「${season.title}」`, `Queue series "${season.title}"`) : bi('加入该视频所在合集', 'Queue entire series')
  return bi('加入全部分P', 'Queue all parts')
}

const collectionBookmarkState = ref(false)

function toSearchBiliBookmarkPayload(preview: any) {
  if (!preview) return null
  const kind: 'fav' | 'season' | 'pages' =
    preview.kind === 'season' ? 'season' : preview.kind === 'pages' ? 'pages' : 'fav'
  const id = kind === 'pages' ? String(preview.items?.[0]?.video_id || '') : preview.id
  if (!id) return null
  return {
    id,
    source: 'bilibili' as const,
    kind,
    mid: preview.mid ?? undefined,
    url: preview.url || collectionUrl.value.trim() || undefined,
    name: String(preview.title || ''),
    coverImgUrl: preview.cover || preview.items?.[0]?.artwork_url || undefined,
    trackCount: Number(preview.total || preview.items?.length || 0) || undefined,
    creator: preview.creator ? { nickname: preview.creator } : undefined,
  }
}

function refreshCollectionBookmarkState() {
  const payload = toSearchBiliBookmarkPayload(collectionPreview.value)
  collectionBookmarkState.value = payload ? isFavoritePlaylist(payload) : false
}

function toggleBookmarkResolvedCollection() {
  const payload = toSearchBiliBookmarkPayload(collectionPreview.value)
  if (!payload) return
  const added = toggleFavoritePlaylist(payload)
  collectionBookmarkState.value = added
  const msg = added
    ? bi(`已将「${payload.name}」加入本地收藏`, `Bookmarked "${payload.name}" locally`)
    : bi(`已从本地收藏移除「${payload.name}」`, `Removed "${payload.name}" from bookmarks`)
  collectionStatus.value = msg
  emitActionFeedback({
    action: added ? 'bookmark' : 'unbookmark',
    title: payload.name,
    message: msg,
    toastType: added ? 'success' : 'info',
  })
}

async function resolveBilibiliCollection() {
  collectionStatus.value = ''
  collectionPreview.value = null
  collectionBookmarkState.value = false
  const url = collectionUrl.value.trim()
  if (!url) return
  collectionBusy.value = true
  try {
    const res = await apiGet<any>(
      `/bilibili/collections/resolve?url=${encodeURIComponent(url)}&limit=12`,
      bilibiliUserHeaders(),
    )
    collectionPreview.value = res
    refreshCollectionBookmarkState()
    collectionStatus.value = bi(
      `已识别${res.kind === 'fav' ? '收藏夹' : res.kind === 'pages' ? '多P视频' : '合集'}「${res.title}」，共 ${res.total} 个视频`,
      `Resolved ${res.kind === 'fav' ? 'folder' : res.kind === 'pages' ? 'multi-P video' : 'collection'} "${res.title}" (${res.total} videos)`,
    )
  } catch (e: any) {
    collectionStatus.value = String(e?.message ?? e)
  } finally {
    collectionBusy.value = false
  }
}

async function enqueueBilibiliCollection() {
  const url = collectionUrl.value.trim()
  if (!url) return
  collectionBusy.value = true
  try {
    const preview = collectionPreview.value
    if (preview?.kind === 'pages' && preview?.items?.length) {
      const videoId = String(preview.items[0].video_id || '')
      const res = await apiPost<any>('/queue/bilibili', {
        video_id: videoId,
        include_all_pages: true,
        title: preview.title || videoId,
        artist: '',
        album: '',
        play_now: false,
        cover_url: '',
      })
      const count = Number(res.count ?? 1)
      const msg = bi(`已加入 ${count} 个分P`, `Queued ${count} parts`)
      collectionStatus.value = bi(`已入队 #${res.id} 起共 ${count} 条`, `Queued ${count} items starting at #${res.id}`)
      emitActionFeedback({ action: 'queue', count, title: preview.title || videoId, message: msg })
      return
    }
    const res = await apiPost<any>('/queue/bilibili/collection', { url, limit: 100 }, bilibiliUserHeaders())
    const suffix = res.truncated ? bi('，已按上限截断', ', truncated to limit') : ''
    const count = Number(res.count ?? 1)
    const msg = bi(`已加入 ${count} 个视频（${res.title}${suffix}）`, `Queued ${count} videos (${res.title}${suffix})`)
    collectionStatus.value = bi(`已入队 #${res.id} 起共 ${count} 条`, `Queued ${count} items starting at #${res.id}`)
    emitActionFeedback({ action: 'queue', count, title: res.title || '', message: msg })
  } catch (e: any) {
    collectionStatus.value = String(e?.message ?? e)
  } finally {
    collectionBusy.value = false
  }
}

const pageChoice = ref<any>(null)
const pagePicker = ref<any>(null)
const pagePickerLoading = ref(false)

async function chooseCurrentPage() {
  const choice = pageChoice.value
  pageChoice.value = null
  if (!choice) return
  await runEnqueue(choice.song, choice.playNow, false, Boolean(choice.forceBilibili))
}

async function chooseAllPages() {
  const choice = pageChoice.value
  pageChoice.value = null
  if (!choice) return
  await runEnqueue(choice.song, choice.playNow, true, Boolean(choice.forceBilibili))
}

function chooseSpecificPage() {
  const choice = pageChoice.value
  pageChoice.value = null
  if (!choice) return
  openPagePicker(choice.song, choice.playNow)
}

async function openPagePicker(song: any, playNow = false) {
  const videoId = getBilibiliVideoId(song)
  if (!videoId) return
  pagePicker.value = {
    videoId,
    playNow,
    title: getSongTitle(song),
    artist: getSongArtist(song),
    album: getSongAlbum(song),
    cover: getSongArtwork(song),
    pages: [],
  }
  pagePickerLoading.value = true
  try {
    const res = await apiGet<any>(
      `/bilibili/video/pages?video_id=${encodeURIComponent(videoId)}`
    )
    if (pagePicker.value) pagePicker.value.pages = res?.pages || []
  } catch (e: any) {
    pagePicker.value = null
    showActionError(bi(`读取分P失败: ${String(e?.message ?? e)}`, `Failed to load parts: ${String(e?.message ?? e)}`))
  } finally {
    pagePickerLoading.value = false
  }
}

async function queuePickedPage(page: any) {
  if (!pagePicker.value) return
  const picker = pagePicker.value
  const key = `page:${picker.videoId}:${page.page}`
  await actionFeedback.run(
    key,
    async () => {
      const title = page.part_name || page.title || picker.title
      await apiPost<any>('/queue/bilibili', {
        video_id: `${picker.videoId}?p=${page.page}`,
        include_all_pages: false,
        title,
        artist: picker.artist,
        album: picker.album,
        play_now: !!picker.playNow,
        cover_url: picker.cover,
        duration_ms: page.duration_ms,
      })
      emitActionFeedback({
        action: picker.playNow ? 'play' : 'queue',
        title,
        count: 1,
        message: picker.playNow
          ? bi(`正在播放 P${page.page}：${title}`, `Now playing P${page.page}: ${title}`)
          : bi(`已加入队列 P${page.page}：${title}`, `Queued P${page.page}: ${title}`),
      })
    },
    {
      onError(e: any) {
        showActionError(bi(`加入 P${page.page} 失败: ${String(e?.message ?? e)}`, `Failed to queue P${page.page}: ${String(e?.message ?? e)}`))
      },
    },
  )
}

async function queueAllPickedPages() {
  if (!pagePicker.value) return
  const picker = pagePicker.value
  const key = `page:${picker.videoId}:all`
  await actionFeedback.run(
    key,
    async () => {
      const res = await apiPost<any>('/queue/bilibili', {
        video_id: picker.videoId,
        include_all_pages: true,
        title: picker.title,
        artist: picker.artist,
        album: picker.album,
        play_now: false,
        cover_url: picker.cover,
      })
      const count = Number(res.count ?? picker.pages.length)
      emitActionFeedback({
        action: 'queue',
        count,
        title: picker.title,
        message: bi(`已加入 ${count} 个分P`, `Queued ${count} parts`),
      })
      pagePicker.value = null
    },
    {
      onError(e: any) {
        showActionError(bi(`批量加入失败: ${String(e?.message ?? e)}`, `Failed to queue all parts: ${String(e?.message ?? e)}`))
      },
    },
  )
}

async function enqueueWholeBilibiliVideo(song: any) {
  const videoId = getBilibiliVideoId(song)
  if (!videoId) return
  const pageCount = Number(song?.page_count || 0)
  if (pageCount > 1) {
    await openPagePicker(song)
    return
  }
  await actionFeedback.run(
    `bili-col:${videoId}`,
    async () => {
      const res = await apiPost<any>('/queue/bilibili/collection', {
        url: `https://www.bilibili.com/video/${videoId}`,
        limit: 100,
      })
      const count = Number(res.count ?? 1)
      emitActionFeedback({
        action: 'queue',
        count,
        title: res.title || '',
        message: bi(`已加入合集「${res.title}」共 ${count} 个视频`, `Queued collection "${res.title}" (${count} videos)`),
      })
    },
    {
      onError(e: any) {
        showActionError(bi(`加入整部失败: ${String(e?.message ?? e)}`, `Failed to queue collection: ${String(e?.message ?? e)}`))
      },
    },
  )
}

function formatDuration(duration: number): string {
  const minutes = Math.floor(duration / 60000)
  const seconds = Math.floor((duration % 60000) / 1000)
  return `${minutes}:${seconds.toString().padStart(2, '0')}`
}

function parseDurationToMs(value: any): number | undefined {
  if (typeof value === 'number' && Number.isFinite(value) && value > 0) {
    return value > 1000 ? value : value * 1000
  }

  const raw = String(value ?? '').trim()
  if (!raw) return undefined
  if (/^\d+$/.test(raw)) {
    const seconds = Number(raw)
    return Number.isFinite(seconds) && seconds > 0 ? seconds * 1000 : undefined
  }

  const parts = raw.split(':').map((part) => Number(part))
  if (!parts.length || parts.some((part) => !Number.isFinite(part) || part < 0)) {
    return undefined
  }

  let seconds = 0
  for (const part of parts) {
    seconds = seconds * 60 + part
  }
  return seconds > 0 ? seconds * 1000 : undefined
}

function getBilibiliVideoId(song: any): string {
  const raw = String(song?.video_id || song?.bvid || song?.track_id || song?.arcurl || '').trim()
  const match = raw.match(/(BV[0-9A-Za-z]+|av\d+)/i)
  if (!match) return ''
  const value = match[1]
  return value.toLowerCase().startsWith('bv') ? `BV${value.slice(2)}` : value.toLowerCase()
}

function getSongKey(song: any): string {
  return String(
    song?.track_id ||
    song?.id ||
    song?.songmid ||
    song?.mid ||
    song?.bvid ||
    song?.video_id ||
    song?.name ||
    song?.title ||
    ''
  )
}

function getSongTitle(song: any): string {
  return String(song?.name || song?.title || '').trim()
}

function getSongArtist(song: any): string {
  if (selectedPlatform.value === 'qqmusic') {
    return ((song?.singer || song?.artists) || []).map((a: any) => a?.name).filter(Boolean).join(', ')
  }
  if (selectedPlatform.value === 'bilibili') {
    return String(song?.artist || song?.author || song?.owner?.name || '').trim()
  }
  return ((song?.ar || song?.artists) || []).map((a: any) => a?.name).filter(Boolean).join(', ')
}

function getSongAlbum(song: any): string {
  if (selectedPlatform.value === 'qqmusic') {
    return String(song?.album?.name || song?.albumname || '').trim()
  }
  if (selectedPlatform.value === 'bilibili') {
    return String(song?.album || song?.typename || '').trim()
  }
  return String(song?.al?.name || song?.album?.name || '').trim()
}

function getSongArtwork(song: any): string {
  if (DEMO_MODE) return `${import.meta.env.BASE_URL}demo-cover.svg`
  if (selectedPlatform.value === 'qqmusic') {
    const albumMid = String(song?.album?.pmid || song?.album?.mid || song?.albummid || '').trim()
    return albumMid ? `https://y.gtimg.cn/music/photo_new/T002R300x300M000${albumMid}.jpg` : ''
  }
  if (selectedPlatform.value === 'bilibili') {
    const raw = String(song?.artwork_url || song?.pic || song?.thumbnail || '').trim()
    if (!raw) return ''
    if (raw.startsWith('//')) return `https:${raw}`
    return raw
  }
  const raw = String(song?.al?.picUrl || song?.album?.picUrl || song?.artists?.[0]?.img1v1Url || '').trim()
  return raw ? `${raw}?param=100y100` : ''
}

function getSongDescription(song: any): string {
  if (selectedPlatform.value !== 'bilibili') return ''
  return String(song?.description || song?.desc || '').trim()
}

function getSongWebpageUrl(song: any): string {
  if (DEMO_MODE) return ''
  if (selectedPlatform.value !== 'bilibili') return ''

  const raw = String(song?.webpage_url || song?.arcurl || song?.url || '').trim()
  if (raw.startsWith('//')) return `https:${raw}`
  if (raw.startsWith('http://') || raw.startsWith('https://')) return raw

  const videoId = getBilibiliVideoId(song)
  return videoId ? `https://www.bilibili.com/video/${videoId}` : ''
}

function parseMetricCount(value: any): number | null {
  if (typeof value === 'number' && Number.isFinite(value) && value >= 0) {
    return value
  }

  const raw = String(value ?? '').replace(/,/g, '').trim()
  if (!raw) return null

  const parsed = Number(raw)
  if (!Number.isFinite(parsed) || parsed < 0) return null
  return parsed
}

function getBilibiliMetric(song: any, key: 'likes' | 'favorites' | 'coins'): number | null {
  const aliases: Record<'likes' | 'favorites' | 'coins', string[]> = {
    likes: ['likes', 'like'],
    favorites: ['favorites', 'favorite'],
    coins: ['coins', 'coin'],
  }

  for (const field of aliases[key]) {
    const value = parseMetricCount(song?.[field])
    if (value !== null) return value
  }

  return null
}

function formatCompactCount(value: number | null): string {
  if (value === null) return '--'
  if (bi('zh', 'en') === 'en') {
    if (value < 1000) return String(value)
    if (value < 1_000_000) {
      const formatted = (value / 1000).toFixed(value >= 100_000 ? 0 : 1)
      return `${formatted.replace(/\.0$/, '')}K`
    }
    if (value < 1_000_000_000) {
      const formatted = (value / 1_000_000).toFixed(value >= 100_000_000 ? 0 : 1)
      return `${formatted.replace(/\.0$/, '')}M`
    }
    const formatted = (value / 1_000_000_000).toFixed(value >= 10_000_000_000 ? 0 : 1)
    return `${formatted.replace(/\.0$/, '')}B`
  }
  if (value < 10000) return String(value)
  if (value < 100000000) {
    const formatted = (value / 10000).toFixed(value >= 100000 ? 0 : 1)
    return `${formatted.replace(/\.0$/, '')}万`
  }
  const formatted = (value / 100000000).toFixed(value >= 1000000000 ? 0 : 1)
  return `${formatted.replace(/\.0$/, '')}亿`
}

function getSongDurationMs(song: any): number | undefined {
  if (selectedPlatform.value === 'qqmusic') {
    if (typeof song?.interval === 'number' && Number.isFinite(song.interval) && song.interval > 0) {
      return song.interval * 1000
    }
    return parseDurationToMs(song?.duration)
  }
  if (selectedPlatform.value === 'bilibili') {
    return parseDurationToMs(song?.duration_ms ?? song?.duration)
  }
  return parseDurationToMs(song?.dt ?? song?.duration)
}

function formatSongDuration(song: any): string {
  const durationMs = getSongDurationMs(song)
  return durationMs ? formatDuration(durationMs) : '--:--'
}

function getSearchPlaceholder(): string {
  if (selectedPlatform.value === 'all') {
    return t('search.placeholderAll')
  }
  if (selectedPlatform.value === 'bilibili') {
    return t('search.placeholderBili')
  }
  if (selectedPlatform.value === 'qqmusic') {
    return t('search.placeholderQQ')
  }
  return defaultKeyword.value ? t('search.placeholderNeteaseDefault', { keyword: defaultKeyword.value }) : t('search.placeholderNetease')
}

function handleKeyPress(event: KeyboardEvent) {
  if (event.key === 'Enter') {
    search()
  }
}

function handleInput() {
  getSuggestions()
}

function handleFocus() {
  isSearchFocused.value = true
  if (keywords.value.trim()) {
    getSuggestions()
  }
}

function handleBlur() {
  // 延迟隐藏建议，允许点击建议项
  setTimeout(() => {
    isSearchFocused.value = false
    showSuggestions.value = false
  }, 200)
}

// 页面加载时初始化
onMounted(async () => {
  refreshFavoriteSongIds()
  loadSearchHistory()
  await loadFeatureFlags()
  if (neteaseEnabled.value) {
    void loadHotSearches()
    void loadDefaultKeyword()
  }
  if (DEMO_MODE && hasEnabledPlatforms.value && !isUniversalPlatform() && !isExtendedPlatform()) {
    keywords.value = 'TSBot'
    void search()
  }
})
</script>

<template>
  <div class="h-full flex flex-col bg-gray-50">
    <!-- Header -->
    <div class="bg-white/80 backdrop-blur-md border-b border-gray-200 px-6 py-4 sticky top-0 z-30 shadow-sm transition-all duration-300">
      <h1 class="text-2xl font-bold text-gray-900 mb-4 flex items-center gap-2">
        <Search :size="28" class="text-blue-600" />
        {{ t('search.title') }}
      </h1>
      
      <!-- Platform selector -->
      <div v-if="hasEnabledPlatforms" class="mb-4 flex flex-wrap items-center justify-between gap-2">
        <div class="flex flex-wrap items-center gap-2">
          <span class="text-sm font-medium text-gray-700">{{ t('search.platformLabel') }}</span>
          <div class="flex flex-wrap bg-gray-100 rounded-lg p-1 gap-0.5">
            <button
              v-if="canAggregate"
              @click="selectPlatform('all')"
              :class="[
                'inline-flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium rounded-md transition-all duration-200',
                selectedPlatform === 'all'
                  ? 'bg-white text-blue-600 shadow-sm'
                  : 'text-gray-600 hover:text-gray-900'
              ]"
            >
              <Layers :size="14" />
              {{ t('source.all') }}
            </button>
            <button
              v-if="neteaseEnabled"
              @click="selectPlatform('netease')"
              :class="[
                'px-3 py-1.5 text-sm font-medium rounded-md transition-all duration-200',
                selectedPlatform === 'netease' 
                  ? 'bg-white text-blue-600 shadow-sm' 
                  : 'text-gray-600 hover:text-gray-900'
              ]"
            >
              {{ t('source.netease') }}
            </button>
            <button
              v-if="qqmusicEnabled"
              @click="selectPlatform('qqmusic')"
              :class="[
                'px-3 py-1.5 text-sm font-medium rounded-md transition-all duration-200',
                selectedPlatform === 'qqmusic' 
                  ? 'bg-white text-blue-600 shadow-sm' 
                  : 'text-gray-600 hover:text-gray-900'
              ]"
            >
              {{ t('source.qqmusic') }}
            </button>
            <button
              v-if="kugouEnabled"
              @click="selectPlatform('kugou')"
              :class="[
                'px-3 py-1.5 text-sm font-medium rounded-md transition-all duration-200',
                selectedPlatform === 'kugou'
                  ? 'bg-white text-blue-600 shadow-sm'
                  : 'text-gray-600 hover:text-gray-900'
              ]"
            >
              {{ t('source.kugou') }}
            </button>
            <button
              v-if="jellyfinEnabled"
              @click="selectPlatform('jellyfin')"
              :class="[
                'px-3 py-1.5 text-sm font-medium rounded-md transition-all duration-200',
                selectedPlatform === 'jellyfin'
                  ? 'bg-white text-blue-600 shadow-sm'
                  : 'text-gray-600 hover:text-gray-900'
              ]"
            >
              {{ t('source.jellyfin') }}
            </button>
            <button
              v-if="bilibiliEnabled"
              @click="selectPlatform('bilibili')"
              :class="[
                'px-3 py-1.5 text-sm font-medium rounded-md transition-all duration-200',
                selectedPlatform === 'bilibili' 
                  ? 'bg-white text-blue-600 shadow-sm' 
                  : 'text-gray-600 hover:text-gray-900'
              ]"
            >
              {{ t('source.bilibili') }}
            </button>
            <button
              v-if="ytdlpEnabled"
              @click="selectPlatform('ytdlp')"
              :class="[
                'px-3 py-1.5 text-sm font-medium rounded-md transition-all duration-200',
                selectedPlatform === 'ytdlp' 
                  ? 'bg-white text-blue-600 shadow-sm' 
                  : 'text-gray-600 hover:text-gray-900'
              ]"
            >
              {{ t('source.ytdlp') }}
            </button>
            <button
              v-if="directUrlEnabled"
              @click="selectPlatform('url')"
              :class="[
                'px-3 py-1.5 text-sm font-medium rounded-md transition-all duration-200',
                selectedPlatform === 'url' 
                  ? 'bg-white text-blue-600 shadow-sm' 
                  : 'text-gray-600 hover:text-gray-900'
              ]"
            >
              {{ t('source.url') }}
            </button>
            <button
              v-if="localMusicEnabled"
              @click="selectPlatform('local')"
              :class="[
                'px-3 py-1.5 text-sm font-medium rounded-md transition-all duration-200',
                selectedPlatform === 'local' 
                  ? 'bg-white text-blue-600 shadow-sm' 
                  : 'text-gray-600 hover:text-gray-900'
              ]"
            >
              {{ t('source.local') }}
            </button>
            <button
              v-if="uploadMediaEnabled"
              @click="selectPlatform('upload')"
              :class="[
                'px-3 py-1.5 text-sm font-medium rounded-md transition-all duration-200',
                selectedPlatform === 'upload'
                  ? 'bg-white text-blue-600 shadow-sm'
                  : 'text-gray-600 hover:text-gray-900'
              ]"
            >
              {{ t('source.upload') }}
            </button>
          </div>
        </div>
        
        <!-- Bilibili collection import entry -->
        <div v-if="selectedPlatform === 'bilibili'" class="flex items-center gap-2">
          <button
            @click="showImportPanel = !showImportPanel"
            :class="[
              'flex items-center gap-1.5 px-3 py-1.5 text-sm font-medium rounded-lg transition-colors',
              showImportPanel
                ? 'bg-pink-50 text-[#fb7299]'
                : 'text-gray-600 hover:text-[#fb7299] hover:bg-pink-50'
            ]"
          >
            <Library :size="16" />
            {{ t('search.importCollection') }}
          </button>
        </div>

        <!-- QQ Music Config Status -->
        <div v-if="selectedPlatform === 'qqmusic'" class="flex items-center gap-2">
          <div v-if="qqMusicConfigured" class="flex items-center gap-2 text-sm text-green-600">
            <User :size="16" />
            <span>{{ t('search.configured') }}</span>
          </div>
          <RouterLink
            v-else
            :to="cookieConfigLink.to"
            class="flex items-center gap-1 px-3 py-1.5 text-sm font-medium text-blue-600 hover:text-blue-700 hover:bg-blue-50 rounded-lg transition-colors"
          >
            <Settings :size="16" />
            {{ cookieConfigLink.label || t('search.configureQQ') }}
          </RouterLink>
        </div>
      </div>
      
      <!-- Search bar -->
      <div v-if="hasEnabledPlatforms && !isUniversalPlatform() && !isExtendedPlatform()" class="relative max-w-2xl">
        <div class="relative group">
          <Search :size="20" class="absolute left-3 top-1/2 transform -translate-y-1/2 text-gray-400 group-focus-within:text-blue-500 transition-colors" />
          <input
            v-model="keywords"
            :aria-label="t('search.ariaInput')"
            type="text"
            :placeholder="getSearchPlaceholder()"
            class="w-full pl-10 pr-24 py-3 bg-gray-100/50 border border-gray-200 rounded-xl text-gray-900 focus:bg-white focus:ring-2 focus:ring-blue-100 focus:border-blue-500 outline-none transition-all duration-200 placeholder-gray-400 text-sm font-medium"
            @keypress="handleKeyPress"
            @input="handleInput"
            @focus="handleFocus"
            @blur="handleBlur"
          />
          <button
            @click="() => search()"
            :disabled="loading || !keywords.trim()"
            class="absolute right-2 top-1/2 transform -translate-y-1/2 bg-blue-600 hover:bg-blue-700 text-white px-4 py-1.5 rounded-lg text-sm font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed shadow-sm"
          >
            <Loader2 v-if="loading" :size="16" class="animate-spin" />
            <span v-else>{{ canResolveShareText ? bi('识别点歌', 'Resolve') : t('search.button') }}</span>
          </button>
        </div>
        <p v-if="canResolveShareText" class="mt-1.5 text-xs text-blue-600">
          {{ bi('已检测到 App 分享文案或短链，回车 / 点击按钮将自动解析歌曲或歌单并点播', 'Detected share copy or short link — press Enter or click Resolve to queue automatically') }}
        </p>
        <p v-else-if="isDetectedShareDisabled" class="mt-1.5 text-xs text-amber-600">
          {{ detectedSharePlatform === 'spotify'
            ? bi('已检测到 Spotify 链接，但 Spotify 链接桥接已在设置中停用', 'Detected a Spotify link, but Spotify Link Bridge is disabled in Settings')
            : bi('已检测到分享链接，但对应音源已在设置中停用', 'Detected a share link, but its music source is disabled in Settings')
          }}
        </p>
        
        <!-- Search suggestions and history -->
        <transition name="search-pop">
          <div 
            v-if="isSearchFocused && ((showSuggestions && suggestions.length > 0) || (!keywords.trim() && searchHistory.length > 0))"
            class="absolute top-full left-0 right-0 mt-2 bg-white/95 backdrop-blur-xl border border-gray-100/50 rounded-xl shadow-xl z-50 max-h-[320px] overflow-y-auto py-2 ring-1 ring-black/5"
          >
            <!-- Search suggestions -->
            <div v-if="showSuggestions && suggestions.length > 0">
              <div class="px-4 py-2 text-xs font-medium text-gray-500 uppercase tracking-wide">{{ bi('搜索建议', 'Suggestions') }}</div>
              <div
                v-for="suggestion in suggestions"
                :key="suggestion"
                @click="selectSuggestion(suggestion)"
                class="px-4 py-2.5 hover:bg-blue-50/50 cursor-pointer flex items-center gap-3 group transition-colors"
              >
                <Search :size="16" class="text-gray-400 group-hover:text-blue-500" />
                <span class="text-gray-700 group-hover:text-gray-900">{{ suggestion }}</span>
              </div>
            </div>
            
            <!-- Search history -->
            <div v-if="!keywords.trim() && searchHistory.length > 0">
              <div class="px-4 py-2 text-xs font-medium text-gray-500 uppercase tracking-wide flex items-center justify-between">
                <span>{{ bi('搜索历史', 'Recent Searches') }}</span>
                <button 
                  @click="clearSearchHistory"
                  class="text-gray-400 hover:text-red-500 transition-colors"
                  :title="bi('清除历史', 'Clear history')"
                >
                  <span class="text-xs">{{ bi('清除', 'Clear') }}</span>
                </button>
              </div>
              <div
                v-for="historyItem in searchHistory"
                :key="historyItem"
                @click="selectSuggestion(historyItem)"
                class="px-4 py-2.5 hover:bg-gray-50/50 cursor-pointer flex items-center gap-3 group transition-colors"
              >
                <Clock :size="16" class="text-gray-400 group-hover:text-gray-600" />
                <span class="text-gray-600 group-hover:text-gray-900">{{ historyItem }}</span>
              </div>
            </div>
          </div>
        </transition>
      </div>
    </div>

    <!-- All sources disabled empty state -->
    <div v-if="!hasEnabledPlatforms" class="flex-1 overflow-y-auto px-4 md:px-6 py-12 pb-24 flex items-center justify-center">
      <EmptyState
        :icon="Settings"
        :title="bi('当前未启用任何音源', 'No Music Sources Enabled')"
        :description="bi('所有音乐平台与通用音源均已在设置中停用，请前往「设置」至少启用一个音源。', 'All music platforms and universal sources are currently disabled. Enable at least one source in Settings.')"
      >
        <RouterLink
          to="/settings"
          class="btn-primary inline-flex items-center gap-2"
        >
          <Settings :size="16" />
          {{ bi('前往设置', 'Open Settings') }}
        </RouterLink>
      </EmptyState>
    </div>

    <!-- Universal Source Content (yt-dlp / Direct URL / Local Library) -->
    <div v-else-if="hasUniversalSource && (selectedPlatform === 'ytdlp' || selectedPlatform === 'url' || selectedPlatform === 'local')" class="flex-1 overflow-y-auto pb-24 scrollbar-thin">
      <UniversalSourcePanel
        :mode="selectedPlatform"
        :ytdlp-enabled="ytdlpEnabled"
        :direct-url-enabled="directUrlEnabled"
        :local-music-enabled="localMusicEnabled"
        @update:mode="selectedPlatform = $event"
        @status="onUniversalStatus"
        @error="onUniversalError"
      />
    </div>

    <!-- Extended Source Content (Kugou / Jellyfin / Drag-and-Drop Upload) -->
    <div v-else-if="selectedPlatform === 'kugou' || selectedPlatform === 'jellyfin' || selectedPlatform === 'upload'" class="flex-1 overflow-y-auto pb-24 scrollbar-thin">
      <ExtendedSourcesPanel
        :mode="selectedPlatform"
        :upload-max-mb="uploadMediaMaxMb"
        @status="onUniversalStatus"
        @error="onUniversalError"
      />
    </div>

    <!-- Content -->
    <div v-else class="flex-1 overflow-y-auto px-4 md:px-6 py-4 md:py-6 pb-24 scrollbar-thin">
      <!-- Bilibili favourite folder / UGC season import (collapsed by default) -->
      <div
        v-if="showImportPanel && selectedPlatform === 'bilibili'"
        class="mb-4 rounded-xl border border-gray-200 bg-white p-4"
      >
        <div class="flex items-center gap-2 mb-2">
          <h3 class="text-sm font-bold text-gray-900">{{ bi('导入收藏夹 / 合集', 'Import Collection / Folder') }}</h3>
          <span class="text-[11px] text-gray-400">{{ bi('list/ml · favlist · collectiondetail · 合集内任意视频', 'list/ml · favlist · collectiondetail · any video in a collection') }}</span>
          <button
            @click="showImportPanel = false"
            class="ml-auto text-xs text-gray-400 hover:text-gray-600"
          >
            {{ bi('收起', 'Collapse') }}
          </button>
        </div>

        <div class="flex flex-col md:flex-row gap-2">
          <input
            v-model="collectionUrl"
            type="text"
            :aria-label="bi('B站收藏夹或合集链接', 'Bilibili folder or collection URL')"
            :placeholder="bi('粘贴收藏夹 / 合集 / 合集内视频链接', 'Paste a folder, collection, or video URL')"
            class="flex-1 px-3 py-2 bg-gray-50 border border-gray-200 rounded-lg text-sm text-gray-900 outline-none focus:bg-white focus:border-[#fb7299] transition-all"
            @keypress.enter="resolveBilibiliCollection"
          />
          <div class="flex gap-2">
            <button
              @click="resolveBilibiliCollection"
              :disabled="collectionBusy || !collectionUrl.trim()"
              class="px-3 py-2 bg-white border border-gray-200 text-gray-700 rounded-lg text-sm font-medium hover:border-gray-300 disabled:opacity-50 disabled:cursor-not-allowed transition-all flex items-center gap-1.5"
            >
              <Loader2 v-if="collectionBusy" :size="14" class="animate-spin" />
              <span v-else>{{ bi('识别', 'Resolve') }}</span>
            </button>
            <button
              @click="enqueueBilibiliCollection"
              :disabled="collectionBusy || !collectionUrl.trim()"
              class="px-3 py-2 bg-[#fb7299] hover:bg-[#e45f87] text-white rounded-lg text-sm font-bold disabled:opacity-50 disabled:cursor-not-allowed transition-all flex items-center gap-1.5"
            >
              <ListPlus :size="14" />
              {{ bi('全部加入', 'Queue All') }}
            </button>
          </div>
        </div>

        <div v-if="collectionStatus || collectionPreview" class="mt-2 flex flex-wrap items-center justify-between gap-2">
          <p v-if="collectionStatus" class="text-xs text-gray-600">{{ collectionStatus }}</p>
          <div v-if="collectionPreview" class="flex items-center gap-2 ml-auto">
            <RouterLink
              v-if="toSearchBiliBookmarkPayload(collectionPreview)"
              :to="buildFavoritePlaylistRoute(toSearchBiliBookmarkPayload(collectionPreview)!)"
              class="px-2.5 py-1 bg-white border border-gray-200 text-gray-700 rounded-lg text-xs font-medium hover:border-gray-300 transition-colors"
            >
              {{ bi('查看全部', 'View All') }}
            </RouterLink>
            <button
              type="button"
              @click="toggleBookmarkResolvedCollection"
              class="px-2.5 py-1 rounded-lg text-xs font-medium border transition-colors inline-flex items-center gap-1"
              :class="collectionBookmarkState ? 'bg-pink-50 text-pink-600 border-pink-200' : 'bg-white text-gray-700 border-gray-200 hover:border-pink-300 hover:text-pink-600'"
            >
              <Heart :size="13" :fill="collectionBookmarkState ? 'currentColor' : 'none'" />
              {{ collectionBookmarkState ? bi('已本地收藏', 'Bookmarked') : bi('本地收藏', 'Bookmark') }}
            </button>
          </div>
        </div>

        <div
          v-if="collectionPreview?.items?.length"
          class="mt-2 max-h-44 overflow-y-auto divide-y divide-gray-50 rounded-lg border border-gray-100"
        >
          <div
            v-for="item in collectionPreview.items"
            :key="item.video_id"
            class="flex items-center gap-2 px-3 py-1.5 text-xs text-gray-600"
          >
            <span class="truncate flex-1">{{ item.title }}</span>
            <span v-if="item.duration_ms" class="shrink-0 text-gray-400 tabular-nums">
              {{ formatDuration(item.duration_ms) }}
            </span>
          </div>
        </div>
      </div>

      <!-- Status messages -->
      <div
        v-if="selectedPlatform === 'netease' && (error || neteaseApiReachable === false)"
        class="mb-6 rounded-xl border border-amber-200 bg-amber-50/80 p-4 text-amber-900 space-y-3"
      >
        <div class="flex items-start gap-2.5">
          <AlertTriangle :size="18" class="mt-0.5 shrink-0 text-amber-600" />
          <div class="min-w-0 flex-1 space-y-1">
            <div class="text-sm font-semibold">
              {{ bi('网易云音乐 API 尚未连接或未启动', 'NetEase Cloud Music API Is Not Connected') }}
            </div>
            <p class="text-xs leading-5 opacity-90">
              {{
                bi(
                  '网易云音乐需要搭配外部 ncm-api 容器使用（一键启动：docker compose -f docker-compose.prebuilt.yml --profile netease up -d，后端会自动对接 http://ncm-api:3000/）。QQ 音乐、酷狗直连、B 站与 YouTube 无需此容器，可立即使用。',
                  'NetEase Cloud Music requires a self-hosted ncm-api container (launch with: docker compose -f docker-compose.prebuilt.yml --profile netease up -d, auto-wired to http://ncm-api:3000/). QQ Music, Kugou Direct, Bilibili, and YouTube work right away without it.',
                )
              }}
            </p>
            <p v-if="error" class="text-xs font-mono text-red-700 bg-white/70 rounded px-2 py-1 border border-amber-200/80 break-all">
              {{ error }}
            </p>
          </div>
        </div>
        <div class="flex flex-wrap items-center gap-2 pl-7">
          <a
            :href="neteaseDocsUrl"
            target="_blank"
            rel="noopener noreferrer"
            class="btn-primary !px-3 !py-1.5 text-xs"
          >
            {{ bi('网易云 API 一键启动指南', 'NetEase API Launch Guide') }}
            <ExternalLink :size="13" />
          </a>
          <RouterLink
            to="/settings?group=music_netease"
            class="btn-secondary !px-3 !py-1.5 text-xs"
          >
            <Settings :size="13" />
            {{ bi('前往配置 API 地址', 'Configure API URL') }}
          </RouterLink>
          <button
            v-if="fallbackBuiltInPlatform"
            type="button"
            class="btn-secondary !px-3 !py-1.5 text-xs"
            @click="switchToBuiltInFallback"
          >
            {{ bi('改用开箱即用的内置音源搜索', 'Switch to Built-in Source') }}
          </button>
        </div>
      </div>

      <div v-else-if="error" class="mb-6 bg-red-50 border border-red-200 rounded-xl p-4 flex items-center gap-3 text-red-700">
        <div class="font-medium">{{ bi('搜索失败', 'Search failed') }}</div>
        <div class="text-sm opacity-90 border-l border-red-200 pl-3">{{ error }}</div>
      </div>
      
      <div v-if="status" class="mb-6 bg-green-50 border border-green-200 rounded-xl p-4 flex items-center gap-3 text-green-700 status-success shadow-sm">
        <div class="font-medium">{{ status }}</div>
      </div>
      
      <!-- Loading state -->
      <div v-if="loading" class="h-64 flex items-center justify-center">
         <LoadingSpinner :size="40" :text="bi('正在搜索...', 'Searching...')" />
      </div>
      
      <!-- Empty state -->
      <EmptyState
        v-else-if="!hasSearchResults && !error && keywords && !loading"
        :icon="Music"
        :title="bi('未找到相关内容', 'No results found')"
        :description="bi('尝试使用不同的关键词重新搜索', 'Try searching with different keywords')"
        :action-text="bi('清除搜索条件', 'Clear search')"
        @action="keywords = ''"
      />
      
      <!-- Initial state -->
      <div v-else-if="!hasSearchResults && !keywords" class="space-y-8 max-w-4xl mx-auto mt-4">
        <div class="text-center py-8">
           <div class="w-16 h-16 bg-blue-50 rounded-2xl flex items-center justify-center mx-auto mb-4 text-blue-500">
             <Layers v-if="selectedPlatform === 'all'" :size="32" />
             <Search v-else :size="32" />
           </div>
           <h2 class="text-lg font-bold text-gray-900">
             {{ selectedPlatform === 'all' ? bi('全平台聚合搜索', 'Multi-Source Aggregated Search') : bi('开始搜索内容', 'Start Searching') }}
           </h2>
           <p class="text-gray-500 text-sm mt-1">
             {{ selectedPlatform === 'all'
               ? bi('一次搜索，同时检索所有已启用的音乐与媒体音源', 'Search all enabled music and media sources simultaneously')
               : bi('点歌、找视频、直接播放', 'Request songs, find videos, and play right away')
             }}
           </p>
           <div v-if="selectedPlatform === 'all' && enabledSearchableSources.length" class="mt-4 flex flex-wrap items-center justify-center gap-2">
             <span
               v-for="src in enabledSearchableSources"
               :key="src"
               :class="['inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium', SOURCE_BADGE_CLASS[src]]"
             >
               <span :class="['h-1.5 w-1.5 rounded-full', SOURCE_DOT_CLASS[src]]" />
               {{ sourceLabel(src) }}
             </span>
           </div>
        </div>
        
        <!-- Hot searches -->
        <div v-if="(selectedPlatform === 'netease' || (selectedPlatform === 'all' && neteaseEnabled)) && hotSearches.length > 0">
          <h3 class="text-sm font-bold text-gray-900 uppercase tracking-wider mb-4 flex items-center gap-2">
            <span class="w-1 h-4 bg-red-500 rounded-full"></span>
            {{ bi('热门搜索', 'Trending Searches') }}
          </h3>
          <div class="flex flex-wrap gap-2">
            <button
              v-for="(hotItem, index) in hotSearches.slice(0, 20)"
              :key="index"
              @click="selectHotSearch(hotItem)"
              class="group px-4 py-2 bg-white border border-gray-100 hover:border-blue-200 hover:bg-blue-50/50 text-gray-700 rounded-full transition-all duration-200 text-sm flex items-center gap-2"
            >
              <span class="font-bold text-xs" :class="index < 3 ? 'text-red-500' : 'text-gray-400'">{{ index + 1 }}</span>
              <span class="group-hover:text-blue-600">{{ hotItem.first || hotItem.keyword || hotItem }}</span>
            </button>
          </div>
        </div>

        <!-- NetEase Discovery (Official Charts / Daily Picks / Personal FM) -->
        <NeteaseDiscoveryPanel
          v-if="selectedPlatform === 'netease' && neteaseApiReachable !== false"
          @status="onUniversalStatus"
          @error="onUniversalError"
        />
      </div>

      <!-- Aggregated multi-source results -->
      <div v-else-if="selectedPlatform === 'all'" class="max-w-6xl mx-auto space-y-4 fade-in">
        <div class="flex flex-wrap items-center justify-between gap-2 px-1">
          <div class="flex items-center gap-2">
            <h3 class="text-lg font-bold text-gray-900">{{ bi('聚合搜索结果', 'Aggregated Results') }}</h3>
            <span class="text-xs text-gray-500 bg-gray-100 px-2 py-0.5 rounded-md font-mono tabular-nums">
              {{ filteredAggregatedResults.length }}
            </span>
          </div>
          <span class="text-xs text-gray-400">
            {{ bi(`已并行检索 ${aggregatedSummaries.length} 个已启用音源`, `Searched ${aggregatedSummaries.length} enabled sources in parallel`) }}
          </span>
        </div>

        <!-- Per-source filter chips & partial status -->
        <div v-if="aggregatedSummaries.length" class="flex flex-wrap items-center gap-2 px-1">
          <button
            type="button"
            @click="aggregatedFilter = 'all'"
            :class="[
              'inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition-all',
              aggregatedFilter === 'all'
                ? 'border-blue-600 bg-blue-600 text-white shadow-sm'
                : 'border-gray-200 bg-white text-gray-600 hover:border-gray-300 hover:text-gray-900',
            ]"
          >
            <span>{{ bi('全部', 'All') }}</span>
            <span class="font-mono tabular-nums opacity-80">{{ aggregatedResults.length }}</span>
          </button>

          <button
            v-for="summary in aggregatedSummaries"
            :key="summary.source"
            type="button"
            :disabled="summary.status === 'error'"
            :title="summary.status === 'error' ? `${sourceLabel(summary.source)}: ${summary.error}` : sourceLabel(summary.source)"
            @click="summary.status === 'ok' && (aggregatedFilter = aggregatedFilter === summary.source ? 'all' : summary.source)"
            :class="[
              'inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition-all',
              summary.status === 'error'
                ? 'cursor-not-allowed border-amber-200 bg-amber-50/70 text-amber-700 opacity-85'
                : aggregatedFilter === summary.source
                  ? 'border-blue-600 bg-blue-600 text-white shadow-sm'
                  : 'border-gray-200 bg-white text-gray-700 hover:border-gray-300',
            ]"
          >
            <AlertTriangle v-if="summary.status === 'error'" :size="12" class="shrink-0 text-amber-500" />
            <span
              v-else
              :class="[
                'h-1.5 w-1.5 rounded-full',
                aggregatedFilter === summary.source ? 'bg-white' : SOURCE_DOT_CLASS[summary.source],
              ]"
            />
            <span>{{ sourceLabel(summary.source) }}</span>
            <span v-if="summary.status === 'ok'" class="font-mono tabular-nums opacity-75">{{ summary.count }}</span>
            <span v-else class="text-[10px] opacity-80">{{ bi('失败', 'Err') }}</span>
          </button>
        </div>

        <EmptyState
          v-if="!filteredAggregatedResults.length"
          :icon="Music"
          :title="bi('该音源下暂无匹配结果', 'No matches in this source')"
          :description="bi('切换上方音源筛选标签查看其他平台的结果', 'Select another source filter chip above to view results from other platforms')"
          :action-text="bi('查看全部音源', 'Show all sources')"
          @action="aggregatedFilter = 'all'"
        />

        <div v-else class="bg-white rounded-2xl border border-gray-200 shadow-sm overflow-hidden">
          <div class="hidden sm:flex items-center gap-3 px-3 md:px-4 py-2.5 bg-gray-50/50 text-gray-400 text-xs uppercase font-semibold border-b border-gray-100">
            <div class="w-7 shrink-0 text-center">#</div>
            <div class="min-w-0 flex-1">{{ bi('标题与来源', 'Title & Source') }}</div>
            <div class="hidden lg:block w-36 xl:w-44 shrink-0">{{ bi('歌手 / 作者', 'Artist') }}</div>
            <div class="hidden xl:block w-36 2xl:w-44 shrink-0">{{ bi('专辑 / 分区', 'Album') }}</div>
            <div class="w-12 shrink-0 text-right">{{ bi('时长', 'Time') }}</div>
            <div class="w-[6.75rem] shrink-0 text-right">{{ bi('操作', 'Actions') }}</div>
          </div>

          <div class="divide-y divide-gray-50">
            <div
              v-for="(track, index) in filteredAggregatedResults"
              :key="track.uid"
              class="group flex items-center gap-3 px-3 md:px-4 py-2.5 hover:bg-blue-50/30 transition-colors duration-200"
            >
              <div class="hidden sm:block w-7 shrink-0 text-xs text-gray-400 text-center font-medium tabular-nums group-hover:text-blue-600">
                {{ index + 1 }}
              </div>

              <div class="flex items-center gap-3 min-w-0 flex-1">
                <div class="w-10 h-10 rounded-lg overflow-hidden shrink-0 relative group/cover shadow-sm bg-gray-100">
                  <img
                    v-if="track.artworkUrl"
                    referrerpolicy="no-referrer"
                    :src="artworkUrl(track.artworkUrl)"
                    :alt="track.title"
                    class="w-full h-full object-cover"
                  />
                  <div v-else class="w-full h-full bg-blue-50 text-blue-600 flex items-center justify-center">
                    <Music :size="16" />
                  </div>
                  <button
                    type="button"
                    class="absolute inset-0 bg-black/25 opacity-0 group-hover/cover:opacity-100 flex items-center justify-center transition-all cursor-pointer backdrop-blur-[1px]"
                    :title="bi('立即播放', 'Play Now')"
                    @click="enqueueAggregated(track, true)"
                  >
                    <Loader2 v-if="actionFeedback.isPending(`agg:${track.uid}:play`)" :size="16" class="text-white animate-spin" />
                    <Check v-else-if="actionFeedback.isDone(`agg:${track.uid}:play`)" :size="16" class="text-emerald-300" :stroke-width="2.5" />
                    <Play v-else :size="16" class="text-white drop-shadow-md" fill="currentColor" />
                  </button>
                </div>

                <div class="min-w-0 flex-1">
                  <div
                    class="font-semibold text-gray-900 line-clamp-2 sm:line-clamp-1 text-sm leading-snug group-hover:text-blue-600 transition-colors"
                    :title="track.title"
                  >
                    {{ track.title }}
                  </div>
                  <div class="mt-1 flex items-center gap-1.5 min-w-0">
                    <span
                      :class="[
                        'inline-flex shrink-0 items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-semibold leading-none',
                        SOURCE_BADGE_CLASS[track.source],
                      ]"
                    >
                      <span :class="['h-1.5 w-1.5 rounded-full', SOURCE_DOT_CLASS[track.source]]" />
                      {{ sourceLabel(track.source) }}
                    </span>
                    <span
                      v-if="track.badgeExtra"
                      class="inline-flex shrink-0 items-center rounded bg-gray-100 px-1.5 py-0.5 text-[10px] font-mono font-medium text-gray-600 leading-none"
                    >
                      {{ track.badgeExtra }}
                    </span>
                    <span v-if="track.artist" class="text-xs text-gray-500 lg:hidden truncate">
                      {{ track.artist }}
                    </span>
                  </div>
                </div>
              </div>

              <div class="hidden lg:block w-36 xl:w-44 shrink-0 text-sm text-gray-600 truncate" :title="track.artist">
                {{ track.artist || '-' }}
              </div>

              <div class="hidden xl:block w-36 2xl:w-44 shrink-0 text-sm text-gray-500 truncate" :title="track.album">
                {{ track.album || '-' }}
              </div>

              <div class="hidden sm:block w-12 shrink-0 text-right text-xs text-gray-400 font-mono tabular-nums whitespace-nowrap">
                {{ track.durationMs ? formatDuration(track.durationMs) : (track.badgeExtra === 'LIVE' ? 'LIVE' : '--:--') }}
              </div>

              <div class="w-auto sm:w-[6.75rem] shrink-0 flex items-center justify-end gap-0.5">
                <QueueActionButton
                  kind="play"
                  filled
                  :size="15"
                  :state="actionFeedback.stateOf(`agg:${track.uid}:play`)"
                  :title="bi('立即播放', 'Play Now')"
                  :done-title="bi('已开始播放', 'Playing now')"
                  @click="enqueueAggregated(track, true)"
                />

                <QueueActionButton
                  kind="queue"
                  :size="16"
                  :state="actionFeedback.stateOf(`agg:${track.uid}:queue`)"
                  :title="bi('添加到队列', 'Add to queue')"
                  :done-title="bi('已加入队列', 'Added to queue')"
                  @click="enqueueAggregated(track, false)"
                />

                <a
                  v-if="track.webpageUrl"
                  :href="track.webpageUrl"
                  target="_blank"
                  rel="noreferrer noopener"
                  @click.stop
                  class="hidden sm:inline-flex p-1.5 text-gray-400 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-colors"
                  :title="bi('打开原页', 'Open original page')"
                >
                  <ExternalLink :size="15" />
                </a>

                <button
                  type="button"
                  @click.stop="toggleLocalFav(track.favoritePayload)"
                  :class="[
                    'p-1.5 rounded-lg transition-colors',
                    isLocalFav(track.favoritePayload)
                      ? 'text-pink-600 bg-pink-50 hover:bg-pink-100'
                      : 'text-gray-400 hover:text-pink-600 hover:bg-pink-50'
                  ]"
                  :title="isLocalFav(track.favoritePayload) ? bi('取消本地收藏', 'Remove bookmark') : bi('本地收藏', 'Bookmark locally')"
                >
                  <Heart :size="15" :fill="isLocalFav(track.favoritePayload) ? 'currentColor' : 'none'" />
                </button>
              </div>
            </div>
          </div>
        </div>

        <div v-if="filteredAggregatedResults.length > 0" class="mt-4 text-center text-sm text-gray-500">
          {{ bi(`已显示 ${filteredAggregatedResults.length} 条聚合结果`, `Showing ${filteredAggregatedResults.length} aggregated results`) }}
        </div>
      </div>
      
      <!-- Search results -->
      <div v-else class="max-w-6xl mx-auto space-y-4 fade-in">
        <div class="flex items-center justify-between px-1">
          <h3 class="text-lg font-bold text-gray-900">{{ bi('搜索结果', 'Search Results') }}</h3>
          <span class="text-sm text-gray-500 bg-gray-100 px-2 py-1 rounded-md font-mono">
            {{ songs.length }} results
          </span>
        </div>
        
        <div
          v-if="selectedPlatform === 'bilibili'"
          class="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 px-1"
        >
          <div
            v-for="(song, index) in songs"
            :key="getSongKey(song)"
            class="group bg-white rounded-2xl border border-gray-100 shadow-sm hover:shadow-xl hover:shadow-pink-500/10 hover:-translate-y-1.5 transition-all duration-300 overflow-hidden flex flex-col relative"
          >
            <!-- Thumbnail Area -->
            <div class="relative aspect-video overflow-hidden bg-gray-100">
              <img 
                v-if="getSongArtwork(song)"
                referrerpolicy="no-referrer"
                :src="artworkUrl(getSongArtwork(song))"
                :alt="getSongTitle(song)"
                class="w-full h-full object-cover transition-transform duration-700 group-hover:scale-110"
              />
              <div v-else class="w-full h-full flex items-center justify-center bg-gray-200">
                <Music :size="32" class="text-gray-400" />
              </div>
              
              <!-- Duration Badge -->
              <div class="absolute bottom-2 right-2 px-2 py-1 bg-black/60 backdrop-blur-md text-white text-[10px] font-mono rounded-md z-10">
                {{ formatSongDuration(song) }}
              </div>

              <!-- Collection / multi-page badge -->
              <button
                v-if="selectedPlatform === 'bilibili' && collectionBadgeLabel(song)"
                @click.stop="enqueueWholeBilibiliVideo(song)"
                class="absolute top-2 right-2 z-10 flex items-center gap-1 px-2 py-1 rounded-md bg-black/65 backdrop-blur-md text-white text-[10px] font-medium hover:bg-[#fb7299] transition-colors"
                :title="collectionBadgeTitle(song)"
              >
                <Library :size="11" />
                {{ collectionBadgeLabel(song) }}
              </button>

              <!-- Play Overlay -->
              <div 
                class="absolute inset-0 bg-black/30 opacity-0 group-hover:opacity-100 transition-all duration-300 flex items-center justify-center cursor-pointer backdrop-blur-[2px]"
                @click="enqueue(song, true)"
              >
                <div class="w-14 h-14 bg-white/95 rounded-full flex items-center justify-center shadow-2xl transform scale-75 group-hover:scale-100 transition-transform duration-500 ease-out">
                  <Play :size="24" class="text-[#fb7299] ml-1" fill="currentColor" />
                </div>
              </div>

              <!-- Platform Icon (Top Left) -->
              <div class="absolute top-2 left-2 bg-white/95 backdrop-blur-sm p-1.5 rounded-lg shadow-sm border border-pink-100/50">
                <Tv :size="14" class="text-[#fb7299]" />
              </div>
            </div>

            <!-- Content Area -->
            <div class="p-4 flex-1 flex flex-col">
              <h4 
                class="font-bold text-gray-900 line-clamp-2 text-sm leading-snug mb-3 group-hover:text-[#fb7299] transition-colors h-10"
                :title="getSongTitle(song)"
              >
                {{ getSongTitle(song) }}
              </h4>
              
              <div class="flex items-center gap-2 mb-4">
                <div class="w-6 h-6 rounded-full bg-pink-50 flex items-center justify-center text-[10px] font-bold text-[#fb7299] shrink-0 border border-pink-100">
                  <User :size="12" />
                </div>
                <span class="text-xs text-gray-600 font-medium truncate" :title="getSongArtist(song)">
                  {{ getSongArtist(song) }}
                </span>
              </div>

              <!-- Metrics -->
              <div class="flex items-center gap-4 text-[11px] text-gray-400 mb-5 border-t border-gray-50 pt-3">
                <div class="flex items-center gap-1.5 hover:text-[#fb7299] transition-colors" :title="bi('点赞', 'Likes')">
                  <ThumbsUp :size="12" />
                  <span>{{ formatCompactCount(getBilibiliMetric(song, 'likes')) }}</span>
                </div>
                <div class="flex items-center gap-1.5 hover:text-yellow-500 transition-colors" :title="bi('收藏', 'Favorites')">
                  <Star :size="12" />
                  <span>{{ formatCompactCount(getBilibiliMetric(song, 'favorites')) }}</span>
                </div>
                <div class="flex items-center gap-1.5 hover:text-blue-400 transition-colors" :title="bi('投币', 'Coins')">
                  <Coins :size="12" />
                  <span>{{ formatCompactCount(getBilibiliMetric(song, 'coins')) }}</span>
                </div>
              </div>

              <!-- Actions -->
              <div class="mt-auto flex items-center gap-2">
                <QueueActionButton
                  kind="play"
                  filled
                  unstyled
                  :size="14"
                  :state="actionFeedback.stateOf(`song:${getSongKey(song)}:play`)"
                  :title="bi('立即播放', 'Play Now')"
                  :done-title="bi('已开始播放', 'Playing now')"
                  class="flex-1 bg-gray-900 hover:bg-[#fb7299] text-white py-2.5 rounded-xl text-xs font-bold transition-all duration-300 flex items-center justify-center gap-2 shadow-sm active:scale-95"
                  @click="enqueue(song, true)"
                >
                  {{ bi('立即播放', 'Play Now') }}
                  <template #done-label>{{ bi('正在播放', 'Playing') }}</template>
                </QueueActionButton>
                
                <div class="flex gap-2">
                  <QueueActionButton
                    kind="queue"
                    unstyled
                    :size="18"
                    :state="actionFeedback.stateOf(`song:${getSongKey(song)}:queue`)"
                    :title="bi('添加到队列', 'Add to queue')"
                    :done-title="bi('已加入队列', 'Added to queue')"
                    class="p-2.5 text-gray-500 hover:text-blue-600 hover:bg-blue-50 rounded-xl border border-gray-100 transition-all duration-200 active:scale-90 inline-flex items-center justify-center"
                    @click="enqueue(song, false)"
                  />
                  
                  <a
                    v-if="getSongWebpageUrl(song)"
                    :href="getSongWebpageUrl(song)"
                    target="_blank"
                    rel="noreferrer noopener"
                    @click.stop
                    class="p-2.5 text-gray-500 hover:text-[#fb7299] hover:bg-pink-50 rounded-xl border border-gray-100 transition-all duration-200 active:scale-90"
                    :title="bi('查看原视频', 'Open original video')"
                  >
                    <ExternalLink :size="18" />
                  </a>

                  <button
                    @click.stop="toggleLocalFav(song)"
                    :class="[
                      'p-2.5 rounded-xl border border-gray-100 transition-all duration-200 active:scale-90',
                      isLocalFav(song)
                        ? 'bg-pink-50 text-pink-600 border-pink-100'
                        : 'text-gray-500 hover:text-pink-600 hover:bg-pink-50'
                    ]"
                    :title="isLocalFav(song) ? bi('取消本地收藏', 'Remove bookmark') : bi('本地收藏', 'Bookmark locally')"
                  >
                    <Heart :size="18" :fill="isLocalFav(song) ? 'currentColor' : 'none'" />
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>

        <div v-else class="bg-white rounded-2xl border border-gray-200 shadow-sm overflow-hidden">
          <div class="hidden sm:flex items-center gap-3 px-3 md:px-4 py-2.5 bg-gray-50/50 text-gray-400 text-xs uppercase font-semibold border-b border-gray-100">
            <div class="w-7 shrink-0 text-center">#</div>
            <div class="min-w-0 flex-1">{{ bi('标题', 'Title') }}</div>
            <div class="hidden lg:block w-36 xl:w-44 shrink-0">{{ bi('歌手', 'Artist') }}</div>
            <div class="hidden xl:block w-36 2xl:w-44 shrink-0">{{ bi('专辑', 'Album') }}</div>
            <div class="w-12 shrink-0 text-right">{{ bi('时长', 'Time') }}</div>
            <div class="w-[6.75rem] shrink-0 text-right">{{ bi('操作', 'Actions') }}</div>
          </div>

          <div class="divide-y divide-gray-50">
            <div
              v-for="(song, index) in songs"
              :key="getSongKey(song)"
              class="group flex items-center gap-3 px-3 md:px-4 py-2.5 hover:bg-blue-50/30 transition-colors duration-200"
            >
              <div class="hidden sm:block w-7 shrink-0 text-xs text-gray-400 text-center font-medium tabular-nums group-hover:text-blue-600">
                {{ index + 1 }}
              </div>

              <div class="flex items-center gap-3 min-w-0 flex-1">
                <div class="w-10 h-10 rounded-lg overflow-hidden shrink-0 relative group/cover shadow-sm bg-gray-100">
                  <img
                    v-if="getSongArtwork(song)"
                    referrerpolicy="no-referrer"
                    :src="artworkUrl(getSongArtwork(song))"
                    :alt="getSongTitle(song)"
                    class="w-full h-full object-cover"
                  />
                  <div v-else class="w-full h-full bg-blue-50 text-blue-600 flex items-center justify-center">
                    <Music :size="16" />
                  </div>
                  <div
                    class="absolute inset-0 bg-black/20 opacity-0 group-hover/cover:opacity-100 flex items-center justify-center transition-all cursor-pointer backdrop-blur-[1px]"
                    @click="enqueue(song, true)"
                  >
                    <Play :size="16" class="text-white drop-shadow-md" fill="currentColor" />
                  </div>
                </div>

                <div class="min-w-0 flex-1">
                  <div class="flex items-center gap-1.5 min-w-0">
                    <div
                      class="font-semibold text-gray-900 line-clamp-2 sm:line-clamp-1 text-sm leading-snug group-hover:text-blue-600 transition-colors"
                      :title="getSongTitle(song)"
                    >
                      {{ getSongTitle(song) }}
                    </div>
                    <span
                      v-if="selectedPlatform === 'netease' && Number(song?.fee) === 1"
                      class="shrink-0 rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-amber-700 border border-amber-500/30 leading-none"
                    >
                      VIP
                    </span>
                  </div>
                  <div class="text-xs text-gray-500 lg:hidden truncate mt-0.5">
                    {{ getSongArtist(song) }}
                  </div>
                </div>
              </div>

              <div class="hidden lg:block w-36 xl:w-44 shrink-0 text-sm text-gray-600 truncate" :title="getSongArtist(song)">
                {{ getSongArtist(song) }}
              </div>

              <div class="hidden xl:block w-36 2xl:w-44 shrink-0 text-sm text-gray-500 truncate" :title="getSongAlbum(song)">
                {{ getSongAlbum(song) }}
              </div>

              <div class="hidden sm:block w-12 shrink-0 text-right text-xs text-gray-400 font-mono tabular-nums whitespace-nowrap">
                {{ formatSongDuration(song) }}
              </div>

              <div class="w-auto sm:w-[6.75rem] shrink-0 flex items-center justify-end gap-0.5">
                <QueueActionButton
                  kind="play"
                  filled
                  :size="15"
                  :state="actionFeedback.stateOf(`song:${getSongKey(song)}:play`)"
                  :title="bi('立即播放', 'Play Now')"
                  :done-title="bi('已开始播放', 'Playing now')"
                  @click="enqueue(song, true)"
                />

                <QueueActionButton
                  kind="queue"
                  :size="16"
                  :state="actionFeedback.stateOf(`song:${getSongKey(song)}:queue`)"
                  :title="bi('添加到队列', 'Add to queue')"
                  :done-title="bi('已加入队列', 'Added to queue')"
                  @click="enqueue(song, false)"
                />

                <a
                  v-if="getSongWebpageUrl(song)"
                  :href="getSongWebpageUrl(song)"
                  target="_blank"
                  rel="noreferrer noopener"
                  @click.stop
                  class="hidden sm:inline-flex p-1.5 text-gray-400 hover:text-blue-600 hover:bg-blue-50 rounded-lg transition-colors"
                  :title="bi('打开原页', 'Open original page')"
                >
                  <ExternalLink :size="15" />
                </a>

                <button
                  type="button"
                  @click.stop="toggleLocalFav(song)"
                  :class="[
                    'p-1.5 rounded-lg transition-colors',
                    isLocalFav(song)
                      ? 'text-pink-600 bg-pink-50 hover:bg-pink-100'
                      : 'text-gray-400 hover:text-pink-600 hover:bg-pink-50'
                  ]"
                  :title="isLocalFav(song) ? bi('取消本地收藏', 'Remove bookmark') : bi('本地收藏', 'Bookmark locally')"
                >
                  <Heart :size="15" :fill="isLocalFav(song) ? 'currentColor' : 'none'" />
                </button>
              </div>
            </div>
          </div>
        </div>
        
        <!-- Load more button -->
        <div v-if="songs.length > 0 && hasMore" class="mt-6 flex justify-center">
          <button
            @click="loadMore"
            :disabled="loadingMore"
            class="px-6 py-3 bg-white border border-gray-200 rounded-xl text-gray-700 hover:bg-gray-50 hover:border-gray-300 transition-all duration-200 shadow-sm disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2"
          >
            <Loader2 v-if="loadingMore" :size="16" class="animate-spin" />
            <span>{{ loadingMore ? t('common.loading') : bi('加载更多', 'Load more') }}</span>
          </button>
        </div>
        
        <!-- Results info -->
        <div v-if="songs.length > 0" class="mt-4 text-center text-sm text-gray-500">
          {{ bi(`已显示 ${songs.length} 条结果`, `Showing ${songs.length} results`) }}
          <span v-if="!hasMore">{{ bi('（已全部加载）', ' (all loaded)') }}</span>
        </div>
      </div>
    </div>

  </div>
  <FloatingErrorToast :message="actionError" />

  <!-- Multi-page choice -->
  <div v-if="pageChoice" class="fixed inset-0 z-[70] flex items-center justify-center p-4">
    <div class="absolute inset-0 bg-black/40" @click="pageChoice = null"></div>
    <div class="relative w-full max-w-sm bg-white rounded-2xl shadow-2xl p-5">
      <p class="text-sm font-bold text-gray-900">
        {{ bi(`这个视频有 ${pageChoice.pages} 个分P`, `This video has ${pageChoice.pages} parts`) }}
      </p>
      <p class="mt-1 text-xs text-gray-500 line-clamp-2">{{ pageChoice.title }}</p>

      <div class="mt-4 space-y-2">
        <button
          @click="chooseCurrentPage"
          class="w-full flex items-center justify-between gap-3 px-3 py-2.5 rounded-xl border border-gray-200 hover:border-[#fb7299] hover:bg-pink-50/60 text-left transition-colors"
        >
          <span class="text-sm font-medium text-gray-800">
            {{ pageChoice.playNow ? bi('只播放当前 P1', 'Play P1 only') : bi('只加入当前 P1', 'Queue P1 only') }}
          </span>
          <span class="text-[11px] text-gray-400">{{ bi('仅这一集', 'Single part') }}</span>
        </button>
        <button
          @click="chooseAllPages"
          class="w-full flex items-center justify-between gap-3 px-3 py-2.5 rounded-xl border border-gray-200 hover:border-[#fb7299] hover:bg-pink-50/60 text-left transition-colors"
        >
          <span class="text-sm font-medium text-gray-800">
            {{ bi(`全部 ${pageChoice.pages} 个分P`, `All ${pageChoice.pages} parts`) }}
          </span>
          <span class="text-[11px] text-gray-400">
            {{ pageChoice.playNow ? bi('从第一P开始播放', 'Start playing from P1') : bi('从第一P排队', 'Queue starting from P1') }}
          </span>
        </button>
        <button
          @click="chooseSpecificPage"
          class="w-full flex items-center justify-between gap-3 px-3 py-2.5 rounded-xl border border-gray-200 hover:border-[#fb7299] hover:bg-pink-50/60 text-left transition-colors"
        >
          <span class="text-sm font-medium text-gray-800">{{ bi('选择其他分P…', 'Choose another part…') }}</span>
          <span class="text-[11px] text-gray-400">{{ bi('打开分P列表', 'Open part list') }}</span>
        </button>
      </div>

      <button
        @click="pageChoice = null"
        class="mt-3 w-full py-2 text-xs text-gray-400 hover:text-gray-600 transition-colors"
      >
        {{ t('common.cancel') }}
      </button>
    </div>
  </div>

  <!-- Multi-page picker -->
  <div
    v-if="pagePicker"
    class="fixed inset-0 z-[60] flex items-end md:items-center justify-center"
  >
    <div class="absolute inset-0 bg-black/40" @click="pagePicker = null"></div>
    <div
      class="relative w-full md:max-w-lg max-h-[70vh] bg-white rounded-t-2xl md:rounded-2xl shadow-2xl flex flex-col"
    >
      <div class="flex items-center gap-3 px-4 py-3 border-b border-gray-100">
        <div class="min-w-0">
          <p class="text-sm font-bold text-gray-900 truncate">{{ pagePicker.title }}</p>
          <p class="text-xs text-gray-500">{{ bi(`${pagePicker.pages.length} 个分P`, `${pagePicker.pages.length} parts`) }}</p>
        </div>
        <QueueActionButton
          kind="queue-all"
          unstyled
          :size="13"
          :state="actionFeedback.stateOf(`page:${pagePicker.videoId}:all`)"
          :title="bi('全部加入', 'Queue All')"
          class="ml-auto inline-flex items-center gap-1 px-3 py-1.5 bg-[#fb7299] text-white text-xs font-bold rounded-lg hover:bg-[#e45f87] transition-colors"
          @click="queueAllPickedPages"
        >
          {{ bi('全部加入', 'Queue All') }}
        </QueueActionButton>
        <button
          @click="pagePicker = null"
          class="p-1.5 text-gray-400 hover:text-gray-600 transition-colors"
          :aria-label="t('common.close')"
        >
          <X :size="18" />
        </button>
      </div>
      <div class="flex-1 overflow-y-auto divide-y divide-gray-50">
        <div v-if="pagePickerLoading" class="p-8 flex justify-center">
          <Loader2 :size="20" class="animate-spin text-gray-400" />
        </div>
        <button
          v-for="page in pagePicker.pages"
          :key="page.track_id"
          :disabled="actionFeedback.isPending(`page:${pagePicker.videoId}:${page.page}`)"
          @click="queuePickedPage(page)"
          class="w-full flex items-center gap-3 px-4 py-2.5 text-left hover:bg-pink-50/60 transition-colors disabled:opacity-60"
        >
          <span class="w-8 shrink-0 text-[11px] font-mono text-gray-400">P{{ page.page }}</span>
          <span class="flex-1 text-xs text-gray-700 truncate">
            {{ page.part_name || page.title }}
          </span>
          <span class="text-[11px] text-gray-400 tabular-nums">
            {{ formatDuration(page.duration_ms || 0) }}
          </span>
          <Loader2
            v-if="actionFeedback.stateOf(`page:${pagePicker.videoId}:${page.page}`) === 'pending'"
            :size="14"
            class="animate-spin text-[#fb7299]"
          />
          <Check
            v-else-if="actionFeedback.stateOf(`page:${pagePicker.videoId}:${page.page}`) === 'done'"
            :size="14"
            class="text-emerald-600"
            :stroke-width="2.5"
          />
          <Plus v-else :size="14" class="text-gray-300" />
        </button>
      </div>
    </div>
  </div>
</template>

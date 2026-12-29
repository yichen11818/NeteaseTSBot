<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { apiGet, apiPost } from '../api'
import { buildNeteaseQueuePayload, enqueueNeteaseTracks, summarizeBulkEnqueueFailures } from '../utils/queue'
import { qqmusicQualityPayload } from '../utils/qqmusicQuality'
import { artworkUrl, playlistCoverUrl } from '../utils/artwork'
import {
  Heart,
  Play,
  ListMusic,
  FolderHeart,
  Music,
  RefreshCw,
  AlertCircle,
  Search,
  ExternalLink,
  Tv,
  Disc3,
  Link2,
  Lock,
  UserCircle2,
} from 'lucide-vue-next'
import {
  buildFavoritePlaylistRoute,
  buildTrackFavoritePayload,
  getFavoritePlaylistKey,
  getFavoritePlaylists,
  getFavoriteSongKey,
  getFavoriteSongs,
  toggleFavoritePlaylist,
  toggleFavoriteSong,
  type FavoritePlaylist,
} from '../utils/favorites'
import FloatingErrorToast from '../components/FloatingErrorToast.vue'
import FloatingToast from '../components/FloatingToast.vue'
import PersonalAccountModal from '../components/PersonalAccountModal.vue'
import QueueActionButton from '../components/QueueActionButton.vue'
import { emitActionFeedback, useActionFeedback } from '../composables/useActionFeedback'
import {
  bilibiliUserHeaders,
  clearUserQqCookie,
  getUserBilibiliCookie,
  getUserNeteaseCookie,
  getUserQqCookie,
  getUserQqSession,
  neteaseUserHeaders,
  qqUserHeaders,
  setUserQqCookie,
  setUserQqSession,
  shouldRefreshUserQqSession,
  type PersonalAccountPlatform,
} from '../utils/userAccounts'
import {
  clearPlatformCache,
  compactQqLikesData,
  currentPlatformCacheKey,
  readPlatformCache,
  writePlatformCache,
} from '../utils/likesCache'
import { DEMO_MODE } from '../demoMode'
import { useTransientMessage } from '../composables/useTransientMessage'
import { useNeteaseLikes } from '../composables/useNeteaseLikes'
import LikesSortSelector from '../components/LikesSortSelector.vue'
import { isNearLikesBottom, useLikesDisplay, type LikesSortMode } from '../composables/useLikesDisplay'
import { useI18n } from '../i18n'
import { serverStorageKey } from '../servers'

type PlatformTab = 'netease' | 'qqmusic' | 'bilibili'
type NeteaseSubTab = 'songs' | 'playlists'
type NeteasePlaylistFilter = 'all' | 'created' | 'collected'
type QqSubTab = 'songs' | 'playlists'
type BiliFilter = 'all' | 'created' | 'collected_fav' | 'collected_season'
type SortMode = LikesSortMode

const { bi } = useI18n()
const router = useRouter()

const SORT_STORAGE_KEY = serverStorageKey('tsbot:likes:sort')
const PLATFORM_STORAGE_KEY = serverStorageKey('tsbot:likes:platform')
const BILI_UID_STORAGE_KEY = serverStorageKey('tsbot:likes:bili_uid')

const enabledSources = ref({
  netease: true,
  qqmusic: true,
  bilibili: true,
})

const activePlatform = ref<PlatformTab>(loadSavedPlatform())
const sortMode = ref<SortMode>(loadSortMode())
const searchQuery = ref('')
const debouncedSearchQuery = ref('')
let searchDebounceTimer: number | null = null
watch(searchQuery, (val) => {
  if (searchDebounceTimer !== null) window.clearTimeout(searchDebounceTimer)
  if (!val) {
    debouncedSearchQuery.value = ''
    searchDebounceTimer = null
    return
  }
  searchDebounceTimer = window.setTimeout(() => {
    debouncedSearchQuery.value = val
    searchDebounceTimer = null
  }, 120)
})

// --- NetEase state ---
const neteaseSubTab = ref<NeteaseSubTab>('songs')
const neteasePlaylistFilter = ref<NeteasePlaylistFilter>('all')
const { error: neteaseError, likes: neteaseLikes, loading: neteaseLoading, load: loadNetease } = useNeteaseLikes()
const neteaseSongList = computed<any[]>(() => Array.isArray(neteaseLikes.value?.songs) ? neteaseLikes.value.songs : [])
const {
  visibleSongs: visibleNeteaseSongs,
  hasMore: hasMoreNetease,
  loadMore: loadMoreNetease,
} = useLikesDisplay(neteaseSongList, debouncedSearchQuery, sortMode)

const neteasePlaylistsLoading = ref(false)
const neteasePlaylistsLoaded = ref(false)
const neteasePlaylistsError = ref('')
const neteasePlaylistsData = ref<any>(null)

const neteaseCreatedPlaylists = computed<any[]>(() => {
  if (Array.isArray(neteasePlaylistsData.value?.created)) return neteasePlaylistsData.value.created
  const all = Array.isArray(neteasePlaylistsData.value?.playlist) ? neteasePlaylistsData.value.playlist : []
  return all.filter((pl: any) => pl?.category !== 'collected' && !pl?.subscribed)
})

const neteaseCollectedPlaylists = computed<any[]>(() => {
  if (Array.isArray(neteasePlaylistsData.value?.collected)) return neteasePlaylistsData.value.collected
  const all = Array.isArray(neteasePlaylistsData.value?.playlist) ? neteasePlaylistsData.value.playlist : []
  return all.filter((pl: any) => pl?.category === 'collected' || Boolean(pl?.subscribed))
})

const neteaseAllPlaylists = computed<any[]>(() => [
  ...neteaseCreatedPlaylists.value,
  ...neteaseCollectedPlaylists.value,
])

const filteredNeteasePlaylists = computed<any[]>(() => {
  let list = neteaseAllPlaylists.value
  if (neteasePlaylistFilter.value === 'created') {
    list = neteaseCreatedPlaylists.value
  } else if (neteasePlaylistFilter.value === 'collected') {
    list = neteaseCollectedPlaylists.value
  }
  const q = debouncedSearchQuery.value.trim().toLowerCase()
  if (!q) return list
  return list.filter((pl) => {
    const name = String(pl?.name || '').toLowerCase()
    const creator = String(pl?.creator?.nickname || '').toLowerCase()
    return name.includes(q) || creator.includes(q)
  })
})

const showNeteaseSubTabs = computed(() =>
  activePlatform.value === 'netease'
  && (
    personalLoginState.value.netease
    || DEMO_MODE
    || Boolean(neteaseLikes.value?.songs)
    || neteaseAllPlaylists.value.length > 0
  ),
)

// --- QQ Music state ---
const qqSubTab = ref<QqSubTab>('songs')
const qqLoading = ref(false)
const qqLoaded = ref(false)
const qqError = ref('')
const qqData = ref<any>(null)
const qqSongList = computed<any[]>(() => Array.isArray(qqData.value?.songs) ? qqData.value.songs : [])
const qqPlaylists = computed<any[]>(() => Array.isArray(qqData.value?.playlists) ? qqData.value.playlists : [])
const {
  visibleSongs: visibleQqSongs,
  hasMore: hasMoreQq,
  loadMore: loadMoreQq,
} = useLikesDisplay(qqSongList, debouncedSearchQuery, sortMode)

const filteredQqPlaylists = computed(() => {
  const q = debouncedSearchQuery.value.trim().toLowerCase()
  if (!q) return qqPlaylists.value
  return qqPlaylists.value.filter((pl) => {
    const name = String(pl?.name || '').toLowerCase()
    const creator = String(pl?.creator?.nickname || '').toLowerCase()
    return name.includes(q) || creator.includes(q)
  })
})

const qqLikedPlaylistSummary = computed(() => {
  const pid = String(qqData.value?.liked_playlist_id || '').trim()
  if (!pid) return null
  return qqPlaylists.value.find((pl) => String(pl.id) === pid) || {
    id: pid,
    source: 'qqmusic',
    kind: 'playlist',
    name: bi('QQ音乐 · 我喜欢', 'QQ Music · Liked Songs'),
    coverImgUrl: qqSongList.value[0]?.artwork_url || '',
    trackCount: qqSongList.value.length,
    creator: qqData.value?.nickname ? { nickname: qqData.value.nickname } : undefined,
    url: `https://y.qq.com/n/ryqq/playlist/${pid}`,
  }
})

// --- Bilibili state ---
const biliLoading = ref(false)
const biliLoaded = ref(false)
const biliError = ref('')
const biliData = ref<any>(null)
const biliFilter = ref<BiliFilter>('all')
const biliUidInput = ref(loadSavedBiliUid())
const biliUrlInput = ref('')
const biliUrlBusy = ref(false)
const biliResolvedPreview = ref<any>(null)

const biliAllCollections = computed<any[]>(() => {
  const created = Array.isArray(biliData.value?.created) ? biliData.value.created : []
  const collected = Array.isArray(biliData.value?.collected) ? biliData.value.collected : []
  return [...created, ...collected]
})

const biliCreatedCount = computed(() => (Array.isArray(biliData.value?.created) ? biliData.value.created.length : 0))
const biliCollectedFavCount = computed(() =>
  (Array.isArray(biliData.value?.collected) ? biliData.value.collected : []).filter((c: any) => c.kind !== 'season').length,
)
const biliCollectedSeasonCount = computed(() =>
  (Array.isArray(biliData.value?.collected) ? biliData.value.collected : []).filter((c: any) => c.kind === 'season').length,
)

const filteredBiliCollections = computed(() => {
  let list = biliAllCollections.value
  if (biliFilter.value === 'created') {
    list = list.filter((c) => c.category === 'created')
  } else if (biliFilter.value === 'collected_fav') {
    list = list.filter((c) => c.category === 'collected' && c.kind !== 'season')
  } else if (biliFilter.value === 'collected_season') {
    list = list.filter((c) => c.category === 'collected' && c.kind === 'season')
  }
  const q = debouncedSearchQuery.value.trim().toLowerCase()
  if (!q) return list
  return list.filter((c) => {
    const title = String(c?.title || '').toLowerCase()
    const creator = String(c?.creator || '').toLowerCase()
    return title.includes(q) || creator.includes(q)
  })
})

const loadingMore = ref(false)
const actionFeedback = useActionFeedback()
let loadMoreFrame = 0
const { message: actionError, showMessage: showActionError } = useTransientMessage()
const { message: actionNotice, showMessage: showActionNotice } = useTransientMessage()

const personalLoginOpen = ref(false)
const personalLoginPlatform = ref<PersonalAccountPlatform>('netease')
const personalLoginState = ref({
  netease: false,
  qqmusic: false,
  bilibili: false,
})

function refreshPersonalLoginState() {
  personalLoginState.value = {
    netease: Boolean(getUserNeteaseCookie()),
    qqmusic: Boolean(getUserQqCookie()),
    bilibili: Boolean(getUserBilibiliCookie()),
  }
}

const activePlatformHasPersonalAccount = computed(() => personalLoginState.value[activePlatform.value])

function openPersonalLogin(platform: PersonalAccountPlatform = activePlatform.value) {
  personalLoginPlatform.value = platform
  personalLoginOpen.value = true
}

function onPersonalAccountUpdated(platform: PersonalAccountPlatform) {
  refreshPersonalLoginState()
  if (platform === 'qqmusic') {
    qqLoaded.value = false
    void loadQqLikes(true)
  } else if (platform === 'bilibili') {
    biliLoaded.value = false
    void loadBiliCollections(true)
  } else {
    neteasePlaylistsLoaded.value = false
    void Promise.all([loadNetease(true), loadNeteasePlaylists(true)])
  }
}

const favoriteSongKeys = ref<Set<string>>(new Set())
const favoritePlaylistKeys = ref<Set<string>>(new Set())

const availablePlatforms = computed(() => {
  const tabs: Array<{ id: PlatformTab; label: string }> = []
  if (enabledSources.value.netease) tabs.push({ id: 'netease', label: bi('网易云音乐', 'NetEase') })
  if (enabledSources.value.qqmusic) tabs.push({ id: 'qqmusic', label: bi('QQ音乐', 'QQ Music') })
  if (enabledSources.value.bilibili) tabs.push({ id: 'bilibili', label: bi('B站收藏 / 合集', 'Bilibili') })
  return tabs
})

const currentLoading = computed(() => {
  if (activePlatform.value === 'qqmusic') return qqLoading.value
  if (activePlatform.value === 'bilibili') return biliLoading.value
  return neteaseSubTab.value === 'playlists' ? neteasePlaylistsLoading.value : neteaseLoading.value
})

const headerSubtitle = computed(() => {
  if (activePlatform.value === 'qqmusic') {
    return bi('浏览 QQ 音乐账号的「我喜欢」歌曲与自建 / 收藏歌单', 'Liked songs and playlists from your QQ Music account')
  }
  if (activePlatform.value === 'bilibili') {
    return bi('浏览 B 站账号（或任意 UID）的收藏夹与合集，可一键播放或加入本地收藏', 'Browse Bilibili favourite folders and UGC series to play or bookmark locally')
  }
  return bi('浏览个人网易云账号的红心歌曲与自建 / 收藏歌单', 'Liked songs and personal playlists from your NetEase account')
})

const searchPlaceholder = computed(() => {
  if (activePlatform.value === 'bilibili') {
    return bi('在 B 站收藏夹与合集中筛选...', 'Filter Bilibili folders and series...')
  }
  if (activePlatform.value === 'qqmusic' && qqSubTab.value === 'playlists') {
    return bi('在我的 QQ 音乐歌单中搜索...', 'Search in my QQ Music playlists...')
  }
  if (activePlatform.value === 'netease' && neteaseSubTab.value === 'playlists') {
    return bi('在我的网易云歌单中搜索...', 'Search in my NetEase playlists...')
  }
  return bi('在我喜欢中搜索...', 'Search in liked songs...')
})

const showSortSelector = computed(() =>
  (activePlatform.value === 'netease' && neteaseSubTab.value === 'songs')
  || (activePlatform.value === 'qqmusic' && qqSubTab.value === 'songs'),
)

function loadSortMode(): SortMode {
  try {
    const raw = localStorage.getItem(SORT_STORAGE_KEY)
    return raw === 'added' || raw === 'name' ? raw : 'default'
  } catch {
    return 'default'
  }
}

function loadSavedPlatform(): PlatformTab {
  try {
    const raw = localStorage.getItem(PLATFORM_STORAGE_KEY)
    if (raw === 'qqmusic' || raw === 'bilibili' || raw === 'netease') return raw
  } catch {
    // ignore storage errors
  }
  return 'netease'
}

function loadSavedBiliUid(): string {
  try {
    return localStorage.getItem(BILI_UID_STORAGE_KEY) || ''
  } catch {
    return ''
  }
}

function selectSort(value: SortMode) {
  sortMode.value = value
  try {
    localStorage.setItem(SORT_STORAGE_KEY, value)
  } catch {
    // Ignore storage quota or privacy mode errors
  }
}

function selectPlatform(platform: PlatformTab) {
  if (activePlatform.value === platform) return
  activePlatform.value = platform
  searchQuery.value = ''
  try {
    localStorage.setItem(PLATFORM_STORAGE_KEY, platform)
  } catch {
    // ignore
  }
  void ensurePlatformLoaded(platform, false)
}

function refreshBookmarks() {
  favoriteSongKeys.value = new Set(getFavoriteSongs().map((s) => getFavoriteSongKey(s)).filter(Boolean))
  favoritePlaylistKeys.value = new Set(getFavoritePlaylists().map((p) => getFavoritePlaylistKey(p)).filter(Boolean))
}

function isLocalFavoriteSong(song: any, source: 'netease' | 'qqmusic'): boolean {
  const payload = source === 'qqmusic' ? toQqFavoritePayload(song) : song
  const key = getFavoriteSongKey(payload)
  return Boolean(key) && favoriteSongKeys.value.has(key)
}

function toQqFavoritePayload(song: any) {
  const songMid = String(song?.song_mid || song?.songmid || song?.mid || '').trim()
  return buildTrackFavoritePayload({
    source: 'qqmusic',
    track_id: songMid ? `qqmusic:${songMid}` : undefined,
    song_mid: songMid,
    title: String(song?.name || song?.title || ''),
    artist: getSongArtist(song),
    album: getSongAlbum(song),
    artwork_url: String(song?.artwork_url || song?.al?.picUrl || ''),
    duration_ms: Number(song?.dt || song?.duration_ms || 0) || undefined,
  })
}

function toggleLocalFavoriteSong(song: any, source: 'netease' | 'qqmusic') {
  const added = toggleFavoriteSong(source === 'qqmusic' ? toQqFavoritePayload(song) : song)
  refreshBookmarks()
  showActionNotice(added ? bi('已加入本地收藏', 'Added to local bookmarks') : bi('已取消本地收藏', 'Removed from local bookmarks'))
}

function toNeteasePlaylistBookmark(pl: any): FavoritePlaylist {
  return {
    id: pl.id,
    source: 'netease',
    kind: 'playlist',
    name: String(pl.name || ''),
    coverImgUrl: pl.coverImgUrl || undefined,
    playCount: pl.playCount,
    trackCount: pl.trackCount,
    creator: pl.creator,
  }
}

function toQqPlaylistBookmark(pl: any): FavoritePlaylist {
  return {
    id: String(pl.id),
    source: 'qqmusic',
    kind: 'playlist',
    name: String(pl.name || ''),
    coverImgUrl: pl.coverImgUrl || undefined,
    playCount: pl.playCount,
    trackCount: pl.trackCount ?? pl.song_count,
    creator: pl.creator,
    url: pl.url || `https://y.qq.com/n/ryqq/playlist/${pl.id}`,
  }
}

function toBiliCollectionBookmark(col: any): FavoritePlaylist {
  const kind = col?.kind === 'season' ? 'season' : col?.kind === 'pages' ? 'pages' : 'fav'
  const id = kind === 'pages'
    ? String(col?.items?.[0]?.video_id || col?.id || '')
    : (col?.id ?? '')
  return {
    id,
    source: 'bilibili',
    kind,
    mid: col?.mid ?? undefined,
    url: col?.url || undefined,
    name: String(col?.title || col?.name || ''),
    coverImgUrl: col?.cover || col?.coverImgUrl || col?.items?.[0]?.artwork_url || undefined,
    trackCount: Number(col?.media_count ?? col?.total ?? col?.trackCount ?? 0) || undefined,
    creator: col?.creator ? (typeof col.creator === 'string' ? { nickname: col.creator } : col.creator) : undefined,
  }
}

function isBookmarkedCollection(pl: FavoritePlaylist): boolean {
  const key = getFavoritePlaylistKey(pl)
  return Boolean(key) && favoritePlaylistKeys.value.has(key)
}

function toggleBookmarkCollection(pl: FavoritePlaylist) {
  const added = toggleFavoritePlaylist(pl)
  refreshBookmarks()
  showActionNotice(added ? bi('已收藏到本地收藏', 'Saved to Local Bookmarks') : bi('已从本地收藏移除', 'Removed from Local Bookmarks'))
}

function openCollectionDetail(pl: FavoritePlaylist) {
  void router.push(buildFavoritePlaylistRoute(pl))
}

function getSongArtist(song: any): string {
  if (song?.artist) return String(song.artist)
  return (song?.ar || song?.artists || song?.singer || [])
    .map((a: any) => String(a?.name || '').trim())
    .filter(Boolean)
    .join(', ')
}

function getSongAlbum(song: any): string {
  if (typeof song?.album === 'string' && song.album) return song.album
  return String(song?.al?.name || song?.album?.name || '')
}

function formatDuration(duration?: number): string {
  if (typeof duration !== 'number' || !Number.isFinite(duration) || duration <= 0) return '—'
  const minutes = Math.floor(duration / 60000)
  const seconds = Math.floor((duration % 60000) / 1000)
  return `${minutes}:${seconds.toString().padStart(2, '0')}`
}

async function loadFeatures() {
  try {
    const res = await apiGet<any>('/features')
    enabledSources.value = {
      netease: res?.netease_enabled !== false,
      qqmusic: res?.qqmusic_enabled !== false,
      bilibili: res?.bilibili_enabled !== false,
    }
    if (!availablePlatforms.value.some((tab) => tab.id === activePlatform.value) && availablePlatforms.value.length > 0) {
      activePlatform.value = availablePlatforms.value[0].id
    }
  } catch {
    // Keep defaults if /features is unreachable
  }
}

let qqRefreshInFlight: Promise<void> | null = null

async function maybeProactiveRefreshQqSession(): Promise<void> {
  if (DEMO_MODE || !shouldRefreshUserQqSession()) return
  const bundle = getUserQqSession()
  if (!bundle) return
  if (qqRefreshInFlight) {
    await qqRefreshInFlight
    return
  }
  qqRefreshInFlight = (async () => {
    try {
      const res = await apiPost<any>('/qqmusic/user/refresh', { session_bundle: bundle })
      if (res?.ok && res?.cookie) {
        setUserQqCookie(String(res.cookie))
        setUserQqSession(String(res.session_bundle || bundle), res.expires_at ?? null)
        refreshPersonalLoginState()
      } else if (res?.status === 'reauth_required') {
        clearUserQqCookie()
        await clearPlatformCache(currentPlatformCacheKey('qqmusic'))
        refreshPersonalLoginState()
      }
    } catch {
      // Keep existing cookie on transient network error; reactive refresh in /qqmusic/likes still applies.
    } finally {
      qqRefreshInFlight = null
    }
  })()
  await qqRefreshInFlight
}

async function loadQqLikes(force = false) {
  if (qqLoading.value) return
  if (qqLoaded.value && !force) return
  qqLoading.value = true
  qqError.value = ''
  try {
    await maybeProactiveRefreshQqSession()
    const cacheKey = currentPlatformCacheKey('qqmusic')
    const cookie = getUserQqCookie()
    const session = getUserQqSession()

    if (!cookie && !session && !DEMO_MODE) {
      await clearPlatformCache(cacheKey)
      qqData.value = {
        logged_in: false,
        uin: '',
        nickname: '',
        liked_playlist_id: '',
        total: 0,
        songs: [],
        playlists: [],
      }
      qqLoaded.value = true
      return
    }

    if (!force && (cookie || DEMO_MODE)) {
      const cached = await readPlatformCache<any>(cacheKey, cookie || 'demo')
      if (cached && cached.logged_in) {
        qqData.value = cached
        qqLoaded.value = true
        return
      }
    }

    const query = force ? '?refresh=1' : ''
    const res = await apiGet<any>(`/qqmusic/likes${query}`, qqUserHeaders())

    if (res?.refreshed_cookie) {
      setUserQqCookie(String(res.refreshed_cookie))
      setUserQqSession(String(res.refreshed_session_bundle || session), res.expires_at ?? null)
      refreshPersonalLoginState()
      showActionNotice(bi('QQ 音乐个人 Key 已自动续期', 'Personal QQ Music key auto-renewed'))
    }

    if (res?.reauth_required) {
      clearUserQqCookie()
      await clearPlatformCache(cacheKey)
      refreshPersonalLoginState()
      qqData.value = res
      qqLoaded.value = true
      if (res?.message) showActionError(String(res.message))
      return
    }

    const compacted = res?.logged_in ? compactQqLikesData(res) : res
    qqData.value = compacted
    qqLoaded.value = true
    if (compacted?.logged_in) {
      await writePlatformCache(cacheKey, getUserQqCookie() || 'demo', compacted)
    }
  } catch (e: any) {
    qqError.value = String(e?.message ?? e)
  } finally {
    qqLoading.value = false
  }
}

async function loadBiliCollections(force = false, explicitMid?: string) {
  if (biliLoading.value) return
  if (biliLoaded.value && !force && explicitMid === undefined) return
  biliLoading.value = true
  biliError.value = ''
  try {
    const midStr = (explicitMid !== undefined ? explicitMid : biliUidInput.value).trim()
    const validMid = midStr && /^\d+$/.test(midStr) ? midStr : ''
    const cookie = getUserBilibiliCookie()
    const cacheKey = currentPlatformCacheKey('bilibili', validMid || 'self')
    const cacheSecret = `${validMid}:${cookie || (DEMO_MODE ? 'demo' : '')}`

    if (!validMid && !cookie && !DEMO_MODE) {
      await clearPlatformCache(cacheKey)
      biliData.value = { logged_in: false, mid: null, uname: '', created: [], collected: [], warnings: [] }
      biliLoaded.value = true
      return
    }

    if (!force) {
      const cached = await readPlatformCache<any>(cacheKey, cacheSecret, 30 * 60 * 1000)
      if (cached) {
        biliData.value = cached
        biliLoaded.value = true
        return
      }
    }

    const params = new URLSearchParams()
    if (validMid) params.set('mid', validMid)
    if (force) params.set('refresh', '1')
    const qs = params.toString()
    const res = await apiGet<any>(`/bilibili/user/collections${qs ? `?${qs}` : ''}`, bilibiliUserHeaders())
    biliData.value = res
    biliLoaded.value = true
    if (res && (!Array.isArray(res.warnings) || res.warnings.length === 0)) {
      await writePlatformCache(cacheKey, cacheSecret, res, 30 * 60 * 1000)
    }
    if (validMid) {
      try {
        localStorage.setItem(BILI_UID_STORAGE_KEY, validMid)
      } catch {
        // ignore
      }
    }
  } catch (e: any) {
    biliError.value = String(e?.message ?? e)
  } finally {
    biliLoading.value = false
  }
}

function submitBiliUid() {
  const cleaned = biliUidInput.value.trim()
  if (!cleaned) {
    try {
      localStorage.removeItem(BILI_UID_STORAGE_KEY)
    } catch {
      // ignore
    }
    void loadBiliCollections(true, '')
    return
  }
  if (!/^\d+$/.test(cleaned)) {
    showActionError(bi('请输入纯数字的 B 站 UID', 'Please enter a numeric Bilibili UID'))
    return
  }
  void loadBiliCollections(true, cleaned)
}

async function resolveBiliUrlInput() {
  const url = biliUrlInput.value.trim()
  if (!url || biliUrlBusy.value) return
  biliUrlBusy.value = true
  biliResolvedPreview.value = null
  try {
    const res = await apiGet<any>(
      `/bilibili/collections/resolve?url=${encodeURIComponent(url)}&limit=12`,
      bilibiliUserHeaders(),
    )
    biliResolvedPreview.value = res
    showActionNotice(
      bi(
        `已识别${res.kind === 'season' ? '合集' : res.kind === 'pages' ? '多P视频' : '收藏夹'}「${res.title}」（共 ${res.total} 条）`,
        `Resolved "${res.title}" (${res.total} items)`,
      ),
    )
  } catch (e: any) {
    showActionError(String(e?.message ?? e))
  } finally {
    biliUrlBusy.value = false
  }
}

async function loadNeteasePlaylists(force = false) {
  if (neteasePlaylistsLoading.value) return
  if (neteasePlaylistsLoaded.value && !force) return
  neteasePlaylistsLoading.value = true
  neteasePlaylistsError.value = ''
  try {
    const cacheKey = currentPlatformCacheKey('netease', 'playlists')
    const cookie = getUserNeteaseCookie()
    if (!cookie && !DEMO_MODE) {
      await clearPlatformCache(cacheKey)
      neteasePlaylistsData.value = null
      neteasePlaylistsError.value = '需要先设置网易云音乐 Cookie'
      neteasePlaylistsLoaded.value = true
      return
    }
    if (!force) {
      const cached = await readPlatformCache<any>(cacheKey, cookie || 'demo', 30 * 60 * 1000)
      if (cached && Array.isArray(cached.playlist)) {
        neteasePlaylistsData.value = cached
        neteasePlaylistsLoaded.value = true
        return
      }
    }
    const res = await apiGet<any>('/netease/playlists', neteaseUserHeaders())
    neteasePlaylistsData.value = res
    neteasePlaylistsLoaded.value = true
    if (res && Array.isArray(res.playlist)) {
      await writePlatformCache(cacheKey, cookie || 'demo', res, 30 * 60 * 1000)
    }
  } catch (e: any) {
    neteasePlaylistsError.value = String(e?.message ?? e)
  } finally {
    neteasePlaylistsLoading.value = false
  }
}

async function enqueueNeteasePlaylist(pl: any, playFirst: boolean) {
  const pid = String(pl?.id || '').trim()
  if (!pid) return
  const key = `nepl:${pid}:${playFirst ? 'play' : 'queue'}`
  await actionFeedback.run(
    key,
    async () => {
      const detailRes = await apiGet<any>(
        `/netease/playlist/${encodeURIComponent(pid)}/detail`,
        neteaseUserHeaders(),
      )
      const tracks = detailRes?.playlist?.tracks || []
      if (!tracks.length) {
        throw new Error(bi('歌单为空或无法获取歌曲', 'Playlist is empty or tracks could not be loaded'))
      }
      const summary = await enqueueNeteaseTracks(tracks, { playFirst })
      if (summary.failed.length > 0) {
        showActionError(
          bi(
            `有 ${summary.failed.length} 首歌曲加入失败：${summarizeBulkEnqueueFailures(summary.failed)}`,
            `Failed to queue ${summary.failed.length} track(s): ${summarizeBulkEnqueueFailures(summary.failed)}`,
          ),
        )
      }
      return summary
    },
    {
      onSuccess: (summary) => {
        const count = Number(summary?.addedCount ?? 0)
        emitActionFeedback({
          action: playFirst ? 'play' : 'queue',
          count: count || 1,
          title: String(pl?.name || ''),
          message: playFirst
            ? bi(`已播放《${pl.name}》并加入 ${count} 首曲目`, `Playing "${pl.name}" (${count} tracks queued)`)
            : bi(`已加入《${pl.name}》共 ${count} 首曲目`, `Queued ${count} track(s) from "${pl.name}"`),
        })
      },
      onError: (e: any) => {
        showActionError(bi(`导入歌单失败: ${String(e?.message ?? e)}`, `Failed to queue playlist: ${String(e?.message ?? e)}`))
      },
    },
  )
}

async function ensurePlatformLoaded(platform: PlatformTab, force: boolean) {
  if (platform === 'qqmusic') {
    await loadQqLikes(force)
  } else if (platform === 'bilibili') {
    await loadBiliCollections(force)
  } else {
    await Promise.all([loadNetease(force), loadNeteasePlaylists(force)])
  }
}

function refreshCurrent() {
  void ensurePlatformLoaded(activePlatform.value, true)
}

async function playNeteaseTrack(song: any, playNow: boolean) {
  const key = `ne:${song?.id ?? song?.name}:${playNow ? 'play' : 'queue'}`
  await actionFeedback.run(
    key,
    async () => {
      await apiPost('/queue/netease', buildNeteaseQueuePayload(song, playNow))
    },
    {
      onSuccess: () => {
        const title = String(song?.name || '').trim()
        emitActionFeedback({
          action: playNow ? 'play' : 'queue',
          title,
          count: 1,
          message: playNow
            ? bi(`正在播放「${title}」`, `Now playing "${title}"`)
            : bi(`已加入播放队列「${title}」`, `Added "${title}" to queue`),
        })
      },
      onError: (e: any) => {
        const msg = String(e?.message ?? e)
        showActionError(playNow ? bi(`点歌失败: ${msg}`, `Failed to play track: ${msg}`) : bi(`添加到队列失败: ${msg}`, `Failed to add to queue: ${msg}`))
      },
    },
  )
}

async function playQqTrack(song: any, playNow: boolean) {
  const songMid = String(song?.song_mid || song?.songmid || song?.mid || '').trim()
  const key = `qqsong:${songMid || song?.id || song?.name}:${playNow ? 'play' : 'queue'}`
  await actionFeedback.run(
    key,
    async () => {
      if (!songMid) throw new Error(bi('未找到 QQ 音乐歌曲 MID', 'QQ Music song MID not found'))
      await apiPost('/queue/qqmusic', {
        song_mid: songMid,
        title: String(song?.name || song?.title || songMid),
        artist: getSongArtist(song),
        album_mid: String(song?.album_mid || song?.albummid || ''),
        play_now: playNow,
        ...qqmusicQualityPayload(),
        duration_ms: Number(song?.dt || song?.duration_ms || 0) || undefined,
      })
    },
    {
      onSuccess: () => {
        const title = String(song?.name || song?.title || songMid).trim()
        emitActionFeedback({
          action: playNow ? 'play' : 'queue',
          title,
          count: 1,
          message: playNow
            ? bi(`正在播放「${title}」`, `Now playing "${title}"`)
            : bi(`已加入播放队列「${title}」`, `Added "${title}" to queue`),
        })
      },
      onError: (e: any) => {
        const msg = String(e?.message ?? e)
        showActionError(playNow ? bi(`点歌失败: ${msg}`, `Failed to play track: ${msg}`) : bi(`添加到队列失败: ${msg}`, `Failed to add to queue: ${msg}`))
      },
    },
  )
}

async function enqueueQqPlaylist(pl: any, playFirst: boolean) {
  const pid = String(pl?.id || '').trim()
  if (!pid) return
  const key = `qq:${pid}:${playFirst ? 'play' : 'queue'}`
  await actionFeedback.run(
    key,
    async () => {
      return apiPost<any>(
        '/queue/qqmusic/playlist',
        {
          playlist_id: pid,
          play_first: playFirst,
        },
        qqUserHeaders(),
      )
    },
    {
      onSuccess: (res) => {
        const count = Number(res?.added ?? 0)
        emitActionFeedback({
          action: 'queue',
          count: count || 1,
          message: bi(
            `已加入《${res?.title || pl.name}》共 ${count} 首曲目`,
            `Queued ${count} track(s) from "${res?.title || pl.name}"`,
          ),
        })
      },
      onError: (e: any) => {
        showActionError(bi(`导入歌单失败: ${String(e?.message ?? e)}`, `Failed to queue playlist: ${String(e?.message ?? e)}`))
      },
    },
  )
}

async function enqueueBiliCollection(col: any, playNow: boolean) {
  const key = `bili:${col?.kind}:${col?.id}:${playNow ? 'play' : 'queue'}`
  await actionFeedback.run(
    key,
    async () => {
      if (col?.kind === 'pages') {
        const videoId = String(col?.items?.[0]?.video_id || col?.id || '').trim()
        const res = await apiPost<any>('/queue/bilibili', {
          video_id: videoId,
          include_all_pages: true,
          title: col?.title || videoId,
          artist: col?.creator || '',
          album: '',
          play_now: playNow,
          cover_url: col?.cover || '',
        })
        return {
          count: Number(res?.count ?? 0),
          message: bi(`已加入 ${res?.count ?? 0} 个分P`, `Queued ${res?.count ?? 0} parts`),
        }
      }
      const body: Record<string, any> = {
        kind: col?.kind || 'fav',
        collection_id: Number(col?.id) || undefined,
        mid: col?.mid ? Number(col.mid) : undefined,
        url: col?.url || '',
        limit: 100,
        play_now: playNow,
      }
      const res = await apiPost<any>('/queue/bilibili/collection', body, bilibiliUserHeaders())
      return {
        count: Number(res?.count ?? 0),
        message: bi(
          `已加入《${res?.title || col?.title}》共 ${res?.count ?? 0} 个视频`,
          `Queued ${res?.count ?? 0} video(s) from "${res?.title || col?.title}"`,
        ),
      }
    },
    {
      onSuccess: (info) => {
        emitActionFeedback({
          action: 'queue',
          count: info.count || 1,
          message: info.message,
        })
      },
      onError: (e: any) => {
        showActionError(bi(`批量加入失败: ${String(e?.message ?? e)}`, `Failed to queue collection: ${String(e?.message ?? e)}`))
      },
    },
  )
}

function handleScroll(event: Event) {
  const canLoadMore =
    (activePlatform.value === 'netease' && neteaseSubTab.value === 'songs' && hasMoreNetease.value)
    || (activePlatform.value === 'qqmusic' && qqSubTab.value === 'songs' && hasMoreQq.value)
  if (loadingMore.value || !canLoadMore) return
  const target = event.currentTarget as HTMLElement | null
  if (!target || !isNearLikesBottom(target)) return

  loadingMore.value = true
  loadMoreFrame = requestAnimationFrame(() => {
    if (activePlatform.value === 'qqmusic') {
      loadMoreQq()
    } else {
      loadMoreNetease()
    }
    loadingMore.value = false
    loadMoreFrame = 0
  })
}

watch(neteaseSubTab, (nextTab) => {
  searchQuery.value = ''
  if (nextTab === 'playlists' && !neteasePlaylistsLoaded.value) {
    void loadNeteasePlaylists(false)
  }
})

watch(qqSubTab, () => {
  searchQuery.value = ''
})

onMounted(() => {
  refreshBookmarks()
  refreshPersonalLoginState()
  void (async () => {
    await loadFeatures()
    await ensurePlatformLoaded(activePlatform.value, false)
  })()
})

onUnmounted(() => {
  if (loadMoreFrame) cancelAnimationFrame(loadMoreFrame)
  if (searchDebounceTimer !== null) window.clearTimeout(searchDebounceTimer)
})
</script>

<template>
  <div class="h-full flex flex-col bg-gray-50">
    <!-- Sticky Header -->
    <div class="bg-white border-b border-gray-200 px-4 md:px-6 py-4 sticky top-0 z-20 transition-colors">
      <div class="max-w-6xl mx-auto">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div class="flex items-center gap-3 min-w-0">
            <div class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-blue-200 bg-blue-50 text-blue-600">
              <Heart :size="18" />
            </div>
            <div class="flex items-center gap-3 min-w-0">
              <h1 class="text-lg sm:text-xl font-semibold text-gray-900 tracking-tight whitespace-nowrap">{{ bi('我的喜欢', 'Liked & Library') }}</h1>
              <span class="hidden lg:inline-block border-l border-gray-200 pl-3 text-xs text-gray-500 truncate">
                {{ headerSubtitle }}
              </span>
            </div>
          </div>

          <div class="flex flex-wrap items-center gap-2 shrink-0">
            <!-- Platform Tabs -->
            <div
              v-if="availablePlatforms.length > 1"
              class="theme-filter-group inline-flex rounded-xl p-1"
              role="tablist"
              :aria-label="bi('音乐平台切换', 'Switch platform')"
            >
              <button
                v-for="tab in availablePlatforms"
                :key="tab.id"
                type="button"
                role="tab"
                :aria-selected="activePlatform === tab.id"
                class="inline-flex items-center gap-1.5 rounded-lg px-2.5 sm:px-3 py-1.5 text-xs font-medium transition-all whitespace-nowrap"
                :class="activePlatform === tab.id ? 'theme-filter-tab-active' : 'theme-filter-tab'"
                @click="selectPlatform(tab.id)"
              >
                <Disc3 v-if="tab.id === 'netease'" :size="13" />
                <Music v-else-if="tab.id === 'qqmusic'" :size="13" />
                <Tv v-else :size="13" />
                <span>{{ tab.label }}</span>
              </button>
            </div>

            <LikesSortSelector v-if="showSortSelector" :model-value="sortMode" @update:model-value="selectSort" />

            <button
              type="button"
              @click="openPersonalLogin(activePlatform)"
              class="btn-secondary text-sm py-1.5 px-3"
              :title="bi('登录或切换你自己的个人账号（仅保存在当前浏览器）', 'Sign in or switch your personal browser-local account')"
            >
              <UserCircle2 :size="16" />
              <span class="hidden sm:inline">{{ bi('个人账号', 'My Account') }}</span>
              <span
                class="w-2 h-2 rounded-full"
                :class="activePlatformHasPersonalAccount ? 'bg-green-500' : 'bg-gray-300'"
              />
            </button>

            <button
              @click="refreshCurrent"
              :aria-label="bi('刷新', 'Refresh')"
              :disabled="currentLoading"
              class="btn-secondary text-sm py-1.5 px-3"
            >
              <RefreshCw :size="16" :class="{ 'animate-spin': currentLoading }" />
              <span class="hidden sm:inline">{{ bi('刷新', 'Refresh') }}</span>
            </button>
          </div>
        </div>

        <!-- Search Box + QQ Sub-tabs -->
        <div class="mt-3 flex flex-col sm:flex-row sm:items-center gap-2.5">
          <div class="relative flex-1">
            <Search :size="17" class="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              v-model="searchQuery"
              type="text"
              :aria-label="searchPlaceholder"
              :placeholder="searchPlaceholder"
              class="w-full pl-10 pr-4 py-2 bg-gray-100 border border-transparent focus:bg-white focus:border-blue-500 focus:ring-2 focus:ring-blue-100 rounded-lg text-sm transition-all duration-200 outline-none"
            />
          </div>

          <!-- NetEase Sub-tabs -->
          <div
            v-if="showNeteaseSubTabs"
            class="theme-filter-group inline-flex shrink-0 rounded-xl p-1 self-start sm:self-auto"
          >
            <button
              type="button"
              class="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all whitespace-nowrap"
              :class="neteaseSubTab === 'songs' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
              @click="neteaseSubTab = 'songs'"
            >
              <Heart :size="13" />
              <span>{{ bi('红心歌曲', 'Liked') }}</span>
              <span class="opacity-65">{{ neteaseLikes?.total ?? neteaseSongList.length }}</span>
            </button>
            <button
              type="button"
              class="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all whitespace-nowrap"
              :class="neteaseSubTab === 'playlists' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
              @click="neteaseSubTab = 'playlists'"
            >
              <ListMusic :size="13" />
              <span>{{ bi('我的歌单', 'Playlists') }}</span>
              <span class="opacity-65">{{ neteaseAllPlaylists.length }}</span>
            </button>
          </div>

          <!-- QQ Music Sub-tabs -->
          <div
            v-if="activePlatform === 'qqmusic' && qqData?.logged_in"
            class="theme-filter-group inline-flex shrink-0 rounded-xl p-1 self-start sm:self-auto"
          >
            <button
              type="button"
              class="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all whitespace-nowrap"
              :class="qqSubTab === 'songs' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
              @click="qqSubTab = 'songs'"
            >
              <Heart :size="13" />
              <span>{{ bi('我喜欢', 'Liked') }}</span>
              <span class="opacity-65">{{ qqSongList.length }}</span>
            </button>
            <button
              type="button"
              class="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all whitespace-nowrap"
              :class="qqSubTab === 'playlists' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
              @click="qqSubTab = 'playlists'"
            >
              <ListMusic :size="13" />
              <span>{{ bi('我的歌单', 'Playlists') }}</span>
              <span class="opacity-65">{{ qqPlaylists.length }}</span>
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- Scrollable Body -->
    <div
      class="flex-1 overflow-y-auto px-4 md:px-6 py-5 pb-8 scrollbar-thin"
      @scroll.passive="handleScroll"
    >
      <!-- ==================== NETEASE TAB ==================== -->
      <template v-if="activePlatform === 'netease'">
        <!-- NetEase Personal Playlists Sub-tab -->
        <template v-if="neteaseSubTab === 'playlists'">
          <div v-if="neteasePlaylistsLoading && !neteasePlaylistsData" class="h-64 flex items-center justify-center">
            <div class="flex flex-col items-center gap-3">
              <div class="animate-spin rounded-full h-8 w-8 border-2 border-red-500 border-t-transparent"></div>
              <div class="text-sm text-gray-500 font-medium">{{ bi('加载个人网易云歌单中...', 'Loading personal NetEase playlists...') }}</div>
            </div>
          </div>

          <div v-else-if="neteasePlaylistsError && neteasePlaylistsError.includes('Cookie')" class="empty-state">
            <div class="w-16 h-16 bg-red-50 rounded-2xl flex items-center justify-center mb-5 text-red-500 border border-red-200">
              <Disc3 :size="30" />
            </div>
            <div class="text-gray-900 text-lg font-semibold mb-1.5">{{ bi('尚未登录你的个人网易云音乐账号', 'Personal NetEase Account Not Connected') }}</div>
            <div class="text-sm text-gray-500 mb-4 max-w-md">
              {{ bi('每位用户可在当前浏览器独立扫码或粘贴自己的网易云 Cookie，查看自己的自建歌单与收藏歌单（多人共用实例互不影响）。', 'Sign in with your own NetEase account in this browser to view your created and collected playlists—isolated per user browser.') }}
            </div>
            <button
              type="button"
              class="btn-primary text-sm"
              @click="openPersonalLogin('netease')"
            >
              {{ bi('登录我的网易云账号', 'Sign In to My NetEase Account') }}
            </button>
          </div>

          <div v-else-if="neteasePlaylistsError" class="bg-red-50 border border-red-200 rounded-xl p-4 text-center max-w-lg mx-auto my-8">
            <div class="flex items-center justify-center gap-2 text-red-800 font-medium mb-1">
              <AlertCircle :size="18" />
              {{ bi('加载个人歌单失败', 'Failed to load personal playlists') }}
            </div>
            <div class="text-red-600 text-sm">{{ neteasePlaylistsError }}</div>
            <div class="mt-3 flex items-center justify-center gap-2">
              <button type="button" class="btn-secondary text-xs" @click="loadNeteasePlaylists(true)">{{ bi('重试', 'Retry') }}</button>
              <button type="button" class="btn-primary text-xs" @click="openPersonalLogin('netease')">
                {{ bi('切换 / 重新登录我的网易云账号', 'Sign In to My NetEase Account') }}
              </button>
            </div>
          </div>

          <div v-else class="max-w-6xl mx-auto space-y-4 fade-in">
            <!-- Created / Collected filter bar -->
            <div class="flex flex-wrap items-center justify-between gap-2.5">
              <div class="theme-filter-group inline-flex rounded-xl p-1">
                <button
                  type="button"
                  class="rounded-lg px-3 py-1 text-xs font-medium transition-all"
                  :class="neteasePlaylistFilter === 'all' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
                  @click="neteasePlaylistFilter = 'all'"
                >
                  {{ bi(`全部 (${neteaseAllPlaylists.length})`, `All (${neteaseAllPlaylists.length})`) }}
                </button>
                <button
                  type="button"
                  class="rounded-lg px-3 py-1 text-xs font-medium transition-all"
                  :class="neteasePlaylistFilter === 'created' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
                  @click="neteasePlaylistFilter = 'created'"
                >
                  {{ bi(`我创建的 (${neteaseCreatedPlaylists.length})`, `Created (${neteaseCreatedPlaylists.length})`) }}
                </button>
                <button
                  type="button"
                  class="rounded-lg px-3 py-1 text-xs font-medium transition-all"
                  :class="neteasePlaylistFilter === 'collected' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
                  @click="neteasePlaylistFilter = 'collected'"
                >
                  {{ bi(`我收藏的 (${neteaseCollectedPlaylists.length})`, `Collected (${neteaseCollectedPlaylists.length})`) }}
                </button>
              </div>
              <span v-if="neteasePlaylistsData?.nickname" class="text-xs text-gray-500">
                {{ bi(`当前个人账号：${neteasePlaylistsData.nickname}`, `Signed in as: ${neteasePlaylistsData.nickname}`) }}
              </span>
            </div>

            <div v-if="filteredNeteasePlaylists.length === 0" class="empty-state">
              <div class="w-16 h-16 bg-red-50 rounded-2xl flex items-center justify-center mb-5 text-red-500 border border-red-200">
                <ListMusic :size="30" />
              </div>
              <div class="text-gray-900 text-lg font-semibold mb-1.5">{{ bi('暂无匹配的网易云歌单', 'No matching NetEase playlists') }}</div>
              <div class="text-sm text-gray-500">{{ searchQuery ? bi('换个关键词试试', 'Try another keyword') : bi('你在网易云创建和收藏的歌单会显示在这里', 'Your created and collected NetEase playlists will appear here') }}</div>
            </div>

            <div v-else class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4 sm:gap-5">
              <div
                v-for="pl in filteredNeteasePlaylists"
                :key="pl.id"
                class="group flex flex-col gap-2.5 bg-white rounded-2xl border border-gray-200 p-3 shadow-sm hover:shadow-md transition-all"
              >
                <div
                  class="relative aspect-square rounded-xl overflow-hidden bg-gray-100 cursor-pointer"
                  @click="openCollectionDetail(toNeteasePlaylistBookmark(pl))"
                >
                  <img
                    v-if="playlistCoverUrl(pl.coverImgUrl, '300y300')"
                    referrerpolicy="no-referrer"
                    :src="playlistCoverUrl(pl.coverImgUrl, '300y300')"
                    :alt="pl.name"
                    class="w-full h-full object-cover transition-transform duration-500 group-hover:scale-105"
                  />
                  <div v-else class="theme-accent-gradient w-full h-full flex items-center justify-center">
                    <Heart v-if="pl.is_liked" :size="32" class="opacity-85" />
                    <ListMusic v-else :size="32" class="opacity-85" />
                  </div>
                  <span
                    class="absolute top-2 left-2 rounded-md px-1.5 py-0.5 text-[10px] font-semibold backdrop-blur-md"
                    :class="pl.is_liked
                      ? 'bg-rose-600/90 text-white'
                      : pl.category === 'collected'
                        ? 'bg-black/60 text-white'
                        : 'bg-red-600/85 text-white'"
                  >
                    {{ pl.is_liked ? bi('我喜欢', 'Liked') : pl.category === 'collected' ? bi('收藏', 'Saved') : bi('自建', 'Created') }}
                  </span>
                  <span
                    v-if="Number(pl.privacy) === 10"
                    class="absolute bottom-2 left-2 inline-flex items-center gap-0.5 rounded-md bg-black/65 text-white px-1.5 py-0.5 text-[10px] font-medium backdrop-blur-md"
                    :title="bi('隐私歌单', 'Private playlist')"
                  >
                    <Lock :size="10" />
                    {{ bi('私密', 'Private') }}
                  </span>
                  <button
                    type="button"
                    class="absolute top-2 right-2 z-10 p-1.5 rounded-full backdrop-blur-md transition-colors"
                    :class="isBookmarkedCollection(toNeteasePlaylistBookmark(pl))
                      ? 'bg-pink-50 text-pink-600'
                      : 'bg-black/45 text-white/90 hover:bg-pink-50 hover:text-pink-600'"
                    :title="isBookmarkedCollection(toNeteasePlaylistBookmark(pl)) ? bi('取消本地收藏', 'Remove bookmark') : bi('加入本地收藏', 'Bookmark locally')"
                    @click.stop="toggleBookmarkCollection(toNeteasePlaylistBookmark(pl))"
                  >
                    <Heart :size="13" :fill="isBookmarkedCollection(toNeteasePlaylistBookmark(pl)) ? 'currentColor' : 'none'" />
                  </button>
                  <span
                    v-if="pl.trackCount"
                    class="absolute bottom-2 right-2 rounded-md bg-black/60 text-white px-1.5 py-0.5 text-[10px] font-medium backdrop-blur-md tabular-nums"
                  >
                    {{ bi(`${pl.trackCount} 首`, `${pl.trackCount}`) }}
                  </span>
                </div>

                <div class="min-w-0 flex-1">
                  <h3
                    class="font-semibold text-gray-900 text-sm line-clamp-2 leading-snug group-hover:text-blue-600 transition-colors cursor-pointer"
                    :title="pl.name"
                    @click="openCollectionDetail(toNeteasePlaylistBookmark(pl))"
                  >
                    {{ pl.name }}
                  </h3>
                  <p v-if="pl.creator?.nickname" class="text-xs text-gray-500 truncate mt-0.5">
                    {{ pl.creator.nickname }}
                  </p>
                </div>

                <div class="flex items-center gap-1.5 pt-0.5 min-w-0">
                  <button
                    type="button"
                    class="btn-secondary text-xs py-1 px-2 flex-1 min-w-0 justify-center whitespace-nowrap"
                    @click="openCollectionDetail(toNeteasePlaylistBookmark(pl))"
                  >
                    {{ bi('查看', 'View') }}
                  </button>
                  <QueueActionButton
                    kind="play"
                    unstyled
                    :size="14"
                    class="btn-secondary text-xs py-1 px-2 shrink-0"
                    :state="actionFeedback.stateOf(`nepl:${pl.id}:play`)"
                    :title="bi('播放全部', 'Play all')"
                    :done-title="bi('已开始播放', 'Playing')"
                    @click="enqueueNeteasePlaylist(pl, true)"
                  />
                  <QueueActionButton
                    kind="queue-all"
                    unstyled
                    :size="14"
                    class="btn-secondary text-xs py-1 px-2 shrink-0"
                    :state="actionFeedback.stateOf(`nepl:${pl.id}:queue`)"
                    :title="bi('全部加入队列', 'Queue all')"
                    :done-title="bi('已加入队列', 'Queued')"
                    @click="enqueueNeteasePlaylist(pl, false)"
                  />
                </div>
              </div>
            </div>
          </div>
        </template>

        <!-- NetEase Liked Songs Sub-tab -->
        <template v-else>
        <div v-if="neteaseLoading && (!neteaseLikes || !neteaseLikes.songs)" class="h-64 flex items-center justify-center">
          <div class="flex flex-col items-center gap-3">
            <div class="animate-spin rounded-full h-8 w-8 border-2 border-blue-500 border-t-transparent"></div>
            <div class="text-sm text-gray-500 font-medium">{{ bi('加载网易云收藏中...', 'Loading NetEase liked songs...') }}</div>
          </div>
        </div>

        <div v-else-if="neteaseError && neteaseError.includes('Cookie')" class="empty-state">
          <div class="w-16 h-16 bg-red-50 rounded-2xl flex items-center justify-center mb-5 text-red-500 border border-red-200">
            <Disc3 :size="30" />
          </div>
          <div class="text-gray-900 text-lg font-semibold mb-1.5">{{ bi('尚未登录你的个人网易云音乐账号', 'Personal NetEase Account Not Connected') }}</div>
          <div class="text-sm text-gray-500 mb-4 max-w-md">
            {{ bi('每位用户可在当前浏览器独立扫码或粘贴自己的网易云 Cookie，查看你自己的红心歌曲（与服务器共用播歌账号完全分开）。', 'Sign in with your own NetEase account in this browser to browse your personal liked songs—completely separate from the shared server playback account.') }}
          </div>
          <button
            type="button"
            class="btn-primary text-sm"
            @click="openPersonalLogin('netease')"
          >
            {{ bi('登录我的网易云账号', 'Sign In to My NetEase Account') }}
          </button>
        </div>

        <div v-else-if="neteaseError" class="bg-red-50 border border-red-200 rounded-xl p-4 text-center max-w-lg mx-auto my-8">
          <div class="flex items-center justify-center gap-2 text-red-800 font-medium mb-1">
            <AlertCircle :size="18" />
            {{ bi('加载失败', 'Failed to load') }}
          </div>
          <div class="text-red-600 text-sm">{{ neteaseError }}</div>
          <div class="mt-3 flex items-center justify-center gap-2">
            <button type="button" class="btn-secondary text-xs" @click="loadNetease(true)">{{ bi('重试', 'Retry') }}</button>
            <button
              type="button"
              class="btn-primary text-xs"
              @click="openPersonalLogin('netease')"
            >
              {{ bi('切换 / 重新登录我的网易云账号', 'Sign In to My NetEase Account') }}
            </button>
          </div>
        </div>

        <div v-else-if="neteaseLikes && (!neteaseLikes.songs || neteaseLikes.songs.length === 0)" class="empty-state">
          <div class="w-16 h-16 bg-blue-50 rounded-2xl flex items-center justify-center mb-5 text-blue-600 border border-blue-200">
            <Heart :size="30" />
          </div>
          <div class="text-gray-900 text-lg font-semibold mb-1.5">{{ bi('暂无收藏歌曲', 'No liked songs yet') }}</div>
          <div class="text-sm text-gray-500">{{ bi('去搜索页面发现更多音乐吧', 'Head to Search to discover more music') }}</div>
        </div>

        <div v-else-if="neteaseLikes?.songs && visibleNeteaseSongs.length === 0" class="empty-state">
          <div class="w-16 h-16 bg-gray-100 rounded-2xl flex items-center justify-center mb-5 text-gray-400">
            <Search :size="30" />
          </div>
          <div class="text-gray-900 text-lg font-semibold mb-1.5">{{ bi('没有找到匹配的收藏歌曲', 'No matching liked songs') }}</div>
          <div class="text-sm text-gray-500">{{ bi('换个关键词试试', 'Try a different keyword') }}</div>
        </div>

        <div v-else-if="neteaseLikes?.songs" class="max-w-6xl mx-auto space-y-4 fade-in">
          <div class="music-list-card bg-white rounded-2xl border border-gray-200 shadow-sm overflow-hidden">
            <div class="music-list-head hidden lg:grid music-grid-std px-4 py-3 text-xs font-medium border-b border-gray-100 whitespace-nowrap">
              <span class="text-center">#</span>
              <span>{{ bi('标题', 'Title') }}</span>
              <span>{{ bi('歌手', 'Artist') }}</span>
              <span>{{ bi('专辑', 'Album') }}</span>
              <span class="text-right">{{ bi('时长', 'Duration') }}</span>
              <span class="text-right">{{ bi('操作', 'Actions') }}</span>
            </div>

            <div class="divide-y divide-gray-100">
              <div
                v-for="(song, index) in visibleNeteaseSongs"
                :key="song.id"
                class="grid music-grid-std group px-4 py-2.5 music-list-row"
              >
                <div class="music-list-index hidden lg:block text-center text-xs text-gray-400 font-mono tabular-nums font-medium">
                  {{ Number(index) + 1 }}
                </div>

                <div class="flex items-center gap-3 min-w-0">
                  <div class="w-10 h-10 rounded-lg overflow-hidden flex-shrink-0 relative group/cover shadow-sm">
                    <img
                      v-if="song.al?.picUrl"
                      referrerpolicy="no-referrer"
                      :src="playlistCoverUrl(song.al.picUrl, '100y100')"
                      :alt="song.name"
                      class="w-full h-full object-cover"
                    />
                    <div v-else class="theme-accent-gradient w-full h-full flex items-center justify-center">
                      <Music :size="16" class="opacity-80" />
                    </div>
                    <div
                      class="absolute inset-0 bg-black/35 opacity-0 group-hover/cover:opacity-100 flex items-center justify-center transition-all cursor-pointer backdrop-blur-[1px]"
                      @click="playNeteaseTrack(song, true)"
                    >
                      <Play :size="16" class="text-white drop-shadow-md" fill="currentColor" />
                    </div>
                  </div>

                  <div class="min-w-0 flex-1">
                    <div class="music-list-title font-semibold text-gray-900 truncate text-sm transition-colors" :title="song.name">
                      {{ song.name }}
                    </div>
                    <div class="text-xs text-gray-500 lg:hidden truncate mt-0.5">
                      {{ getSongArtist(song) }}
                    </div>
                  </div>
                </div>

                <div class="hidden lg:block text-[13px] text-gray-600 truncate" :title="getSongArtist(song)">
                  {{ getSongArtist(song) }}
                </div>

                <div class="hidden lg:block text-[13px] text-gray-500 truncate" :title="getSongAlbum(song)">
                  {{ getSongAlbum(song) || '—' }}
                </div>

                <div class="hidden lg:block text-right text-xs text-gray-400 font-mono tabular-nums whitespace-nowrap">
                  {{ formatDuration(song.dt) }}
                </div>

                <div class="flex items-center justify-end gap-1">
                  <QueueActionButton
                    kind="queue"
                    :state="actionFeedback.stateOf(`ne:${song?.id ?? song?.name}:queue`)"
                    :title="bi('添加到队列', 'Add to queue')"
                    :done-title="bi('已加入队列', 'Added to queue')"
                    @click="playNeteaseTrack(song, false)"
                  />

                  <QueueActionButton
                    kind="play"
                    :state="actionFeedback.stateOf(`ne:${song?.id ?? song?.name}:play`)"
                    :title="bi('立即播放', 'Play now')"
                    :done-title="bi('已开始播放', 'Playing')"
                    @click="playNeteaseTrack(song, true)"
                  />

                  <button
                    type="button"
                    @click="toggleLocalFavoriteSong(song, 'netease')"
                    :class="[
                      'music-list-action',
                      isLocalFavoriteSong(song, 'netease') ? 'music-list-action--liked' : ''
                    ]"
                    :title="isLocalFavoriteSong(song, 'netease') ? bi('取消本地收藏', 'Remove bookmark') : bi('本地收藏', 'Bookmark locally')"
                  >
                    <Heart :size="16" :fill="isLocalFavoriteSong(song, 'netease') ? 'currentColor' : 'none'" />
                  </button>
                </div>
              </div>
            </div>
          </div>

          <div class="flex items-center justify-center py-4">
            <div v-if="hasMoreNetease" class="flex items-center gap-2 text-xs text-gray-400">
              <RefreshCw :size="14" :class="{ 'animate-spin': loadingMore }" />
              <span>{{ loadingMore ? bi('正在加载更多...', 'Loading more...') : bi('继续下拉加载更多', 'Scroll down to load more') }}</span>
            </div>
            <div v-else class="text-xs text-gray-400">
              {{ bi(`已加载全部（${neteaseLikes?.total ?? neteaseSongList.length}）`, `All loaded (${neteaseLikes?.total ?? neteaseSongList.length})`) }}
            </div>
          </div>
        </div>
        </template>
      </template>

      <!-- ==================== QQ MUSIC TAB ==================== -->
      <template v-else-if="activePlatform === 'qqmusic'">
        <div v-if="qqLoading && !qqData" class="h-64 flex items-center justify-center">
          <div class="flex flex-col items-center gap-3">
            <div class="animate-spin rounded-full h-8 w-8 border-2 border-emerald-500 border-t-transparent"></div>
            <div class="text-sm text-gray-500 font-medium">{{ bi('加载 QQ 音乐收藏与歌单中...', 'Loading QQ Music library...') }}</div>
          </div>
        </div>

        <div v-else-if="qqError" class="bg-red-50 border border-red-200 rounded-xl p-5 text-center max-w-lg mx-auto my-8">
          <div class="flex items-center justify-center gap-2 text-red-800 font-medium mb-1">
            <AlertCircle :size="18" />
            {{ bi('加载 QQ 音乐失败', 'Failed to load QQ Music') }}
          </div>
          <div class="text-red-600 text-sm mb-3">{{ qqError }}</div>
          <div class="flex items-center justify-center gap-2">
            <button type="button" class="btn-secondary text-xs" @click="loadQqLikes(true)">{{ bi('重试', 'Retry') }}</button>
            <button type="button" class="btn-primary text-xs" @click="openPersonalLogin('qqmusic')">
              {{ bi('重新登录我的 QQ 音乐账号', 'Sign In to My QQ Music') }}
            </button>
          </div>
        </div>

        <div v-else-if="qqData && !qqData.logged_in" class="empty-state">
          <div class="w-16 h-16 bg-emerald-50 rounded-2xl flex items-center justify-center mb-5 text-emerald-600 border border-emerald-200">
            <Music :size="30" />
          </div>
          <div class="text-gray-900 text-lg font-semibold mb-1.5">{{ bi('尚未登录你的个人 QQ 音乐账号', 'Personal QQ Music Account Not Connected') }}</div>
          <div class="text-sm text-gray-500 mb-4 max-w-md">
            {{ bi('每位用户可在当前浏览器独立扫码或粘贴自己的 QQ 音乐 Cookie，查看你自己的「我喜欢」与歌单（与服务器共用播歌 VIP 账号完全分开）。', 'Sign in with your own QQ Music account in this browser to browse your personal liked songs and playlists—completely separate from the shared server playback account.') }}
          </div>
          <button type="button" class="btn-primary text-sm" @click="openPersonalLogin('qqmusic')">
            {{ bi('登录我的 QQ 音乐账号', 'Sign In to My QQ Music') }}
          </button>
        </div>

        <!-- QQ Liked Songs -->
        <div v-else-if="qqSubTab === 'songs'" class="max-w-6xl mx-auto space-y-4 fade-in">
          <div
            v-if="qqLikedPlaylistSummary && qqSongList.length > 0"
            class="bg-white rounded-2xl border border-gray-200 px-4 py-3 flex flex-wrap items-center justify-between gap-3 shadow-sm"
          >
            <div class="flex items-center gap-3 min-w-0">
              <span class="inline-flex items-center gap-1 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200 px-2.5 py-0.5 text-xs font-semibold">
                {{ bi('QQ音乐 · 我喜欢', 'QQ Music · Liked') }}
              </span>
              <span class="text-xs text-gray-500 truncate">
                {{ qqData?.nickname ? `${qqData.nickname} · ` : '' }}{{ bi(`共 ${qqData?.total || qqSongList.length} 首`, `${qqData?.total || qqSongList.length} tracks`) }}
              </span>
            </div>
            <div class="flex flex-wrap items-center gap-2">
              <QueueActionButton
                kind="play"
                filled
                unstyled
                :size="14"
                class="btn-primary text-xs py-1.5 px-3"
                :state="actionFeedback.stateOf(`qq:${qqLikedPlaylistSummary.id}:play`)"
                @click="enqueueQqPlaylist(qqLikedPlaylistSummary, true)"
              >
                <span>{{ bi('播放全部', 'Play All') }}</span>
                <template #done-label>{{ bi('已加入并播放', 'Started') }}</template>
              </QueueActionButton>
              <QueueActionButton
                kind="queue-all"
                unstyled
                :size="14"
                class="btn-secondary text-xs py-1.5 px-3"
                :state="actionFeedback.stateOf(`qq:${qqLikedPlaylistSummary.id}:queue`)"
                @click="enqueueQqPlaylist(qqLikedPlaylistSummary, false)"
              >
                <span>{{ bi('全部加入队列', 'Queue All') }}</span>
                <template #done-label>{{ bi('已全部加入', 'Queued') }}</template>
              </QueueActionButton>
              <button
                type="button"
                class="btn-secondary text-xs py-1.5 px-3"
                :class="isBookmarkedCollection(toQqPlaylistBookmark(qqLikedPlaylistSummary)) ? 'text-pink-600 border-pink-200 bg-pink-50' : ''"
                @click="toggleBookmarkCollection(toQqPlaylistBookmark(qqLikedPlaylistSummary))"
              >
                <Heart :size="14" :fill="isBookmarkedCollection(toQqPlaylistBookmark(qqLikedPlaylistSummary)) ? 'currentColor' : 'none'" />
                {{ isBookmarkedCollection(toQqPlaylistBookmark(qqLikedPlaylistSummary)) ? bi('已本地收藏', 'Bookmarked') : bi('收藏到歌单', 'Bookmark Playlist') }}
              </button>
            </div>
          </div>

          <div v-if="qqSongList.length === 0" class="empty-state">
            <div class="w-16 h-16 bg-emerald-50 rounded-2xl flex items-center justify-center mb-5 text-emerald-600 border border-emerald-200">
              <Heart :size="30" />
            </div>
            <div class="text-gray-900 text-lg font-semibold mb-1.5">{{ bi('QQ 音乐「我喜欢」暂无歌曲', 'No QQ Music liked songs found') }}</div>
            <div class="text-sm text-gray-500">{{ bi('可以切换到「我的歌单」查看自建与收藏歌单', 'Switch to Playlists to view your created and saved playlists') }}</div>
          </div>

          <div v-else-if="visibleQqSongs.length === 0" class="empty-state">
            <div class="w-16 h-16 bg-gray-100 rounded-2xl flex items-center justify-center mb-5 text-gray-400">
              <Search :size="30" />
            </div>
            <div class="text-gray-900 text-lg font-semibold mb-1.5">{{ bi('没有找到匹配的 QQ 音乐歌曲', 'No matching QQ Music songs') }}</div>
            <div class="text-sm text-gray-500">{{ bi('换个关键词试试', 'Try a different keyword') }}</div>
          </div>

          <template v-else>
            <div class="music-list-card bg-white rounded-2xl border border-gray-200 shadow-sm overflow-hidden">
              <div class="music-list-head hidden lg:grid music-grid-std px-4 py-3 text-xs font-medium border-b border-gray-100 whitespace-nowrap">
                <span class="text-center">#</span>
                <span>{{ bi('标题', 'Title') }}</span>
                <span>{{ bi('歌手', 'Artist') }}</span>
                <span>{{ bi('专辑', 'Album') }}</span>
                <span class="text-right">{{ bi('时长', 'Duration') }}</span>
                <span class="text-right">{{ bi('操作', 'Actions') }}</span>
              </div>

              <div class="divide-y divide-gray-100">
                <div
                  v-for="(song, index) in visibleQqSongs"
                  :key="song.song_mid || song.id || index"
                  class="grid music-grid-std group px-4 py-2.5 music-list-row"
                >
                  <div class="music-list-index hidden lg:block text-center text-xs text-gray-400 font-mono tabular-nums font-medium">
                    {{ Number(index) + 1 }}
                  </div>

                  <div class="flex items-center gap-3 min-w-0">
                    <div class="w-10 h-10 rounded-lg overflow-hidden flex-shrink-0 relative group/cover shadow-sm bg-gray-100">
                      <img
                        v-if="artworkUrl(song.artwork_url || song.al?.picUrl)"
                        referrerpolicy="no-referrer"
                        :src="artworkUrl(song.artwork_url || song.al?.picUrl)"
                        :alt="song.name"
                        class="w-full h-full object-cover"
                      />
                      <div v-else class="theme-accent-gradient w-full h-full flex items-center justify-center">
                        <Music :size="16" class="opacity-80" />
                      </div>
                      <div
                        class="absolute inset-0 bg-black/35 opacity-0 group-hover/cover:opacity-100 flex items-center justify-center transition-all cursor-pointer backdrop-blur-[1px]"
                        @click="playQqTrack(song, true)"
                      >
                        <Play :size="16" class="text-white drop-shadow-md" fill="currentColor" />
                      </div>
                    </div>

                    <div class="min-w-0 flex-1">
                      <div class="music-list-title font-semibold text-gray-900 truncate text-sm transition-colors" :title="song.name">
                        {{ song.name }}
                      </div>
                      <div class="text-xs text-gray-500 lg:hidden truncate mt-0.5">
                        {{ getSongArtist(song) }}
                      </div>
                    </div>
                  </div>

                  <div class="hidden lg:block text-[13px] text-gray-600 truncate" :title="getSongArtist(song)">
                    {{ getSongArtist(song) || '—' }}
                  </div>

                  <div class="hidden lg:block text-[13px] text-gray-500 truncate" :title="getSongAlbum(song)">
                    {{ getSongAlbum(song) || '—' }}
                  </div>

                  <div class="hidden lg:block text-right text-xs text-gray-400 font-mono tabular-nums whitespace-nowrap">
                    {{ formatDuration(song.dt) }}
                  </div>

                  <div class="flex items-center justify-end gap-1">
                    <QueueActionButton
                      kind="queue"
                      :state="actionFeedback.stateOf(`qqsong:${String(song?.song_mid || song?.songmid || song?.mid || '').trim() || song?.id || song?.name}:queue`)"
                      :title="bi('添加到队列', 'Add to queue')"
                      :done-title="bi('已加入队列', 'Added to queue')"
                      @click="playQqTrack(song, false)"
                    />

                    <QueueActionButton
                      kind="play"
                      :state="actionFeedback.stateOf(`qqsong:${String(song?.song_mid || song?.songmid || song?.mid || '').trim() || song?.id || song?.name}:play`)"
                      :title="bi('立即播放', 'Play now')"
                      :done-title="bi('已开始播放', 'Playing')"
                      @click="playQqTrack(song, true)"
                    />

                    <button
                      type="button"
                      @click="toggleLocalFavoriteSong(song, 'qqmusic')"
                      :class="[
                        'music-list-action',
                        isLocalFavoriteSong(song, 'qqmusic') ? 'music-list-action--liked' : ''
                      ]"
                      :title="isLocalFavoriteSong(song, 'qqmusic') ? bi('取消本地收藏', 'Remove bookmark') : bi('本地收藏', 'Bookmark locally')"
                    >
                      <Heart :size="16" :fill="isLocalFavoriteSong(song, 'qqmusic') ? 'currentColor' : 'none'" />
                    </button>
                  </div>
                </div>
              </div>
            </div>

            <div class="flex items-center justify-center py-4">
              <div v-if="hasMoreQq" class="flex items-center gap-2 text-xs text-gray-400">
                <RefreshCw :size="14" :class="{ 'animate-spin': loadingMore }" />
                <span>{{ loadingMore ? bi('正在加载更多...', 'Loading more...') : bi('继续下拉加载更多', 'Scroll down to load more') }}</span>
              </div>
              <div v-else class="text-xs text-gray-400">
                {{ bi(`已加载全部（${qqData?.total ?? qqSongList.length}）`, `All loaded (${qqData?.total ?? qqSongList.length})`) }}
              </div>
            </div>
          </template>
        </div>

        <!-- QQ User Playlists Grid -->
        <div v-else class="max-w-6xl mx-auto fade-in">
          <div v-if="filteredQqPlaylists.length === 0" class="empty-state">
            <div class="w-16 h-16 bg-emerald-50 rounded-2xl flex items-center justify-center mb-5 text-emerald-600 border border-emerald-200">
              <ListMusic :size="30" />
            </div>
            <div class="text-gray-900 text-lg font-semibold mb-1.5">{{ bi('暂无 QQ 音乐歌单', 'No QQ Music playlists found') }}</div>
            <div class="text-sm text-gray-500">{{ searchQuery ? bi('换个关键词试试', 'Try another keyword') : bi('你的自建与收藏歌单会显示在这里', 'Your created and saved playlists will appear here') }}</div>
          </div>

          <div v-else class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-4 sm:gap-5">
            <div
              v-for="pl in filteredQqPlaylists"
              :key="pl.id"
              class="group flex flex-col gap-2.5 bg-white rounded-2xl border border-gray-200 p-3 shadow-sm hover:shadow-md transition-all"
            >
              <div
                class="relative aspect-square rounded-xl overflow-hidden bg-gray-100 cursor-pointer"
                @click="openCollectionDetail(toQqPlaylistBookmark(pl))"
              >
                <img
                  v-if="artworkUrl(pl.coverImgUrl)"
                  referrerpolicy="no-referrer"
                  :src="artworkUrl(pl.coverImgUrl)"
                  :alt="pl.name"
                  class="w-full h-full object-cover transition-transform duration-500 group-hover:scale-105"
                />
                <div v-else class="theme-accent-gradient w-full h-full flex items-center justify-center">
                  <Heart v-if="pl.is_liked" :size="32" class="opacity-85" />
                  <ListMusic v-else :size="32" class="opacity-85" />
                </div>
                <span
                  class="absolute top-2 left-2 rounded-md px-1.5 py-0.5 text-[10px] font-semibold backdrop-blur-md"
                  :class="pl.category === 'collected' ? 'bg-black/60 text-white' : 'bg-emerald-600/85 text-white'"
                >
                  {{ pl.is_liked ? bi('我喜欢', 'Liked') : pl.category === 'collected' ? bi('收藏', 'Saved') : bi('自建', 'Created') }}
                </span>
                <span
                  v-if="pl.trackCount"
                  class="absolute bottom-2 right-2 rounded-md bg-black/60 text-white px-1.5 py-0.5 text-[10px] font-medium backdrop-blur-md tabular-nums"
                >
                  {{ bi(`${pl.trackCount} 首`, `${pl.trackCount}`) }}
                </span>
              </div>

              <div class="min-w-0 flex-1">
                <h3
                  class="font-semibold text-gray-900 text-sm line-clamp-2 leading-snug group-hover:text-blue-600 transition-colors cursor-pointer"
                  :title="pl.name"
                  @click="openCollectionDetail(toQqPlaylistBookmark(pl))"
                >
                  {{ pl.name }}
                </h3>
                <p v-if="pl.creator?.nickname" class="text-xs text-gray-500 truncate mt-0.5">
                  {{ pl.creator.nickname }}
                </p>
              </div>

              <div class="flex items-center gap-1.5 pt-0.5">
                <button
                  type="button"
                  class="btn-secondary text-xs py-1 px-2 flex-1 justify-center"
                  @click="openCollectionDetail(toQqPlaylistBookmark(pl))"
                >
                  {{ bi('查看', 'View') }}
                </button>
                <QueueActionButton
                  kind="queue-all"
                  unstyled
                  :size="14"
                  class="btn-secondary text-xs py-1 px-2"
                  :state="actionFeedback.stateOf(`qq:${pl.id}:queue`)"
                  :title="bi('全部加入队列', 'Queue all')"
                  :done-title="bi('已加入队列', 'Queued')"
                  @click="enqueueQqPlaylist(pl, false)"
                />
                <button
                  type="button"
                  class="btn-secondary text-xs py-1 px-2"
                  :class="isBookmarkedCollection(toQqPlaylistBookmark(pl)) ? 'text-pink-600 border-pink-200 bg-pink-50' : ''"
                  :title="isBookmarkedCollection(toQqPlaylistBookmark(pl)) ? bi('取消本地收藏', 'Remove bookmark') : bi('加入本地收藏', 'Bookmark locally')"
                  @click="toggleBookmarkCollection(toQqPlaylistBookmark(pl))"
                >
                  <Heart :size="14" :fill="isBookmarkedCollection(toQqPlaylistBookmark(pl)) ? 'currentColor' : 'none'" />
                </button>
              </div>
            </div>
          </div>
        </div>
      </template>

      <!-- ==================== BILIBILI TAB ==================== -->
      <template v-else>
        <div class="max-w-6xl mx-auto space-y-5 fade-in">
          <!-- UID / Link Quick Loader -->
          <div class="bg-white rounded-2xl border border-gray-200 p-4 shadow-sm space-y-3">
            <div class="flex flex-col lg:flex-row gap-2.5">
              <div class="flex items-center gap-2 flex-1 min-w-0">
                <input
                  v-model="biliUidInput"
                  type="text"
                  :placeholder="bi('输入 B 站 UID 加载公开收藏夹/合集（留空则读取已登录账号）', 'Enter Bilibili UID (leave blank to use signed-in account)')"
                  class="flex-1 min-w-0 px-3 py-1.5 bg-gray-100 border border-transparent focus:bg-white focus:border-blue-500 rounded-lg text-xs sm:text-sm outline-none transition-all"
                  @keyup.enter="submitBiliUid"
                />
                <button
                  type="button"
                  class="btn-secondary text-xs py-1.5 px-3 shrink-0"
                  :disabled="biliLoading"
                  @click="submitBiliUid"
                >
                  {{ bi('加载 UID', 'Load UID') }}
                </button>
              </div>

              <div class="flex items-center gap-2 flex-1 min-w-0">
                <div class="relative flex-1 min-w-0">
                  <Link2 :size="14" class="absolute left-2.5 top-1/2 -translate-y-1/2 text-gray-400" />
                  <input
                    v-model="biliUrlInput"
                    type="text"
                    :placeholder="bi('粘贴任意 B 站收藏夹 / 合集 / 多P 链接直接识别或收藏...', 'Paste any Bilibili folder / series / multi-P URL...')"
                    class="w-full pl-8 pr-3 py-1.5 bg-gray-100 border border-transparent focus:bg-white focus:border-pink-400 rounded-lg text-xs sm:text-sm outline-none transition-all"
                    @keyup.enter="resolveBiliUrlInput"
                  />
                </div>
                <button
                  type="button"
                  class="btn-secondary text-xs py-1.5 px-3 shrink-0"
                  :disabled="biliUrlBusy || !biliUrlInput.trim()"
                  @click="resolveBiliUrlInput"
                >
                  {{ biliUrlBusy ? bi('识别中...', 'Resolving...') : bi('识别链接', 'Resolve') }}
                </button>
              </div>
            </div>

            <!-- Resolved Preview Card -->
            <div
              v-if="biliResolvedPreview"
              class="rounded-xl border border-pink-200 bg-pink-50/50 p-3 flex flex-wrap items-center justify-between gap-3"
            >
              <div class="flex items-center gap-3 min-w-0 flex-1">
                <div class="w-16 h-10 rounded-lg overflow-hidden bg-gray-100 shrink-0">
                  <img
                    v-if="artworkUrl(biliResolvedPreview.cover)"
                    referrerpolicy="no-referrer"
                    :src="artworkUrl(biliResolvedPreview.cover)"
                    :alt="biliResolvedPreview.title"
                    class="w-full h-full object-cover"
                  />
                  <div v-else class="theme-accent-gradient w-full h-full flex items-center justify-center">
                    <Tv :size="16" class="opacity-85" />
                  </div>
                </div>
                <div class="min-w-0 flex-1">
                  <div class="flex items-center gap-1.5 min-w-0">
                    <span class="shrink-0 rounded bg-pink-600 text-white px-1.5 py-0.5 text-[10px] font-semibold">
                      {{ biliResolvedPreview.kind === 'season' ? bi('合集', 'Series') : biliResolvedPreview.kind === 'pages' ? bi('多P', 'Multi-P') : bi('收藏夹', 'Folder') }}
                    </span>
                    <span class="font-semibold text-sm text-gray-900 truncate">{{ biliResolvedPreview.title }}</span>
                  </div>
                  <div class="text-xs text-gray-500 mt-0.5 truncate">
                    {{ biliResolvedPreview.creator ? `${biliResolvedPreview.creator} · ` : '' }}{{ bi(`共 ${biliResolvedPreview.total} 条`, `${biliResolvedPreview.total} items`) }}
                  </div>
                </div>
              </div>
              <div class="flex items-center gap-1.5 shrink-0">
                <button
                  type="button"
                  class="btn-secondary text-xs py-1 px-2.5"
                  @click="openCollectionDetail(toBiliCollectionBookmark(biliResolvedPreview))"
                >
                  {{ bi('查看', 'View') }}
                </button>
                <QueueActionButton
                  kind="queue-all"
                  unstyled
                  :size="14"
                  class="btn-primary text-xs py-1 px-2.5"
                  :state="actionFeedback.stateOf(`bili:${biliResolvedPreview.kind}:${biliResolvedPreview.id}:queue`)"
                  @click="enqueueBiliCollection(biliResolvedPreview, false)"
                >
                  <span>{{ bi('全部加入', 'Queue All') }}</span>
                  <template #done-label>{{ bi('已加入', 'Queued') }}</template>
                </QueueActionButton>
                <button
                  type="button"
                  class="btn-secondary text-xs py-1 px-2.5"
                  :class="isBookmarkedCollection(toBiliCollectionBookmark(biliResolvedPreview)) ? 'text-pink-600 border-pink-200 bg-white' : ''"
                  @click="toggleBookmarkCollection(toBiliCollectionBookmark(biliResolvedPreview))"
                >
                  <Heart :size="14" :fill="isBookmarkedCollection(toBiliCollectionBookmark(biliResolvedPreview)) ? 'currentColor' : 'none'" />
                  {{ isBookmarkedCollection(toBiliCollectionBookmark(biliResolvedPreview)) ? bi('已收藏', 'Saved') : bi('本地收藏', 'Bookmark') }}
                </button>
              </div>
            </div>
          </div>

          <!-- Bilibili Filter Pills + Account Info -->
          <div
            v-if="biliAllCollections.length > 0"
            class="flex flex-wrap items-center justify-between gap-2"
          >
            <div class="theme-filter-group inline-flex flex-wrap rounded-xl p-1">
              <button
                type="button"
                class="rounded-lg px-2.5 py-1 text-xs font-medium transition-all"
                :class="biliFilter === 'all' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
                @click="biliFilter = 'all'"
              >
                {{ bi('全部', 'All') }} {{ biliAllCollections.length }}
              </button>
              <button
                type="button"
                class="rounded-lg px-2.5 py-1 text-xs font-medium transition-all"
                :class="biliFilter === 'created' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
                @click="biliFilter = 'created'"
              >
                {{ bi('创建的收藏夹', 'Created Folders') }} {{ biliCreatedCount }}
              </button>
              <button
                type="button"
                class="rounded-lg px-2.5 py-1 text-xs font-medium transition-all"
                :class="biliFilter === 'collected_fav' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
                @click="biliFilter = 'collected_fav'"
              >
                {{ bi('收藏的收藏夹', 'Saved Folders') }} {{ biliCollectedFavCount }}
              </button>
              <button
                type="button"
                class="rounded-lg px-2.5 py-1 text-xs font-medium transition-all"
                :class="biliFilter === 'collected_season' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
                @click="biliFilter = 'collected_season'"
              >
                {{ bi('收藏的合集', 'Saved Series') }} {{ biliCollectedSeasonCount }}
              </button>
            </div>

            <span v-if="biliData?.mid" class="text-xs text-gray-500">
              {{ biliData.uname ? `${biliData.uname} (` : '' }}UID {{ biliData.mid }}{{ biliData.uname ? ')' : '' }}
            </span>
          </div>

          <div v-if="biliLoading && !biliData" class="h-56 flex items-center justify-center">
            <div class="flex flex-col items-center gap-3">
              <div class="animate-spin rounded-full h-8 w-8 border-2 border-pink-500 border-t-transparent"></div>
              <div class="text-sm text-gray-500 font-medium">{{ bi('加载 B 站收藏夹与合集中...', 'Loading Bilibili folders & series...') }}</div>
            </div>
          </div>

          <div v-else-if="biliError" class="bg-red-50 border border-red-200 rounded-xl p-5 text-center max-w-lg mx-auto">
            <div class="flex items-center justify-center gap-2 text-red-800 font-medium mb-1">
              <AlertCircle :size="18" />
              {{ bi('加载 B 站收藏失败', 'Failed to load Bilibili collections') }}
            </div>
            <div class="text-red-600 text-sm mb-3">{{ biliError }}</div>
            <button type="button" class="btn-secondary text-xs" @click="loadBiliCollections(true)">{{ bi('重试', 'Retry') }}</button>
          </div>

          <div v-else-if="biliData && !biliData.mid" class="empty-state">
            <div class="w-16 h-16 bg-pink-50 rounded-2xl flex items-center justify-center mb-5 text-pink-600 border border-pink-200">
              <FolderHeart :size="30" />
            </div>
            <div class="text-gray-900 text-lg font-semibold mb-1.5">{{ bi('尚未登录你的个人 B 站账号', 'Personal Bilibili Account Not Connected') }}</div>
            <div class="text-sm text-gray-500 mb-4 max-w-md">
              {{ bi('每位用户可在当前浏览器独立扫码登录自己的 B 站账号（含私密收藏夹，不影响服务器共用账号）；也可直接在上方输入任意公开 B 站 UID 或粘贴链接。', 'Sign in with your own Bilibili account in this browser to browse your personal folders & series (including private ones), or enter any public UID / URL above.') }}
            </div>
            <button type="button" class="btn-primary text-sm" @click="openPersonalLogin('bilibili')">
              {{ bi('登录我的 B 站账号', 'Sign In to My Bilibili') }}
            </button>
          </div>

          <div v-else-if="filteredBiliCollections.length === 0" class="empty-state">
            <div class="w-16 h-16 bg-gray-100 rounded-2xl flex items-center justify-center mb-5 text-gray-400">
              <FolderHeart :size="30" />
            </div>
            <div class="text-gray-900 text-lg font-semibold mb-1.5">{{ bi('暂无匹配的 B 站收藏夹或合集', 'No Bilibili folders or series found') }}</div>
            <div class="text-sm text-gray-500">{{ searchQuery ? bi('换个关键词或切换分类试试', 'Try another keyword or category') : bi('请确认该账号的收藏夹已设为公开或已登录本人账号', 'Make sure folders are public or sign in with the account owner') }}</div>
          </div>

          <div v-else class="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4 sm:gap-5">
            <div
              v-for="col in filteredBiliCollections"
              :key="`${col.category}:${col.kind}:${col.id}`"
              class="group flex flex-col gap-2.5 bg-white rounded-2xl border border-gray-200 p-3 shadow-sm hover:shadow-md transition-all"
            >
              <div
                class="relative aspect-[16/10] rounded-xl overflow-hidden bg-gray-100 cursor-pointer"
                @click="openCollectionDetail(toBiliCollectionBookmark(col))"
              >
                <img
                  v-if="artworkUrl(col.cover)"
                  referrerpolicy="no-referrer"
                  :src="artworkUrl(col.cover)"
                  :alt="col.title"
                  class="w-full h-full object-cover transition-transform duration-500 group-hover:scale-105"
                />
                <div v-else class="theme-accent-gradient w-full h-full flex items-center justify-center">
                  <Tv :size="28" class="opacity-85" />
                </div>
                <span
                  class="absolute top-2 left-2 rounded-md px-1.5 py-0.5 text-[10px] font-semibold backdrop-blur-md text-white"
                  :class="col.kind === 'season' ? 'bg-purple-600/85' : 'bg-pink-600/85'"
                >
                  {{ col.kind === 'season' ? bi('B站合集', 'Series') : col.category === 'created' ? bi('自建收藏夹', 'My Folder') : bi('收藏夹', 'Folder') }}
                </span>
                <span
                  v-if="col.media_count > 0"
                  class="absolute bottom-2 right-2 rounded-md bg-black/60 text-white px-1.5 py-0.5 text-[10px] font-medium backdrop-blur-md tabular-nums"
                >
                  {{ bi(`${col.media_count} 个视频`, `${col.media_count}`) }}
                </span>
              </div>

              <div class="min-w-0 flex-1">
                <h3
                  class="font-semibold text-gray-900 text-sm line-clamp-2 leading-snug group-hover:text-blue-600 transition-colors cursor-pointer"
                  :title="col.title"
                  @click="openCollectionDetail(toBiliCollectionBookmark(col))"
                >
                  {{ col.title }}
                </h3>
                <p v-if="col.creator" class="text-xs text-gray-500 truncate mt-0.5">
                  {{ col.creator }}
                </p>
              </div>

              <div class="flex items-center gap-1.5 pt-0.5">
                <button
                  type="button"
                  class="btn-secondary text-xs py-1 px-2 flex-1 justify-center"
                  @click="openCollectionDetail(toBiliCollectionBookmark(col))"
                >
                  {{ bi('查看', 'View') }}
                </button>
                <a
                  v-if="col.url"
                  :href="col.url"
                  target="_blank"
                  rel="noreferrer noopener"
                  class="btn-secondary text-xs py-1 px-2"
                  :title="bi('打开原页面', 'Open original page')"
                >
                  <ExternalLink :size="14" />
                </a>
                <QueueActionButton
                  kind="queue-all"
                  unstyled
                  :size="14"
                  class="btn-secondary text-xs py-1 px-2"
                  :state="actionFeedback.stateOf(`bili:${col.kind}:${col.id}:queue`)"
                  :title="bi('全部加入队列', 'Queue all')"
                  :done-title="bi('已加入队列', 'Queued')"
                  @click="enqueueBiliCollection(col, false)"
                />
                <button
                  type="button"
                  class="btn-secondary text-xs py-1 px-2"
                  :class="isBookmarkedCollection(toBiliCollectionBookmark(col)) ? 'text-pink-600 border-pink-200 bg-pink-50' : ''"
                  :title="isBookmarkedCollection(toBiliCollectionBookmark(col)) ? bi('取消本地收藏', 'Remove bookmark') : bi('加入本地收藏', 'Bookmark locally')"
                  @click="toggleBookmarkCollection(toBiliCollectionBookmark(col))"
                >
                  <Heart :size="14" :fill="isBookmarkedCollection(toBiliCollectionBookmark(col)) ? 'currentColor' : 'none'" />
                </button>
              </div>
            </div>
          </div>
        </div>
      </template>
    </div>
  </div>
  <FloatingErrorToast :message="actionError" />
  <FloatingToast :message="actionNotice" type="success" @close="actionNotice = ''" />
  <PersonalAccountModal
    :open="personalLoginOpen"
    :initial-platform="personalLoginPlatform"
    :enabled-sources="enabledSources"
    @close="personalLoginOpen = false"
    @updated="onPersonalAccountUpdated"
  />
</template>

<script setup lang="ts">
import { artworkUrl } from '../utils/artwork'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { apiGet, apiPost } from '../api'
import LyricsDisplay from '../components/LyricsDisplay.vue'
import GradientCanvas from '../components/GradientCanvas.vue'
import CanvasTransport from '../components/CanvasTransport.vue'
import CanvasStudioPanel from '../components/CanvasStudioPanel.vue'
import AudioEffectsCard from '../components/AudioEffectsCard.vue'
import VinylTurntable from '../components/VinylTurntable.vue'
import CassetteDeck from '../components/CassetteDeck.vue'
import FloatingErrorToast from '../components/FloatingErrorToast.vue'
import { useTransientMessage } from '../composables/useTransientMessage'
import { emitActionFeedback } from '../composables/useActionFeedback'
import { buildTrackFavoritePayload, isFavoriteSong, parseTrackRef, toggleFavoriteSong } from '../utils/favorites'
import { useI18n } from '../i18n'
import { hostStorageKey } from '../hostRuntime'
import {
  applyCoverSync,
  applyPlayerLayout,
  applyPlayerSkin,
  getCurrentCoverSync,
  getCurrentPlayerLayout,
  getCurrentPlayerSkin,
  getSkinOverride,
  hasSkinOverride,
  onCoverSyncChange,
  onPlayerLayoutChange,
  onPlayerSkinChange,
  onSkinOverrideChange,
  resetSkinOverride,
  resolvePlayerSkin,
  saveSkinOverride,
  type PlayerLayoutId,
  type PlayerSkinId,
  type SkinCustomOverride,
  type SkinMode,
} from '../playerSkin'
import { buildBandGradient, buildStageBackdrop } from '../utils/ambientCanvas'
import type { AmbientSkinPreset } from '../utils/ambientPresets'
import { extractCoverPalette, type ExtractedCoverPalette } from '../utils/coverPalette'
import {
  ArrowLeft,
  Clock,
  Heart,
  ListMusic,
  Music2,
  Palette,
  Pause,
  Play,
  Repeat,
  Repeat1,
  RotateCcw,
  Shuffle,
  SkipBack,
  SkipForward,
  SlidersHorizontal,
  Sparkles,
  X,
} from 'lucide-vue-next'

const router = useRouter()
const { t, bi } = useI18n()
const { message: actionError, showMessage: showActionError } = useTransientMessage()
const fallbackCover = `${import.meta.env.BASE_URL}demo-cover.svg`
const isDemoMode = import.meta.env.MODE === 'demo'

type TrackRefMeta = {
  track_id?: string
  source?: string
  song_id?: string
  song_mid?: string
  video_id?: string
  item_id?: string
  webpage_url?: string
  source_url?: string
  path?: string
}

function hasCanonicalTrackRef(meta: TrackRefMeta | null | undefined): boolean {
  return Boolean(meta?.track_id && meta.track_id.includes(':'))
}

function needsReplayMetaHydration(meta: TrackRefMeta | null | undefined): boolean {
  if (!meta) return false
  if (meta.source === 'ytdlp') return !meta.webpage_url && !meta.source_url
  if (meta.source === 'url') return !meta.source_url && !meta.webpage_url
  if (meta.source === 'local') return !meta.path && !meta.source_url
  return false
}

const trackId = ref<number>(0)
const trackMeta = ref<TrackRefMeta>({})
const currentTime = ref<number>(0)
const duration = ref<number>(0)
const artwork = ref<string>('')
const coverFailed = ref<boolean>(false)
const title = ref<string>('')
const artist = ref<string>('')
const album = ref<string>('')
const isPlaying = ref<boolean>(false)
const isLiked = ref<boolean>(false)
const isShuffled = ref<boolean>(false)
const repeatMode = ref<'none' | 'once' | 'one' | 'all'>('none')

let resolvedQueueRowId = 0
let attemptedQueueRowId = 0
let resolvedQueueMeta: TrackRefMeta | null = null
let queueMetaReqToken = 0
let queueMetaRequest: { rowId: number; token: number; promise: Promise<TrackRefMeta | null> } | null = null

function extractStatusTrackMeta(st: any): TrackRefMeta {
  const rawRef = String(
    st?.source_track_id
    || st?.track_ref
    || (typeof st?.track_id === 'string' && st.track_id.includes(':') ? st.track_id : '')
    || '',
  ).trim()
  const parsed = parseTrackRef(rawRef)
  const source = String(st?.source || parsed.source || '').trim().toLowerCase() || undefined
  const explicitSourceUrl = String(st?.source_url || '').trim()
  const playingSourceUrl = String(st?.now_playing_source_url || '').trim()
  const explicitWebpageUrl = String(st?.webpage_url || '').trim()
  const webpageUrl = explicitWebpageUrl || (source === 'url' ? (explicitSourceUrl || playingSourceUrl) : '')
  const sourceUrl = source === 'ytdlp'
    ? (explicitSourceUrl || explicitWebpageUrl)
    : (source === 'url' || source === 'local')
      ? (explicitSourceUrl || playingSourceUrl)
      : ''
  const path = source === 'local'
    ? String(st?.path || explicitSourceUrl || playingSourceUrl || '').trim()
    : ''
  return {
    track_id: parsed.track_id || rawRef || undefined,
    source,
    song_id: st?.song_id || parsed.song_id,
    song_mid: st?.song_mid || parsed.song_mid,
    video_id: source === 'bilibili' ? (st?.video_id || parsed.video_id) : undefined,
    item_id: st?.item_id || parsed.item_id,
    webpage_url: webpageUrl || undefined,
    source_url: sourceUrl || undefined,
    path: path || undefined,
  }
}

function currentBookmarkPayload() {
  return buildTrackFavoritePayload({
    id: trackId.value,
    ...trackMeta.value,
    title: title.value,
    artist: artist.value,
    album: album.value,
    artwork: artwork.value,
    dt: duration.value > 0 ? Math.round(duration.value * 1000) : undefined,
  })
}

async function resolveQueueTrackMeta(queueRowId: number, force = false): Promise<TrackRefMeta | null> {
  if (!queueRowId) return null
  if (!force && resolvedQueueRowId === queueRowId && hasCanonicalTrackRef(resolvedQueueMeta)) {
    return resolvedQueueMeta
  }
  if (!force && attemptedQueueRowId === queueRowId) {
    return resolvedQueueRowId === queueRowId ? resolvedQueueMeta : null
  }
  if (queueMetaRequest && queueMetaRequest.rowId === queueRowId) {
    return await queueMetaRequest.promise
  }

  attemptedQueueRowId = queueRowId
  const token = ++queueMetaReqToken
  const promise = (async (): Promise<TrackRefMeta | null> => {
    try {
      const list = await apiGet<any[]>('/queue')
      if (trackId.value !== queueRowId) return null
      const match = Array.isArray(list) ? list.find((item) => Number(item?.id) === queueRowId) : null
      if (!match) return null
      const parsed = parseTrackRef(match.track_id)
      const source = String(match.source || parsed.source || '').trim().toLowerCase() || undefined
      const rawSourceUrl = String(match.source_url || '').trim()
      const isUrlLike = source === 'ytdlp' || source === 'url'
      const isLocal = source === 'local'
      const meta: TrackRefMeta = {
        track_id: parsed.track_id || (match.track_id ? String(match.track_id).trim() : undefined),
        source,
        song_id: match.song_id || parsed.song_id,
        song_mid: match.song_mid || parsed.song_mid,
        video_id: source === 'bilibili' ? (match.video_id || parsed.video_id) : undefined,
        item_id: match.item_id || parsed.item_id,
        webpage_url: match.webpage_url || (isUrlLike && rawSourceUrl ? rawSourceUrl : undefined),
        source_url: (isUrlLike || isLocal) && rawSourceUrl ? rawSourceUrl : undefined,
        path: isLocal ? (match.path || rawSourceUrl || undefined) : undefined,
      }
      if (trackId.value !== queueRowId) return null
      if (hasCanonicalTrackRef(meta)) {
        resolvedQueueRowId = queueRowId
        resolvedQueueMeta = meta
        trackMeta.value = meta
        isLiked.value = isFavoriteSong(currentBookmarkPayload())
        return meta
      }
      return null
    } catch {
      return null
    } finally {
      if (queueMetaRequest?.token === token) {
        queueMetaRequest = null
      }
    }
  })()

  queueMetaRequest = { rowId: queueRowId, token, promise }
  return await promise
}

// Smooth interpolated playback clock between 1s /voice/status polls.
const syncedTime = ref<number>(0)
const syncedAt = ref<number>(Date.now())
const displayTime = ref<number>(0)

// Per-track lyric timing offset (-15.0s .. +15.0s, step 0.5s), persisted in localStorage.
const LYRIC_OFFSET_STORAGE_KEY = hostStorageKey('tsbot-lyric-offsets')
const LYRIC_OFFSET_MIN = -15
const LYRIC_OFFSET_MAX = 15
const LYRIC_OFFSET_STEP = 0.5
const LYRIC_OFFSET_MAX_TRACKS = 200
const lyricOffsetSec = ref<number>(0)
const lyricOffsetOpen = ref<boolean>(false)

function clampLyricOffset(value: number): number {
  if (!Number.isFinite(value)) return 0
  const snapped = Math.round(value / LYRIC_OFFSET_STEP) * LYRIC_OFFSET_STEP
  const clamped = Math.max(LYRIC_OFFSET_MIN, Math.min(LYRIC_OFFSET_MAX, snapped))
  return Object.is(clamped, -0) ? 0 : clamped
}

function readLyricOffsetMap(): Record<string, number> {
  try {
    const raw = window.localStorage.getItem(LYRIC_OFFSET_STORAGE_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {}
    const out: Record<string, number> = {}
    for (const [key, val] of Object.entries(parsed)) {
      const cleanKey = String(key || '').trim()
      const num = Number(val)
      if (cleanKey && Number.isFinite(num)) {
        out[cleanKey] = clampLyricOffset(num)
      }
    }
    return out
  } catch {
    return {}
  }
}

function writeLyricOffsetMap(map: Record<string, number>) {
  try {
    const entries = Object.entries(map)
    const trimmed = entries.length > LYRIC_OFFSET_MAX_TRACKS
      ? entries.slice(entries.length - LYRIC_OFFSET_MAX_TRACKS)
      : entries
    window.localStorage.setItem(LYRIC_OFFSET_STORAGE_KEY, JSON.stringify(Object.fromEntries(trimmed)))
  } catch {
    // Ignore storage quota/privacy restrictions
  }
}

const lyricOffsetTrackKey = computed(() => {
  const canonical = String(trackMeta.value?.track_id || '').trim()
  if (canonical) return canonical
  return trackId.value ? String(trackId.value) : ''
})

watch(
  lyricOffsetTrackKey,
  (key) => {
    if (!key) {
      lyricOffsetSec.value = 0
      return
    }
    const map = readLyricOffsetMap()
    lyricOffsetSec.value = clampLyricOffset(map[key] ?? 0)
  },
  { immediate: true },
)

function setLyricOffset(next: number) {
  const clamped = clampLyricOffset(next)
  lyricOffsetSec.value = clamped
  const key = lyricOffsetTrackKey.value
  if (!key) return
  const map = readLyricOffsetMap()
  delete map[key]
  if (clamped !== 0) {
    map[key] = clamped
  }
  writeLyricOffsetMap(map)
}

function nudgeLyricOffset(delta: number) {
  setLyricOffset(lyricOffsetSec.value + delta)
}

function resetLyricOffset() {
  setLyricOffset(0)
}

const formattedLyricOffset = computed(() => {
  const val = lyricOffsetSec.value
  if (val === 0) return '0.0s'
  return `${val > 0 ? '+' : ''}${val.toFixed(1)}s`
})

const lyricDisplayTime = computed(() => Math.max(0, displayTime.value + lyricOffsetSec.value))

let timer: number | null = null
let clockRaf = 0

function syncClock(serverTime: number) {
  syncedTime.value = serverTime
  syncedAt.value = Date.now()
  displayTime.value = serverTime
}

function tickClock() {
  if (isPlaying.value && duration.value > 0) {
    const elapsed = (Date.now() - syncedAt.value) / 1000
    displayTime.value = Math.min(duration.value, Math.max(0, syncedTime.value + elapsed))
    clockRaf = requestAnimationFrame(tickClock)
  } else {
    clockRaf = 0
  }
}

watch([isPlaying, duration], () => {
  if (isPlaying.value && !clockRaf) {
    clockRaf = requestAnimationFrame(tickClock)
  } else if (!isPlaying.value && clockRaf) {
    cancelAnimationFrame(clockRaf)
    clockRaf = 0
    displayTime.value = currentTime.value
  }
})

watch(artwork, () => {
  coverFailed.value = false
})

async function loadState() {
  try {
    const st = await apiGet<any>('/voice/status')
    const nextTrackId = Number(st?.track_id ?? 0)
    trackId.value = nextTrackId
    const nextTime = Number(st?.current_time ?? 0)
    currentTime.value = nextTime
    duration.value = Number(st?.duration ?? 0)
    artwork.value = String(st?.artwork_url || '')
    title.value = String(st?.now_playing_title || '')
    artist.value = String(st?.now_playing_artist || '')
    album.value = String(st?.now_playing_album || '')
    isPlaying.value = st?.state === 'playing'
    isShuffled.value = Boolean(st?.is_shuffled ?? false)
    repeatMode.value = st?.repeat_mode ?? 'none'

    if (nextTrackId) {
      const directMeta = extractStatusTrackMeta(st)
      if (hasCanonicalTrackRef(directMeta)) {
        const prevSameRow = resolvedQueueRowId === nextTrackId ? resolvedQueueMeta : null
        const mergedMeta: TrackRefMeta = {
          ...(prevSameRow || {}),
          ...directMeta,
          webpage_url: directMeta.webpage_url || prevSameRow?.webpage_url,
          source_url: directMeta.source_url || prevSameRow?.source_url,
          path: directMeta.path || prevSameRow?.path,
        }
        resolvedQueueRowId = nextTrackId
        attemptedQueueRowId = nextTrackId
        resolvedQueueMeta = mergedMeta
        trackMeta.value = mergedMeta
        isLiked.value = isFavoriteSong(currentBookmarkPayload())
      } else if (resolvedQueueRowId === nextTrackId && hasCanonicalTrackRef(resolvedQueueMeta)) {
        trackMeta.value = resolvedQueueMeta!
        isLiked.value = isFavoriteSong(currentBookmarkPayload())
      } else {
        resolvedQueueRowId = 0
        resolvedQueueMeta = null
        trackMeta.value = {}
        isLiked.value = false
        void resolveQueueTrackMeta(nextTrackId)
      }
    } else {
      resolvedQueueRowId = 0
      attemptedQueueRowId = 0
      resolvedQueueMeta = null
      trackMeta.value = {}
      isLiked.value = false
    }
    syncClock(nextTime)
  } catch {
    // ignore transient poll errors
  }
}

const progressPercent = computed(() => {
  if (!duration.value || duration.value <= 0) return 0
  return Math.max(0, Math.min(100, (displayTime.value / duration.value) * 100))
})

function formatTime(seconds: number): string {
  if (!seconds || isNaN(seconds)) return '0:00'
  const mins = Math.floor(seconds / 60)
  const secs = Math.floor(seconds % 60)
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

function goBack() {
  if (window.history.state?.back) {
    router.back()
  } else {
    void router.push('/')
  }
}

async function togglePlayPause() {
  try {
    if (isPlaying.value) {
      await apiPost('/voice/pause', {})
    } else {
      await apiPost('/voice/play', {})
    }
    await loadState()
  } catch (e) {
    console.error('Failed to toggle playback:', e)
  }
}

async function skipForward() {
  try {
    await apiPost('/voice/next', {})
    await loadState()
  } catch (e) {
    console.error('Failed to skip forward:', e)
  }
}

async function skipBackward() {
  try {
    await apiPost('/voice/previous', {})
    await loadState()
  } catch (e) {
    console.error('Failed to skip backward:', e)
  }
}

async function seekToTime(targetSeconds: number) {
  if (!duration.value || duration.value <= 0) return
  const seekTime = Math.max(0, Math.min(duration.value, targetSeconds))
  currentTime.value = seekTime
  syncClock(seekTime)
  try {
    await apiPost('/voice/seek', { time: seekTime })
  } catch (e) {
    console.error('Failed to seek:', e)
  }
}

async function seekFromLyric(lineSeconds: number) {
  await seekToTime(Math.max(0, lineSeconds - lyricOffsetSec.value))
}

async function seekTo(event: MouseEvent) {
  const target = event.currentTarget as HTMLElement
  const rect = target.getBoundingClientRect()
  if (!rect.width || !duration.value) return
  const percent = Math.max(0, Math.min(1, (event.clientX - rect.left) / rect.width))
  await seekToTime(percent * duration.value)
}

async function toggleLike() {
  const targetRowId = trackId.value
  if (!targetRowId) return
  if (!hasCanonicalTrackRef(trackMeta.value) || needsReplayMetaHydration(trackMeta.value)) {
    const meta = await resolveQueueTrackMeta(targetRowId, true)
    if (trackId.value !== targetRowId) return
    if (meta) trackMeta.value = { ...trackMeta.value, ...meta }
  }
  if (trackId.value !== targetRowId) return
  if (!hasCanonicalTrackRef(trackMeta.value)) {
    showActionError(bi('曲目信息尚未同步完成，暂时无法收藏', 'Track metadata is not ready yet; cannot bookmark'))
    return
  }
  const payload = currentBookmarkPayload()
  const liked = toggleFavoriteSong(payload)
  isLiked.value = liked
  const trackTitle = String((payload as any)?.title || (payload as any)?.name || '').trim()
  emitActionFeedback({
    action: liked ? 'bookmark' : 'unbookmark',
    title: trackTitle,
    message: liked
      ? bi(`已收藏「${trackTitle}」`, `Bookmarked "${trackTitle}"`)
      : bi(`已取消收藏「${trackTitle}」`, `Removed "${trackTitle}" from bookmarks`),
    toastType: liked ? 'success' : 'info',
  })
}

type PlaybackMode = 'list' | 'shuffle' | 'repeat_all' | 'repeat_one'
const playbackModeOptions: PlaybackMode[] = ['list', 'shuffle', 'repeat_all', 'repeat_one']

const playbackMode = computed<PlaybackMode>(() => {
  if (repeatMode.value === 'one') return 'repeat_one'
  if (isShuffled.value) return 'shuffle'
  if (repeatMode.value === 'all') return 'repeat_all'
  return 'list'
})

const playbackModeLabel = computed(() => {
  switch (playbackMode.value) {
    case 'shuffle':
      return repeatMode.value === 'all' ? bi('随机循环', 'Shuffle loop') : t('player.modeShuffle')
    case 'repeat_all':
      return t('player.modeRepeatAll')
    case 'repeat_one':
      return t('player.modeRepeatOne')
    default:
      return t('player.modeOrder')
  }
})

const playbackModeTitle = computed(() =>
  bi(`播放模式：${playbackModeLabel.value}，点击切换`, `Playback mode: ${playbackModeLabel.value} (click to switch)`),
)

const playbackModeIcon = computed(() => {
  switch (playbackMode.value) {
    case 'shuffle':
      return Shuffle
    case 'repeat_all':
      return Repeat
    case 'repeat_one':
      return Repeat1
    default:
      return ListMusic
  }
})

async function cyclePlaybackMode() {
  const index = playbackModeOptions.indexOf(playbackMode.value)
  const mode = playbackModeOptions[(index + 1) % playbackModeOptions.length]
  const nextShuffle = mode === 'shuffle'
  const nextRepeatMode: 'none' | 'once' | 'one' | 'all' =
    mode === 'repeat_all' ? 'all' : mode === 'repeat_one' ? 'one' : 'once'

  const previousShuffle = isShuffled.value
  const previousRepeatMode = repeatMode.value
  isShuffled.value = nextShuffle
  repeatMode.value = nextRepeatMode

  try {
    if (previousShuffle !== nextShuffle) {
      await apiPost('/voice/shuffle', { enabled: nextShuffle })
    }
    if (previousRepeatMode !== nextRepeatMode) {
      await apiPost('/voice/repeat', { mode: nextRepeatMode })
    }
    await loadState()
  } catch (e) {
    isShuffled.value = previousShuffle
    repeatMode.value = previousRepeatMode
    console.error('Failed to change playback mode:', e)
  }
}

const fxOpen = ref(false)
const audioEffectsRef = ref<InstanceType<typeof AudioEffectsCard> | null>(null)
const effectsAdminOnly = ref(false)
const isAdmin = ref(false)
const canUseEffects = computed(() => !effectsAdminOnly.value || isAdmin.value)

async function loadEffectsAccess() {
  try {
    const config = await apiGet<{ audio_fx_admin_only?: boolean }>('/config/public')
    effectsAdminOnly.value = Boolean(config?.audio_fx_admin_only ?? false)
  } catch {
    effectsAdminOnly.value = false
  }
  if (!effectsAdminOnly.value) return
  try {
    const status = await apiGet<{ authenticated?: boolean }>('/auth/status')
    isAdmin.value = Boolean(status?.authenticated ?? false)
  } catch {
    isAdmin.value = false
  }
  if (!canUseEffects.value) fxOpen.value = false
}

function toggleStudio() {
  const next = !studioOpen.value
  if (next) {
    fxOpen.value = false
    lyricOffsetOpen.value = false
  }
  studioOpen.value = next
}

function toggleFx() {
  const next = !fxOpen.value
  if (next) {
    studioOpen.value = false
    lyricOffsetOpen.value = false
  }
  fxOpen.value = next
}

function toggleLyricOffset() {
  const next = !lyricOffsetOpen.value
  if (next) {
    studioOpen.value = false
    fxOpen.value = false
  }
  lyricOffsetOpen.value = next
}

// ── Playback page skins & 5 layout styles ─────────────────────────────
const playerSkin = ref<PlayerSkinId>(getCurrentPlayerSkin())
const lastCanvasSkin = ref<SkinMode>(playerSkin.value === 'classic' ? 'flow' : playerSkin.value)
const activeLayout = ref<PlayerLayoutId>(getCurrentPlayerLayout())
const coverSync = ref<boolean>(getCurrentCoverSync())
const coverPalette = ref<ExtractedCoverPalette | null>(null)
const coverSyncStatus = ref<'idle' | 'loading' | 'ready' | 'fallback'>('idle')
const overrideTick = ref(0)
const studioOpen = ref(false)
let paletteReqId = 0

watch(playerSkin, (id) => {
  if (id !== 'classic') {
    lastCanvasSkin.value = id
  }
})

const isCanvasSkin = computed(() => playerSkin.value !== 'classic')
const resolvedBaseSkin = computed(() => {
  void overrideTick.value
  return resolvePlayerSkin(playerSkin.value)
})

watch(
  [coverSync, artwork, () => resolvedBaseSkin.value.mode, isCanvasSkin],
  async ([enabled, art, mode, canvasActive]) => {
    const reqId = ++paletteReqId
    if (!enabled || !canvasActive || !art) {
      coverPalette.value = null
      coverSyncStatus.value = 'idle'
      return
    }
    coverSyncStatus.value = 'loading'
    const extracted = await extractCoverPalette(artworkUrl(art), mode)
    if (reqId !== paletteReqId) return
    coverPalette.value = extracted
    coverSyncStatus.value = extracted ? 'ready' : 'fallback'
  },
  { immediate: true },
)

const activeSkin = computed(() => {
  const base = resolvedBaseSkin.value
  if (!coverSync.value || base.id === 'classic' || !coverPalette.value) {
    return base
  }
  return {
    ...base,
    presetName: bi('封面取色 · Cover Sync', 'Cover Sync'),
    stops: coverPalette.value.stops,
    lightText: coverPalette.value.lightText,
    ink: coverPalette.value.ink,
    plate: coverPalette.value.plate,
  }
})

const skinTone = computed<'light' | 'dark'>(() => (isCanvasSkin.value && !activeSkin.value.lightText ? 'light' : 'dark'))
const stopHexes = computed(() => activeSkin.value.stops.map((stop) => stop.hex))
const studioBackdrop = computed(() => buildStageBackdrop(stopHexes.value, activeSkin.value.lightText))
const bandGradient = computed(() => buildBandGradient(stopHexes.value))
const activeOverride = computed(() => {
  void overrideTick.value
  return getSkinOverride(activeSkin.value.mode)
})
const isSkinCustomized = computed(() => {
  void overrideTick.value
  return hasSkinOverride(activeSkin.value.mode)
})

const secondaryInkStyle = computed(() => ({
  color: activeSkin.value.lightText ? 'rgba(255, 255, 255, 0.8)' : 'rgba(31, 35, 41, 0.74)',
}))

function conicStopsStyle(stops: Array<{ hex: string }>) {
  if (!stops.length) return { background: 'linear-gradient(135deg, #1e293b, #020617)' }
  const n = stops.length
  const slices = stops
    .map((s, i) => `${s.hex} ${((i / n) * 100).toFixed(1)}% ${(((i + 1) / n) * 100).toFixed(1)}%`)
    .join(', ')
  return { background: `conic-gradient(from -90deg, ${slices})` }
}

function selectLayout(id: PlayerLayoutId) {
  applyPlayerLayout(id)
  activeLayout.value = id
  if (playerSkin.value === 'classic') {
    const nextSkin = lastCanvasSkin.value
    applyPlayerSkin(nextSkin)
    playerSkin.value = nextSkin
  }
}

function selectSkin(id: PlayerSkinId) {
  applyPlayerSkin(id)
  playerSkin.value = id
}

function toggleCoverSync() {
  const next = !coverSync.value
  applyCoverSync(next)
  coverSync.value = next
}

function openThemesPage() {
  studioOpen.value = false
  void router.push('/themes')
}

function handleStudioPreset(preset: AmbientSkinPreset) {
  if (coverSync.value) {
    applyCoverSync(false)
    coverSync.value = false
  }
  saveSkinOverride(
    activeSkin.value.mode,
    {
      presetId: preset.id,
      presetName: preset.label,
      stops: preset.stops,
      params: preset.params ? { ...preset.params } : undefined,
      speed: preset.speed,
      soften: preset.soften,
      grain: preset.grain,
      lightText: preset.lightText,
      ink: preset.ink,
      plate: preset.plate,
    },
    true,
  )
}

function handleStudioOverride(patch: SkinCustomOverride) {
  saveSkinOverride(activeSkin.value.mode, patch, false)
}

function handleStudioReset() {
  resetSkinOverride(activeSkin.value.mode)
}

// 3D pointer parallax for AMLL cover card
const amllTilt = ref({ rx: 0, ry: 0, gx: 50, gy: 50 })

function handleAmllMove(e: PointerEvent) {
  const target = e.currentTarget as HTMLElement | null
  if (!target) return
  const rect = target.getBoundingClientRect()
  const px = (e.clientX - rect.left) / Math.max(1, rect.width) - 0.5
  const py = (e.clientY - rect.top) / Math.max(1, rect.height) - 0.5
  amllTilt.value = {
    rx: -py * 12,
    ry: px * 12,
    gx: (px + 0.5) * 100,
    gy: (py + 0.5) * 100,
  }
}

function resetAmllTilt() {
  amllTilt.value = { rx: 0, ry: 0, gx: 50, gy: 50 }
}

function handleKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape' && (studioOpen.value || fxOpen.value || lyricOffsetOpen.value)) {
    studioOpen.value = false
    fxOpen.value = false
    lyricOffsetOpen.value = false
    return
  }
  if (e.code === 'Space') {
    const tag = (e.target as HTMLElement | null)?.tagName
    if (tag && ['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON'].includes(tag)) return
    e.preventDefault()
    void togglePlayPause()
  }
}

function handleSseEvent(event: Event) {
  const detail = (event as CustomEvent<{ type?: string } | string | null>).detail
  const type = typeof detail === 'string' ? detail : String(detail?.type || '')
  if (type === 'status') {
    void loadState()
  } else if (type === 'fx') {
    void loadState()
    if (fxOpen.value) void audioEffectsRef.value?.reload()
  }
}

let stopSkinWatch: (() => void) | null = null
let stopLayoutWatch: (() => void) | null = null
let stopOverrideWatch: (() => void) | null = null
let stopCoverSyncWatch: (() => void) | null = null

onMounted(() => {
  void loadState()
  void loadEffectsAccess()
  timer = window.setInterval(() => {
    void loadState()
  }, 1000)

  stopSkinWatch = onPlayerSkinChange((id) => {
    playerSkin.value = id
  })
  stopLayoutWatch = onPlayerLayoutChange((id) => {
    activeLayout.value = id
  })
  stopOverrideWatch = onSkinOverrideChange(() => {
    overrideTick.value++
  })
  stopCoverSyncWatch = onCoverSyncChange((enabled) => {
    coverSync.value = enabled
  })

  window.addEventListener('keydown', handleKeydown)
  window.addEventListener('tsbot:sse', handleSseEvent)
})

onBeforeUnmount(() => {
  if (timer !== null) {
    window.clearInterval(timer)
    timer = null
  }
  if (clockRaf) {
    cancelAnimationFrame(clockRaf)
    clockRaf = 0
  }
  stopSkinWatch?.()
  stopLayoutWatch?.()
  stopOverrideWatch?.()
  stopCoverSyncWatch?.()
  window.removeEventListener('keydown', handleKeydown)
  window.removeEventListener('tsbot:sse', handleSseEvent)
})
</script>

<template>
  <div class="relative h-full w-full overflow-hidden">
    <div
      v-if="isCanvasSkin"
      class="lyrics-canvas relative h-full w-full overflow-hidden transition-colors duration-700"
      :class="activeLayout === 'stage' ? 'p-2.5 sm:p-4 md:p-5' : ''"
      :data-skin-tone="activeSkin.lightText ? 'dark' : 'light'"
      :data-player-layout="activeLayout"
      :style="{ backgroundColor: activeSkin.plate, backgroundImage: studioBackdrop }"
    >
      <div
        class="relative flex h-full w-full flex-col overflow-hidden"
        :class="
          activeLayout === 'stage'
            ? 'rounded-[26px] border border-white/25 shadow-[0_24px_70px_rgba(15,13,11,0.2)]'
            : ''
        "
      >
        <GradientCanvas
          :stops="activeSkin.stops"
          :mode="activeSkin.mode"
          :plate="activeSkin.plate"
          :params="activeSkin.params"
          :speed="activeSkin.speed"
          :soften="activeSkin.soften"
          :grain="activeSkin.grain"
          :animate="true"
        />

        <!-- Minimal Top Navigation Bar: Back (Top-Left) · Theme Studio Button (Top-Right) -->
        <header class="relative z-30 flex flex-shrink-0 items-center justify-between gap-2 px-4 pt-3.5 md:px-6 md:pt-4">
          <button
            type="button"
            class="canvas-pill grid h-9 w-9 shrink-0 place-items-center rounded-full backdrop-blur transition-transform hover:scale-105 active:scale-95"
            :aria-label="bi('返回', 'Back')"
            :title="bi('返回', 'Back')"
            @click="goBack"
          >
            <ArrowLeft :size="16" />
          </button>

          <button
            type="button"
            class="canvas-pill inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full px-3 text-xs font-medium backdrop-blur transition-transform hover:scale-105 active:scale-95"
            :data-active="studioOpen ? 'true' : undefined"
            :aria-expanded="studioOpen"
            :aria-label="bi('打开主题与布局工坊', 'Open theme and layout studio')"
            :title="bi('切换主题、布局与封面取色', 'Switch theme, layout & cover sync')"
            @click="toggleStudio"
          >
            <Palette :size="14" />
            <span class="h-2.5 w-2.5 shrink-0 rounded-full border border-black/15" :style="conicStopsStyle(activeSkin.stops)" />
            <span>{{ t('lyrics.theme') }}</span>
            <Sparkles v-if="coverSync" :size="11" class="opacity-80" />
          </button>
        </header>

      <!-- ── Layout 1: split (经典两栏) ────────────────────────────────── -->
      <div
        v-if="activeLayout === 'split'"
        class="relative z-10 mx-auto grid min-h-0 w-full max-w-6xl flex-1 grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(140px,1fr)_auto] gap-3 px-4 pb-4 pt-2 md:px-8 lg:grid-cols-[minmax(290px,360px)_minmax(0,1fr)] lg:grid-rows-[minmax(0,1fr)] lg:gap-12 lg:pb-8 lg:pt-4"
      >
        <div class="contents lg:flex lg:min-h-0 lg:min-w-0 lg:flex-col lg:justify-center lg:gap-4">
          <div class="order-1 flex min-w-0 flex-col gap-2 lg:order-none">
            <div class="mx-auto w-full max-w-[165px] sm:max-w-[195px] lg:max-w-full">
              <div
                class="aspect-square w-full overflow-hidden rounded-2xl shadow-[0_24px_60px_rgba(0,0,0,0.28)] ring-1 transition-transform duration-700 ease-[cubic-bezier(0.22,1,0.36,1)]"
                :class="[
                  activeSkin.lightText ? 'ring-white/20' : 'ring-black/10',
                  isPlaying ? 'scale-100' : 'scale-[0.94]',
                ]"
              >
                <img
                  v-if="artwork && !coverFailed"
                  referrerpolicy="no-referrer"
                  :src="artworkUrl(artwork)"
                  :alt="title"
                  class="h-full w-full object-cover"
                  @error="coverFailed = true"
                />
                <img v-else :src="fallbackCover" alt="" class="h-full w-full object-cover" />
              </div>
            </div>

            <div class="text-center lg:hidden">
              <h1 class="truncate font-serif text-xl font-semibold tracking-tight sm:text-2xl" :style="{ color: activeSkin.ink }">
                {{ title || bi('暂无播放', 'Nothing playing') }}
              </h1>
              <p class="mt-0.5 truncate text-xs uppercase tracking-[0.2em]" :style="secondaryInkStyle">
                {{ artist || bi('选择一首歌开始', 'Choose a track to play') }}
              </p>
            </div>
          </div>

          <div class="order-3 mx-auto w-full max-w-2xl min-w-0 pb-[env(safe-area-inset-bottom)] lg:order-none lg:max-w-none lg:pb-0">
            <CanvasTransport
              variant="card"
              :compact="true"
              :current-time="displayTime"
              :duration="duration"
              :is-playing="isPlaying"
              :is-shuffled="isShuffled"
              :repeat-mode="repeatMode"
              :is-liked="isLiked"
              :has-track="Boolean(trackId)"
              :band-gradient="bandGradient"
              :light-text="activeSkin.lightText"
              :show-fx="canUseEffects"
              :fx-open="fxOpen"
              :lyric-offset="lyricOffsetSec"
              :lyric-offset-label="formattedLyricOffset"
              :lyric-offset-open="lyricOffsetOpen"
              @seek="seekToTime"
              @toggle-play="togglePlayPause"
              @prev="skipBackward"
              @next="skipForward"
              @cycle-mode="cyclePlaybackMode"
              @toggle-like="toggleLike"
              @toggle-fx="toggleFx"
              @toggle-lyric-offset="toggleLyricOffset"
            />
          </div>
        </div>

        <section class="order-2 flex min-h-0 min-w-0 flex-1 flex-col lg:order-none">
          <div class="hidden flex-shrink-0 pb-3 lg:block">
            <h1
              class="line-clamp-2 font-serif text-3xl font-semibold leading-tight tracking-tight xl:text-4xl"
              :class="activeSkin.lightText ? 'drop-shadow-[0_2px_22px_rgba(0,0,0,0.4)]' : 'drop-shadow-[0_1px_16px_rgba(255,255,255,0.28)]'"
              :style="{ color: activeSkin.ink }"
            >
              {{ title || bi('暂无播放', 'Nothing playing') }}
            </h1>
            <p class="mt-2 truncate text-xs uppercase tracking-[0.26em]" :style="secondaryInkStyle">
              {{ artist || bi('选择一首歌开始', 'Choose a track to play') }} <span v-if="album">· {{ album }}</span>
            </p>
          </div>

          <LyricsDisplay
            v-if="trackId"
            :key="`split-${trackId}`"
            :track-id="trackId"
            :current-time="lyricDisplayTime"
            :is-visible="true"
            :show-header="false"
            align="left"
            :theme="activeSkin.lightText ? 'apple-music' : 'canvas-light'"
            class="lyrics-canvas-lyrics mask-gradient min-h-0 flex-1"
            @seek="seekFromLyric"
          />
        </section>
      </div>

      <!-- ── Layout 2: stage (居中画板) ──────────────────────────────── -->
      <div
        v-else-if="activeLayout === 'stage'"
        class="relative z-10 flex min-h-0 flex-1 flex-col items-center px-4 pb-4 pt-2 md:px-8 md:pb-6"
      >
        <div class="flex w-full max-w-3xl min-w-0 flex-shrink-0 items-center justify-center gap-3 text-left sm:gap-4">
          <img
            v-if="artwork && !coverFailed"
            referrerpolicy="no-referrer"
            :src="artworkUrl(artwork)"
            :alt="title"
            class="h-12 w-12 shrink-0 rounded-xl object-cover shadow-lg ring-1 sm:h-16 sm:w-16"
            :class="activeSkin.lightText ? 'ring-white/25' : 'ring-black/10'"
            @error="coverFailed = true"
          />
          <img v-else :src="fallbackCover" alt="" class="h-12 w-12 shrink-0 rounded-xl object-cover shadow-lg sm:h-16 sm:w-16" />

          <div class="min-w-0">
            <h1
              class="max-w-3xl truncate font-serif text-xl leading-tight tracking-tight sm:text-3xl md:text-5xl"
              :class="activeSkin.lightText ? 'drop-shadow-[0_2px_24px_rgba(0,0,0,0.4)]' : 'drop-shadow-[0_1px_18px_rgba(255,255,255,0.28)]'"
              :style="{ color: activeSkin.ink }"
            >
              {{ title || bi('暂无播放', 'Nothing playing') }}
            </h1>
            <p class="mt-1.5 truncate text-[11px] uppercase tracking-[0.26em]" :style="secondaryInkStyle">
              {{ artist || bi('选择一首歌开始', 'Choose a track to play') }} <span v-if="album">· {{ album }}</span>
            </p>
          </div>
        </div>

        <div class="my-2 min-h-0 w-full max-w-3xl flex-1">
          <LyricsDisplay
            v-if="trackId"
            :key="`stage-${trackId}`"
            :track-id="trackId"
            :current-time="lyricDisplayTime"
            :is-visible="true"
            :show-header="false"
            align="center"
            :theme="activeSkin.lightText ? 'apple-music' : 'canvas-light'"
            class="lyrics-canvas-lyrics mask-gradient h-full"
            @seek="seekFromLyric"
          />
        </div>

        <div class="w-full max-w-2xl flex-shrink-0">
          <CanvasTransport
            variant="bar"
            :current-time="displayTime"
            :duration="duration"
            :is-playing="isPlaying"
            :is-shuffled="isShuffled"
            :repeat-mode="repeatMode"
            :is-liked="isLiked"
            :has-track="Boolean(trackId)"
            :band-gradient="bandGradient"
            :light-text="activeSkin.lightText"
            :show-fx="canUseEffects"
            :fx-open="fxOpen"
            :lyric-offset="lyricOffsetSec"
            :lyric-offset-label="formattedLyricOffset"
            :lyric-offset-open="lyricOffsetOpen"
            @seek="seekToTime"
            @toggle-play="togglePlayPause"
            @prev="skipBackward"
            @next="skipForward"
            @cycle-mode="cyclePlaybackMode"
            @toggle-like="toggleLike"
            @toggle-fx="toggleFx"
            @toggle-lyric-offset="toggleLyricOffset"
          />
        </div>
      </div>

      <!-- ── Layout 3: amll (逐字流体 · Liquid Glass + Parallax + Sweep) ──── -->
      <div
        v-else-if="activeLayout === 'amll'"
        class="relative z-10 mx-auto grid min-h-0 w-full max-w-6xl flex-1 grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(140px,1fr)_auto] gap-3 px-4 pb-4 pt-2 md:px-8 lg:grid-cols-[minmax(300px,380px)_minmax(0,1fr)] lg:grid-rows-[minmax(0,1fr)] lg:gap-14 lg:pb-8 lg:pt-4"
      >
        <div class="contents lg:flex lg:min-h-0 lg:min-w-0 lg:flex-col lg:justify-center lg:gap-4">
          <div class="order-1 flex min-w-0 flex-col gap-2.5 lg:order-none lg:gap-4">
            <div class="mx-auto w-full max-w-[165px] sm:max-w-[195px] lg:max-w-full" style="perspective: 900px">
              <div
                class="liquid-glass-frame relative aspect-square w-full overflow-hidden rounded-[26px] p-2 transition-transform duration-200 ease-out"
                :style="{
                  transform: `rotateX(${amllTilt.rx.toFixed(2)}deg) rotateY(${amllTilt.ry.toFixed(2)}deg) scale(${isPlaying ? 1 : 0.96})`,
                }"
                @pointermove="handleAmllMove"
                @pointerleave="resetAmllTilt"
              >
                <img
                  v-if="artwork && !coverFailed"
                  referrerpolicy="no-referrer"
                  :src="artworkUrl(artwork)"
                  :alt="title"
                  class="h-full w-full rounded-[20px] object-cover shadow-inner"
                  @error="coverFailed = true"
                />
                <img v-else :src="fallbackCover" alt="" class="h-full w-full rounded-[20px] object-cover" />
                <div
                  class="pointer-events-none absolute inset-0 rounded-[26px]"
                  :style="{
                    background: `radial-gradient(circle at ${amllTilt.gx}% ${amllTilt.gy}%, rgba(255,255,255,0.28), transparent 55%)`,
                  }"
                />
              </div>
            </div>

            <div class="text-center lg:text-left">
              <h1 class="line-clamp-2 font-serif text-xl font-bold leading-tight tracking-tight sm:text-2xl" :style="{ color: activeSkin.ink }">
                {{ title || bi('暂无播放', 'Nothing playing') }}
              </h1>
              <p class="mt-1 truncate text-xs uppercase tracking-[0.22em]" :style="secondaryInkStyle">
                {{ artist || bi('选择一首歌开始', 'Choose a track to play') }} <span v-if="album">· {{ album }}</span>
              </p>
            </div>
          </div>

          <div class="order-3 mx-auto w-full max-w-2xl min-w-0 pb-[env(safe-area-inset-bottom)] lg:order-none lg:max-w-none lg:pb-0">
            <CanvasTransport
              variant="card"
              :compact="true"
              :show-waveform="true"
              :current-time="displayTime"
              :duration="duration"
              :is-playing="isPlaying"
              :is-shuffled="isShuffled"
              :repeat-mode="repeatMode"
              :is-liked="isLiked"
              :has-track="Boolean(trackId)"
              :band-gradient="bandGradient"
              :light-text="activeSkin.lightText"
              :show-fx="canUseEffects"
              :fx-open="fxOpen"
              :lyric-offset="lyricOffsetSec"
              :lyric-offset-label="formattedLyricOffset"
              :lyric-offset-open="lyricOffsetOpen"
              @seek="seekToTime"
              @toggle-play="togglePlayPause"
              @prev="skipBackward"
              @next="skipForward"
              @cycle-mode="cyclePlaybackMode"
              @toggle-like="toggleLike"
              @toggle-fx="toggleFx"
              @toggle-lyric-offset="toggleLyricOffset"
            />
          </div>
        </div>

        <section class="order-2 flex min-h-0 min-w-0 flex-1 flex-col lg:order-none">
          <LyricsDisplay
            v-if="trackId"
            :key="`amll-${trackId}`"
            :track-id="trackId"
            :current-time="lyricDisplayTime"
            :is-visible="true"
            :show-header="false"
            align="left"
            :theme="activeSkin.lightText ? 'amll-dark' : 'amll-light'"
            class="lyrics-canvas-lyrics mask-gradient min-h-0 flex-1"
            @seek="seekFromLyric"
          />
        </section>
      </div>

      <!-- ── Layout 5: vinyl (黑胶唱机) ─────────────────────────────────── -->
      <div
        v-else-if="activeLayout === 'vinyl'"
        class="relative z-10 mx-auto grid min-h-0 w-full max-w-6xl flex-1 grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(140px,1fr)_auto] gap-3 px-4 pb-4 pt-2 md:px-8 lg:grid-cols-[minmax(320px,420px)_minmax(0,1fr)] lg:grid-rows-[minmax(0,1fr)] lg:gap-12 lg:pb-8 lg:pt-4"
      >
        <div class="contents lg:flex lg:min-h-0 lg:min-w-0 lg:flex-col lg:justify-center lg:gap-4">
          <div class="order-1 flex min-w-0 flex-col gap-2 lg:order-none">
            <VinylTurntable
              :artwork="artwork"
              :title="title"
              :artist="artist"
              :is-playing="isPlaying"
              :light-text="activeSkin.lightText"
              :accent-hex="stopHexes[1] ?? stopHexes[0] ?? '#1E50A2'"
              :fallback-cover="fallbackCover"
              @toggle-play="togglePlayPause"
            />

            <div class="flex-shrink-0 text-center lg:hidden">
              <h1
                class="truncate font-serif text-xl font-semibold tracking-tight sm:text-2xl"
                :class="activeSkin.lightText ? 'drop-shadow-[0_2px_18px_rgba(0,0,0,0.55)]' : 'drop-shadow-[0_1px_12px_rgba(255,255,255,0.35)]'"
                :style="{ color: activeSkin.ink }"
              >
                {{ title || bi('暂无播放', 'Nothing playing') }}
              </h1>
              <p class="mt-0.5 truncate text-xs uppercase tracking-[0.22em]" :style="secondaryInkStyle">
                {{ artist || bi('选择一首歌开始', 'Choose a track to play') }} <span v-if="album">· {{ album }}</span>
              </p>
            </div>
          </div>

          <div class="order-3 mx-auto w-full max-w-2xl min-w-0 pb-[env(safe-area-inset-bottom)] lg:order-none lg:max-w-none lg:pb-0">
            <CanvasTransport
              variant="card"
              :compact="true"
              :current-time="displayTime"
              :duration="duration"
              :is-playing="isPlaying"
              :is-shuffled="isShuffled"
              :repeat-mode="repeatMode"
              :is-liked="isLiked"
              :has-track="Boolean(trackId)"
              :band-gradient="bandGradient"
              :light-text="activeSkin.lightText"
              :show-fx="canUseEffects"
              :fx-open="fxOpen"
              :lyric-offset="lyricOffsetSec"
              :lyric-offset-label="formattedLyricOffset"
              :lyric-offset-open="lyricOffsetOpen"
              @seek="seekToTime"
              @toggle-play="togglePlayPause"
              @prev="skipBackward"
              @next="skipForward"
              @cycle-mode="cyclePlaybackMode"
              @toggle-like="toggleLike"
              @toggle-fx="toggleFx"
              @toggle-lyric-offset="toggleLyricOffset"
            />
          </div>
        </div>

        <section class="order-2 flex min-h-0 min-w-0 flex-1 flex-col lg:order-none">
          <div class="hidden flex-shrink-0 pb-2 text-left lg:block">
            <h1
              class="truncate font-serif text-4xl font-semibold tracking-tight"
              :class="activeSkin.lightText ? 'drop-shadow-[0_2px_18px_rgba(0,0,0,0.55)]' : 'drop-shadow-[0_1px_12px_rgba(255,255,255,0.35)]'"
              :style="{ color: activeSkin.ink }"
            >
              {{ title || bi('暂无播放', 'Nothing playing') }}
            </h1>
            <p class="mt-1.5 truncate text-xs uppercase tracking-[0.24em]" :style="secondaryInkStyle">
              {{ artist || bi('选择一首歌开始', 'Choose a track to play') }} <span v-if="album">· {{ album }}</span>
            </p>
          </div>

          <LyricsDisplay
            v-if="trackId"
            :key="`vinyl-${trackId}`"
            :track-id="trackId"
            :current-time="lyricDisplayTime"
            :is-visible="true"
            :show-header="false"
            align="left"
            :theme="activeSkin.lightText ? 'apple-music' : 'canvas-light'"
            class="lyrics-canvas-lyrics mask-gradient min-h-0 flex-1"
            @seek="seekFromLyric"
          />
        </section>
      </div>

      <!-- ── Layout 6: deck (Hi-Fi 磁带机) ──────────────────────────────── -->
      <div
        v-else
        class="relative z-10 mx-auto grid min-h-0 w-full max-w-6xl flex-1 grid-cols-[minmax(0,1fr)] grid-rows-[auto_minmax(140px,1fr)_auto] gap-3 px-4 pb-4 pt-2 md:px-8 lg:grid-cols-[minmax(330px,460px)_minmax(0,1fr)] lg:grid-rows-[minmax(0,1fr)] lg:gap-12 lg:pb-8 lg:pt-4"
      >
        <div class="contents lg:flex lg:min-h-0 lg:min-w-0 lg:flex-col lg:justify-center lg:gap-3.5">
          <div class="order-1 min-w-0 lg:order-none">
            <CassetteDeck
              :artwork="artwork"
              :title="title"
              :artist="artist"
              :album="album"
              :current-time="displayTime"
              :duration="duration"
              :is-playing="isPlaying"
              :light-text="activeSkin.lightText"
              :stop-hexes="stopHexes"
              :fallback-cover="fallbackCover"
              @toggle-play="togglePlayPause"
            />
          </div>

          <div class="order-3 mx-auto w-full max-w-2xl min-w-0 pb-[env(safe-area-inset-bottom)] lg:order-none lg:max-w-none lg:pb-0">
            <CanvasTransport
              variant="card"
              :compact="true"
              :current-time="displayTime"
              :duration="duration"
              :is-playing="isPlaying"
              :is-shuffled="isShuffled"
              :repeat-mode="repeatMode"
              :is-liked="isLiked"
              :has-track="Boolean(trackId)"
              :band-gradient="bandGradient"
              :light-text="activeSkin.lightText"
              :show-fx="canUseEffects"
              :fx-open="fxOpen"
              :lyric-offset="lyricOffsetSec"
              :lyric-offset-label="formattedLyricOffset"
              :lyric-offset-open="lyricOffsetOpen"
              @seek="seekToTime"
              @toggle-play="togglePlayPause"
              @prev="skipBackward"
              @next="skipForward"
              @cycle-mode="cyclePlaybackMode"
              @toggle-like="toggleLike"
              @toggle-fx="toggleFx"
              @toggle-lyric-offset="toggleLyricOffset"
            />
          </div>
        </div>

        <section class="order-2 flex min-h-0 min-w-0 flex-1 flex-col lg:order-none">
          <div class="hidden flex-shrink-0 pb-2 lg:block">
            <h1 class="truncate font-serif text-3xl font-semibold tracking-tight xl:text-4xl" :style="{ color: activeSkin.ink }">
              {{ title || bi('暂无播放', 'Nothing playing') }}
            </h1>
            <p class="mt-1.5 truncate text-xs uppercase tracking-[0.24em]" :style="secondaryInkStyle">
              {{ artist || bi('选择一首歌开始', 'Choose a track to play') }} <span v-if="album">· {{ album }}</span>
            </p>
          </div>

          <LyricsDisplay
            v-if="trackId"
            :key="`deck-${trackId}`"
            :track-id="trackId"
            :current-time="lyricDisplayTime"
            :is-visible="true"
            :show-header="false"
            align="left"
            :theme="activeSkin.lightText ? 'apple-music' : 'canvas-light'"
            class="lyrics-canvas-lyrics mask-gradient min-h-0 flex-1"
            @seek="seekFromLyric"
          />
        </section>
      </div>
    </div>
  </div>

  <div class="lyrics-classic relative h-full w-full overflow-hidden bg-black" v-else>
    <!-- Dynamic fluid background (Simulated Color Extraction) -->
    <img
      v-if="artwork && !coverFailed"
      referrerpolicy="no-referrer"
      :src="artworkUrl(artwork)"
      alt=""
      aria-hidden="true"
      class="absolute inset-0 h-full w-full scale-110 transform object-cover opacity-60 blur-[100px] filter transition-all duration-1000 ease-in-out"
      @error="coverFailed = true"
    />
    <div v-else class="absolute inset-0 bg-gradient-to-br from-[#667eea] to-[#764ba2] opacity-60"></div>

    <!-- Gradient Overlay: Shows color at top, fades to solid black at bottom -->
    <div class="absolute inset-0 bg-gradient-to-b from-black/10 via-black/40 to-black"></div>

    <!-- Animated background particles (enhanced) -->
    <div class="pointer-events-none absolute inset-0 overflow-hidden opacity-40">
      <div class="animate-pulse absolute left-1/4 top-1/4 h-[600px] w-[600px] rounded-full bg-gradient-to-r from-blue-500/30 to-purple-500/30 blur-[120px]"></div>
      <div class="animate-pulse absolute bottom-1/3 right-1/3 h-[500px] w-[500px] rounded-full bg-gradient-to-r from-pink-500/30 to-orange-500/30 blur-[100px]" style="animation-delay: 2s;"></div>
      <div class="animate-pulse absolute right-1/4 top-1/2 h-[400px] w-[400px] rounded-full bg-gradient-to-r from-green-500/20 to-teal-500/20 blur-[80px]" style="animation-delay: 4s;"></div>
    </div>

    <div class="relative z-10 flex h-full flex-col">
      <!-- Minimal header (with unified Studio Theme button) -->
      <header class="relative flex flex-shrink-0 items-center justify-between px-6 py-3.5 md:px-10 md:py-4">
        <button
          @click="goBack"
          class="group grid h-9 w-9 place-items-center rounded-full bg-white/10 text-white/90 backdrop-blur-md transition-all duration-300 hover:bg-white/20 hover:text-white"
          :aria-label="bi('返回', 'Back')"
          :title="bi('返回', 'Back')"
        >
          <ArrowLeft :size="16" class="transition-transform group-hover:-translate-x-0.5" />
        </button>

        <div v-if="!isDemoMode" class="pointer-events-none absolute left-1/2 -translate-x-1/2 opacity-80 md:hidden">
          <div class="text-xs font-semibold uppercase tracking-wider text-white">Now Playing</div>
        </div>

        <div class="lyrics-canvas flex shrink-0 items-center" data-skin-tone="dark">
          <button
            type="button"
            class="canvas-pill inline-flex h-9 items-center gap-1.5 rounded-full px-3 text-xs font-medium backdrop-blur-md transition-transform hover:scale-105 active:scale-95"
            :data-active="studioOpen ? 'true' : undefined"
            :aria-expanded="studioOpen"
            :aria-label="bi('打开主题与布局工坊', 'Open theme and layout studio')"
            :title="bi('切换主题、布局与背景皮肤', 'Switch theme, layout & backdrop skin')"
            @click="toggleStudio"
          >
            <Palette :size="14" />
            <span>{{ t('lyrics.theme') }}</span>
          </button>
        </div>
      </header>

      <!-- Main content -->
      <div class="mx-auto flex min-h-0 w-full max-w-7xl flex-1 flex-col items-center justify-center gap-4 px-4 pb-4 md:flex-row md:items-center md:gap-12 md:px-10 md:pb-6">
        <!-- Left Side: Album Art & Info (Desktop) -->
        <div class="hidden h-full min-h-0 w-full max-w-[360px] flex-col justify-center gap-4 md:flex lg:max-w-[400px] lg:gap-5">
          <div class="relative mx-auto aspect-square w-full max-w-[min(100%,42vh)] flex-shrink-0 overflow-hidden rounded-2xl shadow-2xl ring-1 ring-white/10">
            <img
              v-if="artwork && !coverFailed"
              referrerpolicy="no-referrer"
              :src="artworkUrl(artwork)"
              :alt="title"
              class="h-full w-full object-cover transition-transform duration-700 hover:scale-105"
              @error="coverFailed = true"
            />
            <div v-else class="flex h-full w-full items-center justify-center bg-gradient-to-br from-gray-800 to-gray-900">
              <Music2 :size="56" class="text-white/20" />
            </div>
          </div>

          <div class="flex-shrink-0 space-y-1">
            <h1 class="line-clamp-2 text-2xl font-bold leading-tight tracking-tight text-white lg:text-3xl">
              {{ title || bi('暂无播放', 'Nothing playing') }}
            </h1>
            <div class="line-clamp-1 text-base font-medium text-white/60 lg:text-lg">
              {{ artist }}
            </div>
            <div class="line-clamp-1 text-sm font-medium text-white/40">
              {{ album }}
            </div>
          </div>

          <div class="rounded-2xl border border-white/5 bg-white/10 p-4 shadow-xl backdrop-blur-md lg:p-5">
            <div class="mb-3 flex items-center gap-3 font-mono text-xs text-white/50 lg:mb-4">
              <span class="w-10 text-right">{{ formatTime(displayTime) }}</span>
              <div class="group relative h-1 flex-1 cursor-pointer rounded-full bg-white/10" @click="seekTo">
                <div class="absolute left-0 top-0 h-full rounded-full bg-white opacity-80 transition-all group-hover:opacity-100" :style="{ width: `${progressPercent}%` }"></div>
                <div class="absolute top-1/2 h-3 w-3 -translate-y-1/2 rounded-full bg-white opacity-0 shadow-lg transition-opacity group-hover:opacity-100" :style="{ left: `${progressPercent}%`, transform: 'translate(-50%, -50%)' }"></div>
              </div>
              <span class="w-10">{{ formatTime(duration) }}</span>
            </div>

            <div class="flex items-center justify-between">
              <div class="flex items-center gap-1.5">
                <button
                  type="button"
                  @click="cyclePlaybackMode"
                  :class="[
                    'rounded-full p-2 transition-colors hover:bg-white/10 active:scale-95',
                    playbackMode !== 'list' ? 'bg-white/10 text-blue-400' : 'text-white/40 hover:text-white',
                  ]"
                  :title="playbackModeTitle"
                  :aria-label="bi('播放模式', 'Playback mode')"
                >
                  <component :is="playbackModeIcon" :size="18" />
                </button>

                <button
                  type="button"
                  @click="toggleLike"
                  :class="[
                    'rounded-full p-2 transition-colors hover:bg-white/10 active:scale-95',
                    isLiked ? 'text-red-500' : 'text-white/40 hover:text-white',
                  ]"
                  :title="bi('收藏', 'Bookmark')"
                >
                  <Heart :size="18" :fill="isLiked ? 'currentColor' : 'none'" />
                </button>
              </div>

              <div class="flex items-center gap-4">
                <button @click="skipBackward" class="transform p-2 text-white/70 transition-colors duration-200 hover:scale-110 hover:text-white active:scale-95" :aria-label="t('player.prev')">
                  <SkipBack :size="24" fill="currentColor" />
                </button>

                <button @click="togglePlayPause" class="rounded-full bg-white p-3.5 text-black shadow-lg transition-all hover:scale-105 active:scale-95" :aria-label="isPlaying ? t('player.pause') : t('player.play')">
                  <Play v-if="!isPlaying" :size="24" fill="currentColor" class="ml-0.5" />
                  <Pause v-else :size="24" fill="currentColor" />
                </button>

                <button @click="skipForward" class="transform p-2 text-white/70 transition-colors duration-200 hover:scale-110 hover:text-white active:scale-95" :aria-label="t('player.next')">
                  <SkipForward :size="24" fill="currentColor" />
                </button>
              </div>

              <div class="flex min-w-[72px] items-center justify-end gap-1.5">
                <button
                  v-if="trackId"
                  type="button"
                  @click="toggleLyricOffset"
                  :class="[
                    'inline-flex items-center justify-center rounded-full transition-colors hover:bg-white/10 active:scale-95',
                    lyricOffsetSec !== 0 ? 'gap-1 px-2 py-1.5 font-mono text-[11px] font-semibold tabular-nums' : 'p-2',
                    lyricOffsetOpen || lyricOffsetSec !== 0 ? 'bg-white/15 text-blue-300' : 'text-white/50 hover:text-white',
                  ]"
                  :aria-expanded="lyricOffsetOpen"
                  :aria-label="bi(`歌词时间偏移 (${formattedLyricOffset})`, `Lyric timing offset (${formattedLyricOffset})`)"
                  :title="bi(`歌词时间偏移：${formattedLyricOffset}`, `Lyric timing offset: ${formattedLyricOffset}`)"
                >
                  <Clock :size="16" class="shrink-0" />
                  <span v-if="lyricOffsetSec !== 0">{{ formattedLyricOffset }}</span>
                </button>
                <button
                  v-if="canUseEffects"
                  type="button"
                  @click="toggleFx"
                  :class="[
                    'rounded-full p-2 transition-colors hover:bg-white/10 active:scale-95',
                    fxOpen ? 'bg-white/10 text-blue-400' : 'text-white/50 hover:text-white',
                  ]"
                  :aria-label="t('player.fx')"
                  :title="t('player.fx')"
                >
                  <SlidersHorizontal :size="18" />
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- Right Side: Lyrics -->
        <div class="relative flex h-full min-h-0 min-w-0 w-full max-w-5xl flex-1 flex-col">
          <LyricsDisplay
            :key="trackId"
            :track-id="trackId"
            :current-time="lyricDisplayTime"
            :is-visible="true"
            :show-header="false"
            theme="apple-music"
            class="mask-gradient selectable flex-1 pb-32 md:pb-0"
            @seek="seekFromLyric"
          />

          <!-- Mobile Player Controls (Fixed Bottom) -->
          <div class="fixed bottom-0 left-0 right-0 z-50 bg-gradient-to-t from-black via-black/80 to-transparent p-4 pb-[calc(env(safe-area-inset-bottom)+1rem)] md:hidden">
            <div class="rounded-2xl border border-white/5 bg-white/10 p-4 shadow-2xl backdrop-blur-xl">
              <div class="mb-4 flex items-center justify-between gap-2">
                <div class="min-w-0 flex-1">
                  <div class="truncate text-lg font-bold text-white">{{ title }}</div>
                  <div class="truncate text-sm text-white/60">{{ artist }}</div>
                </div>
                <div class="flex shrink-0 items-center gap-1">
                  <button
                    v-if="trackId"
                    type="button"
                    @click="toggleLyricOffset"
                    :class="[
                      'inline-flex items-center justify-center rounded-full transition-colors active:scale-95',
                      lyricOffsetSec !== 0 ? 'gap-1 px-2 py-1.5 font-mono text-[11px] font-semibold tabular-nums' : 'p-2',
                      lyricOffsetOpen || lyricOffsetSec !== 0 ? 'bg-white/15 text-blue-300' : 'text-white/50 hover:text-white',
                    ]"
                    :aria-expanded="lyricOffsetOpen"
                    :aria-label="bi(`歌词时间偏移 (${formattedLyricOffset})`, `Lyric timing offset (${formattedLyricOffset})`)"
                    :title="bi(`歌词时间偏移：${formattedLyricOffset}`, `Lyric timing offset: ${formattedLyricOffset}`)"
                  >
                    <Clock :size="18" class="shrink-0" />
                    <span v-if="lyricOffsetSec !== 0">{{ formattedLyricOffset }}</span>
                  </button>
                  <button
                    @click="toggleLike"
                    :class="[
                      'p-2 transition-colors',
                      isLiked ? 'text-red-500' : 'text-white/40 hover:text-white',
                    ]"
                  >
                    <Heart :size="24" :fill="isLiked ? 'currentColor' : 'none'" />
                  </button>
                </div>
              </div>

              <div class="relative mb-4 h-1 cursor-pointer rounded-full bg-white/10" @click="seekTo">
                <div class="absolute left-0 top-0 h-full rounded-full bg-white" :style="{ width: `${progressPercent}%` }"></div>
              </div>

              <div class="flex items-center justify-around">
                <button
                  type="button"
                  @click="cyclePlaybackMode"
                  :class="[
                    'rounded-full p-2 transition-colors active:scale-95',
                    playbackMode !== 'list' ? 'bg-white/10 text-blue-400' : 'text-white/50 hover:text-white',
                  ]"
                  :title="playbackModeTitle"
                  :aria-label="bi('播放模式', 'Playback mode')"
                >
                  <component :is="playbackModeIcon" :size="20" />
                </button>
                <button @click="skipBackward" class="p-2 text-white/80 transition-transform active:scale-95" :aria-label="t('player.prev')">
                  <SkipBack :size="24" fill="currentColor" />
                </button>
                <button @click="togglePlayPause" class="rounded-full bg-white p-3 text-black shadow-lg transition-transform active:scale-95" :aria-label="isPlaying ? t('player.pause') : t('player.play')">
                  <Play v-if="!isPlaying" :size="24" fill="currentColor" class="ml-0.5" />
                  <Pause v-else :size="24" fill="currentColor" />
                </button>
                <button @click="skipForward" class="p-2 text-white/80 transition-transform active:scale-95" :aria-label="t('player.next')">
                  <SkipForward :size="24" fill="currentColor" />
                </button>
                <button
                  v-if="canUseEffects"
                  type="button"
                  @click="toggleFx"
                  :class="[
                    'rounded-full p-2 transition-colors active:scale-95',
                    fxOpen ? 'bg-white/10 text-blue-400' : 'text-white/50 hover:text-white',
                  ]"
                  :aria-label="t('player.fx')"
                  :title="t('player.fx')"
                >
                  <SlidersHorizontal :size="20" />
                </button>
                <span v-else class="w-9" aria-hidden="true" />
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>

    <!-- Unified Ambient Studio Drawer (accessible from both canvas skins and classic mode) -->
    <div
      class="lyrics-canvas"
      :data-skin-tone="skinTone"
    >
      <div
        v-if="studioOpen"
        class="fixed inset-0 z-30"
        aria-hidden="true"
        @click="studioOpen = false"
      />
      <Transition name="studio-drawer">
        <div
          v-if="studioOpen"
          class="studio-drawer-scroll fixed inset-x-3 bottom-3 z-40 max-h-[74vh] overflow-y-auto rounded-2xl sm:inset-x-auto sm:bottom-5 sm:right-5 sm:top-16 sm:max-h-none sm:w-[352px]"
        >
          <CanvasStudioPanel
            :skin-id="playerSkin"
            :layout-id="activeLayout"
            :mode="activeSkin.mode"
            :skin="activeSkin"
            :active-preset-id="activeOverride?.presetId"
            :customized="isSkinCustomized"
            :light-text="isCanvasSkin ? activeSkin.lightText : true"
            :cover-sync="coverSync"
            :cover-sync-status="coverSyncStatus"
            @select-skin="selectSkin"
            @select-layout="selectLayout"
            @select-preset="handleStudioPreset"
            @update-override="handleStudioOverride"
            @toggle-cover-sync="toggleCoverSync"
            @open-themes="openThemesPage"
            @reset="handleStudioReset"
            @close="studioOpen = false"
          />
        </div>
      </Transition>

      <!-- Lyric Timing Offset Popover (merged & relocated next to transport utility controls) -->
      <Teleport to="body">
        <div
          v-if="lyricOffsetOpen"
          class="fixed inset-0 z-[65]"
          aria-hidden="true"
          @click="lyricOffsetOpen = false"
        />
        <Transition name="studio-drawer">
          <div
            v-if="lyricOffsetOpen"
            class="lyrics-canvas-portal fixed inset-x-3 bottom-3 z-[70] rounded-2xl shadow-2xl sm:inset-x-auto sm:bottom-5 sm:right-5 sm:w-[316px]"
            :data-skin-tone="skinTone"
          >
            <div class="canvas-studio-panel rounded-2xl p-4">
              <div class="mb-3 flex items-center justify-between gap-2">
                <div class="flex items-center gap-2">
                  <Clock :size="15" class="opacity-80" />
                  <span class="text-sm font-semibold">{{ bi('歌词时间偏移', 'Lyric Timing Offset') }}</span>
                </div>
                <div class="flex items-center gap-1.5">
                  <button
                    type="button"
                    class="canvas-pill inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-medium transition-opacity disabled:cursor-not-allowed disabled:opacity-40"
                    :disabled="lyricOffsetSec === 0"
                    @click="resetLyricOffset"
                  >
                    <RotateCcw :size="11" />
                    <span>{{ bi('重置', 'Reset') }}</span>
                  </button>
                  <button
                    type="button"
                    class="canvas-pill grid h-7 w-7 place-items-center rounded-full"
                    :aria-label="bi('关闭歌词偏移面板', 'Close lyric offset panel')"
                    :title="bi('关闭', 'Close')"
                    @click="lyricOffsetOpen = false"
                  >
                    <X :size="14" />
                  </button>
                </div>
              </div>

              <div class="flex items-center justify-between gap-2">
                <button
                  type="button"
                  class="canvas-pill inline-flex h-9 flex-1 items-center justify-center rounded-xl text-xs font-semibold transition-all active:scale-95 disabled:cursor-not-allowed disabled:opacity-40"
                  :disabled="lyricOffsetSec <= LYRIC_OFFSET_MIN"
                  :title="bi('歌词延后 0.5 秒 (-0.5s)', 'Shift lyrics -0.5s')"
                  @click="nudgeLyricOffset(-LYRIC_OFFSET_STEP)"
                >
                  -0.5s
                </button>
                <div class="min-w-[4.5rem] text-center font-mono text-base font-bold tabular-nums">
                  {{ formattedLyricOffset }}
                </div>
                <button
                  type="button"
                  class="canvas-pill inline-flex h-9 flex-1 items-center justify-center rounded-xl text-xs font-semibold transition-all active:scale-95 disabled:cursor-not-allowed disabled:opacity-40"
                  :disabled="lyricOffsetSec >= LYRIC_OFFSET_MAX"
                  :title="bi('歌词提前 0.5 秒 (+0.5s)', 'Shift lyrics +0.5s')"
                  @click="nudgeLyricOffset(LYRIC_OFFSET_STEP)"
                >
                  +0.5s
                </button>
              </div>

              <div class="mt-3.5">
                <input
                  type="range"
                  :min="LYRIC_OFFSET_MIN"
                  :max="LYRIC_OFFSET_MAX"
                  :step="LYRIC_OFFSET_STEP"
                  :value="lyricOffsetSec"
                  :aria-label="bi('歌词时间偏移滑块', 'Lyric timing offset slider')"
                  class="canvas-studio-range h-1.5 w-full cursor-pointer appearance-none rounded-full bg-current/20"
                  @input="setLyricOffset(Number(($event.target as HTMLInputElement).value))"
                />
                <div class="mt-1 flex items-center justify-between font-mono text-[10px] opacity-60">
                  <span>-15s</span>
                  <span>0s</span>
                  <span>+15s</span>
                </div>
              </div>

              <p class="mt-2.5 text-[11px] leading-relaxed opacity-70">
                {{ bi('正值提前歌词，负值延后歌词；按曲目自动记住。', 'Positive advances lyrics, negative delays them; saved per track.') }}
              </p>
            </div>
          </div>
        </Transition>
      </Teleport>

      <!-- Audio Effects Floating Drawer (aligned with Ambient Studio styling) -->
      <Teleport to="body">
        <div
          v-if="fxOpen"
          class="fixed inset-0 z-[65]"
          aria-hidden="true"
          @click="fxOpen = false"
        />
        <Transition name="studio-drawer">
          <div
            v-if="fxOpen"
            class="lyrics-canvas-portal studio-drawer-scroll fixed inset-x-3 bottom-3 z-[70] max-h-[min(calc(100dvh-2.5rem),540px)] overflow-y-auto rounded-2xl shadow-2xl sm:inset-x-auto sm:bottom-5 sm:right-5 sm:w-[352px]"
            :data-skin-tone="skinTone"
          >
            <AudioEffectsCard
              ref="audioEffectsRef"
              compact
              closable
              surface="canvas"
              @close="fxOpen = false"
            />
          </div>
        </Transition>
      </Teleport>
    </div>
    <FloatingErrorToast :message="actionError" />
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  Bookmark,
  Check,
  Clock,
  Command,
  Compass,
  CornerDownLeft,
  Keyboard,
  ListMusic,
  ListPlus,
  Loader2,
  Maximize2,
  Music,
  Palette,
  Pause,
  Play,
  Search,
  Settings,
  Shuffle,
  SkipForward,
  Sparkles,
  Square,
  X,
} from 'lucide-vue-next'
import { apiGet, apiPost, apiPut } from '../api'
import { formatSourceBadge, translateTheme, useI18n } from '../i18n'
import { applyTheme, getCurrentTheme, THEMES, type ThemeId, type ThemeOption } from '../theme'
import { artworkUrl } from '../utils/artwork'
import { buildNeteaseQueuePayload } from '../utils/queue'
import { qqmusicQualityPayload } from '../utils/qqmusicQuality'
import { emitActionFeedback, useActionFeedback } from '../composables/useActionFeedback'

const props = defineProps<{
  open: boolean
}>()

const emit = defineEmits<{
  (e: 'close'): void
  (e: 'open-queue-drawer'): void
  (e: 'open-shortcuts'): void
}>()

const router = useRouter()
const { bi } = useI18n()

type SearchSource = 'netease' | 'qqmusic' | 'kugou'

interface PaletteTrack {
  key: string
  source: SearchSource
  title: string
  artist: string
  album: string
  cover: string
  durationMs?: number
  raw: any
}

interface PaletteItem {
  id: string
  section: 'tracks' | 'actions' | 'fx' | 'themes'
  title: string
  subtitle?: string
  badge?: string
  shortcut?: string
  icon?: any
  track?: PaletteTrack
  theme?: ThemeOption
  active?: boolean
  run: () => Promise<void> | void
}

interface FeatureFlags {
  netease_enabled: boolean
  qqmusic_enabled: boolean
  kugou_enabled: boolean
}

const FX_PRESETS = [
  { id: 'none', labelZh: '纯净（无预设）', labelEn: 'Pure (No FX)', hintZh: '关闭音效预设', hintEn: 'Clear active FX preset', keywords: 'none pure clean off reset fx 音效 纯净 关闭 原声' },
  { id: 'bass_boost', labelZh: '重低音', labelEn: 'Bass Boost', hintZh: '强化低频下潜与鼓点', hintEn: 'Punchy low-end bass boost', keywords: 'bass boost low fx 音效 重低音 低音' },
  { id: 'nightcore', labelZh: 'Nightcore', labelEn: 'Nightcore', hintZh: '提高速度与音调', hintEn: 'Faster tempo & brighter pitch', keywords: 'nightcore fast pitch fx 音效 加速 升调' },
  { id: 'slowed_reverb', labelZh: '慢放混响', labelEn: 'Slowed + Reverb', hintZh: '放慢节奏并叠加宽广混响', hintEn: 'Slower tempo with lush reverb', keywords: 'slowed reverb slow fx 音效 慢放 混响' },
  { id: '8d', labelZh: '8D 环绕', labelEn: '8D Surround', hintZh: '左右声像自动环绕旋转', hintEn: 'Auto-rotating 8D surround pan', keywords: '8d surround pan stereo fx 音效 环绕 立体声' },
  { id: 'karaoke', labelZh: '消人声伴奏', labelEn: 'Karaoke', hintZh: '削弱居中人声保留伴奏', hintEn: 'Attenuates center vocals', keywords: 'karaoke ktv vocal instrumental fx 音效 伴奏 消人声' },
  { id: 'vaporwave', labelZh: '蒸汽波', labelEn: 'Vaporwave', hintZh: '降速降调搭配复古氛围', hintEn: 'Retro slowed pitch & ambience', keywords: 'vaporwave retro lo-fi fx 音效 蒸汽波 复古' },
] as const

const inputRef = ref<HTMLInputElement | null>(null)
const listRef = ref<HTMLElement | null>(null)
const query = ref('')
const activeIndex = ref(0)
const currentThemeId = ref<ThemeId>(getCurrentTheme())
const isPlaying = ref(false)
const isShuffled = ref(false)
const busyItemId = ref('')
const trackFeedback = useActionFeedback()
const feedbackMsg = ref('')
const errorMsg = ref('')

const featuresLoaded = ref(false)
const features = ref<FeatureFlags>({
  netease_enabled: true,
  qqmusic_enabled: true,
  kugou_enabled: false,
})

const trackResults = ref<PaletteTrack[]>([])
const searchingTracks = ref(false)
let searchDebounceTimer: number | null = null
let searchSeq = 0

function formatMs(ms?: number): string {
  if (!ms || !Number.isFinite(ms) || ms <= 0) return ''
  const totalSec = Math.floor(ms / 1000)
  const mins = Math.floor(totalSec / 60)
  const secs = totalSec % 60
  return `${mins}:${secs.toString().padStart(2, '0')}`
}

function matchesQuery(q: string, haystack: string): boolean {
  if (!q) return true
  const tokens = q.toLowerCase().split(/\s+/).filter(Boolean)
  const target = haystack.toLowerCase()
  return tokens.every((token) => target.includes(token))
}

function showError(msg: string) {
  errorMsg.value = msg
  feedbackMsg.value = ''
}

function showFeedback(msg: string) {
  feedbackMsg.value = msg
  errorMsg.value = ''
}

async function loadMetaOnOpen() {
  currentThemeId.value = getCurrentTheme()
  const jobs: Promise<void>[] = []

  if (!featuresLoaded.value) {
    jobs.push(
      apiGet<any>('/features')
        .then((res) => {
          features.value = {
            netease_enabled: res?.netease_enabled !== false,
            qqmusic_enabled: res?.qqmusic_enabled !== false,
            kugou_enabled: Boolean(res?.kugou_enabled),
          }
          featuresLoaded.value = true
        })
        .catch(() => {
          featuresLoaded.value = true
        }),
    )
  }

  jobs.push(
    apiGet<any>('/voice/status')
      .then((status) => {
        isPlaying.value = status?.state === 'playing'
        isShuffled.value = Boolean(status?.is_shuffled ?? false)
      })
      .catch(() => {
        // Ignore status check failures inside palette.
      }),
  )

  await Promise.all(jobs)
}

function normalizeNeteaseSongs(songs: any[]): PaletteTrack[] {
  return songs.slice(0, 5).map((song) => {
    const artists = (song?.ar || song?.artists || [])
      .map((a: any) => a?.name || '')
      .filter(Boolean)
      .join(' / ')
    const album = song?.al?.name || (typeof song?.album === 'string' ? song.album : song?.album?.name) || ''
    const cover = song?.al?.picUrl || song?.al?.pic_url || song?.album?.picUrl || song?.picUrl || ''
    const rawDuration = typeof song?.dt === 'number' ? song.dt : song?.duration
    return {
      key: `netease:${song?.id}`,
      source: 'netease',
      title: String(song?.name || song?.id || ''),
      artist: artists || bi('未知歌手', 'Unknown Artist'),
      album,
      cover,
      durationMs: typeof rawDuration === 'number' && rawDuration > 0 ? rawDuration : undefined,
      raw: song,
    }
  })
}

function normalizeQqSongs(songs: any[]): PaletteTrack[] {
  return songs.slice(0, 5).map((song) => {
    const artists = (song?.singer || song?.ar || [])
      .map((a: any) => a?.name || '')
      .filter(Boolean)
      .join(' / ')
    const album = song?.album?.name || song?.al?.name || ''
    const cover = song?.artwork || song?.al?.picUrl || song?.cover || ''
    const durationMs =
      typeof song?.dt === 'number' && song.dt > 0
        ? song.dt
        : typeof song?.interval === 'number' && song.interval > 0
          ? song.interval * 1000
          : undefined
    return {
      key: `qqmusic:${song?.mid || song?.songmid || song?.id}`,
      source: 'qqmusic',
      title: String(song?.name || song?.title || ''),
      artist: artists || bi('未知歌手', 'Unknown Artist'),
      album,
      cover,
      durationMs,
      raw: song,
    }
  })
}

function normalizeKugouSongs(songs: any[]): PaletteTrack[] {
  return songs.slice(0, 5).map((song) => ({
    key: `kugou:${song?.id}`,
    source: 'kugou',
    title: String(song?.name || song?.title || ''),
    artist: String(song?.artist || '') || bi('未知歌手', 'Unknown Artist'),
    album: String(song?.album || ''),
    cover: String(song?.cover_url || ''),
    durationMs: typeof song?.duration_ms === 'number' && song.duration_ms > 0 ? song.duration_ms : undefined,
    raw: song,
  }))
}

async function runInstantTrackSearch(rawKeyword: string) {
  const keyword = rawKeyword.trim()
  if (keyword.length < 2) {
    trackResults.value = []
    searchingTracks.value = false
    return
  }

  const seq = ++searchSeq
  searchingTracks.value = true

  const providers: SearchSource[] = []
  if (features.value.netease_enabled) providers.push('netease')
  if (features.value.qqmusic_enabled) providers.push('qqmusic')
  if (features.value.kugou_enabled) providers.push('kugou')

  try {
    let found: PaletteTrack[] = []
    for (const provider of providers) {
      if (seq !== searchSeq) return
      try {
        if (provider === 'netease') {
          const res = await apiGet<{ raw?: any }>(
            `/search?keywords=${encodeURIComponent(keyword)}&limit=5&offset=0`,
          )
          const songs = res?.raw?.result?.songs || []
          if (Array.isArray(songs) && songs.length) {
            found = normalizeNeteaseSongs(songs)
            break
          }
        } else if (provider === 'qqmusic') {
          const res = await apiGet<{ songs?: any[] }>(
            `/qqmusic/search/songs?keywords=${encodeURIComponent(keyword)}&limit=5&page=1`,
          )
          const songs = res?.songs || []
          if (Array.isArray(songs) && songs.length) {
            found = normalizeQqSongs(songs)
            break
          }
        } else if (provider === 'kugou') {
          const res = await apiGet<{ songs?: any[] }>(
            `/kugou/search?keywords=${encodeURIComponent(keyword)}&limit=5&page=1`,
          )
          const songs = res?.songs || []
          if (Array.isArray(songs) && songs.length) {
            found = normalizeKugouSongs(songs)
            break
          }
        }
      } catch {
        // Fall through to the next enabled music source.
      }
    }
    if (seq === searchSeq) {
      trackResults.value = found
    }
  } finally {
    if (seq === searchSeq) {
      searchingTracks.value = false
    }
  }
}

async function enqueueTrack(track: PaletteTrack, playNow: boolean) {
  const opKey = `${track.key}:${playNow ? 'play' : 'add'}`
  if (trackFeedback.isPending(opKey)) return
  errorMsg.value = ''
  await trackFeedback.run(
    opKey,
    async () => {
      if (track.source === 'netease') {
        await apiPost('/queue/netease', buildNeteaseQueuePayload(track.raw, playNow))
      } else if (track.source === 'qqmusic') {
        await apiPost('/queue/qqmusic', {
          song_mid: String(track.raw?.mid || track.raw?.songmid || ''),
          title: track.title,
          artist: track.artist,
          play_now: playNow,
          ...qqmusicQualityPayload(),
          album_mid: String(track.raw?.album?.mid || track.raw?.albummid || ''),
          duration_ms: track.durationMs,
        })
      } else {
        await apiPost('/queue/kugou', {
          song_id: track.raw?.id,
          title: track.title,
          artist: track.artist,
          album: track.album,
          duration_ms: track.durationMs,
          cover_url: track.cover,
          play_now: playNow,
        })
      }

      if (playNow) {
        emitActionFeedback({
          action: 'play',
          title: track.title,
          count: 1,
          message: bi(`正在播放「${track.title}」`, `Now playing "${track.title}"`),
        })
        emit('close')
      } else {
        const msg = bi(`已加入队列：${track.title}`, `Added to queue: ${track.title}`)
        showFeedback(msg)
        emitActionFeedback({
          action: 'queue',
          title: track.title,
          count: 1,
          message: msg,
        })
      }
    },
    {
      onError(err: any) {
        showError(String(err?.message ?? err))
      },
    },
  )
}

async function runVoiceAction(id: string, fn: () => Promise<void>, closeAfter = true) {
  if (busyItemId.value) return
  busyItemId.value = id
  errorMsg.value = ''
  try {
    await fn()
    if (closeAfter) emit('close')
  } catch (err: any) {
    showError(String(err?.message ?? err))
  } finally {
    busyItemId.value = ''
  }
}

const quickActionItems = computed<PaletteItem[]>(() => {
  const q = query.value.trim()
  const rawActions: Array<PaletteItem & { keywords: string }> = [
    {
      id: 'action:play-pause',
      section: 'actions',
      title: isPlaying.value ? bi('暂停播放', 'Pause Playback') : bi('播放 / 继续', 'Play / Resume'),
      subtitle: bi('切换当前曲目播放状态', 'Toggle active playback'),
      shortcut: 'Space',
      icon: isPlaying.value ? Pause : Play,
      keywords: 'play pause resume toggle 播放 暂停 继续',
      run: () =>
        runVoiceAction('action:play-pause', async () => {
          if (isPlaying.value) {
            await apiPost('/voice/pause', {})
            isPlaying.value = false
          } else {
            await apiPost('/voice/play', {})
            isPlaying.value = true
          }
        }),
    },
    {
      id: 'action:next',
      section: 'actions',
      title: bi('切歌 / 下一首', 'Skip Next Track'),
      subtitle: bi('跳过当前歌曲播放下一首', 'Advance to the next track in queue'),
      shortcut: 'N',
      icon: SkipForward,
      keywords: 'next skip forward 切歌 下一首 跳过',
      run: () =>
        runVoiceAction('action:next', async () => {
          await apiPost('/voice/next', {})
        }),
    },
    {
      id: 'action:stop',
      section: 'actions',
      title: bi('停止播放', 'Stop Playback'),
      subtitle: bi('停止当前音频输出', 'Stop bot audio output'),
      icon: Square,
      keywords: 'stop halt 停止 结束',
      run: () =>
        runVoiceAction('action:stop', async () => {
          await apiPost('/voice/stop', {})
          isPlaying.value = false
        }),
    },
    {
      id: 'action:shuffle',
      section: 'actions',
      title: isShuffled.value ? bi('关闭随机播放', 'Disable Shuffle') : bi('开启随机播放', 'Toggle Shuffle'),
      subtitle: bi('切换队列随机播放模式', 'Toggle shuffle playback mode'),
      icon: Shuffle,
      active: isShuffled.value,
      keywords: 'shuffle random mode 随机 播放模式',
      run: () =>
        runVoiceAction('action:shuffle', async () => {
          const next = !isShuffled.value
          await apiPost('/voice/shuffle', { enabled: next })
          isShuffled.value = next
        }),
    },
    {
      id: 'action:queue-drawer',
      section: 'actions',
      title: bi('打开迷你队列抽屉', 'Open Queue Drawer'),
      subtitle: bi('右侧滑出当前播放与待播列表', 'Slide open upcoming tracks drawer'),
      shortcut: 'Q',
      icon: ListMusic,
      keywords: 'queue drawer mini up next 队列 抽屉 迷你队列',
      run: () => {
        emit('close')
        emit('open-queue-drawer')
      },
    },
    {
      id: 'action:fullscreen-player',
      section: 'actions',
      title: bi('全屏歌词播放器', 'Open Fullscreen Player'),
      subtitle: bi('切换到黑胶 / 磁带 / AMLL 全景歌词页', 'Switch to panoramic lyrics player'),
      shortcut: 'L',
      icon: Maximize2,
      keywords: 'lyrics fullscreen player vinyl amll deck 歌词 全屏 播放器',
      run: () => {
        emit('close')
        void router.push('/lyrics')
      },
    },
    {
      id: 'action:shortcuts',
      section: 'actions',
      title: bi('键盘快捷键帮助', 'Keyboard Shortcuts'),
      subtitle: bi('查看全部全局快捷键说明', 'View all global keyboard shortcuts'),
      shortcut: '?',
      icon: Keyboard,
      keywords: 'shortcuts keyboard keys help 快捷键 键盘 帮助',
      run: () => {
        emit('close')
        emit('open-shortcuts')
      },
    },
    {
      id: 'nav:search',
      section: 'actions',
      title: bi('前往：搜索点歌', 'Go to Search'),
      subtitle: '/search',
      icon: Search,
      keywords: 'go navigate search discover 搜索 点歌 发现',
      run: () => {
        emit('close')
        void router.push('/search')
      },
    },
    {
      id: 'nav:queue',
      section: 'actions',
      title: bi('前往：播放队列', 'Go to Queue'),
      subtitle: '/queue',
      icon: ListMusic,
      keywords: 'go navigate queue playlist 播放队列 队列',
      run: () => {
        emit('close')
        void router.push('/queue')
      },
    },
    {
      id: 'nav:playlists',
      section: 'actions',
      title: bi('前往：推荐歌单', 'Go to Playlists'),
      subtitle: '/playlists',
      icon: Compass,
      keywords: 'go navigate playlists discover 歌单 推荐',
      run: () => {
        emit('close')
        void router.push('/playlists')
      },
    },
    {
      id: 'nav:history',
      section: 'actions',
      title: bi('前往：播放历史', 'Go to History'),
      subtitle: '/history',
      icon: Clock,
      keywords: 'go navigate history recent 历史 最近播放',
      run: () => {
        emit('close')
        void router.push('/history')
      },
    },
    {
      id: 'nav:favorites',
      section: 'actions',
      title: bi('前往：本地收藏', 'Go to Favorites'),
      subtitle: '/favorites',
      icon: Bookmark,
      keywords: 'go navigate favorites bookmarks likes 收藏 喜欢',
      run: () => {
        emit('close')
        void router.push('/favorites')
      },
    },
    {
      id: 'nav:themes',
      section: 'actions',
      title: bi('前往：主题外观', 'Go to Themes'),
      subtitle: '/themes',
      icon: Palette,
      keywords: 'go navigate themes appearance skin 主题 外观 皮肤',
      run: () => {
        emit('close')
        void router.push('/themes')
      },
    },
    {
      id: 'nav:settings',
      section: 'actions',
      title: bi('前往：系统设置', 'Go to Settings'),
      subtitle: '/settings',
      icon: Settings,
      keywords: 'go navigate settings admin config 设置 配置 管理',
      run: () => {
        emit('close')
        void router.push('/settings')
      },
    },
  ]

  return rawActions.filter((item) => matchesQuery(q, `${item.title} ${item.subtitle || ''} ${item.keywords}`))
})

const fxItems = computed<PaletteItem[]>(() => {
  const q = query.value.trim()
  return FX_PRESETS.filter((fx) =>
    matchesQuery(q, `${fx.id} ${fx.labelZh} ${fx.labelEn} ${fx.hintZh} ${fx.hintEn} ${fx.keywords}`),
  ).map((fx) => ({
    id: `fx:${fx.id}`,
    section: 'fx',
    title: bi(`音效：${fx.labelZh}`, `FX: ${fx.labelEn}`),
    subtitle: bi(fx.hintZh, fx.hintEn),
    badge: fx.id,
    icon: Sparkles,
    run: () =>
      runVoiceAction(`fx:${fx.id}`, async () => {
        await apiPut('/voice/fx', { preset: fx.id })
      }),
  }))
})

const themeItems = computed<PaletteItem[]>(() => {
  const q = query.value.trim()
  return THEMES.filter((theme) => {
    const translated = translateTheme(theme.id, theme.name, theme.summary)
    const tone = theme.darkChrome ? 'dark 暗色 深色' : 'light 亮色 浅色'
    return matchesQuery(q, `theme 主题 ${theme.id} ${theme.name} ${translated.name} ${theme.summary} ${translated.summary} ${tone}`)
  }).map((theme) => {
    const translated = translateTheme(theme.id, theme.name, theme.summary)
    return {
      id: `theme:${theme.id}`,
      section: 'themes',
      title: bi(`主题：${theme.name}`, `Theme: ${translated.name}`),
      subtitle: translated.summary,
      theme,
      active: currentThemeId.value === theme.id,
      run: () => {
        applyTheme(theme.id)
        currentThemeId.value = theme.id
        emit('close')
      },
    }
  })
})

const trackItems = computed<PaletteItem[]>(() =>
  trackResults.value.map((track) => ({
    id: `track:${track.key}`,
    section: 'tracks',
    title: track.title,
    subtitle: track.artist,
    badge: formatSourceBadge(track.source),
    track,
    run: () => enqueueTrack(track, true),
  })),
)

const sections = computed(() => {
  const list: Array<{ key: PaletteItem['section']; label: string; items: PaletteItem[] }> = []
  if (trackItems.value.length) {
    list.push({
      key: 'tracks',
      label: bi('实时搜索曲目', 'Instant Track Results'),
      items: trackItems.value,
    })
  }
  if (quickActionItems.value.length) {
    list.push({
      key: 'actions',
      label: bi('快捷操作与导航', 'Quick Actions & Navigation'),
      items: quickActionItems.value,
    })
  }
  if (fxItems.value.length) {
    list.push({
      key: 'fx',
      label: bi('实时音效预设', 'Audio FX Presets'),
      items: fxItems.value,
    })
  }
  if (themeItems.value.length) {
    list.push({
      key: 'themes',
      label: bi('切换界面主题', 'Switch Theme'),
      items: themeItems.value,
    })
  }
  return list
})

const flatItems = computed<PaletteItem[]>(() => sections.value.flatMap((section) => section.items))

const itemIndexMap = computed(() => {
  const map = new Map<string, number>()
  flatItems.value.forEach((item, index) => map.set(item.id, index))
  return map
})

function scrollActiveIntoView() {
  void nextTick(() => {
    const container = listRef.value
    if (!container) return
    const activeEl = container.querySelector<HTMLElement>('[data-palette-active="true"]')
    activeEl?.scrollIntoView({ block: 'nearest' })
  })
}

function handlePaletteKeydown(event: KeyboardEvent) {
  if (!props.open) return

  if (event.key === 'Escape') {
    event.preventDefault()
    event.stopPropagation()
    emit('close')
    return
  }

  const total = flatItems.value.length
  if (!total) return

  if (event.key === 'ArrowDown') {
    event.preventDefault()
    activeIndex.value = (activeIndex.value + 1) % total
    scrollActiveIntoView()
    return
  }

  if (event.key === 'ArrowUp') {
    event.preventDefault()
    activeIndex.value = (activeIndex.value - 1 + total) % total
    scrollActiveIntoView()
    return
  }

  if (event.key === 'Enter' && !event.isComposing) {
    event.preventDefault()
    const item = flatItems.value[activeIndex.value]
    if (item) void item.run()
  }
}

watch(query, (val) => {
  activeIndex.value = 0
  errorMsg.value = ''
  if (searchDebounceTimer !== null) {
    window.clearTimeout(searchDebounceTimer)
    searchDebounceTimer = null
  }
  const trimmed = val.trim()
  if (trimmed.length < 2) {
    searchSeq += 1
    trackResults.value = []
    searchingTracks.value = false
    return
  }
  searchingTracks.value = true
  searchDebounceTimer = window.setTimeout(() => {
    searchDebounceTimer = null
    void runInstantTrackSearch(trimmed)
  }, 300)
})

watch(flatItems, (items) => {
  if (activeIndex.value >= items.length) {
    activeIndex.value = Math.max(0, items.length - 1)
  }
})

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      query.value = ''
      activeIndex.value = 0
      trackResults.value = []
      searchingTracks.value = false
      feedbackMsg.value = ''
      errorMsg.value = ''
      void loadMetaOnOpen()
      void nextTick(() => {
        inputRef.value?.focus()
      })
    } else if (searchDebounceTimer !== null) {
      window.clearTimeout(searchDebounceTimer)
      searchDebounceTimer = null
      searchSeq += 1
    }
  },
  { immediate: true },
)

onUnmounted(() => {
  if (searchDebounceTimer !== null) {
    window.clearTimeout(searchDebounceTimer)
    searchDebounceTimer = null
  }
})
</script>

<template>
  <Teleport to="body">
    <Transition name="cmd-palette">
      <div
        v-if="open"
        class="fixed inset-0 z-[95] flex items-start justify-center bg-black/55 px-3 pt-[8vh] backdrop-blur-sm sm:pt-[11vh]"
        role="dialog"
        aria-modal="true"
        :aria-label="bi('命令面板', 'Command Palette')"
        @click.self="emit('close')"
        @keydown="handlePaletteKeydown"
      >
        <div
          class="console-studio-panel flex w-full max-w-xl flex-col overflow-hidden rounded-2xl shadow-2xl"
        >
          <!-- Search input bar -->
          <div
            class="flex items-center gap-3 border-b px-4 py-3.5"
            style="border-color: var(--t-border, #e5e7eb);"
          >
            <Loader2
              v-if="searchingTracks"
              :size="18"
              class="shrink-0 animate-spin"
              style="color: var(--t-accent, #2563eb);"
            />
            <Search
              v-else
              :size="18"
              class="shrink-0"
              style="color: var(--t-muted, #6b7280);"
            />
            <input
              ref="inputRef"
              v-model="query"
              type="text"
              autocomplete="off"
              spellcheck="false"
              :placeholder="bi('输入歌名、音效预设、主题或快捷指令...', 'Search songs, FX presets, themes, or commands...')"
              class="min-w-0 flex-1 bg-transparent text-sm font-medium outline-none placeholder:opacity-60"
              style="color: var(--t-text, #111827);"
            />
            <button
              v-if="query"
              type="button"
              class="rounded-md p-1 transition-opacity hover:opacity-80"
              style="color: var(--t-muted, #6b7280);"
              :aria-label="bi('清空搜索', 'Clear search')"
              @click="query = ''; inputRef?.focus()"
            >
              <X :size="15" />
            </button>
            <button
              type="button"
              class="hidden rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-medium sm:inline-block"
              style="border-color: var(--t-border, #e5e7eb); background: var(--t-subtle, #f3f4f6); color: var(--t-muted, #6b7280);"
              @click="emit('close')"
            >
              Esc
            </button>
          </div>

          <!-- Feedback / Error banner -->
          <div
            v-if="errorMsg"
            class="border-b bg-red-500/10 px-4 py-2 text-xs text-red-500"
            style="border-color: var(--t-border, #e5e7eb);"
          >
            {{ errorMsg }}
          </div>
          <div
            v-else-if="feedbackMsg"
            class="border-b px-4 py-2 text-xs font-medium"
            style="border-color: var(--t-border, #e5e7eb); background: var(--t-accent-soft, #ecf3ff); color: var(--t-accent, #2563eb);"
          >
            {{ feedbackMsg }}
          </div>

          <!-- Results list -->
          <div
            ref="listRef"
            class="studio-drawer-scroll max-h-[min(60vh,460px)] overflow-y-auto px-2 py-2"
          >
            <template v-if="sections.length">
              <div
                v-for="section in sections"
                :key="section.key"
                class="mb-2 last:mb-0"
              >
                <div
                  class="px-2.5 pb-1 pt-1.5 text-[11px] font-semibold uppercase tracking-wider"
                  style="color: var(--t-muted, #6b7280);"
                >
                  {{ section.label }}
                </div>

                <div class="space-y-0.5">
                  <div
                    v-for="item in section.items"
                    :key="item.id"
                    role="option"
                    :aria-selected="itemIndexMap.get(item.id) === activeIndex"
                    :data-palette-active="itemIndexMap.get(item.id) === activeIndex ? 'true' : undefined"
                    class="cmd-item group flex cursor-pointer items-center gap-3 rounded-xl px-2.5 py-2 transition-colors"
                    :class="itemIndexMap.get(item.id) === activeIndex ? 'cmd-item-active' : ''"
                    @mouseenter="activeIndex = itemIndexMap.get(item.id) ?? 0"
                    @click="item.run()"
                  >
                    <!-- Track row -->
                    <template v-if="item.track">
                      <div
                        class="relative h-9 w-9 shrink-0 overflow-hidden rounded-lg"
                        style="background: var(--t-subtle, #eef1f6);"
                      >
                        <img
                          v-if="item.track.cover"
                          referrerpolicy="no-referrer"
                          :src="artworkUrl(item.track.cover)"
                          :alt="item.track.title"
                          class="h-full w-full object-cover"
                        />
                        <div v-else class="flex h-full w-full items-center justify-center opacity-60">
                          <Music :size="15" />
                        </div>
                      </div>
                      <div class="min-w-0 flex-1">
                        <div class="flex items-center gap-1.5">
                          <span class="truncate text-sm font-medium">{{ item.track.title }}</span>
                          <span
                            v-if="item.badge"
                            class="shrink-0 rounded px-1.5 py-0.5 text-[10px] font-semibold"
                            style="background: var(--t-subtle, #eef1f6); color: var(--t-muted, #6b7280);"
                          >
                            {{ item.badge }}
                          </span>
                        </div>
                        <div class="truncate text-xs opacity-65">
                          {{ item.track.artist }}
                          <span v-if="item.track.durationMs"> · {{ formatMs(item.track.durationMs) }}</span>
                        </div>
                      </div>
                      <div class="flex shrink-0 items-center gap-1" @click.stop>
                        <button
                          type="button"
                          class="ts-action-btn inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium transition-opacity hover:opacity-90 disabled:opacity-50"
                          style="background: var(--t-accent, #2563eb); color: var(--t-accent-ink, #ffffff);"
                          :disabled="trackFeedback.isPending(`${item.track.key}:play`)"
                          :title="bi('立即播放', 'Play Now')"
                          @click="enqueueTrack(item.track, true)"
                        >
                          <Loader2 v-if="trackFeedback.stateOf(`${item.track.key}:play`) === 'pending'" :size="12" class="animate-spin" />
                          <Check v-else-if="trackFeedback.stateOf(`${item.track.key}:play`) === 'done'" :size="12" :stroke-width="2.5" />
                          <Play v-else :size="12" fill="currentColor" />
                          <span class="hidden sm:inline">{{ bi('播放', 'Play') }}</span>
                        </button>
                        <button
                          type="button"
                          class="ts-action-btn inline-flex items-center gap-1 rounded-lg border px-2 py-1 text-xs font-medium transition-colors hover:opacity-90 disabled:opacity-50"
                          :class="trackFeedback.stateOf(`${item.track.key}:add`) === 'done' ? 'ts-action-btn--done' : ''"
                          :style="trackFeedback.stateOf(`${item.track.key}:add`) === 'done'
                            ? undefined
                            : 'border-color: var(--t-border, #e5e7eb); background: var(--t-panel, #ffffff); color: var(--t-text, #111827);'"
                          :disabled="trackFeedback.isPending(`${item.track.key}:add`)"
                          :title="trackFeedback.stateOf(`${item.track.key}:add`) === 'done' ? bi('已加入队列', 'Added to queue') : bi('加入队列', 'Add to Queue')"
                          @click="enqueueTrack(item.track, false)"
                        >
                          <Loader2 v-if="trackFeedback.stateOf(`${item.track.key}:add`) === 'pending'" :size="12" class="animate-spin" />
                          <Check v-else-if="trackFeedback.stateOf(`${item.track.key}:add`) === 'done'" :size="13" :stroke-width="2.5" />
                          <ListPlus v-else :size="13" />
                          <span class="hidden sm:inline">{{ trackFeedback.stateOf(`${item.track.key}:add`) === 'done' ? bi('已加入', 'Added') : bi('队列', 'Queue') }}</span>
                        </button>
                      </div>
                    </template>

                    <!-- Theme row -->
                    <template v-else-if="item.theme">
                      <div
                        class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border"
                        :style="{
                          backgroundColor: item.theme.swatches[0],
                          borderColor: item.theme.vars.border,
                        }"
                      >
                        <span
                          class="h-3.5 w-3.5 rounded-full shadow-sm"
                          :style="{ backgroundColor: item.theme.swatches[2] }"
                        />
                      </div>
                      <div class="min-w-0 flex-1">
                        <div class="truncate text-sm font-medium">{{ item.title }}</div>
                        <div class="truncate text-xs opacity-65">{{ item.subtitle }}</div>
                      </div>
                      <div class="flex shrink-0 items-center gap-1.5">
                        <span class="flex items-center gap-0.5">
                          <span
                            v-for="(swatch, idx) in item.theme.swatches"
                            :key="idx"
                            class="h-2.5 w-2.5 rounded-full border border-black/10"
                            :style="{ backgroundColor: swatch }"
                          />
                        </span>
                        <Check
                          v-if="item.active"
                          :size="15"
                          style="color: var(--t-accent, #2563eb);"
                        />
                      </div>
                    </template>

                    <!-- Action / FX row -->
                    <template v-else>
                      <div
                        class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg"
                        style="background: var(--t-subtle, #eef1f6); color: var(--t-accent, #2563eb);"
                      >
                        <Loader2 v-if="busyItemId === item.id" :size="15" class="animate-spin" />
                        <component :is="item.icon" v-else :size="15" />
                      </div>
                      <div class="min-w-0 flex-1">
                        <div class="truncate text-sm font-medium">{{ item.title }}</div>
                        <div v-if="item.subtitle" class="truncate text-xs opacity-65">{{ item.subtitle }}</div>
                      </div>
                      <kbd
                        v-if="item.shortcut"
                        class="shrink-0 rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-medium"
                        style="border-color: var(--t-border, #e5e7eb); background: var(--t-subtle, #f3f4f6); color: var(--t-muted, #6b7280);"
                      >
                        {{ item.shortcut }}
                      </kbd>
                      <span
                        v-else-if="item.badge"
                        class="shrink-0 rounded-md px-1.5 py-0.5 font-mono text-[10px] opacity-65"
                        style="background: var(--t-subtle, #f3f4f6);"
                      >
                        {{ item.badge }}
                      </span>
                    </template>
                  </div>
                </div>
              </div>
            </template>

            <div
              v-else
              class="flex flex-col items-center justify-center gap-1.5 py-12 text-center"
              style="color: var(--t-muted, #6b7280);"
            >
              <Command :size="24" class="opacity-45" />
              <div class="text-sm font-medium">
                {{ searchingTracks ? bi('正在搜索歌曲...', 'Searching tracks...') : bi('没有匹配的操作或曲目', 'No matching commands or tracks') }}
              </div>
              <div class="text-xs opacity-75">
                {{ bi('试试输入歌名（至少 2 个字）、nightcore、8d 或主题名', 'Try typing a song name (2+ chars), nightcore, 8d, or a theme') }}
              </div>
            </div>
          </div>

          <!-- Footer hints -->
          <div
            class="flex flex-wrap items-center justify-between gap-2 border-t px-4 py-2 text-[11px]"
            style="border-color: var(--t-border, #e5e7eb); background: var(--t-subtle, #f3f4f6); color: var(--t-muted, #6b7280);"
          >
            <div class="flex items-center gap-3">
              <span class="inline-flex items-center gap-1">
                <kbd class="cmd-kbd">↑</kbd>
                <kbd class="cmd-kbd">↓</kbd>
                <span>{{ bi('选择', 'Navigate') }}</span>
              </span>
              <span class="inline-flex items-center gap-1">
                <kbd class="cmd-kbd inline-flex items-center"><CornerDownLeft :size="10" /></kbd>
                <span>{{ bi('执行 / 播放', 'Run / Play') }}</span>
              </span>
            </div>
            <span class="opacity-80">
              {{ bi('输入 ≥2 字实时搜歌', 'Type 2+ chars for instant search') }}
            </span>
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.cmd-item-active {
  background-color: var(--t-accent-soft, #ecf3ff);
  box-shadow: inset 0 0 0 1px var(--t-accent-line, #c2d8fe);
}

.cmd-kbd {
  border: 1px solid var(--t-border, #d1d5db);
  background-color: var(--t-panel, #ffffff);
  color: var(--t-text, #111827);
  border-radius: 0.25rem;
  padding: 0.05rem 0.35rem;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 10px;
  line-height: 1.3;
}

.cmd-palette-enter-active,
.cmd-palette-leave-active {
  transition: opacity 150ms ease;
}

.cmd-palette-enter-active > div,
.cmd-palette-leave-active > div {
  transition: transform 180ms cubic-bezier(0.22, 1, 0.36, 1), opacity 150ms ease;
}

.cmd-palette-enter-from,
.cmd-palette-leave-to {
  opacity: 0;
}

.cmd-palette-enter-from > div,
.cmd-palette-leave-to > div {
  opacity: 0;
  transform: translateY(-10px) scale(0.975);
}
</style>

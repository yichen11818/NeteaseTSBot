<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { apiGet, apiPost } from '../api'
import { useI18n } from '../i18n'
import { artworkUrl } from '../utils/artwork'
import { getEnabledUniversalModes, resolveUniversalMode, type UniversalMode } from '../utils/sourceFeatures'
import EmptyState from './EmptyState.vue'
import LoadingSpinner from './LoadingSpinner.vue'
import {
  ArrowLeft,
  Clock,
  ExternalLink,
  FileAudio,
  Folder,
  FolderPlus,
  Globe,
  HardDrive,
  Link2,
  ListPlus,
  Loader2,
  Music,
  Play,
  Plus,
  Radio,
  RefreshCw,
  Search,
  Subtitles,
} from 'lucide-vue-next'

const props = withDefaults(
  defineProps<{
    mode?: UniversalMode
    ytdlpEnabled?: boolean
    directUrlEnabled?: boolean
    localMusicEnabled?: boolean
    showSubTabs?: boolean
  }>(),
  {
    mode: undefined,
    ytdlpEnabled: true,
    directUrlEnabled: true,
    localMusicEnabled: true,
    showSubTabs: false,
  },
)

const emit = defineEmits<{
  (e: 'update:mode', mode: UniversalMode): void
  (e: 'status', msg: string): void
  (e: 'error', msg: string): void
}>()

const { t, bi } = useI18n()

const enabledModes = computed<UniversalMode[]>(() =>
  getEnabledUniversalModes({
    ytdlpEnabled: props.ytdlpEnabled,
    directUrlEnabled: props.directUrlEnabled,
    localMusicEnabled: props.localMusicEnabled,
  }),
)

const internalMode = ref<UniversalMode | null>(null)

const effectiveMode = computed<UniversalMode | null>(() => {
  if (props.mode && enabledModes.value.includes(props.mode)) return props.mode
  if (internalMode.value && enabledModes.value.includes(internalMode.value)) return internalMode.value
  return resolveUniversalMode(props.mode ?? internalMode.value, {
    ytdlpEnabled: props.ytdlpEnabled,
    directUrlEnabled: props.directUrlEnabled,
    localMusicEnabled: props.localMusicEnabled,
  })
})

function selectSubMode(next: UniversalMode) {
  if (!enabledModes.value.includes(next)) return
  internalMode.value = next
  emit('update:mode', next)
}

// --- yt-dlp state ---
const ytQuery = ref('')
const ytAllowPlaylist = ref(false)
const ytLoading = ref(false)
const ytItems = ref<any[]>([])
const ytPlaylistTitle = ref('')
const ytSkipped = ref(0)
const ytTruncated = ref(false)
const ytBusyId = ref('')
const ytBulkBusy = ref(false)

// --- direct URL state ---
const directUrl = ref('')
const directTitle = ref('')
const directArtist = ref('')
const directBusy = ref(false)

// --- local library state ---
const localLoading = ref(false)
const localExists = ref(true)
const localSubdir = ref('')
const localParent = ref('')
const localQuery = ref('')
const localDirs = ref<Array<{ name: string; path: string }>>([])
const localItems = ref<any[]>([])
const localTotal = ref(0)
const localBusyKey = ref('')

function isHttpUrl(raw: string): boolean {
  const s = raw.trim()
  return s.startsWith('http://') || s.startsWith('https://')
}

function formatMs(ms?: number | null): string {
  if (!ms || ms <= 0) return '--:--'
  const totalSec = Math.floor(ms / 1000)
  const h = Math.floor(totalSec / 3600)
  const m = Math.floor((totalSec % 3600) / 60)
  const s = totalSec % 60
  if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
  return `${m}:${String(s).padStart(2, '0')}`
}

function formatSize(bytes?: number): string {
  if (!bytes || bytes <= 0) return ''
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

async function runYtSearch() {
  const q = ytQuery.value.trim()
  if (!q) return
  ytLoading.value = true
  ytPlaylistTitle.value = ''
  ytSkipped.value = 0
  ytTruncated.value = false
  try {
    if (isHttpUrl(q)) {
      const res = await apiPost<any>('/sources/ytdlp/resolve', {
        url: q,
        allow_playlist: ytAllowPlaylist.value,
      })
      ytItems.value = res?.items || []
      ytPlaylistTitle.value = res?.playlist_title || ''
      ytSkipped.value = Number(res?.skipped || 0)
      ytTruncated.value = Boolean(res?.truncated)
    } else {
      const res = await apiGet<any>(`/sources/ytdlp/search?keywords=${encodeURIComponent(q)}&limit=15`)
      ytItems.value = res?.items || []
    }
  } catch (err: any) {
    emit('error', err?.message || t('common.error'))
  } finally {
    ytLoading.value = false
  }
}

async function enqueueYtItem(item: any, playNow: boolean) {
  ytBusyId.value = `${item.track_id}:${playNow ? 'p' : 'q'}`
  try {
    await apiPost('/queue/ytdlp', {
      url: item.webpage_url || item.source_url,
      title: item.title || '',
      artist: item.artist || '',
      album: item.album || item.extractor || 'yt-dlp',
      duration_ms: item.duration_ms ?? null,
      cover_url: item.cover_url || '',
      allow_playlist: false,
      play_now: playNow,
    })
    emit('status', playNow ? t('universal.ytPlayingOne', { title: item.title }) : t('universal.ytQueuedOne', { title: item.title }))
  } catch (err: any) {
    emit('error', err?.message || t('common.error'))
  } finally {
    ytBusyId.value = ''
  }
}

async function enqueueAllYt(playNow: boolean) {
  const q = ytQuery.value.trim()
  if (!isHttpUrl(q) || !ytItems.value.length) return
  ytBulkBusy.value = true
  try {
    const res = await apiPost<any>('/queue/ytdlp', {
      url: q,
      allow_playlist: true,
      play_now: playNow,
    })
    emit('status', t('universal.ytQueuedMany', { count: res?.count ?? ytItems.value.length }))
  } catch (err: any) {
    emit('error', err?.message || t('common.error'))
  } finally {
    ytBulkBusy.value = false
  }
}

async function submitDirectUrl(playNow: boolean) {
  const url = directUrl.value.trim()
  if (!url) return
  directBusy.value = true
  try {
    const res = await apiPost<any>('/queue/url', {
      url,
      title: directTitle.value.trim(),
      artist: directArtist.value.trim(),
      play_now: playNow,
    })
    const label = res?.title || directTitle.value.trim() || url
    emit('status', playNow ? t('universal.urlPlaying', { title: label }) : t('universal.urlQueued', { title: label }))
    directUrl.value = ''
    directTitle.value = ''
    directArtist.value = ''
  } catch (err: any) {
    emit('error', err?.message || t('common.error'))
  } finally {
    directBusy.value = false
  }
}

async function loadLocal(subdir = localSubdir.value) {
  localLoading.value = true
  try {
    const params = new URLSearchParams()
    if (subdir) params.set('dir', subdir)
    if (localQuery.value.trim()) params.set('q', localQuery.value.trim())
    params.set('limit', '120')
    const res = await apiGet<any>(`/sources/local?${params.toString()}`)
    localExists.value = Boolean(res?.exists)
    localSubdir.value = String(res?.subdir || '')
    localParent.value = String(res?.parent || '')
    localDirs.value = res?.directories || []
    localItems.value = res?.items || []
    localTotal.value = Number(res?.total || 0)
  } catch (err: any) {
    emit('error', err?.message || t('common.error'))
  } finally {
    localLoading.value = false
  }
}

async function enqueueLocal(path: string, opts: { playNow?: boolean; recursive?: boolean } = {}) {
  localBusyKey.value = `${path}:${opts.playNow ? 'p' : 'q'}:${opts.recursive ? 'r' : ''}`
  try {
    const res = await apiPost<any>('/queue/local', {
      path,
      recursive: Boolean(opts.recursive),
      play_now: Boolean(opts.playNow),
    })
    emit('status', t('universal.localQueuedMany', { count: res?.count ?? 1 }))
  } catch (err: any) {
    emit('error', err?.message || t('common.error'))
  } finally {
    localBusyKey.value = ''
  }
}

watch(
  [() => props.mode, enabledModes],
  ([mode, modes]) => {
    if (!modes.length) return
    if (mode && !modes.includes(mode)) {
      const fallback = modes[0]
      internalMode.value = fallback
      emit('update:mode', fallback)
    }
  },
  { immediate: true },
)

watch(effectiveMode, (m) => {
  if (m === 'local' && props.localMusicEnabled) void loadLocal('')
})

onMounted(() => {
  if (effectiveMode.value === 'local' && props.localMusicEnabled) void loadLocal('')
})
</script>

<template>
  <div v-if="showSubTabs && enabledModes.length > 1" class="px-6 pt-4">
    <div class="inline-flex flex-wrap bg-gray-100 rounded-lg p-1 gap-0.5">
      <button
        v-for="tab in enabledModes"
        :key="tab"
        type="button"
        @click="selectSubMode(tab)"
        :class="[
          'px-3 py-1.5 text-sm font-medium rounded-md transition-all duration-200',
          effectiveMode === tab ? 'bg-white text-blue-600 shadow-sm' : 'text-gray-600 hover:text-gray-900',
        ]"
      >
        {{ tab === 'ytdlp' ? t('source.ytdlp') : tab === 'url' ? t('source.url') : t('source.local') }}
      </button>
    </div>
  </div>

  <!-- YouTube / yt-dlp -->
  <div v-if="effectiveMode === 'ytdlp' && ytdlpEnabled" class="px-6 py-5 max-w-5xl space-y-5">
    <div class="bg-white border border-gray-200 rounded-2xl p-4 shadow-sm space-y-3">
      <div class="relative flex flex-col sm:flex-row gap-2">
        <div class="relative flex-1">
          <Globe :size="18" class="absolute left-3.5 top-1/2 -translate-y-1/2 text-gray-400" />
          <input
            v-model="ytQuery"
            type="text"
            :placeholder="t('universal.ytSearchPlaceholder')"
            class="w-full pl-10 pr-4 py-2.5 bg-gray-100/60 border border-gray-200 rounded-xl text-sm text-gray-900 focus:bg-white focus:ring-2 focus:ring-blue-100 focus:border-blue-500 outline-none"
            @keydown.enter="runYtSearch"
          />
        </div>
        <button
          @click="runYtSearch"
          :disabled="ytLoading || !ytQuery.trim()"
          class="inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium disabled:opacity-50 shadow-sm transition-colors"
        >
          <Loader2 v-if="ytLoading" :size="16" class="animate-spin" />
          <Search v-else :size="16" />
          <span>{{ t('universal.ytSearchBtn') }}</span>
        </button>
      </div>
      <label class="inline-flex items-center gap-2 text-xs text-gray-600 cursor-pointer select-none">
        <input v-model="ytAllowPlaylist" type="checkbox" class="rounded border-gray-300 text-blue-600 focus:ring-blue-500" />
        <span>{{ t('universal.ytIncludePlaylist') }}</span>
      </label>
    </div>

    <div v-if="ytPlaylistTitle && ytItems.length > 1" class="flex flex-wrap items-center justify-between gap-3 bg-blue-50 border border-blue-200 rounded-xl px-4 py-3 text-sm text-blue-900">
      <div class="space-y-0.5">
        <div class="font-semibold">{{ t('universal.ytPlaylistInfo', { title: ytPlaylistTitle, count: ytItems.length }) }}</div>
        <div v-if="ytSkipped || ytTruncated" class="text-xs text-blue-700">
          <span v-if="ytSkipped">{{ t('universal.ytSkipped', { count: ytSkipped }) }}</span>
          <span v-if="ytSkipped && ytTruncated"> · </span>
          <span v-if="ytTruncated">{{ t('universal.ytTruncated') }}</span>
        </div>
      </div>
      <div class="flex items-center gap-2">
        <button
          @click="enqueueAllYt(false)"
          :disabled="ytBulkBusy"
          class="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium disabled:opacity-50"
        >
          <ListPlus :size="14" />
          <span>{{ t('universal.ytAddAll', { count: ytItems.length }) }}</span>
        </button>
      </div>
    </div>

    <LoadingSpinner v-if="ytLoading" :text="t('common.loading')" />

    <div v-else-if="ytItems.length" class="space-y-2">
      <div
        v-for="item in ytItems"
        :key="item.track_id"
        class="flex items-center gap-3.5 bg-white border border-gray-200 rounded-xl p-3 hover:border-blue-300 hover:shadow-sm transition-all"
      >
        <div class="w-16 h-11 rounded-lg overflow-hidden bg-gray-100 flex-shrink-0 flex items-center justify-center">
          <img v-if="item.cover_url" :src="artworkUrl(item.cover_url)" :alt="item.title" class="w-full h-full object-cover" loading="lazy" />
          <Music v-else :size="18" class="text-gray-400" />
        </div>
        <div class="min-w-0 flex-1">
          <div class="flex items-center gap-2">
            <span class="text-sm font-semibold text-gray-900 truncate">{{ item.title }}</span>
            <span v-if="item.is_live" class="px-1.5 py-0.5 text-[10px] font-bold rounded bg-red-100 text-red-700">{{ t('universal.ytLive') }}</span>
            <span v-else-if="item.extractor" class="px-1.5 py-0.5 text-[10px] font-medium rounded bg-gray-100 text-gray-600">{{ item.extractor }}</span>
          </div>
          <div class="mt-0.5 flex items-center gap-3 text-xs text-gray-500 truncate">
            <span v-if="item.artist" class="truncate">{{ item.artist }}</span>
            <span class="inline-flex items-center gap-1 flex-shrink-0">
              <Clock :size="12" />
              {{ item.is_live ? t('universal.ytLive') : formatMs(item.duration_ms) }}
            </span>
            <a
              v-if="item.webpage_url"
              :href="item.webpage_url"
              target="_blank"
              rel="noopener noreferrer"
              class="inline-flex items-center gap-0.5 text-blue-600 hover:underline flex-shrink-0"
            >
              <ExternalLink :size="11" />
              {{ bi('原链接', 'Source') }}
            </a>
          </div>
        </div>
        <div class="flex items-center gap-1.5 flex-shrink-0">
          <button
            @click="enqueueYtItem(item, true)"
            :disabled="ytBusyId === `${item.track_id}:p`"
            class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium disabled:opacity-50"
            :title="t('universal.ytPlayNow')"
          >
            <Loader2 v-if="ytBusyId === `${item.track_id}:p`" :size="13" class="animate-spin" />
            <Play v-else :size="13" />
            <span class="hidden sm:inline">{{ t('universal.ytPlayNow') }}</span>
          </button>
          <button
            @click="enqueueYtItem(item, false)"
            :disabled="ytBusyId === `${item.track_id}:q`"
            class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-gray-100 hover:bg-gray-200 text-gray-800 text-xs font-medium disabled:opacity-50"
            :title="t('universal.ytAddQueue')"
          >
            <Loader2 v-if="ytBusyId === `${item.track_id}:q`" :size="13" class="animate-spin" />
            <Plus v-else :size="13" />
            <span class="hidden sm:inline">{{ t('universal.ytAddQueue') }}</span>
          </button>
        </div>
      </div>
    </div>

    <EmptyState
      v-else
      :icon="Globe"
      :title="t('universal.ytEmptyTitle')"
      :description="t('universal.ytEmptyDesc')"
    />
  </div>

  <!-- Direct URL / Radio -->
  <div v-else-if="effectiveMode === 'url' && directUrlEnabled" class="px-6 py-6 max-w-2xl">
    <div class="bg-white border border-gray-200 rounded-2xl p-6 shadow-sm space-y-4">
      <div class="flex items-start gap-3">
        <div class="p-2.5 rounded-xl bg-blue-50 text-blue-600">
          <Radio :size="22" />
        </div>
        <div>
          <h2 class="text-base font-bold text-gray-900">{{ t('universal.urlTitle') }}</h2>
          <p class="mt-1 text-xs text-gray-500 leading-relaxed">{{ t('universal.urlDesc') }}</p>
        </div>
      </div>

      <div class="space-y-3 pt-1">
        <div>
          <label class="block text-xs font-semibold text-gray-700 mb-1">{{ t('universal.urlInputLabel') }}</label>
          <div class="relative">
            <Link2 :size="16" class="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              v-model="directUrl"
              type="url"
              :placeholder="t('universal.urlInputPlaceholder')"
              class="w-full pl-9 pr-3 py-2.5 bg-gray-50 border border-gray-200 rounded-xl text-sm text-gray-900 focus:bg-white focus:ring-2 focus:ring-blue-100 focus:border-blue-500 outline-none"
              @keydown.enter="submitDirectUrl(true)"
            />
          </div>
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label class="block text-xs font-semibold text-gray-700 mb-1">{{ t('universal.urlTrackTitleLabel') }}</label>
            <input
              v-model="directTitle"
              type="text"
              :placeholder="t('universal.urlTrackTitlePlaceholder')"
              class="w-full px-3 py-2 bg-gray-50 border border-gray-200 rounded-xl text-sm text-gray-900 focus:bg-white focus:border-blue-500 outline-none"
            />
          </div>
          <div>
            <label class="block text-xs font-semibold text-gray-700 mb-1">{{ t('universal.urlArtistLabel') }}</label>
            <input
              v-model="directArtist"
              type="text"
              :placeholder="t('universal.urlArtistPlaceholder')"
              class="w-full px-3 py-2 bg-gray-50 border border-gray-200 rounded-xl text-sm text-gray-900 focus:bg-white focus:border-blue-500 outline-none"
            />
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-2.5 pt-2">
          <button
            @click="submitDirectUrl(true)"
            :disabled="directBusy || !directUrl.trim()"
            class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-sm font-medium disabled:opacity-50 shadow-sm"
          >
            <Loader2 v-if="directBusy" :size="15" class="animate-spin" />
            <Play v-else :size="15" />
            <span>{{ t('universal.ytPlayNow') }}</span>
          </button>
          <button
            @click="submitDirectUrl(false)"
            :disabled="directBusy || !directUrl.trim()"
            class="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-gray-100 hover:bg-gray-200 text-gray-800 text-sm font-medium disabled:opacity-50"
          >
            <Plus :size="15" />
            <span>{{ t('universal.ytAddQueue') }}</span>
          </button>
        </div>
      </div>
    </div>
  </div>

  <!-- Local Audio Library -->
  <div v-else-if="effectiveMode === 'local' && localMusicEnabled" class="px-6 py-5 max-w-5xl space-y-4">
    <div class="bg-white border border-gray-200 rounded-2xl p-4 shadow-sm flex flex-col sm:flex-row gap-2.5 items-stretch sm:items-center justify-between">
      <div class="relative flex-1">
        <Search :size="16" class="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
        <input
          v-model="localQuery"
          type="text"
          :placeholder="t('universal.localSearchPlaceholder')"
          class="w-full pl-9 pr-3 py-2 bg-gray-100/60 border border-gray-200 rounded-xl text-sm text-gray-900 focus:bg-white focus:border-blue-500 outline-none"
          @keydown.enter="loadLocal(localSubdir)"
        />
      </div>
      <div class="flex items-center gap-2">
        <button
          @click="loadLocal(localSubdir)"
          class="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-gray-100 hover:bg-gray-200 text-gray-700 text-xs font-medium"
        >
          <RefreshCw :size="14" :class="localLoading ? 'animate-spin' : ''" />
          <span>{{ t('universal.localRefresh') }}</span>
        </button>
        <button
          v-if="localExists && localItems.length"
          @click="enqueueLocal(localSubdir, { recursive: false })"
          :disabled="!!localBusyKey"
          class="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium disabled:opacity-50"
        >
          <FolderPlus :size="14" />
          <span>{{ t('universal.localQueueFolder') }}</span>
        </button>
        <button
          v-if="localExists && localDirs.length"
          @click="enqueueLocal(localSubdir, { recursive: true })"
          :disabled="!!localBusyKey"
          class="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-blue-50 hover:bg-blue-100 text-blue-700 text-xs font-medium disabled:opacity-50"
        >
          <ListPlus :size="14" />
          <span>{{ t('universal.localQueueFolderRec') }}</span>
        </button>
      </div>
    </div>

    <div v-if="localExists" class="flex items-center justify-between text-xs text-gray-500 px-1">
      <div class="flex items-center gap-2 min-w-0">
        <button
          v-if="localSubdir"
          @click="loadLocal(localParent)"
          class="inline-flex items-center gap-1 px-2 py-1 rounded-md bg-white border border-gray-200 hover:bg-gray-50 text-gray-700 font-medium"
        >
          <ArrowLeft :size="12" />
          <span>{{ t('universal.localUp') }}</span>
        </button>
        <span class="truncate font-medium text-gray-700">
          {{ t('universal.localRoot') }}<template v-if="localSubdir"> / {{ localSubdir }}</template>
        </span>
      </div>
      <span v-if="localTotal">{{ t('queue.count', { count: localTotal }) }}</span>
    </div>

    <LoadingSpinner v-if="localLoading" :text="t('common.loading')" />

    <EmptyState
      v-else-if="!localExists"
      :icon="HardDrive"
      :title="t('universal.localNotMountedTitle')"
      :description="t('universal.localNotMountedDesc')"
    />

    <div v-else-if="localDirs.length || localItems.length" class="space-y-2">
      <div
        v-for="dir in localDirs"
        :key="dir.path"
        class="flex items-center justify-between bg-white border border-gray-200 rounded-xl px-3.5 py-2.5 hover:border-blue-300 transition-colors cursor-pointer"
        @click="localQuery = ''; loadLocal(dir.path)"
      >
        <div class="flex items-center gap-3 min-w-0">
          <Folder :size="18" class="text-amber-500 flex-shrink-0" />
          <span class="text-sm font-medium text-gray-900 truncate">{{ dir.name }}</span>
        </div>
        <button
          @click.stop="enqueueLocal(dir.path, { recursive: true })"
          class="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-gray-100 hover:bg-gray-200 text-gray-700 text-xs font-medium"
        >
          <FolderPlus :size="13" />
          <span>{{ t('universal.ytAddQueue') }}</span>
        </button>
      </div>

      <div
        v-for="item in localItems"
        :key="item.track_id"
        class="flex items-center gap-3 bg-white border border-gray-200 rounded-xl px-3.5 py-2.5 hover:border-blue-300 transition-colors"
      >
        <FileAudio :size="18" class="text-blue-500 flex-shrink-0" />
        <div class="min-w-0 flex-1">
          <div class="flex items-center gap-2">
            <span class="text-sm font-semibold text-gray-900 truncate">{{ item.title }}</span>
            <span class="px-1.5 py-0.5 text-[10px] font-semibold uppercase rounded bg-gray-100 text-gray-600">{{ item.ext }}</span>
            <span v-if="item.has_lyrics" class="inline-flex items-center gap-0.5 px-1.5 py-0.5 text-[10px] font-semibold rounded bg-emerald-50 text-emerald-700">
              <Subtitles :size="10" />
              {{ t('universal.localLyricsBadge') }}
            </span>
          </div>
          <div class="text-xs text-gray-500 truncate mt-0.5">
            <span v-if="item.artist">{{ item.artist }} · </span>
            <span>{{ item.path }}</span>
            <span v-if="item.size_bytes"> · {{ formatSize(item.size_bytes) }}</span>
          </div>
        </div>
        <div class="flex items-center gap-1.5 flex-shrink-0">
          <button
            @click="enqueueLocal(item.path, { playNow: true })"
            :disabled="localBusyKey === `${item.path}:p:`"
            class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium disabled:opacity-50"
          >
            <Play :size="13" />
            <span class="hidden sm:inline">{{ t('universal.ytPlayNow') }}</span>
          </button>
          <button
            @click="enqueueLocal(item.path, { playNow: false })"
            :disabled="localBusyKey === `${item.path}:q:`"
            class="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-gray-100 hover:bg-gray-200 text-gray-800 text-xs font-medium disabled:opacity-50"
          >
            <Plus :size="13" />
            <span class="hidden sm:inline">{{ t('universal.ytAddQueue') }}</span>
          </button>
        </div>
      </div>
    </div>

    <EmptyState
      v-else
      :icon="FileAudio"
      :title="t('universal.localEmptyTitle')"
      :description="t('universal.localEmptyDesc')"
    />
  </div>
</template>

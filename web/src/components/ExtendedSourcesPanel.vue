<script setup lang="ts">
import { ref, watch } from 'vue'
import { apiDelete, apiGet, apiPost, apiPostFile } from '../api'
import { useI18n } from '../i18n'
import { artworkUrl } from '../utils/artwork'
import EmptyState from './EmptyState.vue'
import LoadingSpinner from './LoadingSpinner.vue'
import QueueActionButton from './QueueActionButton.vue'
import { emitActionFeedback, useActionFeedback } from '../composables/useActionFeedback'
import {
  Check,
  Disc3,
  FileAudio,
  ListMusic,
  Loader2,
  Music,
  Radio,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
  Upload,
} from 'lucide-vue-next'

const props = defineProps<{
  mode: 'kugou' | 'jellyfin' | 'upload'
  uploadMaxMb?: number
}>()

const emit = defineEmits<{
  (e: 'status', msg: string): void
  (e: 'error', msg: string): void
}>()

const { bi } = useI18n()
const actionFeedback = useActionFeedback()

function formatMs(ms?: number | null): string {
  if (!ms || ms <= 0) return '--:--'
  const totalSec = Math.floor(ms / 1000)
  const m = Math.floor(totalSec / 60)
  const s = totalSec % 60
  return `${m}:${String(s).padStart(2, '0')}`
}

function formatBytes(bytes?: number): string {
  if (!bytes || bytes <= 0) return ''
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

// --- Kugou state ---
const kgQuery = ref('')
const kgLoading = ref(false)
const kgSongs = ref<any[]>([])
const kgPlaylists = ref<any[]>([])

async function searchKugou() {
  const q = kgQuery.value.trim()
  if (!q) return
  kgLoading.value = true
  try {
    const res = await apiGet<any>(`/kugou/search?keywords=${encodeURIComponent(q)}&limit=25&page=1`)
    kgSongs.value = Array.isArray(res?.songs) ? res.songs : []
  } catch (err: any) {
    emit('error', String(err?.message || err))
  } finally {
    kgLoading.value = false
  }
}

async function loadKugouRecommend() {
  try {
    const res = await apiGet<any>('/kugou/playlists')
    kgPlaylists.value = Array.isArray(res?.playlists) ? res.playlists.slice(0, 8) : []
  } catch {
    kgPlaylists.value = []
  }
}

async function enqueueKugou(song: any, playNow: boolean) {
  const key = `kg:${song.id}:${playNow ? 'p' : 'q'}`
  await actionFeedback.run(
    key,
    async () => {
      await apiPost('/queue/kugou', {
        song_id: song.id,
        title: song.name,
        artist: song.artist || '',
        album: song.album || '',
        duration_ms: song.duration_ms || undefined,
        cover_url: song.cover_url || '',
        play_now: playNow,
      })
      const msg = playNow
        ? bi(`正在播放「${song.name}」`, `Now playing "${song.name}"`)
        : bi(`已加入队列「${song.name}」`, `Added "${song.name}" to queue`)
      emitActionFeedback({ action: playNow ? 'play' : 'queue', title: song.name, count: 1, message: msg })
      emit('status', msg)
    },
    {
      onError(err: any) {
        emit('error', String(err?.message || err))
      },
    },
  )
}

async function startKugouFm() {
  await actionFeedback.run(
    'kg:fm',
    async () => {
      const res = await apiGet<any>('/kugou/fm')
      const list = Array.isArray(res?.songs) ? res.songs : []
      if (!list.length) {
        throw new Error(bi('酷狗私人电台暂未返回曲目', 'Kugou FM returned no tracks'))
      }
      const count = Math.min(list.length, 15)
      for (let i = 0; i < count; i++) {
        const s = list[i]
        await apiPost('/queue/kugou', {
          song_id: s.id,
          title: s.name,
          artist: s.artist || '',
          album: s.album || '',
          duration_ms: s.duration_ms || undefined,
          cover_url: s.cover_url || '',
          play_now: i === 0,
        })
      }
      const msg = bi(`已开启酷狗电台（加入 ${count} 首）`, `Started Kugou FM (${count} tracks)`)
      emitActionFeedback({ action: 'queue', count, message: msg })
      emit('status', msg)
    },
    {
      onError(err: any) {
        emit('error', String(err?.message || err))
      },
    },
  )
}

async function playKugouPlaylist(pl: any) {
  await actionFeedback.run(
    `kg:pl:${pl.id}`,
    async () => {
      const res = await apiGet<any>(`/kugou/playlist/${encodeURIComponent(pl.id)}`)
      const list = Array.isArray(res?.songs) ? res.songs : []
      for (let i = 0; i < list.length; i++) {
        const s = list[i]
        await apiPost('/queue/kugou', {
          song_id: s.id,
          title: s.name,
          artist: s.artist || '',
          album: s.album || '',
          duration_ms: s.duration_ms || undefined,
          cover_url: s.cover_url || '',
          play_now: i === 0,
        })
      }
      const msg = bi(`已导入酷狗歌单《${pl.name}》（${list.length} 首）`, `Imported Kugou playlist "${pl.name}" (${list.length} tracks)`)
      emitActionFeedback({ action: 'queue', count: list.length, title: pl.name, message: msg })
      emit('status', msg)
    },
    {
      onError(err: any) {
        emit('error', String(err?.message || err))
      },
    },
  )
}

// --- Jellyfin state ---
const jfQuery = ref('')
const jfLoading = ref(false)
const jfSongs = ref<any[]>([])
const jfAlbums = ref<any[]>([])
const jfPlaylists = ref<any[]>([])
const jfLibrary = ref<{ latest_albums: any[]; most_played: any[]; favorites: any[]; playlists: any[] } | null>(null)

async function loadJellyfinLibrary() {
  jfLoading.value = true
  try {
    jfLibrary.value = await apiGet<any>('/jellyfin/library?limit=12')
  } catch (err: any) {
    emit('error', String(err?.message || err))
  } finally {
    jfLoading.value = false
  }
}

async function searchJellyfin() {
  const q = jfQuery.value.trim()
  if (!q) {
    jfSongs.value = []
    jfAlbums.value = []
    jfPlaylists.value = []
    return
  }
  jfLoading.value = true
  try {
    const res = await apiGet<any>(`/jellyfin/search?keywords=${encodeURIComponent(q)}&limit=25`)
    jfSongs.value = Array.isArray(res?.songs) ? res.songs : []
    jfAlbums.value = Array.isArray(res?.albums) ? res.albums : []
    jfPlaylists.value = Array.isArray(res?.playlists) ? res.playlists : []
  } catch (err: any) {
    emit('error', String(err?.message || err))
  } finally {
    jfLoading.value = false
  }
}

async function enqueueJellyfinSong(song: any, playNow: boolean) {
  const key = `jf:${song.id}:${playNow ? 'p' : 'q'}`
  await actionFeedback.run(
    key,
    async () => {
      await apiPost('/queue/jellyfin', {
        item_id: song.id,
        title: song.name,
        artist: song.artist || '',
        album: song.album || '',
        duration_ms: song.duration_ms || undefined,
        cover_url: song.cover_url || '',
        play_now: playNow,
      })
      const msg = playNow
        ? bi(`正在播放「${song.name}」`, `Now playing "${song.name}"`)
        : bi(`已加入队列「${song.name}」`, `Added "${song.name}" to queue`)
      emitActionFeedback({ action: playNow ? 'play' : 'queue', title: song.name, count: 1, message: msg })
      emit('status', msg)
    },
    {
      onError(err: any) {
        emit('error', String(err?.message || err))
      },
    },
  )
}

async function playJellyfinCollection(kind: 'album' | 'playlist' | 'fm', id: string, label: string) {
  await actionFeedback.run(
    `jf:${kind}:${id}`,
    async () => {
      const res = await apiPost<any>('/queue/jellyfin/collection', {
        kind,
        collection_id: id,
        play_first: true,
      })
      const added = Number(res?.added || 0)
      const msg = bi(`已加入 Jellyfin ${label}（${added} 首）`, `Queued Jellyfin ${label} (${added} tracks)`)
      emitActionFeedback({ action: 'queue', count: added || 1, message: msg })
      emit('status', msg)
    },
    {
      onError(err: any) {
        emit('error', String(err?.message || err))
      },
    },
  )
}

// --- Upload media state ---
const uploadAction = ref<'play' | 'next' | 'queue'>('play')
const uploadDragOver = ref(false)
const uploading = ref(false)
const uploadPercent = ref(0)
const uploadItems = ref<any[]>([])
const uploadMaxMbActual = ref(props.uploadMaxMb || 200)

async function loadUploads() {
  try {
    const res = await apiGet<any>('/upload/media')
    uploadItems.value = Array.isArray(res?.items) ? res.items : []
    if (res?.max_mb) uploadMaxMbActual.value = Number(res.max_mb)
  } catch {
    uploadItems.value = []
  }
}

async function handleFiles(files: File[]) {
  if (!files.length) return
  uploading.value = true
  uploadPercent.value = 0
  try {
    for (let i = 0; i < files.length; i++) {
      const file = files[i]
      const action = i === 0 ? uploadAction.value : 'queue'
      const qs = new URLSearchParams({ filename: file.name, action }).toString()
      const res = await apiPostFile<any>(`/upload/media?${qs}`, file, {
        onProgress: (p) => {
          uploadPercent.value = p
        },
      })
      const extracted = res?.upload?.extracted_from_video
        ? bi('（已自动提取音轨）', ' (audio track extracted)')
        : ''
      const msg = bi(`上传成功：${res?.upload?.title || file.name}${extracted}`, `Uploaded: ${res?.upload?.title || file.name}${extracted}`)
      emitActionFeedback({
        action: action === 'play' ? 'play' : 'queue',
        title: res?.upload?.title || file.name,
        count: 1,
        message: msg,
      })
      emit('status', msg)
    }
    await loadUploads()
  } catch (err: any) {
    emit('error', String(err?.message || err))
  } finally {
    uploading.value = false
    uploadPercent.value = 0
  }
}

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files || [])
  input.value = ''
  void handleFiles(files)
}

function onDrop(event: DragEvent) {
  uploadDragOver.value = false
  const files = Array.from(event.dataTransfer?.files || [])
  void handleFiles(files)
}

async function removeUpload(uploadId: string) {
  try {
    await apiDelete(`/upload/media/${encodeURIComponent(uploadId)}`)
    uploadItems.value = uploadItems.value.filter((item) => item.upload_id !== uploadId)
  } catch (err: any) {
    emit('error', String(err?.message || err))
  }
}

watch(
  () => props.mode,
  (m) => {
    if (m === 'kugou' && !kgPlaylists.value.length) void loadKugouRecommend()
    if (m === 'jellyfin' && !jfLibrary.value) void loadJellyfinLibrary()
    if (m === 'upload') void loadUploads()
  },
  { immediate: true },
)
</script>

<template>
  <div class="mx-auto max-w-6xl space-y-5 px-4 py-5 md:px-6">
    <!-- KUGOU -->
    <template v-if="mode === 'kugou'">
      <div class="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm">
        <div class="flex flex-wrap items-center gap-2">
          <div class="relative flex-1 min-w-[220px]">
            <Search :size="17" class="absolute left-3.5 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              v-model="kgQuery"
              type="text"
              :placeholder="bi('搜索酷狗音乐歌曲或歌手...', 'Search Kugou tracks or artists...')"
              class="input-field w-full pl-10"
              @keyup.enter="searchKugou"
            />
          </div>
          <button type="button" class="btn-primary text-sm" :disabled="kgLoading || !kgQuery.trim()" @click="searchKugou">
            <Loader2 v-if="kgLoading" :size="16" class="animate-spin" />
            <Search v-else :size="16" />
            {{ bi('搜索', 'Search') }}
          </button>
          <button type="button" class="btn-secondary text-sm" :disabled="actionFeedback.isPending('kg:fm')" @click="startKugouFm">
            <Loader2 v-if="actionFeedback.isPending('kg:fm')" :size="16" class="animate-spin" />
            <Check v-else-if="actionFeedback.isDone('kg:fm')" :size="16" class="text-emerald-600" :stroke-width="2.5" />
            <Radio v-else :size="16" />
            {{ bi('酷狗私人电台', 'Kugou FM') }}
          </button>
        </div>
      </div>

      <LoadingSpinner v-if="kgLoading" :text="bi('正在搜索酷狗音乐...', 'Searching Kugou...')" />

      <div v-else-if="kgSongs.length" class="music-list-card overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-sm">
        <div class="divide-y divide-gray-100">
          <div
            v-for="(song, idx) in kgSongs"
            :key="song.id"
            class="music-list-row flex items-center justify-between gap-3 px-4 py-2.5"
          >
            <div class="flex min-w-0 flex-1 items-center gap-3">
              <span class="w-6 text-center font-mono text-xs text-gray-400">{{ idx + 1 }}</span>
              <img
                v-if="song.cover_url"
                :src="artworkUrl(song.cover_url)"
                :alt="song.name"
                referrerpolicy="no-referrer"
                class="h-10 w-10 shrink-0 rounded-lg object-cover"
              />
              <div v-else class="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-600">
                <Music :size="16" />
              </div>
              <div class="min-w-0 flex-1">
                <div class="truncate text-sm font-semibold text-gray-900">{{ song.name }}</div>
                <div class="truncate text-xs text-gray-500">
                  {{ song.artist }}<span v-if="song.album"> · {{ song.album }}</span>
                </div>
              </div>
            </div>
            <div class="flex shrink-0 items-center gap-2">
              <span class="hidden font-mono text-xs text-gray-400 sm:inline">{{ formatMs(song.duration_ms) }}</span>
              <QueueActionButton
                kind="queue"
                :state="actionFeedback.stateOf(`kg:${song.id}:q`)"
                :title="bi('加入队列', 'Add to queue')"
                :done-title="bi('已加入队列', 'Added to queue')"
                @click="enqueueKugou(song, false)"
              />
              <QueueActionButton
                kind="play"
                :state="actionFeedback.stateOf(`kg:${song.id}:p`)"
                :title="bi('立即播放', 'Play now')"
                :done-title="bi('已开始播放', 'Playing now')"
                @click="enqueueKugou(song, true)"
              />
            </div>
          </div>
        </div>
      </div>

      <div v-else-if="kgPlaylists.length" class="space-y-3">
        <h3 class="text-sm font-semibold text-gray-700">{{ bi('酷狗精选推荐歌单', 'Featured Kugou Playlists') }}</h3>
        <div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <button
            v-for="pl in kgPlaylists"
            :key="pl.id"
            type="button"
            class="group overflow-hidden rounded-xl border border-gray-200 bg-white text-left shadow-sm transition hover:border-blue-300"
            :disabled="actionFeedback.isPending(`kg:pl:${pl.id}`)"
            @click="playKugouPlaylist(pl)"
          >
            <div class="aspect-square w-full overflow-hidden bg-gray-100">
              <img v-if="pl.cover_url" :src="artworkUrl(pl.cover_url)" :alt="pl.name" referrerpolicy="no-referrer" class="h-full w-full object-cover transition group-hover:scale-105" />
            </div>
            <div class="p-2.5">
              <div class="line-clamp-2 text-xs font-medium text-gray-900">{{ pl.name }}</div>
            </div>
          </button>
        </div>
      </div>

      <EmptyState
        v-else
        :icon="Music"
        :title="bi('酷狗直连音源', 'Kugou Direct Source')"
        :description="bi('输入关键词搜索酷狗曲库，或点击「酷狗私人电台」直接开播', 'Search Kugou tracks or start Kugou FM directly')"
      />
    </template>

    <!-- JELLYFIN -->
    <template v-else-if="mode === 'jellyfin'">
      <div class="rounded-2xl border border-gray-200 bg-white p-4 shadow-sm">
        <div class="flex flex-wrap items-center gap-2">
          <div class="relative flex-1 min-w-[220px]">
            <Search :size="17" class="absolute left-3.5 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              v-model="jfQuery"
              type="text"
              :placeholder="bi('搜索自建 Jellyfin 音乐库（歌曲 / 专辑 / 歌单）...', 'Search Jellyfin library (tracks, albums, playlists)...')"
              class="input-field w-full pl-10"
              @keyup.enter="searchJellyfin"
            />
          </div>
          <button type="button" class="btn-primary text-sm" :disabled="jfLoading || !jfQuery.trim()" @click="searchJellyfin">
            <Loader2 v-if="jfLoading" :size="16" class="animate-spin" />
            <Search v-else :size="16" />
            {{ bi('搜索', 'Search') }}
          </button>
          <button
            type="button"
            class="btn-secondary text-sm"
            :disabled="actionFeedback.isPending('jf:fm:')"
            @click="playJellyfinCollection('fm', '', bi('Instant Mix 电台', 'Instant Mix'))"
          >
            <Loader2 v-if="actionFeedback.isPending('jf:fm:')" :size="16" class="animate-spin" />
            <Check v-else-if="actionFeedback.isDone('jf:fm:')" :size="16" class="text-emerald-600" :stroke-width="2.5" />
            <Sparkles v-else :size="16" />
            {{ bi('Instant Mix 电台', 'Instant Mix') }}
          </button>
          <button type="button" class="btn-secondary text-sm" :disabled="jfLoading" @click="loadJellyfinLibrary">
            <RefreshCw :size="15" :class="{ 'animate-spin': jfLoading }" />
          </button>
        </div>
      </div>

      <LoadingSpinner v-if="jfLoading" :text="bi('正在加载 Jellyfin 音乐库...', 'Loading Jellyfin library...')" />

      <template v-else-if="jfSongs.length || jfAlbums.length || jfPlaylists.length">
        <div v-if="jfAlbums.length" class="space-y-2">
          <h3 class="text-sm font-semibold text-gray-700">{{ bi('专辑', 'Albums') }}</h3>
          <div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <button
              v-for="al in jfAlbums"
              :key="al.id"
              type="button"
              class="flex items-center gap-2.5 rounded-xl border border-gray-200 bg-white p-2.5 text-left hover:border-blue-300"
              @click="playJellyfinCollection('album', al.id, `《${al.name}》`)"
            >
              <Disc3 :size="20" class="shrink-0 text-purple-600" />
              <div class="min-w-0 flex-1">
                <div class="truncate text-xs font-semibold text-gray-900">{{ al.name }}</div>
                <div class="truncate text-[11px] text-gray-500">{{ al.artist }}</div>
              </div>
            </button>
          </div>
        </div>

        <div v-if="jfPlaylists.length" class="space-y-2">
          <h3 class="text-sm font-semibold text-gray-700">{{ bi('歌单', 'Playlists') }}</h3>
          <div class="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <button
              v-for="pl in jfPlaylists"
              :key="pl.id"
              type="button"
              class="flex items-center gap-2.5 rounded-xl border border-gray-200 bg-white p-2.5 text-left hover:border-blue-300"
              @click="playJellyfinCollection('playlist', pl.id, `《${pl.name}》`)"
            >
              <ListMusic :size="20" class="shrink-0 text-blue-600" />
              <div class="min-w-0 flex-1">
                <div class="truncate text-xs font-semibold text-gray-900">{{ pl.name }}</div>
                <div class="text-[11px] text-gray-500">{{ bi(`${pl.song_count} 首`, `${pl.song_count} tracks`) }}</div>
              </div>
            </button>
          </div>
        </div>

        <div v-if="jfSongs.length" class="music-list-card overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-sm">
          <div class="divide-y divide-gray-100">
            <div v-for="(song, idx) in jfSongs" :key="song.id" class="music-list-row flex items-center justify-between gap-3 px-4 py-2.5">
              <div class="flex min-w-0 flex-1 items-center gap-3">
                <span class="w-6 text-center font-mono text-xs text-gray-400">{{ idx + 1 }}</span>
                <img v-if="song.cover_url" :src="artworkUrl(song.cover_url)" :alt="song.name" class="h-10 w-10 shrink-0 rounded-lg object-cover" />
                <div v-else class="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-purple-50 text-purple-600">
                  <Music :size="16" />
                </div>
                <div class="min-w-0 flex-1">
                  <div class="truncate text-sm font-semibold text-gray-900">{{ song.name }}</div>
                  <div class="truncate text-xs text-gray-500">{{ song.artist }}<span v-if="song.album"> · {{ song.album }}</span></div>
                </div>
              </div>
              <div class="flex shrink-0 items-center gap-2">
                <span class="hidden font-mono text-xs text-gray-400 sm:inline">{{ formatMs(song.duration_ms) }}</span>
                <QueueActionButton
                  kind="queue"
                  :state="actionFeedback.stateOf(`jf:${song.id}:q`)"
                  :title="bi('加入队列', 'Add to queue')"
                  :done-title="bi('已加入队列', 'Added to queue')"
                  @click="enqueueJellyfinSong(song, false)"
                />
                <QueueActionButton
                  kind="play"
                  :state="actionFeedback.stateOf(`jf:${song.id}:p`)"
                  :title="bi('立即播放', 'Play now')"
                  :done-title="bi('已开始播放', 'Playing now')"
                  @click="enqueueJellyfinSong(song, true)"
                />
              </div>
            </div>
          </div>
        </div>
      </template>

      <template v-else-if="jfLibrary">
        <div v-if="jfLibrary.latest_albums?.length" class="space-y-2.5">
          <h3 class="text-sm font-semibold text-gray-700">{{ bi('最近添加专辑', 'Latest Albums') }}</h3>
          <div class="grid grid-cols-2 gap-3 sm:grid-cols-4 md:grid-cols-6">
            <button
              v-for="al in jfLibrary.latest_albums"
              :key="al.id"
              type="button"
              class="group overflow-hidden rounded-xl border border-gray-200 bg-white text-left shadow-sm hover:border-purple-300"
              @click="playJellyfinCollection('album', al.id, `《${al.name}》`)"
            >
              <div class="aspect-square w-full bg-purple-50 overflow-hidden">
                <img v-if="al.cover_url" :src="artworkUrl(al.cover_url)" :alt="al.name" class="h-full w-full object-cover group-hover:scale-105 transition" />
                <div v-else class="flex h-full w-full items-center justify-center text-purple-400"><Disc3 :size="28" /></div>
              </div>
              <div class="p-2">
                <div class="truncate text-xs font-medium text-gray-900">{{ al.name }}</div>
                <div class="truncate text-[11px] text-gray-500">{{ al.artist }}</div>
              </div>
            </button>
          </div>
        </div>

        <div v-if="jfLibrary.favorites?.length || jfLibrary.most_played?.length" class="music-list-card overflow-hidden rounded-2xl border border-gray-200 bg-white shadow-sm">
          <div class="border-b border-gray-100 px-4 py-2.5 text-xs font-semibold text-gray-600">
            {{ jfLibrary.favorites?.length ? bi('Jellyfin 收藏歌曲', 'Jellyfin Favorite Tracks') : bi('最多播放', 'Most Played') }}
          </div>
          <div class="divide-y divide-gray-100">
            <div
              v-for="song in (jfLibrary.favorites?.length ? jfLibrary.favorites : jfLibrary.most_played).slice(0, 20)"
              :key="song.id"
              class="music-list-row flex items-center justify-between gap-3 px-4 py-2.5"
            >
              <div class="min-w-0 flex-1">
                <div class="truncate text-sm font-medium text-gray-900">{{ song.name }}</div>
                <div class="truncate text-xs text-gray-500">{{ song.artist }}<span v-if="song.album"> · {{ song.album }}</span></div>
              </div>
              <div class="flex shrink-0 items-center gap-2">
                <span class="hidden font-mono text-xs text-gray-400 sm:inline">{{ formatMs(song.duration_ms) }}</span>
                <QueueActionButton
                  kind="queue"
                  :state="actionFeedback.stateOf(`jf:${song.id}:q`)"
                  :title="bi('加入队列', 'Add to queue')"
                  :done-title="bi('已加入队列', 'Added to queue')"
                  @click="enqueueJellyfinSong(song, false)"
                />
                <QueueActionButton
                  kind="play"
                  :state="actionFeedback.stateOf(`jf:${song.id}:p`)"
                  :title="bi('立即播放', 'Play now')"
                  :done-title="bi('已开始播放', 'Playing now')"
                  @click="enqueueJellyfinSong(song, true)"
                />
              </div>
            </div>
          </div>
        </div>
      </template>
    </template>

    <!-- UPLOAD MEDIA -->
    <template v-else-if="mode === 'upload'">
      <div class="rounded-2xl border border-gray-200 bg-white p-5 shadow-sm space-y-4">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 class="text-sm font-semibold text-gray-900">{{ bi('拖拽上传本地音视频临时播歌', 'Drag & Drop Local Audio / Video Upload') }}</h3>
            <p class="mt-0.5 text-xs text-gray-500">
              {{ bi(`支持常见音频与视频（mp4/mkv/mov 等会自动无损抽取音轨），单文件上限 ${uploadMaxMbActual} MiB，播完或清空队列自动清理。`, `Supports audio & video (video audio tracks are auto-extracted losslessly). Max ${uploadMaxMbActual} MiB/file; auto-cleaned after playback.`) }}
            </p>
          </div>
          <div class="flex items-center gap-1 rounded-lg bg-gray-100 p-1 text-xs">
            <button
              type="button"
              :class="['rounded-md px-2.5 py-1 font-medium transition', uploadAction === 'play' ? 'bg-white text-blue-600 shadow-sm' : 'text-gray-600']"
              @click="uploadAction = 'play'"
            >
              {{ bi('立即播放', 'Play Now') }}
            </button>
            <button
              type="button"
              :class="['rounded-md px-2.5 py-1 font-medium transition', uploadAction === 'next' ? 'bg-white text-blue-600 shadow-sm' : 'text-gray-600']"
              @click="uploadAction = 'next'"
            >
              {{ bi('下一首', 'Play Next') }}
            </button>
            <button
              type="button"
              :class="['rounded-md px-2.5 py-1 font-medium transition', uploadAction === 'queue' ? 'bg-white text-blue-600 shadow-sm' : 'text-gray-600']"
              @click="uploadAction = 'queue'"
            >
              {{ bi('加入队尾', 'Add to Queue') }}
            </button>
          </div>
        </div>

        <label
          :class="[
            'flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-10 text-center transition',
            uploadDragOver ? 'border-blue-500 bg-blue-50/70' : 'border-gray-300 bg-gray-50/60 hover:border-blue-400 hover:bg-blue-50/30',
            uploading ? 'pointer-events-none opacity-70' : '',
          ]"
          @dragover.prevent="uploadDragOver = true"
          @dragleave.prevent="uploadDragOver = false"
          @drop.prevent="onDrop"
        >
          <Loader2 v-if="uploading" :size="32" class="mb-2 animate-spin text-blue-600" />
          <Upload v-else :size="32" class="mb-2 text-blue-600" />
          <div class="text-sm font-medium text-gray-800">
            {{ uploading ? bi(`正在上传并解析音轨... ${uploadPercent}%`, `Uploading & processing... ${uploadPercent}%`) : bi('拖拽音视频文件到此处，或点击选择文件', 'Drop audio/video files here, or click to browse') }}
          </div>
          <div class="mt-1 text-xs text-gray-400">
            mp3 / flac / wav / m4a / ogg / opus / mp4 / mov / mkv / avi / webm
          </div>
          <div v-if="uploading" class="mt-3 h-2 w-60 overflow-hidden rounded-full bg-gray-200">
            <div class="h-full bg-blue-600 transition-all" :style="{ width: `${uploadPercent}%` }" />
          </div>
          <input type="file" class="sr-only" multiple accept="audio/*,video/*" :disabled="uploading" @change="onFileChange" />
        </label>

        <div v-if="uploadItems.length" class="space-y-2 pt-2">
          <div class="flex items-center justify-between text-xs text-gray-500">
            <span>{{ bi(`当前暂存文件（${uploadItems.length}）`, `Temporary uploaded files (${uploadItems.length})`) }}</span>
            <button type="button" class="hover:text-blue-600" @click="loadUploads">{{ bi('刷新', 'Refresh') }}</button>
          </div>
          <div class="divide-y divide-gray-100 rounded-xl border border-gray-200">
            <div v-for="item in uploadItems" :key="item.upload_id" class="flex items-center justify-between gap-3 px-3.5 py-2.5">
              <div class="flex min-w-0 items-center gap-2.5">
                <FileAudio :size="16" class="shrink-0 text-blue-500" />
                <div class="min-w-0">
                  <div class="truncate text-sm font-medium text-gray-900">{{ item.title }}</div>
                  <div class="text-xs text-gray-500">
                    {{ formatBytes(item.size) }}
                    <span v-if="item.duration_ms"> · {{ formatMs(item.duration_ms) }}</span>
                    <span v-if="item.extracted_from_video" class="ml-1 rounded bg-purple-50 px-1.5 py-0.5 text-[10px] text-purple-700">{{ bi('视频音轨', 'Video audio') }}</span>
                  </div>
                </div>
              </div>
              <button
                type="button"
                class="rounded-lg p-1.5 text-gray-400 hover:bg-red-50 hover:text-red-600"
                :title="bi('删除临时文件', 'Delete temp file')"
                @click="removeUpload(item.upload_id)"
              >
                <Trash2 :size="15" />
              </button>
            </div>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

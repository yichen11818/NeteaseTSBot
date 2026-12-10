<script setup lang="ts">
import { artworkUrl } from '../utils/artwork'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  Bookmark,
  Heart,
  Music,
  ListMusic,
  Trash2,
  Play,
  Plus,
  ExternalLink,
} from 'lucide-vue-next'
import EmptyState from '../components/EmptyState.vue'
import FloatingErrorToast from '../components/FloatingErrorToast.vue'
import { apiPost } from '../api'
import { useTransientMessage } from '../composables/useTransientMessage'
import { buildNeteaseQueuePayload } from '../utils/queue'
import { qqmusicQualityPayload } from '../utils/qqmusicQuality'
import {
  getFavoriteSongKey,
  getFavoritePlaylists,
  getFavoriteSongs,
  parseTrackRef,
  removeFavoritePlaylist,
  removeFavoriteSong,
  toggleFavoritePlaylist,
  type FavoritePlaylist,
  type FavoriteSong,
} from '../utils/favorites'
import { formatSourceBadge, useI18n } from '../i18n'

const { t, bi } = useI18n()
const router = useRouter()

const activeTab = ref<'songs' | 'playlists'>('songs')
const songs = ref<FavoriteSong[]>([])
const playlists = ref<FavoritePlaylist[]>([])
const { message: actionError, showMessage: showActionError } = useTransientMessage()

function refresh() {
  songs.value = getFavoriteSongs()
  playlists.value = getFavoritePlaylists()
}

const sortedSongs = computed(() => {
  return [...songs.value].sort((a, b) => Number(b._fav_at || 0) - Number(a._fav_at || 0))
})

const sortedPlaylists = computed(() => {
  return [...playlists.value].sort((a, b) => Number(b._fav_at || 0) - Number(a._fav_at || 0))
})

function formatDuration(durationMs?: number): string {
  const ms = Number(durationMs)
  if (!Number.isFinite(ms) || ms <= 0) return '--:--'
  const minutes = Math.floor(ms / 60000)
  const seconds = Math.floor((ms % 60000) / 1000)
  return `${minutes}:${seconds.toString().padStart(2, '0')}`
}

const EXPLICIT_NON_BILIBILI_SOURCES = new Set([
  'qqmusic',
  'kugou',
  'jellyfin',
  'ytdlp',
  'url',
  'local',
  'upload',
  'netease',
])

function isBilibiliSong(song: FavoriteSong): boolean {
  const parsed = parseTrackRef(song.track_id)
  const explicit = String(song.source || parsed.source || '').trim().toLowerCase()
  if (explicit && explicit !== 'bilibili') return false
  return explicit === 'bilibili' || String(song.track_id || '').toLowerCase().startsWith('bilibili:') || !!song.video_id
}

function getSongSource(song: FavoriteSong): string {
  const parsed = parseTrackRef(song.track_id)
  const explicit = String(song.source || parsed.source || '').trim().toLowerCase()
  if (explicit === 'bilibili') return 'bilibili'
  if (EXPLICIT_NON_BILIBILI_SOURCES.has(explicit)) return explicit
  if (explicit) return explicit
  if (song.song_mid) return 'qqmusic'
  if (song.item_id) return 'jellyfin'
  if (song.path) return 'local'
  if (isBilibiliSong(song)) return 'bilibili'
  return 'netease'
}

function getSongArtists(song: FavoriteSong): string {
  if (song.artist) return song.artist
  return (song.ar || []).map((artist) => artist.name).join(', ')
}

function getSongAlbum(song: FavoriteSong): string {
  return song.album || song.al?.name || ''
}

function getSongArtwork(song: FavoriteSong): string {
  return song.artwork_url || song.al?.picUrl || ''
}

function getSongWebpageUrl(song: FavoriteSong): string {
  const source = getSongSource(song)
  const raw = String(
    song.webpage_url
    || (source === 'ytdlp' || source === 'url' ? song.source_url : '')
    || '',
  ).trim()
  return /^https?:\/\//i.test(raw) ? raw : ''
}

function extractLocalPath(trackId?: string): string {
  const raw = String(trackId || '').trim()
  if (!raw.toLowerCase().startsWith('local:')) return ''
  const suffix = raw.slice('local:'.length).trim()
  if (!suffix || /^[0-9a-f]{16}$/i.test(suffix)) return ''
  return suffix
}

function getSongSourceLabel(song: FavoriteSong): string {
  return formatSourceBadge(getSongSource(song))
}

function getBilibiliVideoId(song: FavoriteSong): string {
  const raw = String(song.video_id || song.track_id || song.webpage_url || '').trim()
  const match = raw.match(/(BV[0-9A-Za-z]+|av\d+)/i)
  if (!match) return ''
  const token = match[1]
  return token.toLowerCase().startsWith('bv') ? `BV${token.slice(2)}` : token.toLowerCase()
}

async function enqueueFavoriteSong(song: FavoriteSong, playNow: boolean) {
  const source = getSongSource(song)
  const parsed = parseTrackRef(song.track_id)

  if (source === 'bilibili') {
    const videoId = getBilibiliVideoId(song)
    if (!videoId) {
      throw new Error(bi('未找到 B 站视频 ID', 'Bilibili video ID not found'))
    }
    await apiPost('/queue/bilibili', {
      video_id: videoId,
      title: song.name,
      artist: getSongArtists(song),
      album: getSongAlbum(song),
      play_now: playNow,
      cover_url: getSongArtwork(song),
      duration_ms: song.dt,
    })
    return
  }

  if (source === 'qqmusic') {
    const songMid = String(song.song_mid || parsed.song_mid || '').trim()
    if (!songMid) {
      throw new Error(bi('未找到 QQ 音乐歌曲 MID', 'QQ Music song MID not found'))
    }
    await apiPost('/queue/qqmusic', {
      song_mid: songMid,
      title: song.name,
      artist: getSongArtists(song),
      album_mid: String(song.album_mid || ''),
      play_now: playNow,
      ...qqmusicQualityPayload(),
      duration_ms: song.dt,
    })
    return
  }

  if (source === 'kugou') {
    const songId = String(song.song_id || parsed.song_id || '').trim()
    if (!songId) {
      throw new Error(bi('未找到酷狗歌曲 ID', 'Kugou song ID not found'))
    }
    await apiPost('/queue/kugou', {
      song_id: songId,
      title: song.name,
      artist: getSongArtists(song),
      album: getSongAlbum(song),
      duration_ms: song.dt,
      cover_url: getSongArtwork(song),
      play_now: playNow,
    })
    return
  }

  if (source === 'jellyfin') {
    const itemId = String(song.item_id || parsed.item_id || '').trim()
    if (!itemId) {
      throw new Error(bi('未找到 Jellyfin 曲目 ID', 'Jellyfin item ID not found'))
    }
    await apiPost('/queue/jellyfin', {
      item_id: itemId,
      title: song.name,
      artist: getSongArtists(song),
      album: getSongAlbum(song),
      duration_ms: song.dt,
      cover_url: getSongArtwork(song),
      play_now: playNow,
    })
    return
  }

  if (source === 'ytdlp') {
    const targetUrl = String(song.webpage_url || song.source_url || '').trim()
    if (!targetUrl) {
      throw new Error(bi('未找到原视频链接', 'Original media URL not found'))
    }
    await apiPost('/queue/ytdlp', {
      url: targetUrl,
      title: song.name,
      artist: getSongArtists(song),
      album: getSongAlbum(song),
      cover_url: getSongArtwork(song),
      duration_ms: song.dt,
      play_now: playNow,
    })
    return
  }

  if (source === 'url') {
    const streamUrl = String(song.source_url || song.webpage_url || '').trim()
    if (!streamUrl) {
      throw new Error(bi('未找到直链音频地址', 'Direct stream URL not found'))
    }
    await apiPost('/queue/url', {
      url: streamUrl,
      title: song.name,
      artist: getSongArtists(song),
      play_now: playNow,
    })
    return
  }

  if (source === 'local') {
    const localPath = String(song.path || song.source_url || extractLocalPath(song.track_id)).trim()
    if (!localPath) {
      throw new Error(bi('未找到本地音频路径', 'Local audio path not found'))
    }
    await apiPost('/queue/local', {
      path: localPath,
      play_now: playNow,
    })
    return
  }

  if (source === 'upload') {
    throw new Error(bi('临时上传曲目不支持从收藏重播', 'Temporary uploads cannot be replayed from bookmarks'))
  }

  await apiPost('/queue/netease', buildNeteaseQueuePayload(song, playNow))
}

async function playSong(song: FavoriteSong) {
  try {
    await enqueueFavoriteSong(song, true)
  } catch (e: any) {
    const msg = String(e?.message ?? e)
    showActionError(bi(`点歌失败: ${msg}`, `Failed to play track: ${msg}`))
  }
}

async function addToQueue(song: FavoriteSong) {
  try {
    await enqueueFavoriteSong(song, false)
  } catch (e: any) {
    const msg = String(e?.message ?? e)
    showActionError(bi(`添加到队列失败: ${msg}`, `Failed to add to queue: ${msg}`))
  }
}

function openPlaylist(playlist: FavoritePlaylist) {
  void router.push(`/playlist/${playlist.id}`)
}

function unfavSong(song: FavoriteSong) {
  removeFavoriteSong(song)
  refresh()
}

function unfavPlaylist(id: number) {
  removeFavoritePlaylist(id)
  refresh()
}

function togglePlaylist(pl: FavoritePlaylist) {
  toggleFavoritePlaylist(pl)
  refresh()
}

onMounted(refresh)
</script>

<template>
  <div class="h-full flex flex-col bg-gray-50">
    <div class="bg-white border-b border-gray-200 px-4 md:px-6 py-4 sticky top-0 z-20 transition-colors">
      <div class="max-w-6xl mx-auto flex items-center justify-between gap-3">
        <div class="flex items-center gap-3 min-w-0">
          <div class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-blue-200 bg-blue-50 text-blue-600">
            <Bookmark :size="18" />
          </div>
          <div class="flex items-center gap-3 min-w-0">
            <h1 class="text-lg sm:text-xl font-semibold text-gray-900 tracking-tight whitespace-nowrap">{{ t('nav.favorites') }}</h1>
            <span class="hidden md:inline-block border-l border-gray-200 pl-3 text-xs text-gray-500 truncate">
              {{ bi('仅保存在当前浏览器本地的歌曲与歌单', 'Songs and playlists saved locally in this browser only') }}
            </span>
          </div>
        </div>

        <div class="theme-filter-group inline-flex shrink-0 rounded-xl p-1" role="tablist" :aria-label="bi('本地收藏分类', 'Bookmark categories')">
          <button
            type="button"
            role="tab"
            :aria-selected="activeTab === 'songs'"
            class="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all whitespace-nowrap"
            :class="activeTab === 'songs' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
            @click="activeTab = 'songs'"
          >
            <Music :size="14" />
            <span>{{ bi('歌曲', 'Songs') }}</span>
            <span class="opacity-60">{{ sortedSongs.length }}</span>
          </button>

          <button
            type="button"
            role="tab"
            :aria-selected="activeTab === 'playlists'"
            class="inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all whitespace-nowrap"
            :class="activeTab === 'playlists' ? 'theme-filter-tab-active' : 'theme-filter-tab'"
            @click="activeTab = 'playlists'"
          >
            <ListMusic :size="14" />
            <span>{{ bi('歌单', 'Playlists') }}</span>
            <span class="opacity-60">{{ sortedPlaylists.length }}</span>
          </button>
        </div>
      </div>
    </div>

    <div class="flex-1 overflow-y-auto px-4 md:px-6 py-5 pb-8 scrollbar-thin">
      <template v-if="activeTab === 'songs'">
        <EmptyState
          v-if="sortedSongs.length === 0"
          :icon="Music"
          :title="bi('暂无本地收藏歌曲', 'No bookmarked songs yet')"
          :description="bi('你可以在网易云、QQ音乐或 B 站搜索结果里点击心形收藏到本地', 'Click the heart icon on Netease, QQ Music, or Bilibili search results to bookmark tracks locally')"
        />

        <div v-else class="music-list-card bg-white rounded-2xl border border-gray-200 shadow-sm overflow-hidden max-w-6xl mx-auto fade-in">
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
              v-for="(song, index) in sortedSongs"
              :key="getFavoriteSongKey(song) || song.id"
              class="grid music-grid-std group px-4 py-2.5 music-list-row"
            >
              <div class="music-list-index hidden lg:block text-center text-xs text-gray-400 font-mono tabular-nums font-medium">
                {{ index + 1 }}
              </div>

              <div class="flex items-center gap-3 min-w-0">
                <div class="w-10 h-10 rounded-lg overflow-hidden flex-shrink-0 relative group/cover shadow-sm bg-gray-100">
                  <img
                    v-if="getSongArtwork(song)"
                    referrerpolicy="no-referrer"
                    :src="artworkUrl(getSongArtwork(song))"
                    :alt="song.name"
                    class="w-full h-full object-cover"
                  />
                  <div v-else class="theme-accent-gradient w-full h-full flex items-center justify-center">
                    <Music :size="16" class="opacity-80" />
                  </div>
                  <div
                    class="absolute inset-0 bg-black/35 opacity-0 group-hover/cover:opacity-100 flex items-center justify-center transition-all cursor-pointer backdrop-blur-[1px]"
                    @click="playSong(song)"
                  >
                    <Play :size="16" class="text-white drop-shadow-md" fill="currentColor" />
                  </div>
                </div>

                <div class="min-w-0 flex-1">
                  <div class="flex items-center gap-1.5 min-w-0">
                    <span class="music-list-title font-semibold text-gray-900 truncate text-sm transition-colors" :title="song.name">
                      {{ song.name }}
                    </span>
                    <span class="shrink-0 whitespace-nowrap rounded-md bg-gray-100 px-1.5 py-0.5 text-[10px] font-medium text-gray-500">
                      {{ getSongSourceLabel(song) }}
                    </span>
                  </div>
                  <div class="text-xs text-gray-500 lg:hidden truncate mt-0.5">
                    {{ getSongArtists(song) || bi('未知作者', 'Unknown artist') }}
                  </div>
                </div>
              </div>

              <div class="hidden lg:block text-[13px] text-gray-600 truncate" :title="getSongArtists(song)">
                {{ getSongArtists(song) || bi('未知作者', 'Unknown artist') }}
              </div>

              <div class="hidden lg:block text-[13px] text-gray-500 truncate" :title="getSongAlbum(song)">
                {{ getSongAlbum(song) || '—' }}
              </div>

              <div class="hidden lg:block text-right text-xs text-gray-400 font-mono tabular-nums whitespace-nowrap">
                {{ formatDuration(song.dt) }}
              </div>

              <div class="flex items-center justify-end gap-1">
                <a
                  v-if="(isBilibiliSong(song) || getSongSource(song) === 'ytdlp' || getSongSource(song) === 'url') && getSongWebpageUrl(song)"
                  :href="getSongWebpageUrl(song)"
                  target="_blank"
                  rel="noreferrer noopener"
                  class="music-list-action"
                  :title="isBilibiliSong(song) ? bi('打开原视频', 'Open original video') : bi('打开原链接', 'Open original link')"
                >
                  <ExternalLink :size="16" />
                </a>

                <button
                  type="button"
                  class="music-list-action"
                  :title="bi('添加到队列', 'Add to queue')"
                  @click="addToQueue(song)"
                >
                  <Plus :size="16" />
                </button>

                <button
                  type="button"
                  class="music-list-action"
                  :title="bi('立即播放', 'Play now')"
                  @click="playSong(song)"
                >
                  <Play :size="16" />
                </button>

                <button
                  type="button"
                  class="music-list-action music-list-action--danger"
                  :title="bi('取消收藏', 'Remove bookmark')"
                  @click="unfavSong(song)"
                >
                  <Trash2 :size="16" />
                </button>
              </div>
            </div>
          </div>
        </div>
      </template>

      <template v-else>
        <EmptyState
          v-if="sortedPlaylists.length === 0"
          :icon="ListMusic"
          :title="bi('暂无本地收藏歌单', 'No bookmarked playlists yet')"
          :description="bi('你可以在歌单广场或歌单详情页点击心形收藏到本地', 'Click the heart icon in Playlists or a playlist detail page to bookmark it locally')"
        />

        <div v-else class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 xl:grid-cols-6 gap-3 sm:gap-4 md:gap-6 max-w-6xl mx-auto">
          <div
            v-for="pl in sortedPlaylists"
            :key="pl.id"
            class="group relative flex flex-col gap-3"
          >
            <div
              class="relative aspect-square rounded-xl overflow-hidden shadow-sm transition-all duration-300 group-hover:shadow-xl group-hover:-translate-y-1 cursor-pointer"
              @click="openPlaylist(pl)"
            >
              <img
                v-if="pl.coverImgUrl || pl.picUrl"
                referrerpolicy="no-referrer"
                :src="(pl.coverImgUrl || pl.picUrl) + '?param=300y300'"
                :alt="pl.name"
                class="w-full h-full object-cover transition-transform duration-500 group-hover:scale-110"
              />
              <div v-else class="theme-accent-gradient w-full h-full flex items-center justify-center">
                <ListMusic :size="24" class="opacity-85" />
              </div>
            </div>

            <div class="min-w-0">
              <h3 class="font-bold text-gray-900 text-sm line-clamp-2 leading-snug group-hover:text-blue-600 transition-colors mb-1" :title="pl.name">
                {{ pl.name }}
              </h3>
              <p class="text-xs text-gray-500 truncate">{{ pl.creator?.nickname }}</p>
            </div>

            <div class="flex items-center gap-2">
              <button
                class="btn-secondary text-xs py-1 px-2 flex-1 justify-center"
                @click="openPlaylist(pl)"
              >
                {{ bi('查看', 'View') }}
              </button>
              <button
                class="btn-secondary text-xs py-1 px-2"
                :title="bi('取消收藏', 'Remove bookmark')"
                @click="unfavPlaylist(pl.id)"
              >
                <Trash2 :size="14" />
              </button>
              <button
                class="btn-secondary text-xs py-1 px-2 text-red-500"
                :title="bi('已收藏', 'Bookmarked')"
                @click="togglePlaylist(pl)"
              >
                <Heart :size="14" fill="currentColor" />
              </button>
            </div>
          </div>
        </div>
      </template>
    </div>
  </div>
  <FloatingErrorToast :message="actionError" />
</template>

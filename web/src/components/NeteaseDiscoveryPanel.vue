<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import {
  Flame,
  Sparkles,
  Radio,
  RefreshCw,
  Loader2,
  Music,
  LogIn,
} from 'lucide-vue-next'
import { apiGet, apiPost } from '../api'
import { artworkUrl } from '../utils/artwork'
import { buildNeteaseQueuePayload, enqueueNeteaseTracks, summarizeBulkEnqueueFailures } from '../utils/queue'
import { DEMO_MODE } from '../demoMode'
import { useI18n } from '../i18n'
import QueueActionButton from './QueueActionButton.vue'
import { emitActionFeedback, useActionFeedback } from '../composables/useActionFeedback'

const emit = defineEmits<{
  status: [msg: string]
  error: [msg: string]
}>()

const { bi } = useI18n()
const router = useRouter()

type DiscoveryTab = 'toplist' | 'daily' | 'fm'
const activeTab = ref<DiscoveryTab>('toplist')

interface ToplistItem {
  id: string
  name: string
  coverImgUrl: string
  updateFrequency: string
  description: string
  playCount: number
  trackCount: number
}

const toplists = ref<ToplistItem[]>([])
const toplistLoading = ref(false)
const toplistLoaded = ref(false)
const toplistError = ref('')

const dailySongs = ref<any[]>([])
const dailyLoading = ref(false)
const dailyLoaded = ref(false)
const dailyRequiresLogin = ref(false)
const dailyError = ref('')

const fmSongs = ref<any[]>([])
const fmLoading = ref(false)
const fmLoaded = ref(false)
const fmRequiresLogin = ref(false)
const fmError = ref('')

const bulkBusy = ref(false)
const actionFeedback = useActionFeedback()

const currentSongs = computed(() => (activeTab.value === 'daily' ? dailySongs.value : fmSongs.value))

function songTitle(song: any): string {
  return String(song?.name || song?.title || '').trim()
}

function songArtist(song: any): string {
  return ((song?.ar || song?.artists) || [])
    .map((a: any) => a?.name)
    .filter(Boolean)
    .join(', ')
}

function songCover(song: any): string {
  if (DEMO_MODE) return `${import.meta.env.BASE_URL}demo-cover.svg`
  const raw = String(song?.al?.picUrl || song?.album?.picUrl || '').trim()
  return raw ? `${raw}?param=100y100` : ''
}

function toplistCover(item: ToplistItem): string {
  if (DEMO_MODE) return `${import.meta.env.BASE_URL}demo-cover.svg`
  const raw = String(item.coverImgUrl || '').trim()
  return raw ? `${raw}?param=160y160` : ''
}

async function loadToplists(force = false) {
  if (toplistLoaded.value && !force) return
  toplistLoading.value = true
  toplistError.value = ''
  try {
    const res = await apiGet<{ list: ToplistItem[] }>('/netease/toplist?limit=8')
    toplists.value = Array.isArray(res?.list) ? res.list : []
    toplistLoaded.value = true
  } catch (e: any) {
    toplistError.value = String(e?.message ?? e)
  } finally {
    toplistLoading.value = false
  }
}

async function loadDailySongs(force = false) {
  if (dailyLoaded.value && !force) return
  dailyLoading.value = true
  dailyError.value = ''
  try {
    const res = await apiGet<{ requires_login?: boolean; songs?: any[] }>('/netease/recommend/songs')
    dailyRequiresLogin.value = Boolean(res?.requires_login)
    dailySongs.value = Array.isArray(res?.songs) ? res.songs : []
    dailyLoaded.value = true
  } catch (e: any) {
    dailyError.value = String(e?.message ?? e)
  } finally {
    dailyLoading.value = false
  }
}

async function loadPersonalFm(force = false) {
  if (fmLoaded.value && !force) return
  fmLoading.value = true
  fmError.value = ''
  try {
    const res = await apiGet<{ requires_login?: boolean; songs?: any[] }>('/netease/personal-fm')
    fmRequiresLogin.value = Boolean(res?.requires_login)
    fmSongs.value = Array.isArray(res?.songs) ? res.songs : []
    fmLoaded.value = true
  } catch (e: any) {
    fmError.value = String(e?.message ?? e)
  } finally {
    fmLoading.value = false
  }
}

function selectTab(tab: DiscoveryTab) {
  activeTab.value = tab
  if (tab === 'toplist') void loadToplists()
  else if (tab === 'daily') void loadDailySongs()
  else if (tab === 'fm') void loadPersonalFm()
}

function openToplist(item: ToplistItem) {
  void router.push(`/playlist/${item.id}`)
}

async function enqueueOne(song: any, playNow: boolean) {
  const key = `song:${song?.id}:${playNow ? 'play' : 'queue'}`
  await actionFeedback.run(
    key,
    async () => {
      const res = await apiPost<{ ok: boolean; id: number }>('/queue/netease', {
        ...buildNeteaseQueuePayload(song, playNow),
      })
      const title = songTitle(song)
      const msg = playNow
        ? bi(`正在播放「${title}」 #${res.id}`, `Now playing "${title}" #${res.id}`)
        : bi(`已加入队列「${title}」 #${res.id}`, `Queued "${title}" #${res.id}`)
      emitActionFeedback({
        action: playNow ? 'play' : 'queue',
        title,
        count: 1,
        message: msg,
      })
      emit('status', msg)
    },
    {
      onError(e: any) {
        emit('error', String(e?.message ?? e))
      },
    },
  )
}

async function enqueueAll(playFirst: boolean) {
  const list = currentSongs.value
  if (!list.length || bulkBusy.value) return
  const key = `bulk:${activeTab.value}:${playFirst ? 'play' : 'queue'}`
  bulkBusy.value = true
  try {
    await actionFeedback.run(
      key,
      async () => {
        const summary = await enqueueNeteaseTracks(list, { playFirst })
        if (summary.addedCount > 0) {
          const label = activeTab.value === 'daily' ? bi('每日推荐', 'Daily Picks') : bi('私人 FM', 'Personal FM')
          const msg = bi(
            `已从${label}加入 ${summary.addedCount} 首歌曲${playFirst ? '并开始播放' : ''}`,
            `Added ${summary.addedCount} tracks from ${label}${playFirst ? ' and started playback' : ''}`,
          )
          emitActionFeedback({
            action: playFirst ? 'play' : 'queue',
            count: summary.addedCount,
            message: msg,
          })
          emit('status', msg)
        }
        if (summary.failed.length > 0) {
          emit('error', summarizeBulkEnqueueFailures(summary.failed))
        }
      },
      {
        onError(e: any) {
          emit('error', String(e?.message ?? e))
        },
      },
    )
  } finally {
    bulkBusy.value = false
  }
}

onMounted(() => {
  void loadToplists()
})
</script>

<template>
  <div class="space-y-4">
    <!-- Section header & tabs -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-2">
        <span class="w-1 h-4 bg-red-500 rounded-full" />
        <h3 class="text-sm font-bold text-gray-900 uppercase tracking-wider">
          {{ bi('网易云音乐发现', 'NetEase Music Discovery') }}
        </h3>
      </div>

      <div class="inline-flex items-center gap-1 rounded-xl bg-gray-100/90 p-1">
        <button
          type="button"
          @click="selectTab('toplist')"
          :class="[
            'inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all',
            activeTab === 'toplist'
              ? 'bg-white text-gray-900 shadow-sm'
              : 'text-gray-600 hover:text-gray-900',
          ]"
        >
          <Flame :size="13" class="text-red-500" />
          <span>{{ bi('官方排行榜', 'Official Charts') }}</span>
        </button>

        <button
          type="button"
          @click="selectTab('daily')"
          :class="[
            'inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all',
            activeTab === 'daily'
              ? 'bg-white text-gray-900 shadow-sm'
              : 'text-gray-600 hover:text-gray-900',
          ]"
        >
          <Sparkles :size="13" class="text-amber-500" />
          <span>{{ bi('每日推荐', 'Daily Picks') }}</span>
        </button>

        <button
          type="button"
          @click="selectTab('fm')"
          :class="[
            'inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all',
            activeTab === 'fm'
              ? 'bg-white text-gray-900 shadow-sm'
              : 'text-gray-600 hover:text-gray-900',
          ]"
        >
          <Radio :size="13" class="text-blue-500" />
          <span>{{ bi('私人 FM', 'Personal FM') }}</span>
        </button>
      </div>
    </div>

    <!-- Official Toplists Grid -->
    <div v-if="activeTab === 'toplist'">
      <div v-if="toplistLoading" class="flex items-center justify-center py-10 text-gray-400 gap-2 text-sm">
        <Loader2 :size="18" class="animate-spin" />
        <span>{{ bi('加载排行榜中...', 'Loading official charts...') }}</span>
      </div>
      <div v-else-if="toplistError" class="rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-3 text-xs text-amber-800 flex items-center justify-between gap-2">
        <span>{{ bi('排行榜暂时加载失败：', 'Failed to load charts: ') }}{{ toplistError }}</span>
        <button type="button" class="btn-secondary !px-2.5 !py-1 text-xs" @click="loadToplists(true)">
          {{ bi('重试', 'Retry') }}
        </button>
      </div>
      <div v-else-if="toplists.length" class="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <button
          v-for="chart in toplists"
          :key="chart.id"
          type="button"
          @click="openToplist(chart)"
          class="group text-left rounded-xl border border-gray-100 bg-white p-2.5 shadow-sm hover:border-blue-200 hover:shadow-md transition-all"
        >
          <div class="relative aspect-square w-full overflow-hidden rounded-lg bg-gray-100 mb-2">
            <img
              v-if="toplistCover(chart)"
              referrerpolicy="no-referrer"
              :src="artworkUrl(toplistCover(chart))"
              :alt="chart.name"
              class="h-full w-full object-cover transition-transform duration-300 group-hover:scale-105"
            />
            <div v-else class="flex h-full w-full items-center justify-center text-gray-300">
              <Music :size="24" />
            </div>
            <span
              v-if="chart.updateFrequency"
              class="absolute bottom-1.5 right-1.5 rounded-md bg-black/65 px-1.5 py-0.5 text-[10px] font-medium text-white backdrop-blur-sm"
            >
              {{ chart.updateFrequency }}
            </span>
          </div>
          <div class="text-xs font-semibold text-gray-900 truncate group-hover:text-blue-600 transition-colors">
            {{ chart.name }}
          </div>
          <div v-if="chart.description" class="text-[11px] text-gray-400 truncate mt-0.5">
            {{ chart.description }}
          </div>
        </button>
      </div>
    </div>

    <!-- Daily Picks & Personal FM Track List -->
    <div v-else class="space-y-3">
      <div
        v-if="(activeTab === 'daily' && dailyLoading) || (activeTab === 'fm' && fmLoading)"
        class="flex items-center justify-center py-10 text-gray-400 gap-2 text-sm"
      >
        <Loader2 :size="18" class="animate-spin" />
        <span>{{ activeTab === 'daily' ? bi('正在获取今日推荐...', 'Loading daily picks...') : bi('正在加载私人 FM...', 'Loading Personal FM...') }}</span>
      </div>

      <div
        v-else-if="(activeTab === 'daily' && dailyRequiresLogin) || (activeTab === 'fm' && fmRequiresLogin)"
        class="rounded-xl border border-gray-200 bg-white p-5 text-center space-y-3"
      >
        <div class="mx-auto flex h-11 w-11 items-center justify-center rounded-xl bg-red-50 text-red-500">
          <LogIn :size="20" />
        </div>
        <div class="space-y-1">
          <div class="text-sm font-semibold text-gray-900">
            {{ activeTab === 'daily' ? bi('登录后可查看网易云每日推荐', 'Sign in to NetEase to view Daily Picks') : bi('登录后可开启网易云私人 FM', 'Sign in to NetEase to use Personal FM') }}
          </div>
          <p class="text-xs text-gray-500">
            {{ bi('在系统配置完成网易云扫码登录或配置 Cookie 后，即可一键同步并点播专属推荐。', 'Complete NetEase QR login or set a cookie in Settings to sync and queue personalized recommendations.') }}
          </p>
        </div>
        <RouterLink to="/settings?group=authorization" class="btn-primary inline-flex items-center gap-1.5 !px-4 !py-2 text-xs">
          <LogIn :size="14" />
          {{ bi('前往登录网易云账号', 'Go to NetEase Login') }}
        </RouterLink>
      </div>

      <div
        v-else-if="(activeTab === 'daily' && dailyError) || (activeTab === 'fm' && fmError)"
        class="rounded-xl border border-amber-200 bg-amber-50/70 px-4 py-3 text-xs text-amber-800 flex items-center justify-between gap-2"
      >
        <span>{{ activeTab === 'daily' ? dailyError : fmError }}</span>
        <button
          type="button"
          class="btn-secondary !px-2.5 !py-1 text-xs"
          @click="activeTab === 'daily' ? loadDailySongs(true) : loadPersonalFm(true)"
        >
          {{ bi('重试', 'Retry') }}
        </button>
      </div>

      <div v-else-if="currentSongs.length" class="space-y-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <span class="text-xs text-gray-500">
            {{
              activeTab === 'daily'
                ? bi(`共 ${currentSongs.length} 首今日精选`, `${currentSongs.length} daily recommendations`)
                : bi(`当前批次 ${currentSongs.length} 首私人 FM`, `${currentSongs.length} Personal FM tracks`)
            }}
          </span>
          <div class="flex items-center gap-2">
            <button
              v-if="activeTab === 'fm'"
              type="button"
              :disabled="fmLoading"
              @click="loadPersonalFm(true)"
              class="btn-secondary !px-3 !py-1.5 text-xs inline-flex items-center gap-1"
            >
              <RefreshCw :size="13" :class="fmLoading ? 'animate-spin' : ''" />
              {{ bi('换一批', 'Refresh FM') }}
            </button>
            <QueueActionButton
              kind="play"
              filled
              unstyled
              :size="13"
              :state="actionFeedback.stateOf(`bulk:${activeTab}:play`)"
              :disabled="bulkBusy"
              :title="bi('播放全部', 'Play All')"
              :done-title="bi('已开始播放', 'Started')"
              class="btn-primary !px-3 !py-1.5 text-xs inline-flex items-center gap-1"
              @click="enqueueAll(true)"
            >
              {{ bi('播放全部', 'Play All') }}
              <template #done-label>{{ bi('已开始播放', 'Started') }}</template>
            </QueueActionButton>
            <QueueActionButton
              kind="queue-all"
              unstyled
              :size="13"
              :state="actionFeedback.stateOf(`bulk:${activeTab}:queue`)"
              :disabled="bulkBusy"
              :title="bi('全部加入队列', 'Queue All')"
              :done-title="bi('已全部加入队列', 'Queued All')"
              class="btn-secondary !px-3 !py-1.5 text-xs inline-flex items-center gap-1"
              @click="enqueueAll(false)"
            >
              {{ bi('全部加入队列', 'Queue All') }}
              <template #done-label>{{ bi('已全部加入', 'Queued All') }}</template>
            </QueueActionButton>
          </div>
        </div>

        <div class="rounded-xl border border-gray-100 bg-white divide-y divide-gray-100 overflow-hidden shadow-sm">
          <div
            v-for="song in currentSongs.slice(0, 20)"
            :key="song.id"
            class="flex items-center gap-3 px-3.5 py-2.5 hover:bg-gray-50/80 transition-colors"
          >
            <div class="h-10 w-10 shrink-0 overflow-hidden rounded-lg bg-gray-100">
              <img
                v-if="songCover(song)"
                referrerpolicy="no-referrer"
                :src="artworkUrl(songCover(song))"
                :alt="songTitle(song)"
                class="h-full w-full object-cover"
              />
              <div v-else class="flex h-full w-full items-center justify-center text-gray-300">
                <Music :size="16" />
              </div>
            </div>

            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-1.5 min-w-0">
                <span class="truncate text-sm font-semibold text-gray-900" :title="songTitle(song)">
                  {{ songTitle(song) }}
                </span>
                <span
                  v-if="Number(song?.fee) === 1"
                  class="shrink-0 rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-semibold text-amber-700 border border-amber-500/30 leading-none"
                >
                  VIP
                </span>
                <span
                  v-if="song?.reason"
                  class="hidden sm:inline-block shrink-0 truncate max-w-[11rem] rounded bg-red-50 px-1.5 py-0.5 text-[10px] font-medium text-red-600"
                >
                  {{ song.reason }}
                </span>
              </div>
              <div class="truncate text-xs text-gray-500 mt-0.5">
                {{ songArtist(song) }}
              </div>
            </div>

            <div class="flex items-center gap-1.5 shrink-0">
              <QueueActionButton
                kind="play"
                filled
                :size="15"
                :state="actionFeedback.stateOf(`song:${song.id}:play`)"
                :title="bi('立即播放', 'Play Now')"
                :done-title="bi('已开始播放', 'Playing now')"
                @click="enqueueOne(song, true)"
              />
              <QueueActionButton
                kind="queue"
                :size="15"
                :state="actionFeedback.stateOf(`song:${song.id}:queue`)"
                :title="bi('加入队列', 'Add to Queue')"
                :done-title="bi('已加入队列', 'Added to queue')"
                @click="enqueueOne(song, false)"
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

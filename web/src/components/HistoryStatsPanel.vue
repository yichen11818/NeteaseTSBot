<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  AlertCircle,
  BarChart3,
  Clock,
  Disc3,
  Music,
  Play,
  Sparkles,
  Trophy,
  Users,
} from 'lucide-vue-next'
import { apiGet } from '../api'
import { artworkUrl } from '../utils/artwork'
import { useI18n } from '../i18n'
import QueueActionButton from './QueueActionButton.vue'
import type { ActionFeedbackState } from '../composables/useActionFeedback'

export interface HistoryStatsTopTrack {
  track_id: string
  title: string
  artist: string
  cover_url?: string
  source?: string
  plays: number
}

export interface HistoryStatsRequester {
  name: string
  plays: number
}

export interface HistoryStatsSource {
  source: string
  plays: number
}

export interface HistoryStatsHourly {
  hour: number
  plays: number
}

export interface HistoryStatsDaily {
  date: string
  plays: number
}

export interface HistoryStatsPayload {
  days: number
  total_plays: number
  unique_tracks: number
  total_duration_seconds: number
  top_tracks: HistoryStatsTopTrack[]
  top_requesters: HistoryStatsRequester[]
  source_breakdown: HistoryStatsSource[]
  hourly_activity: HistoryStatsHourly[]
  daily_trend: HistoryStatsDaily[]
}

const props = defineProps<{
  replayingTrackId?: string
  getActionState?: (trackId: string, playNow: boolean) => ActionFeedbackState
}>()

function trackBtnState(trackId: string, playNow: boolean): ActionFeedbackState {
  if (props.getActionState) return props.getActionState(trackId, playNow)
  return props.replayingTrackId === trackId ? 'pending' : 'idle'
}

const emit = defineEmits<{
  replay: [track: HistoryStatsTopTrack, playNow: boolean]
}>()

const { bi } = useI18n()

type RangeDays = 7 | 30 | 0
const selectedDays = ref<RangeDays>(30)
const loading = ref(false)
const error = ref('')
const stats = ref<HistoryStatsPayload | null>(null)
const hoveredHour = ref<number | null>(null)
const hoveredDay = ref<string | null>(null)

const RANGE_OPTIONS: ReadonlyArray<{ value: RangeDays; zh: string; en: string }> = [
  { value: 7, zh: '7 天', en: '7d' },
  { value: 30, zh: '30 天', en: '30d' },
  { value: 0, zh: '全部', en: 'All' },
]

interface SourceMeta {
  zh: string
  en: string
  color: string
}

const SOURCE_META: Record<string, SourceMeta> = {
  netease: { zh: '网易云', en: 'NetEase', color: '#e11d48' },
  qqmusic: { zh: 'QQ音乐', en: 'QQ Music', color: '#10b981' },
  bilibili: { zh: 'B站', en: 'Bilibili', color: '#ec4899' },
  kugou: { zh: '酷狗', en: 'Kugou', color: '#2563eb' },
  jellyfin: { zh: 'Jellyfin', en: 'Jellyfin', color: '#8b5cf6' },
  ytdlp: { zh: 'yt-dlp', en: 'yt-dlp', color: '#f97316' },
  url: { zh: '直链', en: 'Direct URL', color: '#06b6d4' },
  local: { zh: '本地', en: 'Local', color: '#f59e0b' },
  upload: { zh: '上传', en: 'Upload', color: '#64748b' },
}

function normalizeSourceKey(raw?: string, trackId?: string): string {
  const direct = String(raw || '').trim().toLowerCase()
  if (direct) return direct
  const tid = String(trackId || '').trim()
  const colonIdx = tid.indexOf(':')
  if (colonIdx > 0) return tid.slice(0, colonIdx).toLowerCase()
  return 'unknown'
}

function sourceLabel(raw?: string, trackId?: string): string {
  const key = normalizeSourceKey(raw, trackId)
  const meta = SOURCE_META[key]
  if (meta) return bi(meta.zh, meta.en)
  return key === 'unknown' ? bi('其他', 'Other') : key
}

function sourceColor(raw?: string, trackId?: string): string {
  const key = normalizeSourceKey(raw, trackId)
  return SOURCE_META[key]?.color || '#6366f1'
}

function formatListeningTime(seconds: number): string {
  const total = Math.max(0, Math.floor(Number(seconds) || 0))
  if (total === 0) return bi('0 分钟', '0m')
  if (total < 60) return bi('< 1 分钟', '< 1m')
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  if (hours > 0) {
    return `${hours}h ${minutes}m`
  }
  return `${minutes}m`
}

function formatRequesterName(name: string): string {
  const clean = String(name || '').trim()
  if (!clean) return bi('未知成员', 'Unknown')
  if (clean === 'web' || clean === 'web_ui') return bi('网页点歌', 'Web UI')
  if (clean === 'web_history') return bi('历史重播', 'History Replay')
  return clean
}

function requesterInitial(name: string): string {
  const formatted = formatRequesterName(name)
  return Array.from(formatted)[0]?.toUpperCase() || '?'
}

function isReplayable(track: HistoryStatsTopTrack): boolean {
  const src = normalizeSourceKey(track.source, track.track_id)
  return src !== 'upload' && Boolean(String(track.track_id || '').trim())
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const data = await apiGet<HistoryStatsPayload>(`/history/stats?days=${selectedDays.value}`)
    stats.value = {
      days: Number(data?.days ?? selectedDays.value),
      total_plays: Number(data?.total_plays ?? 0),
      unique_tracks: Number(data?.unique_tracks ?? 0),
      total_duration_seconds: Number(data?.total_duration_seconds ?? 0),
      top_tracks: Array.isArray(data?.top_tracks) ? data.top_tracks.slice(0, 10) : [],
      top_requesters: Array.isArray(data?.top_requesters) ? data.top_requesters.slice(0, 10) : [],
      source_breakdown: Array.isArray(data?.source_breakdown) ? data.source_breakdown : [],
      hourly_activity: Array.isArray(data?.hourly_activity) ? data.hourly_activity : [],
      daily_trend: Array.isArray(data?.daily_trend) ? data.daily_trend : [],
    }
  } catch (e: any) {
    error.value = String(e?.message ?? e)
  } finally {
    loading.value = false
  }
}

function selectRange(days: RangeDays) {
  if (selectedDays.value === days && stats.value) return
  selectedDays.value = days
  void load()
}

const topTracks = computed(() => stats.value?.top_tracks ?? [])
const maxTrackPlays = computed(() => Math.max(1, ...topTracks.value.map((item) => Number(item.plays) || 0)))

const topRequesters = computed(() => stats.value?.top_requesters ?? [])
const totalRequesterPlays = computed(() =>
  Math.max(1, topRequesters.value.reduce((acc, item) => acc + (Number(item.plays) || 0), 0)),
)
const maxRequesterPlays = computed(() =>
  Math.max(1, ...topRequesters.value.map((item) => Number(item.plays) || 0)),
)

const sourceSegments = computed(() => {
  const raw = stats.value?.source_breakdown ?? []
  const cleaned = raw
    .map((item) => ({
      source: normalizeSourceKey(item.source),
      plays: Math.max(0, Number(item.plays) || 0),
    }))
    .filter((item) => item.plays > 0)
    .sort((a, b) => b.plays - a.plays)

  const total = cleaned.reduce((acc, item) => acc + item.plays, 0)
  return cleaned.map((item) => ({
    ...item,
    label: sourceLabel(item.source),
    color: sourceColor(item.source),
    percent: total > 0 ? (item.plays / total) * 100 : 0,
  }))
})

const hourlySlots = computed(() => {
  const map = new Map<number, number>()
  for (const entry of stats.value?.hourly_activity ?? []) {
    const h = Number(entry?.hour)
    if (Number.isInteger(h) && h >= 0 && h < 24) {
      map.set(h, (map.get(h) || 0) + Math.max(0, Number(entry?.plays) || 0))
    }
  }
  return Array.from({ length: 24 }, (_, hour) => ({
    hour,
    label: `${String(hour).padStart(2, '0')}:00`,
    short: String(hour).padStart(2, '0'),
    plays: map.get(hour) || 0,
  }))
})

const maxHourlyPlays = computed(() => Math.max(1, ...hourlySlots.value.map((slot) => slot.plays)))

const peakHourSlot = computed(() => {
  let best = hourlySlots.value[0]
  for (const slot of hourlySlots.value) {
    if (slot.plays > best.plays) best = slot
  }
  return best && best.plays > 0 ? best : null
})

const dailyTrend = computed(() => {
  const raw = stats.value?.daily_trend ?? []
  return raw.slice(-30).map((item) => ({
    date: String(item.date || ''),
    shortDate: String(item.date || '').slice(5),
    plays: Math.max(0, Number(item.plays) || 0),
  }))
})

const maxDailyPlays = computed(() => Math.max(1, ...dailyTrend.value.map((item) => item.plays)))

function rankBadgeClass(index: number): string {
  if (index === 0) return 'rank-medal rank-medal--gold'
  if (index === 1) return 'rank-medal rank-medal--silver'
  if (index === 2) return 'rank-medal rank-medal--bronze'
  return 'rank-medal rank-medal--plain'
}

function playsText(count: number): string {
  return bi(`${count} 次`, count === 1 ? '1 play' : `${count} plays`)
}

onMounted(() => {
  void load()
})

defineExpose({ reload: load })
</script>

<template>
  <div class="max-w-6xl mx-auto space-y-5 fade-in">
    <!-- Top Range Selector Bar -->
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-2 text-xs text-gray-500">
        <Sparkles :size="14" class="text-blue-600 shrink-0" />
        <span>
          {{
            selectedDays === 0
              ? bi('展示全部历史播放统计洞察', 'Showing all-time playback insights')
              : bi(`展示最近 ${selectedDays} 天的频道听歌统计`, `Showing channel listening insights for the last ${selectedDays} days`)
          }}
        </span>
      </div>

      <div
        class="theme-filter-group inline-flex items-center rounded-xl p-1 gap-0.5"
        role="tablist"
        :aria-label="bi('统计时间范围', 'Statistics time range')"
      >
        <button
          v-for="opt in RANGE_OPTIONS"
          :key="opt.value"
          type="button"
          role="tab"
          :aria-selected="selectedDays === opt.value"
          :disabled="loading"
          :class="[
            'rounded-lg px-3 py-1.5 text-xs font-semibold transition-all',
            selectedDays === opt.value ? 'theme-filter-tab-active' : 'theme-filter-tab',
          ]"
          @click="selectRange(opt.value)"
        >
          {{ bi(opt.zh, opt.en) }}
        </button>
      </div>
    </div>

    <!-- Loading state -->
    <div v-if="loading && !stats" class="h-64 flex items-center justify-center">
      <div class="flex flex-col items-center gap-3">
        <div class="animate-spin rounded-full h-8 w-8 border-2 border-blue-600 border-t-transparent"></div>
        <div class="text-sm text-gray-500 font-medium">{{ bi('统计分析中...', 'Analyzing playback history...') }}</div>
      </div>
    </div>

    <!-- Error state -->
    <div v-else-if="error" class="bg-red-50 border border-red-200 rounded-xl p-4 text-center max-w-lg mx-auto my-8">
      <div class="flex items-center justify-center gap-2 text-red-800 font-medium mb-1">
        <AlertCircle :size="18" />
        {{ bi('加载统计失败', 'Failed to load insights') }}
      </div>
      <div class="text-red-600 text-sm">{{ error }}</div>
    </div>

    <!-- Empty state -->
    <div v-else-if="!stats || stats.total_plays === 0" class="empty-state bg-white rounded-2xl border border-gray-200">
      <div class="w-16 h-16 bg-blue-50 rounded-2xl flex items-center justify-center mb-5 text-blue-600 border border-blue-200">
        <BarChart3 :size="30" />
      </div>
      <div class="text-gray-900 text-lg font-semibold mb-1.5">{{ bi('该时间段暂无听歌数据', 'No listening data in this range') }}</div>
      <div class="text-sm text-gray-500">
        {{ bi('在频道播放歌曲后，这里将展示热门榜单、点歌排行和活跃时段', 'Play tracks in your voice channel to see top songs, requesters, and peak hours') }}
      </div>
    </div>

    <!-- Stats dashboard -->
    <template v-else>
      <!-- 3 KPI Cards -->
      <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div class="bg-white rounded-2xl border border-gray-200 p-4 sm:p-5 shadow-sm flex items-center gap-4">
          <div class="h-11 w-11 rounded-xl bg-blue-50 border border-blue-200 text-blue-600 flex items-center justify-center shrink-0">
            <Disc3 :size="20" />
          </div>
          <div class="min-w-0">
            <div class="text-xs font-medium text-gray-500">{{ bi('累计播放次数', 'Total Plays') }}</div>
            <div class="text-2xl font-bold text-gray-900 tabular-nums tracking-tight mt-0.5">
              {{ stats.total_plays.toLocaleString() }}
            </div>
          </div>
        </div>

        <div class="bg-white rounded-2xl border border-gray-200 p-4 sm:p-5 shadow-sm flex items-center gap-4">
          <div class="h-11 w-11 rounded-xl bg-purple-50 border border-gray-200 text-purple-600 flex items-center justify-center shrink-0">
            <Music :size="20" />
          </div>
          <div class="min-w-0">
            <div class="text-xs font-medium text-gray-500">{{ bi('不重复曲目', 'Unique Tracks') }}</div>
            <div class="text-2xl font-bold text-gray-900 tabular-nums tracking-tight mt-0.5">
              {{ stats.unique_tracks.toLocaleString() }}
            </div>
          </div>
        </div>

        <div class="bg-white rounded-2xl border border-gray-200 p-4 sm:p-5 shadow-sm flex items-center gap-4">
          <div class="h-11 w-11 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 flex items-center justify-center shrink-0">
            <Clock :size="20" />
          </div>
          <div class="min-w-0">
            <div class="text-xs font-medium text-gray-500">{{ bi('累计听歌时长', 'Total Listening Time') }}</div>
            <div class="text-2xl font-bold text-gray-900 tabular-nums tracking-tight mt-0.5">
              {{ formatListeningTime(stats.total_duration_seconds) }}
            </div>
          </div>
        </div>
      </div>

      <!-- Top 10 Most Played Tracks -->
      <section class="music-list-card bg-white rounded-2xl border border-gray-200 shadow-sm overflow-hidden">
        <div class="px-5 py-4 border-b border-gray-100 flex items-center justify-between gap-3">
          <div class="flex items-center gap-2.5 min-w-0">
            <Trophy :size="17" class="text-amber-500 shrink-0" />
            <h2 class="text-sm font-semibold text-gray-900 truncate">{{ bi('热门曲目 Top 10', 'Top 10 Most Played') }}</h2>
          </div>
          <span class="text-xs text-gray-500 shrink-0">
            {{ bi(`前 ${topTracks.length} 首`, `Top ${topTracks.length}`) }}
          </span>
        </div>

        <div v-if="!topTracks.length" class="px-5 py-10 text-center text-sm text-gray-500">
          {{ bi('暂无热门曲目记录', 'No top tracks recorded yet') }}
        </div>

        <div v-else class="divide-y divide-gray-100">
          <div
            v-for="(track, index) in topTracks"
            :key="`${track.track_id}-${index}`"
            class="music-list-row group px-4 sm:px-5 py-3 flex items-center gap-3"
          >
            <!-- Rank Medal -->
            <div :class="rankBadgeClass(index)">
              #{{ index + 1 }}
            </div>

            <!-- Cover -->
            <div class="w-10 h-10 rounded-lg overflow-hidden shrink-0 relative group/cover shadow-sm">
              <img
                v-if="track.cover_url"
                referrerpolicy="no-referrer"
                :src="artworkUrl(track.cover_url)"
                :alt="track.title"
                class="w-full h-full object-cover"
              />
              <div v-else class="theme-accent-gradient w-full h-full flex items-center justify-center">
                <Music :size="16" class="opacity-80" />
              </div>
              <button
                v-if="isReplayable(track)"
                type="button"
                class="absolute inset-0 bg-black/40 opacity-0 group-hover/cover:opacity-100 flex items-center justify-center transition-all cursor-pointer backdrop-blur-[1px]"
                :title="bi('立即重播', 'Replay now')"
                @click="emit('replay', track, true)"
              >
                <Play :size="15" class="text-white drop-shadow-md" fill="currentColor" />
              </button>
            </div>

            <!-- Track Info & Progress Bar -->
            <div class="min-w-0 flex-1">
              <div class="flex items-center gap-2 min-w-0">
                <span class="music-list-title font-semibold text-sm text-gray-900 truncate" :title="track.title">
                  {{ track.title }}
                </span>
                <span
                  class="hidden sm:inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium bg-gray-100 text-gray-600 shrink-0"
                >
                  <span
                    class="w-1.5 h-1.5 rounded-full shrink-0"
                    :style="{ backgroundColor: sourceColor(track.source, track.track_id) }"
                  />
                  {{ sourceLabel(track.source, track.track_id) }}
                </span>
              </div>
              <div class="text-xs text-gray-500 truncate mt-0.5">
                {{ track.artist || bi('未知歌手', 'Unknown Artist') }}
              </div>
              <div class="mt-1.5 flex items-center gap-2.5">
                <div class="flex-1 h-1.5 rounded-full bg-gray-100 overflow-hidden max-w-xs">
                  <div
                    class="h-full rounded-full transition-all duration-500"
                    :style="{
                      width: `${Math.max(6, Math.round((track.plays / maxTrackPlays) * 100))}%`,
                      backgroundColor: sourceColor(track.source, track.track_id),
                    }"
                  />
                </div>
                <span class="text-[11px] font-mono font-semibold text-gray-600 tabular-nums shrink-0">
                  {{ playsText(track.plays) }}
                </span>
              </div>
            </div>

            <!-- Replay Actions -->
            <div class="flex items-center gap-1 shrink-0">
              <QueueActionButton
                kind="queue"
                :state="trackBtnState(track.track_id, false)"
                :disabled="!isReplayable(track)"
                :title="
                  isReplayable(track)
                    ? bi('添加到队列', 'Add to queue')
                    : bi('临时上传文件不支持重播', 'Uploaded temp files cannot be replayed')
                "
                :done-title="bi('已加入队列', 'Added to queue')"
                @click="emit('replay', track, false)"
              />
              <QueueActionButton
                kind="play"
                :state="trackBtnState(track.track_id, true)"
                :disabled="!isReplayable(track)"
                :title="
                  isReplayable(track)
                    ? bi('一键重播', 'Replay now')
                    : bi('临时上传文件不支持重播', 'Uploaded temp files cannot be replayed')
                "
                :done-title="bi('已开始播放', 'Playing')"
                @click="emit('replay', track, true)"
              />
            </div>
          </div>
        </div>
      </section>

      <!-- Middle Row: Top Requesters & Audio Source Breakdown -->
      <div class="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <!-- Top Requesters Leaderboard -->
        <section class="bg-white rounded-2xl border border-gray-200 shadow-sm p-5 flex flex-col">
          <div class="flex items-center justify-between gap-2 mb-4">
            <div class="flex items-center gap-2 min-w-0">
              <Users :size="17" class="text-blue-600 shrink-0" />
              <h2 class="text-sm font-semibold text-gray-900 truncate">{{ bi('点歌排行榜', 'Top Requesters') }}</h2>
            </div>
            <span class="text-xs text-gray-500">
              {{ bi('频道点歌活跃度', 'Voice channel DJs') }}
            </span>
          </div>

          <div v-if="!topRequesters.length" class="flex-1 flex items-center justify-center py-8 text-sm text-gray-500">
            {{ bi('暂无点歌人记录', 'No requester data available') }}
          </div>

          <div v-else class="space-y-3">
            <div
              v-for="(requester, idx) in topRequesters"
              :key="`${requester.name}-${idx}`"
              class="space-y-1.5"
            >
              <div class="flex items-center justify-between gap-2 text-sm">
                <div class="flex items-center gap-2.5 min-w-0">
                  <span
                    class="w-6 h-6 rounded-full bg-blue-50 border border-blue-200 text-blue-600 text-[11px] font-bold flex items-center justify-center shrink-0"
                  >
                    {{ requesterInitial(requester.name) }}
                  </span>
                  <span class="font-medium text-gray-800 truncate" :title="formatRequesterName(requester.name)">
                    {{ formatRequesterName(requester.name) }}
                  </span>
                </div>
                <div class="flex items-center gap-2 shrink-0 text-xs font-mono tabular-nums">
                  <span class="font-semibold text-gray-900">{{ playsText(requester.plays) }}</span>
                  <span class="text-gray-400 w-9 text-right">
                    {{ Math.round((requester.plays / totalRequesterPlays) * 100) }}%
                  </span>
                </div>
              </div>
              <div class="h-2 rounded-full bg-gray-100 overflow-hidden">
                <div
                  class="requester-bar h-full rounded-full transition-all duration-500"
                  :style="{
                    width: `${Math.max(4, Math.round((requester.plays / maxRequesterPlays) * 100))}%`,
                    opacity: idx === 0 ? '1' : idx === 1 ? '0.86' : idx === 2 ? '0.74' : '0.58',
                  }"
                />
              </div>
            </div>
          </div>
        </section>

        <!-- Audio Source Breakdown -->
        <section class="bg-white rounded-2xl border border-gray-200 shadow-sm p-5 flex flex-col">
          <div class="flex items-center justify-between gap-2 mb-4">
            <div class="flex items-center gap-2 min-w-0">
              <Disc3 :size="17" class="text-blue-600 shrink-0" />
              <h2 class="text-sm font-semibold text-gray-900 truncate">{{ bi('音源分布', 'Audio Sources') }}</h2>
            </div>
            <span class="text-xs text-gray-500">
              {{ bi(`${sourceSegments.length} 个来源`, `${sourceSegments.length} sources`) }}
            </span>
          </div>

          <div v-if="!sourceSegments.length" class="flex-1 flex items-center justify-center py-8 text-sm text-gray-500">
            {{ bi('暂无音源分布数据', 'No source data available') }}
          </div>

          <div v-else class="flex-1 flex flex-col justify-between gap-5">
            <!-- Segmented Color Bar -->
            <div>
              <div
                class="h-4 w-full rounded-full overflow-hidden flex gap-0.5 bg-gray-100 p-0.5"
                role="img"
                :aria-label="bi('各音源播放占比条形图', 'Audio source breakdown bar')"
              >
                <div
                  v-for="seg in sourceSegments"
                  :key="seg.source"
                  class="h-full first:rounded-l-full last:rounded-r-full transition-all duration-500 min-w-[4px]"
                  :style="{
                    width: `${seg.percent}%`,
                    backgroundColor: seg.color,
                  }"
                  :title="`${seg.label}: ${playsText(seg.plays)} (${seg.percent.toFixed(1)}%)`"
                />
              </div>
            </div>

            <!-- Source Legend Grid -->
            <div class="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              <div
                v-for="seg in sourceSegments"
                :key="seg.source"
                class="flex items-center justify-between gap-2 rounded-xl border border-gray-100 bg-gray-50/70 px-3 py-2"
              >
                <div class="flex items-center gap-2 min-w-0">
                  <span
                    class="w-2.5 h-2.5 rounded-full shrink-0"
                    :style="{ backgroundColor: seg.color }"
                  />
                  <span class="text-xs font-medium text-gray-800 truncate">{{ seg.label }}</span>
                </div>
                <div class="flex items-center gap-1.5 text-xs font-mono tabular-nums shrink-0">
                  <span class="font-semibold text-gray-900">{{ seg.plays }}</span>
                  <span class="text-gray-400">({{ seg.percent.toFixed(0) }}%)</span>
                </div>
              </div>
            </div>
          </div>
        </section>
      </div>

      <!-- 24-Hour Listening Activity Chart -->
      <section class="bg-white rounded-2xl border border-gray-200 shadow-sm p-5">
        <div class="flex flex-wrap items-center justify-between gap-2 mb-5">
          <div class="flex items-center gap-2 min-w-0">
            <BarChart3 :size="17" class="text-blue-600 shrink-0" />
            <h2 class="text-sm font-semibold text-gray-900">{{ bi('24 小时活跃时段', '24-Hour Activity') }}</h2>
          </div>
          <div class="flex items-center gap-2 text-xs">
            <span
              v-if="peakHourSlot"
              class="inline-flex items-center gap-1.5 rounded-full bg-blue-50 border border-blue-200 text-blue-700 px-2.5 py-0.5 font-medium"
            >
              {{ bi(`高峰时段 ${peakHourSlot.label}（${peakHourSlot.plays} 次）`, `Peak ${peakHourSlot.label} (${peakHourSlot.plays})`) }}
            </span>
          </div>
        </div>

        <div class="relative pt-7">
          <div
            class="grid grid-cols-24 items-end gap-1 sm:gap-1.5 h-36"
            role="img"
            :aria-label="bi('24小时听歌活跃柱状图', '24-hour listening activity bar chart')"
          >
            <div
              v-for="slot in hourlySlots"
              :key="slot.hour"
              class="relative h-full flex flex-col items-center justify-end group"
              tabindex="0"
              :title="`${slot.label} - ${String(slot.hour).padStart(2, '0')}:59 · ${playsText(slot.plays)}`"
              @mouseenter="hoveredHour = slot.hour"
              @mouseleave="hoveredHour = null"
              @focus="hoveredHour = slot.hour"
              @blur="hoveredHour = null"
            >
              <!-- Hover Tooltip -->
              <div
                v-if="hoveredHour === slot.hour"
                class="activity-tooltip pointer-events-none absolute -top-7 left-1/2 -translate-x-1/2 z-20 whitespace-nowrap rounded-md px-2 py-0.5 text-[10px] font-mono font-semibold shadow-md"
              >
                {{ slot.label }} · {{ slot.plays }}
              </div>

              <!-- Bar -->
              <div
                class="w-full rounded-t-md transition-all duration-300"
                :class="slot.plays === 0 ? 'bg-gray-100' : 'activity-bar'"
                :data-peak="peakHourSlot && slot.hour === peakHourSlot.hour ? 'true' : undefined"
                :style="{
                  height:
                    slot.plays > 0
                      ? `${Math.max(10, Math.round((slot.plays / maxHourlyPlays) * 100))}%`
                      : '4px',
                }"
              />
            </div>
          </div>

          <!-- X-axis Hour Labels -->
          <div class="mt-2 grid grid-cols-24 gap-1 sm:gap-1.5 text-[10px] font-mono text-gray-400 text-center">
            <span v-for="slot in hourlySlots" :key="`lbl-${slot.hour}`" class="truncate">
              {{ slot.hour % 3 === 0 || slot.hour === 23 ? slot.short : '' }}
            </span>
          </div>
        </div>
      </section>

      <!-- Daily Trend (shown when multiple days are returned) -->
      <section v-if="dailyTrend.length > 1" class="bg-white rounded-2xl border border-gray-200 shadow-sm p-5">
        <div class="flex items-center justify-between gap-2 mb-4">
          <div class="flex items-center gap-2 min-w-0">
            <Clock :size="16" class="text-blue-600 shrink-0" />
            <h2 class="text-sm font-semibold text-gray-900">{{ bi('每日播放趋势', 'Daily Trend') }}</h2>
          </div>
          <span class="text-xs text-gray-500 font-mono">
            {{ dailyTrend[0]?.date }} ~ {{ dailyTrend[dailyTrend.length - 1]?.date }}
          </span>
        </div>

        <div class="relative pt-7">
          <div class="flex items-end gap-1 sm:gap-1.5 h-24">
            <div
              v-for="day in dailyTrend"
              :key="day.date"
              class="relative flex-1 min-w-[6px] h-full flex flex-col items-center justify-end"
              tabindex="0"
              :title="`${day.date} · ${playsText(day.plays)}`"
              @mouseenter="hoveredDay = day.date"
              @mouseleave="hoveredDay = null"
              @focus="hoveredDay = day.date"
              @blur="hoveredDay = null"
            >
              <div
                v-if="hoveredDay === day.date"
                class="activity-tooltip pointer-events-none absolute -top-7 left-1/2 -translate-x-1/2 z-20 whitespace-nowrap rounded-md px-2 py-0.5 text-[10px] font-mono font-semibold shadow-md"
              >
                {{ day.shortDate }} · {{ day.plays }}
              </div>
              <div
                class="w-full max-w-[28px] rounded-t-md transition-all duration-300"
                :class="day.plays === 0 ? 'bg-gray-100' : 'activity-bar'"
                :style="{
                  height:
                    day.plays > 0
                      ? `${Math.max(12, Math.round((day.plays / maxDailyPlays) * 100))}%`
                      : '4px',
                }"
              />
            </div>
          </div>
          <div class="mt-2 flex items-center justify-between text-[10px] font-mono text-gray-400">
            <span>{{ dailyTrend[0]?.shortDate }}</span>
            <span v-if="dailyTrend.length > 2">{{ dailyTrend[Math.floor(dailyTrend.length / 2)]?.shortDate }}</span>
            <span>{{ dailyTrend[dailyTrend.length - 1]?.shortDate }}</span>
          </div>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.grid-cols-24 {
  grid-template-columns: repeat(24, minmax(0, 1fr));
}

.rank-medal {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 2rem;
  height: 1.5rem;
  border-radius: 0.5rem;
  font-size: 0.72rem;
  font-weight: 700;
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  flex-shrink: 0;
}

.rank-medal--gold {
  background-color: rgb(245 158 11 / 0.18);
  color: #b45309;
  border: 1px solid rgb(245 158 11 / 0.35);
}

.rank-medal--silver {
  background-color: rgb(148 163 184 / 0.2);
  color: #475569;
  border: 1px solid rgb(148 163 184 / 0.38);
}

.rank-medal--bronze {
  background-color: rgb(234 88 12 / 0.16);
  color: #c2410c;
  border: 1px solid rgb(234 88 12 / 0.32);
}

.rank-medal--plain {
  color: var(--t-muted, #6b7280);
}

:global(body.theme-dark) .rank-medal--gold,
:global(body[data-theme][data-tone="dark"]) .rank-medal--gold {
  background-color: rgb(245 158 11 / 0.24);
  color: #fcd34d;
  border-color: rgb(245 158 11 / 0.42);
}

:global(body.theme-dark) .rank-medal--silver,
:global(body[data-theme][data-tone="dark"]) .rank-medal--silver {
  background-color: rgb(148 163 184 / 0.22);
  color: #e2e8f0;
  border-color: rgb(148 163 184 / 0.38);
}

:global(body.theme-dark) .rank-medal--bronze,
:global(body[data-theme][data-tone="dark"]) .rank-medal--bronze {
  background-color: rgb(234 88 12 / 0.24);
  color: #fdba74;
  border-color: rgb(234 88 12 / 0.42);
}

.requester-bar {
  background: linear-gradient(90deg, var(--t-accent, #2563eb), var(--t-accentStrong, #1d4ed8));
}

.activity-bar {
  background-color: color-mix(in srgb, var(--t-accent, #2563eb) 65%, transparent);
}

.activity-bar:hover,
.activity-bar[data-peak="true"] {
  background-color: var(--t-accent, #2563eb);
}

.activity-tooltip {
  background-color: #111827;
  color: #f9fafb;
}

:global(body.theme-dark) .activity-tooltip,
:global(body[data-theme][data-tone="dark"]) .activity-tooltip {
  background-color: #f3f4f6;
  color: #111827;
}
</style>

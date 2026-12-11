<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import {
  Activity,
  AlertCircle,
  CheckCircle2,
  Clock,
  Download,
  HardDrive,
  Info,
  ListMusic,
  Radio,
  RefreshCw,
  ShieldCheck,
  Trash2,
  Tv,
  Upload,
} from 'lucide-vue-next'
import { apiGet, apiPost } from '../api'
import { useI18n } from '../i18n'

export type CacheTarget = 'bilibili' | 'ytdlp' | 'uploads' | 'all'

export interface CacheBucket {
  bytes: number
  files: number
  max_mb?: number
  ttl_hours?: number
}

export interface RuntimeStatusInfo {
  uptime_seconds: number
  voice_driver: string
  voice_connected: boolean
  voice_state: string
  queue_count: number
  sse_clients: number
}

export interface AdminCachePayload {
  caches: {
    bilibili?: CacheBucket
    ytdlp?: CacheBucket
    uploads?: CacheBucket
    [key: string]: CacheBucket | undefined
  }
  total_bytes: number
  total_files: number
  runtime?: RuntimeStatusInfo
}

interface ClearCacheResponse extends AdminCachePayload {
  ok?: boolean
  cleared_files?: number
  cleared_bytes?: number
}

const { bi } = useI18n()

const loading = ref(false)
const error = ref('')
const data = ref<AdminCachePayload | null>(null)
const clearingTarget = ref<CacheTarget | null>(null)
const confirmClearAll = ref(false)
const feedback = ref<{ type: 'success' | 'info' | 'error'; text: string } | null>(null)
let feedbackTimer: ReturnType<typeof setTimeout> | null = null

function setFeedback(type: 'success' | 'info' | 'error', text: string, duration = 6000) {
  if (feedbackTimer) clearTimeout(feedbackTimer)
  feedback.value = { type, text }
  if (duration > 0) {
    feedbackTimer = setTimeout(() => {
      feedback.value = null
      feedbackTimer = null
    }, duration)
  }
}

function formatBytes(rawBytes?: number): string {
  const bytes = Math.max(0, Number(rawBytes) || 0)
  if (bytes === 0) return '0 B'
  const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB']
  let val = bytes
  let idx = 0
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024
    idx++
  }
  const decimals = idx === 0 ? 0 : val >= 100 ? 0 : val >= 10 ? 1 : 2
  return `${val.toFixed(decimals)} ${units[idx]}`
}

function formatUptime(rawSeconds?: number): string {
  const total = Math.max(0, Math.floor(Number(rawSeconds) || 0))
  if (total < 60) return bi('< 1 分钟', '< 1m')
  const days = Math.floor(total / 86400)
  const hours = Math.floor((total % 86400) / 3600)
  const mins = Math.floor((total % 3600) / 60)
  if (days > 0) return `${days}d ${hours}h ${mins}m`
  if (hours > 0) return `${hours}h ${mins}m`
  return `${mins}m`
}

function formatDriver(raw?: string): string {
  const val = String(raw || '').trim().toLowerCase()
  if (val === 'discord') return 'Discord'
  if (val === 'teamspeak' || val === 'ts3' || val === 'ts') return 'TeamSpeak'
  return raw ? String(raw) : 'TeamSpeak'
}

function formatVoiceState(raw?: string): { label: string; tone: 'active' | 'paused' | 'idle' } {
  const val = String(raw || '').trim().toUpperCase()
  if (val.includes('PLAY')) return { label: bi('播放中', 'Playing'), tone: 'active' }
  if (val.includes('PAUSE')) return { label: bi('已暂停', 'Paused'), tone: 'paused' }
  if (val.includes('BUFFER') || val.includes('LOAD')) return { label: bi('缓冲中', 'Buffering'), tone: 'active' }
  return { label: bi('空闲', 'Idle'), tone: 'idle' }
}

function formatFileCount(files: number): string {
  return bi(`${files} 个文件`, files === 1 ? '1 file' : `${files} files`)
}

function quotaPercent(bucket?: CacheBucket): number {
  const maxMb = Number(bucket?.max_mb ?? 0)
  const bytes = Math.max(0, Number(bucket?.bytes ?? 0))
  if (!Number.isFinite(maxMb) || maxMb <= 0 || bytes <= 0) return 0
  return Math.min(100, (bytes / (maxMb * 1024 * 1024)) * 100)
}

function quotaBarColor(percent: number): string {
  if (percent >= 90) return '#dc2626'
  if (percent >= 70) return '#d97706'
  return 'var(--t-accent, #2563eb)'
}

function applyPayload(payload: AdminCachePayload) {
  data.value = {
    caches: payload?.caches || {},
    total_bytes: Math.max(0, Number(payload?.total_bytes ?? 0)),
    total_files: Math.max(0, Number(payload?.total_files ?? 0)),
    runtime: payload?.runtime
      ? {
          uptime_seconds: Math.max(0, Number(payload.runtime.uptime_seconds ?? 0)),
          voice_driver: String(payload.runtime.voice_driver || 'teamspeak'),
          voice_connected: Boolean(payload.runtime.voice_connected),
          voice_state: String(payload.runtime.voice_state || 'STATE_IDLE'),
          queue_count: Math.max(0, Number(payload.runtime.queue_count ?? 0)),
          sse_clients: Math.max(0, Number(payload.runtime.sse_clients ?? 0)),
        }
      : undefined,
  }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const res = await apiGet<AdminCachePayload>('/admin/cache')
    applyPayload(res)
  } catch (e: any) {
    error.value = String(e?.message ?? e)
  } finally {
    loading.value = false
  }
}

async function clearTarget(target: CacheTarget) {
  if (clearingTarget.value !== null) return
  clearingTarget.value = target
  confirmClearAll.value = false
  error.value = ''
  try {
    const res = await apiPost<ClearCacheResponse>('/admin/cache/clear', { target })
    if (res && typeof res === 'object' && 'caches' in res) {
      applyPayload(res)
    } else {
      await load()
    }
    const clearedFiles = Math.max(0, Number(res?.cleared_files ?? 0))
    const clearedBytes = Math.max(0, Number(res?.cleared_bytes ?? 0))
    if (clearedFiles > 0) {
      setFeedback(
        'success',
        bi(
          `已清理 ${clearedFiles} 个文件，释放 ${formatBytes(clearedBytes)}（正在播放的文件已安全保留）`,
          `Cleared ${formatFileCount(clearedFiles)}, freed ${formatBytes(clearedBytes)} (actively playing files preserved)`,
        ),
      )
    } else {
      setFeedback(
        'info',
        bi(
          '没有可清理的空闲文件（正在播放的文件已安全保留）',
          'No idle files to clear (actively playing files preserved)',
        ),
      )
    }
  } catch (e: any) {
    const msg = String(e?.message ?? e)
    setFeedback('error', bi(`清理缓存失败: ${msg}`, `Failed to clear cache: ${msg}`), 8000)
  } finally {
    clearingTarget.value = null
  }
}

const runtime = computed(() => data.value?.runtime ?? null)
const voiceStateMeta = computed(() => formatVoiceState(runtime.value?.voice_state))

const storageCards = computed(() => {
  const caches = data.value?.caches || {}
  const defs: Array<{
    key: 'bilibili' | 'ytdlp' | 'uploads'
    zh: string
    en: string
    icon: typeof Tv
    bucket: CacheBucket
  }> = [
    {
      key: 'bilibili',
      zh: 'B站音频缓存',
      en: 'Bilibili Cache',
      icon: Tv,
      bucket: caches.bilibili || { bytes: 0, files: 0, max_mb: 0 },
    },
    {
      key: 'ytdlp',
      zh: 'yt-dlp 音频缓存',
      en: 'yt-dlp Cache',
      icon: Download,
      bucket: caches.ytdlp || { bytes: 0, files: 0, max_mb: 0 },
    },
    {
      key: 'uploads',
      zh: '临时上传文件',
      en: 'Temp Uploads',
      icon: Upload,
      bucket: caches.uploads || { bytes: 0, files: 0, max_mb: 0 },
    },
  ]

  return defs.map((item) => {
    const percent = quotaPercent(item.bucket)
    return {
      ...item,
      percent,
      barColor: quotaBarColor(percent),
      files: Math.max(0, Number(item.bucket.files ?? 0)),
      bytes: Math.max(0, Number(item.bucket.bytes ?? 0)),
      maxMb: Math.max(0, Number(item.bucket.max_mb ?? 0)),
      ttlHours:
        item.bucket.ttl_hours !== undefined && item.bucket.ttl_hours !== null
          ? Number(item.bucket.ttl_hours)
          : null,
    }
  })
})

onMounted(() => {
  void load()
})

onBeforeUnmount(() => {
  if (feedbackTimer) clearTimeout(feedbackTimer)
})

defineExpose({ reload: load })
</script>

<template>
  <section class="theme-settings-panel bg-white border border-gray-200 rounded-xl shadow-sm overflow-hidden">
    <!-- Header -->
    <div class="px-4 sm:px-5 py-4 border-b border-gray-100 flex flex-wrap items-center justify-between gap-3">
      <div class="flex items-center gap-3 min-w-0">
        <div class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-blue-200 bg-blue-50 text-blue-600">
          <HardDrive :size="18" />
        </div>
        <div class="min-w-0">
          <h3 class="text-sm font-semibold text-gray-900 truncate">
            {{ bi('运行状态与缓存面板', 'Runtime & Cache Dashboard') }}
          </h3>
          <p class="text-xs text-gray-500 mt-0.5">
            <template v-if="data">
              {{ bi(`总占用 ${formatBytes(data.total_bytes)} · 共 ${formatFileCount(data.total_files)}`, `Total ${formatBytes(data.total_bytes)} · ${formatFileCount(data.total_files)}`) }}
            </template>
            <template v-else>
              {{ bi('查看实时运行指标并管理本地音频缓存', 'Monitor live runtime health and manage local audio caches') }}
            </template>
          </p>
        </div>
      </div>

      <div class="flex flex-wrap items-center gap-2 ml-auto">
        <button
          type="button"
          class="btn-secondary text-xs !py-1.5 !px-3"
          :disabled="loading || clearingTarget !== null"
          @click="load"
        >
          <RefreshCw :size="14" :class="{ 'animate-spin': loading }" />
          <span>{{ bi('刷新', 'Refresh') }}</span>
        </button>

        <template v-if="confirmClearAll">
          <div class="inline-flex items-center gap-1.5 rounded-lg border border-red-200 bg-red-50 px-2.5 py-1 text-xs cache-confirm-box">
            <span class="font-medium text-red-700 cache-confirm-text">{{ bi('确认清空全部？', 'Clear all?') }}</span>
            <button
              type="button"
              class="rounded-md bg-red-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-red-700 transition-colors disabled:opacity-50"
              :disabled="clearingTarget !== null"
              @click="clearTarget('all')"
            >
              {{ clearingTarget === 'all' ? bi('清理中...', 'Clearing...') : bi('确认', 'Confirm') }}
            </button>
            <button
              type="button"
              class="rounded-md px-2 py-1 text-xs font-medium text-gray-600 hover:bg-gray-100 transition-colors"
              :disabled="clearingTarget !== null"
              @click="confirmClearAll = false"
            >
              {{ bi('取消', 'Cancel') }}
            </button>
          </div>
        </template>
        <button
          v-else
          type="button"
          class="cache-danger-btn text-xs py-1.5 px-3 rounded-lg border border-red-200 bg-white text-red-600 hover:bg-red-50 hover:text-red-700 transition-colors inline-flex items-center gap-1.5 font-medium disabled:opacity-45 disabled:cursor-not-allowed"
          :disabled="loading || clearingTarget !== null || !data || data.total_files === 0"
          @click="confirmClearAll = true"
        >
          <Trash2 :size="14" />
          <span>{{ bi('清空全部缓存', 'Clear All Caches') }}</span>
        </button>
      </div>
    </div>

    <!-- Body -->
    <div class="p-4 sm:p-5 space-y-4">
      <!-- Feedback Banner -->
      <div
        v-if="feedback"
        role="status"
        :class="[
          'rounded-xl px-3.5 py-2.5 text-xs flex items-start gap-2 border',
          feedback.type === 'success'
            ? 'status-success'
            : feedback.type === 'error'
              ? 'status-error'
              : 'status-info',
        ]"
      >
        <CheckCircle2 v-if="feedback.type === 'success'" :size="15" class="shrink-0 mt-0.5" />
        <AlertCircle v-else-if="feedback.type === 'error'" :size="15" class="shrink-0 mt-0.5" />
        <Info v-else :size="15" class="shrink-0 mt-0.5" />
        <span class="leading-5">{{ feedback.text }}</span>
      </div>

      <!-- Loading initial state -->
      <div v-if="loading && !data" class="py-10 flex flex-col items-center justify-center gap-2 text-gray-500 text-xs">
        <div class="animate-spin rounded-full h-6 w-6 border-2 border-blue-600 border-t-transparent"></div>
        <span>{{ bi('正在读取运行与缓存数据...', 'Loading runtime & cache metrics...') }}</span>
      </div>

      <!-- Error initial state -->
      <div v-else-if="error && !data" class="status-error rounded-xl text-xs">
        <AlertCircle :size="16" class="shrink-0" />
        <span>{{ bi(`加载失败：${error}`, `Failed to load: ${error}`) }}</span>
      </div>

      <template v-else-if="data">
        <!-- Live Runtime Status Strip -->
        <div
          v-if="runtime"
          class="rounded-xl border border-gray-200 bg-gray-50/70 p-3.5"
        >
          <div class="flex items-center justify-between gap-2 mb-2.5">
            <div class="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-gray-500">
              <Activity :size="13" class="text-blue-600" />
              <span>{{ bi('实时运行状态', 'Live Runtime Status') }}</span>
            </div>
            <span
              :class="[
                'inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-[11px] font-semibold border',
                runtime.voice_connected
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-700'
                  : 'bg-amber-50 border-amber-200 text-amber-800',
              ]"
            >
              <span
                class="w-1.5 h-1.5 rounded-full"
                :class="runtime.voice_connected ? 'bg-emerald-500 animate-pulse' : 'bg-amber-500'"
              />
              {{ runtime.voice_connected ? bi('语音已连接', 'Connected') : bi('语音未连接', 'Disconnected') }}
            </span>
          </div>

          <div class="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2.5">
            <!-- Voice Driver -->
            <div class="rounded-lg bg-white border border-gray-100 px-3 py-2">
              <div class="text-[11px] text-gray-500">{{ bi('语音驱动', 'Voice Driver') }}</div>
              <div class="text-xs font-semibold text-gray-900 mt-0.5 truncate">
                {{ formatDriver(runtime.voice_driver) }}
              </div>
            </div>

            <!-- Playback State -->
            <div class="rounded-lg bg-white border border-gray-100 px-3 py-2">
              <div class="text-[11px] text-gray-500">{{ bi('播放状态', 'Playback') }}</div>
              <div class="text-xs font-semibold mt-0.5 flex items-center gap-1.5">
                <span
                  class="w-1.5 h-1.5 rounded-full shrink-0"
                  :class="
                    voiceStateMeta.tone === 'active'
                      ? 'bg-emerald-500'
                      : voiceStateMeta.tone === 'paused'
                        ? 'bg-amber-500'
                        : 'bg-gray-400'
                  "
                />
                <span class="text-gray-900 truncate">{{ voiceStateMeta.label }}</span>
              </div>
            </div>

            <!-- Queue Count -->
            <div class="rounded-lg bg-white border border-gray-100 px-3 py-2">
              <div class="text-[11px] text-gray-500 flex items-center gap-1">
                <ListMusic :size="11" />
                <span>{{ bi('待播队列', 'Queue') }}</span>
              </div>
              <div class="text-xs font-semibold font-mono tabular-nums text-gray-900 mt-0.5">
                {{ bi(`${runtime.queue_count} 首`, runtime.queue_count === 1 ? '1 track' : `${runtime.queue_count} tracks`) }}
              </div>
            </div>

            <!-- Uptime -->
            <div class="rounded-lg bg-white border border-gray-100 px-3 py-2">
              <div class="text-[11px] text-gray-500 flex items-center gap-1">
                <Clock :size="11" />
                <span>{{ bi('运行时长', 'Uptime') }}</span>
              </div>
              <div class="text-xs font-semibold font-mono tabular-nums text-gray-900 mt-0.5">
                {{ formatUptime(runtime.uptime_seconds) }}
              </div>
            </div>

            <!-- Active SSE Clients -->
            <div class="rounded-lg bg-white border border-gray-100 px-3 py-2 col-span-2 sm:col-span-1">
              <div class="text-[11px] text-gray-500 flex items-center gap-1">
                <Radio :size="11" />
                <span>{{ bi('SSE 实时客户端', 'Live SSE Clients') }}</span>
              </div>
              <div class="text-xs font-semibold font-mono tabular-nums text-gray-900 mt-0.5">
                {{ runtime.sse_clients }}
              </div>
            </div>
          </div>
        </div>

        <!-- 3 Storage Cards -->
        <div class="grid grid-cols-1 md:grid-cols-3 gap-3.5">
          <div
            v-for="card in storageCards"
            :key="card.key"
            class="rounded-xl border border-gray-200 bg-gray-50/70 p-4 flex flex-col justify-between gap-3"
          >
            <div class="space-y-2.5">
              <div class="flex items-start justify-between gap-2">
                <div class="flex items-center gap-2 min-w-0">
                  <div class="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-white border border-gray-200 text-blue-600">
                    <component :is="card.icon" :size="14" />
                  </div>
                  <div class="min-w-0">
                    <div class="text-xs font-semibold text-gray-900 truncate">{{ bi(card.zh, card.en) }}</div>
                    <div class="text-[11px] text-gray-500 mt-0.5 font-mono tabular-nums">
                      {{ formatFileCount(card.files) }}
                    </div>
                  </div>
                </div>

                <span
                  v-if="card.ttlHours !== null && card.ttlHours > 0"
                  class="rounded-full bg-white border border-gray-200 px-2 py-0.5 text-[10px] font-mono font-medium text-gray-500 shrink-0"
                  :title="bi(`缓存保留时间：${card.ttlHours} 小时`, `Cache retention TTL: ${card.ttlHours} hours`)"
                >
                  TTL {{ card.ttlHours }}h
                </span>
              </div>

              <!-- Usage readout & progress bar -->
              <div class="space-y-1.5">
                <div class="flex items-baseline justify-between gap-2 text-xs font-mono tabular-nums">
                  <span class="font-bold text-gray-900">{{ formatBytes(card.bytes) }}</span>
                  <span class="text-[11px] text-gray-500">
                    <template v-if="card.maxMb > 0">
                      / {{ card.maxMb }} MiB ({{ card.percent.toFixed(card.percent > 0 && card.percent < 1 ? 1 : 0) }}%)
                    </template>
                    <template v-else>
                      {{ bi('无上限', 'No limit') }}
                    </template>
                  </span>
                </div>
                <div class="h-2 w-full rounded-full bg-gray-200 overflow-hidden">
                  <div
                    class="h-full rounded-full transition-all duration-500"
                    :style="{
                      width: card.bytes > 0 ? `${Math.max(2, card.percent)}%` : '0%',
                      backgroundColor: card.barColor,
                    }"
                  />
                </div>
              </div>
            </div>

            <div class="pt-1 flex justify-end">
              <button
                type="button"
                class="btn-secondary text-xs !py-1 !px-2.5 disabled:opacity-45 disabled:cursor-not-allowed"
                :disabled="loading || clearingTarget !== null || card.files === 0"
                @click="clearTarget(card.key)"
              >
                <Trash2 :size="13" />
                <span>
                  {{
                    clearingTarget === card.key
                      ? bi('清理中...', 'Clearing...')
                      : bi('清理', 'Clear')
                  }}
                </span>
              </button>
            </div>
          </div>
        </div>

        <!-- Preservation notice -->
        <div class="flex items-center gap-2 text-xs text-gray-500 pt-1">
          <ShieldCheck :size="14" class="text-emerald-600 shrink-0" />
          <span>
            {{ bi('清理缓存时会自动保留正在播放的音频与临时文件，不会中断当前播放。', 'Files currently in active playback are automatically preserved and will not be interrupted when clearing cache.') }}
          </span>
        </div>
      </template>
    </div>
  </section>
</template>

<style scoped>
:global(body.theme-dark) .cache-danger-btn,
:global(body[data-theme][data-tone="dark"]) .cache-danger-btn {
  border-color: rgb(239 68 68 / 0.35) !important;
  color: #fca5a5 !important;
}

:global(body.theme-dark) .cache-danger-btn:hover:not(:disabled),
:global(body[data-theme][data-tone="dark"]) .cache-danger-btn:hover:not(:disabled) {
  background-color: rgb(127 29 29 / 0.32) !important;
  color: #fecaca !important;
}

:global(body.theme-dark) .cache-confirm-box,
:global(body[data-theme][data-tone="dark"]) .cache-confirm-box {
  background-color: rgb(127 29 29 / 0.28) !important;
  border-color: rgb(239 68 68 / 0.35) !important;
}

:global(body.theme-dark) .cache-confirm-text,
:global(body[data-theme][data-tone="dark"]) .cache-confirm-text {
  color: #fecaca !important;
}
</style>

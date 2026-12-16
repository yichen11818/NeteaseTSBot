<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  ArrowUpCircle,
  Check,
  CheckCircle2,
  ClipboardCopy,
  ExternalLink,
  Package,
  RefreshCw,
  Sparkles,
  WifiOff,
} from 'lucide-vue-next'
import { apiGet } from '../api'
import { useI18n } from '../i18n'

export interface ReleaseAssetItem {
  name: string
  size: number
  download_url: string
}

export interface VersionInfoPayload {
  current_version: string
  latest_version: string
  update_available: boolean
  release_url: string
  release_name?: string
  release_notes?: string
  published_at?: string
  prerelease?: boolean
  assets?: ReleaseAssetItem[]
  deployment_mode?: string
  checked_at?: number
  reachable: boolean
}

const emit = defineEmits<{
  'version-loaded': [payload: VersionInfoPayload]
  notify: [payload: { message: string; type: 'success' | 'error' | 'info' }]
}>()

const { bi } = useI18n()

const loading = ref(false)
const info = ref<VersionInfoPayload | null>(null)
const error = ref('')
const copiedCmd = ref(false)
const showAssets = ref(false)

async function checkVersion(force = false) {
  loading.value = true
  error.value = ''
  try {
    const query = force ? '?force=true' : ''
    const data = await apiGet<VersionInfoPayload>(`/admin/version${query}`)
    info.value = data
    emit('version-loaded', data)
    if (force) {
      if (!data.reachable) {
        emit('notify', {
          message: bi('当前无法访问 GitHub Releases，请检查网络或代理设置', 'Unable to reach GitHub Releases; check network connectivity'),
          type: 'info',
        })
      } else if (data.update_available) {
        emit('notify', {
          message: bi(`发现新版本 v${data.latest_version}，可查看下方更新摘要与升级指引`, `New release v${data.latest_version} is available`),
          type: 'success',
        })
      } else {
        emit('notify', {
          message: bi(`当前 v${data.current_version} 已是最新版本`, `v${data.current_version} is already up to date`),
          type: 'success',
        })
      }
    }
  } catch (e: any) {
    error.value = String(e?.message || e)
  } finally {
    loading.value = false
  }
}

const publishedDate = computed(() => {
  const raw = info.value?.published_at
  if (!raw) return ''
  try {
    const d = new Date(raw)
    if (Number.isNaN(d.getTime())) return raw
    return d.toLocaleDateString()
  } catch {
    return raw
  }
})

interface NoteLine {
  kind: 'heading' | 'bullet' | 'text'
  text: string
}

function cleanMarkdownInline(raw: string): string {
  return raw
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)]+)\)/g, '$1')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/__([^_]+)__/g, '$1')
    .replace(/`([^`]+)`/g, '$1')
    .trim()
}

const noteLines = computed<NoteLine[]>(() => {
  const raw = (info.value?.release_notes || '').trim()
  if (!raw) return []
  const out: NoteLine[] = []
  let inCodeFence = false
  for (const rawLine of raw.split('\n')) {
    const line = rawLine.trim()
    if (!line || line.startsWith('<!--') || line === '---' || line === '***') continue
    if (line.startsWith('```')) {
      inCodeFence = !inCodeFence
      continue
    }
    if (inCodeFence) continue
    // Skip raw markdown table rows (e.g. download matrices already shown below as clickable assets)
    if (line.startsWith('|') && line.endsWith('|')) continue
    if (line.startsWith('#')) {
      const heading = cleanMarkdownInline(line.replace(/^#+\s*/, ''))
      if (heading) out.push({ kind: 'heading', text: heading })
    } else if (line.startsWith('- ') || line.startsWith('* ')) {
      const bullet = cleanMarkdownInline(line.slice(2))
      if (bullet) out.push({ kind: 'bullet', text: bullet })
    } else {
      const text = cleanMarkdownInline(line)
      if (text) out.push({ kind: 'text', text })
    }
    if (out.length >= 36) break
  }
  return out
})

const upgradeHint = computed(() => {
  const mode = info.value?.deployment_mode || 'docker'
  if (mode === 'aio') {
    return {
      label: bi('单容器 AIO 镜像升级命令', 'All-in-One Docker Upgrade'),
      command: 'docker pull yumi118/neteasetsbot-aio:latest && docker compose up -d',
      tip: bi('升级前建议先在下方导出一键备份；挂载的 data/ 与 logs/ 目录会自动保留配置。', 'Export a backup below before upgrading; mounted data/ and logs/ volumes are preserved.'),
    }
  }
  if (mode === 'portable') {
    return {
      label: bi('绿色一键包升级步骤', 'Portable Bundle Upgrade'),
      command: '',
      tip: bi(
        '先在下方点击「一键导出备份」保存完整迁移包，下载新版绿色压缩包解压后，在新版网页点击「导入并恢复」即可无损迁移（也可直接复制旧版 data/ 和 logs/ 文件夹）。',
        'Export a full backup below, extract the new portable archive, and import the backup in the new Web UI (or copy data/ and logs/ over).',
      ),
    }
  }
  if (mode === 'source') {
    return {
      label: bi('源码部署升级命令', 'Source Deployment Upgrade'),
      command: 'git pull --ff-only && npm --prefix web run build',
      tip: bi('拉取代码后重启后端与 Voice 服务即可生效。', 'Pull latest changes, rebuild web assets, and restart backend/voice.'),
    }
  }
  return {
    label: bi('Docker Compose 升级命令', 'Docker Compose Upgrade'),
    command: 'docker compose pull && docker compose up -d',
    tip: bi('拉取新镜像并重建容器，持久化数据目录保持不变。', 'Pull latest images and recreate containers; persisted data stays intact.'),
  }
})

function formatSize(bytes: number): string {
  if (!bytes) return ''
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  if (bytes >= 1024) return `${(bytes / 1024).toFixed(0)} KB`
  return `${bytes} B`
}

async function copyCommand() {
  const cmd = upgradeHint.value.command
  if (!cmd) return
  try {
    await navigator.clipboard.writeText(cmd)
    copiedCmd.value = true
    setTimeout(() => {
      copiedCmd.value = false
    }, 2000)
  } catch {
    // ignore clipboard errors
  }
}

onMounted(() => checkVersion(false))
defineExpose({ checkVersion })
</script>

<template>
  <section class="theme-settings-panel rounded-lg border border-gray-200 bg-white overflow-hidden">
    <header class="flex flex-wrap items-center justify-between gap-3 border-b border-gray-100 px-4 py-3.5 md:px-5">
      <div class="flex items-center gap-2.5 min-w-0">
        <ArrowUpCircle
          v-if="info?.update_available"
          :size="20"
          class="text-blue-600 shrink-0"
        />
        <CheckCircle2
          v-else-if="info?.reachable"
          :size="20"
          class="text-emerald-600 shrink-0"
        />
        <WifiOff
          v-else
          :size="20"
          class="text-gray-400 shrink-0"
        />
        <div class="min-w-0">
          <div class="flex flex-wrap items-center gap-2">
            <h3 class="text-sm font-semibold text-gray-900">
              {{ bi('版本检测与升级提示', 'Version Check & Updates') }}
            </h3>
            <span
              v-if="info?.current_version"
              class="inline-flex items-center rounded-full border border-gray-200 bg-gray-50 px-2 py-0.5 font-mono text-[11px] text-gray-700"
            >
              {{ bi('当前', 'Current') }} v{{ info.current_version }}
            </span>
            <span
              v-if="info?.update_available"
              class="inline-flex items-center gap-1 rounded-full border border-blue-200 bg-blue-50 px-2 py-0.5 text-[11px] font-semibold text-blue-700"
            >
              <Sparkles :size="11" />
              {{ bi(`发现新版 v${info.latest_version}`, `Update v${info.latest_version}`) }}
            </span>
            <span
              v-else-if="info?.reachable && info.latest_version"
              class="inline-flex items-center rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700"
            >
              {{ bi('已是最新', 'Up to date') }}
            </span>
          </div>
          <p class="mt-0.5 text-xs text-gray-500">
            {{ bi('对比最新 GitHub Release，查看版本更新摘要与对应部署方式的升级指引。', 'Compare against latest GitHub Release with release notes and deployment-specific upgrade steps.') }}
          </p>
        </div>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <button
          type="button"
          class="btn-secondary !px-3 !py-1.5 text-xs"
          :disabled="loading"
          @click="checkVersion(true)"
        >
          <RefreshCw :size="14" :class="{ 'animate-spin': loading }" />
          {{ loading ? bi('检查中...', 'Checking...') : bi('立即检查更新', 'Check Now') }}
        </button>
        <a
          v-if="info?.release_url"
          :href="info.release_url"
          target="_blank"
          rel="noopener noreferrer"
          class="btn-primary !px-3 !py-1.5 text-xs"
        >
          {{ bi('前往 Release 页面', 'Open Release Page') }}
          <ExternalLink :size="13" />
        </a>
      </div>
    </header>

    <div class="p-4 md:p-5 space-y-4">
      <div v-if="error" class="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700">
        {{ error }}
      </div>
      <div v-else-if="loading && !info" class="py-4 text-center text-xs text-gray-500">
        {{ bi('正在查询最新 GitHub Release...', 'Checking latest GitHub Release...') }}
      </div>
      <template v-else-if="info">
        <div
          v-if="!info.reachable"
          class="rounded-lg border border-amber-200 bg-amber-50/70 px-3.5 py-2.5 text-xs leading-5 text-amber-800"
        >
          {{ bi('当前服务器暂无法连接到 GitHub API（离线或网络受限）。可点击右上角按钮手动前往 GitHub Releases 页面查看新版。', 'Cannot reach GitHub API from this host (offline or restricted network). Open the Releases page directly to check manually.') }}
        </div>

        <div v-if="noteLines.length" class="rounded-lg border border-gray-100 bg-gray-50/80 p-3.5">
          <div class="flex flex-wrap items-center justify-between gap-2 mb-2">
            <span class="text-xs font-semibold text-gray-800">
              {{ info.release_name || (info.latest_version ? `v${info.latest_version}` : bi('更新摘要', 'Release Notes')) }}
            </span>
            <span v-if="publishedDate" class="text-[11px] text-gray-400">
              {{ bi('发布于', 'Published') }} {{ publishedDate }}
            </span>
          </div>
          <div class="max-h-56 overflow-y-auto space-y-1 text-xs leading-5 text-gray-600 pr-1">
            <template v-for="(line, idx) in noteLines" :key="idx">
              <p v-if="line.kind === 'heading'" class="font-semibold text-gray-800 pt-2 first:pt-0">
                {{ line.text }}
              </p>
              <p v-else-if="line.kind === 'bullet'" class="pl-3 relative">
                <span class="absolute left-0 text-gray-400">•</span>
                {{ line.text }}
              </p>
              <p v-else>{{ line.text }}</p>
            </template>
          </div>
        </div>

        <div class="rounded-lg border border-gray-100 bg-gray-50/60 p-3.5 space-y-2">
          <div class="flex flex-wrap items-center justify-between gap-2">
            <span class="text-xs font-semibold text-gray-800">{{ upgradeHint.label }}</span>
            <button
              v-if="upgradeHint.command"
              type="button"
              class="inline-flex items-center gap-1 rounded border border-gray-200 bg-white px-2 py-0.5 text-[11px] font-medium text-gray-600 hover:border-blue-300 hover:text-blue-700"
              @click="copyCommand"
            >
              <Check v-if="copiedCmd" :size="12" class="text-emerald-600" />
              <ClipboardCopy v-else :size="12" />
              {{ copiedCmd ? bi('已复制', 'Copied') : bi('复制命令', 'Copy') }}
            </button>
          </div>
          <pre
            v-if="upgradeHint.command"
            class="overflow-x-auto rounded bg-gray-900 px-3 py-2 font-mono text-[11px] text-gray-100"
          >{{ upgradeHint.command }}</pre>
          <p class="text-xs leading-5 text-gray-500">{{ upgradeHint.tip }}</p>
        </div>

        <div v-if="info.assets && info.assets.length" class="pt-1">
          <button
            type="button"
            class="inline-flex items-center gap-1.5 text-xs font-medium text-blue-600 hover:text-blue-700"
            @click="showAssets = !showAssets"
          >
            <Package :size="14" />
            {{ showAssets ? bi('收起发行版安装包列表', 'Hide release downloads') : bi(`查看发行版安装包（${info.assets.length} 个文件）`, `Show release downloads (${info.assets.length} files)`) }}
          </button>
          <div v-if="showAssets" class="mt-2 grid sm:grid-cols-2 gap-2">
            <a
              v-for="asset in info.assets"
              :key="asset.name"
              :href="asset.download_url"
              target="_blank"
              rel="noopener noreferrer"
              class="flex items-center justify-between gap-2 rounded-md border border-gray-200 bg-white px-3 py-2 text-xs hover:border-blue-300 hover:bg-blue-50/40"
            >
              <span class="truncate font-mono text-gray-700">{{ asset.name }}</span>
              <span class="shrink-0 text-[11px] text-gray-400">{{ formatSize(asset.size) }}</span>
            </a>
          </div>
        </div>
      </template>
    </div>
  </section>
</template>

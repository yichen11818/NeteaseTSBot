<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  AlertTriangle,
  Archive,
  CheckCircle2,
  Download,
  Loader2,
  ShieldAlert,
  ShieldCheck,
  Upload,
} from 'lucide-vue-next'
import { apiGet, apiPost, apiPostFile, apiUrl } from '../api'
import { DEMO_MODE } from '../demoMode'
import { getCsrfToken } from '../session'
import { parseApiErrorMessage } from '../utils/apiError'
import { useI18n } from '../i18n'

interface BackupBotSummary {
  id: string
  name: string
  driver: string
  is_default?: boolean
}

interface BackupInspectPayload {
  valid: boolean
  schema_version: number
  app_version: string
  created_at: string
  scope: 'single' | 'multi' | string
  include_secrets: boolean
  has_cookie_key: boolean
  has_extra_bots: boolean
  bot_count: number
  bots: BackupBotSummary[]
  file_count: number
  total_bytes: number
  warnings: string[]
}

const emit = defineEmits<{
  restored: [payload: { reloginRequired: boolean }]
  notify: [payload: { message: string; type: 'success' | 'error' | 'info' }]
}>()

const { bi } = useI18n()

const managerEnabled = ref(false)
const managerBotCount = ref(1)
const managerCsrf = ref('')

const exportScope = ref<'multi' | 'single'>('single')
const includeSecrets = ref(true)
const exporting = ref(false)

const selectedFile = ref<File | null>(null)
const inspecting = ref(false)
const inspected = ref<BackupInspectPayload | null>(null)
const restoring = ref(false)
const restoreSuccess = ref<{
  scope: string
  preRestoreBackup: string
  restoredExtraBots: string[]
  reloginRequired: boolean
  warnings: string[]
} | null>(null)
const error = ref('')

const canUseMultiScope = computed(() => managerEnabled.value)

async function detectManager() {
  try {
    if (DEMO_MODE) {
      const caps = await apiGet<{ enabled: boolean; bot_count?: number }>('/api/manager/capabilities')
      managerEnabled.value = Boolean(caps?.enabled)
      managerBotCount.value = Number(caps?.bot_count || 1)
      if (managerEnabled.value) exportScope.value = 'multi'
      return
    }
    const res = await fetch('/api/manager/capabilities', { credentials: 'include' })
    if (!res.ok || !(res.headers.get('content-type') || '').includes('application/json')) return
    const caps = await res.json()
    if (caps?.enabled) {
      managerEnabled.value = true
      managerBotCount.value = Number(caps.bot_count || 1)
      exportScope.value = 'multi'
      const authRes = await fetch('/api/manager/auth', { credentials: 'include' })
      if (authRes.ok && (authRes.headers.get('content-type') || '').includes('application/json')) {
        const auth = await authRes.json()
        managerCsrf.value = String(auth?.csrf_token || '')
      }
    }
  } catch {
    managerEnabled.value = false
  }
}

function formatBytes(bytes: number): string {
  if (!bytes) return '0 B'
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(2)} MiB`
  if (bytes >= 1024) return `${(bytes / 1024).toFixed(1)} KiB`
  return `${bytes} B`
}

async function handleExport() {
  if (exporting.value) return
  exporting.value = true
  error.value = ''
  try {
    const useMulti = canUseMultiScope.value && exportScope.value === 'multi'
    const query = `include_secrets=${includeSecrets.value ? 'true' : 'false'}`

    if (DEMO_MODE) {
      const mockMeta = await apiGet<Record<string, unknown>>(
        useMulti ? `/api/manager/backup/export?${query}` : `/admin/backup/export?${query}`,
      )
      const blob = new Blob([JSON.stringify(mockMeta, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = `tsbot-demo-backup-${useMulti ? 'multi' : 'single'}.json`
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)
      emit('notify', {
        message: bi('演示模式已导出示例备份清单（正式部署会导出包含 SQLite 与密钥的 .zip 归档）', 'Exported Demo manifest (self-hosted instances export a full .zip backup)'),
        type: 'info',
      })
      return
    }

    const endpoint = useMulti
      ? `/api/manager/backup/export?${query}`
      : apiUrl(`/admin/backup/export?${query}`)
    const res = await fetch(endpoint, { credentials: 'include' })
    if (!res.ok) {
      const text = await res.text()
      throw new Error(parseApiErrorMessage(res.status, text))
    }
    const blob = await res.blob()
    const disp = res.headers.get('content-disposition') || ''
    const match = disp.match(/filename="?([^";]+)"?/i)
    const filename = match?.[1] || `tsbot-backup-${useMulti ? 'multibot' : 'single'}.zip`

    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = filename
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)

    emit('notify', {
      message: bi(`备份已导出：${filename}`, `Backup exported: ${filename}`),
      type: 'success',
    })
  } catch (e: any) {
    error.value = String(e?.message || e)
    emit('notify', { message: error.value, type: 'error' })
  } finally {
    exporting.value = false
  }
}

async function postBackupFile<T>(endpoint: 'inspect' | 'restore', file: File, useManager: boolean): Promise<T> {
  if (DEMO_MODE) {
    const path = useManager ? `/api/manager/backup/${endpoint}` : `/admin/backup/${endpoint}`
    return await apiPost<T>(path, { filename: file.name, size: file.size })
  }
  if (!useManager) {
    return await apiPostFile<T>(`/admin/backup/${endpoint}`, file)
  }
  const headers: Record<string, string> = {
    'Content-Type': file.type || 'application/zip',
  }
  const csrf = managerCsrf.value || getCsrfToken()
  if (csrf) {
    headers['X-CSRF-Token'] = csrf
  }
  const res = await fetch(`/api/manager/backup/${endpoint}`, {
    method: 'POST',
    headers,
    body: file,
    credentials: 'include',
  })
  if (!res.ok) {
    const text = await res.text()
    throw new Error(parseApiErrorMessage(res.status, text))
  }
  return (await res.json()) as T
}

async function onFileSelected(ev: Event) {
  const input = ev.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return

  selectedFile.value = file
  inspected.value = null
  restoreSuccess.value = null
  error.value = ''
  inspecting.value = true

  try {
    const useManager = canUseMultiScope.value
    inspected.value = await postBackupFile<BackupInspectPayload>('inspect', file, useManager)
  } catch (e: any) {
    selectedFile.value = null
    error.value = String(e?.message || e)
    emit('notify', { message: error.value, type: 'error' })
  } finally {
    inspecting.value = false
  }
}

function clearSelection() {
  selectedFile.value = null
  inspected.value = null
  error.value = ''
}

async function confirmRestore() {
  if (!selectedFile.value || !inspected.value || restoring.value) return
  restoring.value = true
  error.value = ''
  try {
    const useManager = canUseMultiScope.value && Boolean(inspected.value.has_extra_bots)
    const res = await postBackupFile<any>('restore', selectedFile.value, useManager)
    const reloginRequired = Boolean(res?.relogin_required)
    restoreSuccess.value = {
      scope: String(res?.scope || inspected.value.scope || 'single'),
      preRestoreBackup: String(res?.pre_restore_backup || ''),
      restoredExtraBots: Array.isArray(res?.restored_extra_bots) ? res.restored_extra_bots : [],
      reloginRequired,
      warnings: Array.isArray(res?.warnings) ? res.warnings : [],
    }
    selectedFile.value = null
    inspected.value = null
    emit('notify', {
      message: bi(
        '备份已恢复并重新加载配置！已自动在 data/backups/ 下保留恢复前快照。',
        'Backup restored and settings reloaded! A pre-restore snapshot was saved automatically.',
      ),
      type: 'success',
    })
    emit('restored', { reloginRequired })
  } catch (e: any) {
    error.value = String(e?.message || e)
    emit('notify', { message: error.value, type: 'error' })
  } finally {
    restoring.value = false
  }
}

onMounted(detectManager)
</script>

<template>
  <section class="theme-settings-panel rounded-lg border border-gray-200 bg-white overflow-hidden">
    <header class="flex flex-wrap items-center justify-between gap-3 border-b border-gray-100 px-4 py-3.5 md:px-5">
      <div class="flex items-center gap-2.5 min-w-0">
        <Archive :size="20" class="text-blue-600 shrink-0" />
        <div class="min-w-0">
          <div class="flex flex-wrap items-center gap-2">
            <h3 class="text-sm font-semibold text-gray-900">
              {{ bi('配置与多机器人一键备份 / 跨设备迁移', 'Backup & Cross-Device Migration') }}
            </h3>
            <span
              v-if="canUseMultiScope"
              class="inline-flex items-center rounded-full border border-blue-200 bg-blue-50 px-2 py-0.5 text-[11px] font-medium text-blue-700"
            >
              {{ bi(`已检测到 ${managerBotCount} 个实例`, `${managerBotCount} instances detected`) }}
            </span>
          </div>
          <p class="mt-0.5 text-xs text-gray-500">
            {{ bi('一键导出 SQLite 数据库、配置、已存队列、TS 身份与多机器人目录为可校验 ZIP，支持从 Windows 绿色包无缝迁到 NAS / Docker（反之亦然）。', 'Export settings, SQLite databases, saved queues, TS identities, and multi-bot instances as a verified ZIP for effortless Windows <-> NAS / Docker migration.') }}
          </p>
        </div>
      </div>
    </header>

    <div class="p-4 md:p-5 space-y-5">
      <div v-if="error" class="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700">
        {{ error }}
      </div>

      <!-- Export Panel -->
      <div class="rounded-lg border border-gray-100 bg-gray-50/70 p-4 space-y-3.5">
        <div class="text-xs font-semibold text-gray-800">
          {{ bi('1. 导出备份包', '1. Export Backup Archive') }}
        </div>

        <div v-if="canUseMultiScope" class="flex flex-wrap gap-3">
          <label class="inline-flex items-center gap-2 text-xs text-gray-700 cursor-pointer">
            <input v-model="exportScope" type="radio" value="multi" class="accent-blue-600" />
            <span>{{ bi(`全部机器人（主机器人 + 多开实例，共 ${managerBotCount} 个）`, `All bots (primary + extra instances, ${managerBotCount} total)`) }}</span>
          </label>
          <label class="inline-flex items-center gap-2 text-xs text-gray-700 cursor-pointer">
            <input v-model="exportScope" type="radio" value="single" class="accent-blue-600" />
            <span>{{ bi('仅当前机器人实例', 'Current bot instance only') }}</span>
          </label>
        </div>

        <label class="flex items-start justify-between gap-4 cursor-pointer rounded-lg border border-gray-200/80 bg-white px-3.5 py-3">
          <div class="text-xs leading-5 min-w-0">
            <span class="font-medium text-gray-800">
              {{ bi('包含敏感凭证、音乐平台 Cookie、TS 身份与加密密钥（跨设备完整迁移推荐）', 'Include credentials, music cookies, TS identity & encryption key (recommended for migration)') }}
            </span>
            <p class="text-gray-500 mt-0.5">
              {{ includeSecrets
                ? bi('导出的 ZIP 包含管理员密码哈希与平台登录凭据，请妥善保管勿公开分享；导入新机器后所有账号与配置即刻生效。', 'Archive includes credentials & keys — keep it private. Restoring on a new host preserves all logins and settings immediately.')
                : bi('脱敏模式：自动剔除密码、Cookie、API Token 与加密密钥；恢复时仅合并普通配置与歌单队列，不覆盖目标机器的登录账号。', 'Sanitized mode: strips passwords, cookies, tokens & keys; restoring merges non-sensitive config & queues without changing target credentials.')
              }}
            </p>
          </div>
          <input v-model="includeSecrets" type="checkbox" class="fx-switch mt-0.5 shrink-0" />
        </label>

        <div>
          <button
            type="button"
            class="btn-primary !px-3.5 !py-2 text-xs"
            :disabled="exporting"
            @click="handleExport"
          >
            <Loader2 v-if="exporting" :size="14" class="animate-spin" />
            <Download v-else :size="14" />
            {{ exporting ? bi('正在热备份打包...', 'Creating backup...') : bi('一键导出备份 (.zip)', 'Export Backup (.zip)') }}
          </button>
        </div>
      </div>

      <!-- Import / Restore Panel -->
      <div class="rounded-lg border border-gray-100 bg-gray-50/70 p-4 space-y-3.5">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div class="text-xs font-semibold text-gray-800">
              {{ bi('2. 导入并恢复备份', '2. Import & Restore Backup') }}
            </div>
            <p class="mt-0.5 text-xs text-gray-500">
              {{ bi('上传后会先执行 SHA-256 完整性与 SQLite 校验预览，确认无误再恢复；恢复前会自动保留当前数据快照。', 'Files are verified for SHA-256 and SQLite integrity before restoring; a pre-restore snapshot is created automatically.') }}
            </p>
          </div>
          <label :class="['btn-secondary !px-3.5 !py-2 text-xs cursor-pointer', (inspecting || restoring) ? 'opacity-50 pointer-events-none' : '']">
            <Loader2 v-if="inspecting" :size="14" class="animate-spin" />
            <Upload v-else :size="14" />
            {{ inspecting ? bi('正在校验备份包...', 'Inspecting archive...') : bi('选择备份文件 (.zip)', 'Choose Backup (.zip)') }}
            <input type="file" class="sr-only" accept=".zip,application/zip" :disabled="inspecting || restoring" @change="onFileSelected" />
          </label>
        </div>

        <!-- Pre-flight Inspect Confirmation Card -->
        <div v-if="inspected && selectedFile" class="rounded-lg border border-blue-200 bg-white p-4 space-y-3">
          <div class="flex items-start justify-between gap-2">
            <div class="flex items-center gap-2">
              <ShieldCheck :size="18" class="text-emerald-600 shrink-0" />
              <div>
                <div class="text-xs font-semibold text-gray-900">
                  {{ bi('校验通过：确认备份内容', 'Archive Verified — Review Before Restoring') }}
                </div>
                <div class="text-[11px] text-gray-500 font-mono mt-0.5">{{ selectedFile.name }}</div>
              </div>
            </div>
            <span class="rounded-full border border-gray-200 bg-gray-50 px-2 py-0.5 text-[11px] font-mono text-gray-600">
              v{{ inspected.app_version || '?' }}
            </span>
          </div>

          <dl class="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
            <div class="rounded bg-gray-50 px-2.5 py-2">
              <dt class="text-[11px] text-gray-400">{{ bi('范围', 'Scope') }}</dt>
              <dd class="font-medium text-gray-800 mt-0.5">
                {{ inspected.has_extra_bots ? bi(`多机器人 (${inspected.bot_count})`, `Multi-bot (${inspected.bot_count})`) : bi('单实例', 'Single instance') }}
              </dd>
            </div>
            <div class="rounded bg-gray-50 px-2.5 py-2">
              <dt class="text-[11px] text-gray-400">{{ bi('凭证模式', 'Secrets') }}</dt>
              <dd class="font-medium text-gray-800 mt-0.5">
                {{ inspected.include_secrets ? bi('完整迁移（含密钥）', 'Full (with secrets)') : bi('脱敏配置合并', 'Sanitized merge') }}
              </dd>
            </div>
            <div class="rounded bg-gray-50 px-2.5 py-2">
              <dt class="text-[11px] text-gray-400">{{ bi('文件数 / 大小', 'Files / Size') }}</dt>
              <dd class="font-medium text-gray-800 mt-0.5">{{ inspected.file_count }} / {{ formatBytes(inspected.total_bytes) }}</dd>
            </div>
            <div class="rounded bg-gray-50 px-2.5 py-2">
              <dt class="text-[11px] text-gray-400">{{ bi('导出时间', 'Created') }}</dt>
              <dd class="font-medium text-gray-800 mt-0.5 truncate">{{ inspected.created_at || '-' }}</dd>
            </div>
          </dl>

          <div v-if="inspected.bots?.length" class="flex flex-wrap gap-1.5">
            <span
              v-for="bot in inspected.bots"
              :key="bot.id"
              class="inline-flex items-center gap-1 rounded border border-gray-200 bg-gray-50 px-2 py-0.5 text-[11px] text-gray-700"
            >
              {{ bot.name }}
              <span class="font-mono text-gray-400">({{ bot.id }} · {{ bot.driver }})</span>
            </span>
          </div>

          <div v-if="inspected.warnings?.length" class="rounded-md border border-amber-200 bg-amber-50/70 px-3 py-2 space-y-1">
            <div v-for="(w, idx) in inspected.warnings" :key="idx" class="flex items-start gap-1.5 text-xs text-amber-800">
              <AlertTriangle :size="13" class="mt-0.5 shrink-0" />
              <span>{{ w }}</span>
            </div>
          </div>

          <div v-if="inspected.has_extra_bots && !canUseMultiScope" class="rounded-md border border-amber-200 bg-amber-50 px-3 py-2 flex items-start gap-1.5 text-xs text-amber-800">
            <ShieldAlert :size="14" class="mt-0.5 shrink-0" />
            <span>{{ bi('提示：当前环境未启用内置多机器人控制面，仅会恢复主机器人数据；如需完整恢复多机器人，请部署在 AIO 单容器或绿色一键包中。', 'Bot Manager is not enabled on this host — only the primary bot will be restored.') }}</span>
          </div>

          <div class="flex flex-wrap items-center gap-2 pt-1">
            <button
              type="button"
              class="btn-primary !px-3.5 !py-1.5 text-xs"
              :disabled="restoring"
              @click="confirmRestore"
            >
              <Loader2 v-if="restoring" :size="14" class="animate-spin" />
              <CheckCircle2 v-else :size="14" />
              {{ restoring ? bi('正在恢复并重载...', 'Restoring...') : bi('确认恢复备份', 'Confirm Restore') }}
            </button>
            <button
              type="button"
              class="btn-secondary !px-3 !py-1.5 text-xs"
              :disabled="restoring"
              @click="clearSelection"
            >
              {{ bi('取消', 'Cancel') }}
            </button>
          </div>
        </div>

        <!-- Restore Result -->
        <div v-if="restoreSuccess" class="rounded-lg border border-emerald-200 bg-emerald-50/70 p-3.5 space-y-1.5 text-xs text-emerald-900">
          <div class="flex items-center gap-1.5 font-semibold">
            <CheckCircle2 :size="15" class="text-emerald-600" />
            {{ bi('备份恢复成功', 'Backup Restored Successfully') }}
          </div>
          <p v-if="restoreSuccess.restoredExtraBots.length">
            {{ bi(`已恢复多开实例：${restoreSuccess.restoredExtraBots.join('、')}`, `Restored extra bots: ${restoreSuccess.restoredExtraBots.join(', ')}`) }}
          </p>
          <p v-if="restoreSuccess.preRestoreBackup" class="font-mono text-[11px] text-emerald-700 break-all">
            {{ bi('恢复前自动快照：', 'Pre-restore snapshot: ') }}{{ restoreSuccess.preRestoreBackup }}
          </p>
          <p v-if="restoreSuccess.reloginRequired" class="text-amber-800">
            {{ bi('完整迁移已恢复源机器管理员凭据，如页面提示会话失效，请使用源机器管理员密码重新登录。', 'Full migration restored source admin credentials. Sign in with the source admin password if prompted.') }}
          </p>
        </div>
      </div>
    </div>
  </section>
</template>

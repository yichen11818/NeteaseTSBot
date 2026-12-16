<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  Bot,
  ExternalLink,
  Loader2,
  Play,
  Plus,
  RefreshCw,
  RotateCw,
  Server,
  Square,
  Trash2,
  CheckCircle2,
  AlertCircle,
  Power,
  Pencil,
  Check,
  X,
} from 'lucide-vue-next'
import { DEMO_MODE } from '../demoMode'
import { DOCS_URL } from '../projectLinks'
import { currentServerId } from '../servers'
import { apiDelete, apiGet, apiPost, apiPut } from '../api'
import { parseApiErrorMessage } from '../utils/apiError'
import { useI18n } from '../i18n'

const { bi, isEn } = useI18n()

interface ManagedBot {
  id: string
  name: string
  is_default: boolean
  driver: 'teamspeak' | 'discord'
  auto_start: boolean
  status: 'running' | 'starting' | 'stopped' | 'error'
  last_error?: string
  backend_port: number
  grpc_port: number
  created_at?: string
  teamspeak_connected: boolean
  playback_state: string
  now_playing_title: string
  console_url: string
}

interface ManagerCapabilities {
  enabled: boolean
  mode: string
  bot_count: number
  max_bots: number
}

const loading = ref(true)
const capabilities = ref<ManagerCapabilities | null>(null)
const managerUnavailable = ref(false)
const requiresDefaultLogin = ref(false)
const managerCsrf = ref('')
const bots = ref<ManagedBot[]>([])
const error = ref('')
const notice = ref('')
const busyBotId = ref('')

// Create form state
const showCreate = ref(false)
const creating = ref(false)
const formName = ref('')
const formId = ref('')
const formDriver = ref<'teamspeak' | 'discord'>('teamspeak')
const formAutoStart = ref(true)
const formStartNow = ref(true)
const formClonePassword = ref(true)
const formTsHost = ref('')
const formTsPort = ref(9987)
const formTsNickname = ref('')
const formTsChannel = ref('')
const formTsServerPassword = ref('')
const formTsChannelPassword = ref('')
const formDiscordToken = ref('')
const formDiscordGuildId = ref('')
const formDiscordVoiceChannelId = ref('')

// Inline rename state
const editingBotId = ref('')
const editingName = ref('')

// Delete confirmation modal state
const pendingDelete = ref<ManagedBot | null>(null)
const purgeOnDelete = ref(false)
const deleting = ref(false)

const multiServerDocsUrl = computed(() =>
  isEn.value ? `${DOCS_URL}en/guide/multi-server` : `${DOCS_URL}guide/multi-server`,
)
const defaultLoginUrl = computed(() => (bots.value.length > 1 ? '/s/default/login' : '/login'))

async function managerFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  if (DEMO_MODE) {
    const method = String(init.method || 'GET').toUpperCase()
    let parsedBody: unknown = {}
    if (typeof init.body === 'string' && init.body) {
      try {
        parsedBody = JSON.parse(init.body)
      } catch {
        parsedBody = {}
      }
    }
    if (method === 'POST') return await apiPost<T>(path, parsedBody)
    if (method === 'PATCH' || method === 'PUT') return await apiPut<T>(path, parsedBody)
    if (method === 'DELETE') return await apiDelete<T>(path)
    return await apiGet<T>(path)
  }
  const headers: Record<string, string> = {
    ...(init.headers as Record<string, string> | undefined),
  }
  if (init.body && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }
  if (init.method && init.method !== 'GET' && managerCsrf.value) {
    headers['X-CSRF-Token'] = managerCsrf.value
  }
  const res = await fetch(path, { ...init, headers, credentials: 'include' })
  if (!res.ok) {
    const text = await res.text()
    const err = new Error(parseApiErrorMessage(res.status, text)) as Error & { status?: number }
    err.status = res.status
    throw err
  }
  const contentType = res.headers.get('content-type') || ''
  if (!contentType.includes('application/json')) {
    const err = new Error('Bot Manager API unavailable') as Error & { status?: number }
    err.status = 404
    throw err
  }
  return (await res.json()) as T
}

async function refreshManager() {
  loading.value = true
  error.value = ''
  capabilities.value = null
  managerUnavailable.value = false
  requiresDefaultLogin.value = false

  try {
    const caps = await managerFetch<ManagerCapabilities>('/api/manager/capabilities')
    if (!caps?.enabled) {
      managerUnavailable.value = true
      return
    }
    capabilities.value = caps

    const auth = await managerFetch<{ authenticated?: boolean; csrf_token?: string; must_change_password?: boolean }>(
      '/api/manager/auth',
    )
    if (!auth?.authenticated || auth.must_change_password) {
      requiresDefaultLogin.value = true
      return
    }
    managerCsrf.value = String(auth.csrf_token || '')

    const data = await managerFetch<{ bots: ManagedBot[]; max_bots?: number }>('/api/manager/bots')
    bots.value = Array.isArray(data?.bots) ? data.bots : []
  } catch (e: any) {
    if (e?.status === 404 || e?.status === 405 || e?.status === 501 || e?.status === 502 || e?.status === 503) {
      managerUnavailable.value = true
    } else if (e?.status === 401 || e?.status === 403) {
      requiresDefaultLogin.value = true
    } else {
      error.value = String(e?.message ?? e)
    }
  } finally {
    loading.value = false
  }
}

function resetCreateForm() {
  formName.value = ''
  formId.value = ''
  formDriver.value = 'teamspeak'
  formAutoStart.value = true
  formStartNow.value = true
  formClonePassword.value = true
  formTsHost.value = ''
  formTsPort.value = 9987
  formTsNickname.value = ''
  formTsChannel.value = ''
  formTsServerPassword.value = ''
  formTsChannelPassword.value = ''
  formDiscordToken.value = ''
  formDiscordGuildId.value = ''
  formDiscordVoiceChannelId.value = ''
}

async function submitCreate() {
  if (!formName.value.trim() || creating.value) return
  creating.value = true
  error.value = ''
  notice.value = ''
  try {
    const res = await managerFetch<{ ok: boolean; bot: ManagedBot; cloned_admin_password?: boolean }>(
      '/api/manager/bots',
      {
        method: 'POST',
        body: JSON.stringify({
          id: formId.value.trim(),
          name: formName.value.trim(),
          driver: formDriver.value,
          auto_start: formAutoStart.value,
          start_now: formStartNow.value,
          clone_admin_password: formClonePassword.value,
          ts3_host: formTsHost.value.trim(),
          ts3_port: formTsPort.value || 9987,
          ts3_nickname: formTsNickname.value.trim(),
          ts3_channel_path: formTsChannel.value.trim(),
          ts3_server_password: formTsServerPassword.value,
          ts3_channel_password: formTsChannelPassword.value,
          discord_token: formDiscordToken.value.trim(),
          discord_guild_id: formDiscordGuildId.value.trim(),
          discord_voice_channel_id: formDiscordVoiceChannelId.value.trim(),
        }),
      },
    )
    const created = res.bot
    showCreate.value = false
    resetCreateForm()
    notice.value = res.cloned_admin_password
      ? bi(
          `已创建机器人「${created.name}」（${created.id}），已复用主管理员密码，刷新页面后顶部切换器将自动出现。`,
          `Created bot "${created.name}" (${created.id}) with cloned admin password. Refresh to see it in the top server switcher.`,
        )
      : bi(
          `已创建机器人「${created.name}」（${created.id}），初始密码将写入该实例 logs/initial-admin-password.txt。`,
          `Created bot "${created.name}" (${created.id}). Initial password is saved under its logs/initial-admin-password.txt.`,
        )
    await refreshManager()
  } catch (e: any) {
    error.value = String(e?.message ?? e)
  } finally {
    creating.value = false
  }
}

async function runLifecycle(bot: ManagedBot, action: 'start' | 'stop' | 'restart') {
  if (busyBotId.value) return
  busyBotId.value = bot.id
  error.value = ''
  notice.value = ''
  try {
    await managerFetch(`/api/manager/bots/${encodeURIComponent(bot.id)}/${action}`, { method: 'POST' })
    const labelMap = {
      start: bi('已启动', 'Started'),
      stop: bi('已停止', 'Stopped'),
      restart: bi('已重启', 'Restarted'),
    }
    notice.value = `${labelMap[action]}「${bot.name}」`
    await refreshManager()
  } catch (e: any) {
    error.value = String(e?.message ?? e)
  } finally {
    busyBotId.value = ''
  }
}

async function toggleAutoStart(bot: ManagedBot) {
  if (bot.is_default || busyBotId.value) return
  busyBotId.value = bot.id
  error.value = ''
  try {
    await managerFetch(`/api/manager/bots/${encodeURIComponent(bot.id)}`, {
      method: 'PATCH',
      body: JSON.stringify({ auto_start: !bot.auto_start }),
    })
    await refreshManager()
  } catch (e: any) {
    error.value = String(e?.message ?? e)
  } finally {
    busyBotId.value = ''
  }
}

function beginRename(bot: ManagedBot) {
  editingBotId.value = bot.id
  editingName.value = bot.name
}

async function commitRename(bot: ManagedBot) {
  const next = editingName.value.trim()
  if (!next || next === bot.name) {
    editingBotId.value = ''
    return
  }
  busyBotId.value = bot.id
  error.value = ''
  try {
    await managerFetch(`/api/manager/bots/${encodeURIComponent(bot.id)}`, {
      method: 'PATCH',
      body: JSON.stringify({ name: next }),
    })
    editingBotId.value = ''
    await refreshManager()
  } catch (e: any) {
    error.value = String(e?.message ?? e)
  } finally {
    busyBotId.value = ''
  }
}

function requestDelete(bot: ManagedBot) {
  pendingDelete.value = bot
  purgeOnDelete.value = false
}

async function confirmDelete() {
  const target = pendingDelete.value
  if (!target || deleting.value) return
  deleting.value = true
  error.value = ''
  notice.value = ''
  try {
    const res = await managerFetch<{ ok: boolean; servers?: unknown[] }>(
      `/api/manager/bots/${encodeURIComponent(target.id)}?purge_data=${purgeOnDelete.value ? 'true' : 'false'}`,
      { method: 'DELETE' },
    )
    pendingDelete.value = null
    if (!DEMO_MODE && currentServerId() === target.id) {
      window.location.assign(res?.servers?.length ? '/s/default/settings?group=bots' : '/settings?group=bots')
      return
    }
    notice.value = bi(`已删除机器人「${target.name}」`, `Deleted bot "${target.name}"`)
    await refreshManager()
  } catch (e: any) {
    error.value = String(e?.message ?? e)
  } finally {
    deleting.value = false
  }
}

function openBotConsole(bot: ManagedBot) {
  if (DEMO_MODE) {
    notice.value = bi(
      `演示模式：真实部署中将直接切换至 ${bot.console_url} 管理「${bot.name}」的独立队列与配置。`,
      `Demo mode: in a live deployment this opens ${bot.console_url} for "${bot.name}".`,
    )
    return
  }
  window.location.assign(bot.console_url)
}

function statusBadgeClass(status: ManagedBot['status']): string {
  switch (status) {
    case 'running':
      return 'bg-emerald-50 text-emerald-700 border-emerald-200'
    case 'starting':
      return 'bg-amber-50 text-amber-700 border-amber-200'
    case 'error':
      return 'bg-red-50 text-red-700 border-red-200'
    default:
      return 'bg-gray-100 text-gray-600 border-gray-200'
  }
}

function statusLabel(status: ManagedBot['status']): string {
  switch (status) {
    case 'running':
      return bi('运行中', 'Running')
    case 'starting':
      return bi('启动中', 'Starting')
    case 'error':
      return bi('异常', 'Error')
    default:
      return bi('已停止', 'Stopped')
  }
}

onMounted(() => {
  void refreshManager()
})
</script>

<template>
  <div class="space-y-5">
    <!-- Loading -->
    <div v-if="loading" class="flex items-center justify-center gap-2 py-12 text-sm text-gray-500">
      <Loader2 :size="18" class="animate-spin" />
      <span>{{ bi('正在检查多机器人管理控制面...', 'Checking Bot Instance Manager...') }}</span>
    </div>

    <!-- Static Compose / Unavailable state -->
    <div
      v-else-if="managerUnavailable"
      class="rounded-xl border border-blue-100 bg-blue-50/60 p-5 space-y-3 text-sm text-blue-950"
    >
      <div class="flex items-start gap-3">
        <Server :size="20" class="mt-0.5 shrink-0 text-blue-600" />
        <div class="space-y-1.5">
          <div class="font-semibold">
            {{ bi('当前运行模式未启用内置「Web 动态多机器人管理」', 'Built-in Web Bot Manager Is Not Active in This Deployment') }}
          </div>
          <p class="text-xs leading-5 opacity-85">
            {{
              bi(
                'Web 界面一键动态新增/启停/删除多台 TS3 / TS6 / Discord 机器人功能内置于「All-in-One 单容器镜像（yumi118/neteasetsbot-aio）」与「Windows / Linux 绿色一键包」中。如果你正在使用传统多容器 Docker Compose，可继续按文档通过 servers.json 管理多服务器，或迁移到 AIO 单容器即享 Web 热管理。',
                'WebUI dynamic multi-bot management (add, start, stop, and delete isolated TS3/TS6/Discord instances without editing Compose) is built into the All-in-One Docker image (yumi118/neteasetsbot-aio) and the Windows/Linux Portable bundles. Multi-container Compose installs can keep using servers.json or switch to AIO.',
              )
            }}
          </p>
        </div>
      </div>
      <div class="pl-8">
        <a
          :href="multiServerDocsUrl"
          target="_blank"
          rel="noopener noreferrer"
          class="btn-primary inline-flex items-center gap-1.5 !px-3.5 !py-1.5 text-xs"
        >
          <span>{{ bi('查看多机器人部署文档', 'Open Multi-Bot Guide') }}</span>
          <ExternalLink :size="13" />
        </a>
      </div>
    </div>

    <!-- Primary default admin auth needed -->
    <div
      v-else-if="requiresDefaultLogin"
      class="rounded-xl border border-amber-200 bg-amber-50/70 p-5 space-y-3 text-amber-950"
    >
      <div class="flex items-start gap-3">
        <AlertCircle :size="20" class="mt-0.5 shrink-0 text-amber-600" />
        <div class="space-y-1">
          <div class="text-sm font-semibold">
            {{ bi('请先登录主机器人管理员账号', 'Sign In to the Primary Bot Admin Account') }}
          </div>
          <p class="text-xs leading-5 opacity-90">
            {{
              bi(
                '为保证安全，创建、启停与删除机器人实例仅对已登录主机器人（default）的管理员开放。',
                'Creating, starting, stopping, and deleting bot instances requires an authenticated primary (default) admin session.',
              )
            }}
          </p>
        </div>
      </div>
      <div class="pl-8">
        <a :href="defaultLoginUrl" class="btn-primary inline-flex items-center gap-1.5 !px-3.5 !py-1.5 text-xs">
          {{ bi('前往主机器人登录页', 'Go to Primary Login') }}
        </a>
      </div>
    </div>

    <!-- Fatal Load Error (never render a bogus 0/20 interactive panel) -->
    <div
      v-else-if="error && !capabilities?.enabled"
      class="theme-settings-panel rounded-xl border border-red-200 bg-red-50/70 p-5 space-y-3 text-sm text-red-900"
    >
      <div class="flex items-start gap-3">
        <AlertCircle :size="20" class="mt-0.5 shrink-0 text-red-600" />
        <div class="space-y-1 min-w-0">
          <div class="font-semibold">
            {{ bi('无法连接多机器人管理控制面', 'Failed to Reach Bot Instance Manager') }}
          </div>
          <p class="text-xs leading-5 opacity-90 break-words">{{ error }}</p>
        </div>
      </div>
      <div class="pl-8">
        <button
          type="button"
          class="btn-secondary !px-3 !py-1.5 text-xs inline-flex items-center gap-1.5"
          @click="refreshManager"
        >
          <RefreshCw :size="13" />
          {{ bi('重新检查', 'Retry') }}
        </button>
      </div>
    </div>

    <!-- Main Interactive Bot Manager -->
    <template v-else-if="capabilities?.enabled">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div class="flex flex-wrap items-center gap-2 text-xs text-gray-500">
          <span class="inline-flex items-center gap-1 rounded-full bg-indigo-50 px-2.5 py-1 font-medium text-indigo-700 border border-indigo-200">
            <Bot :size="13" />
            {{
              capabilities?.mode === 'portable'
                ? bi('便携一键包控制面', 'Portable Manager')
                : bi('All-in-One 内置控制面', 'AIO Built-in Manager')
            }}
          </span>
          <span>
            {{ bi(`已托管 ${bots.length} / ${capabilities?.max_bots ?? 20} 台实例`, `${bots.length} / ${capabilities?.max_bots ?? 20} instances`) }}
          </span>
        </div>

        <div class="flex items-center gap-2">
          <button
            type="button"
            class="btn-secondary !px-3 !py-1.5 text-xs inline-flex items-center gap-1.5"
            @click="refreshManager"
          >
            <RefreshCw :size="13" />
            {{ bi('刷新状态', 'Refresh') }}
          </button>
          <button
            type="button"
            class="btn-primary !px-3.5 !py-1.5 text-xs inline-flex items-center gap-1.5"
            @click="showCreate = !showCreate"
          >
            <Plus :size="14" />
            {{ showCreate ? bi('收起表单', 'Close Form') : bi('新增机器人实例', 'Add Bot Instance') }}
          </button>
        </div>
      </div>

      <div v-if="notice" class="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-xs text-emerald-800 flex items-center gap-2">
        <CheckCircle2 :size="15" class="shrink-0 text-emerald-600" />
        <span>{{ notice }}</span>
      </div>
      <div v-if="error" class="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700 flex items-center gap-2">
        <AlertCircle :size="15" class="shrink-0 text-red-600" />
        <span>{{ error }}</span>
      </div>

      <!-- Create new bot form -->
      <form
        v-if="showCreate"
        class="rounded-xl border border-blue-200 bg-blue-50/30 p-4 space-y-4"
        @submit.prevent="submitCreate"
      >
        <div class="text-sm font-semibold text-gray-900">
          {{ bi('创建新机器人实例（独立数据库、队列、Cookie 与语音连接）', 'Create New Bot Instance (Isolated DB, Queue, Cookies & Voice)') }}
        </div>

        <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <label class="block space-y-1">
            <span class="text-xs font-medium text-gray-700">{{ bi('显示名称 *', 'Display Name *') }}</span>
            <input
              v-model="formName"
              required
              maxlength="64"
              :placeholder="bi('例如：开黑二号房', 'e.g. Squad Room #2')"
              class="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm"
            />
          </label>
          <label class="block space-y-1">
            <span class="text-xs font-medium text-gray-700">{{ bi('实例 ID（可选）', 'Instance ID (Optional)') }}</span>
            <input
              v-model="formId"
              maxlength="32"
              :placeholder="bi('留空自动生成，如 room-2', 'Auto-generated if blank')"
              class="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm font-mono"
            />
          </label>
          <label class="block space-y-1">
            <span class="text-xs font-medium text-gray-700">{{ bi('语音平台驱动', 'Voice Driver') }}</span>
            <select
              v-model="formDriver"
              class="w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm"
            >
              <option value="teamspeak">TeamSpeak 3 / 6 (Rust)</option>
              <option value="discord">Discord (DAVE E2EE)</option>
            </select>
          </label>
        </div>

        <!-- Optional initial connection settings -->
        <div v-if="formDriver === 'teamspeak'" class="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-1 border-t border-blue-100">
          <label class="block space-y-1">
            <span class="text-xs font-medium text-gray-700">{{ bi('TS 服务器地址（可选，稍后也可配）', 'TS Host (Optional)') }}</span>
            <input
              v-model="formTsHost"
              placeholder="ts.example.com"
              class="w-full rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm"
            />
          </label>
          <label class="block space-y-1">
            <span class="text-xs font-medium text-gray-700">{{ bi('UDP 端口', 'UDP Port') }}</span>
            <input
              v-model.number="formTsPort"
              type="number"
              min="1"
              max="65535"
              class="w-full rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm"
            />
          </label>
          <label class="block space-y-1">
            <span class="text-xs font-medium text-gray-700">{{ bi('机器人昵称（可选）', 'Bot Nickname (Optional)') }}</span>
            <input
              v-model="formTsNickname"
              placeholder="TSBot #2"
              class="w-full rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm"
            />
          </label>
          <label class="block space-y-1">
            <span class="text-xs font-medium text-gray-700">{{ bi('目标频道路径（可选）', 'Channel Path (Optional)') }}</span>
            <input
              v-model="formTsChannel"
              :placeholder="bi('例如：音乐大厅/二房', 'e.g. Music/Room 2')"
              class="w-full rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm"
            />
          </label>
          <label class="block space-y-1">
            <span class="text-xs font-medium text-gray-700">{{ bi('服务器密码（可选）', 'Server Password (Optional)') }}</span>
            <input
              v-model="formTsServerPassword"
              type="password"
              autocomplete="new-password"
              class="w-full rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm"
            />
          </label>
          <label class="block space-y-1">
            <span class="text-xs font-medium text-gray-700">{{ bi('频道密码（可选）', 'Channel Password (Optional)') }}</span>
            <input
              v-model="formTsChannelPassword"
              type="password"
              autocomplete="new-password"
              class="w-full rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm"
            />
          </label>
        </div>

        <div v-else class="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-1 border-t border-blue-100">
          <label class="block space-y-1 sm:col-span-3">
            <span class="text-xs font-medium text-gray-700">{{ bi('Discord Bot Token（可选，稍后也可配）', 'Discord Bot Token (Optional)') }}</span>
            <input
              v-model="formDiscordToken"
              type="password"
              autocomplete="new-password"
              class="w-full rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm"
            />
          </label>
          <label class="block space-y-1">
            <span class="text-xs font-medium text-gray-700">{{ bi('Guild ID（可选）', 'Guild ID (Optional)') }}</span>
            <input v-model="formDiscordGuildId" class="w-full rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm" />
          </label>
          <label class="block space-y-1 sm:col-span-2">
            <span class="text-xs font-medium text-gray-700">{{ bi('默认语音频道 ID（可选）', 'Voice Channel ID (Optional)') }}</span>
            <input v-model="formDiscordVoiceChannelId" class="w-full rounded-lg border border-gray-300 bg-white px-3 py-1.5 text-sm" />
          </label>
        </div>

        <div class="flex flex-wrap items-center gap-4 text-xs text-gray-700">
          <label class="inline-flex items-center gap-1.5 cursor-pointer">
            <input v-model="formStartNow" type="checkbox" class="rounded border-gray-300 text-blue-600" />
            <span>{{ bi('创建后立即启动', 'Start immediately') }}</span>
          </label>
          <label class="inline-flex items-center gap-1.5 cursor-pointer">
            <input v-model="formAutoStart" type="checkbox" class="rounded border-gray-300 text-blue-600" />
            <span>{{ bi('随服务自动启动', 'Auto-start on boot') }}</span>
          </label>
          <label class="inline-flex items-center gap-1.5 cursor-pointer">
            <input v-model="formClonePassword" type="checkbox" class="rounded border-gray-300 text-blue-600" />
            <span>{{ bi('复用主管理员密码（免找初始密码）', 'Reuse primary admin password') }}</span>
          </label>
        </div>

        <div class="flex items-center justify-end gap-2">
          <button type="button" class="btn-secondary !px-3.5 !py-1.5 text-xs" @click="showCreate = false">
            {{ bi('取消', 'Cancel') }}
          </button>
          <button
            type="submit"
            :disabled="creating || !formName.trim()"
            class="btn-primary !px-4 !py-1.5 text-xs inline-flex items-center gap-1.5"
          >
            <Loader2 v-if="creating" :size="13" class="animate-spin" />
            <Plus v-else :size="13" />
            <span>{{ bi('确认创建机器人', 'Create Bot') }}</span>
          </button>
        </div>
      </form>

      <!-- Managed Bot Cards -->
      <div class="grid grid-cols-1 gap-3">
        <div
          v-for="bot in bots"
          :key="bot.id"
          class="rounded-xl border border-gray-200 bg-white p-4 shadow-sm transition-all hover:border-blue-200"
        >
          <div class="flex flex-wrap items-start justify-between gap-3">
            <div class="min-w-0 flex-1 space-y-1.5">
              <div class="flex flex-wrap items-center gap-2">
                <template v-if="editingBotId === bot.id">
                  <input
                    v-model="editingName"
                    maxlength="64"
                    class="rounded-md border border-blue-300 px-2 py-0.5 text-sm font-semibold text-gray-900"
                    @keyup.enter="commitRename(bot)"
                    @keyup.escape="editingBotId = ''"
                  />
                  <button type="button" class="p-1 text-emerald-600 hover:bg-emerald-50 rounded" @click="commitRename(bot)">
                    <Check :size="14" />
                  </button>
                  <button type="button" class="p-1 text-gray-400 hover:bg-gray-100 rounded" @click="editingBotId = ''">
                    <X :size="14" />
                  </button>
                </template>
                <template v-else>
                  <span class="text-sm font-bold text-gray-900">{{ bot.name }}</span>
                  <button
                    type="button"
                    class="p-1 text-gray-400 hover:text-gray-700 rounded"
                    :title="bi('重命名', 'Rename')"
                    @click="beginRename(bot)"
                  >
                    <Pencil :size="12" />
                  </button>
                </template>

                <span class="rounded bg-gray-100 px-1.5 py-0.5 font-mono text-[11px] text-gray-600">{{ bot.id }}</span>
                <span
                  v-if="bot.is_default"
                  class="rounded-full bg-blue-50 px-2 py-0.5 text-[11px] font-medium text-blue-700 border border-blue-200"
                >
                  {{ bi('主实例', 'Primary') }}
                </span>
                <span
                  class="rounded-full px-2 py-0.5 text-[11px] font-medium border"
                  :class="statusBadgeClass(bot.status)"
                >
                  {{ statusLabel(bot.status) }}
                </span>
                <span
                  class="rounded-full px-2 py-0.5 text-[11px] font-medium border"
                  :class="
                    bot.driver === 'discord'
                      ? 'bg-indigo-50 text-indigo-700 border-indigo-200'
                      : 'bg-sky-50 text-sky-700 border-sky-200'
                  "
                >
                  {{ bot.driver === 'discord' ? 'Discord DAVE' : 'TeamSpeak 3/6' }}
                </span>
              </div>

              <div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-gray-500">
                <span>
                  {{
                    bot.teamspeak_connected
                      ? bi('语音状态：已连入频道', 'Voice: Connected')
                      : bi('语音状态：未连接', 'Voice: Disconnected')
                  }}
                </span>
                <span v-if="bot.now_playing_title" class="truncate max-w-xs text-gray-700">
                  {{ bi('正在播放：', 'Now Playing: ') }}{{ bot.now_playing_title }}
                </span>
                <span class="font-mono text-[11px] text-gray-400">
                  API :{{ bot.backend_port }} · gRPC :{{ bot.grpc_port }}
                </span>
              </div>

              <p v-if="bot.last_error" class="text-xs text-red-600 bg-red-50 rounded px-2 py-1 border border-red-100">
                {{ bot.last_error }}
              </p>
            </div>

            <!-- Action Controls -->
            <div class="flex flex-wrap items-center gap-1.5 shrink-0">
              <button
                type="button"
                class="btn-primary !px-3 !py-1.5 text-xs inline-flex items-center gap-1"
                @click="openBotConsole(bot)"
              >
                <span>{{ bi('进入控制台', 'Open Console') }}</span>
                <ExternalLink :size="12" />
              </button>

              <template v-if="!bot.is_default">
                <button
                  v-if="bot.status === 'stopped' || bot.status === 'error'"
                  type="button"
                  :disabled="busyBotId === bot.id"
                  class="btn-secondary !px-2.5 !py-1.5 text-xs inline-flex items-center gap-1 text-emerald-700"
                  @click="runLifecycle(bot, 'start')"
                >
                  <Play :size="12" fill="currentColor" />
                  <span>{{ bi('启动', 'Start') }}</span>
                </button>
                <button
                  v-else
                  type="button"
                  :disabled="busyBotId === bot.id"
                  class="btn-secondary !px-2.5 !py-1.5 text-xs inline-flex items-center gap-1 text-amber-700"
                  @click="runLifecycle(bot, 'stop')"
                >
                  <Square :size="12" fill="currentColor" />
                  <span>{{ bi('停止', 'Stop') }}</span>
                </button>

                <button
                  type="button"
                  :disabled="busyBotId === bot.id"
                  class="btn-secondary !px-2.5 !py-1.5 text-xs inline-flex items-center gap-1"
                  :title="bi('重启实例', 'Restart')"
                  @click="runLifecycle(bot, 'restart')"
                >
                  <RotateCw :size="12" :class="busyBotId === bot.id ? 'animate-spin' : ''" />
                </button>

                <button
                  type="button"
                  :disabled="busyBotId === bot.id"
                  class="btn-secondary !px-2.5 !py-1.5 text-xs inline-flex items-center gap-1"
                  :class="bot.auto_start ? 'text-blue-700 border-blue-200 bg-blue-50/50' : 'text-gray-500'"
                  :title="bi('开机自动启动', 'Toggle auto-start')"
                  @click="toggleAutoStart(bot)"
                >
                  <Power :size="12" />
                  <span class="hidden sm:inline">{{ bot.auto_start ? bi('自启开', 'Auto') : bi('自启关', 'Manual') }}</span>
                </button>

                <button
                  type="button"
                  :disabled="busyBotId === bot.id"
                  class="btn-secondary !px-2.5 !py-1.5 text-xs text-red-600 hover:bg-red-50 border-red-200"
                  :title="bi('删除实例', 'Delete')"
                  @click="requestDelete(bot)"
                >
                  <Trash2 :size="12" />
                </button>
              </template>
            </div>
          </div>
        </div>
      </div>

      <!-- Delete Confirmation Dialog -->
      <div
        v-if="pendingDelete"
        class="fixed inset-0 z-[90] flex items-center justify-center bg-black/40 p-4 backdrop-blur-xs"
        @click.self="pendingDelete = null"
      >
        <div class="w-full max-w-md rounded-2xl border border-gray-200 bg-white p-5 shadow-2xl space-y-4">
          <div class="text-base font-bold text-gray-900">
            {{ bi(`确认删除机器人「${pendingDelete.name}」？`, `Delete bot "${pendingDelete.name}"?`) }}
          </div>
          <p class="text-xs text-gray-600 leading-5">
            {{
              bi(
                '实例进程将被立即停止并从机器人列表中移除。默认保留 data/bots/' + pendingDelete.id + ' 目录，勾选下方可一并清理。',
                'The instance will be stopped and removed from the catalog. Its data/bots/' + pendingDelete.id + ' folder is kept by default unless checked below.',
              )
            }}
          </p>
          <label class="flex items-center gap-2 text-xs text-red-700 cursor-pointer">
            <input v-model="purgeOnDelete" type="checkbox" class="rounded border-red-300 text-red-600" />
            <span>{{ bi('同时彻底删除该实例的数据库、日志与身份文件', 'Also permanently delete its database, logs, and identity files') }}</span>
          </label>
          <div class="flex items-center justify-end gap-2">
            <button type="button" class="btn-secondary !px-3.5 !py-1.5 text-xs" @click="pendingDelete = null">
              {{ bi('取消', 'Cancel') }}
            </button>
            <button
              type="button"
              :disabled="deleting"
              class="rounded-lg bg-red-600 px-4 py-1.5 text-xs font-medium text-white hover:bg-red-700 disabled:opacity-50 inline-flex items-center gap-1.5"
              @click="confirmDelete"
            >
              <Loader2 v-if="deleting" :size="13" class="animate-spin" />
              <span>{{ bi('确认删除', 'Confirm Delete') }}</span>
            </button>
          </div>
        </div>
      </div>
    </template>
  </div>
</template>

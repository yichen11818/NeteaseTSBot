<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import {
  AlertTriangle,
  Check,
  ClipboardCopy,
  Hash,
  Info,
  RefreshCw,
  RotateCcw,
  Save,
  Search,
  Terminal,
  X,
} from 'lucide-vue-next'
import { apiGet, apiPut } from '../api'
import { appConfig } from '../appConfig'
import { buildCommandCheatSheet } from '../utils/commandCheatSheet'
import { useI18n } from '../i18n'
import FloatingToast from './FloatingToast.vue'

export interface ChatCommandItem {
  id: string
  category: string
  label_zh: string
  label_en: string
  description_zh: string
  description_en: string
  usage: string
  default_aliases: string[]
  aliases: string[]
  enabled: boolean
  customized: boolean
}

export interface ChatCommandsPayload {
  ok?: boolean
  restart_required?: string[]
  prefix: string
  require_prefix: boolean
  discord_prefix: string
  commands: ChatCommandItem[]
}

const emit = defineEmits<{
  saved: [payload: ChatCommandsPayload]
}>()

const { isEn, bi } = useI18n()

const loading = ref(true)
const saving = ref(false)
const resettingAll = ref(false)
const confirmResetAll = ref(false)
const errorMessage = ref('')
const restartNotice = ref('')

const prefix = ref('')
const requirePrefix = ref(false)
const discordPrefix = ref('!')
const commands = ref<ChatCommandItem[]>([])
const draftEnabled = ref<Record<string, boolean>>({})
const draftAliasesText = ref<Record<string, string>>({})

const searchQuery = ref('')
const selectedCategory = ref('all')

const toastMessage = ref('')
const toastType = ref<'success' | 'error' | 'info'>('info')
let toastTimer: ReturnType<typeof setTimeout> | null = null
const copiedCheatSheet = ref(false)

async function copyAnnouncementCheatSheet() {
  const effectiveCommands = commands.value.map((cmd) => ({
    ...cmd,
    enabled: draftEnabled.value[cmd.id] !== false,
    aliases: parseAliases(draftAliasesText.value[cmd.id] || ''),
  }))
  const text = buildCommandCheatSheet({
    appName: appConfig.name,
    prefix: prefix.value,
    requirePrefix: requirePrefix.value,
    discordPrefix: discordPrefix.value,
    commands: effectiveCommands,
    isEn: isEn.value,
  })
  let ok = false
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      ok = true
    }
  } catch {
    ok = false
  }
  if (!ok) {
    try {
      const el = document.createElement('textarea')
      el.value = text
      el.style.position = 'fixed'
      el.style.opacity = '0'
      document.body.appendChild(el)
      el.select()
      ok = document.execCommand('copy')
      document.body.removeChild(el)
    } catch {
      ok = false
    }
  }
  if (ok) {
    copiedCheatSheet.value = true
    setTimeout(() => {
      copiedCheatSheet.value = false
    }, 2500)
    showToast(
      bi('已复制群公告点歌速查表，可直接粘贴到 TS 频道简介或群公告！', 'Copied command cheat sheet — paste directly into your channel description or announcement!'),
      'success',
    )
  } else {
    showToast(bi('复制失败，请检查浏览器剪贴板权限', 'Copy failed — check browser clipboard permissions'), 'error')
  }
}

interface SavedSnapshot {
  prefix: string
  requirePrefix: boolean
  discordPrefix: string
  commands: Record<string, { enabled: boolean; aliases: string[] }>
}
const savedSnapshot = ref<SavedSnapshot | null>(null)

function showToast(message: string, type: 'success' | 'error' | 'info', duration = 4500) {
  if (toastTimer) clearTimeout(toastTimer)
  toastMessage.value = message
  toastType.value = type
  if (duration > 0) {
    toastTimer = setTimeout(() => {
      toastMessage.value = ''
      toastTimer = null
    }, duration)
  }
}

function closeToast() {
  if (toastTimer) clearTimeout(toastTimer)
  toastTimer = null
  toastMessage.value = ''
}

function normalizeCategory(raw: string): string {
  const val = String(raw || '').trim().toLowerCase()
  if (val === 'source') return 'sources'
  return val || 'system'
}

function parseAliases(raw: string): string[] {
  const seen = new Set<string>()
  const out: string[] = []
  for (const part of String(raw || '').split(/[,，]+/)) {
    const token = part.trim()
    if (!token) continue
    const key = token.toLowerCase()
    if (seen.has(key)) continue
    seen.add(key)
    out.push(token)
  }
  return out
}

function sameAliases(a: string[], b: string[]): boolean {
  if (a.length !== b.length) return false
  for (let i = 0; i < a.length; i++) {
    if (a[i].trim().toLowerCase() !== b[i].trim().toLowerCase()) return false
  }
  return true
}

function hydrate(data: ChatCommandsPayload) {
  const list = Array.isArray(data?.commands) ? data.commands : []
  prefix.value = String(data?.prefix ?? '')
  requirePrefix.value = Boolean(data?.require_prefix ?? false)
  discordPrefix.value = String(data?.discord_prefix ?? '!')
  commands.value = list

  const nextEnabled: Record<string, boolean> = {}
  const nextAliasesText: Record<string, string> = {}
  const snapCommands: Record<string, { enabled: boolean; aliases: string[] }> = {}

  for (const cmd of list) {
    const enabled = cmd.enabled !== false
    const aliases = Array.isArray(cmd.aliases) ? cmd.aliases.map((item) => String(item).trim()).filter(Boolean) : []
    nextEnabled[cmd.id] = enabled
    nextAliasesText[cmd.id] = aliases.join(', ')
    snapCommands[cmd.id] = { enabled, aliases }
  }

  draftEnabled.value = nextEnabled
  draftAliasesText.value = nextAliasesText
  savedSnapshot.value = {
    prefix: prefix.value.trim(),
    requirePrefix: requirePrefix.value,
    discordPrefix: discordPrefix.value.trim(),
    commands: snapCommands,
  }
}

async function load() {
  loading.value = true
  errorMessage.value = ''
  try {
    const data = await apiGet<ChatCommandsPayload>('/admin/commands')
    hydrate(data)
  } catch (e: any) {
    errorMessage.value = String(e?.message || e)
  } finally {
    loading.value = false
  }
}

function commandLabel(cmd: ChatCommandItem): string {
  return isEn.value ? (cmd.label_en || cmd.label_zh || cmd.id) : (cmd.label_zh || cmd.label_en || cmd.id)
}

function commandDescription(cmd: ChatCommandItem): string {
  return isEn.value ? (cmd.description_en || cmd.description_zh || '') : (cmd.description_zh || cmd.description_en || '')
}

function categoryLabel(catId: string): string {
  switch (catId) {
    case 'all':
      return bi('全部', 'All')
    case 'playback':
      return bi('播放控制', 'Playback')
    case 'queue':
      return bi('队列管理', 'Queue')
    case 'sources':
      return bi('音源点播', 'Sources')
    case 'system':
      return bi('系统管理', 'System')
    default:
      return catId.charAt(0).toUpperCase() + catId.slice(1)
  }
}

const categoryTabs = computed(() => {
  const baseOrder = ['playback', 'queue', 'sources', 'system']
  const counts: Record<string, number> = {}
  for (const cmd of commands.value) {
    const cat = normalizeCategory(cmd.category)
    counts[cat] = (counts[cat] || 0) + 1
  }
  const extras = Object.keys(counts).filter((cat) => !baseOrder.includes(cat)).sort()
  const ids = ['all', ...baseOrder, ...extras]
  return ids.map((id) => ({
    id,
    label: categoryLabel(id),
    count: id === 'all' ? commands.value.length : (counts[id] || 0),
  }))
})

function isCommandCustomized(cmd: ChatCommandItem): boolean {
  const enabled = draftEnabled.value[cmd.id] !== false
  const current = parseAliases(draftAliasesText.value[cmd.id] ?? '')
  const defaults = Array.isArray(cmd.default_aliases) ? cmd.default_aliases : []
  return !enabled || !sameAliases(current, defaults)
}

function hasEmptyAliasWarning(cmd: ChatCommandItem): boolean {
  return draftEnabled.value[cmd.id] !== false && parseAliases(draftAliasesText.value[cmd.id] ?? '').length === 0
}

const filteredCommands = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  return commands.value.filter((cmd) => {
    if (selectedCategory.value !== 'all' && normalizeCategory(cmd.category) !== selectedCategory.value) {
      return false
    }
    if (!q) return true
    const draftAliases = draftAliasesText.value[cmd.id] ?? ''
    const haystack = [
      cmd.id,
      cmd.label_zh,
      cmd.label_en,
      cmd.description_zh,
      cmd.description_en,
      cmd.usage,
      draftAliases,
      ...(cmd.default_aliases || []),
    ]
      .join(' ')
      .toLowerCase()
    return haystack.includes(q)
  })
})

const enabledCount = computed(() => commands.value.filter((cmd) => draftEnabled.value[cmd.id] !== false).length)
const customizedCount = computed(() => commands.value.filter((cmd) => isCommandCustomized(cmd)).length)

const hasUnsavedChanges = computed(() => {
  const snap = savedSnapshot.value
  if (!snap) return false
  if (prefix.value.trim() !== snap.prefix) return true
  if (requirePrefix.value !== snap.requirePrefix) return true
  if (discordPrefix.value.trim() !== snap.discordPrefix) return true
  for (const cmd of commands.value) {
    const prev = snap.commands[cmd.id]
    if (!prev) return true
    if ((draftEnabled.value[cmd.id] !== false) !== prev.enabled) return true
    if (!sameAliases(parseAliases(draftAliasesText.value[cmd.id] ?? ''), prev.aliases)) return true
  }
  return false
})

function resetCommand(cmd: ChatCommandItem) {
  draftEnabled.value[cmd.id] = true
  draftAliasesText.value[cmd.id] = (cmd.default_aliases || []).join(', ')
}

function applyPrefixPreset(value: string) {
  prefix.value = value
}

async function saveAll() {
  if (saving.value || resettingAll.value) return
  saving.value = true
  errorMessage.value = ''
  confirmResetAll.value = false
  try {
    const commandOverrides: Record<string, { enabled: boolean; aliases: string[] }> = {}
    for (const cmd of commands.value) {
      commandOverrides[cmd.id] = {
        enabled: draftEnabled.value[cmd.id] !== false,
        aliases: parseAliases(draftAliasesText.value[cmd.id] ?? ''),
      }
    }
    const res = await apiPut<ChatCommandsPayload>('/admin/commands', {
      prefix: prefix.value.trim(),
      require_prefix: requirePrefix.value,
      discord_prefix: discordPrefix.value.trim(),
      commands: commandOverrides,
    })
    if (Array.isArray(res?.commands)) {
      hydrate(res)
    } else {
      await load()
    }
    emit('saved', res)
    if (Array.isArray(res?.restart_required) && res.restart_required.includes('voice')) {
      const msg = bi(
        '已保存聊天指令配置。Discord 指令前缀已变更，请重启 Discord 语音服务以使新前缀生效。',
        'Chat commands saved. Discord prefix changed — restart the Discord voice service to apply it.',
      )
      restartNotice.value = msg
      showToast(msg, 'info', 7000)
    } else {
      restartNotice.value = ''
      showToast(bi('聊天指令配置已保存并生效', 'Chat commands saved and applied'), 'success')
    }
  } catch (e: any) {
    const msg = String(e?.message || e)
    errorMessage.value = msg
    showToast(msg, 'error', 7000)
  } finally {
    saving.value = false
  }
}

async function resetAllToDefaults() {
  if (saving.value || resettingAll.value) return
  resettingAll.value = true
  errorMessage.value = ''
  try {
    const res = await apiPut<ChatCommandsPayload>('/admin/commands', { reset: true })
    if (Array.isArray(res?.commands)) {
      hydrate(res)
    } else {
      await load()
    }
    confirmResetAll.value = false
    emit('saved', res)
    if (Array.isArray(res?.restart_required) && res.restart_required.includes('voice')) {
      const msg = bi(
        '已恢复全部默认指令。Discord 指令前缀已变更，请重启 Discord 语音服务以生效。',
        'All commands reset to defaults. Restart the Discord voice service to apply the prefix change.',
      )
      restartNotice.value = msg
      showToast(msg, 'info', 7000)
    } else {
      restartNotice.value = ''
      showToast(bi('已恢复全部指令为默认配置', 'All chat commands reset to defaults'), 'success')
    }
  } catch (e: any) {
    const msg = String(e?.message || e)
    errorMessage.value = msg
    showToast(msg, 'error', 7000)
  } finally {
    resettingAll.value = false
  }
}

onMounted(() => {
  void load()
})

onBeforeUnmount(() => {
  if (toastTimer) clearTimeout(toastTimer)
})
</script>

<template>
  <div class="space-y-5">
    <!-- Why command prefixes exist -->
    <div class="status-info !items-start rounded-lg text-xs leading-relaxed">
      <Info :size="16" class="mt-0.5 shrink-0 text-blue-600" />
      <div class="min-w-0 space-y-1">
        <div class="font-semibold">
          {{ bi('为什么要区分指令前缀？', 'Why do chat command prefixes exist?') }}
        </div>
        <p class="opacity-90">
          {{
            bi(
              'TeamSpeak 频道文字较少，默认支持省略前缀（直接发「点歌 晴天」）或加可选前缀（如 !play）；Discord 文字频道消息频繁，默认需要 ! 前缀以免误触日常聊天，同时也支持原生 /slash 斜杠指令。',
              'TeamSpeak channels have lighter text chat and default to optional ! or bare command words. Discord text channels default to ! to avoid triggering on normal conversation, alongside native /slash commands.',
            )
          }}
        </p>
      </div>
    </div>

    <!-- Loading state -->
    <div
      v-if="loading"
      class="theme-settings-panel rounded-lg border border-gray-200 bg-white px-5 py-12 text-center text-sm text-gray-500"
    >
      {{ bi('正在加载聊天指令配置...', 'Loading chat command settings...') }}
    </div>

    <template v-else>
      <div v-if="errorMessage" class="status-error rounded-lg text-xs">
        <AlertTriangle :size="16" class="shrink-0" />
        <span class="min-w-0 flex-1">{{ errorMessage }}</span>
        <button type="button" class="btn-secondary !px-2.5 !py-1 text-xs" @click="load">
          <RefreshCw :size="13" />
          {{ bi('重试', 'Retry') }}
        </button>
      </div>

      <div
        v-if="restartNotice"
        class="theme-settings-restart flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-800"
      >
        <AlertTriangle :size="16" class="mt-0.5 shrink-0" />
        <span class="min-w-0 flex-1 leading-5">{{ restartNotice }}</span>
        <button
          type="button"
          class="shrink-0 rounded p-0.5 opacity-75 hover:opacity-100"
          :aria-label="bi('关闭提示', 'Dismiss notice')"
          @click="restartNotice = ''"
        >
          <X :size="14" />
        </button>
      </div>

      <!-- Prefix & global rules card -->
      <section class="theme-settings-panel divide-y divide-gray-100 rounded-lg border border-gray-200 bg-white">
        <header class="flex items-center justify-between gap-2 px-4 py-3 md:px-5">
          <div class="flex items-center gap-2 text-sm font-semibold text-gray-800">
            <Hash :size="16" class="text-blue-600" />
            <span>{{ bi('前缀与触发规则', 'Prefix & Trigger Rules') }}</span>
          </div>
          <span class="text-xs text-gray-500">
            {{ bi('支持多前缀逗号分隔', 'Comma-separated prefixes supported') }}
          </span>
        </header>

        <!-- Global / TS prefix -->
        <div class="grid gap-2.5 p-4 md:grid-cols-[240px_minmax(0,1fr)] md:items-center md:gap-6 md:p-5">
          <div>
            <label for="cmd-global-prefix" class="text-sm font-medium text-gray-800">
              {{ bi('全局 / TS 聊天前缀', 'Global / TS Chat Prefix') }}
            </label>
            <p class="mt-1 text-xs leading-5 text-gray-500">
              {{
                bi(
                  '支持多个前缀（如 !,.,/），留空则允许可选 ! 或直接输入指令词。',
                  'Use comma-separated prefixes (e.g. !,.,/), or leave blank for optional ! and bare words.',
                )
              }}
            </p>
          </div>
          <div class="space-y-2">
            <input
              id="cmd-global-prefix"
              v-model="prefix"
              type="text"
              class="input-field w-full font-mono text-sm"
              :placeholder="bi('留空默认可选 ! / 无前缀，或填 !,.,/', 'Blank = optional ! / bare words, or e.g. !,.,/')"
            />
            <div class="flex flex-wrap items-center gap-1.5 text-[11px] text-gray-500">
              <span>{{ bi('快捷填入：', 'Quick presets:') }}</span>
              <button
                type="button"
                class="console-studio-pill rounded-full px-2 py-0.5 text-[11px] font-medium"
                :data-active="prefix.trim() === '' ? 'true' : undefined"
                @click="applyPrefixPreset('')"
              >
                {{ bi('留空（兼容裸词）', 'Blank (bare)') }}
              </button>
              <button
                type="button"
                class="console-studio-pill rounded-full px-2 py-0.5 font-mono text-[11px] font-medium"
                :data-active="prefix.trim() === '!' ? 'true' : undefined"
                @click="applyPrefixPreset('!')"
              >
                !
              </button>
              <button
                type="button"
                class="console-studio-pill rounded-full px-2 py-0.5 font-mono text-[11px] font-medium"
                :data-active="prefix.trim() === '!,.,/' ? 'true' : undefined"
                @click="applyPrefixPreset('!,.,/')"
              >
                !,.,/
              </button>
            </div>
          </div>
        </div>

        <!-- Require prefix toggle -->
        <div class="grid gap-2.5 p-4 md:grid-cols-[240px_minmax(0,1fr)] md:items-center md:gap-6 md:p-5">
          <div>
            <label for="cmd-require-prefix" class="text-sm font-medium text-gray-800">
              {{ bi('强制聊天消息必须带前缀', 'Require prefix in chat') }}
            </label>
            <p class="mt-1 text-xs leading-5 text-gray-500">
              {{
                bi(
                  '开启后，只有以前缀开头的消息才会触发指令，避免普通聊天误触发点歌或切歌。',
                  'When enabled, messages must start with a configured prefix to trigger commands.',
                )
              }}
            </p>
          </div>
          <label class="inline-flex cursor-pointer items-center gap-3">
            <input
              id="cmd-require-prefix"
              v-model="requirePrefix"
              type="checkbox"
              class="fx-switch"
            />
            <span class="text-sm text-gray-700">
              {{ requirePrefix ? bi('已开启（必须携带前缀）', 'Enabled (prefix required)') : bi('已关闭（允许无前缀裸词）', 'Disabled (bare words allowed)') }}
            </span>
          </label>
        </div>

        <!-- Discord text prefix -->
        <div class="grid gap-2.5 p-4 md:grid-cols-[240px_minmax(0,1fr)] md:items-center md:gap-6 md:p-5">
          <div>
            <div class="flex flex-wrap items-center gap-1.5">
              <label for="cmd-discord-prefix" class="text-sm font-medium text-gray-800">
                {{ bi('Discord 文本指令前缀', 'Discord Text Prefix') }}
              </label>
              <span class="theme-settings-restart rounded border border-amber-200 bg-amber-50 px-1.5 py-0.5 text-[10px] font-medium text-amber-700">
                {{ bi('改后需重启 Discord 语音', 'Restarts Discord voice') }}
              </span>
            </div>
            <p class="mt-1 text-xs leading-5 text-gray-500">
              {{
                bi(
                  '用于 Discord 文字频道文本指令（如 !play、!join）。修改此项需重启 Discord 语音服务后生效；原生 /slash 指令不受影响。',
                  'Prefix for Discord text commands (e.g. !play, !join). Changing this requires restarting the Discord voice service; native /slash commands are unaffected.',
                )
              }}
            </p>
          </div>
          <input
            id="cmd-discord-prefix"
            v-model="discordPrefix"
            type="text"
            class="input-field w-full font-mono text-sm"
            placeholder="!"
          />
        </div>
      </section>

      <!-- Search & category filter toolbar -->
      <section class="theme-settings-panel space-y-3 rounded-lg border border-gray-200 bg-white p-4 md:px-5">
        <div class="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div class="relative flex-1">
            <Search
              :size="16"
              class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400"
            />
            <input
              v-model="searchQuery"
              type="text"
              class="input-field w-full !py-2 !pl-9 !pr-8 text-sm"
              :placeholder="bi('按指令名、别名或说明搜索...', 'Filter by command name, alias, or description...')"
              :aria-label="bi('搜索聊天指令', 'Filter chat commands')"
            />
            <button
              v-if="searchQuery"
              type="button"
              class="absolute right-2.5 top-1/2 -translate-y-1/2 rounded p-0.5 text-gray-400 hover:text-gray-700"
              :aria-label="bi('清空搜索', 'Clear filter')"
              @click="searchQuery = ''"
            >
              <X :size="14" />
            </button>
          </div>

          <div class="flex flex-wrap items-center gap-1.5" role="tablist" :aria-label="bi('指令分类筛选', 'Command categories')">
            <button
              v-for="cat in categoryTabs"
              :key="cat.id"
              type="button"
              role="tab"
              :aria-selected="selectedCategory === cat.id"
              class="console-studio-pill inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium transition-all"
              :data-active="selectedCategory === cat.id ? 'true' : undefined"
              @click="selectedCategory = cat.id"
            >
              <span>{{ cat.label }}</span>
              <span class="font-mono text-[10px] opacity-75">{{ cat.count }}</span>
            </button>
          </div>
        </div>
      </section>

      <!-- Commands list -->
      <section class="theme-settings-panel divide-y divide-gray-100 rounded-lg border border-gray-200 bg-white">
        <header class="flex flex-wrap items-center justify-between gap-2 px-4 py-3 md:px-5">
          <div class="flex items-center gap-2 text-sm font-semibold text-gray-800">
            <Terminal :size="16" class="text-blue-600" />
            <span>{{ bi('指令列表与自定义别名', 'Commands & Custom Aliases') }}</span>
          </div>
          <div class="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              class="btn-secondary !px-2.5 !py-1 text-xs"
              :disabled="!commands.length"
              @click="copyAnnouncementCheatSheet"
            >
              <Check v-if="copiedCheatSheet" :size="13" class="text-emerald-600" />
              <ClipboardCopy v-else :size="13" />
              {{ copiedCheatSheet ? bi('已复制速查表', 'Cheat Sheet Copied') : bi('复制群公告点歌速查表', 'Copy Channel Cheat Sheet') }}
            </button>
            <span class="text-xs text-gray-500">
              {{
                bi(
                  `显示 ${filteredCommands.length} / ${commands.length} 条 · ${customizedCount} 条已自定义`,
                  `Showing ${filteredCommands.length} of ${commands.length} · ${customizedCount} customized`,
                )
              }}
            </span>
          </div>
        </header>

        <div
          v-if="!filteredCommands.length"
          class="px-5 py-10 text-center text-sm text-gray-500"
        >
          {{ bi('没有找到匹配的聊天指令。', 'No matching chat commands found.') }}
        </div>

        <div
          v-for="cmd in filteredCommands"
          :key="cmd.id"
          class="grid gap-3 p-4 transition-opacity md:grid-cols-[minmax(0,1fr)_minmax(240px,310px)] md:items-start md:gap-5 md:px-5"
          :class="draftEnabled[cmd.id] === false ? 'opacity-70' : ''"
        >
          <!-- Left: toggle + bilingual title, badges, description, usage -->
          <div class="flex min-w-0 items-start gap-3">
            <input
              :id="`cmd-toggle-${cmd.id}`"
              v-model="draftEnabled[cmd.id]"
              type="checkbox"
              class="fx-switch mt-0.5"
              :aria-label="bi(`启用指令 ${commandLabel(cmd)}`, `Enable command ${commandLabel(cmd)}`)"
            />
            <div class="min-w-0 flex-1 space-y-1">
              <div class="flex flex-wrap items-center gap-1.5">
                <label
                  :for="`cmd-toggle-${cmd.id}`"
                  class="cursor-pointer text-sm font-semibold text-gray-900"
                >
                  {{ commandLabel(cmd) }}
                </label>
                <span class="rounded bg-gray-100 px-1.5 py-0.5 font-mono text-[10px] text-gray-600">
                  {{ categoryLabel(normalizeCategory(cmd.category)) }}
                </span>
                <span
                  v-if="isCommandCustomized(cmd)"
                  class="inline-flex items-center gap-0.5 rounded-full border border-blue-200 bg-blue-50 px-2 py-0.5 text-[10px] font-semibold text-blue-700"
                >
                  <Check :size="10" />
                  {{ bi('已自定义', 'Customized') }}
                </span>
                <span
                  v-if="draftEnabled[cmd.id] === false"
                  class="rounded-full bg-gray-200 px-2 py-0.5 text-[10px] font-medium text-gray-600"
                >
                  {{ bi('已停用', 'Disabled') }}
                </span>
              </div>

              <p v-if="commandDescription(cmd)" class="text-xs leading-5 text-gray-500">
                {{ commandDescription(cmd) }}
              </p>

              <div v-if="cmd.usage" class="flex flex-wrap items-center gap-1.5 pt-0.5 text-[11px] text-gray-500">
                <span>{{ bi('用法：', 'Usage:') }}</span>
                <code class="rounded bg-gray-100 px-1.5 py-0.5 font-mono text-[11px] text-gray-800">
                  {{ cmd.usage }}
                </code>
              </div>
            </div>
          </div>

          <!-- Right: comma-separated aliases input + default hint + per-command reset -->
          <div class="space-y-1.5">
            <div class="flex items-center gap-1.5">
              <input
                :id="`cmd-aliases-${cmd.id}`"
                v-model="draftAliasesText[cmd.id]"
                type="text"
                class="input-field min-w-0 flex-1 !px-3 !py-1.5 font-mono text-xs"
                :placeholder="(cmd.default_aliases || []).join(', ')"
                :aria-label="bi(`${commandLabel(cmd)} 的触发别名`, `Aliases for ${commandLabel(cmd)}`)"
              />
              <button
                type="button"
                class="btn-secondary shrink-0 !px-2.5 !py-1.5 text-xs disabled:cursor-not-allowed disabled:opacity-40"
                :disabled="!isCommandCustomized(cmd)"
                :title="bi('恢复此指令默认配置', 'Reset this command to default')"
                :aria-label="bi(`恢复 ${commandLabel(cmd)} 为默认`, `Reset ${commandLabel(cmd)} to default`)"
                @click="resetCommand(cmd)"
              >
                <RotateCcw :size="13" />
              </button>
            </div>
            <div class="flex flex-wrap items-center justify-between gap-1 text-[11px] text-gray-500">
              <span class="truncate">
                {{ bi('默认别名：', 'Default:') }}
                <span class="font-mono">{{ (cmd.default_aliases || []).join(', ') }}</span>
              </span>
            </div>
            <p
              v-if="hasEmptyAliasWarning(cmd)"
              class="text-[11px] font-medium text-amber-700"
            >
              {{ bi('已启用但未填写别名，将无法通过文字触发。', 'Enabled with no aliases — cannot be triggered by text.') }}
            </p>
          </div>
        </div>
      </section>

      <!-- Bottom action bar -->
      <footer class="theme-settings-actions sticky bottom-2 z-10 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-gray-200 bg-white px-4 py-3 shadow-sm md:px-5">
        <div class="flex flex-wrap items-center gap-2 text-xs text-gray-500">
          <span>
            {{
              bi(
                `已启用 ${enabledCount} / ${commands.length} 条指令`,
                `${enabledCount} of ${commands.length} commands enabled`,
              )
            }}
          </span>
          <span
            v-if="hasUnsavedChanges"
            class="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-700"
          >
            {{ bi('有未保存更改', 'Unsaved changes') }}
          </span>
        </div>

        <div class="ml-auto flex flex-wrap items-center gap-2">
          <template v-if="confirmResetAll">
            <span class="text-xs font-medium text-amber-700">
              {{ bi('确认恢复全部默认？', 'Reset all to defaults?') }}
            </span>
            <button
              type="button"
              class="btn-secondary !px-3 !py-1.5 text-xs"
              :disabled="resettingAll"
              @click="confirmResetAll = false"
            >
              {{ bi('取消', 'Cancel') }}
            </button>
            <button
              type="button"
              class="inline-flex items-center gap-1.5 rounded-lg bg-red-600 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-red-700 disabled:opacity-50"
              :disabled="resettingAll || saving"
              @click="resetAllToDefaults"
            >
              <RotateCcw :size="14" :class="resettingAll ? 'animate-spin' : ''" />
              {{ resettingAll ? bi('正在重置...', 'Resetting...') : bi('确认重置', 'Confirm Reset') }}
            </button>
          </template>
          <button
            v-else
            type="button"
            class="btn-secondary !px-3.5 !py-2 text-sm"
            :disabled="saving || resettingAll"
            @click="confirmResetAll = true"
          >
            <RotateCcw :size="15" />
            {{ bi('全部恢复默认', 'Reset All to Defaults') }}
          </button>

          <button
            type="button"
            class="btn-primary !px-4 !py-2 text-sm"
            :disabled="saving || resettingAll"
            @click="saveAll"
          >
            <Save :size="16" />
            {{ saving ? bi('正在保存...', 'Saving...') : bi('保存指令配置', 'Save Commands') }}
          </button>
        </div>
      </footer>
    </template>

    <FloatingToast :message="toastMessage" :type="toastType" @close="closeToast" />
  </div>
</template>

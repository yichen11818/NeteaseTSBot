<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  Check,
  CheckCircle2,
  ClipboardCopy,
  ExternalLink,
  RefreshCw,
  ShieldCheck,
  Volume2,
} from 'lucide-vue-next'
import { apiGet, apiPost } from '../api'
import { DOCS_URL } from '../projectLinks'
import { useI18n } from '../i18n'

export interface DiagnosticCheckItem {
  id: string
  label: string
  status: 'success' | 'warning' | 'error' | string
  detail: string
  action?: string
  group?: string
  required?: boolean
  suggestions?: string[]
  latency_ms?: number
}

export interface DiagnosticsPayload {
  ready: boolean
  driver?: string
  version?: string
  demo?: boolean
  checks: DiagnosticCheckItem[]
}

interface DiagnosticsReportPayload extends DiagnosticsPayload {
  markdown: string
  generated_at?: string
}

const props = defineProps<{
  compact?: boolean
}>()

const emit = defineEmits<{
  'select-group': [groupId: string]
  notify: [payload: { message: string; type: 'success' | 'error' | 'info' }]
}>()

const { isEn, bi } = useI18n()

const loading = ref(false)
const toneBusy = ref(false)
const reportBusy = ref(false)
const copiedReport = ref(false)
const data = ref<DiagnosticsPayload | null>(null)
const error = ref('')

const neteaseDocsUrl = computed(() =>
  isEn.value ? `${DOCS_URL}en/config/netease-api` : `${DOCS_URL}config/netease-api`,
)

const passedCount = computed(() => (data.value?.checks || []).filter((c) => c.status === 'success').length)
const totalCount = computed(() => (data.value?.checks || []).length)

async function runCheck() {
  loading.value = true
  error.value = ''
  try {
    data.value = await apiGet<DiagnosticsPayload>('/admin/diagnostics')
  } catch (e: any) {
    error.value = String(e?.message || e)
  } finally {
    loading.value = false
  }
}

async function playTestTone() {
  toneBusy.value = true
  try {
    await apiPost<{ ok: boolean }>('/admin/diagnostics/test-tone', {})
    emit('notify', {
      message: bi(
        '已发送 3 秒测试音到语音频道，请确认是否听到三声和弦提示音',
        'Sent 3-second test chime to the voice channel — verify you can hear it',
      ),
      type: 'success',
    })
  } catch (e: any) {
    emit('notify', {
      message: String(e?.message || e),
      type: 'error',
    })
  } finally {
    toneBusy.value = false
  }
}

async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    // Fallback below
  }
  try {
    const el = document.createElement('textarea')
    el.value = text
    el.style.position = 'fixed'
    el.style.opacity = '0'
    document.body.appendChild(el)
    el.select()
    const ok = document.execCommand('copy')
    document.body.removeChild(el)
    return ok
  } catch {
    return false
  }
}

async function copySanitizedReport() {
  reportBusy.value = true
  try {
    const report = await apiGet<DiagnosticsReportPayload>('/admin/diagnostics/report')
    const ok = await copyText(report.markdown)
    if (ok) {
      copiedReport.value = true
      setTimeout(() => {
        copiedReport.value = false
      }, 2500)
      emit('notify', {
        message: bi(
          '已复制脱敏诊断报告（已自动去除密码、Cookie、Token 与个人 IP），可直接粘贴到 GitHub Issue',
          'Copied sanitized diagnostic report (secrets, cookies, tokens & IPs excluded) — ready to paste into a GitHub Issue',
        ),
        type: 'success',
      })
    } else {
      throw new Error(bi('浏览器阻止了剪贴板写入，请重试', 'Clipboard write was blocked by the browser'))
    }
  } catch (e: any) {
    emit('notify', {
      message: String(e?.message || e),
      type: 'error',
    })
  } finally {
    reportBusy.value = false
  }
}

function statusBadgeClass(status: string): string {
  if (status === 'success') return 'bg-emerald-50 text-emerald-700 border-emerald-200'
  if (status === 'warning') return 'bg-amber-50 text-amber-700 border-amber-200'
  return 'bg-red-50 text-red-700 border-red-200'
}

function statusLabel(status: string): string {
  if (status === 'success') return bi('正常', 'OK')
  if (status === 'warning') return bi('提示', 'Warn')
  return bi('异常', 'Error')
}

onMounted(runCheck)
defineExpose({ runCheck, playTestTone })
</script>

<template>
  <section class="theme-settings-panel rounded-lg border border-gray-200 bg-white overflow-hidden">
    <header class="flex flex-wrap items-center justify-between gap-3 border-b border-gray-100 px-4 py-3.5 md:px-5">
      <div class="flex items-center gap-2.5 min-w-0">
        <ShieldCheck
          :size="20"
          :class="data?.ready ? 'text-emerald-600 shrink-0' : 'text-amber-500 shrink-0'"
        />
        <div class="min-w-0">
          <div class="flex flex-wrap items-center gap-2">
            <h3 class="text-sm font-semibold text-gray-900">
              {{ bi('全链路连接诊断与试音', 'End-to-End Diagnostics & Audio Test') }}
            </h3>
            <span
              v-if="data"
              :class="[
                'inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium',
                data.ready ? 'bg-emerald-50 text-emerald-700 border-emerald-200' : 'bg-amber-50 text-amber-700 border-amber-200',
              ]"
            >
              {{ data.ready ? bi('核心链路就绪', 'Core Ready') : bi('待处理', 'Attention Needed') }}
              · {{ passedCount }}/{{ totalCount }}
            </span>
            <span
              v-if="data?.version"
              class="inline-flex items-center rounded-full border border-gray-200 bg-gray-50 px-2 py-0.5 font-mono text-[11px] text-gray-600"
            >
              v{{ data.version }}
            </span>
          </div>
          <p v-if="!props.compact" class="mt-0.5 text-xs text-gray-500">
            {{ bi('一键检测数据库、加密密钥、Voice 服务、语音频道连接与网易云 API，并支持播放 3 秒测试音验证真实出声。', 'Check database, encryption key, Voice gRPC, voice channel connection, and NetEase API, or send a 3s test chime.') }}
          </p>
        </div>
      </div>

      <div class="flex flex-wrap items-center gap-2">
        <button
          type="button"
          class="btn-secondary !px-3 !py-1.5 text-xs"
          :disabled="loading"
          @click="runCheck"
        >
          <RefreshCw :size="14" :class="{ 'animate-spin': loading }" />
          {{ loading ? bi('检查中...', 'Checking...') : bi('重新检查', 'Re-check') }}
        </button>
        <button
          type="button"
          class="btn-primary !px-3 !py-1.5 text-xs"
          :disabled="toneBusy"
          @click="playTestTone"
        >
          <Volume2 :size="14" />
          {{ toneBusy ? bi('发送中...', 'Sending...') : bi('播放 3 秒测试音', 'Play 3s Test Tone') }}
        </button>
        <button
          v-if="!props.compact"
          type="button"
          class="btn-secondary !px-3 !py-1.5 text-xs"
          :disabled="reportBusy"
          @click="copySanitizedReport"
        >
          <Check v-if="copiedReport" :size="14" class="text-emerald-600" />
          <ClipboardCopy v-else :size="14" />
          {{ copiedReport ? bi('已复制脱敏报告', 'Report Copied') : bi('复制脱敏诊断报告', 'Copy Sanitized Report') }}
        </button>
      </div>
    </header>

    <div class="p-4 md:p-5">
      <div v-if="error" class="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700">
        {{ error }}
      </div>
      <div v-else-if="loading && !data" class="py-6 text-center text-xs text-gray-500">
        {{ bi('正在执行连接诊断...', 'Running diagnostics...') }}
      </div>
      <div v-else-if="data" class="space-y-2.5">
        <div
          v-for="item in data.checks"
          :key="item.id"
          class="flex flex-col sm:flex-row sm:items-start justify-between gap-2.5 rounded-lg border border-gray-100 bg-gray-50/70 px-3.5 py-3"
        >
          <div class="flex items-start gap-2.5 min-w-0">
            <CheckCircle2 v-if="item.status === 'success'" :size="17" class="mt-0.5 shrink-0 text-emerald-600" />
            <AlertTriangle v-else-if="item.status === 'warning'" :size="17" class="mt-0.5 shrink-0 text-amber-500" />
            <AlertCircle v-else :size="17" class="mt-0.5 shrink-0 text-red-600" />
            <div class="min-w-0">
              <div class="flex flex-wrap items-center gap-2">
                <span class="text-sm font-medium text-gray-900">{{ item.label }}</span>
                <span :class="['inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-semibold', statusBadgeClass(item.status)]">
                  {{ statusLabel(item.status) }}
                </span>
                <span
                  v-if="typeof item.latency_ms === 'number'"
                  class="inline-flex items-center rounded border border-gray-200 bg-white px-1.5 py-0.5 font-mono text-[10px] text-gray-500"
                >
                  {{ item.latency_ms }} ms
                </span>
                <span v-if="item.required === false" class="text-[11px] text-gray-400">
                  {{ bi('可选', 'Optional') }}
                </span>
              </div>
              <p class="mt-1 text-xs leading-5 text-gray-600">{{ item.detail }}</p>
              <p v-if="item.action && item.status !== 'success'" class="mt-1 text-xs leading-5 text-amber-700">
                {{ bi('建议：', 'Tip: ') }}{{ item.action }}
              </p>
              <div
                v-if="item.suggestions && item.suggestions.length && item.status !== 'success'"
                class="mt-2 rounded-md border border-amber-200/80 bg-amber-50/60 px-3 py-2 space-y-1"
              >
                <div class="text-[11px] font-semibold text-amber-900">
                  {{ bi('一键排查清单：', 'Troubleshooting Checklist:') }}
                </div>
                <ol class="list-decimal list-inside space-y-0.5 text-xs leading-5 text-amber-800">
                  <li v-for="(step, idx) in item.suggestions" :key="idx">{{ step }}</li>
                </ol>
              </div>
            </div>
          </div>

          <div class="flex shrink-0 items-center gap-2 sm:pt-0.5">
            <a
              v-if="item.id === 'netease' && item.status !== 'success'"
              :href="neteaseDocsUrl"
              target="_blank"
              rel="noopener noreferrer"
              class="inline-flex items-center gap-1 rounded-md border border-blue-200 bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700 hover:bg-blue-100"
            >
              {{ bi('网易云 API 指南', 'NetEase API Guide') }}
              <ExternalLink :size="12" />
            </a>
            <button
              v-if="item.group && item.status !== 'success'"
              type="button"
              class="inline-flex items-center gap-1 rounded-md border border-gray-200 bg-white px-2.5 py-1 text-xs font-medium text-gray-700 hover:border-blue-300 hover:text-blue-700"
              @click="emit('select-group', item.group)"
            >
              {{ bi('去配置', 'Configure') }}
              <ArrowRight :size="12" />
            </button>
          </div>
        </div>
      </div>
    </div>
  </section>
</template>

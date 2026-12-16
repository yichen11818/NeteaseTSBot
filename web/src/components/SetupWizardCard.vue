<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowRight,
  CheckCircle2,
  ExternalLink,
  Music,
  RefreshCw,
  Rocket,
  SlidersHorizontal,
  Volume2,
  X,
} from 'lucide-vue-next'
import DiagnosticsCenter from './DiagnosticsCenter.vue'
import { DOCS_URL } from '../projectLinks'
import { useI18n } from '../i18n'

const props = defineProps<{
  draft: Record<string, any>
  applying: boolean
  demoMode?: boolean
  modal?: boolean
}>()

const emit = defineEmits<{
  apply: []
  dismiss: []
  'select-group': [groupId: string]
  notify: [payload: { message: string; type: 'success' | 'error' | 'info' }]
}>()

const { isEn, bi } = useI18n()
const router = useRouter()
const step = ref<1 | 2 | 3>(1)

const voiceDriver = computed(() => String(props.draft['voice.driver'] || 'teamspeak').toLowerCase())
const isDiscord = computed(() => voiceDriver.value === 'discord')

const docsQuickStartUrl = computed(() =>
  isEn.value ? `${DOCS_URL}en/guide/getting-started` : `${DOCS_URL}guide/getting-started`,
)
const neteaseDocsUrl = computed(() =>
  isEn.value ? `${DOCS_URL}en/config/netease-api` : `${DOCS_URL}config/netease-api`,
)

const builtInSources = computed(() => [
  bi('QQ 音乐（内建）', 'QQ Music (Built-in)'),
  bi('酷狗直连（内建）', 'Kugou Direct'),
  bi('B 站音频（内建）', 'Bilibili Audio'),
  'YouTube (yt-dlp)',
  bi('Spotify 桥接', 'Spotify Bridge'),
  bi('直链电台 / 本地库', 'Direct Radio / Local'),
])

function goSearch() {
  if (props.modal) emit('dismiss')
  void router.push('/search')
}

function jumpToGroup(groupId: string) {
  emit('select-group', groupId)
  if (props.modal) emit('dismiss')
}
</script>

<template>
  <section
    :class="[
      'theme-settings-panel overflow-hidden border border-gray-200 bg-white',
      props.modal ? 'rounded-2xl shadow-2xl' : 'mb-6 rounded-xl border-blue-200/80 shadow-sm',
    ]"
  >
    <header class="theme-wizard-header flex flex-wrap items-center justify-between gap-3 border-b border-gray-100 bg-gray-50/80 px-4 py-3.5 md:px-5">
      <div class="flex items-center gap-2.5 min-w-0">
        <span class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-blue-600 text-white shadow-sm">
          <Rocket :size="17" />
        </span>
        <div class="min-w-0">
          <h2 class="text-sm font-bold text-gray-900">
            {{ bi('新手 3 步快速开播向导', '3-Step Quick Setup Wizard') }}
          </h2>
          <p class="text-xs text-gray-500">
            {{ bi('按顺序完成语音连接、确认音源并试音，3 分钟即可在频道里放歌。', 'Connect voice, verify music sources, and run a 3-second audio check.') }}
          </p>
        </div>
      </div>

      <div class="flex items-center gap-2">
        <a
          :href="docsQuickStartUrl"
          target="_blank"
          rel="noopener noreferrer"
          class="inline-flex items-center gap-1 rounded-md border border-blue-200 bg-white px-2.5 py-1 text-xs font-medium text-blue-700 hover:bg-blue-50"
        >
          {{ bi('在线文档', 'Docs') }}
          <ExternalLink :size="12" />
        </a>
        <button
          type="button"
          class="rounded-md p-1.5 text-gray-400 hover:bg-white/80 hover:text-gray-700"
          :title="bi('隐藏新手向导（可随时在右上角重新打开）', 'Dismiss wizard (reopen anytime from header)')"
          @click="emit('dismiss')"
        >
          <X :size="16" />
        </button>
      </div>
    </header>

    <!-- Stepper tabs -->
    <div class="theme-settings-subtle grid grid-cols-3 border-b border-gray-100 bg-gray-50/60 text-xs font-medium">
      <button
        type="button"
        :class="['flex items-center justify-center gap-1.5 px-3 py-2.5 border-b-2 transition-colors', step === 1 ? 'border-blue-600 text-blue-700 bg-white' : 'border-transparent text-gray-500 hover:text-gray-800']"
        @click="step = 1"
      >
        <span class="inline-flex h-5 w-5 items-center justify-center rounded-full text-[11px] font-bold" :class="step === 1 ? 'bg-blue-600 text-white' : 'bg-gray-200 text-gray-600'">1</span>
        <span>{{ bi('连接语音', 'Connect Voice') }}</span>
      </button>
      <button
        type="button"
        :class="['flex items-center justify-center gap-1.5 px-3 py-2.5 border-b-2 transition-colors', step === 2 ? 'border-blue-600 text-blue-700 bg-white' : 'border-transparent text-gray-500 hover:text-gray-800']"
        @click="step = 2"
      >
        <span class="inline-flex h-5 w-5 items-center justify-center rounded-full text-[11px] font-bold" :class="step === 2 ? 'bg-blue-600 text-white' : 'bg-gray-200 text-gray-600'">2</span>
        <span>{{ bi('音源与登录', 'Music Sources') }}</span>
      </button>
      <button
        type="button"
        :class="['flex items-center justify-center gap-1.5 px-3 py-2.5 border-b-2 transition-colors', step === 3 ? 'border-blue-600 text-blue-700 bg-white' : 'border-transparent text-gray-500 hover:text-gray-800']"
        @click="step = 3"
      >
        <span class="inline-flex h-5 w-5 items-center justify-center rounded-full text-[11px] font-bold" :class="step === 3 ? 'bg-blue-600 text-white' : 'bg-gray-200 text-gray-600'">3</span>
        <span>{{ bi('诊断与试音', 'Test & Play') }}</span>
      </button>
    </div>

    <!-- Step 1: Voice connection -->
    <div v-if="step === 1" class="p-4 md:p-5 space-y-4">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <p class="text-xs text-gray-600">
          {{
            isDiscord
              ? bi('当前已选 Discord 语音驱动（需搭配 docker-compose.discord.yml），请填写 Bot Token 后应用。', 'Discord driver is active (requires docker-compose.discord.yml). Enter your Bot Token and apply.')
              : bi('填写 TeamSpeak 3 / 6 服务器地址、UDP 端口（默认 9987）与机器人昵称，点击「保存并应用」即刻入房。', 'Enter your TeamSpeak 3 / 6 server host, UDP port (default 9987), and bot nickname, then click Apply.')
          }}
        </p>
        <button
          type="button"
          class="text-xs font-medium text-blue-600 hover:underline"
          @click="jumpToGroup(isDiscord ? 'discord' : 'teamspeak')"
        >
          {{ bi('展开全部高级字段 →', 'All voice options →') }}
        </button>
      </div>

      <div v-if="!isDiscord" class="grid sm:grid-cols-3 gap-3">
        <label class="block">
          <span class="block text-xs font-medium text-gray-700 mb-1">{{ bi('TeamSpeak 服务器地址', 'TeamSpeak Host') }}</span>
          <input v-model="draft['voice.ts3_host']" type="text" class="input-field w-full text-sm" placeholder="ts.example.com" />
        </label>
        <label class="block">
          <span class="block text-xs font-medium text-gray-700 mb-1">{{ bi('UDP 语音端口', 'UDP Voice Port') }}</span>
          <input v-model.number="draft['voice.ts3_port']" type="number" min="1" max="65535" class="input-field w-full text-sm" placeholder="9987" />
        </label>
        <label class="block">
          <span class="block text-xs font-medium text-gray-700 mb-1">{{ bi('机器人昵称', 'Bot Nickname') }}</span>
          <input v-model="draft['voice.ts3_nickname']" type="text" class="input-field w-full text-sm" placeholder="Yumi TSBot" />
        </label>
      </div>

      <div v-else class="grid sm:grid-cols-2 gap-3">
        <label class="block">
          <span class="block text-xs font-medium text-gray-700 mb-1">Discord Bot Token</span>
          <input
            v-model="draft['voice.discord_token']"
            type="password"
            :disabled="props.demoMode"
            class="input-field w-full font-mono text-sm"
            :placeholder="bi('填写 Bot Token（留空保持原值）', 'Paste Bot Token (blank keeps current)')"
          />
        </label>
        <label class="block">
          <span class="block text-xs font-medium text-gray-700 mb-1">{{ bi('默认语音频道 ID（可选）', 'Default Voice Channel ID (optional)') }}</span>
          <input v-model="draft['voice.discord_voice_channel_id']" type="text" class="input-field w-full text-sm" placeholder="123456789012345678" />
        </label>
      </div>

      <div class="flex flex-wrap items-center justify-between gap-2 pt-1">
        <button
          type="button"
          class="btn-primary !px-3.5 !py-1.5 text-xs"
          :disabled="props.applying"
          @click="emit('apply')"
        >
          <RefreshCw :size="14" :class="props.applying ? 'animate-spin' : ''" />
          {{ props.applying ? bi('正在应用并重连...', 'Applying & reconnecting...') : bi('保存并应用语音配置', 'Save & Apply Voice Config') }}
        </button>
        <button
          type="button"
          class="btn-secondary !px-3 !py-1.5 text-xs"
          @click="step = 2"
        >
          {{ bi('下一步：音源与登录', 'Next: Music Sources') }}
          <ArrowRight :size="14" />
        </button>
      </div>
    </div>

    <!-- Step 2: Music Sources Overview -->
    <div v-else-if="step === 2" class="p-4 md:p-5 space-y-4">
      <div>
        <div class="text-xs font-semibold text-gray-800 mb-2 flex items-center gap-1.5">
          <CheckCircle2 :size="14" class="text-emerald-600" />
          {{ bi('以下音源已内建，无需额外容器，开箱即用：', 'Built-in sources ready out of the box (no extra containers needed):') }}
        </div>
        <div class="flex flex-wrap gap-1.5">
          <span
            v-for="name in builtInSources"
            :key="name"
            class="inline-flex items-center rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-xs font-medium text-emerald-700"
          >
            {{ name }}
          </span>
        </div>
      </div>

      <div class="rounded-lg border border-gray-200 bg-gray-50/80 p-3.5 space-y-2">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <span class="text-xs font-semibold text-gray-800">
            {{ bi('网易云音乐（可选外置 API）', 'NetEase Cloud Music (Optional External API)') }}
          </span>
          <a
            :href="neteaseDocsUrl"
            target="_blank"
            rel="noopener noreferrer"
            class="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline"
          >
            {{ bi('查看仓库地址与一键启动教程', 'Repos & One-Click Launch Guide') }}
            <ExternalLink :size="12" />
          </a>
        </div>
        <p class="text-xs text-gray-600 leading-5">
          {{
            bi(
              '使用一键脚本勾选网易云，或加上 --profile netease 启动后，后端会自动对接 http://ncm-api:3000/。当前配置地址：',
              'Starting with --profile netease automatically wires http://ncm-api:3000/. Current configured URL: ',
            )
          }}
          <code class="rounded bg-white px-1.5 py-0.5 font-mono text-[11px] text-gray-800 border border-gray-200">
            {{ draft['backend.netease_api_base'] || 'http://127.0.0.1:3000/' }}
          </code>
        </p>
        <div class="flex flex-wrap gap-2 pt-1">
          <button type="button" class="btn-secondary !px-2.5 !py-1 text-xs" @click="jumpToGroup('authorization')">
            <SlidersHorizontal :size="13" />
            {{ bi('扫码登录网易云 / QQ / 酷狗 / B 站', 'QR Login Music Accounts') }}
          </button>
          <button type="button" class="btn-secondary !px-2.5 !py-1 text-xs" @click="jumpToGroup('music_netease')">
            {{ bi('修改网易云 API 地址', 'Edit NetEase API URL') }}
          </button>
        </div>
      </div>

      <div class="flex flex-wrap items-center justify-between gap-2">
        <button type="button" class="btn-secondary !px-3 !py-1.5 text-xs" @click="step = 1">
          {{ bi('上一步', 'Back') }}
        </button>
        <button type="button" class="btn-primary !px-3.5 !py-1.5 text-xs" @click="step = 3">
          {{ bi('下一步：诊断与试音', 'Next: Diagnostics & Audio Test') }}
          <ArrowRight :size="14" />
        </button>
      </div>
    </div>

    <!-- Step 3: Diagnostics & Test Tone -->
    <div v-else class="p-4 md:p-5 space-y-4">
      <DiagnosticsCenter
        compact
        @select-group="jumpToGroup($event)"
        @notify="emit('notify', $event)"
      />
      <div class="flex flex-wrap items-center justify-between gap-2 pt-1">
        <button type="button" class="btn-secondary !px-3 !py-1.5 text-xs" @click="step = 2">
          {{ bi('上一步', 'Back') }}
        </button>
        <div class="flex flex-wrap items-center gap-2">
          <button type="button" class="btn-secondary !px-3 !py-1.5 text-xs" @click="jumpToGroup('diagnostics')">
            <Volume2 :size="14" />
            {{ bi('完整诊断与导出报告', 'Full Diagnostics & Report') }}
          </button>
          <button type="button" class="btn-primary !px-3.5 !py-1.5 text-xs" @click="goSearch">
            <Music :size="14" />
            {{ bi('去搜索页播第一首歌！', 'Search & Play First Song!') }}
          </button>
        </div>
      </div>
    </div>
  </section>
</template>

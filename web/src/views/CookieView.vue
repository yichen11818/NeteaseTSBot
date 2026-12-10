<template>
  <div :class="embedded ? 'theme-authorization-settings' : 'h-full flex flex-col bg-gray-50'">
    <!-- Header -->
    <div v-if="!embedded" class="bg-white/80 backdrop-blur-md border-b border-gray-200 px-6 py-4 sticky top-0 z-20 shadow-sm transition-all duration-300">
      <div class="flex items-center gap-4">
        <h1 class="text-2xl font-bold text-gray-900 tracking-tight flex items-center gap-2">
          <Settings :size="28" class="text-blue-600" />
          {{ bi('系统设置', 'System Settings') }}
        </h1>
        <span class="text-sm text-gray-500 hidden md:inline-block border-l border-gray-200 pl-4 h-5 leading-5">
          {{ bi('管理您的网易云、QQ音乐、B站登录状态和系统配置', 'Manage your Netease, QQ Music, and Bilibili sessions and system settings') }}
        </span>
      </div>
    </div>

    <!-- Content -->
    <div :class="embedded ? '' : 'flex-1 overflow-y-auto px-4 md:px-6 py-4 md:py-6 pb-24 scrollbar-thin'">
      <div :class="embedded ? 'space-y-4' : 'max-w-4xl mx-auto space-y-6 md:space-y-8 fade-in'">
        <!-- Status Banner -->
        <div v-if="status" class="status-info animate-fade-in shadow-sm rounded-xl border-blue-100 bg-blue-50/50">
          <div class="flex-shrink-0">
            <Info :size="20" />
          </div>
          <span class="font-medium text-blue-700">{{ status }}</span>
        </div>

        <!-- User Login Section -->
        <section class="theme-settings-panel bg-white rounded-lg border border-gray-200 shadow-sm overflow-hidden relative">
          <div v-if="!embedded" class="absolute top-0 right-0 p-6 opacity-[0.03] pointer-events-none">
            <User :size="200" class="text-black" />
          </div>
          
          <div class="p-5 md:p-8 relative z-10">
            <div class="flex items-center justify-between mb-6 md:mb-8">
              <div>
                <h2 class="text-xl font-bold text-gray-900 flex items-center gap-3">
                  {{ bi('用户登录', 'User Login') }}
                  <span 
                    :class="[
                      'text-xs px-2.5 py-1 rounded-full font-semibold border transition-colors',
                      userCookie 
                        ? 'bg-green-50 text-green-700 border-green-200' 
                        : 'bg-gray-100 text-gray-600 border-gray-200'
                    ]"
                  >
                    {{ userCookie ? bi('已登录', 'Signed in') : bi('未登录', 'Not signed in') }}
                  </span>
                </h2>
                <p class="text-gray-500 text-sm mt-2">{{ bi('登录以获取您的歌单和收藏列表（Cookie 存储在本地）', 'Sign in to access your Netease playlists and liked songs (cookie is stored locally in this browser)') }}</p>
              </div>
            </div>

            <div class="flex flex-col md:flex-row gap-8">
              <div class="flex-1 space-y-6">
                <div class="flex flex-wrap gap-3">
                  <button @click="startUserQr" class="btn-primary shadow-blue-200">
                    <QrCode :size="18" />
                    {{ bi('扫码登录', 'QR Code Login') }}
                  </button>
                  <button @click="load" class="btn-secondary">
                    <RefreshCw :size="18" />
                    {{ bi('刷新状态', 'Refresh Status') }}
                  </button>
                  <button 
                    v-if="userCookie" 
                    @click="clearUserCookie" 
                    class="btn-secondary text-red-600 hover:text-red-700 hover:bg-red-50 hover:border-red-200"
                  >
                    <LogOut :size="18" />
                    {{ bi('退出登录', 'Sign Out') }}
                  </button>
                </div>
                
                <div v-if="userCookie" class="p-4 bg-gray-50/50 rounded-xl border border-gray-100 text-sm text-gray-500 break-all font-mono leading-relaxed">
                  <div class="flex items-center gap-2 mb-2 text-gray-700 font-medium">
                    <CheckCircle2 :size="14" class="text-green-500" />
                    {{ bi('Cookie 已保存', 'Cookie saved') }}
                  </div>
                  {{ userCookie.substring(0, 50) }}...
                </div>
              </div>

              <div 
                v-if="userQrImg" 
                class="flex-shrink-0 flex flex-col items-center gap-4 bg-white p-6 rounded-2xl border border-gray-200 shadow-lg shadow-gray-100 animate-scale-in"
              >
                <img :src="userQrImg" alt="user qr" class="w-48 h-48 object-contain rounded-lg" />
                <span class="text-sm text-gray-500 font-medium flex items-center gap-1.5">
                  <Smartphone :size="16" />
                  {{ bi('请使用网易云 App 扫码', 'Scan with the Netease Cloud Music app') }}
                </span>
              </div>
            </div>
          </div>
        </section>

        <!-- Admin Login Section -->
        <section class="theme-settings-panel bg-white rounded-lg border border-gray-200 shadow-sm overflow-hidden relative">
          <div v-if="!embedded" class="absolute top-0 right-0 p-6 opacity-[0.03] pointer-events-none">
            <Shield :size="200" class="text-black" />
          </div>

          <div class="p-5 md:p-8 relative z-10">
            <div class="flex items-center justify-between mb-6 md:mb-8">
              <div>
                <h2 class="text-xl font-bold text-gray-900 flex items-center gap-3">
                  {{ bi('后台播放授权', 'Netease Server Authorization') }}
                  <span 
                    :class="[
                      'text-xs px-2.5 py-1 rounded-full font-semibold border transition-colors',
                      adminStatus 
                        ? 'bg-green-50 text-green-700 border-green-200' 
                        : 'bg-gray-100 text-gray-600 border-gray-200'
                    ]"
                  >
                    {{ adminStatus ? bi('已授权', 'Authorized') : bi('未授权', 'Not authorized') }}
                  </span>
                </h2>
                <p class="text-gray-500 text-sm mt-2">{{ bi('用于服务器端播放音乐（Cookie 加密存储在服务器，不做返回）', 'Used for server-side music playback (cookie is encrypted on the server and never returned)') }}</p>
              </div>
            </div>

            <div class="space-y-8">
              <div class="flex flex-col md:flex-row gap-8">
                <div class="flex-1 space-y-6">
                  <div class="flex flex-wrap gap-3">
                    <button @click="startAdminQr" class="btn-primary shadow-blue-200">
                      <QrCode :size="18" />
                      {{ bi('扫码授权', 'Authorize via QR') }}
                    </button>
                    <button @click="load" class="btn-secondary">
                      <RefreshCw :size="18" />
                      {{ bi('刷新状态', 'Refresh Status') }}
                    </button>
                  </div>
                  
                  <div v-if="adminStatus" class="flex items-center gap-2 text-sm text-green-600 font-medium">
                    <CheckCircle2 :size="16" />
                    {{ bi('服务器已配置有效 Cookie', 'Valid cookie configured on server') }}
                  </div>
                </div>

                <div 
                  v-if="adminQrImg" 
                  class="flex-shrink-0 flex flex-col items-center gap-4 bg-white p-6 rounded-2xl border border-gray-200 shadow-lg shadow-gray-100 animate-scale-in"
                >
                  <img :src="adminQrImg" alt="admin qr" class="w-48 h-48 object-contain rounded-lg" />
                  <span class="text-sm text-gray-500 font-medium flex items-center gap-1.5">
                    <Smartphone :size="16" />
                    {{ bi('请使用网易云 App 扫码', 'Scan with the Netease Cloud Music app') }}
                  </span>
                </div>
              </div>

              <!-- Manual Cookie Input -->
              <div class="pt-8 border-t border-gray-100">
                <h3 class="text-sm font-bold text-gray-900 mb-4 flex items-center gap-2">
                  <Terminal :size="16" class="text-gray-400" />
                  {{ bi('手动配置', 'Manual Configuration') }}
                </h3>
                <div class="flex flex-col md:flex-row gap-3">
                  <input 
                    v-model="adminManualCookie" 
                    type="text" 
                    :placeholder="bi('输入 Cookie 字符串 (MUSIC_U=...)', 'Paste Cookie string (MUSIC_U=...)')" 
                    class="input-field flex-1 font-mono text-sm"
                  />
                  <button @click="setAdminCookie" class="btn-secondary whitespace-nowrap font-medium">
                    {{ bi('保存配置', 'Save Cookie') }}
                  </button>
                </div>
                <p class="text-xs text-gray-400 mt-3 flex items-center gap-1.5">
                  <AlertCircle :size="12" />
                  {{ bi('如果扫码无法使用，您可以手动输入 Cookie。请确保 Cookie 包含 MUSIC_U 字段。', 'If QR login is unavailable, paste your cookie manually. Make sure it includes the MUSIC_U field.') }}
                </p>
              </div>
            </div>
          </div>
        </section>

        <!-- QQ Music Admin Section -->
        <section class="theme-settings-panel bg-white rounded-lg border border-gray-200 shadow-sm overflow-hidden relative">
          <div v-if="!embedded" class="absolute top-0 right-0 p-6 opacity-[0.03] pointer-events-none">
            <Shield :size="200" class="text-black" />
          </div>

          <div class="p-5 md:p-8 relative z-10">
            <div class="flex items-center justify-between mb-6 md:mb-8">
              <div>
                <h2 class="text-xl font-bold text-gray-900 flex items-center gap-3">
                  {{ bi('QQ音乐后台授权', 'QQ Music Server Authorization') }}
                  <span
                    :class="[
                      'text-xs px-2.5 py-1 rounded-full font-semibold border transition-colors',
                      qqAdminStatus
                        ? 'bg-green-50 text-green-700 border-green-200'
                        : 'bg-gray-100 text-gray-600 border-gray-200'
                    ]"
                  >
                    {{ qqAdminStatus ? bi('已授权', 'Authorized') : bi('未授权', 'Not authorized') }}
                  </span>
                </h2>
                <p class="text-gray-500 text-sm mt-2">{{ bi('用于服务器端点歌播放（Cookie 加密存储在服务器，不做返回）', 'Used for server-side playback (cookie is encrypted on the server and never returned)') }}</p>
              </div>
            </div>

            <div class="space-y-8">
              <div class="flex flex-col md:flex-row gap-8">
                <div class="flex-1 space-y-6">
                  <div class="flex flex-wrap gap-3">
                    <button @click="startQQAdminQr" class="btn-primary shadow-blue-200">
                      <QrCode :size="18" />
                      {{ bi('扫码授权', 'Authorize via QR') }}
                    </button>
                    <button @click="load" class="btn-secondary">
                      <RefreshCw :size="18" />
                      {{ bi('刷新状态', 'Refresh Status') }}
                    </button>
                  </div>

                  <div v-if="qqAdminStatus" class="flex items-center gap-2 text-sm text-green-600 font-medium">
                    <CheckCircle2 :size="16" />
                    {{ bi('服务器已配置有效 Cookie', 'Valid cookie configured on server') }}
                  </div>
                </div>

                <div
                  v-if="qqAdminQrImg"
                  class="flex-shrink-0 flex flex-col items-center gap-4 bg-white p-6 rounded-2xl border border-gray-200 shadow-lg shadow-gray-100 animate-scale-in"
                >
                  <img :src="qqAdminQrImg" alt="qq admin qr" class="w-48 h-48 object-contain rounded-lg" />
                  <span class="text-sm text-gray-500 font-medium flex items-center gap-1.5">
                    <Smartphone :size="16" />
                    {{ bi('请使用手机 QQ 扫码', 'Scan with the mobile QQ app') }}
                  </span>
                </div>
              </div>

              <!-- Manual Cookie Input -->
              <div class="pt-8 border-t border-gray-100">
                <h3 class="text-sm font-bold text-gray-900 mb-4 flex items-center gap-2">
                  <Terminal :size="16" class="text-gray-400" />
                  {{ bi('手动配置', 'Manual Configuration') }}
                </h3>
                <div class="flex flex-col md:flex-row gap-3">
                  <input
                    v-model="qqAdminManualCookie"
                    type="text"
                    :placeholder="bi('输入 Cookie 字符串 (uin=...; p_skey=... 等)', 'Paste Cookie string (uin=...; p_skey=... etc.)')"
                    class="input-field flex-1 font-mono text-sm"
                  />
                  <button @click="setQQAdminCookie" class="btn-secondary whitespace-nowrap font-medium">
                    {{ bi('保存配置', 'Save Cookie') }}
                  </button>
                </div>
                <p class="text-xs text-gray-400 mt-3 flex items-center gap-1.5">
                  <AlertCircle :size="12" />
                  {{ bi('QQ音乐获取播放链接通常需要登录态 cookie。', 'Resolving QQ Music playback URLs usually requires a signed-in cookie.') }}
                </p>
              </div>
            </div>
          </div>
        </section>

        <!-- Bilibili Admin Section -->
        <section class="theme-settings-panel bg-white rounded-lg border border-gray-200 shadow-sm overflow-hidden relative">
          <div v-if="!embedded" class="absolute top-0 right-0 p-6 opacity-[0.03] pointer-events-none">
            <Shield :size="200" class="text-black" />
          </div>

          <div class="p-5 md:p-8 relative z-10">
            <div class="flex items-center justify-between mb-6 md:mb-8">
              <div>
                <h2 class="text-xl font-bold text-gray-900 flex items-center gap-3">
                  {{ bi('B站后台授权', 'Bilibili Server Authorization') }}
                  <span
                    :class="[
                      'text-xs px-2.5 py-1 rounded-full font-semibold border transition-colors',
                      bilibiliAdminStatus
                        ? 'bg-green-50 text-green-700 border-green-200'
                        : 'bg-gray-100 text-gray-600 border-gray-200'
                    ]"
                  >
                    {{ bilibiliAdminStatus ? bi('已授权', 'Authorized') : bi('未授权', 'Not authorized') }}
                  </span>
                </h2>
                <p class="text-gray-500 text-sm mt-2">{{ bi('用于服务器端登录态接口；AI 字幕默认走播放器接口，Chromium 仅作可选兜底', 'Used for authenticated server requests; AI subtitles use the player API by default, with Chromium as an optional fallback') }}</p>
              </div>
            </div>

            <div class="space-y-8">
              <div class="flex flex-col md:flex-row gap-8">
                <div class="flex-1 space-y-6">
                  <div class="flex flex-wrap gap-3">
                    <button @click="startBilibiliAdminQr" class="btn-primary shadow-blue-200">
                      <QrCode :size="18" />
                      {{ bi('扫码授权', 'Authorize via QR') }}
                    </button>
                    <button @click="load" class="btn-secondary">
                      <RefreshCw :size="18" />
                      {{ bi('刷新状态', 'Refresh Status') }}
                    </button>
                  </div>

                  <div v-if="bilibiliAdminStatus" class="flex items-center gap-2 text-sm text-green-600 font-medium">
                    <CheckCircle2 :size="16" />
                    {{ bi('服务器已配置有效 Cookie', 'Valid cookie configured on server') }}
                  </div>

                  <div class="rounded-2xl border border-gray-200 bg-gray-50/60 p-4 md:p-5 space-y-3">
                    <div class="flex items-start justify-between gap-4">
                      <div>
                        <h3 class="text-sm font-bold text-gray-900 flex items-center gap-2">
                          <Puzzle :size="16" class="text-gray-400" />
                          {{ bi('AI 字幕兜底（可选）', 'AI Subtitle Fallback (Optional)') }}
                        </h3>
                        <p class="text-xs text-gray-500 mt-1 leading-relaxed">
                          {{ bi('关闭时不需要 Chromium，字幕直接走登录态播放器接口；开启后仅在同一 Cookie 下拿不到字幕轨时，才用浏览器补抓。', 'When off, Chromium is not required and subtitles are fetched via the authenticated player API. When on, a browser is only used if the API returns no subtitle tracks for the same cookie.') }}
                        </p>
                      </div>
                      <button
                        type="button"
                        role="switch"
                        :aria-checked="bilibiliPlaywrightEnabled"
                        @click="toggleBilibiliPlaywright"
                        :class="[
                          'relative inline-flex h-6 w-11 flex-shrink-0 items-center rounded-full transition-colors',
                          bilibiliPlaywrightEnabled ? 'bg-blue-600' : 'bg-gray-300'
                        ]"
                      >
                        <span
                          :class="[
                            'inline-block h-5 w-5 transform rounded-full bg-white shadow transition-transform',
                            bilibiliPlaywrightEnabled ? 'translate-x-5' : 'translate-x-0.5'
                          ]"
                        />
                      </button>
                    </div>

                    <div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs font-medium">
                      <span :class="bilibiliPlaywrightDependencyInstalled ? 'text-green-600' : 'text-amber-600'">
                        {{ bi('Python 包：', 'Python package: ') }}{{ bilibiliPlaywrightDependencyInstalled ? bi('已安装', 'Installed') : bi('未安装', 'Not installed') }}
                      </span>
                      <span :class="bilibiliPlaywrightBrowserInstalled ? 'text-green-600' : 'text-amber-600'">
                        {{ bi('Chromium：', 'Chromium: ') }}{{ bilibiliPlaywrightBrowserInstalled ? bi('已就绪', 'Ready') : bi('未安装', 'Not installed') }}
                      </span>
                    </div>

                    <div class="flex flex-wrap items-center gap-2">
                      <button
                        @click="installBilibiliChromium"
                        :disabled="bilibiliPlaywrightInstalling || !bilibiliPlaywrightDependencyInstalled"
                        class="btn-secondary text-xs"
                      >
                        <Download :size="14" />
                        {{
                          bilibiliPlaywrightInstalling
                            ? bi('安装中…', 'Installing…')
                            : bilibiliPlaywrightBrowserInstalled
                              ? bi('重新安装 Chromium', 'Reinstall Chromium')
                              : bi('一键下载 Chromium', 'Download Chromium')
                        }}
                      </button>
                      <span v-if="bilibiliPlaywrightInstallMessage" class="text-xs text-gray-500">
                        {{ bilibiliPlaywrightInstallMessage }}
                      </span>
                    </div>

                    <pre
                      v-if="bilibiliPlaywrightLog"
                      class="max-h-32 overflow-auto rounded-lg bg-gray-900 p-3 text-[11px] leading-relaxed text-gray-200"
                    >{{ bilibiliPlaywrightLog }}</pre>
                  </div>
                </div>

                <div
                  v-if="bilibiliAdminQrImg"
                  class="flex-shrink-0 flex flex-col items-center gap-4 bg-white p-6 rounded-2xl border border-gray-200 shadow-lg shadow-gray-100 animate-scale-in"
                >
                  <img :src="bilibiliAdminQrImg" alt="bilibili admin qr" class="w-48 h-48 object-contain rounded-lg" />
                  <span class="text-sm text-gray-500 font-medium flex items-center gap-1.5">
                    <Smartphone :size="16" />
                    {{ bi('请使用哔哩哔哩 App 扫码', 'Scan with the Bilibili app') }}
                  </span>
                </div>
              </div>

              <div class="pt-8 border-t border-gray-100">
                <h3 class="text-sm font-bold text-gray-900 mb-4 flex items-center gap-2">
                  <Terminal :size="16" class="text-gray-400" />
                  {{ bi('手动配置', 'Manual Configuration') }}
                </h3>
                <div class="flex flex-col md:flex-row gap-3">
                  <input
                    v-model="bilibiliAdminManualCookie"
                    type="text"
                    :placeholder="bi('输入 B站 Cookie 字符串 (SESSDATA=...; bili_jct=... 等)', 'Paste Bilibili Cookie string (SESSDATA=...; bili_jct=... etc.)')"
                    class="input-field flex-1 font-mono text-sm"
                  />
                  <button @click="setBilibiliAdminCookie" class="btn-secondary whitespace-nowrap font-medium">
                    {{ bi('保存配置', 'Save Cookie') }}
                  </button>
                </div>
                <p class="text-xs text-gray-400 mt-3 flex items-center gap-1.5">
                  <AlertCircle :size="12" />
                  {{ bi('B站 AI 字幕常常和登录态、账号灰度相关联，建议优先使用扫码登录。', 'Bilibili AI subtitles often depend on login status and account rollout; QR login is recommended.') }}
                </p>
              </div>
            </div>
          </div>
        </section>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { apiGet, apiPost } from '../api'
import { readServerStorage, removeServerStorage, writeServerStorage } from '../servers'
import { clearLegacyLocalStorageLikesCache, clearLikesCache } from '../utils/likesCache'
import { useI18n } from '../i18n'
import { 
  Settings, 
  Info, 
  User, 
  QrCode, 
  RefreshCw, 
  LogOut, 
  CheckCircle2, 
  Smartphone, 
  Shield, 
  Terminal, 
  AlertCircle,
  Download,
  Puzzle
} from 'lucide-vue-next'

withDefaults(defineProps<{ embedded?: boolean }>(), {
  embedded: false,
})

const { bi } = useI18n()
const USER_COOKIE_KEY = 'tsbot_user_netease_cookie'

const userCookie = ref(readServerStorage(USER_COOKIE_KEY))
const userQrKey = ref('')
const userQrImg = ref('')

const adminStatus = ref<boolean>(false)
const adminQrKey = ref('')
const adminQrImg = ref('')

const qqAdminStatus = ref<boolean>(false)
const qqAdminQrKey = ref('')
const qqAdminQrImg = ref('')
const qqAdminPtqrtoken = ref('')
const qqAdminPtLoginSig = ref('')
const qqAdminAuthUrl = ref('')
const bilibiliAdminStatus = ref<boolean>(false)
const bilibiliAdminQrSessionId = ref('')
const bilibiliAdminQrImg = ref('')
const bilibiliPlaywrightDependencyInstalled = ref(false)
const bilibiliPlaywrightBrowserInstalled = ref(false)
const bilibiliPlaywrightEnabled = ref(false)
const bilibiliPlaywrightInstalling = ref(false)
const bilibiliPlaywrightInstallMessage = ref('')
const bilibiliPlaywrightLog = ref('')
let bilibiliPlaywrightTimer: number | null = null

const adminManualCookie = ref('')
const qqAdminManualCookie = ref('')
const bilibiliAdminManualCookie = ref('')

const status = ref('')

let userTimer: number | null = null
let adminTimer: number | null = null
let qqAdminTimer: number | null = null
let bilibiliAdminTimer: number | null = null

function getAdminHeaders(): Record<string, string> {
  return {}
}

async function load() {
  status.value = ''
  userCookie.value = readServerStorage(USER_COOKIE_KEY)
  const st = await apiGet<{ admin_cookie_set: boolean }>('/admin/status')
  adminStatus.value = !!st?.admin_cookie_set

  try {
    const qst = await apiGet<{ admin_cookie_set: boolean }>('/admin/qqmusic/status', getAdminHeaders())
    qqAdminStatus.value = !!qst?.admin_cookie_set
  } catch {
    qqAdminStatus.value = false
  }

  try {
    const bst = await apiGet<any>('/admin/bilibili/status', getAdminHeaders())
    bilibiliAdminStatus.value = !!bst?.admin_cookie_set
    bilibiliPlaywrightDependencyInstalled.value = !!bst?.playwright_dependency_installed
    bilibiliPlaywrightBrowserInstalled.value = !!bst?.playwright_browser_installed
    bilibiliPlaywrightEnabled.value = !!bst?.playwright_fallback_enabled
    bilibiliPlaywrightInstalling.value = !!bst?.playwright_install_running
    bilibiliPlaywrightInstallMessage.value = String(bst?.playwright_install_message || '')
    bilibiliPlaywrightLog.value = String(bst?.playwright_install_log_tail || '')
    if (bilibiliPlaywrightInstalling.value) startPlaywrightInstallPoll()
  } catch {
    bilibiliAdminStatus.value = false
    bilibiliPlaywrightDependencyInstalled.value = false
    bilibiliPlaywrightBrowserInstalled.value = false
    bilibiliPlaywrightEnabled.value = false
    bilibiliPlaywrightInstalling.value = false
    bilibiliPlaywrightInstallMessage.value = ''
    bilibiliPlaywrightLog.value = ''
  }
}

function applyPlaywrightInstallState(state: any) {
  if (!state) return
  const running = !!state.running || state.state === 'running'
  bilibiliPlaywrightInstalling.value = running
  bilibiliPlaywrightInstallMessage.value = String(state.message || '')
  bilibiliPlaywrightLog.value = String(state.log_tail || '')
  if (state.state === 'success') {
    bilibiliPlaywrightBrowserInstalled.value = true
  }
}

function stopPlaywrightInstallPoll() {
  if (bilibiliPlaywrightTimer !== null) {
    window.clearInterval(bilibiliPlaywrightTimer)
    bilibiliPlaywrightTimer = null
  }
}

async function pollPlaywrightInstall() {
  try {
    const state = await apiGet<any>('/admin/bilibili/playwright/install', getAdminHeaders())
    applyPlaywrightInstallState(state)
    if (!bilibiliPlaywrightInstalling.value) {
      stopPlaywrightInstallPoll()
      if (state?.state === 'success') await load()
    }
  } catch {
    stopPlaywrightInstallPoll()
  }
}

function startPlaywrightInstallPoll() {
  stopPlaywrightInstallPoll()
  bilibiliPlaywrightTimer = window.setInterval(pollPlaywrightInstall, 2000)
}

async function installBilibiliChromium() {
  status.value = ''
  try {
    const state = await apiPost<any>('/admin/bilibili/playwright/install', {}, getAdminHeaders())
    applyPlaywrightInstallState(state)
    startPlaywrightInstallPoll()
  } catch (e: any) {
    status.value = String(e?.message ?? e)
  }
}

async function toggleBilibiliPlaywright() {
  const next = !bilibiliPlaywrightEnabled.value
  bilibiliPlaywrightEnabled.value = next
  try {
    await apiPost<any>('/admin/bilibili/playwright/toggle', { enabled: next }, getAdminHeaders())
  } catch (e: any) {
    bilibiliPlaywrightEnabled.value = !next
    status.value = String(e?.message ?? e)
  }
}

async function setAdminCookie() {
  status.value = ''
  try {
    const cookie = adminManualCookie.value
    if (!cookie.trim()) throw new Error('cookie is empty')
    await apiPost<any>('/admin/cookie', { cookie }, getAdminHeaders())
    adminManualCookie.value = ''
    status.value = 'admin cookie saved server-side'
    await load()
  } catch (e: any) {
    status.value = String(e?.message ?? e)
  }
}

async function startQQAdminQr() {
  status.value = ''
  try {
    stopQQAdminPoll()
    qqAdminQrImg.value = ''
    qqAdminAuthUrl.value = ''

    const keyRes = await apiGet<any>('/qqmusic/login/qr/key')
    const imgBase64 = String(keyRes?.qr_image_base64 || '')
    qqAdminQrImg.value = imgBase64 ? `data:image/png;base64,${imgBase64}` : String(keyRes?.qr_url || '')
    qqAdminQrKey.value = String(keyRes?.qr_key || '')
    qqAdminPtqrtoken.value = String(keyRes?.ptqrtoken || '')
    qqAdminPtLoginSig.value = String(keyRes?.pt_login_sig || '')

    if (!qqAdminQrKey.value || !qqAdminPtqrtoken.value) throw new Error('failed to get qqmusic qr key')

    status.value = 'qqmusic admin qr created'
    qqAdminTimer = window.setInterval(checkQQAdminQr, 1500)
  } catch (e: any) {
    status.value = String(e?.message ?? e)
  }
}

async function checkQQAdminQr() {
  status.value = ''
  try {
    if (!qqAdminQrKey.value || !qqAdminPtqrtoken.value) return
    const r = await apiGet<any>(
      `/qqmusic/login/qr/check?qr_key=${encodeURIComponent(qqAdminQrKey.value)}` +
        `&ptqrtoken=${encodeURIComponent(qqAdminPtqrtoken.value)}` +
        `&pt_login_sig=${encodeURIComponent(qqAdminPtLoginSig.value)}`
    )
    const st = String(r?.status || '')

    if (st === 'waiting') {
      status.value = 'qqmusic qr waiting'
      return
    }
    if (st === 'scanning') {
      status.value = 'qqmusic qr scanned (confirm on phone)'
      return
    }
    if (st === 'expired') {
      status.value = 'qqmusic qr expired'
      stopQQAdminPoll()
      return
    }
    if (st === 'success') {
      const authUrl = String(r?.auth_url || '')
      if (!authUrl) throw new Error('authorized but auth_url is empty')

      qqAdminAuthUrl.value = authUrl
      await apiPost<any>('/admin/qqmusic/qr/confirm', { auth_url: authUrl }, getAdminHeaders())
      status.value = 'qqmusic admin authorized (cookie saved server-side)'
      stopQQAdminPoll()
      await load()
      return
    }

    status.value = `qqmusic qr unknown: status=${st}`
  } catch (e: any) {
    status.value = String(e?.message ?? e)
  }
}

async function setQQAdminCookie() {
  status.value = ''
  try {
    const cookie = qqAdminManualCookie.value
    if (!cookie.trim()) throw new Error('cookie is empty')
    await apiPost<any>('/admin/qqmusic/cookie', { cookie }, getAdminHeaders())
    qqAdminManualCookie.value = ''
    status.value = 'qqmusic admin cookie saved server-side'
    await load()
  } catch (e: any) {
    status.value = String(e?.message ?? e)
  }
}

async function startBilibiliAdminQr() {
  status.value = ''
  try {
    stopBilibiliAdminPoll()
    bilibiliAdminQrImg.value = ''
    bilibiliAdminQrSessionId.value = ''

    const result = await apiPost<any>('/admin/bilibili/qr/start', {}, getAdminHeaders())
    const imgBase64 = String(result?.qr_image_base64 || '')
    bilibiliAdminQrImg.value = imgBase64 ? `data:image/png;base64,${imgBase64}` : ''
    bilibiliAdminQrSessionId.value = String(result?.session_id || '')
    if (!bilibiliAdminQrSessionId.value || !bilibiliAdminQrImg.value) throw new Error('failed to create bilibili qr')

    status.value = 'bilibili admin qr created'
    bilibiliAdminTimer = window.setInterval(checkBilibiliAdminQr, 1500)
  } catch (e: any) {
    status.value = String(e?.message ?? e)
  }
}

async function checkBilibiliAdminQr() {
  try {
    if (!bilibiliAdminQrSessionId.value) return
    const result = await apiGet<any>(
      `/admin/bilibili/qr/check?session_id=${encodeURIComponent(bilibiliAdminQrSessionId.value)}`,
      getAdminHeaders(),
    )
    const qrStatus = String(result?.status || '')

    if (qrStatus === 'waiting') {
      status.value = 'bilibili qr waiting'
      return
    }
    if (qrStatus === 'scanned') {
      status.value = 'bilibili qr scanned (confirm on phone)'
      return
    }
    if (qrStatus === 'expired') {
      status.value = 'bilibili qr expired'
      stopBilibiliAdminPoll()
      return
    }
    if (qrStatus === 'authorized') {
      if (result?.admin_cookie_set) {
        status.value = 'bilibili admin authorized (cookie saved server-side)'
      } else {
        status.value = String(result?.message || bi('扫码已确认，但服务器还没拿到完整登录 Cookie，请重试一次', 'QR scan confirmed, but the server did not receive a complete login cookie. Please try again.'))
      }
      stopBilibiliAdminPoll()
      await load()
      return
    }

    status.value = `bilibili qr unknown: status=${qrStatus}${result?.message ? ` (${String(result.message)})` : ''}`
  } catch (e: any) {
    status.value = String(e?.message ?? e)
  }
}

async function setBilibiliAdminCookie() {
  status.value = ''
  try {
    const cookie = bilibiliAdminManualCookie.value
    if (!cookie.trim()) throw new Error('cookie is empty')
    await apiPost<any>('/admin/bilibili/cookie', { cookie }, getAdminHeaders())
    bilibiliAdminManualCookie.value = ''
    status.value = 'bilibili admin cookie saved server-side'
    await load()
  } catch (e: any) {
    status.value = String(e?.message ?? e)
  }
}

function clearUserCookie() {
  removeServerStorage(USER_COOKIE_KEY)
  void clearLikesCache()
  userCookie.value = ''
  status.value = 'cleared user cookie (localStorage)'
}

function stopUserPoll() {
  if (userTimer !== null) {
    clearInterval(userTimer)
    userTimer = null
  }
}

function stopAdminPoll() {
  if (adminTimer !== null) {
    clearInterval(adminTimer)
    adminTimer = null
  }
}

function stopQQAdminPoll() {
  if (qqAdminTimer !== null) {
    clearInterval(qqAdminTimer)
    qqAdminTimer = null
  }
}

function stopBilibiliAdminPoll() {
  if (bilibiliAdminTimer !== null) {
    clearInterval(bilibiliAdminTimer)
    bilibiliAdminTimer = null
  }
}

async function startUserQr() {
  status.value = ''
  try {
    stopUserPoll()
    userQrImg.value = ''
    const keyRes = await apiGet<any>('/netease/qr/key')
    const key = keyRes?.data?.unikey || keyRes?.data?.key || keyRes?.unikey
    userQrKey.value = String(key || '')
    if (!userQrKey.value) throw new Error('failed to get qr key')

    const createRes = await apiGet<any>(`/netease/qr/create?key=${encodeURIComponent(userQrKey.value)}`)
    userQrImg.value = String(createRes?.data?.qrimg || '')

    status.value = 'user qr created'
    userTimer = window.setInterval(checkUserQr, 1500)
  } catch (e: any) {
    status.value = String(e?.message ?? e)
  }
}

async function checkUserQr() {
  status.value = ''
  try {
    if (!userQrKey.value) return
    const r = await apiGet<any>(`/netease/qr/check?key=${encodeURIComponent(userQrKey.value)}`)
    const code = Number(r?.code)
    if (code === 803) {
      const cookie = String(r?.cookie || '')
      if (!cookie) throw new Error('authorized but cookie is empty')
      clearLegacyLocalStorageLikesCache()
      writeServerStorage(USER_COOKIE_KEY, cookie)
      void clearLikesCache()
      userCookie.value = cookie
      status.value = 'user authorized'
      stopUserPoll()
      return
    }
    if (code === 800) {
      status.value = 'user qr expired'
      stopUserPoll()
      return
    }
    if (code === 802) {
      status.value = 'user qr scanned'
      return
    }
    if (code === 801) {
      status.value = 'user qr waiting'
      return
    }
    status.value = `user qr unknown: code=${code}`
  } catch (e: any) {
    status.value = String(e?.message ?? e)
  }
}

async function startAdminQr() {
  status.value = ''
  try {
    stopAdminPoll()
    adminQrImg.value = ''
    const headers = getAdminHeaders()
    const keyRes = await apiGet<any>('/admin/qr/key', headers)
    const key = keyRes?.data?.unikey || keyRes?.data?.key || keyRes?.unikey
    adminQrKey.value = String(key || '')
    if (!adminQrKey.value) throw new Error('failed to get admin qr key')

    const createRes = await apiGet<any>(`/admin/qr/create?key=${encodeURIComponent(adminQrKey.value)}`, headers)
    adminQrImg.value = String(createRes?.data?.qrimg || '')

    status.value = 'admin qr created'
    adminTimer = window.setInterval(checkAdminQr, 1500)
  } catch (e: any) {
    status.value = String(e?.message ?? e)
  }
}

async function checkAdminQr() {
  status.value = ''
  try {
    if (!adminQrKey.value) return
    const r = await apiGet<any>(`/admin/qr/check?key=${encodeURIComponent(adminQrKey.value)}`, getAdminHeaders())
    const code = Number(r?.code)
    if (code === 803) {
      if (r?.admin_cookie_set) {
        status.value = 'admin authorized (cookie saved server-side)'
        await load()
      } else {
        status.value = String(r?.message || 'admin authorized, but no usable cookie was returned')
      }
      stopAdminPoll()
      return
    }
    if (code === 800) {
      status.value = 'admin qr expired'
      stopAdminPoll()
      return
    }
    if (code === 802) {
      status.value = 'admin qr scanned'
      return
    }
    if (code === 801) {
      status.value = 'admin qr waiting'
      return
    }
    status.value = `admin qr unknown: code=${code}`
  } catch (e: any) {
    status.value = String(e?.message ?? e)
  }
}

onMounted(load)
onUnmounted(() => {
  stopUserPoll()
  stopAdminPoll()
  stopQQAdminPoll()
  stopBilibiliAdminPoll()
  stopPlaywrightInstallPoll()
})
</script>

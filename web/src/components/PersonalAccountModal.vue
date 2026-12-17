<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { apiGet, apiPost } from '../api'
import {
  clearUserBilibiliCookie,
  clearUserNeteaseCookie,
  clearUserQqCookie,
  getUserBilibiliCookie,
  getUserNeteaseCookie,
  getUserQqCookie,
  getUserQqExpiresAt,
  getUserQqSession,
  hasUserQqRenewal,
  setUserBilibiliCookie,
  setUserNeteaseCookie,
  setUserQqCookie,
  setUserQqSession,
  type PersonalAccountPlatform,
} from '../utils/userAccounts'
import {
  clearLikesCache,
  clearPlatformCache,
  currentLikesCacheKey,
  currentPlatformCacheKey,
} from '../utils/likesCache'
import {
  X,
  QrCode,
  LogOut,
  CheckCircle2,
  Smartphone,
  Terminal,
  ShieldCheck,
  Loader2,
  Disc3,
  Music,
  Tv,
  AlertCircle,
  RefreshCw,
} from 'lucide-vue-next'
import { useI18n } from '../i18n'

const props = defineProps<{
  open: boolean
  initialPlatform?: PersonalAccountPlatform
  enabledSources?: { netease: boolean; qqmusic: boolean; bilibili: boolean }
}>()

const emit = defineEmits<{
  close: []
  updated: [platform: PersonalAccountPlatform]
}>()

const { bi } = useI18n()

const activePlatform = ref<PersonalAccountPlatform>(props.initialPlatform || 'netease')

const neteaseCookie = ref('')
const qqCookie = ref('')
const qqHasRenewal = ref(false)
const qqExpiresAt = ref<number | null>(null)
const biliCookie = ref('')

const manualInput = ref('')
const busy = ref(false)
const refreshingKey = ref(false)
const statusText = ref('')
const errorText = ref('')

const qrImg = ref('')
const qrHint = ref('')
let pollTimer: number | null = null
let autoCloseTimer: number | null = null
let pollGen = 0

const availableTabs = computed<Array<{ id: PersonalAccountPlatform; label: string }>>(() => {
  const flags = props.enabledSources || { netease: true, qqmusic: true, bilibili: true }
  const tabs: Array<{ id: PersonalAccountPlatform; label: string }> = []
  if (flags.netease) tabs.push({ id: 'netease', label: bi('网易云音乐', 'NetEase') })
  if (flags.qqmusic) tabs.push({ id: 'qqmusic', label: bi('QQ音乐', 'QQ Music') })
  if (flags.bilibili) tabs.push({ id: 'bilibili', label: bi('B站', 'Bilibili') })
  return tabs
})

const currentCookie = computed(() => {
  if (activePlatform.value === 'qqmusic') return qqCookie.value
  if (activePlatform.value === 'bilibili') return biliCookie.value
  return neteaseCookie.value
})

const manualPlaceholder = computed(() => {
  if (activePlatform.value === 'qqmusic') {
    return bi('粘贴个人 QQ 音乐 Cookie（需含 uin / qqmusic_key 等）', 'Paste your personal QQ Music Cookie (with uin / qqmusic_key)')
  }
  if (activePlatform.value === 'bilibili') {
    return bi('粘贴个人 B 站 Cookie（需含 SESSDATA=...）', 'Paste your personal Bilibili Cookie (with SESSDATA=...)')
  }
  return bi('粘贴个人网易云 Cookie（需含 MUSIC_U=...）', 'Paste your personal NetEase Cookie (with MUSIC_U=...)')
})

const qrScanGuide = computed(() => {
  if (activePlatform.value === 'qqmusic') return bi('请使用手机 QQ 扫描二维码', 'Scan with Mobile QQ')
  if (activePlatform.value === 'bilibili') return bi('请使用哔哩哔哩 App 扫描二维码', 'Scan with Bilibili App')
  return bi('请使用网易云音乐 App 扫描二维码', 'Scan with NetEase Cloud Music App')
})

function syncStoredCookies() {
  neteaseCookie.value = getUserNeteaseCookie()
  qqCookie.value = getUserQqCookie()
  qqHasRenewal.value = hasUserQqRenewal()
  qqExpiresAt.value = getUserQqExpiresAt()
  biliCookie.value = getUserBilibiliCookie()
}

function formatExpiryLabel(tsMs: number | null): string {
  if (!tsMs) return ''
  const diffHours = Math.round((tsMs - Date.now()) / 3600_000)
  if (diffHours <= 0) return bi('即将到期，下次访问自动续期', 'Expiring soon, auto-renews next visit')
  if (diffHours < 24) return bi(`约 ${diffHours} 小时后自动续 Key`, `Auto-renews in ~${diffHours}h`)
  const days = Math.floor(diffHours / 24)
  return bi(`约 ${days} 天内有效（到期前自动续 Key）`, `Valid ~${days}d (auto-renews before expiry)`)
}

function cancelAutoClose() {
  if (autoCloseTimer !== null) {
    window.clearTimeout(autoCloseTimer)
    autoCloseTimer = null
  }
}

function scheduleAutoClose() {
  cancelAutoClose()
  autoCloseTimer = window.setTimeout(() => {
    autoCloseTimer = null
    if (props.open) handleClose()
  }, 900)
}

function stopQrPolling() {
  pollGen += 1
  if (pollTimer !== null) {
    window.clearInterval(pollTimer)
    pollTimer = null
  }
  cancelAutoClose()
  qrImg.value = ''
  qrHint.value = ''
}

function switchPlatform(platform: PersonalAccountPlatform) {
  if (activePlatform.value === platform) return
  stopQrPolling()
  activePlatform.value = platform
  manualInput.value = ''
  statusText.value = ''
  errorText.value = ''
}

function handleClose() {
  stopQrPolling()
  emit('close')
}

async function startQrLogin() {
  stopQrPolling()
  errorText.value = ''
  statusText.value = ''
  busy.value = true
  const gen = ++pollGen
  const platform = activePlatform.value

  try {
    if (platform === 'netease') {
      const keyRes = await apiGet<any>('/netease/qr/key')
      if (gen !== pollGen) return
      const key = String(keyRes?.data?.unikey || '')
      if (!key) throw new Error(bi('获取网易云二维码 Key 失败', 'Failed to obtain NetEase QR key'))
      const createRes = await apiGet<any>(`/netease/qr/create?key=${encodeURIComponent(key)}`)
      if (gen !== pollGen) return
      qrImg.value = String(createRes?.data?.qrimg || '')
      if (!qrImg.value) throw new Error(bi('生成网易云二维码失败', 'Failed to create NetEase QR code'))
      qrHint.value = bi('等待扫码...', 'Waiting for scan...')

      pollTimer = window.setInterval(async () => {
        if (gen !== pollGen) return
        try {
          const chk = await apiGet<any>(`/netease/qr/check?key=${encodeURIComponent(key)}`)
          if (gen !== pollGen) return
          const code = Number(chk?.code)
          if (code === 800) {
            stopQrPolling()
            errorText.value = bi('二维码已过期，请重新获取', 'QR code expired, please retry')
          } else if (code === 802) {
            qrHint.value = bi('已扫码，请在手机上确认登录', 'Scanned, please confirm on your phone')
          } else if (code === 803) {
            const cookie = String(chk?.cookie || '').trim()
            stopQrPolling()
            if (!cookie) {
              errorText.value = bi('未获取到网易云 Cookie，请重试', 'Did not receive NetEase Cookie')
              return
            }
            setUserNeteaseCookie(cookie)
            syncStoredCookies()
            statusText.value = bi('网易云个人账号登录成功（仅保存在当前浏览器）', 'Signed in to personal NetEase account (saved in this browser only)')
            emit('updated', 'netease')
            scheduleAutoClose()
          }
        } catch {
          // keep polling on transient error
        }
      }, 2000)
      return
    }

    if (platform === 'qqmusic') {
      const startRes = await apiPost<any>('/qqmusic/user/qr/start', {})
      if (gen !== pollGen) return
      const sessionId = String(startRes?.session_id || '')
      const b64 = String(startRes?.qr_image_base64 || '')
      if (!sessionId || !b64) throw new Error(bi('生成 QQ 音乐二维码失败', 'Failed to generate QQ Music QR code'))
      qrImg.value = b64.startsWith('data:') ? b64 : `data:image/png;base64,${b64}`
      qrHint.value = bi('等待扫码...', 'Waiting for scan...')

      pollTimer = window.setInterval(async () => {
        if (gen !== pollGen) return
        try {
          const chk = await apiGet<any>(`/qqmusic/user/qr/check?session_id=${encodeURIComponent(sessionId)}`)
          if (gen !== pollGen) return
          if (chk?.status === 'scanning') {
            qrHint.value = bi('已扫码，请在手机 QQ 上确认登录', 'Scanned, please confirm in Mobile QQ')
          } else if (chk?.status === 'expired' || chk?.status === 'error') {
            stopQrPolling()
            errorText.value = String(chk?.message || bi('二维码已失效，请重新获取', 'QR code expired'))
          } else if (chk?.status === 'authorized') {
            const cookie = String(chk?.cookie || '').trim()
            stopQrPolling()
            if (!cookie) {
              errorText.value = bi('未拿到有效 QQ 音乐 Cookie，请重试', 'Did not receive valid QQ Music Cookie')
              return
            }
            setUserQqCookie(cookie)
            setUserQqSession(String(chk?.session_bundle || ''), chk?.expires_at ?? null)
            syncStoredCookies()
            statusText.value = bi(
              chk?.has_renewal
                ? `QQ 音乐个人账号登录成功（UIN ${chk?.uin || ''}，已开启自动续 Key）`
                : `QQ 音乐个人账号登录成功（UIN ${chk?.uin || ''}，仅保存在当前浏览器）`,
              chk?.has_renewal
                ? `Signed in to personal QQ Music (UIN ${chk?.uin || ''}, auto-renewal enabled)`
                : `Signed in to personal QQ Music (UIN ${chk?.uin || ''}, browser-local only)`,
            )
            emit('updated', 'qqmusic')
            scheduleAutoClose()
          }
        } catch (e: any) {
          if (gen !== pollGen) return
          stopQrPolling()
          errorText.value = String(e?.message ?? e)
        }
      }, 2000)
      return
    }

    // Bilibili
    const startRes = await apiPost<any>('/bilibili/user/qr/start', {})
    if (gen !== pollGen) return
    const sessionId = String(startRes?.session_id || '')
    const b64 = String(startRes?.qr_image_base64 || '')
    if (!sessionId || !b64) throw new Error(bi('生成 B 站二维码失败', 'Failed to generate Bilibili QR code'))
    qrImg.value = b64.startsWith('data:') ? b64 : `data:image/png;base64,${b64}`
    qrHint.value = bi('等待扫码...', 'Waiting for scan...')

    pollTimer = window.setInterval(async () => {
      if (gen !== pollGen) return
      try {
        const chk = await apiGet<any>(`/bilibili/user/qr/check?session_id=${encodeURIComponent(sessionId)}`)
        if (gen !== pollGen) return
        if (chk?.status === 'scanned') {
          qrHint.value = bi('已扫码，请在哔哩哔哩 App 上确认登录', 'Scanned, please confirm in Bilibili App')
        } else if (chk?.status === 'expired') {
          stopQrPolling()
          errorText.value = String(chk?.message || bi('二维码已过期，请重新获取', 'QR code expired'))
        } else if (chk?.status === 'authorized') {
          const cookie = String(chk?.cookie || '').trim()
          stopQrPolling()
          if (!cookie) {
            errorText.value = String(chk?.message || bi('未拿到完整 B 站 Cookie，请重试', 'Incomplete Bilibili Cookie'))
            return
          }
          setUserBilibiliCookie(cookie)
          syncStoredCookies()
          statusText.value = bi(
            `B 站个人账号登录成功（${chk?.uname || `UID ${chk?.mid || ''}`}，仅保存在当前浏览器）`,
            `Signed in to personal Bilibili account (${chk?.uname || `UID ${chk?.mid || ''}`}, browser-local only)`,
          )
          emit('updated', 'bilibili')
          scheduleAutoClose()
        }
      } catch (e: any) {
        if (gen !== pollGen) return
        stopQrPolling()
        errorText.value = String(e?.message ?? e)
      }
    }, 2000)
  } catch (e: any) {
    errorText.value = String(e?.message ?? e)
  } finally {
    busy.value = false
  }
}

async function saveManualCookie() {
  const raw = manualInput.value.trim()
  if (!raw || busy.value) return
  stopQrPolling()
  errorText.value = ''
  statusText.value = ''
  busy.value = true
  const platform = activePlatform.value

  try {
    if (platform === 'netease') {
      const cleaned = raw.replace(/^cookie:\s*/i, '').replace(/[\r\n]/g, '').trim()
      if (!cleaned) throw new Error(bi('Cookie 不能为空', 'Cookie cannot be empty'))
      setUserNeteaseCookie(cleaned)
      syncStoredCookies()
      manualInput.value = ''
      statusText.value = bi('网易云个人 Cookie 已保存（仅存于当前浏览器）', 'Personal NetEase Cookie saved locally')
      emit('updated', 'netease')
      scheduleAutoClose()
      return
    }

    if (platform === 'qqmusic') {
      const res = await apiPost<any>('/qqmusic/user/cookie/validate', { cookie: raw })
      setUserQqCookie(String(res?.cookie || raw))
      setUserQqSession('', null)
      syncStoredCookies()
      manualInput.value = ''
      statusText.value = bi(
        `QQ 音乐个人账号验证成功（${res?.nickname || `UIN ${res?.uin || ''}`}）`,
        `Verified personal QQ Music account (${res?.nickname || `UIN ${res?.uin || ''}`})`,
      )
      emit('updated', 'qqmusic')
      scheduleAutoClose()
      return
    }

    const res = await apiPost<any>('/bilibili/user/cookie/validate', { cookie: raw })
    setUserBilibiliCookie(String(res?.cookie || raw))
    syncStoredCookies()
    manualInput.value = ''
    statusText.value = bi(
      `B 站个人账号验证成功（${res?.uname || `UID ${res?.mid || ''}`}）`,
      `Verified personal Bilibili account (${res?.uname || `UID ${res?.mid || ''}`})`,
    )
    emit('updated', 'bilibili')
    scheduleAutoClose()
  } catch (e: any) {
    errorText.value = String(e?.message ?? e)
  } finally {
    busy.value = false
  }
}

async function refreshQqKeyNow() {
  const bundle = getUserQqSession()
  if (!bundle || refreshingKey.value) return
  refreshingKey.value = true
  errorText.value = ''
  statusText.value = ''
  try {
    const res = await apiPost<any>('/qqmusic/user/refresh', { session_bundle: bundle })
    if (res?.ok && res?.cookie) {
      setUserQqCookie(String(res.cookie))
      setUserQqSession(String(res.session_bundle || bundle), res.expires_at ?? null)
      syncStoredCookies()
      statusText.value = bi('QQ 音乐个人 Key 续期成功', 'Personal QQ Music key renewed')
      emit('updated', 'qqmusic')
    } else if (res?.status === 'reauth_required') {
      clearUserQqCookie()
      void clearPlatformCache(currentPlatformCacheKey('qqmusic'))
      syncStoredCookies()
      errorText.value = String(res?.message || bi('授权已失效，请重新扫码登录', 'Authorization expired, please re-scan QR'))
      emit('updated', 'qqmusic')
    } else {
      errorText.value = String(res?.message || bi('暂无法续期，请稍后再试', 'Unable to renew right now'))
    }
  } catch (e: any) {
    errorText.value = String(e?.message ?? e)
  } finally {
    refreshingKey.value = false
  }
}

function logoutCurrent() {
  stopQrPolling()
  errorText.value = ''
  const platform = activePlatform.value
  if (platform === 'qqmusic') {
    clearUserQqCookie()
    void clearPlatformCache(currentPlatformCacheKey('qqmusic'))
  } else if (platform === 'bilibili') {
    clearUserBilibiliCookie()
    void clearPlatformCache(currentPlatformCacheKey('bilibili', 'self'))
  } else {
    clearUserNeteaseCookie()
    void clearLikesCache(currentLikesCacheKey())
  }
  syncStoredCookies()
  statusText.value = bi('已退出当前浏览器的个人账号（不影响服务器后台共用账号）', 'Signed out of browser-local personal account')
  emit('updated', platform)
}

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      syncStoredCookies()
      if (props.initialPlatform && availableTabs.value.some((t) => t.id === props.initialPlatform)) {
        activePlatform.value = props.initialPlatform
      } else if (availableTabs.value.length > 0 && !availableTabs.value.some((t) => t.id === activePlatform.value)) {
        activePlatform.value = availableTabs.value[0].id
      }
      manualInput.value = ''
      statusText.value = ''
      errorText.value = ''
    } else {
      stopQrPolling()
    }
  },
)

onUnmounted(() => {
  stopQrPolling()
})
</script>

<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="fixed inset-0 z-[80] flex items-center justify-center bg-black/45 backdrop-blur-sm p-4"
      role="dialog"
      aria-modal="true"
      :aria-label="bi('个人收藏账号登录', 'Personal Account Login')"
      @click.self="handleClose"
    >
      <div class="theme-floating-panel w-full max-w-xl rounded-2xl border border-gray-200 bg-white shadow-2xl overflow-hidden animate-scale-in">
        <!-- Header -->
        <div class="flex items-center justify-between gap-3 px-5 py-4 border-b border-gray-100">
          <div class="min-w-0">
            <h2 class="text-base font-bold text-gray-900 flex items-center gap-2">
              <ShieldCheck :size="18" class="text-blue-600 shrink-0" />
              {{ bi('我的个人账号（浏览器独立登录）', 'Personal Accounts (Browser-Local)') }}
            </h2>
            <p class="text-xs text-gray-500 mt-0.5">
              {{ bi('仅保存在当前浏览器用于查看你自己的喜欢/歌单/收藏夹，与服务器共用播歌账号完全隔离。', 'Stored only in this browser for your personal likes & folders—completely isolated from the shared server playback account.') }}
            </p>
          </div>
          <button
            type="button"
            class="p-1.5 rounded-lg text-gray-400 hover:text-gray-700 hover:bg-gray-100 transition-colors shrink-0"
            :aria-label="bi('关闭', 'Close')"
            @click="handleClose"
          >
            <X :size="18" />
          </button>
        </div>

        <!-- Platform Tabs -->
        <div class="px-5 pt-4">
          <div class="theme-filter-group inline-flex w-full rounded-xl p-1">
            <button
              v-for="tab in availableTabs"
              :key="tab.id"
              type="button"
              class="flex-1 inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition-all"
              :class="activePlatform === tab.id ? 'theme-filter-tab-active' : 'theme-filter-tab'"
              @click="switchPlatform(tab.id)"
            >
              <Disc3 v-if="tab.id === 'netease'" :size="13" />
              <Music v-else-if="tab.id === 'qqmusic'" :size="13" />
              <Tv v-else :size="13" />
              <span>{{ tab.label }}</span>
              <span
                class="w-1.5 h-1.5 rounded-full"
                :class="(tab.id === 'netease' ? neteaseCookie : tab.id === 'qqmusic' ? qqCookie : biliCookie) ? 'bg-green-500' : 'bg-gray-300'"
              />
            </button>
          </div>
        </div>

        <!-- Body -->
        <div class="p-5 space-y-4 max-h-[75vh] overflow-y-auto scrollbar-thin">
          <div v-if="statusText" class="rounded-xl border border-green-200 bg-green-50 px-3.5 py-2.5 text-xs text-green-700 flex items-center gap-2">
            <CheckCircle2 :size="15" class="shrink-0" />
            <span>{{ statusText }}</span>
          </div>
          <div v-if="errorText" class="rounded-xl border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700 flex items-center gap-2">
            <AlertCircle :size="15" class="shrink-0" />
            <span>{{ errorText }}</span>
          </div>

          <!-- Current Status & QR Action -->
          <div class="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-gray-200 bg-gray-50/70 px-4 py-3">
            <div class="flex items-center gap-2 text-sm">
              <span
                class="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold border"
                :class="currentCookie ? 'bg-green-50 text-green-700 border-green-200' : 'bg-white text-gray-600 border-gray-200'"
              >
                {{ currentCookie ? bi('已登录个人账号', 'Signed In') : bi('未登录', 'Not Signed In') }}
              </span>
              <span v-if="currentCookie" class="text-xs text-gray-500 font-mono truncate max-w-[180px]">
                {{ currentCookie.slice(0, 24) }}...
              </span>
            </div>

            <div class="flex items-center gap-2">
              <button
                v-if="activePlatform === 'qqmusic' && qqHasRenewal"
                type="button"
                class="btn-secondary text-xs py-1.5 px-2.5"
                :disabled="refreshingKey || busy"
                @click="refreshQqKeyNow"
              >
                <RefreshCw :size="13" :class="{ 'animate-spin': refreshingKey }" />
                {{ bi('续 Key', 'Renew') }}
              </button>
              <button
                type="button"
                class="btn-primary text-xs py-1.5 px-3"
                :disabled="busy"
                @click="startQrLogin"
              >
                <Loader2 v-if="busy && !qrImg" :size="14" class="animate-spin" />
                <QrCode v-else :size="14" />
                {{ currentCookie ? bi('重新扫码', 'Re-scan QR') : bi('扫码登录', 'QR Login') }}
              </button>
              <button
                v-if="currentCookie"
                type="button"
                class="btn-secondary text-xs py-1.5 px-3 text-red-600 hover:bg-red-50 hover:border-red-200"
                @click="logoutCurrent"
              >
                <LogOut :size="14" />
                {{ bi('退出', 'Sign Out') }}
              </button>
            </div>
          </div>

          <!-- QQ Music Key Auto-Renewal Hint -->
          <div
            v-if="activePlatform === 'qqmusic' && qqCookie"
            class="rounded-xl px-3.5 py-2 text-xs flex items-center justify-between gap-2 border"
            :class="qqHasRenewal ? 'bg-emerald-50/70 border-emerald-200 text-emerald-800' : 'bg-amber-50/70 border-amber-200 text-amber-800'"
          >
            <span v-if="qqHasRenewal">
              {{ bi('已启用个人自动续 Key（凭据加密存在本地，服务器不存个人账号）', 'Personal key auto-renewal enabled (encrypted locally; server stores nothing)') }}
              <span v-if="qqExpiresAt" class="opacity-80"> · {{ formatExpiryLabel(qqExpiresAt) }}</span>
            </span>
            <span v-else>
              {{ bi('当前为手动 Cookie（QQ 音乐 Key 约 1–3 天过期且无法自动续期，建议改用上方扫码登录）', 'Manual Cookie does not support auto-renewal (QQ Music keys expire in ~1–3d; QR login enables auto-renewal)') }}
            </span>
          </div>

          <!-- QR Display -->
          <div
            v-if="qrImg"
            class="flex flex-col items-center gap-3 rounded-2xl border border-gray-200 bg-white p-5 shadow-sm"
          >
            <img :src="qrImg" alt="login qr" class="w-44 h-44 object-contain rounded-lg border border-gray-100 bg-white p-1" />
            <div class="text-xs font-medium text-gray-700 flex items-center gap-1.5">
              <Smartphone :size="14" />
              <span>{{ qrScanGuide }}</span>
            </div>
            <div v-if="qrHint" class="text-xs text-blue-600 font-medium">{{ qrHint }}</div>
          </div>

          <!-- Manual Cookie Input -->
          <div class="pt-2 border-t border-gray-100 space-y-2">
            <label class="text-xs font-semibold text-gray-700 flex items-center gap-1.5">
              <Terminal :size="14" class="text-gray-400" />
              {{ bi('或手动粘贴个人 Cookie', 'Or paste your personal Cookie manually') }}
            </label>
            <div class="flex flex-col sm:flex-row gap-2">
              <input
                v-model="manualInput"
                type="password"
                autocomplete="off"
                :placeholder="manualPlaceholder"
                class="flex-1 px-3 py-2 bg-gray-100 border border-transparent focus:bg-white focus:border-blue-500 rounded-lg text-xs font-mono outline-none transition-all"
                @keyup.enter="saveManualCookie"
              />
              <button
                type="button"
                class="btn-secondary text-xs py-2 px-3.5 shrink-0 justify-center"
                :disabled="busy || !manualInput.trim()"
                @click="saveManualCookie"
              >
                {{ bi('验证并保存', 'Verify & Save') }}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  </Teleport>
</template>

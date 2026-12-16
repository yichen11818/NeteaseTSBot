<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowUpCircle, Check, Eye, EyeOff, Image as ImageIcon, KeyRound, LogOut, Radio, RefreshCw, Rocket, Save, ServerCog, Trash2, Upload, X } from 'lucide-vue-next'
import { apiDelete, apiGet, apiPost, apiPut, apiPutFile, apiUrl } from '../api'
import { logout } from '../auth'
import { loadAppBranding } from '../appConfig'
import { hostStorageKey } from '../hostRuntime'
import { serverStorageKey } from '../servers'
import FloatingToast from '../components/FloatingToast.vue'
import CookieView from './CookieView.vue'
import AudioPreferencesPanel from '../components/AudioPreferencesPanel.vue'
import ChatCommandsEditor from '../components/ChatCommandsEditor.vue'
import CacheStatusCard from '../components/CacheStatusCard.vue'
import DiagnosticsCenter from '../components/DiagnosticsCenter.vue'
import SetupWizardCard from '../components/SetupWizardCard.vue'
import BotInstancesManager from '../components/BotInstancesManager.vue'
import VersionUpdateCard, { type VersionInfoPayload } from '../components/VersionUpdateCard.vue'
import BackupRestoreCard from '../components/BackupRestoreCard.vue'
import { useI18n, SETTINGS_GROUP_EN, SETTINGS_FIELD_EN, formatSettingOption } from '../i18n'
import { DEMO_MODE } from '../demoMode'

interface SettingField {
  key: string
  group: string
  label: string
  type: 'string' | 'integer' | 'boolean' | 'secret' | 'password' | 'url' | 'select' | 'multiline'
  value: unknown
  configured: boolean
  sensitive: boolean
  restart: 'none' | 'voice' | 'backend'
  minimum: number | null
  maximum: number | null
  options: string[]
  help: string
}

interface SettingsPayload {
  fields: SettingField[]
  assets: ManagedAsset[]
  bootstrap: Record<string, unknown>
  voice_restart_requested?: boolean
  voice_config_revision?: string
  backend_restart_required?: boolean
  apply_pending?: boolean
}

interface ManagedAsset {
  key: string
  group: string
  label: string
  configured: boolean
  url: string
  version: number
  restart: 'none' | 'voice'
  accept: string
  max_size_mb: number
  storage_path: string
  help: string
}

const GROUPS = [
  { id: 'teamspeak', label: 'TeamSpeak 连接', section: 'common', summary: '服务器、频道与机器人资料', description: '设置机器人要加入的语音服务器和频道，以及机器人在 TeamSpeak 中显示的昵称、头像与简介。' },
  { id: 'discord', label: 'Discord 语音', section: 'common', summary: 'Bot Token、斜杠指令、卡片与 DAVE', description: '搭配 docker-compose.discord.yml 运行独立 Discord gRPC 语音驱动（支持 DAVE 端到端加密），支持原生 /slash 斜杠指令、播放器卡片、自动离场与 !join / !leave。' },
  { id: 'bots', label: '多机器人管理', section: 'common', summary: 'Web 热增删 TS3 / TS6 / Discord 实例', description: '无需修改 Docker Compose，直接在网页新增、启动、停止、重启与删除独立机器人实例（内置于 AIO 单容器与 Windows / Linux 绿色一键包）。' },
  { id: 'diagnostics', label: '连接诊断与试音', section: 'common', summary: '一键健康检查、3 秒测试音与报告', description: '检查后端、加密密钥、Voice 服务、TeamSpeak/Discord 连接与可选网易云 API 状态，发送 3 秒测试音验证真实出声，并支持一键导出脱敏诊断报告。' },
  { id: 'maintenance', label: '备份迁移与更新', section: 'common', summary: '新版本检测、更新摘要与一键迁移包', description: '检查最新 GitHub Release 与升级摘要，一键导出/恢复单机或多机器人配置迁移包（支持 Windows 绿色包与 NAS / Docker 互迁）。' },
  { id: 'authorization', label: '音乐账号登录', section: 'common', summary: '网易云、QQ、酷狗与 B 站账号', description: '连接你的音乐平台账号，用于读取个人歌单、收藏、QQ 托管续期及账号有权限使用的音乐内容。各平台分别登录。' },
  { id: 'music_netease', label: '网易云音乐', section: 'common', summary: '服务地址与默认请求音质', description: '配置网易云 API 和新点播的默认请求音质。浏览器或外部请求明确指定音质时优先使用请求值。' },
  { id: 'music_qqmusic', label: 'QQ 音乐', section: 'common', summary: '音质与托管自动续期', description: '使用内建接口，支持 M4A / MP3 128 / MP3 320，以及扫码登录后的 24 小时自动续期。' },
  { id: 'music_kugou', label: '酷狗音乐', section: 'common', summary: '内建直连与默认音质', description: '内建酷狗直连适配器，无需外置 API 容器；支持搜索、播放、KRC 歌词解码与可选扫码登录。' },
  { id: 'music_jellyfin', label: 'Jellyfin 音乐库', section: 'common', summary: '自建媒体库、直传与电台', description: '连接自建 Jellyfin 服务器播放自有曲库，支持同步歌词、Instant Mix 电台与播放进度回传（默认关闭）。' },
  { id: 'music_universal', label: '通用音源', section: 'common', summary: 'Spotify 桥接、SponsorBlock 与本地音频', description: '配置 Spotify 链接桥接、YouTube SponsorBlock 跳段、本地音乐库目录（支持同名 .lrc 歌词）、直链 SSRF 拦截策略与 yt-dlp 限制、代理及 Cookies。' },
  { id: 'music', label: 'B 站与缓存', section: 'common', summary: '音源开关、点播时长与下载限制', description: '启用或停用 B 站音源，并配置 B 站点播时长和音频缓存大小。B 站使用内建接口，无需填写服务地址。' },
  { id: 'commands', label: '聊天指令', section: 'common', summary: '前缀、触发词别名与指令开关', description: '可视化配置 TeamSpeak 与 Discord 聊天指令前缀、自定义别名、每条指令的启停状态，并支持一键复制群公告点歌速查表。' },
  { id: 'voice_behavior', label: '语音行为', section: 'common', summary: '响度均衡、人声闪避、无人暂停与播报', description: '自动均衡跨曲目响度（EBU R128），频道内有人说话时平滑压低背景音乐，频道无人时自动暂停，并控制频道自动文字播报。' },
  { id: 'audio', label: '输出音效', section: 'common', summary: '一键预设、低音、混响与声像', description: '一键切换音效预设或微调机器人正在发送的音频效果，对所有听众实时生效。' },
  { id: 'queue_behavior', label: '队列与上传', section: 'common', summary: '保存队列、重启恢复与拖拽上传', description: '开启保存/加载队列清单、服务重启后自动恢复队列，以及网页拖拽上传本地音视频临时播歌。' },
  { id: 'radio', label: '永不断歌电台', section: 'common', summary: '队空自动接管（私人 FM / 相似 / 歌单）', description: '默认关闭。开启后，当播放队列自然放空时自动按网易云私人 FM、相似歌曲或指定兜底歌单接管续播，保持频道永不断歌。' },
  { id: 'recovery', label: '播放恢复', section: 'common', summary: '重试、暂时跳过与冷却等待', description: '音乐源暂时不可用时自动恢复。保存并应用后，新一轮恢复使用新配置；关闭自动恢复会立即取消等待，不中断正常播放。' },
  { id: 'web', label: '界面外观', section: 'common', summary: '网页名称与图标', description: '修改网页显示名称和浏览器标签页图标，用于定制自己的机器人界面。' },
  { id: 'backend', label: '服务与日志', section: 'advanced', summary: '语音服务通信与问题排查', description: '配置后端与 Voice 语音服务的通信地址、各服务日志等级和播放状态文件。连接异常或排查问题时使用。' },
  { id: 'access', label: '外部 API', section: 'advanced', summary: '供脚本与其他系统调用', description: '为外部程序调用机器人接口配置访问 Token，适合接入脚本或其他系统。多个 Token 使用逗号分隔。' },
  { id: 'serverquery', label: 'ServerQuery 兼容', section: 'advanced', summary: 'TeamSpeak 管理接口', description: '配置 TeamSpeak 的 ServerQuery 管理接口，供机器人更新头像、简介等资料时使用。通常只在需要此兼容方式时配置。' },
  { id: 'levels', label: 'TS6 等级系统', section: 'advanced', summary: '在线时长统计与自动授予服务器组', description: '通过 TeamSpeak 6 WebQuery 定时轮询在线成员并累计活跃时长，达到阈值后自动分配对应服务器组（支持受保护管理员组、排除 UID 与挂机频道过滤）。' },
] as const

const NAV_SECTIONS = [
  { id: 'common', label: '常用设置', groups: GROUPS.filter(group => group.section === 'common') },
  { id: 'advanced', label: '高级设置', groups: GROUPS.filter(group => group.section === 'advanced') },
]

const FIELD_HELP: Record<string, string> = {
  'voice.ts3_host': '填写 TeamSpeak 服务器域名或 IP，不要包含 http:// 或 https://。',
  'voice.ts3_port': 'TeamSpeak 语音连接使用的 UDP 端口，通常为 9987。',
  'voice.ts3_nickname': '机器人加入频道后显示的名称。',
  'voice.ts3_server_password': '服务器设置了加入密码时填写；已有密码留空不修改。',
  'voice.ts3_channel_id': '机器人要加入的频道 ID。与频道路径二选一；均留空时使用默认频道。',
  'voice.ts3_channel_path': '用频道名称路径指定目标频道；已填写频道 ID 时通常无需再填。',
  'voice.ts3_channel_password': '目标频道设有加入密码时填写。',
  'voice.ts3_identity_file': 'Voice 服务读取的身份文件路径。保留原文件可让机器人延续已有身份与权限。',
  'voice.ts3_identity': '直接指定 TeamSpeak 身份内容；通常保留现有身份文件即可，无需填写。',
  'voice.ts3_avatar_enabled': '开启或停用 TeamSpeak 机器人头像上传，停用后不会删除已上传的头像图片。',
  'voice.ts3_dynamic_cover_avatar': '播放时自动将当前曲目的专辑封面设为 TeamSpeak 机器人头像，停止播放后恢复静态头像（需开启机器人头像上传）。',
  'backend.ts_description_sync_enabled': '自动将当前播放曲目与队列摘要同步到 TeamSpeak 机器人客户端简介。',
  'voice.allow_direct_description': '允许通过 TeamSpeak 客户端连接直接更新机器人简介。',
  'voice.description_title': '显示在机器人 TeamSpeak 客户端简介中的标题。',
  'voice.description_intro': '显示在机器人 TeamSpeak 客户端简介中的说明文字。',
  'backend.netease_enabled': '开启或停用网易云音乐音源；停用后搜索页会隐藏网易云音乐标签。',
  'backend.netease_api_base': '填写单独部署的 NeteaseCloudMusicApi 服务地址，用于网易云搜索、歌单及播放。',
  'backend.qqmusic_enabled': '开启或停用 QQ 音乐音源；停用后搜索页会隐藏 QQ 音乐标签。',
  'backend.bilibili_enabled': '开启或停用 B 站视频音频点播音源；停用后搜索页会隐藏 B 站标签。',
  'backend.bilibili_max_duration_minutes': '限制单个 B 站点播视频的长度，避免下载过长内容。',
  'backend.bilibili_audio_cache_ttl_hours': '缓存音频保留多久，过期内容会被清理。',
  'backend.bilibili_audio_cache_max_mb': '限制 B 站音频缓存占用的磁盘空间。',
  'backend.bilibili_audio_partial_ttl_minutes': '未完成的下载保留多久，避免临时文件长期占用空间。',
  'backend.voice_grpc_addr': '后端连接 Voice 的地址。源码部署通常为 127.0.0.1:50051，Docker 部署通常为 voice-service:50051。',
  'backend.log_level': '控制后端日志详细程度。排查问题时可临时使用 DEBUG。',
  'backend.log_file': '后端日志写入的位置，用于查看请求和运行错误。',
  'web.log_level': '控制浏览器控制台中前端日志的详细程度。',
  'voice.log_level': '控制 Voice 语音服务日志的详细程度。',
  'voice.state_file': '保存播放状态的文件路径，供 Voice 恢复运行状态使用。',
  'voice.serverquery_user': 'TeamSpeak ServerQuery 管理账号，与音乐账号无关。',
  'voice.serverquery_password': '上述 ServerQuery 管理账号的密码。',
  'voice.serverquery_host': 'ServerQuery 管理接口所在服务器的域名或 IP。',
  'voice.serverquery_port': 'ServerQuery 管理端口，通常为 TCP 10011，不是语音端口 9987。',
  'voice.serverquery_sid': '需要管理的 TeamSpeak 虚拟服务器 ID。',
  'voice.serverquery_use_port': '通过语音端口定位需要管理的 TeamSpeak 虚拟服务器。',
  'voice.loudnorm_enabled': '自动统一不同歌曲与音源的播放响度（EBU R128），避免切歌时声音忽大忽小。',
  'backend.chat_announce_enabled': '开启后自动在频道文字聊天播报切歌提示、无法播放或跳过通知；关闭后不影响对用户聊天指令的直接回复。',
  'backend.bot_locale': '指定机器人在频道自动播报与默认帮助文案中优先使用的语言。',
  'voice.discord_auto_join_enabled': '机器人尚未加入语音频道时，收到点歌或入队指令自动加入发起者所在频道（手动 !join / /join 始终可用）。',
  'voice.discord_voice_status_enabled': '在 Discord 语音频道状态栏实时展示当前播放曲目（🎵 ...）。',
  'voice.discord_slash_commands_enabled': '在 Discord 服务器中注册原生 /slash 斜杠指令（如 /play、/skip、/queue），支持命令自动补全。',
  'voice.discord_embed_player_enabled': '在 Discord 文字频道中发送带封面、曲目信息与快捷控制按钮的富文本播放器卡片。',
  'voice.discord_auto_leave_seconds': '语音频道无人或空闲超过指定秒数后自动断开离开；填 0 表示关闭自动离开。',
  'backend.ytdlp_enabled': '开启或停用 yt-dlp 音源（支持 YouTube、SoundCloud 及 1000+ 站点）；停用后搜索页会隐藏对应标签。',
  'backend.direct_url_enabled': '开启或停用 HTTP(S) 音频直链与网络电台音源；停用后搜索页会隐藏对应标签。',
  'backend.local_music_enabled': '开启或停用本地音频库浏览与点播；停用后搜索页会隐藏对应标签。',
  'backend.spotify_bridge_enabled': '解析 Spotify 单曲、歌单或专辑链接元数据，并自动桥接到可用音乐平台搜索播放。',
  'backend.spotify_bridge_target': '指定 Spotify 链接桥接时优先使用的目标音源；auto 按可用性自动匹配。',
  'backend.ytdlp_sponsorblock_enabled': '借助 SponsorBlock 自动跳过 YouTube 音频中的非音乐片段（广告、片头片尾、闲聊等）。',
  'backend.ytdlp_sponsorblock_categories': '逗号分隔的 SponsorBlock 跳过分类，例如 music_offtopic,sponsor,intro,outro。',
  'backend.levels_enabled': '开启后按轮询间隔通过 TS6 WebQuery 统计成员在线时长并自动授予等级服务器组。',
  'backend.levels_webquery_url': 'TeamSpeak 6 WebQuery HTTP 接口地址，例如 http://127.0.0.1:10080。',
  'backend.levels_api_key': 'TeamSpeak 6 WebQuery 访问密钥，用于轮询在线成员与更新服务器组。',
  'backend.levels_server_id': '目标 TeamSpeak 虚拟服务器 ID，通常为 1。',
  'backend.levels_poll_seconds': '每隔多少秒轮询一次在线客户端并累计活跃时长（默认 60 秒）。',
  'backend.levels_db': '保存成员在线时长与等级记录的 SQLite 数据库文件路径。',
  'backend.levels_thresholds': 'JSON 格式，键为累计在线小时数，值为对应服务器组 ID，例如 {"10": 12, "50": 13}。',
  'backend.levels_protected_groups': '逗号分隔的受保护服务器组 ID（请包含所有管理员组，如 6），避免被等级系统改动。',
  'backend.levels_excluded_uids': '逗号分隔的 TeamSpeak 客户端 UID，这些账号不参与在线时长统计与等级分配。',
  'backend.levels_afk_channels': '逗号分隔的挂机（AFK）频道 ID，成员位于这些频道期间不计入在线时长。',
}

const COMMAND_EDITOR_MANAGED_KEYS = new Set([
  'backend.chat_command_overrides',
  'backend.chat_command_prefix',
  'backend.chat_command_require_prefix',
])

const GROUP_ALIASES: Record<string, string> = {
  setup: 'teamspeak',
  description: 'teamspeak',
  voice: 'backend',
  backup: 'maintenance',
  update: 'maintenance',
  version: 'maintenance',
}

const { isEn, bi } = useI18n()
function groupText(group: (typeof GROUPS)[number]) {
  if (!isEn.value) return group
  const en = SETTINGS_GROUP_EN[group.id]
  return en ? { ...group, ...en } : group
}
function fieldLabel(field: SettingField): string {
  if (!isEn.value) return field.label
  return SETTINGS_FIELD_EN[field.key]?.label || field.label
}
function fieldHelp(field: SettingField): string {
  if (isEn.value) {
    const enHelp = SETTINGS_FIELD_EN[field.key]?.help
    if (enHelp) return enHelp
  }
  return field.help || FIELD_HELP[field.key] || ''
}

const router = useRouter()
const route = useRoute()
const payload = ref<SettingsPayload | null>(null)
const rawRequestedGroup = String(route.query.group || '')
const requestedGroup = GROUP_ALIASES[rawRequestedGroup] || rawRequestedGroup
const activeGroup = ref(GROUPS.some((group) => group.id === requestedGroup) ? requestedGroup : 'teamspeak')
const draft = ref<Record<string, any>>({})
const revealed = ref<Record<string, boolean>>({})
const assetBusy = ref<Record<string, boolean>>({})
const WIZARD_DISMISSED_KEY = hostStorageKey(serverStorageKey('tsbot:setup-wizard-dismissed'))
function readWizardDismissed(): boolean {
  try {
    return window.localStorage.getItem(WIZARD_DISMISSED_KEY) === '1'
  } catch {
    return false
  }
}
const wizardOpen = ref(rawRequestedGroup === 'setup' || !readWizardDismissed())
function dismissWizard() {
  wizardOpen.value = false
  try {
    window.localStorage.setItem(WIZARD_DISMISSED_KEY, '1')
  } catch {
    // ignore storage errors
  }
}
function openWizard() {
  wizardOpen.value = true
  try {
    window.localStorage.removeItem(WIZARD_DISMISSED_KEY)
  } catch {
    // ignore storage errors
  }
}

const loading = ref(true)
const saving = ref(false)
const applying = ref(false)
const jellyfinTesting = ref(false)
const jellyfinTestResult = ref<{ ok: boolean; text: string } | null>(null)
const radioTesting = ref(false)
const radioTestResult = ref<{ ok: boolean; text: string } | null>(null)
const DISMISSED_UPDATE_KEY = hostStorageKey(serverStorageKey('tsbot:dismissed-update-version'))
const availableUpdateVersion = ref('')
const updateDismissed = ref(false)
const error = ref('')
const toastMessage = ref('')
const toastType = ref<'success' | 'error' | 'info'>('info')
let toastTimer: ReturnType<typeof setTimeout> | null = null
let waitGeneration = 0

const activeCategory = computed(() => GROUPS.find(group => group.id === activeGroup.value)!)
const activeFields = computed(
  () =>
    payload.value?.fields.filter(
      (field) =>
        !COMMAND_EDITOR_MANAGED_KEYS.has(field.key) &&
        (field.key === 'web.log_level' ? 'backend' : field.group) === activeGroup.value,
    ) || [],
)
const activeAssets = computed(() => payload.value?.assets.filter((asset) => asset.group === activeGroup.value) || [])
const activeNeedsVoiceRestart = computed(() => (
  activeFields.value.some((field) => field.restart === 'voice')
  || activeAssets.value.some((asset) => asset.restart === 'voice')
))

function hydrate(result: SettingsPayload) {
  payload.value = result
  const next: Record<string, any> = {}
  for (const field of result.fields) {
    next[field.key] = field.sensitive ? '' : field.value
  }
  draft.value = next
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    hydrate(await apiGet<SettingsPayload>('/admin/settings'))
  } catch (e: any) {
    error.value = String(e?.message || e)
    showToast(error.value, 'error', 8000)
  } finally {
    loading.value = false
  }
}

async function refreshSettingsSilently() {
  try {
    hydrate(await apiGet<SettingsPayload>('/admin/settings'))
  } catch {
    // Keep existing draft on transient refresh error.
  }
}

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

function delay(milliseconds: number) {
  return new Promise((resolve) => setTimeout(resolve, milliseconds))
}

async function waitForVoiceRevision(revision: string, timeoutMs = 60000) {
  const generation = ++waitGeneration
  const deadline = Date.now() + timeoutMs
  while (Date.now() < deadline && generation === waitGeneration) {
    try {
      const status = await apiGet<{ voice_connected?: boolean; voice_config_revision?: string }>('/voice/status')
      if (status.voice_connected && status.voice_config_revision === revision) return
    } catch {
      // A short connection failure is expected while Voice is restarting.
    }
    await delay(1000)
  }
  if (generation !== waitGeneration) throw new Error('等待已取消')
  throw new Error('Voice 未在 60 秒内恢复，请检查 Voice 服务日志')
}

async function persistSettings(apply: boolean) {
  if (apply) applying.value = true
  else saving.value = true
  error.value = ''
  try {
    const valuesToSave: Record<string, any> = {}
    for (const [key, val] of Object.entries(draft.value)) {
      if (!COMMAND_EDITOR_MANAGED_KEYS.has(key)) {
        valuesToSave[key] = val
      }
    }
    const result = await apiPut<SettingsPayload>('/admin/settings', { values: valuesToSave, apply })
    hydrate(result)
    if (!apply) {
      showToast('配置已保存', 'success')
      return
    }

    await loadAppBranding()
    if (result.voice_restart_requested && result.voice_config_revision) {
      showToast('正在等待 Voice 重启', 'info', 0)
      await waitForVoiceRevision(result.voice_config_revision)
      showToast('已重启成功', 'success')
    } else if (result.backend_restart_required) {
      showToast('配置已应用，后端服务将在下次启动时使用新配置', 'success', 6500)
    } else {
      showToast('配置已应用', 'success')
    }
  } catch (e: any) {
    error.value = String(e?.message || e)
    showToast(error.value, 'error', 8000)
  } finally {
    if (apply) applying.value = false
    else saving.value = false
  }
}

async function saveConfig() {
  await persistSettings(false)
}

async function applyConfig() {
  await persistSettings(true)
}

function assetPreviewUrl(asset: ManagedAsset): string {
  if (!asset.url) return ''
  return `${apiUrl(asset.url)}?v=${asset.version}`
}

async function uploadAsset(asset: ManagedAsset, event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  assetBusy.value[asset.key] = true
  error.value = ''
  try {
    const result = await apiPutFile<{ voice_restart_requested?: boolean; voice_config_revision?: string }>(`/admin/assets/${asset.key}`, file)
    await load()
    if (asset.key === 'web-app-icon') await loadAppBranding()
    if (result.voice_restart_requested && result.voice_config_revision) {
      showToast('正在等待 Voice 重启', 'info', 0)
      await waitForVoiceRevision(result.voice_config_revision)
      showToast('已重启成功', 'success')
    } else {
      showToast('图片已上传并生效', 'success')
    }
  } catch (e: any) {
    error.value = String(e?.message || e)
    showToast(error.value, 'error', 8000)
  } finally {
    assetBusy.value[asset.key] = false
  }
}

async function clearAsset(asset: ManagedAsset) {
  assetBusy.value[asset.key] = true
  error.value = ''
  try {
    const result = await apiDelete<{ voice_restart_requested?: boolean; voice_config_revision?: string }>(`/admin/assets/${asset.key}`)
    await load()
    if (asset.key === 'web-app-icon') await loadAppBranding()
    if (result.voice_restart_requested && result.voice_config_revision) {
      showToast('正在等待 Voice 重启', 'info', 0)
      await waitForVoiceRevision(result.voice_config_revision)
      showToast('已重启成功', 'success')
    } else {
      showToast('图片已清除', 'success')
    }
  } catch (e: any) {
    error.value = String(e?.message || e)
    showToast(error.value, 'error', 8000)
  } finally {
    assetBusy.value[asset.key] = false
  }
}

function clearSecret(field: SettingField) {
  draft.value[field.key] = null
  field.configured = false
}

function selectGroup(group: string) {
  activeGroup.value = group
  error.value = ''
  jellyfinTestResult.value = null
}

async function testJellyfinConnection() {
  jellyfinTesting.value = true
  jellyfinTestResult.value = null
  try {
    const res = await apiPost<any>('/admin/jellyfin/test', {
      server_url: String(draft.value['backend.jellyfin_url'] || ''),
      auth_mode: String(draft.value['backend.jellyfin_auth_mode'] || 'apikey'),
      api_key: String(draft.value['backend.jellyfin_api_key'] || ''),
      user_id: String(draft.value['backend.jellyfin_user_id'] || ''),
      username: String(draft.value['backend.jellyfin_username'] || ''),
      password: String(draft.value['backend.jellyfin_password'] || ''),
      quality: String(draft.value['backend.jellyfin_quality'] || 'direct'),
    })
    if (res?.ok) {
      const text = bi(
        `连接成功：${res.server_name || 'Jellyfin'}${res.version ? ` (v${res.version})` : ''}`,
        `Connected: ${res.server_name || 'Jellyfin'}${res.version ? ` (v${res.version})` : ''}`,
      )
      jellyfinTestResult.value = { ok: true, text }
      showToast(text, 'success')
    } else {
      const text = String(res?.error || bi('连接失败', 'Connection failed'))
      jellyfinTestResult.value = { ok: false, text }
      showToast(text, 'error', 6000)
    }
  } catch (e: any) {
    const text = String(e?.message || e)
    jellyfinTestResult.value = { ok: false, text }
    showToast(text, 'error', 6000)
  } finally {
    jellyfinTesting.value = false
  }
}

async function testRadioAutoplay() {
  radioTesting.value = true
  radioTestResult.value = null
  try {
    const res = await apiPost<any>('/admin/radio/test', {})
    if (res?.ok) {
      const label = [res.title, res.artist].filter(Boolean).join(' - ')
      const text = bi(
        `电台试播成功（${res.source_mode || 'radio'}）：${label}`,
        `Radio test started (${res.source_mode || 'radio'}): ${label}`,
      )
      radioTestResult.value = { ok: true, text }
      showToast(text, 'success')
    } else {
      const text = bi('电台未能选出可播放曲目', 'Radio could not pick a playable track')
      radioTestResult.value = { ok: false, text }
      showToast(text, 'error', 6000)
    }
  } catch (e: any) {
    const text = String(e?.message || e)
    radioTestResult.value = { ok: false, text }
    showToast(text, 'error', 6000)
  } finally {
    radioTesting.value = false
  }
}

function handleVersionLoaded(info: VersionInfoPayload) {
  if (info?.update_available && info.latest_version) {
    let dismissed = ''
    try {
      dismissed = window.localStorage.getItem(DISMISSED_UPDATE_KEY) || ''
    } catch {
      dismissed = ''
    }
    availableUpdateVersion.value = info.latest_version
    updateDismissed.value = dismissed === info.latest_version
  } else {
    availableUpdateVersion.value = ''
    updateDismissed.value = false
  }
}

function dismissUpdatePill() {
  updateDismissed.value = true
  try {
    if (availableUpdateVersion.value) {
      window.localStorage.setItem(DISMISSED_UPDATE_KEY, availableUpdateVersion.value)
    }
  } catch {
    // ignore storage errors
  }
}

async function checkUpdateSilently() {
  try {
    const info = await apiGet<VersionInfoPayload>('/admin/version')
    handleVersionLoaded(info)
  } catch {
    // Non-fatal background check.
  }
}

async function handleBackupRestored(ev: { reloginRequired: boolean }) {
  await refreshSettingsSilently()
  await loadAppBranding().catch(() => {})
  if (ev.reloginRequired && !DEMO_MODE) {
    showToast(
      bi('已恢复源机器数据与凭据，如后续请求提示未登录请重新登录。', 'Restored source data & credentials. Please sign in again if prompted.'),
      'info',
      6000,
    )
  }
}

async function signOut() {
  await logout()
  await router.replace('/login')
}

onMounted(() => {
  load()
  checkUpdateSilently()
})
onBeforeUnmount(() => {
  waitGeneration += 1
  if (toastTimer) clearTimeout(toastTimer)
})
</script>

<template>
  <div class="theme-settings-shell h-full flex flex-col bg-gray-50">
    <header class="theme-settings-header bg-white border-b border-gray-200 px-4 md:px-7 py-3 flex flex-wrap items-center justify-between gap-3">
      <div class="min-w-0">
        <h1 class="text-xl font-bold text-gray-900 flex items-center gap-2">
          <ServerCog :size="22" class="text-blue-600" />
          {{ bi('设置', 'Settings') }}
        </h1>
        <p class="text-sm text-gray-500 mt-1">{{ bi('按用途管理机器人、音乐账号和运行参数', 'Manage voice drivers, music sources, and runtime configuration') }}</p>
      </div>
      <div class="ml-auto flex flex-wrap items-center justify-end gap-2">
        <div
          v-if="availableUpdateVersion && !updateDismissed"
          class="inline-flex items-center gap-1 rounded-full border border-blue-200 bg-blue-50 pl-2.5 pr-1 py-1 text-xs font-medium text-blue-700"
        >
          <button
            type="button"
            class="inline-flex items-center gap-1 hover:underline"
            @click="selectGroup('maintenance')"
          >
            <ArrowUpCircle :size="14" />
            {{ bi(`发现新版本 v${availableUpdateVersion}`, `Update v${availableUpdateVersion}`) }}
          </button>
          <button
            type="button"
            class="rounded-full p-0.5 text-blue-500 hover:bg-blue-100 hover:text-blue-800"
            :title="bi('忽略此版本提示', 'Dismiss for this version')"
            @click="dismissUpdatePill"
          >
            <X :size="12" />
          </button>
        </div>
        <button
          v-if="!wizardOpen"
          class="btn-secondary settings-header-action"
          type="button"
          @click="openWizard"
        >
          <Rocket :size="16" />
          {{ bi('新手向导', 'Setup Wizard') }}
        </button>
        <template v-if="activeGroup !== 'authorization' && activeGroup !== 'commands' && activeGroup !== 'diagnostics' && activeGroup !== 'bots' && activeGroup !== 'maintenance'">
          <button class="btn-secondary settings-header-action" type="button" :disabled="loading || saving || applying" @click="saveConfig">
            <Save :size="17" />
            {{ saving ? bi('正在保存', 'Saving...') : bi('保存配置', 'Save Draft') }}
          </button>
          <button class="btn-primary settings-header-action" type="button" :disabled="loading || saving || applying" @click="applyConfig">
            <RefreshCw :size="17" :class="applying ? 'animate-spin' : ''" />
            {{ applying ? bi('正在应用', 'Applying...') : bi('应用配置', 'Apply Config') }}
          </button>
        </template>
        <RouterLink v-if="!DEMO_MODE" to="/change-password" class="p-2 text-gray-500 hover:text-blue-600" :title="bi('修改管理员密码', 'Change admin password')">
          <KeyRound :size="19" />
        </RouterLink>
        <button v-if="!DEMO_MODE" class="p-2 text-gray-500 hover:text-red-600" :title="bi('退出管理员登录', 'Sign out')" @click="signOut">
          <LogOut :size="19" />
        </button>
      </div>
    </header>

    <div class="flex-1 min-h-0 flex flex-col md:flex-row">
      <nav class="theme-settings-nav bg-white border-b md:border-b-0 md:border-r border-gray-200 md:w-56 p-3 overflow-x-auto md:overflow-y-auto flex md:block gap-1">
        <div v-for="section in NAV_SECTIONS" :key="section.id" class="contents md:block md:mb-4">
          <p class="hidden md:block px-3 pt-2 pb-2 text-xs font-semibold text-gray-400">{{ section.id === 'common' ? bi('常用设置', 'General') : bi('高级设置', 'Advanced') }}</p>
          <button
            v-for="group in section.groups"
            :key="group.id"
            type="button"
            :aria-current="activeGroup === group.id ? 'page' : undefined"
            :class="['whitespace-nowrap w-auto md:w-full text-left px-3 py-2.5 rounded-md text-sm font-medium transition-colors', activeGroup === group.id ? 'bg-blue-50 text-blue-700' : 'text-gray-600 hover:bg-gray-100']"
            @click="selectGroup(group.id)"
          >
            <span class="block">{{ groupText(group).label }}</span>
            <span class="hidden md:block mt-1 text-xs font-normal opacity-70">{{ groupText(group).summary }}</span>
          </button>
        </div>
      </nav>

      <main class="theme-settings-workspace flex-1 overflow-y-auto px-4 md:px-8 py-6 pb-8">
        <div class="max-w-3xl mx-auto">
          <div v-if="loading" class="py-20 text-center text-gray-500">{{ bi('正在加载配置...', 'Loading settings...') }}</div>
          <template v-else-if="payload">
            <SetupWizardCard
              v-if="wizardOpen"
              :draft="draft"
              :applying="applying"
              :demo-mode="DEMO_MODE"
              @apply="applyConfig"
              @dismiss="dismissWizard"
              @select-group="selectGroup"
              @notify="showToast($event.message, $event.type)"
            />

            <div class="flex flex-wrap items-center justify-between gap-2 mb-2">
              <h2 class="text-lg font-semibold text-gray-900">{{ groupText(activeCategory).label }}</h2>
              <span v-if="activeNeedsVoiceRestart" class="theme-settings-restart text-xs px-2 py-1 rounded bg-amber-50 text-amber-700 border border-amber-200">{{ bi('应用时自动重启 Voice', 'Auto-restarts Voice on apply') }}</span>
            </div>
            <p class="mb-6 text-sm leading-6 text-gray-500">{{ groupText(activeCategory).description }}</p>

            <DiagnosticsCenter
              v-if="activeGroup === 'diagnostics'"
              @select-group="selectGroup"
              @notify="showToast($event.message, $event.type)"
            />
            <div v-else-if="activeGroup === 'maintenance'" class="space-y-6">
              <VersionUpdateCard
                @version-loaded="handleVersionLoaded"
                @notify="showToast($event.message, $event.type)"
              />
              <BackupRestoreCard
                @restored="handleBackupRestored"
                @notify="showToast($event.message, $event.type)"
              />
            </div>
            <BotInstancesManager v-else-if="activeGroup === 'bots'" />
            <p v-else-if="DEMO_MODE && activeGroup === 'authorization'" class="text-sm text-gray-500">{{ bi('在线体验不提供账号登录，也不接收 Cookie、Token 或密码。部署后可在这里管理音乐平台授权。', 'Account login and credential uploads are disabled in Demo mode. Self-host to configure music accounts.') }}</p>
            <CookieView v-else-if="activeGroup === 'authorization'" embedded />
            <ChatCommandsEditor v-else-if="activeGroup === 'commands'" @saved="refreshSettingsSilently" />
            <AudioPreferencesPanel v-else-if="activeGroup === 'audio'" />

            <CacheStatusCard v-if="activeGroup === 'backend' || activeGroup === 'music'" class="mb-6" />

            <section v-if="activeAssets.length" class="theme-settings-panel bg-white border border-gray-200 rounded-lg divide-y divide-gray-100 mb-6">
              <div v-for="asset in activeAssets" :key="asset.key" class="p-4 md:p-5 grid md:grid-cols-[240px_minmax(0,1fr)] gap-3 md:gap-6 items-center">
                <div>
                  <div class="text-sm font-medium text-gray-800">{{ asset.label }}</div>
                  <p class="text-xs text-gray-500 mt-1">{{ asset.help }}</p>
                  <p class="text-xs text-gray-400 mt-1 font-mono break-all">{{ asset.storage_path }}</p>
                </div>
                <div class="flex flex-wrap items-center gap-3 min-w-0">
                  <div class="w-14 h-14 flex-shrink-0 border border-gray-200 rounded-md bg-gray-50 overflow-hidden flex items-center justify-center text-gray-400">
                    <img v-if="asset.configured" :src="assetPreviewUrl(asset)" :alt="asset.label" class="w-full h-full object-contain" />
                    <ImageIcon v-else :size="22" />
                  </div>
                  <div class="min-w-0 flex-1">
                    <div class="text-sm text-gray-700">{{ asset.configured ? '已上传' : '尚未上传' }}</div>
                    <div class="text-xs text-gray-500 mt-1">PNG、JPEG、WebP、GIF，最大 {{ asset.max_size_mb }} MiB</div>
                  </div>
                  <div class="flex items-center gap-2">
                    <label :class="['btn-secondary cursor-pointer', assetBusy[asset.key] ? 'opacity-50 pointer-events-none' : '']">
                      <Upload :size="17" />
                      {{ asset.configured ? '更换' : '上传' }}
                      <input type="file" class="sr-only" :accept="asset.accept" :disabled="assetBusy[asset.key]" @change="uploadAsset(asset, $event)" />
                    </label>
                    <button v-if="asset.configured" type="button" class="p-2 text-gray-500 hover:text-red-600" :disabled="assetBusy[asset.key]" title="清除图片" @click="clearAsset(asset)">
                      <Trash2 :size="18" />
                    </button>
                  </div>
                </div>
              </div>
            </section>

            <section v-if="activeFields.length" class="theme-settings-panel bg-white border border-gray-200 rounded-lg divide-y divide-gray-100">
              <div v-for="field in activeFields" :key="field.key" class="p-4 md:p-5 grid md:grid-cols-[240px_minmax(0,1fr)] gap-2 md:gap-6 items-center">
                <div>
                  <label :for="field.key" class="text-sm font-medium text-gray-800">{{ fieldLabel(field) }}</label>
                  <p v-if="fieldHelp(field)" class="text-xs leading-5 text-gray-500 mt-1">{{ fieldHelp(field) }}</p>
                  <p v-if="field.sensitive && field.configured" class="text-xs text-green-600 mt-1 flex items-center gap-1"><Check :size="12" /> {{ bi('已配置', 'Configured') }}</p>
                </div>

                <label v-if="field.type === 'boolean'" class="inline-flex items-center gap-3 cursor-pointer">
                  <input v-model="draft[field.key]" type="checkbox" class="w-4 h-4 accent-blue-600" />
                  <span class="text-sm text-gray-600">{{ draft[field.key] ? bi('启用', 'Enabled') : bi('停用', 'Disabled') }}</span>
                </label>

                <select v-else-if="field.type === 'select'" :id="field.key" v-model="draft[field.key]" class="input-field w-full">
                  <option v-for="option in field.options" :key="option" :value="option">{{ formatSettingOption(field.key, option) }}</option>
                </select>

                <textarea
                  v-else-if="field.type === 'multiline'"
                  :id="field.key"
                  v-model="draft[field.key]"
                  rows="4"
                  :class="['input-field w-full resize-y', field.key === 'backend.levels_thresholds' ? 'font-mono text-sm' : '']"
                />

                <div v-else-if="field.sensitive" class="flex gap-2 min-w-0">
                  <div class="relative flex-1 min-w-0">
                    <input
                      :id="field.key"
                      v-model="draft[field.key]"
                      :type="revealed[field.key] ? 'text' : 'password'"
                      :placeholder="field.configured ? bi('留空表示保持当前值', 'Leave blank to keep current value') : bi('尚未配置', 'Not configured')"
                      autocomplete="new-password"
                      :disabled="DEMO_MODE"
                      class="input-field w-full pr-10 font-mono text-sm"
                    />
                    <button type="button" class="absolute right-2.5 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-700" :title="revealed[field.key] ? bi('隐藏', 'Hide') : bi('显示', 'Show')" @click="revealed[field.key] = !revealed[field.key]">
                      <EyeOff v-if="revealed[field.key]" :size="17" />
                      <Eye v-else :size="17" />
                    </button>
                  </div>
                  <button v-if="field.configured" type="button" class="px-3 text-sm text-red-600 hover:bg-red-50 rounded-md" @click="clearSecret(field)">{{ bi('清除', 'Clear') }}</button>
                </div>

                <input
                  v-else
                  :id="field.key"
                  v-model="draft[field.key]"
                  :type="field.type === 'integer' ? 'number' : field.type === 'url' ? 'url' : 'text'"
                  :min="field.minimum ?? undefined"
                  :max="field.maximum ?? undefined"
                  class="input-field w-full"
                />
              </div>
            </section>

            <section v-if="activeGroup === 'radio'" class="mt-4 rounded-lg border border-gray-200 bg-white p-4 space-y-3">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="text-xs text-gray-600 leading-5">
                  {{ bi('提示：修改上述开关或兜底歌单后请先点击右上角「应用配置」，再点击右侧按钮立即验证电台选歌与播放。', 'Tip: Click "Apply Config" above after editing radio settings, then test picking & playing a track below.') }}
                </div>
                <button
                  type="button"
                  class="btn-secondary text-xs shrink-0"
                  :disabled="radioTesting"
                  @click="testRadioAutoplay"
                >
                  <Radio :size="14" :class="{ 'animate-pulse': radioTesting }" />
                  {{ radioTesting ? bi('正在挑选并播放...', 'Picking track...') : bi('立即试播一首电台推荐', 'Test Radio Pick Now') }}
                </button>
              </div>
              <div
                v-if="radioTestResult"
                :class="['text-xs font-medium', radioTestResult.ok ? 'text-emerald-600' : 'text-red-600']"
              >
                {{ radioTestResult.text }}
              </div>
            </section>

            <section v-if="activeGroup === 'music_jellyfin' && !DEMO_MODE" class="mt-4 flex flex-wrap items-center gap-3">
              <button
                type="button"
                class="btn-secondary text-sm"
                :disabled="jellyfinTesting"
                @click="testJellyfinConnection"
              >
                <RefreshCw :size="15" :class="{ 'animate-spin': jellyfinTesting }" />
                {{ jellyfinTesting ? bi('测试连接中...', 'Testing...') : bi('测试 Jellyfin 连接', 'Test Jellyfin Connection') }}
              </button>
              <span
                v-if="jellyfinTestResult"
                :class="['text-xs font-medium', jellyfinTestResult.ok ? 'text-green-600' : 'text-red-600']"
              >
                {{ jellyfinTestResult.text }}
              </span>
            </section>

            <section v-if="activeGroup === 'backend'" class="mt-6 border-t border-gray-200 pt-5">
              <h3 class="text-sm font-semibold text-gray-800 mb-3">{{ bi('启动配置（只读）', 'Bootstrap Configuration (Read-Only)') }}</h3>
              <dl class="grid sm:grid-cols-2 gap-x-6 gap-y-3 text-sm">
                <div v-for="(value, key) in payload.bootstrap" :key="key" class="min-w-0">
                  <dt class="text-gray-500">{{ key }}</dt>
                  <dd class="text-gray-800 font-mono break-all mt-0.5">{{ value }}</dd>
                </div>
              </dl>
            </section>

          </template>
          <p v-if="error && !payload" class="text-red-600">{{ error }}</p>
        </div>
      </main>
    </div>
    <FloatingToast :message="toastMessage" :type="toastType" @close="closeToast" />
  </div>
</template>

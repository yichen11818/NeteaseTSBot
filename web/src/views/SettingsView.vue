<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Activity,
  AlertCircle,
  Archive,
  ArrowRight,
  ArrowUpCircle,
  Award,
  Bot,
  Cpu,
  Disc3,
  Globe,
  Headphones,
  Image as ImageIcon,
  KeyRound,
  Library,
  ListMusic,
  LogOut,
  MessageSquare,
  Mic,
  Music2,
  Palette,
  Radio,
  RefreshCw,
  Rocket,
  RotateCcw,
  Save,
  Search,
  ServerCog,
  Shield,
  Sliders,
  Terminal,
  Trash2,
  Tv,
  Undo2,
  Upload,
  X,
} from 'lucide-vue-next'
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
import SettingsFieldRow, { type SettingFieldItem } from '../components/SettingsFieldRow.vue'
import { getSettingsFieldText, getSettingsGroupText, useI18n } from '../i18n'
import { DEMO_MODE } from '../demoMode'

interface SettingsPayload {
  fields: SettingFieldItem[]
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

type NavSectionId = 'connection' | 'sources' | 'playback' | 'system' | 'advanced'

const GROUPS = [
  { id: 'teamspeak', icon: Headphones, label: 'TeamSpeak 连接', section: 'connection' as NavSectionId, summary: '服务器、频道与机器人资料', description: '设置机器人要加入的语音服务器和频道，以及机器人在 TeamSpeak 中显示的昵称、头像与简介。' },
  { id: 'discord', icon: MessageSquare, label: 'Discord 语音', section: 'connection' as NavSectionId, summary: 'Bot Token、斜杠指令与 DAVE', description: '搭配 docker-compose.discord.yml 运行独立 Discord gRPC 语音驱动（支持 DAVE 端到端加密），支持原生 /slash 斜杠指令、播放器卡片、自动离场与 !join / !leave。' },
  { id: 'bots', icon: Bot, label: '多机器人管理', section: 'connection' as NavSectionId, summary: 'Web 热增删多实例', description: '无需修改 Docker Compose，直接在网页新增、启动、停止、重启与删除独立机器人实例（内置于 AIO 单容器与 Windows / Linux 绿色一键包）。' },
  { id: 'diagnostics', icon: Activity, label: '连接诊断与试音', section: 'connection' as NavSectionId, summary: '健康检查、3 秒试音与报告', description: '检查后端、加密密钥、Voice 服务、TeamSpeak/Discord 连接与可选网易云 API 状态，发送 3 秒测试音验证真实出声，并支持一键导出脱敏诊断报告。' },

  { id: 'authorization', icon: KeyRound, label: '音乐账号登录', section: 'sources' as NavSectionId, summary: '网易云、QQ、酷狗与 B 站', description: '连接你的音乐平台账号，用于读取个人歌单、收藏、QQ 托管续期及账号有权限使用的音乐内容。各平台分别登录。' },
  { id: 'music_netease', icon: Music2, label: '网易云音乐', section: 'sources' as NavSectionId, summary: 'API 地址、音质与解灰', description: '配置网易云 API 和新点播的默认请求音质。浏览器或外部请求明确指定音质时优先使用请求值。' },
  { id: 'music_qqmusic', icon: Disc3, label: 'QQ 音乐', section: 'sources' as NavSectionId, summary: '音质与托管自动续期', description: '使用内建接口，支持 M4A / MP3 128 / MP3 320，以及扫码登录后的 24 小时自动续期。' },
  { id: 'music_kugou', icon: Radio, label: '酷狗音乐', section: 'sources' as NavSectionId, summary: '内建直连与默认音质', description: '内建酷狗直连适配器，无需外置 API 容器；支持搜索、播放、KRC 歌词解码与可选扫码登录。' },
  { id: 'music_jellyfin', icon: Library, label: 'Jellyfin 音乐库', section: 'sources' as NavSectionId, summary: '自建媒体库与电台', description: '连接自建 Jellyfin 服务器播放自有曲库，支持同步歌词、Instant Mix 电台与播放进度回传（默认关闭）。' },
  { id: 'music', icon: Tv, label: 'B 站与缓存', section: 'sources' as NavSectionId, summary: '开关、时长与音频缓存', description: '启用或停用 B 站音源，并配置 B 站点播时长和音频缓存大小。B 站使用内建接口，无需填写服务地址。' },
  { id: 'music_universal', icon: Globe, label: '通用音源', section: 'sources' as NavSectionId, summary: 'yt-dlp、Spotify 与本地库', description: '配置 Spotify 链接桥接、YouTube SponsorBlock 跳段、本地音乐库目录（支持同名 .lrc 歌词）、直链 SSRF 拦截策略与 yt-dlp 限制、代理及 Cookies。' },

  { id: 'commands', icon: Terminal, label: '聊天指令', section: 'playback' as NavSectionId, summary: '前缀、别名与指令开关', description: '可视化配置 TeamSpeak 与 Discord 聊天指令前缀、自定义别名、每条指令的启停状态，并支持一键复制群公告点歌速查表。' },
  { id: 'voice_behavior', icon: Mic, label: '语音行为', section: 'playback' as NavSectionId, summary: '响度均衡、人声闪避与播报', description: '自动均衡跨曲目响度（EBU R128），频道内有人说话时平滑压低背景音乐，频道无人时自动暂停，并控制频道自动文字播报。' },
  { id: 'audio', icon: Sliders, label: '输出音效', section: 'playback' as NavSectionId, summary: '预设、低音、混响与声像', description: '一键切换音效预设或微调机器人正在发送的音频效果，对所有听众实时生效。' },
  { id: 'queue_behavior', icon: ListMusic, label: '队列与上传', section: 'playback' as NavSectionId, summary: '播完移出、队列清单、续播与上传', description: '配置歌曲播放完成后自动移出队列、保存/加载队列清单、服务重启后自动恢复队列，以及网页拖拽上传本地音视频临时播歌。' },
  { id: 'radio', icon: Radio, label: '永不断歌电台', section: 'playback' as NavSectionId, summary: '队空自动接管续播', description: '默认关闭。开启后，当播放队列自然放空时自动按网易云私人 FM、相似歌曲或指定兜底歌单接管续播，保持频道永不断歌。' },
  { id: 'recovery', icon: RotateCcw, label: '播放恢复', section: 'playback' as NavSectionId, summary: '重试、跳过与冷却策略', description: '音乐源暂时不可用时自动恢复。保存并应用后，新一轮恢复使用新配置；关闭自动恢复会立即取消等待，不中断正常播放。' },

  { id: 'web', icon: Palette, label: '界面外观', section: 'system' as NavSectionId, summary: '网页名称与图标', description: '修改网页显示名称和浏览器标签页图标，用于定制自己的机器人界面。' },
  { id: 'maintenance', icon: Archive, label: '备份迁移与更新', section: 'system' as NavSectionId, summary: '版本检测与一键备份恢复', description: '检查最新 GitHub Release 与升级摘要，一键导出/恢复单机或多机器人配置迁移包（支持 Windows 绿色包与 NAS / Docker 互迁）。' },

  { id: 'backend', icon: Cpu, label: '服务与日志', section: 'advanced' as NavSectionId, summary: 'gRPC、缓冲与日志排查', description: '配置后端与 Voice 语音服务的通信地址、各服务日志等级和播放状态文件。连接异常或排查问题时使用。' },
  { id: 'access', icon: Shield, label: '外部 API', section: 'advanced' as NavSectionId, summary: '脚本与第三方系统 Token', description: '为外部程序调用机器人接口配置访问 Token，适合接入脚本或其他系统。多个 Token 使用逗号分隔。' },
  { id: 'serverquery', icon: Terminal, label: 'ServerQuery 兼容', section: 'advanced' as NavSectionId, summary: 'TeamSpeak 管理接口', description: '配置 TeamSpeak 的 ServerQuery 管理接口，供机器人更新头像、简介等资料时使用。通常只在需要此兼容方式时配置。' },
  { id: 'levels', icon: Award, label: 'TS6 等级系统', section: 'advanced' as NavSectionId, summary: '在线时长与自动服务器组', description: '通过 TeamSpeak 6 WebQuery 定时轮询在线成员并累计活跃时长，达到阈值后自动分配对应服务器组（支持受保护管理员组、排除 UID 与挂机频道过滤）。' },
] as const

const NAV_SECTION_DEFS: Array<{ id: NavSectionId; zh: string; en: string }> = [
  { id: 'connection', zh: '语音与连接', en: 'Connection' },
  { id: 'sources', zh: '音乐与音源', en: 'Music Sources' },
  { id: 'playback', zh: '播控与互动', en: 'Playback & Chat' },
  { id: 'system', zh: '外观与维护', en: 'System' },
  { id: 'advanced', zh: '高级设置', en: 'Advanced' },
]

const SELF_MANAGED_GROUPS = new Set(['authorization', 'commands', 'diagnostics', 'bots', 'maintenance'])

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
  'backend.remove_played_from_queue': '开启后，歌曲自然播完或切歌后自动从播放队列中删除（列表循环与单曲循环模式下自动保留；已播曲目仍记录在「最近播放」中）。',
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

/** Parent-child field visual hierarchy: sub-fields softly dim when parent switch/mode is inactive. */
const FIELD_PARENT_CHECK: Record<string, (draft: Record<string, any>) => boolean> = {
  'voice.ts3_dynamic_cover_avatar': (d) => Boolean(d['voice.ts3_avatar_enabled']),
  'voice.ducking_volume_percent': (d) => Boolean(d['voice.ducking_enabled']),
  'voice.ducking_attack_ms': (d) => Boolean(d['voice.ducking_enabled']),
  'voice.ducking_hold_ms': (d) => Boolean(d['voice.ducking_enabled']),
  'voice.ducking_release_ms': (d) => Boolean(d['voice.ducking_enabled']),
  'backend.netease_unblock_sources': (d) => Boolean(d['backend.netease_unblock_enabled']),
  'backend.ytdlp_sponsorblock_categories': (d) => Boolean(d['backend.ytdlp_sponsorblock_enabled']),
  'backend.spotify_bridge_target': (d) => Boolean(d['backend.spotify_bridge_enabled']),
  'backend.upload_media_max_mb': (d) => Boolean(d['backend.upload_media_enabled']),
  'backend.radio_mode': (d) => Boolean(d['backend.radio_enabled']),
  'backend.radio_fallback_playlist': (d) => Boolean(d['backend.radio_enabled']),
  'backend.radio_avoid_repeat_count': (d) => Boolean(d['backend.radio_enabled']),
  'backend.playback_retry_count': (d) => Boolean(d['backend.playback_recovery_enabled']),
  'backend.playback_retry_initial_delay_seconds': (d) => Boolean(d['backend.playback_recovery_enabled']),
  'backend.playback_retry_max_delay_seconds': (d) => Boolean(d['backend.playback_recovery_enabled']),
  'backend.playback_exhausted_action': (d) => Boolean(d['backend.playback_recovery_enabled']),
  'backend.playback_cooldown_seconds': (d) => Boolean(d['backend.playback_recovery_enabled']),
  'backend.playback_failed_tracks_before_cooldown': (d) => Boolean(d['backend.playback_recovery_enabled']),
  'backend.jellyfin_url': (d) => Boolean(d['backend.jellyfin_enabled']),
  'backend.jellyfin_auth_mode': (d) => Boolean(d['backend.jellyfin_enabled']),
  'backend.jellyfin_api_key': (d) => Boolean(d['backend.jellyfin_enabled']) && String(d['backend.jellyfin_auth_mode'] || 'apikey') === 'apikey',
  'backend.jellyfin_user_id': (d) => Boolean(d['backend.jellyfin_enabled']) && String(d['backend.jellyfin_auth_mode'] || 'apikey') === 'apikey',
  'backend.jellyfin_username': (d) => Boolean(d['backend.jellyfin_enabled']) && String(d['backend.jellyfin_auth_mode'] || 'apikey') === 'userpass',
  'backend.jellyfin_password': (d) => Boolean(d['backend.jellyfin_enabled']) && String(d['backend.jellyfin_auth_mode'] || 'apikey') === 'userpass',
  'backend.jellyfin_quality': (d) => Boolean(d['backend.jellyfin_enabled']),
  'backend.levels_webquery_url': (d) => Boolean(d['backend.levels_enabled']),
  'backend.levels_api_key': (d) => Boolean(d['backend.levels_enabled']),
  'backend.levels_server_id': (d) => Boolean(d['backend.levels_enabled']),
  'backend.levels_poll_seconds': (d) => Boolean(d['backend.levels_enabled']),
  'backend.levels_db': (d) => Boolean(d['backend.levels_enabled']),
  'backend.levels_thresholds': (d) => Boolean(d['backend.levels_enabled']),
  'backend.levels_protected_groups': (d) => Boolean(d['backend.levels_enabled']),
  'backend.levels_excluded_uids': (d) => Boolean(d['backend.levels_enabled']),
  'backend.levels_afk_channels': (d) => Boolean(d['backend.levels_enabled']),
}

const { bi } = useI18n()

function groupText(group: (typeof GROUPS)[number]) {
  return getSettingsGroupText(group.id, {
    label: group.label,
    summary: group.summary,
    description: group.description,
  })
}

function fieldMeta(field: SettingFieldItem) {
  return getSettingsFieldText(field.key, {
    label: field.label,
    help: field.help || FIELD_HELP[field.key] || '',
  })
}

function effectiveFieldGroup(field: SettingFieldItem): string {
  return field.key === 'web.log_level' ? 'backend' : field.group
}

function isFieldDependent(key: string): boolean {
  return key in FIELD_PARENT_CHECK
}

function isFieldInactive(key: string): boolean {
  const check = FIELD_PARENT_CHECK[key]
  return check ? !check(draft.value) : false
}

const router = useRouter()
const route = useRoute()
const workspaceRef = ref<HTMLElement | null>(null)
const payload = ref<SettingsPayload | null>(null)

function resolveGroupId(raw: unknown): string {
  const str = String(raw || '').trim()
  const mapped = GROUP_ALIASES[str] || str
  return GROUPS.some((g) => g.id === mapped) ? mapped : 'teamspeak'
}

const rawInitialGroup = String(route.query.group || '')
const activeGroup = ref(resolveGroupId(rawInitialGroup))
// Quick setup wizard is an on-demand modal ONLY — never auto-pinned inline over settings tabs!
const wizardOpen = ref(rawInitialGroup === 'setup')

const draft = ref<Record<string, any>>({})
const initialDraft = ref<Record<string, any>>({})
const fieldErrors = ref<Record<string, string>>({})
const revealed = ref<Record<string, boolean>>({})
const assetBusy = ref<Record<string, boolean>>({})
const searchQuery = ref('')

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

const manageableFields = computed(
  () => (payload.value?.fields || []).filter((f) => !COMMAND_EDITOR_MANAGED_KEYS.has(f.key)),
)

const activeCategory = computed(() => GROUPS.find((group) => group.id === activeGroup.value) || GROUPS[0])
const activeFields = computed(() => manageableFields.value.filter((f) => effectiveFieldGroup(f) === activeGroup.value))
const activeAssets = computed(() => payload.value?.assets.filter((asset) => asset.group === activeGroup.value) || [])
const isFormGroup = computed(() => !SELF_MANAGED_GROUPS.has(activeGroup.value))

const activeNeedsVoiceRestart = computed(
  () =>
    activeFields.value.some((field) => field.restart === 'voice') ||
    activeAssets.value.some((asset) => asset.restart === 'voice'),
)

function isFieldDirty(field: SettingFieldItem): boolean {
  const cur = draft.value[field.key]
  const orig = initialDraft.value[field.key]
  if (field.sensitive) {
    if (cur === null) return field.configured
    return String(cur ?? '') !== ''
  }
  if (field.type === 'integer') {
    return String(cur ?? '') !== String(orig ?? '')
  }
  return cur !== orig
}

const dirtyFields = computed(() => manageableFields.value.filter((field) => isFieldDirty(field)))
const dirtyCount = computed(() => dirtyFields.value.length)
const dirtyNeedsVoiceRestart = computed(() => dirtyFields.value.some((field) => field.restart === 'voice'))
const dirtyCountByGroup = computed<Record<string, number>>(() => {
  const map: Record<string, number> = {}
  for (const field of dirtyFields.value) {
    const g = effectiveFieldGroup(field)
    map[g] = (map[g] || 0) + 1
  }
  return map
})

const normalizedSearch = computed(() => searchQuery.value.trim().toLowerCase())

const searchFieldResults = computed(() => {
  const q = normalizedSearch.value
  if (!q) return []
  const byGroup = new Map<string, SettingFieldItem[]>()
  for (const field of manageableFields.value) {
    const meta = fieldMeta(field)
    const g = GROUPS.find((item) => item.id === effectiveFieldGroup(field))
    const gTxt = g ? groupText(g) : null
    const haystack = [
      field.key,
      field.label,
      field.help,
      FIELD_HELP[field.key] || '',
      meta.label,
      meta.help,
      g?.label || '',
      gTxt?.label || '',
    ]
      .join(' ')
      .toLowerCase()
    if (haystack.includes(q)) {
      const gid = effectiveFieldGroup(field)
      const list = byGroup.get(gid) || []
      list.push(field)
      byGroup.set(gid, list)
    }
  }
  return GROUPS.filter((g) => byGroup.has(g.id)).map((group) => ({
    group,
    fields: byGroup.get(group.id)!,
  }))
})

const searchCustomGroupMatches = computed(() => {
  const q = normalizedSearch.value
  if (!q) return []
  return GROUPS.filter((g) => {
    if (!SELF_MANAGED_GROUPS.has(g.id) && g.id !== 'audio') return false
    const txt = groupText(g)
    const haystack = [g.id, g.label, g.summary, g.description, txt.label, txt.summary, txt.description]
      .join(' ')
      .toLowerCase()
    return haystack.includes(q)
  })
})

const totalSearchHits = computed(
  () =>
    searchCustomGroupMatches.value.length +
    searchFieldResults.value.reduce((acc, entry) => acc + entry.fields.length, 0),
)

const navSections = computed(() => {
  const q = normalizedSearch.value
  const matchCounts = new Map<string, number>()
  for (const entry of searchFieldResults.value) {
    matchCounts.set(entry.group.id, entry.fields.length)
  }
  return NAV_SECTION_DEFS.map((sec) => {
    const groups = GROUPS.filter((g) => g.section === sec.id)
      .filter((g) => {
        if (!q) return true
        if (matchCounts.has(g.id)) return true
        const txt = groupText(g)
        const haystack = [g.id, g.label, g.summary, g.description, txt.label, txt.summary, txt.description]
          .join(' ')
          .toLowerCase()
        return haystack.includes(q)
      })
      .map((g) => ({
        group: g,
        matchCount: matchCounts.get(g.id) || 0,
      }))
    return {
      ...sec,
      groups,
    }
  }).filter((sec) => sec.groups.length > 0)
})

function hydrate(result: SettingsPayload) {
  payload.value = result
  const next: Record<string, any> = {}
  for (const field of result.fields) {
    next[field.key] = field.sensitive ? '' : field.value
  }
  draft.value = { ...next }
  initialDraft.value = { ...next }
  fieldErrors.value = {}
}

function discardChanges() {
  draft.value = { ...initialDraft.value }
  fieldErrors.value = {}
  showToast(bi('已放弃未保存的更改', 'Discarded unsaved changes'), 'info', 2500)
}

function updateFieldValue(key: string, value: unknown) {
  draft.value[key] = value
  if (fieldErrors.value[key]) {
    const next = { ...fieldErrors.value }
    delete next[key]
    fieldErrors.value = next
  }
}

function markClearSecret(field: SettingFieldItem) {
  draft.value[field.key] = null
}

function undoClearSecret(field: SettingFieldItem) {
  draft.value[field.key] = ''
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
  if (generation !== waitGeneration) throw new Error(bi('等待已取消', 'Wait cancelled'))
  throw new Error(bi('Voice 未在 60 秒内恢复，请检查 Voice 服务日志', 'Voice did not recover within 60s — check Voice logs'))
}

async function persistSettings(apply: boolean) {
  const valuesToSave: Record<string, any> = {}
  for (const field of dirtyFields.value) {
    valuesToSave[field.key] = draft.value[field.key]
  }

  if (Object.keys(valuesToSave).length === 0) {
    if (!apply) {
      showToast(bi('暂无需要保存的更改', 'No unsaved changes'), 'info', 2500)
      return
    }
    if (!payload.value?.apply_pending) {
      showToast(bi('当前配置已生效，无需重复应用', 'Settings are already up to date'), 'info', 2500)
      return
    }
  }

  if (apply) applying.value = true
  else saving.value = true
  error.value = ''
  fieldErrors.value = {}
  try {
    const result = await apiPut<SettingsPayload>('/admin/settings', { values: valuesToSave, apply })
    hydrate(result)
    if (!apply) {
      showToast(bi('草稿已保存（点击「保存并应用」后正式生效）', 'Draft saved (click "Save & Apply" to activate)'), 'success')
      return
    }

    await loadAppBranding()
    if (result.voice_restart_requested && result.voice_config_revision) {
      showToast(bi('配置已保存，正在等待 Voice 重启生效...', 'Saved — waiting for Voice service restart...'), 'info', 0)
      await waitForVoiceRevision(result.voice_config_revision)
      showToast(bi('配置已应用，Voice 重启成功', 'Applied — Voice service restarted cleanly'), 'success')
    } else if (result.backend_restart_required) {
      showToast(bi('配置已应用，后端服务将在下次启动时使用新配置', 'Applied — backend restart required for full effect'), 'success', 6500)
    } else {
      showToast(bi('配置已保存并应用生效', 'Settings saved and applied'), 'success')
    }
  } catch (e: any) {
    const errFields = e?.fields as Record<string, string> | undefined
    if (errFields && Object.keys(errFields).length > 0) {
      fieldErrors.value = { ...errFields }
      const firstKey = Object.keys(errFields)[0]
      const firstField = manageableFields.value.find((f) => f.key === firstKey)
      if (firstField && !normalizedSearch.value && effectiveFieldGroup(firstField) !== activeGroup.value) {
        selectGroup(effectiveFieldGroup(firstField))
      }
      const firstLabel = firstField ? fieldMeta(firstField).label : firstKey
      showToast(`${firstLabel}: ${errFields[firstKey]}`, 'error', 8000)
    } else {
      error.value = String(e?.message || e)
      showToast(error.value, 'error', 8000)
    }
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
      showToast(bi('图片已上传，正在等待 Voice 重启...', 'Uploaded — waiting for Voice restart...'), 'info', 0)
      await waitForVoiceRevision(result.voice_config_revision)
      showToast(bi('图片已生效，Voice 重启成功', 'Image active — Voice restarted'), 'success')
    } else {
      showToast(bi('图片已上传并生效', 'Image uploaded and applied'), 'success')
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
      showToast(bi('图片已清除，正在等待 Voice 重启...', 'Cleared — waiting for Voice restart...'), 'info', 0)
      await waitForVoiceRevision(result.voice_config_revision)
      showToast(bi('图片已清除，Voice 重启成功', 'Image cleared — Voice restarted'), 'success')
    } else {
      showToast(bi('图片已清除', 'Image cleared'), 'success')
    }
  } catch (e: any) {
    error.value = String(e?.message || e)
    showToast(error.value, 'error', 8000)
  } finally {
    assetBusy.value[asset.key] = false
  }
}

function selectGroup(group: string, clearSearch = true) {
  const next = resolveGroupId(group)
  activeGroup.value = next
  if (clearSearch) searchQuery.value = ''
  error.value = ''
  jellyfinTestResult.value = null
  radioTestResult.value = null
  if (workspaceRef.value) {
    workspaceRef.value.scrollTo({ top: 0, behavior: 'auto' })
  }
  if (String(route.query.group || '') !== next) {
    void router.replace({ path: route.path, query: { ...route.query, group: next } })
  }
}

function openWizardModal() {
  wizardOpen.value = true
}

function closeWizardModal() {
  wizardOpen.value = false
  if (String(route.query.group || '') === 'setup') {
    void router.replace({ path: route.path, query: { ...route.query, group: activeGroup.value } })
  }
}

function onGlobalKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && wizardOpen.value) {
    closeWizardModal()
  }
}

watch(
  () => route.query.group,
  (raw) => {
    const str = String(raw || '')
    if (!str) return
    if (str === 'setup') {
      wizardOpen.value = true
      activeGroup.value = 'teamspeak'
      return
    }
    const resolved = resolveGroupId(str)
    if (resolved !== activeGroup.value) {
      activeGroup.value = resolved
      if (workspaceRef.value) workspaceRef.value.scrollTo({ top: 0, behavior: 'auto' })
    }
  },
)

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
  window.addEventListener('keydown', onGlobalKeydown)
})

onBeforeUnmount(() => {
  waitGeneration += 1
  if (toastTimer) clearTimeout(toastTimer)
  window.removeEventListener('keydown', onGlobalKeydown)
})
</script>

<template>
  <div class="theme-settings-shell h-full flex flex-col bg-gray-50">
    <!-- Clean, consistent top header -->
    <header class="theme-settings-header bg-white border-b border-gray-200 px-4 md:px-6 py-3 flex flex-wrap items-center justify-between gap-3 shrink-0">
      <div class="flex items-center gap-2.5 min-w-0">
        <div class="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-600 border border-blue-100">
          <ServerCog :size="18" />
        </div>
        <div class="min-w-0">
          <div class="flex items-center gap-2">
            <h1 class="text-base font-bold text-gray-900 truncate">{{ bi('系统设置', 'Settings') }}</h1>
            <span class="hidden sm:inline text-gray-300">/</span>
            <span class="hidden sm:inline text-sm font-medium text-gray-500 truncate">
              {{ normalizedSearch ? bi('搜索结果', 'Search Results') : groupText(activeCategory).label }}
            </span>
          </div>
        </div>
      </div>

      <div class="ml-auto flex flex-wrap items-center justify-end gap-2">
        <!-- Update available pill -->
        <div
          v-if="availableUpdateVersion && !updateDismissed"
          class="inline-flex items-center gap-1 rounded-full border border-blue-200 bg-blue-50 pl-2.5 pr-1 py-1 text-xs font-medium text-blue-700"
        >
          <button
            type="button"
            class="inline-flex items-center gap-1 hover:underline"
            @click="selectGroup('maintenance')"
          >
            <ArrowUpCircle :size="13" />
            {{ bi(`新版 v${availableUpdateVersion}`, `v${availableUpdateVersion}`) }}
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

        <!-- Dirty count & Discard button -->
        <div
          v-if="dirtyCount > 0"
          class="inline-flex items-center gap-1.5 rounded-full border border-blue-200 bg-blue-50 px-2.5 py-1 text-xs font-medium text-blue-700"
        >
          <span>{{ bi(`${dirtyCount} 项未保存`, `${dirtyCount} unsaved`) }}</span>
          <button
            type="button"
            class="inline-flex items-center gap-0.5 rounded-full px-1.5 py-0.5 text-[11px] hover:bg-blue-100"
            :title="bi('放弃所有未保存的修改', 'Discard all unsaved changes')"
            @click="discardChanges"
          >
            <Undo2 :size="11" />
            {{ bi('放弃', 'Reset') }}
          </button>
        </div>

        <!-- Form actions (shown on configurable tabs or whenever user has pending/dirty edits) -->
        <template v-if="isFormGroup || dirtyCount > 0 || payload?.apply_pending">
          <button
            class="btn-secondary settings-header-action !px-3 !py-1.5 text-xs"
            type="button"
            :disabled="loading || saving || applying || dirtyCount === 0"
            :title="bi('仅保存为草稿，稍后再统一应用生效', 'Save changes as draft without applying yet')"
            @click="saveConfig"
          >
            <Save :size="14" />
            <span class="hidden sm:inline">{{ saving ? bi('保存中...', 'Saving...') : bi('存草稿', 'Draft') }}</span>
          </button>
          <button
            class="btn-primary settings-header-action !px-3.5 !py-1.5 text-xs"
            type="button"
            :disabled="loading || saving || applying || (dirtyCount === 0 && !payload?.apply_pending)"
            @click="applyConfig"
          >
            <RefreshCw :size="14" :class="applying ? 'animate-spin' : ''" />
            {{ applying ? bi('正在应用...', 'Applying...') : bi('保存并应用', 'Save & Apply') }}
          </button>
        </template>

        <!-- Utility icons cluster -->
        <div class="flex items-center gap-0.5 border-l border-gray-200 pl-2 ml-0.5">
          <button
            type="button"
            class="p-2 rounded-lg text-gray-500 hover:text-blue-600 hover:bg-gray-100 transition-colors"
            :title="bi('打开新手快速开播向导', 'Open Quick Setup Wizard')"
            :aria-label="bi('打开新手快速开播向导', 'Open Quick Setup Wizard')"
            @click="openWizardModal"
          >
            <Rocket :size="17" />
          </button>
          <RouterLink
            v-if="!DEMO_MODE"
            to="/change-password"
            class="p-2 rounded-lg text-gray-500 hover:text-blue-600 hover:bg-gray-100 transition-colors"
            :title="bi('修改管理员密码', 'Change admin password')"
          >
            <KeyRound :size="17" />
          </RouterLink>
          <button
            v-if="!DEMO_MODE"
            type="button"
            class="p-2 rounded-lg text-gray-500 hover:text-red-600 hover:bg-red-50 transition-colors"
            :title="bi('退出管理员登录', 'Sign out')"
            @click="signOut"
          >
            <LogOut :size="17" />
          </button>
        </div>
      </div>
    </header>

    <div class="flex-1 min-h-0 flex flex-col md:flex-row">
      <!-- Mobile horizontal pill navigation + search -->
      <div class="md:hidden theme-settings-nav bg-white border-b border-gray-200 shrink-0">
        <div class="px-3 pt-2.5 pb-1.5">
          <div class="relative">
            <Search :size="14" class="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              v-model="searchQuery"
              type="text"
              class="input-field !py-1.5 !pl-8 !pr-7 text-xs w-full"
              :placeholder="bi('搜索设置项...', 'Search settings...')"
            />
            <button
              v-if="searchQuery"
              type="button"
              class="absolute right-2 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-700"
              @click="searchQuery = ''"
            >
              <X :size="13" />
            </button>
          </div>
        </div>
        <nav class="flex items-center gap-1.5 overflow-x-auto px-3 pb-2.5 scrollbar-thin">
          <button
            v-for="group in GROUPS"
            :key="group.id"
            type="button"
            :aria-current="activeGroup === group.id && !normalizedSearch ? 'page' : undefined"
            :class="[
              'inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-3 py-1.5 text-xs font-medium transition-colors shrink-0 border',
              activeGroup === group.id && !normalizedSearch
                ? 'bg-blue-50 text-blue-700 border-blue-200'
                : 'bg-gray-50 text-gray-600 border-transparent hover:bg-gray-100',
            ]"
            @click="selectGroup(group.id)"
          >
            <component :is="group.icon" :size="13" class="shrink-0" />
            <span>{{ groupText(group).label }}</span>
            <span
              v-if="dirtyCountByGroup[group.id]"
              class="h-1.5 w-1.5 rounded-full bg-blue-600 shrink-0"
            />
          </button>
        </nav>
      </div>

      <!-- Desktop vertical sidebar (zero horizontal scrollbar, crisp single-line items + search) -->
      <aside class="hidden md:flex md:flex-col theme-settings-nav w-60 lg:w-64 shrink-0 bg-white border-r border-gray-200 min-h-0 overflow-hidden">
        <!-- Sidebar search input -->
        <div class="p-3 border-b border-gray-100 shrink-0">
          <div class="relative">
            <Search :size="14" class="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              v-model="searchQuery"
              type="text"
              class="input-field !py-1.5 !pl-8 !pr-7 text-xs w-full"
              :placeholder="bi('搜索设置项...', 'Search settings...')"
              :aria-label="bi('搜索设置项', 'Filter settings')"
            />
            <button
              v-if="searchQuery"
              type="button"
              class="absolute right-2 top-1/2 -translate-y-1/2 rounded p-0.5 text-gray-400 hover:text-gray-700"
              :aria-label="bi('清空搜索', 'Clear search')"
              @click="searchQuery = ''"
            >
              <X :size="13" />
            </button>
          </div>
        </div>

        <!-- Categorized navigation list -->
        <nav class="flex-1 min-h-0 overflow-y-auto overflow-x-hidden px-2.5 py-3 space-y-4 scrollbar-thin">
          <div v-if="!navSections.length" class="px-2 py-8 text-center text-xs text-gray-400">
            {{ bi('未找到匹配的设置项', 'No matching settings') }}
          </div>
          <div v-for="section in navSections" :key="section.id" class="space-y-0.5">
            <p class="px-2.5 pb-1 text-[11px] font-semibold uppercase tracking-wider text-gray-400">
              {{ bi(section.zh, section.en) }}
            </p>
            <button
              v-for="item in section.groups"
              :key="item.group.id"
              type="button"
              :aria-current="activeGroup === item.group.id && !normalizedSearch ? 'page' : undefined"
              :title="groupText(item.group).summary"
              :class="[
                'group flex items-center gap-2.5 w-full min-w-0 rounded-lg px-2.5 py-2 text-left text-[13px] font-medium transition-colors',
                activeGroup === item.group.id && !normalizedSearch
                  ? 'bg-blue-50 text-blue-700'
                  : 'text-gray-600 hover:bg-gray-100/80 hover:text-gray-900',
              ]"
              @click="selectGroup(item.group.id)"
            >
              <component
                :is="item.group.icon"
                :size="15"
                :class="[
                  'shrink-0 transition-colors',
                  activeGroup === item.group.id && !normalizedSearch
                    ? 'text-blue-600'
                    : 'text-gray-400 group-hover:text-gray-600',
                ]"
              />
              <span class="truncate flex-1 min-w-0">{{ groupText(item.group).label }}</span>
              <span
                v-if="item.matchCount > 0"
                class="rounded-full bg-blue-100 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-blue-700 shrink-0"
              >
                {{ item.matchCount }}
              </span>
              <span
                v-else-if="dirtyCountByGroup[item.group.id]"
                class="h-2 w-2 rounded-full bg-blue-600 shrink-0"
                :title="bi(`${dirtyCountByGroup[item.group.id]} 项未保存`, `${dirtyCountByGroup[item.group.id]} unsaved`)"
              />
              <span
                v-else-if="item.group.id === 'maintenance' && availableUpdateVersion && !updateDismissed"
                class="h-2 w-2 rounded-full bg-emerald-500 shrink-0"
                :title="bi(`发现新版本 v${availableUpdateVersion}`, `Update v${availableUpdateVersion}`)"
              />
            </button>
          </div>
        </nav>
      </aside>

      <!-- Main settings workspace -->
      <div class="relative flex-1 min-w-0 flex flex-col min-h-0">
        <main
          ref="workspaceRef"
          :class="[
            'theme-settings-workspace flex-1 min-w-0 overflow-y-auto px-4 md:px-8 py-6 scrollbar-thin',
            dirtyCount > 0 ? 'pb-24' : 'pb-10',
          ]"
        >
        <div class="max-w-4xl mx-auto">
          <!-- Loading -->
          <div v-if="loading" class="py-20 flex flex-col items-center justify-center gap-3 text-sm text-gray-500">
            <RefreshCw :size="20" class="animate-spin text-blue-600" />
            <span>{{ bi('正在加载配置...', 'Loading settings...') }}</span>
          </div>

          <template v-else-if="payload">
            <!-- Saved-draft pending apply banner -->
            <div
              v-if="payload.apply_pending"
              class="theme-settings-restart mb-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900"
            >
              <div class="flex items-center gap-2 min-w-0">
                <AlertCircle :size="16" class="shrink-0 text-amber-600" />
                <span>{{ bi('存在已保存但尚未生效的草稿配置，点击右侧「立即应用」使更改生效。', 'Saved draft changes are pending. Click "Apply Now" to activate them.') }}</span>
              </div>
              <button
                type="button"
                class="btn-primary !px-3 !py-1.5 text-xs shrink-0"
                :disabled="applying"
                @click="applyConfig"
              >
                <RefreshCw :size="13" :class="applying ? 'animate-spin' : ''" />
                {{ bi('立即应用', 'Apply Now') }}
              </button>
            </div>

            <!-- Cross-category Search Results View -->
            <template v-if="normalizedSearch">
              <div class="flex flex-wrap items-center justify-between gap-2 mb-5">
                <div>
                  <h2 class="text-lg font-bold text-gray-900">
                    {{ bi(`搜索「${searchQuery.trim()}」`, `Search: "${searchQuery.trim()}"`) }}
                  </h2>
                  <p class="text-xs text-gray-500 mt-0.5">
                    {{ bi(`共匹配 ${totalSearchHits} 项结果，可直接在此修改并保存`, `${totalSearchHits} matching items — edit directly here`) }}
                  </p>
                </div>
                <button
                  type="button"
                  class="btn-secondary !px-3 !py-1.5 text-xs"
                  @click="searchQuery = ''"
                >
                  <X :size="13" />
                  {{ bi('清空搜索', 'Clear Search') }}
                </button>
              </div>

              <div v-if="totalSearchHits === 0" class="theme-settings-panel rounded-xl border border-gray-200 bg-white px-6 py-14 text-center">
                <Search :size="28" class="mx-auto text-gray-300 mb-3" />
                <p class="text-sm font-medium text-gray-700">{{ bi('没有找到相关设置项', 'No matching settings found') }}</p>
                <p class="text-xs text-gray-400 mt-1">{{ bi('尝试输入更短的关键词，例如 闪避、代理、音质、电台、Jellyfin', 'Try shorter keywords such as ducking, proxy, quality, radio, or Jellyfin') }}</p>
              </div>

              <div v-else class="space-y-5">
                <!-- Matching tool/custom panels -->
                <div v-if="searchCustomGroupMatches.length" class="grid sm:grid-cols-2 gap-3">
                  <button
                    v-for="g in searchCustomGroupMatches"
                    :key="g.id"
                    type="button"
                    class="theme-settings-panel flex items-center justify-between gap-3 rounded-xl border border-gray-200 bg-white p-4 text-left hover:border-blue-300 transition-colors"
                    @click="selectGroup(g.id)"
                  >
                    <div class="flex items-center gap-3 min-w-0">
                      <div class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-blue-50 text-blue-600">
                        <component :is="g.icon" :size="17" />
                      </div>
                      <div class="min-w-0">
                        <div class="text-sm font-semibold text-gray-900 truncate">{{ groupText(g).label }}</div>
                        <div class="text-xs text-gray-500 truncate mt-0.5">{{ groupText(g).summary }}</div>
                      </div>
                    </div>
                    <ArrowRight :size="15" class="text-gray-400 shrink-0" />
                  </button>
                </div>

                <!-- Matching fields grouped by category -->
                <section
                  v-for="entry in searchFieldResults"
                  :key="entry.group.id"
                  class="theme-settings-panel rounded-xl border border-gray-200 bg-white overflow-hidden"
                >
                  <header class="flex items-center justify-between gap-2 border-b border-gray-100 bg-gray-50/70 px-4 sm:px-5 py-2.5">
                    <div class="flex items-center gap-2 text-xs font-semibold text-gray-700">
                      <component :is="entry.group.icon" :size="14" class="text-blue-600" />
                      <span>{{ groupText(entry.group).label }}</span>
                    </div>
                    <button
                      type="button"
                      class="inline-flex items-center gap-1 text-xs font-medium text-blue-600 hover:underline"
                      @click="selectGroup(entry.group.id)"
                    >
                      {{ bi('进入该分类', 'Open Section') }}
                      <ArrowRight :size="12" />
                    </button>
                  </header>
                  <div class="divide-y divide-gray-100">
                    <SettingsFieldRow
                      v-for="field in entry.fields"
                      :key="field.key"
                      :field="field"
                      :model-value="draft[field.key]"
                      :label="fieldMeta(field).label"
                      :help="fieldMeta(field).help"
                      :dirty="isFieldDirty(field)"
                      :error="fieldErrors[field.key]"
                      :dependent="isFieldDependent(field.key)"
                      :inactive="isFieldInactive(field.key)"
                      :demo-mode="DEMO_MODE"
                      :revealed="Boolean(revealed[field.key])"
                      @update:model-value="updateFieldValue(field.key, $event)"
                      @toggle-reveal="revealed[field.key] = !revealed[field.key]"
                      @clear-secret="markClearSecret(field)"
                      @undo-clear-secret="undoClearSecret(field)"
                    />
                  </div>
                </section>
              </div>
            </template>

            <!-- Normal Active Category View -->
            <template v-else>
              <!-- Category title & description -->
              <div class="mb-5">
                <div class="flex flex-wrap items-center justify-between gap-2">
                  <div class="flex items-center gap-2.5 min-w-0">
                    <h2 class="text-lg font-bold text-gray-900 tracking-tight">{{ groupText(activeCategory).label }}</h2>
                    <span
                      v-if="dirtyCountByGroup[activeGroup]"
                      class="inline-flex items-center rounded-full bg-blue-50 border border-blue-200 px-2 py-0.5 text-[11px] font-medium text-blue-700"
                    >
                      {{ bi(`${dirtyCountByGroup[activeGroup]} 项修改`, `${dirtyCountByGroup[activeGroup]} edited`) }}
                    </span>
                  </div>
                  <span
                    v-if="activeNeedsVoiceRestart"
                    class="theme-settings-restart text-xs px-2.5 py-1 rounded-full bg-amber-50 text-amber-700 border border-amber-200 font-medium"
                  >
                    {{ bi('应用时自动重启 Voice', 'Auto-restarts Voice on apply') }}
                  </span>
                </div>
                <p class="mt-1.5 text-sm leading-6 text-gray-500">{{ groupText(activeCategory).description }}</p>
              </div>

              <div class="space-y-5">
                <!-- Specialized section panels -->
                <DiagnosticsCenter
                  v-if="activeGroup === 'diagnostics'"
                  @select-group="selectGroup"
                  @notify="showToast($event.message, $event.type)"
                />
                <template v-else-if="activeGroup === 'maintenance'">
                  <VersionUpdateCard
                    @version-loaded="handleVersionLoaded"
                    @notify="showToast($event.message, $event.type)"
                  />
                  <BackupRestoreCard
                    @restored="handleBackupRestored"
                    @notify="showToast($event.message, $event.type)"
                  />
                </template>
                <BotInstancesManager v-else-if="activeGroup === 'bots'" />
                <div
                  v-else-if="DEMO_MODE && activeGroup === 'authorization'"
                  class="theme-settings-panel rounded-xl border border-gray-200 bg-white p-5 text-sm text-gray-500"
                >
                  {{ bi('在线体验不提供账号登录，也不接收 Cookie、Token 或密码。部署后可在这里管理音乐平台授权。', 'Account login and credential uploads are disabled in Demo mode. Self-host to configure music accounts.') }}
                </div>
                <CookieView v-else-if="activeGroup === 'authorization'" embedded />
                <ChatCommandsEditor v-else-if="activeGroup === 'commands'" @saved="refreshSettingsSilently" />
                <AudioPreferencesPanel v-else-if="activeGroup === 'audio'" />

                <CacheStatusCard v-if="activeGroup === 'backend' || activeGroup === 'music'" />

                <!-- Managed image assets (e.g. bot avatar, favicon) -->
                <section
                  v-if="activeAssets.length"
                  class="theme-settings-panel bg-white border border-gray-200 rounded-xl divide-y divide-gray-100 overflow-hidden"
                >
                  <div
                    v-for="asset in activeAssets"
                    :key="asset.key"
                    class="p-4 sm:p-5 grid md:grid-cols-[minmax(0,1fr)_minmax(240px,340px)] gap-3 md:gap-8 items-center"
                  >
                    <div class="min-w-0">
                      <div class="text-sm font-medium text-gray-900">{{ asset.label }}</div>
                      <p class="text-xs leading-5 text-gray-500 mt-1">{{ asset.help }}</p>
                      <p class="text-[11px] text-gray-400 mt-1 font-mono break-all">{{ asset.storage_path }}</p>
                    </div>
                    <div class="flex flex-wrap items-center gap-3 min-w-0">
                      <div class="w-12 h-12 flex-shrink-0 border border-gray-200 rounded-lg bg-gray-50 overflow-hidden flex items-center justify-center text-gray-400">
                        <img v-if="asset.configured" :src="assetPreviewUrl(asset)" :alt="asset.label" class="w-full h-full object-contain" />
                        <ImageIcon v-else :size="20" />
                      </div>
                      <div class="min-w-0 flex-1">
                        <div class="text-xs font-medium text-gray-800">
                          {{ asset.configured ? bi('已上传', 'Uploaded') : bi('尚未上传', 'Not uploaded') }}
                        </div>
                        <div class="text-[11px] text-gray-500 mt-0.5">
                          {{ bi(`PNG / JPEG / WebP / GIF，最大 ${asset.max_size_mb} MiB`, `PNG / JPEG / WebP / GIF, up to ${asset.max_size_mb} MiB`) }}
                        </div>
                      </div>
                      <div class="flex items-center gap-1.5">
                        <label :class="['btn-secondary !px-3 !py-1.5 text-xs cursor-pointer', assetBusy[asset.key] ? 'opacity-50 pointer-events-none' : '']">
                          <Upload :size="14" />
                          {{ asset.configured ? bi('更换', 'Replace') : bi('上传', 'Upload') }}
                          <input type="file" class="sr-only" :accept="asset.accept" :disabled="assetBusy[asset.key]" @change="uploadAsset(asset, $event)" />
                        </label>
                        <button
                          v-if="asset.configured"
                          type="button"
                          class="p-2 rounded-lg text-gray-400 hover:text-red-600 hover:bg-red-50 transition-colors"
                          :disabled="assetBusy[asset.key]"
                          :title="bi('清除图片', 'Clear image')"
                          @click="clearAsset(asset)"
                        >
                          <Trash2 :size="16" />
                        </button>
                      </div>
                    </div>
                  </div>
                </section>

                <!-- Standard form fields card -->
                <section
                  v-if="activeFields.length"
                  class="theme-settings-panel bg-white border border-gray-200 rounded-xl divide-y divide-gray-100 overflow-hidden"
                >
                  <SettingsFieldRow
                    v-for="field in activeFields"
                    :key="field.key"
                    :field="field"
                    :model-value="draft[field.key]"
                    :label="fieldMeta(field).label"
                    :help="fieldMeta(field).help"
                    :dirty="isFieldDirty(field)"
                    :error="fieldErrors[field.key]"
                    :dependent="isFieldDependent(field.key)"
                    :inactive="isFieldInactive(field.key)"
                    :demo-mode="DEMO_MODE"
                    :revealed="Boolean(revealed[field.key])"
                    @update:model-value="updateFieldValue(field.key, $event)"
                    @toggle-reveal="revealed[field.key] = !revealed[field.key]"
                    @clear-secret="markClearSecret(field)"
                    @undo-clear-secret="undoClearSecret(field)"
                  />
                </section>

                <!-- Endless Radio quick test strip -->
                <section
                  v-if="activeGroup === 'radio'"
                  class="theme-settings-panel rounded-xl border border-gray-200 bg-white p-4 space-y-2.5"
                >
                  <div class="flex flex-wrap items-center justify-between gap-3">
                    <div class="text-xs text-gray-600 leading-5">
                      {{ bi('修改上方开关或兜底歌单后请先点击「保存并应用」，再点击右侧按钮立即验证电台选歌与播放。', 'Apply your radio settings first, then click the button on the right to test picking and playing a track.') }}
                    </div>
                    <button
                      type="button"
                      class="btn-secondary !px-3 !py-1.5 text-xs shrink-0"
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

                <!-- Jellyfin quick connection test strip -->
                <section
                  v-if="activeGroup === 'music_jellyfin' && !DEMO_MODE"
                  class="theme-settings-panel rounded-xl border border-gray-200 bg-white p-4 flex flex-wrap items-center justify-between gap-3"
                >
                  <div class="text-xs text-gray-600">
                    {{ bi('填写完服务器地址与认证凭据后，可先测试连接再保存应用。', 'Verify your Jellyfin URL and credentials before applying.') }}
                  </div>
                  <div class="flex flex-wrap items-center gap-3">
                    <span
                      v-if="jellyfinTestResult"
                      :class="['text-xs font-medium', jellyfinTestResult.ok ? 'text-emerald-600' : 'text-red-600']"
                    >
                      {{ jellyfinTestResult.text }}
                    </span>
                    <button
                      type="button"
                      class="btn-secondary !px-3 !py-1.5 text-xs"
                      :disabled="jellyfinTesting"
                      @click="testJellyfinConnection"
                    >
                      <RefreshCw :size="14" :class="{ 'animate-spin': jellyfinTesting }" />
                      {{ jellyfinTesting ? bi('测试连接中...', 'Testing...') : bi('测试 Jellyfin 连接', 'Test Jellyfin Connection') }}
                    </button>
                  </div>
                </section>

                <!-- Read-only Bootstrap Configuration -->
                <section
                  v-if="activeGroup === 'backend'"
                  class="theme-settings-panel rounded-xl border border-gray-200 bg-white overflow-hidden"
                >
                  <header class="border-b border-gray-100 px-4 sm:px-5 py-3">
                    <h3 class="text-sm font-semibold text-gray-900">{{ bi('启动配置（只读）', 'Bootstrap Configuration (Read-Only)') }}</h3>
                  </header>
                  <dl class="p-4 sm:p-5 grid sm:grid-cols-2 gap-x-6 gap-y-3 text-xs">
                    <div v-for="(value, key) in payload.bootstrap" :key="key" class="min-w-0">
                      <dt class="text-gray-400 font-mono">{{ key }}</dt>
                      <dd class="text-gray-800 font-mono break-all mt-0.5">{{ value }}</dd>
                    </div>
                  </dl>
                </section>
              </div>
            </template>

            <!-- End of workspace content -->
          </template>

          <div
            v-if="error && !payload"
            class="theme-settings-panel rounded-xl border border-red-200 bg-red-50/70 p-5 text-sm text-red-700 flex items-center justify-between gap-3"
          >
            <span>{{ error }}</span>
            <button type="button" class="btn-secondary !px-3 !py-1.5 text-xs shrink-0" @click="load">
              <RefreshCw :size="13" />
              {{ bi('重试', 'Retry') }}
            </button>
          </div>
        </div>
        </main>

        <!-- Bottom-docked floating unsaved-changes action bar -->
        <Transition name="settings-bar-pop">
          <div
            v-if="dirtyCount > 0 && payload"
            class="pointer-events-none absolute inset-x-0 bottom-3 z-20 px-4 md:px-8"
          >
            <div class="theme-settings-actions pointer-events-auto mx-auto max-w-4xl rounded-xl border border-blue-200 bg-white/95 backdrop-blur-md px-4 py-3 shadow-lg flex flex-wrap items-center justify-between gap-3">
              <div class="flex flex-wrap items-center gap-2 text-xs">
                <span class="inline-flex h-2 w-2 rounded-full bg-blue-600" />
                <span class="font-semibold text-gray-900">
                  {{ bi(`有 ${dirtyCount} 项未保存更改`, `${dirtyCount} unsaved change${dirtyCount > 1 ? 's' : ''}`) }}
                </span>
                <span
                  v-if="dirtyNeedsVoiceRestart"
                  class="theme-settings-restart rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-700"
                >
                  {{ bi('应用时将自动重启 Voice', 'Will restart Voice on apply') }}
                </span>
              </div>
              <div class="ml-auto flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  class="btn-ghost !px-2.5 !py-1.5 text-xs"
                  :disabled="saving || applying"
                  @click="discardChanges"
                >
                  <Undo2 :size="13" />
                  {{ bi('放弃更改', 'Discard') }}
                </button>
                <button
                  type="button"
                  class="btn-secondary !px-3 !py-1.5 text-xs"
                  :disabled="saving || applying"
                  @click="saveConfig"
                >
                  <Save :size="13" />
                  {{ saving ? bi('保存中...', 'Saving...') : bi('仅存草稿', 'Save Draft') }}
                </button>
                <button
                  type="button"
                  class="btn-primary !px-3.5 !py-1.5 text-xs"
                  :disabled="saving || applying"
                  @click="applyConfig"
                >
                  <RefreshCw :size="13" :class="applying ? 'animate-spin' : ''" />
                  {{ applying ? bi('正在应用...', 'Applying...') : bi('保存并应用', 'Save & Apply') }}
                </button>
              </div>
            </div>
          </div>
        </Transition>
      </div>
    </div>

    <!-- On-demand Quick Setup Wizard Modal (never pushes page content down!) -->
    <Teleport to="body">
      <Transition name="fade-modal">
        <div
          v-if="wizardOpen && payload"
          role="dialog"
          aria-modal="true"
          :aria-label="bi('新手 3 步快速开播向导', '3-Step Quick Setup Wizard')"
          class="fixed inset-0 z-[90] flex items-center justify-center bg-black/45 p-4 backdrop-blur-xs"
          @click.self="closeWizardModal"
        >
          <div class="w-full max-w-2xl max-h-[88dvh] overflow-y-auto scrollbar-thin">
            <SetupWizardCard
              modal
              :draft="draft"
              :applying="applying"
              :demo-mode="DEMO_MODE"
              @apply="applyConfig"
              @dismiss="closeWizardModal"
              @select-group="selectGroup"
              @notify="showToast($event.message, $event.type)"
            />
          </div>
        </div>
      </Transition>
    </Teleport>

    <FloatingToast :message="toastMessage" :type="toastType" @close="closeToast" />
  </div>
</template>

<style scoped>
.settings-bar-pop-enter-active,
.settings-bar-pop-leave-active {
  transition:
    opacity 180ms ease,
    transform 220ms cubic-bezier(0.22, 1, 0.36, 1);
}

.settings-bar-pop-enter-from,
.settings-bar-pop-leave-to {
  opacity: 0;
  transform: translateY(10px);
}

.fade-modal-enter-active,
.fade-modal-leave-active {
  transition: opacity 180ms ease;
}

.fade-modal-enter-from,
.fade-modal-leave-to {
  opacity: 0;
}
</style>

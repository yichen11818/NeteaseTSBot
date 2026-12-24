import { computed, ref } from 'vue'
import { zhCN, type MessageKey } from './zh-CN'
import { zhTW } from './zh-TW'
import { enUS } from './en-US'
import { getHostPreferredLanguage, hostStorageKey, onHostLanguageChange } from '../hostRuntime'
import { jaJP } from './ja-JP'
import { koKR } from './ko-KR'
import { deDE } from './de-DE'
import { ruRU } from './ru-RU'
import {
  LAYOUT_LOCALIZED,
  PHRASE_TRANSLATIONS,
  SETTINGS_GROUP_LOCALIZED_LABELS,
  SKIN_LOCALIZED_NAMES,
  THEME_LOCALIZED_NAMES,
  toTraditionalZh,
  translatePhrase,
  type NonZhEnLocale,
} from './phrases'

export type { MessageKey } from './zh-CN'
export { PHRASE_TRANSLATIONS, toTraditionalZh } from './phrases'

export type LocaleId = 'zh-CN' | 'zh-TW' | 'en-US' | 'ja-JP' | 'ko-KR' | 'de-DE' | 'ru-RU'

export interface LocaleOption {
  id: LocaleId
  label: string
  shortLabel: string
  htmlLang: string
}

export const LOCALE_OPTIONS: readonly LocaleOption[] = [
  { id: 'zh-CN', label: '简体中文', shortLabel: '简中', htmlLang: 'zh-CN' },
  { id: 'zh-TW', label: '繁體中文', shortLabel: '繁中', htmlLang: 'zh-TW' },
  { id: 'en-US', label: 'English', shortLabel: 'EN', htmlLang: 'en' },
  { id: 'ja-JP', label: '日本語', shortLabel: '日本語', htmlLang: 'ja' },
  { id: 'ko-KR', label: '한국어', shortLabel: '한국어', htmlLang: 'ko' },
  { id: 'de-DE', label: 'Deutsch', shortLabel: 'DE', htmlLang: 'de' },
  { id: 'ru-RU', label: 'Русский', shortLabel: 'RU', htmlLang: 'ru' },
] as const

const STORAGE_KEY = hostStorageKey('tsbot-locale')

export const DICTIONARIES: Record<LocaleId, Record<MessageKey, string>> = {
  'zh-CN': zhCN,
  'zh-TW': zhTW,
  'en-US': enUS,
  'ja-JP': jaJP,
  'ko-KR': koKR,
  'de-DE': deDE,
  'ru-RU': ruRU,
}

function isNonZhEnLocale(loc: LocaleId): loc is NonZhEnLocale {
  return loc === 'ja-JP' || loc === 'ko-KR' || loc === 'de-DE' || loc === 'ru-RU'
}

export function normalizeLocale(raw: string | null | undefined): LocaleId | null {
  const val = String(raw || '').trim().toLowerCase().replace(/_/g, '-')
  if (!val) return null
  if (
    val === 'zh-tw' ||
    val === 'zh-hk' ||
    val === 'zh-mo' ||
    val === 'zh-hant' ||
    val.startsWith('zh-hant-') ||
    val === 'tw' ||
    val === 'hk' ||
    val === 'mo'
  ) {
    return 'zh-TW'
  }
  if (
    val === 'zh' ||
    val === 'zh-cn' ||
    val === 'zh-sg' ||
    val === 'zh-hans' ||
    val.startsWith('zh-hans-') ||
    val.startsWith('zh-')
  ) {
    return 'zh-CN'
  }
  if (val === 'ja' || val === 'jp' || val.startsWith('ja-')) return 'ja-JP'
  if (val === 'ko' || val === 'kr' || val.startsWith('ko-')) return 'ko-KR'
  if (val === 'de' || val.startsWith('de-')) return 'de-DE'
  if (val === 'ru' || val.startsWith('ru-')) return 'ru-RU'
  if (val === 'en' || val.startsWith('en-')) return 'en-US'
  return null
}

export function detectInitialLocale(
  search = typeof window !== 'undefined' ? window.location.search : '',
  stored = typeof window !== 'undefined' ? safeGetStorage(STORAGE_KEY) : null,
  browserLang = typeof navigator !== 'undefined' ? navigator.language : 'zh-CN',
): LocaleId {
  try {
    const params = new URLSearchParams(search)
    const queryLocale = normalizeLocale(params.get('lang') || params.get('locale'))
    if (queryLocale) return queryLocale
  } catch {
    // Ignore malformed query string
  }
  const saved = normalizeLocale(stored)
  if (saved) return saved
  const hostLocale = normalizeLocale(getHostPreferredLanguage())
  if (hostLocale) return hostLocale
  const nav = normalizeLocale(browserLang)
  if (nav) return nav
  return 'en-US'
}

function safeGetStorage(key: string): string | null {
  try {
    return window.localStorage.getItem(key)
  } catch {
    return null
  }
}

function safeSetStorage(key: string, value: string): void {
  try {
    window.localStorage.setItem(key, value)
  } catch {
    // Ignore storage quota/privacy restrictions
  }
}

export const locale = ref<LocaleId>('zh-CN')
/** Backward-compatible flag: true for all non-Chinese locales (en-US, ja-JP, ko-KR, de-DE, ru-RU). */
export const isEn = computed(() => locale.value !== 'zh-CN' && locale.value !== 'zh-TW')
export const isZh = computed(() => locale.value === 'zh-CN' || locale.value === 'zh-TW')
export const localeMeta = computed<LocaleOption>(
  () => LOCALE_OPTIONS.find((item) => item.id === locale.value) ?? LOCALE_OPTIONS[0],
)

function syncDocumentLang(next: LocaleId): void {
  if (typeof document !== 'undefined') {
    const meta = LOCALE_OPTIONS.find((item) => item.id === next)
    document.documentElement.lang = meta?.htmlLang ?? 'en'
  }
}

export function initI18n(): LocaleId {
  const detected = detectInitialLocale()
  locale.value = detected
  syncDocumentLang(detected)
  try {
    const params = new URLSearchParams(window.location.search)
    if (normalizeLocale(params.get('lang') || params.get('locale'))) {
      safeSetStorage(STORAGE_KEY, detected)
    }
  } catch {
    // ignore
  }
  onHostLanguageChange((lang) => {
    if (!normalizeLocale(safeGetStorage(STORAGE_KEY))) {
      const next = normalizeLocale(lang)
      if (next) {
        locale.value = next
        syncDocumentLang(next)
      }
    }
  })
  return detected
}

export function setLocale(next: LocaleId): void {
  locale.value = next
  safeSetStorage(STORAGE_KEY, next)
  syncDocumentLang(next)
}

export function toggleLocale(): LocaleId {
  const next: LocaleId = isZh.value ? 'en-US' : 'zh-CN'
  setLocale(next)
  return next
}

export function t(key: MessageKey, params?: Record<string, string | number>): string {
  const dict = DICTIONARIES[locale.value] || enUS
  let template: string = dict[key] ?? enUS[key] ?? zhCN[key] ?? key
  if (params) {
    for (const [k, v] of Object.entries(params)) {
      template = template.replace(new RegExp(`\\{${k}\\}`, 'g'), String(v))
    }
  }
  return template
}

/**
 * Multi-locale inline helper for component-local copy.
 * - zh-CN: Simplified Chinese (`zh`)
 * - zh-TW: Traditional Chinese via `toTraditionalZh(zh)`
 * - en-US: English (`en`)
 * - ja-JP / ko-KR / de-DE / ru-RU: localized phrase translation with English fallback (never Chinese)
 */
export function bi(zh: string, en: string): string {
  const current = locale.value
  if (current === 'zh-CN') return zh
  if (current === 'zh-TW') return toTraditionalZh(zh)
  if (current === 'en-US') return en
  return translatePhrase(current, en)
}

export function useI18n() {
  return {
    locale,
    isEn,
    isZh,
    localeMeta,
    locales: LOCALE_OPTIONS,
    t,
    bi,
    setLocale,
    toggleLocale,
  }
}

export const THEME_EN: Record<string, { name: string; summary: string }> = {
  light: { name: 'Light', summary: 'Crisp cloud-white canvas with classic cobalt blue accents.' },
  dark: { name: 'Dark', summary: 'Carbon slate night mode with soft sky-blue accents.' },
  forest: { name: 'Tundra', summary: 'Misty sage canvas paired with deep pine-green accents.' },
  midnight: { name: 'Midnight', summary: 'Deep indigo-violet surface with electric purple highlights.' },
  lotus: { name: 'Lotus', summary: 'Soft warm petal neutral with muted plum accents.' },
  ember: { name: 'Ember', summary: 'Charcoal backdrop glowing with warm amber-orange highlights.' },
  indigo: { name: 'Indigo', summary: 'Airy lavender-gray surface with vivid royal indigo accents.' },
  harbor: { name: 'Harbor', summary: 'Deep oceanic slate paired with crisp cyan-teal highlights.' },
  sakura: { name: 'Sakura', summary: 'Blush-tinted light theme with rose-pink interactive accents.' },
  opal: { name: 'Opal', summary: 'Clean glacial porcelain surface with mineral teal accents.' },
  emerald: { name: 'Emerald', summary: 'Dark obsidian spruce paired with bright jade highlights.' },
  peach: { name: 'Peach', summary: 'Sunlit apricot cream surface with warm coral accents.' },
  tide: { name: 'Tide', summary: 'Clear coastal white paired with azure ocean accents.' },
  orchid: { name: 'Orchid', summary: 'Velvet dark plum surface with luminous orchid highlights.' },
  sunset: { name: 'Sunset', summary: 'Dusk mahogany dark surface with golden-coral highlights.' },
  bloom: { name: 'Midnight Bloom', summary: 'Twilight obsidian surface accented with vibrant magenta.' },
}

export const SKIN_EN: Record<string, { name: string; summary: string }> = {
  classic: { name: 'Classic', summary: 'Original player backdrop with soft blurred album cover.' },
  flow: { name: 'Flow', summary: 'OKLab domain-warped iridescent liquid gradient shader.' },
  sky: { name: 'Sky', summary: 'Multi-layer parallax clouds with serene daylight glow.' },
  aurora: { name: 'Aurora', summary: 'Flowing northern-lights ribbon shader over deep night sky.' },
  mesh: { name: 'Mesh', summary: 'Dreamy soft-focus multi-stop ambient mesh gradient.' },
}

export const LAYOUT_EN: Record<string, { name: string; shortName: string; summary: string }> = {
  split: { name: 'Classic Split', shortName: 'Split', summary: 'Album artwork & frosted card on left, synced lyrics on right.' },
  stage: { name: 'Center Stage', shortName: 'Stage', summary: 'Centered editorial artwork stage with serif title & transport.' },
  amll: { name: 'Liquid Lyrics', shortName: 'AMLL', summary: 'Liquid Glass parallax cover, wave bars & smooth word-sweep lyrics.' },
  vinyl: { name: 'Vinyl Turntable', shortName: 'Vinyl', summary: '12-inch spinning vinyl record, tonearm drop & accompanying lyrics.' },
  deck: { name: 'Hi-Fi Cassette', shortName: 'Deck', summary: 'Transparent CrO2 cassette reel progress & 14-segment LED VU meters.' },
}

export const SOURCE_EN: Record<string, { zh: string; en: string }> = {
  netease: { zh: '网易云', en: 'Netease' },
  qqmusic: { zh: 'QQ音乐', en: 'QQ Music' },
  kugou: { zh: '酷狗', en: 'Kugou' },
  jellyfin: { zh: 'Jellyfin', en: 'Jellyfin' },
  bilibili: { zh: 'B站', en: 'Bilibili' },
  ytdlp: { zh: 'yt-dlp', en: 'yt-dlp' },
  url: { zh: '直链', en: 'Stream' },
  local: { zh: '本地', en: 'Local' },
  upload: { zh: '上传', en: 'Upload' },
}

export function formatSourceBadge(source: string | undefined | null): string {
  const key = String(source || '').toLowerCase()
  const entry = SOURCE_EN[key]
  if (!entry) return key ? key.toUpperCase() : ''
  return bi(entry.zh, entry.en)
}

export const SETTINGS_GROUP_EN: Record<string, { label: string; summary: string; description: string }> = {
  recovery: { label: 'Playback Recovery', summary: 'Retries & cooldown', description: '' },
  teamspeak: { label: 'TeamSpeak Connection', summary: 'Server, channel & profile', description: '' },
  diagnostics: { label: 'Diagnostics & Audio Test', summary: 'Checks & 3s test tone', description: '' },
  maintenance: { label: 'Backup & Updates', summary: 'Version check & backup', description: '' },
  discord: { label: 'Discord Voice', summary: 'Token, channels & commands', description: '' },
  commands: { label: 'Chat Commands', summary: 'Prefixes & aliases', description: '' },
  authorization: { label: 'Music Accounts', summary: 'Platform sign-in', description: '' },
  music_netease: { label: 'Netease Cloud Music', summary: 'API URL & quality', description: '' },
  music_qqmusic: { label: 'QQ Music', summary: 'Quality & auto-renew', description: '' },
  music_kugou: { label: 'Kugou Music', summary: 'Source & quality', description: '' },
  music_jellyfin: { label: 'Jellyfin Library', summary: 'Server & auth', description: '' },
  voice_behavior: { label: 'Voice Behavior', summary: 'Ducking, loudnorm & notices', description: '' },
  queue_behavior: { label: 'Queue & Uploads', summary: 'Queue & local uploads', description: '' },
  radio: { label: 'Endless Radio', summary: 'Auto-continue playback', description: '' },
  music_universal: { label: 'Universal Sources', summary: 'yt-dlp, Spotify & local', description: '' },
  audio: { label: 'Output Audio FX', summary: 'Presets & real-time FX', description: '' },
  music: { label: 'Bilibili & Cache', summary: 'Limits & audio cache', description: '' },
  web: { label: 'Branding', summary: 'Name & icon', description: '' },
  backend: { label: 'Services & Logs', summary: 'gRPC, buffer & logs', description: '' },
  access: { label: 'External API', summary: 'Bearer tokens', description: '' },
  serverquery: { label: 'ServerQuery', summary: 'Legacy TS3 admin API', description: '' },
  levels: { label: 'TS6 Level System', summary: 'Online time & groups', description: '' },
  bots: { label: 'Multi-Bot Instances', summary: 'Manage bot instances', description: '' },
}

export const SETTINGS_FIELD_EN: Record<string, { label: string; help?: string }> = {
  'web.app_name': { label: 'Console Display Name' },
  'web.log_level': { label: 'Web Log Level' },
  'backend.bot_locale': { label: 'Bot Chat Reply Language' },
  'backend.netease_enabled': { label: 'Enable Netease Cloud Music' },
  'backend.netease_api_base': { label: 'Netease API URL' },
  'backend.netease_default_quality': { label: 'Default Audio Quality', help: 'auto picks highest available; applies to new tracks.' },
  'backend.netease_random_cn_ip': { label: 'Random CN IP (randomCNIP)', help: 'Helps reduce risk-control errors on overseas hosts.' },
  'backend.netease_unblock_enabled': { label: 'Auto-Unblock Grey & VIP Previews', help: 'Match full streams when tracks are restricted.' },
  'backend.netease_unblock_sources': { label: 'Unblock Source Priority', help: 'Comma-separated, e.g. pyncmd,kuwo,kugou,qq.' },
  'backend.qqmusic_enabled': { label: 'Enable QQ Music' },
  'backend.qqmusic_default_quality': { label: 'Default Audio Quality', help: 'Applies to new tracks.' },
  'backend.qqmusic_auto_renew_enabled': { label: 'Auto-Renew QR Session', help: 'QR login only; manual cookies are not renewed.' },
  'backend.kugou_enabled': { label: 'Enable Kugou Music' },
  'backend.kugou_default_quality': { label: 'Kugou Default Quality', help: 'flac/high requires VIP.' },
  'backend.jellyfin_enabled': { label: 'Enable Jellyfin Library' },
  'backend.jellyfin_url': { label: 'Server URL', help: 'e.g. http://192.168.1.10:8096 (no trailing slash).' },
  'backend.jellyfin_auth_mode': { label: 'Authentication Mode' },
  'backend.jellyfin_api_key': { label: 'API Key' },
  'backend.jellyfin_user_id': { label: 'User ID' },
  'backend.jellyfin_username': { label: 'Username' },
  'backend.jellyfin_password': { label: 'Password' },
  'backend.jellyfin_quality': { label: 'Playback Quality', help: 'direct plays original files; others transcode.' },
  'voice.ducking_enabled': { label: 'Voice Ducking', help: 'Lower music volume while members speak.' },
  'voice.ducking_volume_percent': { label: 'Ducked Volume (%)', help: '0–100, default 30%.' },
  'voice.ducking_attack_ms': { label: 'Ducking Attack (ms)' },
  'voice.ducking_hold_ms': { label: 'Ducking Hold (ms)' },
  'voice.ducking_release_ms': { label: 'Ducking Release (ms)' },
  'voice.auto_pause_empty_channel': { label: 'Auto-Pause Empty Channel', help: 'Resumes when someone rejoins.' },
  'voice.loudnorm_enabled': { label: 'Loudness Normalization', help: 'Balance volume across tracks.' },
  'backend.chat_announce_enabled': { label: 'Automated Channel Notices', help: 'Direct command replies still respond when off.' },
  'backend.remove_played_from_queue': { label: 'Remove Track After Playback', help: 'Preserved in repeat modes; still logged in History.' },
  'backend.saved_queues_enabled': { label: 'Saved Queues', help: 'Web UI and !save / !load / !queues.' },
  'backend.auto_resume_queue_on_startup': { label: 'Auto-Resume Queue on Restart' },
  'backend.upload_media_enabled': { label: 'Web Media Uploads', help: 'Temporary audio/video upload; auto-cleaned after play.' },
  'backend.upload_media_max_mb': { label: 'Max Upload Size (MiB)', help: 'Range 5–2048 MiB.' },
  'backend.ytdlp_enabled': { label: 'Enable yt-dlp Source' },
  'backend.direct_url_enabled': { label: 'Enable Direct URL / Web Radio' },
  'backend.local_music_enabled': { label: 'Enable Local Audio Library' },
  'backend.local_music_dir': { label: 'Local Music Directory', help: 'Supports sidecar .lrc lyrics.' },
  'backend.direct_url_allow_private': { label: 'Allow Private / LAN URLs', help: 'Enable only for trusted LAN streams.' },
  'backend.spotify_bridge_enabled': { label: 'Spotify Link Bridge', help: 'Resolve Spotify URLs via available sources.' },
  'backend.spotify_bridge_target': { label: 'Spotify Bridge Target' },
  'backend.ytdlp_sponsorblock_enabled': { label: 'YouTube SponsorBlock', help: 'Skip sponsors and non-music segments.' },
  'backend.ytdlp_sponsorblock_categories': { label: 'SponsorBlock Categories', help: 'Comma-separated, e.g. sponsor,intro,outro.' },
  'backend.chat_command_prefix': { label: 'Chat Command Prefix', help: 'Comma-separated, e.g. !,.,/.' },
  'backend.chat_command_require_prefix': { label: 'Require Command Prefix', help: 'Prevent normal chat from triggering commands.' },
  'backend.chat_command_overrides': { label: 'Chat Command Overrides (JSON)' },
  'backend.ytdlp_max_duration_minutes': { label: 'yt-dlp Max Duration (min)' },
  'backend.ytdlp_max_playlist_items': { label: 'yt-dlp Playlist Limit' },
  'backend.ytdlp_audio_cache_ttl_hours': { label: 'yt-dlp Cache TTL (hours)' },
  'backend.ytdlp_audio_cache_max_mb': { label: 'yt-dlp Cache Cap (MiB)' },
  'backend.ytdlp_proxy': { label: 'yt-dlp Proxy URL', help: 'e.g. http://127.0.0.1:7890.' },
  'backend.ytdlp_cookies_file': { label: 'yt-dlp Cookies File Path', help: 'Netscape format; pasted cookies below take precedence.' },
  'backend.ytdlp_cookies': { label: 'yt-dlp Cookies Content', help: 'Netscape format text.' },
  'backend.voice_grpc_addr': { label: 'Voice gRPC Address', help: '127.0.0.1:50051 locally, voice-service:50051 in Docker.' },
  'backend.log_level': { label: 'Backend Log Level' },
  'backend.log_file': { label: 'Backend Log File' },
  'backend.api_tokens': { label: 'External API Tokens', help: 'Comma-separated.' },
  'backend.bilibili_enabled': { label: 'Enable Bilibili Source' },
  'backend.bilibili_max_duration_minutes': { label: 'Max Duration (min)', help: '0 = unlimited.' },
  'backend.bilibili_audio_cache_ttl_hours': { label: 'Cache TTL (hours)' },
  'backend.bilibili_audio_cache_max_mb': { label: 'Cache Cap (MiB)' },
  'backend.bilibili_audio_partial_ttl_minutes': { label: 'Incomplete Download TTL (min)' },
  'backend.audio_fx_admin_only': { label: 'Restrict Audio FX to Admins', help: 'Hides FX controls from non-admin visitors.' },
  'backend.playback_recovery_enabled': { label: 'Automatic Playback Recovery', help: 'Retry temporary source errors.' },
  'backend.playback_retry_count': { label: 'Retry Attempts', help: 'Excludes first attempt; 0 runs exhausted action.' },
  'backend.playback_retry_initial_delay_seconds': { label: 'Initial Retry Delay (sec)' },
  'backend.playback_retry_max_delay_seconds': { label: 'Max Retry Delay (sec)', help: 'Must be >= initial delay.' },
  'backend.playback_exhausted_action': { label: 'Action After Retries Exhausted', help: 'SKIP skips temporarily; WAIT retries after cooldown.' },
  'backend.playback_cooldown_seconds': { label: 'Cooldown Duration (sec)' },
  'backend.playback_failed_tracks_before_cooldown': { label: 'Failures Before Cooldown' },
  'voice.ts3_host': { label: 'TeamSpeak Host', help: 'Domain or IP without http://.' },
  'voice.ts3_port': { label: 'TeamSpeak Port', help: 'UDP voice port, default 9987.' },
  'voice.ts3_nickname': { label: 'Bot Nickname' },
  'voice.ts3_server_password': { label: 'Server Password' },
  'voice.ts3_channel_id': { label: 'Channel ID', help: 'Use ID or Path; blank joins default channel.' },
  'voice.ts3_channel_path': { label: 'Channel Path' },
  'voice.ts3_channel_password': { label: 'Channel Password' },
  'voice.ts3_identity_file': { label: 'Identity File' },
  'voice.ts3_identity': { label: 'Identity Content', help: 'Leave blank to use file above.' },
  'voice.ts3_avatar_enabled': { label: 'Enable Bot Avatar Upload' },
  'voice.ts3_dynamic_cover_avatar': { label: 'Sync Album Cover as Avatar', help: 'Restores static avatar when stopped.' },
  'backend.ts_description_sync_enabled': { label: 'Sync Now-Playing to Description' },
  'voice.allow_direct_description': { label: 'Allow Direct Description Update' },
  'voice.description_title': { label: 'Client Description Title' },
  'voice.description_intro': { label: 'Client Description Intro' },
  'voice.serverquery_user': { label: 'ServerQuery Username' },
  'voice.serverquery_password': { label: 'ServerQuery Password' },
  'voice.serverquery_host': { label: 'ServerQuery Host' },
  'voice.serverquery_port': { label: 'ServerQuery Port', help: 'TCP port, default 10011.' },
  'voice.serverquery_sid': { label: 'Virtual Server SID' },
  'voice.serverquery_use_port': { label: 'Voice Port Mapping' },
  'voice.log_level': { label: 'Voice Log Level' },
  'voice.pcm_buffer_seconds': { label: 'PCM Prefetch Buffer (sec)', help: '1–30s; does not limit track length.' },
  'voice.state_file': { label: 'Playback State File' },
  'voice.driver': { label: 'Voice Driver' },
  'voice.discord_token': { label: 'Discord Bot Token', help: 'Enable Message Content Intent in Developer Portal.' },
  'voice.discord_guild_id': { label: 'Guild (Server) ID', help: 'Optional; scopes to one server.' },
  'voice.discord_voice_channel_id': { label: 'Default Voice Channel ID', help: 'Auto-join on startup, or use !join.' },
  'voice.discord_text_channel_id': { label: 'Default Text Channel ID', help: 'Blank replies in the invoking channel.' },
  'voice.discord_command_prefix': { label: 'Discord Command Prefix', help: 'Comma-separated, default !.' },
  'voice.discord_auto_join_enabled': { label: 'Auto-Join Caller Voice Channel' },
  'voice.discord_voice_status_enabled': { label: 'Show Track in Voice Status' },
  'voice.discord_slash_commands_enabled': { label: 'Enable Slash Commands (/play)' },
  'voice.discord_embed_player_enabled': { label: 'Enable Embed Player Card', help: 'Updates Now Playing card with controls in place.' },
  'voice.discord_auto_leave_seconds': { label: 'Auto-Leave Timeout (sec)', help: '0 keeps the bot connected.' },
  'backend.levels_enabled': { label: 'Enable TS6 Level System', help: 'Auto-assign groups by online hours.' },
  'backend.levels_webquery_url': { label: 'WebQuery URL' },
  'backend.levels_api_key': { label: 'WebQuery API Key' },
  'backend.levels_server_id': { label: 'Virtual Server ID' },
  'backend.levels_poll_seconds': { label: 'Polling Interval (sec)', help: '5–3600s, default 60.' },
  'backend.levels_db': { label: 'Level Database Path' },
  'backend.levels_thresholds': { label: 'Level Thresholds (JSON)', help: 'Hours to group ID, e.g. {"1": 20, "10": 21}.' },
  'backend.levels_protected_groups': { label: 'Protected Group IDs', help: 'Comma-separated admin groups.' },
  'backend.levels_excluded_uids': { label: 'Excluded Client UIDs', help: 'Comma-separated.' },
  'backend.levels_afk_channels': { label: 'AFK Channel IDs', help: 'Comma-separated.' },
  'backend.radio_enabled': { label: 'Enable Endless Radio', help: 'Auto-continue when queue empties.' },
  'backend.radio_mode': { label: 'Radio Source' },
  'backend.radio_fallback_playlist': { label: 'Fallback Playlist ID or URL', help: 'NetEase playlist ID or URL.' },
  'backend.radio_avoid_repeat_count': { label: 'Anti-Repeat Window (tracks)', help: '0 disables, default 30.' },
}

export const SETTINGS_OPTION_LABELS: Record<string, Record<string, { zh: string; en: string }>> = {
  'backend.spotify_bridge_target': {
    auto: { zh: '自动选择（优先可用音源 / yt-dlp）', en: 'Auto (best available / yt-dlp)' },
    ytdlp: { zh: 'YouTube / yt-dlp', en: 'YouTube / yt-dlp' },
    netease: { zh: '网易云音乐', en: 'Netease Cloud Music' },
    qqmusic: { zh: 'QQ 音乐', en: 'QQ Music' },
    kugou: { zh: '酷狗音乐', en: 'Kugou Music' },
  },
  'backend.radio_mode': {
    similar_song: { zh: '相似歌曲电台（按上一首自动延伸）', en: 'Similar Songs Radio (from last played)' },
    personal_fm: { zh: '网易云私人 FM（需登录网易云）', en: 'NetEase Personal FM (login required)' },
    playlist: { zh: '指定兜底歌单随机续播', en: 'Fallback Playlist Shuffle' },
  },
  'backend.bot_locale': {
    'zh-CN': { zh: '简体中文 (zh-CN)', en: '简体中文 (zh-CN)' },
    'zh-TW': { zh: '繁體中文 (zh-TW)', en: '繁體中文 (zh-TW)' },
    'en-US': { zh: 'English (en-US)', en: 'English (en-US)' },
    'ja-JP': { zh: '日本語 (ja-JP)', en: '日本語 (ja-JP)' },
    'ko-KR': { zh: '한국어 (ko-KR)', en: '한국어 (ko-KR)' },
    'de-DE': { zh: 'Deutsch (de-DE)', en: 'Deutsch (de-DE)' },
    'ru-RU': { zh: 'Русский (ru-RU)', en: 'Русский (ru-RU)' },
  },
}

export function formatSettingOption(fieldKey: string, option: string): string {
  const entry = SETTINGS_OPTION_LABELS[fieldKey]?.[option]
  if (!entry) return option
  if (fieldKey === 'backend.bot_locale') return entry.en
  return bi(entry.zh, entry.en)
}

export function translateTheme(id: string, fallbackName: string, fallbackSummary: string) {
  const current = locale.value
  if (current === 'zh-CN') return { name: fallbackName, summary: fallbackSummary }
  if (current === 'zh-TW') {
    return {
      name: toTraditionalZh(fallbackName),
      summary: toTraditionalZh(fallbackSummary),
    }
  }
  const en = THEME_EN[id]
  if (isNonZhEnLocale(current)) {
    const localizedName = THEME_LOCALIZED_NAMES[current]?.[id]
    return {
      name: localizedName ?? en?.name ?? fallbackName,
      summary: en?.summary ?? fallbackSummary,
    }
  }
  return en ?? { name: fallbackName, summary: fallbackSummary }
}

export function getThemeLabel(id: string, fallbackName = id, fallbackSummary = '') {
  return translateTheme(id, fallbackName, fallbackSummary)
}

export function translateSkin(id: string, fallbackName: string, fallbackSummary: string) {
  const current = locale.value
  if (current === 'zh-CN') return { name: fallbackName, summary: fallbackSummary }
  if (current === 'zh-TW') {
    return {
      name: toTraditionalZh(fallbackName),
      summary: toTraditionalZh(fallbackSummary),
    }
  }
  const en = SKIN_EN[id]
  if (isNonZhEnLocale(current)) {
    const localizedName = SKIN_LOCALIZED_NAMES[current]?.[id]
    return {
      name: localizedName ?? en?.name ?? fallbackName,
      summary: en?.summary ?? fallbackSummary,
    }
  }
  return en ?? { name: fallbackName, summary: fallbackSummary }
}

export function translateLayout(id: string, fallbackName: string, fallbackShort: string, fallbackSummary: string) {
  const current = locale.value
  if (current === 'zh-CN') {
    return { name: fallbackName, shortName: fallbackShort, summary: fallbackSummary }
  }
  if (current === 'zh-TW') {
    return {
      name: toTraditionalZh(fallbackName),
      shortName: toTraditionalZh(fallbackShort),
      summary: toTraditionalZh(fallbackSummary),
    }
  }
  const en = LAYOUT_EN[id]
  if (isNonZhEnLocale(current)) {
    const localized = LAYOUT_LOCALIZED[current]?.[id]
    return {
      name: localized?.name ?? en?.name ?? fallbackName,
      shortName: localized?.shortName ?? en?.shortName ?? fallbackShort,
      summary: en?.summary ?? fallbackSummary,
    }
  }
  return en ?? { name: fallbackName, shortName: fallbackShort, summary: fallbackSummary }
}

export function getSettingsGroupText(
  id: string,
  fallback: { label: string; summary: string; description: string },
): { label: string; summary: string; description: string } {
  const current = locale.value
  if (current === 'zh-CN') return fallback
  if (current === 'zh-TW') {
    return {
      label: toTraditionalZh(fallback.label),
      summary: toTraditionalZh(fallback.summary),
      description: toTraditionalZh(fallback.description),
    }
  }
  const en = SETTINGS_GROUP_EN[id]
  if (isNonZhEnLocale(current)) {
    const localizedLabel = SETTINGS_GROUP_LOCALIZED_LABELS[current]?.[id]
    return {
      label: localizedLabel ?? en?.label ?? fallback.label,
      summary: en?.summary ?? fallback.summary,
      description: en?.description ?? fallback.description,
    }
  }
  return en ?? fallback
}

export function getSettingsFieldText(
  key: string,
  fallback: { label: string; help?: string },
): { label: string; help: string } {
  const current = locale.value
  if (current === 'zh-CN') {
    return { label: fallback.label, help: fallback.help ?? '' }
  }
  if (current === 'zh-TW') {
    return {
      label: toTraditionalZh(fallback.label),
      help: fallback.help ? toTraditionalZh(fallback.help) : '',
    }
  }
  const en = SETTINGS_FIELD_EN[key]
  if (en) {
    const enLabel = en.label || fallback.label
    return {
      label: isNonZhEnLocale(current) ? translatePhrase(current, enLabel) : enLabel,
      help: en.help ?? '',
    }
  }
  const fallbackLabel = fallback.label
  const fallbackHelp = fallback.help ?? ''
  return {
    label: isNonZhEnLocale(current) ? translatePhrase(current, fallbackLabel) : fallbackLabel,
    help: /[\u4e00-\u9fff]/.test(fallbackHelp) ? '' : fallbackHelp,
  }
}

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
  recovery: {
    label: 'Playback Recovery',
    summary: 'Retries, temporary skips & cooldown',
    description: 'Automatically recover from temporary source failures. Changes apply to new failures without interrupting active playback.',
  },
  teamspeak: {
    label: 'TeamSpeak Connection',
    summary: 'Server, channel & bot profile',
    description: 'Configure the target TS3/TS6 server, channel, nickname, avatar upload, and client description.',
  },
  diagnostics: {
    label: 'Diagnostics & Audio Test',
    summary: 'Health check, 3s test tone & report',
    description: 'Verify backend, encryption key, Voice gRPC, TeamSpeak/Discord session, and optional NetEase API, play a 3-second test chime, and copy a sanitized report.',
  },
  maintenance: {
    label: 'Backup, Migration & Updates',
    summary: 'Release check, changelog & one-click backup',
    description: 'Check the latest GitHub Release and upgrade summary, and export or restore single-instance or multi-bot migration archives across Windows, NAS, and Docker.',
  },
  discord: {
    label: 'Discord Voice Driver',
    summary: 'Bot token, slash commands, embeds & DAVE E2EE',
    description: 'Use docker-compose.discord.yml to run the drop-in Discord gRPC voice service with mandatory DAVE E2EE, /slash commands, embed player cards, and auto-leave.',
  },
  commands: {
    label: 'Chat Commands',
    summary: 'Prefixes, aliases & command toggles',
    description: 'Customize TeamSpeak and Discord chat command prefixes, trigger aliases, and enable or disable individual commands.',
  },
  authorization: {
    label: 'Music Accounts',
    summary: 'Netease, QQ Music & Bilibili login',
    description: 'Link platform accounts for personal playlists, likes, and membership-tier audio quality.',
  },
  music_netease: {
    label: 'Netease Cloud Music',
    summary: 'External API URL & default quality',
    description: 'Configure your NeteaseCloudMusicApi endpoint and default playback quality for newly queued tracks.',
  },
  music_qqmusic: {
    label: 'QQ Music',
    summary: 'Quality & managed auto-renewal',
    description: 'Built-in adapter supporting M4A, MP3 128, and MP3 320 with optional 24h managed session auto-renewal.',
  },
  music_kugou: {
    label: 'Kugou Music',
    summary: 'Built-in direct adapter & quality',
    description: 'Self-contained Kugou direct adapter with search, KRC lyrics decoding, and optional QR login.',
  },
  music_jellyfin: {
    label: 'Jellyfin Library',
    summary: 'Self-hosted media library & Instant Mix',
    description: 'Connect your Jellyfin server for search, albums, playlists, synced lyrics, Instant Mix radio, and PlayCount scrobbling.',
  },
  voice_behavior: {
    label: 'Voice Behavior',
    summary: 'Voice ducking, loudnorm, auto-pause & announcements',
    description: 'Balance track loudness (EBU R128), duck music volume when channel members speak, auto-pause when everyone leaves, and toggle automated channel chat notices.',
  },
  queue_behavior: {
    label: 'Queue & Uploads',
    summary: 'Auto-remove played, saved queues, resume & uploads',
    description: 'Configure auto-removal of finished tracks, saved queue presets, automatic queue resume after restart, and browser drag-and-drop media uploads.',
  },
  radio: {
    label: 'Endless Radio',
    summary: 'Auto-continue when queue empties (FM / Similar / Playlist)',
    description: 'Disabled by default. Automatically picks the next track from NetEase Personal FM, similar songs, or a fallback playlist whenever the queue runs empty.',
  },
  music_universal: {
    label: 'Universal Sources',
    summary: 'yt-dlp, Spotify bridge, SponsorBlock & local files',
    description: 'Configure Spotify link bridging, YouTube SponsorBlock skipping, local music library root, direct URL SSRF policy, and yt-dlp limits, proxy, and optional cookies.',
  },
  audio: {
    label: 'Output Audio FX',
    summary: 'One-click presets, bass, reverb, pan & width',
    description: 'Switch real-time audio presets or fine-tune channel audio effects; changes apply immediately for all listeners.',
  },
  music: {
    label: 'Bilibili & Cache',
    summary: 'Source toggle, max duration & cache limits',
    description: 'Enable or disable the built-in Bilibili source and configure playback duration limits and audio cache retention.',
  },
  web: {
    label: 'Branding',
    summary: 'App name & browser icon',
    description: 'Customize the console title and favicon shown in browser tabs.',
  },
  backend: {
    label: 'Services & Logs',
    summary: 'gRPC address, buffer & diagnostics',
    description: 'Configure backend-to-voice gRPC address, PCM prefetch buffer, log levels, and playback state file.',
  },
  access: {
    label: 'External API',
    summary: 'Bearer tokens for bots & scripts',
    description: 'Manage comma-separated Bearer tokens for calling /external/* OpenAPI endpoints.',
  },
  serverquery: {
    label: 'ServerQuery (Legacy)',
    summary: 'Optional TS3 ServerQuery fallback',
    description: 'Optional legacy TS3 ServerQuery credentials used only when direct description updates are unavailable.',
  },
  levels: {
    label: 'TS6 Level System',
    summary: 'Online time tracking & auto server groups',
    description: 'Poll online clients via TeamSpeak 6 WebQuery to track cumulative active hours and automatically grant server groups by threshold.',
  },
  bots: {
    label: 'Multi-Bot Instances',
    summary: 'Add, start, stop & delete bots in WebUI',
    description: 'Dynamically create and manage isolated TS3/TS6/Discord bot instances directly from the browser without editing Docker Compose (built into All-in-One Docker & Portable bundles).',
  },
}

export const SETTINGS_FIELD_EN: Record<string, { label: string; help?: string }> = {
  'web.app_name': { label: 'Console Display Name' },
  'web.log_level': { label: 'Web Log Level', help: 'Controls browser console verbosity.' },
  'backend.bot_locale': {
    label: 'Bot Chat Reply Language',
    help: 'Language used for TeamSpeak & Discord bot chat replies, channel announcements, and embed cards.',
  },
  'backend.netease_enabled': { label: 'Enable Netease Cloud Music', help: 'Enable or disable NetEase Cloud Music search and playback; hides its tab in Search when disabled.' },
  'backend.netease_api_base': { label: 'Netease API URL', help: 'URL of your NeteaseCloudMusicApi instance (e.g. http://ncm-api:3000/).' },
  'backend.netease_default_quality': { label: 'Default Audio Quality', help: 'auto picks highest available (up to Master / Vivid Surround) with automatic fallback on risk control.' },
  'backend.netease_random_cn_ip': { label: 'Random Mainland CN IP (randomCNIP)', help: 'Attach randomCNIP=true to NetEase API requests (requires MFC-Creations/NeteaseCloudMusicApi) to reduce -460/-462 risk errors on overseas servers.' },
  'backend.netease_unblock_enabled': { label: 'Auto-Unblock Grey & 30s VIP Trial Tracks', help: 'When NetEase returns a region/copyright-blocked track or 30s VIP preview, automatically call /song/url/match to resolve a full playable stream.' },
  'backend.netease_unblock_sources': { label: 'Unblock Source Priority (Optional)', help: 'Comma-separated UnblockNeteaseMusic sources (e.g. pyncmd,kuwo,kugou,qq,migu); leave blank to use API server defaults.' },
  'backend.qqmusic_enabled': { label: 'Enable QQ Music', help: 'Enable or disable QQ Music search and playback; hides its tab in Search when disabled.' },
  'backend.qqmusic_default_quality': { label: 'Default Audio Quality', help: 'Applies to newly queued tracks (M4A, MP3 128, MP3 320).' },
  'backend.qqmusic_auto_renew_enabled': { label: 'Managed Auto-Renewal', help: 'Automatically renew QR-authorized QQ credentials every 24h or before expiry.' },
  'backend.kugou_enabled': { label: 'Enable Kugou Music', help: 'Built-in direct Kugou provider with search, KRC lyrics decoding, and optional QR login.' },
  'backend.kugou_default_quality': { label: 'Kugou Default Quality', help: '128/320 MP3 or flac/high lossless (VIP required).' },
  'backend.jellyfin_enabled': { label: 'Enable Jellyfin Library', help: 'Enable self-hosted Jellyfin server as a music source.' },
  'backend.jellyfin_url': { label: 'Jellyfin Server URL', help: 'Base URL such as http://192.168.1.10:8096 or https://jellyfin.example.com.' },
  'backend.jellyfin_auth_mode': { label: 'Authentication Mode', help: 'Use API Key + User ID, or username/password token login.' },
  'backend.jellyfin_api_key': { label: 'Jellyfin API Key', help: 'Created under Jellyfin Dashboard -> API Keys.' },
  'backend.jellyfin_user_id': { label: 'Jellyfin User ID', help: 'Found in the Jellyfin user profile URL userId parameter.' },
  'backend.jellyfin_username': { label: 'Jellyfin Username', help: 'Used in userpass authentication mode.' },
  'backend.jellyfin_password': { label: 'Jellyfin Password', help: 'Used in userpass authentication mode.' },
  'backend.jellyfin_quality': { label: 'Jellyfin Playback Quality', help: 'direct streams original files without transcoding; 320/192/128 transcodes server-side.' },
  'voice.ducking_enabled': { label: 'Enable Voice Ducking', help: 'Smoothly lower music volume while channel members are speaking.' },
  'voice.ducking_volume_percent': { label: 'Ducked Volume (%)', help: 'Target music volume percentage during speech (0-100, default 30%).' },
  'voice.ducking_attack_ms': { label: 'Ducking Attack (ms)', help: 'Ramp-down duration when speech begins (default 50ms).' },
  'voice.ducking_hold_ms': { label: 'Ducking Hold (ms)', help: 'Hold duration after speech pauses before ramping back up (default 700ms).' },
  'voice.ducking_release_ms': { label: 'Ducking Release (ms)', help: 'Ramp-up duration after speech ends (default 500ms).' },
  'voice.auto_pause_empty_channel': { label: 'Auto-Pause Empty Channel', help: 'Automatically pause when no listeners remain in the channel and resume when someone returns.' },
  'voice.loudnorm_enabled': { label: 'Loudness Normalization (Loudnorm)', help: 'Automatically balance perceived volume across tracks and sources (EBU R128) to prevent sudden loudness jumps.' },
  'backend.chat_announce_enabled': { label: 'Automated Channel Announcements', help: 'Enable automated channel text broadcasts (track notices, unplayable or error skip notifications); direct replies to user chat commands still respond.' },
  'backend.remove_played_from_queue': { label: 'Remove Track from Queue After Playback', help: 'Automatically remove each track from the queue after it finishes or is skipped (preserved in Repeat All / Repeat One modes; still recorded in History).' },
  'backend.saved_queues_enabled': { label: 'Enable Saved Queues', help: 'Save, replace, or append named queue presets from the Queue view or chat (!save / !load / !queues).' },
  'backend.auto_resume_queue_on_startup': { label: 'Auto-Resume Queue on Restart', help: 'Resume playback from the head of the persisted queue after a service restart.' },
  'backend.upload_media_enabled': { label: 'Enable Web Media Uploads', help: 'Allow drag-and-drop audio/video uploads for temporary playback (video audio tracks are auto-extracted).' },
  'backend.upload_media_max_mb': { label: 'Max Upload Size (MiB)', help: 'Maximum size per uploaded audio/video file (5-2048 MiB).' },
  'backend.ytdlp_enabled': { label: 'Enable yt-dlp Source', help: 'Enable yt-dlp source (YouTube, SoundCloud, and 1,000+ supported sites); hides its tab in Search when disabled.' },
  'backend.direct_url_enabled': { label: 'Enable Direct URL / Web Radio', help: 'Enable direct HTTP(S) audio and internet radio URLs; hides its tab in Search when disabled.' },
  'backend.local_music_enabled': { label: 'Enable Local Audio Library', help: 'Enable local audio directory browsing and playback; hides its tab in Search when disabled.' },
  'backend.local_music_dir': { label: 'Local Music Directory', help: 'Root folder for local audio browsing (Docker mounts ./music:/app/music:ro). Supports sidecar .lrc lyrics.' },
  'backend.direct_url_allow_private': { label: 'Allow Private / LAN Direct URLs', help: 'Disabled by default to prevent SSRF. Enable only for trusted LAN radio/NAS streams.' },
  'backend.spotify_bridge_enabled': { label: 'Enable Spotify Link Bridge', help: 'Resolve Spotify track, playlist, and album URLs and bridge playback via an available music source.' },
  'backend.spotify_bridge_target': { label: 'Spotify Bridge Target Source', help: 'Preferred playback source when bridging Spotify links (auto selects the best available provider).' },
  'backend.ytdlp_sponsorblock_enabled': { label: 'Enable YouTube SponsorBlock', help: 'Automatically skip non-music segments (sponsors, intros, outros, off-topic) in YouTube tracks via SponsorBlock.' },
  'backend.ytdlp_sponsorblock_categories': { label: 'SponsorBlock Skip Categories', help: 'Comma-separated SponsorBlock categories to skip (e.g. music_offtopic,sponsor,intro,outro).' },
  'backend.chat_command_prefix': { label: 'Global / TS Chat Command Prefix', help: 'Comma-separated prefixes (e.g. !,.,/), or leave blank for optional ! and bare command words.' },
  'backend.chat_command_require_prefix': { label: 'Require Command Prefix in Chat', help: 'Require messages to begin with a configured prefix before triggering chat commands.' },
  'backend.chat_command_overrides': { label: 'Chat Command Overrides (JSON)', help: 'Managed visually in the Chat Commands settings tab.' },
  'backend.ytdlp_max_duration_minutes': { label: 'yt-dlp Max Track Duration (min)' },
  'backend.ytdlp_max_playlist_items': { label: 'yt-dlp Playlist Import Limit' },
  'backend.ytdlp_audio_cache_ttl_hours': { label: 'yt-dlp Cache TTL (hours)' },
  'backend.ytdlp_audio_cache_max_mb': { label: 'yt-dlp Cache Cap (MiB)' },
  'backend.ytdlp_proxy': { label: 'yt-dlp Proxy URL (optional)', help: 'e.g. http://127.0.0.1:7890 or socks5://127.0.0.1:1080.' },
  'backend.ytdlp_cookies_file': { label: 'yt-dlp Cookies File Path (optional)', help: 'Path to a Netscape cookies.txt file; pasted cookies below take precedence.' },
  'backend.ytdlp_cookies': { label: 'yt-dlp Cookies Content (optional)', help: 'Encrypted Netscape cookies.txt content to reduce YouTube bot checks on VPS IPs.' },
  'backend.voice_grpc_addr': { label: 'Voice gRPC Address', help: '127.0.0.1:50051 for source installs, voice-service:50051 for Docker Compose.' },
  'backend.log_level': { label: 'Backend Log Level', help: 'Temporarily switch to DEBUG while troubleshooting.' },
  'backend.log_file': { label: 'Backend Log File' },
  'backend.api_tokens': { label: 'External API Tokens', help: 'Separate multiple Bearer tokens with commas.' },
  'backend.bilibili_enabled': { label: 'Enable Bilibili Audio', help: 'Enable or disable Bilibili audio search and playback; hides its tab in Search when disabled.' },
  'backend.bilibili_max_duration_minutes': { label: 'Bilibili Max Duration (min)' },
  'backend.bilibili_audio_cache_ttl_hours': { label: 'Bilibili Cache TTL (hours)' },
  'backend.bilibili_audio_cache_max_mb': { label: 'Bilibili Cache Cap (MiB)' },
  'backend.bilibili_audio_partial_ttl_minutes': { label: 'Incomplete Download TTL (min)' },
  'backend.audio_fx_admin_only': { label: 'Restrict Audio FX to Admins', help: 'Hides FX controls from non-admin visitors.' },
  'backend.playback_recovery_enabled': { label: 'Automatic Playback Recovery', help: 'Retry temporary source errors automatically.' },
  'backend.playback_retry_count': { label: 'Retry Attempts', help: 'Excludes initial play attempt; 0 jumps straight to exhausted action.' },
  'backend.playback_retry_initial_delay_seconds': { label: 'Initial Retry Delay (sec)' },
  'backend.playback_retry_max_delay_seconds': { label: 'Max Retry Delay (sec)' },
  'backend.playback_exhausted_action': { label: 'Action After Retries Exhausted', help: 'SKIP moves on while keeping queue row; WAIT retries after cooldown.' },
  'backend.playback_cooldown_seconds': { label: 'Cooldown Duration (sec)' },
  'backend.playback_failed_tracks_before_cooldown': { label: 'Consecutive Failures Before Cooldown' },
  'voice.ts3_host': { label: 'TeamSpeak Host', help: 'Domain or IP without http:// or https://.' },
  'voice.ts3_port': { label: 'TeamSpeak UDP Port', help: 'Usually 9987.' },
  'voice.ts3_nickname': { label: 'Bot Nickname' },
  'voice.ts3_server_password': { label: 'Server Password', help: 'Leave blank to keep existing password.' },
  'voice.ts3_channel_id': { label: 'Channel ID', help: 'Use either Channel ID or Channel Path.' },
  'voice.ts3_channel_path': { label: 'Channel Path' },
  'voice.ts3_channel_password': { label: 'Channel Password' },
  'voice.ts3_identity_file': { label: 'Identity File Path' },
  'voice.ts3_identity': { label: 'Identity Payload (optional)' },
  'voice.ts3_avatar_enabled': { label: 'Enable Bot Avatar Upload', help: 'Enable or disable TeamSpeak bot avatar upload without deleting the uploaded image.' },
  'voice.ts3_dynamic_cover_avatar': { label: 'Dynamic Album Cover Avatar', help: 'Dynamically set the currently playing track\'s album cover as the TeamSpeak bot avatar and restore the static avatar when stopped (requires avatar upload enabled).' },
  'backend.ts_description_sync_enabled': { label: 'Sync Now-Playing to Description', help: 'Automatically sync the currently playing track and queue summary to the TeamSpeak client description.' },
  'voice.allow_direct_description': { label: 'Allow Direct Client Description Update' },
  'voice.description_title': { label: 'Client Description Title' },
  'voice.description_intro': { label: 'Client Description Intro' },
  'voice.serverquery_user': { label: 'ServerQuery Username' },
  'voice.serverquery_password': { label: 'ServerQuery Password' },
  'voice.serverquery_host': { label: 'ServerQuery Host' },
  'voice.serverquery_port': { label: 'ServerQuery Port', help: 'TCP port, usually 10011.' },
  'voice.serverquery_sid': { label: 'Virtual Server SID' },
  'voice.serverquery_use_port': { label: 'Voice Port Mapping' },
  'voice.log_level': { label: 'Voice Log Level' },
  'voice.pcm_buffer_seconds': { label: 'PCM Prefetch Buffer (sec)', help: 'Bounds ahead-of-time decoded audio (1–30s); does not truncate long tracks.' },
  'voice.state_file': { label: 'Playback State File' },
  'voice.driver': { label: 'Voice Driver', help: 'teamspeak uses Rust voice-service (TS3/TS6); discord pairs with docker-compose.discord.yml.' },
  'voice.discord_token': { label: 'Discord Bot Token', help: 'Create a bot in Discord Developer Portal and enable Message Content Intent.' },
  'voice.discord_guild_id': { label: 'Discord Guild (Server) ID', help: 'Optional; scopes commands & auto-join to a specific server.' },
  'voice.discord_voice_channel_id': { label: 'Default Voice Channel ID', help: 'Auto-join on startup, or send !join in Discord text chat.' },
  'voice.discord_text_channel_id': { label: 'Default Text Channel ID', help: 'Optional; defaults to replying in the channel where a command was sent.' },
  'voice.discord_command_prefix': { label: 'Discord Command Prefix', help: 'e.g. ! for !play / !skip / !join / !leave (leave blank for prefix-less commands).' },
  'voice.discord_auto_join_enabled': { label: 'Auto-Join Voice Channel on Play', help: 'Automatically join the caller\'s voice channel on play/add commands when not yet connected (manual !join / /join always works).' },
  'voice.discord_voice_status_enabled': { label: 'Show Track in Voice Channel Status', help: 'Display the currently playing track in the Discord voice channel status bar (🎵 ...).' },
  'voice.discord_slash_commands_enabled': { label: 'Enable Discord Slash Commands', help: 'Register native Discord /slash commands (e.g. /play, /skip, /queue) with built-in autocomplete.' },
  'voice.discord_embed_player_enabled': { label: 'Enable Discord Embed Player', help: 'Post rich Now Playing embed cards with artwork and interactive buttons in Discord text channels.' },
  'voice.discord_auto_leave_seconds': { label: 'Discord Auto-Leave Timeout (sec)', help: 'Disconnect automatically after the voice channel stays empty or idle for this many seconds (0 disables).' },
  'backend.levels_enabled': { label: 'Enable TS6 Level System', help: 'Track online client hours via TS6 WebQuery and automatically assign level server groups.' },
  'backend.levels_webquery_url': { label: 'WebQuery Server URL', help: 'TeamSpeak 6 WebQuery HTTP endpoint URL (e.g. http://127.0.0.1:10080).' },
  'backend.levels_api_key': { label: 'WebQuery API Key', help: 'API key for authenticating with the TeamSpeak 6 WebQuery endpoint.' },
  'backend.levels_server_id': { label: 'Virtual Server ID', help: 'Target TeamSpeak virtual server ID (usually 1).' },
  'backend.levels_poll_seconds': { label: 'Polling Interval (sec)', help: 'How often (in seconds) to poll online clients via WebQuery and accumulate active time.' },
  'backend.levels_db': { label: 'Level Database Path', help: 'Path to the SQLite database file storing online time and level progress.' },
  'backend.levels_thresholds': { label: 'Level Thresholds (JSON)', help: 'JSON mapping cumulative online hours to TeamSpeak server group IDs, e.g. {"10": 12, "50": 13}.' },
  'backend.levels_protected_groups': { label: 'Protected Server Group IDs', help: 'Comma-separated server group IDs (include all admin groups such as 6) that the level system will not modify.' },
  'backend.levels_excluded_uids': { label: 'Excluded Client UIDs', help: 'Comma-separated TeamSpeak client UIDs excluded from online time tracking and automatic level assignment.' },
  'backend.levels_afk_channels': { label: 'AFK Channel IDs', help: 'Comma-separated AFK channel IDs where time spent is excluded from active online hours.' },
  'backend.radio_enabled': {
    label: 'Enable Endless Radio Mode',
    help: 'Disabled by default. Automatically plays a new track when the queue empties naturally; never overrides manual stop or sleep timer.',
  },
  'backend.radio_mode': {
    label: 'Radio Continuation Source',
    help: 'similar_song extends from the last played track via NetEase similar songs; personal_fm uses NetEase Personal FM; playlist picks randomly from the fallback playlist.',
  },
  'backend.radio_fallback_playlist': {
    label: 'Fallback Playlist ID or URL',
    help: 'NetEase playlist ID or URL (e.g. 3778678). Primary source in playlist mode and automatic fallback when other modes return no tracks.',
  },
  'backend.radio_avoid_repeat_count': {
    label: 'Recent Anti-Repeat Window (tracks)',
    help: 'Skip recently played N tracks when picking radio candidates (0 disables deduplication; default 30).',
  },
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
  if (isNonZhEnLocale(current)) {
    const enLabel = en?.label ?? fallback.label
    return {
      label: translatePhrase(current, enLabel),
      help: en?.help ?? fallback.help ?? '',
    }
  }
  return {
    label: en?.label ?? fallback.label,
    help: en?.help ?? fallback.help ?? '',
  }
}

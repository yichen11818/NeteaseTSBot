import snapshot from './snapshot.json'
import { synthesizeDemoWords } from '../utils/lyricsWord'

// All demo changes live in this tab's memory. This module never makes network requests.
const fallbackCover = `${import.meta.env.BASE_URL}demo-cover.svg`

interface SnapshotLyricLine {
  time: number
  text: string
  trans?: string
}

interface SnapshotSong {
  id: number
  name: string
  artists: string[]
  album: string
  cover: string
  durationSec: number
}

interface SnapshotPlaylist {
  id: number
  name: string
  cover: string
  creator: string
  description: string
  trackCount: number
  playCount: number
  tags: string[]
  trackIds: number[]
}

interface SnapshotQqSong {
  id: number
  mid: string
  name: string
  artists: string[]
  album: string
  cover: string
  durationSec: number
}

interface SnapshotBiliVideo {
  video_id: string
  title: string
  artist: string
  album: string
  cover: string
  duration_ms: number
  description: string
}

interface DemoSnapshot {
  capturedAt: string
  hotKeywords: string[]
  defaultKeyword: string
  categories: string[]
  playlists: SnapshotPlaylist[]
  songs: SnapshotSong[]
  initialQueueSongIds: number[]
  lyricsBySongId: Record<string, SnapshotLyricLine[]>
  qqSongs: SnapshotQqSong[]
  bilibiliVideos: SnapshotBiliVideo[]
}

const data = snapshot as DemoSnapshot

type Track = {
  id: number
  title: string
  artist: string
  album: string
  artwork: string
  duration: number
  track_id: string
}

const songById = new Map<number, SnapshotSong>(data.songs.map((s) => [s.id, s]))

function toQueueTrack(song: SnapshotSong, queueId: number, source = 'netease', rawId?: string): Track {
  return {
    id: queueId,
    title: song.name,
    artist: song.artists.join(' / '),
    album: song.album,
    artwork: song.cover || fallbackCover,
    duration: song.durationSec,
    track_id: `${source}:${rawId ?? song.id}`,
  }
}

function toNeteaseSong(song: SnapshotSong) {
  return {
    id: song.id,
    name: song.name,
    ar: song.artists.map((name) => ({ name })),
    al: {
      name: song.album,
      picUrl: song.cover || fallbackCover,
    },
    dt: song.durationSec * 1000,
  }
}

function toQqSongPayload(item: SnapshotQqSong) {
  return {
    id: item.id,
    mid: item.mid,
    name: item.name,
    ar: item.artists.map((name) => ({ name })),
    singer: item.artists.map((name) => ({ name })),
    al: { name: item.album, picUrl: item.cover || fallbackCover },
    album: { name: item.album },
    interval: item.durationSec,
    dt: item.durationSec * 1000,
    artwork: item.cover || fallbackCover,
  }
}

function initialQueue(): Track[] {
  const picks = data.initialQueueSongIds
    .map((id) => songById.get(id))
    .filter((s): s is SnapshotSong => Boolean(s))
  const list = picks.length ? picks : data.songs.slice(0, 6)
  return list.map((song, idx) => toQueueTrack(song, idx + 1))
}

type DemoHistoryEntry = Track & {
  played_at: string
  requested_by: string
}

type SleepTimerMode = 'off' | 'after_track' | 'minutes'

type DemoCacheBucket = {
  bytes: number
  files: number
  max_mb: number
  ttl_hours?: number
}

type DemoCacheState = {
  bilibili: DemoCacheBucket
  ytdlp: DemoCacheBucket
  uploads: DemoCacheBucket
}

function initialHistory(): DemoHistoryEntry[] {
  const now = Date.now()
  const queued = new Set(data.initialQueueSongIds)
  const extra = data.songs.filter((s) => !queued.has(s.id))
  const pool = [...extra, ...data.songs]
  const pickSong = (idx: number): SnapshotSong => pool[idx % pool.length]

  const specs: Array<{
    track: Track
    hoursAgo: number
    requestedBy: string
  }> = []

  const s0 = pickSong(0)
  const s1 = pickSong(1)
  const s2 = pickSong(2)
  const s3 = pickSong(3)
  const s4 = pickSong(4)

  const addSpec = (track: Track, hoursAgo: number, requestedBy: string) => {
    specs.push({ track, hoursAgo, requestedBy })
  }

  let hid = 1
  addSpec(toQueueTrack(s0, hid++, 'netease'), 1, 'Alice')
  addSpec(toQueueTrack(s1, hid++, 'netease'), 3, 'Bob')
  addSpec(toQueueTrack(s0, hid++, 'netease'), 6, 'Alice')
  addSpec(toQueueTrack(s2, hid++, 'netease'), 14, 'Carol')

  if (data.qqSongs.length) {
    const q0 = data.qqSongs[0]
    addSpec(
      {
        id: hid++,
        title: q0.name,
        artist: q0.artists.join(' / '),
        album: q0.album,
        artwork: q0.cover || fallbackCover,
        duration: q0.durationSec,
        track_id: `qqmusic:${q0.mid}`,
      },
      26,
      'Alice',
    )
    addSpec(
      {
        id: hid++,
        title: q0.name,
        artist: q0.artists.join(' / '),
        album: q0.album,
        artwork: q0.cover || fallbackCover,
        duration: q0.durationSec,
        track_id: `qqmusic:${q0.mid}`,
      },
      52,
      'Bob',
    )
  }

  if (data.bilibiliVideos.length) {
    const b0 = data.bilibiliVideos[0]
    addSpec(
      {
        id: hid++,
        title: b0.title,
        artist: b0.artist,
        album: b0.album,
        artwork: b0.cover || fallbackCover,
        duration: Math.max(1, Math.round(b0.duration_ms / 1000)),
        track_id: `bilibili:${b0.video_id}`,
      },
      75,
      'Demo',
    )
  }

  addSpec(toQueueTrack(s0, hid++, 'netease'), 120, 'Carol')
  addSpec(toQueueTrack(s3, hid++, 'netease'), 210, 'Alice')
  addSpec(toQueueTrack(s1, hid++, 'netease'), 340, 'Bob')
  addSpec(toQueueTrack(s4, hid++, 'netease'), 1080, 'Demo')

  return specs.map(({ track, hoursAgo, requestedBy }) => ({
    ...track,
    played_at: new Date(now - hoursAgo * 3_600_000).toISOString(),
    requested_by: requestedBy,
  }))
}

function initialDemoCaches(): DemoCacheState {
  return {
    bilibili: { bytes: 10_485_760, files: 4, max_mb: 2048, ttl_hours: 72 },
    ytdlp: { bytes: 5_242_880, files: 2, max_mb: 2048, ttl_hours: 72 },
    uploads: { bytes: 2_097_152, files: 1, max_mb: 200 },
  }
}

type SavedQueueDemo = {
  id: number
  name: string
  description: string
  item_count: number
  created_at: string
  updated_at: string
  tracks: Track[]
}

const VALID_FX_PRESETS = new Set([
  'none',
  'bass_boost',
  'nightcore',
  'slowed_reverb',
  '8d',
  'karaoke',
  'vaporwave',
])

interface DemoCommandSpec {
  id: string
  category: 'playback' | 'queue' | 'sources' | 'system'
  label_zh: string
  label_en: string
  description_zh: string
  description_en: string
  usage: string
  default_aliases: string[]
}

const DEMO_COMMAND_SPECS: readonly DemoCommandSpec[] = [
  {
    id: 'play',
    category: 'playback',
    label_zh: '点歌 / 播放',
    label_en: 'Play Track',
    description_zh: '按歌名、歌手或分享链接搜索并点播歌曲。',
    description_en: 'Search and queue a track by keyword or share URL.',
    usage: '!play <歌名 / 链接>',
    default_aliases: ['play', 'p', '点歌', '播放'],
  },
  {
    id: 'pause',
    category: 'playback',
    label_zh: '暂停播放',
    label_en: 'Pause',
    description_zh: '暂停当前正在播放的曲目。',
    description_en: 'Pause the currently playing track.',
    usage: '!pause',
    default_aliases: ['pause', '暂停'],
  },
  {
    id: 'resume',
    category: 'playback',
    label_zh: '继续播放',
    label_en: 'Resume',
    description_zh: '恢复已暂停的播放进度。',
    description_en: 'Resume paused playback.',
    usage: '!resume',
    default_aliases: ['resume', '继续'],
  },
  {
    id: 'skip',
    category: 'playback',
    label_zh: '切歌 / 下一首',
    label_en: 'Skip Track',
    description_zh: '跳过当前曲目并播放队列下一首。',
    description_en: 'Skip the current track and advance to the next one.',
    usage: '!skip',
    default_aliases: ['skip', 'next', 's', '切歌', '下一首'],
  },
  {
    id: 'stop',
    category: 'playback',
    label_zh: '停止播放',
    label_en: 'Stop',
    description_zh: '停止当前播放，保留队列或取消重试等待。',
    description_en: 'Stop playback and cancel any pending recovery retry.',
    usage: '!stop',
    default_aliases: ['stop', '停止'],
  },
  {
    id: 'volume',
    category: 'playback',
    label_zh: '调节音量',
    label_en: 'Volume',
    description_zh: '设置输出音量百分比（0 - 100）。',
    description_en: 'Set output volume percentage (0-100).',
    usage: '!vol <0-100>',
    default_aliases: ['vol', 'volume', '音量'],
  },
  {
    id: 'fx',
    category: 'playback',
    label_zh: '音效预设',
    label_en: 'Audio FX Preset',
    description_zh: '切换实时音效预设（如 bass_boost、nightcore、8d、none）。',
    description_en: 'Switch live audio FX preset (e.g. bass_boost, nightcore, 8d, none).',
    usage: '!fx <none|bass_boost|nightcore|8d|...>',
    default_aliases: ['fx', 'preset', '音效'],
  },
  {
    id: 'queue',
    category: 'queue',
    label_zh: '查看队列',
    label_en: 'Show Queue',
    description_zh: '列出当前待播放队列中的曲目。',
    description_en: 'Display upcoming tracks in the playback queue.',
    usage: '!queue',
    default_aliases: ['queue', 'q', 'list', '队列'],
  },
  {
    id: 'now',
    category: 'queue',
    label_zh: '当前播放',
    label_en: 'Now Playing',
    description_zh: '查看正在播放的曲目名称、歌手与进度。',
    description_en: 'Show the currently playing track and progress.',
    usage: '!np',
    default_aliases: ['np', 'now', '当前'],
  },
  {
    id: 'clear',
    category: 'queue',
    label_zh: '清空队列',
    label_en: 'Clear Queue',
    description_zh: '移除当前播放队列中的全部曲目。',
    description_en: 'Remove all tracks from the active queue.',
    usage: '!clear',
    default_aliases: ['clear', '清空'],
  },
  {
    id: 'shuffle',
    category: 'queue',
    label_zh: '随机播放',
    label_en: 'Shuffle',
    description_zh: '开启或关闭队列随机播放模式。',
    description_en: 'Toggle shuffle playback mode.',
    usage: '!shuffle [on|off]',
    default_aliases: ['shuffle', '随机'],
  },
  {
    id: 'loop',
    category: 'queue',
    label_zh: '循环模式',
    label_en: 'Repeat Mode',
    description_zh: '切换单曲循环、列表循环或顺序播放。',
    description_en: 'Switch between off, repeat one, and repeat all.',
    usage: '!loop <none|one|all>',
    default_aliases: ['loop', 'repeat', '循环'],
  },
  {
    id: 'save_queue',
    category: 'queue',
    label_zh: '保存队列清单',
    label_en: 'Save Queue',
    description_zh: '将当前播放队列保存为命名清单。',
    description_en: 'Save the current queue as a named preset.',
    usage: '!save <清单名>',
    default_aliases: ['save', '保存队列'],
  },
  {
    id: 'load_queue',
    category: 'queue',
    label_zh: '加载队列清单',
    label_en: 'Load Queue',
    description_zh: '加载已保存的队列清单到当前队列。',
    description_en: 'Load a previously saved queue preset.',
    usage: '!load <清单名>',
    default_aliases: ['load', '加载队列'],
  },
  {
    id: 'qq',
    category: 'sources',
    label_zh: 'QQ 音乐点歌',
    label_en: 'QQ Music Search',
    description_zh: '指定通过 QQ 音乐搜索并点播歌曲。',
    description_en: 'Search and queue tracks specifically from QQ Music.',
    usage: '!qq <关键词>',
    default_aliases: ['qq', 'qq点歌'],
  },
  {
    id: 'bili',
    category: 'sources',
    label_zh: 'B 站点播',
    label_en: 'Bilibili Search',
    description_zh: '通过关键词或 BV 号点播 B 站视频音频。',
    description_en: 'Queue Bilibili audio by keyword or BV ID.',
    usage: '!bili <关键词 / BV号>',
    default_aliases: ['bili', 'bv', 'b站'],
  },
  {
    id: 'yt',
    category: 'sources',
    label_zh: 'YouTube / yt-dlp 点播',
    label_en: 'YouTube / yt-dlp',
    description_zh: '搜索 YouTube 或解析 yt-dlp 支持的链接。',
    description_en: 'Search YouTube or resolve any yt-dlp supported URL.',
    usage: '!yt <关键词 / 链接>',
    default_aliases: ['yt', 'youtube', 'ytdlp'],
  },
  {
    id: 'kugou',
    category: 'sources',
    label_zh: '酷狗音乐点歌',
    label_en: 'Kugou Search',
    description_zh: '指定通过酷狗音乐搜索并点播歌曲。',
    description_en: 'Search and queue tracks specifically from Kugou Music.',
    usage: '!kg <关键词>',
    default_aliases: ['kg', 'kugou', '酷狗'],
  },
  {
    id: 'join',
    category: 'system',
    label_zh: '加入语音频道',
    label_en: 'Join Voice Channel',
    description_zh: '让机器人跟随进入发送者所在的语音频道。',
    description_en: 'Summon the bot into your current voice channel.',
    usage: '!join',
    default_aliases: ['join', '进频道'],
  },
  {
    id: 'leave',
    category: 'system',
    label_zh: '离开语音频道',
    label_en: 'Leave Voice Channel',
    description_zh: '让机器人断开当前语音频道连接。',
    description_en: 'Disconnect the bot from the current voice channel.',
    usage: '!leave',
    default_aliases: ['leave', 'dc', '离开'],
  },
  {
    id: 'help',
    category: 'system',
    label_zh: '查看指令帮助',
    label_en: 'Command Help',
    description_zh: '在聊天频道输出当前可用指令说明。',
    description_en: 'Post the list of available chat commands.',
    usage: '!help',
    default_aliases: ['help', 'h', '帮助'],
  },
]

let queue = initialQueue()
let nextId = queue.length + 1
let currentId: number | null = queue[0]?.id ?? null
let playing = false
let position = 24
let updatedAt = Date.now()
let volume = 65
let shuffled = false
let repeat = 'all'
let history: DemoHistoryEntry[] = initialHistory()
let nextHistoryId = history.length + 1
let fx = { pan: 0, width: 1, swap_lr: false, bass_db: 0, reverb_mix: 0, preset: 'none' }
let sleepTimerMode: SleepTimerMode = 'off'
let sleepTimerEndsAtMs: number | null = null
let demoStartedAt = Date.now()
let demoCaches: DemoCacheState = initialDemoCaches()
let commandPrefix = ''
let commandRequirePrefix = false
let commandOverrides: Record<string, { enabled: boolean; aliases: string[] }> = {}
let savedQueues: SavedQueueDemo[] = [
  {
    id: 1,
    name: 'Late Night Focus',
    description: '',
    item_count: Math.min(3, queue.length),
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    tracks: queue.slice(0, 3).map((t) => ({ ...t })),
  },
]
let nextSavedQueueId = 2

interface DemoManagedBot {
  id: string
  name: string
  is_default: boolean
  driver: 'teamspeak' | 'discord'
  auto_start: boolean
  status: 'running' | 'starting' | 'stopped' | 'error'
  backend_port: number
  grpc_port: number
  teamspeak_connected: boolean
  playback_state: string
  now_playing_title: string
  console_url: string
}

let demoManagedBots: DemoManagedBot[] = [
  {
    id: 'default',
    name: '主机器人 (TS6 音乐厅)',
    is_default: true,
    driver: 'teamspeak',
    auto_start: true,
    status: 'running',
    backend_port: 8009,
    grpc_port: 50051,
    teamspeak_connected: true,
    playback_state: 'STATE_PLAYING',
    now_playing_title: '晴天',
    console_url: '/s/default/search',
  },
  {
    id: 'squad-room',
    name: '开黑二号房 (Discord DAVE)',
    is_default: false,
    driver: 'discord',
    auto_start: true,
    status: 'running',
    backend_port: 8101,
    grpc_port: 50101,
    teamspeak_connected: true,
    playback_state: 'STATE_IDLE',
    now_playing_title: '',
    console_url: '/s/squad-room/search',
  },
]
let nextDemoBotPortOffset = 2

const DEMO_SENSITIVE_KEYS = new Set([
  'backend.api_tokens',
  'backend.jellyfin_api_key',
  'backend.jellyfin_password',
  'backend.ytdlp_cookies',
  'voice.ts3_server_password',
  'voice.ts3_channel_password',
  'voice.ts3_identity',
  'voice.serverquery_password',
  'voice.discord_token',
  'backend.levels_api_key',
])

const DEMO_PASSWORD_KEYS = new Set([
  'backend.jellyfin_password',
  'voice.ts3_server_password',
  'voice.ts3_channel_password',
  'voice.serverquery_password',
])

const DEMO_MULTILINE_KEYS = new Set([
  'voice.description_title',
  'voice.description_intro',
  'backend.levels_thresholds',
])

const initialSettings = (): Record<string, string | number | boolean> => ({
  // 播放恢复 (recovery)
  'backend.playback_recovery_enabled': true,
  'backend.playback_retry_count': 3,
  'backend.playback_retry_initial_delay_seconds': 15,
  'backend.playback_retry_max_delay_seconds': 60,
  'backend.playback_exhausted_action': 'SKIP',
  'backend.playback_cooldown_seconds': 300,
  'backend.playback_failed_tracks_before_cooldown': 3,
  // 界面外观 & 日志 (web / backend)
  'web.app_name': 'TSBot',
  'web.log_level': 'INFO',
  'backend.voice_grpc_addr': 'voice-service:50051',
  'backend.log_level': 'INFO',
  'backend.log_file': 'logs/backend.log',
  'voice.log_level': 'INFO',
  'voice.pcm_buffer_seconds': 5,
  'voice.state_file': './logs/voice_state.json',
  // 外部 API (access)
  'backend.api_tokens': '',
  // 音乐平台 (music_netease / music_qqmusic / music_kugou / music_jellyfin / music / music_universal)
  'backend.netease_enabled': true,
  'backend.netease_api_base': 'http://ncm-api:3000/',
  'backend.netease_default_quality': 'auto',
  'backend.netease_random_cn_ip': false,
  'backend.netease_unblock_enabled': false,
  'backend.netease_unblock_sources': '',
  'backend.qqmusic_enabled': true,
  'backend.qqmusic_default_quality': '320',
  'backend.qqmusic_auto_renew_enabled': true,
  'backend.kugou_enabled': true,
  'backend.kugou_default_quality': '320',
  'backend.jellyfin_enabled': false,
  'backend.jellyfin_url': '',
  'backend.jellyfin_auth_mode': 'apikey',
  'backend.jellyfin_api_key': '',
  'backend.jellyfin_user_id': '',
  'backend.jellyfin_username': '',
  'backend.jellyfin_password': '',
  'backend.jellyfin_quality': 'direct',
  'backend.bilibili_enabled': true,
  'backend.bilibili_max_duration_minutes': 180,
  'backend.bilibili_audio_cache_ttl_hours': 72,
  'backend.bilibili_audio_cache_max_mb': 2048,
  'backend.bilibili_audio_partial_ttl_minutes': 60,
  'backend.ytdlp_enabled': true,
  'backend.direct_url_enabled': true,
  'backend.local_music_enabled': true,
  'backend.local_music_dir': '/app/music',
  'backend.direct_url_allow_private': false,
  'backend.spotify_bridge_enabled': true,
  'backend.spotify_bridge_target': 'auto',
  'backend.ytdlp_sponsorblock_enabled': false,
  'backend.ytdlp_sponsorblock_categories': 'music_offtopic,sponsor,intro,outro',
  'backend.ytdlp_max_duration_minutes': 180,
  'backend.ytdlp_max_playlist_items': 50,
  'backend.ytdlp_audio_cache_ttl_hours': 72,
  'backend.ytdlp_audio_cache_max_mb': 2048,
  'backend.ytdlp_proxy': '',
  'backend.ytdlp_cookies_file': '',
  'backend.ytdlp_cookies': '',
  // 输出音效 (audio)
  'backend.audio_fx_admin_only': false,
  // 语音行为 (voice_behavior)
  'voice.ducking_enabled': false,
  'voice.ducking_volume_percent': 30,
  'voice.ducking_attack_ms': 50,
  'voice.ducking_hold_ms': 700,
  'voice.ducking_release_ms': 500,
  'voice.auto_pause_empty_channel': false,
  'voice.loudnorm_enabled': true,
  'backend.chat_announce_enabled': true,
  'backend.bot_locale': 'zh-CN',
  // 队列与上传 (queue_behavior)
  'backend.remove_played_from_queue': false,
  'backend.saved_queues_enabled': true,
  'backend.auto_resume_queue_on_startup': false,
  'backend.upload_media_enabled': false,
  'backend.upload_media_max_mb': 200,
  // 永不断歌电台 (radio)
  'backend.radio_enabled': false,
  'backend.radio_mode': 'similar_song',
  'backend.radio_fallback_playlist': '',
  'backend.radio_avoid_repeat_count': 30,
  // TeamSpeak 连接 (teamspeak)
  'voice.ts3_host': 'ts.example.com',
  'voice.ts3_port': 9987,
  'voice.ts3_nickname': 'TSBot Demo',
  'voice.ts3_server_password': '',
  'voice.ts3_channel_id': '',
  'voice.ts3_channel_path': 'Music Lounge',
  'voice.ts3_channel_password': '',
  'voice.ts3_identity_file': './logs/identity.json',
  'voice.ts3_identity': '',
  'voice.ts3_avatar_enabled': true,
  'voice.ts3_dynamic_cover_avatar': false,
  'backend.ts_description_sync_enabled': true,
  'voice.allow_direct_description': false,
  'voice.description_title': 'TSBot Demo',
  'voice.description_intro': 'TeamSpeak 音乐机器人\n支持网易云 / QQ 音乐 / 酷狗 / B 站',
  // ServerQuery 兼容 (serverquery)
  'voice.serverquery_user': '',
  'voice.serverquery_password': '',
  'voice.serverquery_host': '',
  'voice.serverquery_port': 10011,
  'voice.serverquery_sid': '',
  'voice.serverquery_use_port': 9987,
  // Discord 语音 (discord)
  'voice.driver': 'teamspeak',
  'voice.discord_token': '',
  'voice.discord_guild_id': '',
  'voice.discord_voice_channel_id': '',
  'voice.discord_text_channel_id': '',
  'voice.discord_command_prefix': '!',
  'voice.discord_auto_join_enabled': true,
  'voice.discord_voice_status_enabled': true,
  'voice.discord_slash_commands_enabled': true,
  'voice.discord_embed_player_enabled': true,
  'voice.discord_auto_leave_seconds': 300,
  // TS6 等级系统 (levels)
  'backend.levels_enabled': false,
  'backend.levels_webquery_url': 'http://127.0.0.1:10080',
  'backend.levels_api_key': '',
  'backend.levels_server_id': 1,
  'backend.levels_poll_seconds': 60,
  'backend.levels_db': './data/levels.db',
  'backend.levels_thresholds': '{}',
  'backend.levels_protected_groups': '6',
  'backend.levels_excluded_uids': '',
  'backend.levels_afk_channels': '',
})
let settings: Record<string, string | number | boolean> = initialSettings()
let applyPending = false

const labels: Record<string, string> = {
  'backend.playback_recovery_enabled': '自动恢复播放',
  'backend.playback_retry_count': '重试次数',
  'backend.playback_retry_initial_delay_seconds': '首次重试间隔（秒）',
  'backend.playback_retry_max_delay_seconds': '最大重试间隔（秒）',
  'backend.playback_exhausted_action': '重试耗尽后的动作',
  'backend.playback_cooldown_seconds': '冷却时间（秒）',
  'backend.playback_failed_tracks_before_cooldown': '连续失败曲目数上限',
  'web.app_name': '界面名称',
  'web.log_level': 'Web 日志等级',
  'backend.voice_grpc_addr': 'Voice gRPC 地址',
  'backend.log_level': '后端日志等级',
  'backend.log_file': '后端日志文件',
  'voice.log_level': 'Voice 日志等级',
  'voice.pcm_buffer_seconds': 'PCM 预缓冲上限（秒）',
  'voice.state_file': '播放状态文件',
  'backend.api_tokens': '外部 API Token',
  'backend.netease_enabled': '启用网易云音乐音源',
  'backend.netease_api_base': '网易云 API 地址',
  'backend.netease_default_quality': '默认请求音质',
  'backend.netease_random_cn_ip': '海外防风控：随机国内 IP（randomCNIP）',
  'backend.netease_unblock_enabled': '灰歌与 30 秒 VIP 试听自动解灰',
  'backend.netease_unblock_sources': '解灰音源优先级（可选）',
  'backend.qqmusic_enabled': '启用 QQ 音乐音源',
  'backend.qqmusic_default_quality': '默认请求音质',
  'backend.qqmusic_auto_renew_enabled': 'QQ 音乐自动续期',
  'backend.kugou_enabled': '启用酷狗音乐音源',
  'backend.kugou_default_quality': '酷狗默认请求音质',
  'backend.jellyfin_enabled': '启用 Jellyfin 音乐库',
  'backend.jellyfin_url': 'Jellyfin 服务器地址',
  'backend.jellyfin_auth_mode': 'Jellyfin 认证方式',
  'backend.jellyfin_api_key': 'Jellyfin API Key',
  'backend.jellyfin_user_id': 'Jellyfin User ID',
  'backend.jellyfin_username': 'Jellyfin 用户名',
  'backend.jellyfin_password': 'Jellyfin 密码',
  'backend.jellyfin_quality': 'Jellyfin 播放音质',
  'backend.bilibili_enabled': '启用 B 站音源',
  'backend.bilibili_max_duration_minutes': 'B站最大点播时长（分钟）',
  'backend.bilibili_audio_cache_ttl_hours': 'B站缓存保留时间（小时）',
  'backend.bilibili_audio_cache_max_mb': 'B站缓存上限（MiB）',
  'backend.bilibili_audio_partial_ttl_minutes': '未完成下载保留时间（分钟）',
  'backend.ytdlp_enabled': '启用 yt-dlp 音源',
  'backend.direct_url_enabled': '启用直链 / 网络电台音源',
  'backend.local_music_enabled': '启用本地音频库',
  'backend.local_music_dir': '本地音频目录',
  'backend.direct_url_allow_private': '允许直链访问内网地址',
  'backend.spotify_bridge_enabled': '启用 Spotify 链接桥接',
  'backend.spotify_bridge_target': 'Spotify 桥接目标音源',
  'backend.ytdlp_sponsorblock_enabled': '启用 YouTube SponsorBlock 跳段',
  'backend.ytdlp_sponsorblock_categories': 'SponsorBlock 跳过分类',
  'backend.ytdlp_max_duration_minutes': 'yt-dlp 最大单曲时长（分钟）',
  'backend.ytdlp_max_playlist_items': 'yt-dlp 单次歌单导入上限',
  'backend.ytdlp_audio_cache_ttl_hours': 'yt-dlp 缓存保留时间（小时）',
  'backend.ytdlp_audio_cache_max_mb': 'yt-dlp 缓存上限（MiB）',
  'backend.ytdlp_proxy': 'yt-dlp 代理地址（可选）',
  'backend.ytdlp_cookies_file': 'yt-dlp Cookies 文件路径（可选）',
  'backend.ytdlp_cookies': 'yt-dlp Cookies 内容（可选）',
  'backend.audio_fx_admin_only': '仅管理员可调整音效',
  'voice.ducking_enabled': '启用人声闪避（Voice Ducking）',
  'voice.ducking_volume_percent': '闪避目标音量比例（%）',
  'voice.ducking_attack_ms': '闪避下降时间（ms）',
  'voice.ducking_hold_ms': '闪避保持时间（ms）',
  'voice.ducking_release_ms': '闪避恢复时间（ms）',
  'voice.auto_pause_empty_channel': '频道无人时自动暂停',
  'voice.loudnorm_enabled': '启用响度均衡（Loudnorm）',
  'backend.chat_announce_enabled': '启用频道自动播报',
  'backend.bot_locale': '机器人回复语言',
  'backend.remove_played_from_queue': '播放完成后自动移出队列',
  'backend.saved_queues_enabled': '启用保存/加载队列清单',
  'backend.auto_resume_queue_on_startup': '重启后自动恢复队列播放',
  'backend.radio_enabled': '启用永不断歌电台模式',
  'backend.radio_mode': '电台续播来源',
  'backend.radio_fallback_playlist': '兜底歌单 ID 或链接',
  'backend.radio_avoid_repeat_count': '电台近期去重窗口（首）',
  'backend.upload_media_enabled': '启用网页拖拽上传本地音视频临时播歌',
  'backend.upload_media_max_mb': '单次上传文件大小上限（MiB）',
  'voice.driver': '语音驱动类型',
  'voice.ts3_host': 'TeamSpeak 服务器',
  'voice.ts3_port': 'TeamSpeak 端口',
  'voice.ts3_nickname': '机器人昵称',
  'voice.ts3_server_password': '服务器密码',
  'voice.ts3_channel_id': '频道 ID',
  'voice.ts3_channel_path': '频道路径',
  'voice.ts3_channel_password': '频道密码',
  'voice.ts3_identity_file': 'Identity 文件',
  'voice.ts3_identity': 'Identity 内容',
  'voice.ts3_avatar_enabled': '启用机器人头像上传',
  'voice.ts3_dynamic_cover_avatar': '动态同步专辑封面为头像',
  'backend.ts_description_sync_enabled': '自动同步播放状态到简介',
  'voice.allow_direct_description': '允许直接更新客户端简介',
  'voice.description_title': '客户端简介标题',
  'voice.description_intro': '客户端简介正文',
  'voice.serverquery_user': 'ServerQuery 用户名',
  'voice.serverquery_password': 'ServerQuery 密码',
  'voice.serverquery_host': 'ServerQuery 主机',
  'voice.serverquery_port': 'ServerQuery 端口',
  'voice.serverquery_sid': '虚拟服务器 SID',
  'voice.serverquery_use_port': '语音端口映射',
  'voice.discord_token': 'Discord Bot Token',
  'voice.discord_guild_id': 'Discord 服务器 (Guild) ID',
  'voice.discord_voice_channel_id': 'Discord 默认语音频道 ID',
  'voice.discord_text_channel_id': 'Discord 文字通知频道 ID',
  'voice.discord_command_prefix': 'Discord 指令前缀',
  'voice.discord_auto_join_enabled': '点歌时自动加入语音频道',
  'voice.discord_voice_status_enabled': '在语音频道状态栏显示播放曲目',
  'voice.discord_slash_commands_enabled': '启用 Discord 原生斜杠指令 (/slash)',
  'voice.discord_embed_player_enabled': '启用 Discord 富文本播放器卡片',
  'voice.discord_auto_leave_seconds': 'Discord 空闲自动离场时长（秒）',
  'backend.levels_enabled': '启用 TS6 等级系统',
  'backend.levels_webquery_url': 'WebQuery 服务地址',
  'backend.levels_api_key': 'WebQuery API Key',
  'backend.levels_server_id': '虚拟服务器 ID',
  'backend.levels_poll_seconds': '轮询间隔（秒）',
  'backend.levels_db': '等级数据库路径',
  'backend.levels_thresholds': '等级阈值映射（JSON）',
  'backend.levels_protected_groups': '受保护服务器组 ID',
  'backend.levels_excluded_uids': '排除客户端 UID',
  'backend.levels_afk_channels': '挂机频道 ID',
}

const demoSettingHelp: Record<string, string> = {
  'backend.playback_recovery_enabled': '音源临时故障时自动重试。',
  'backend.playback_retry_count': '不含首次请求；0 则直接执行耗尽动作。',
  'backend.playback_retry_max_delay_seconds': '不能小于首次重试间隔。',
  'backend.playback_exhausted_action': 'SKIP 暂时跳过；WAIT 冷却后继续重试。',
  'backend.playback_failed_tracks_before_cooldown': '达到上限后进入冷却。',
  'backend.netease_default_quality': 'auto 为自动最高，仅影响新点播。',
  'backend.netease_random_cn_ip': '用于缓解海外服务器风控。',
  'backend.netease_unblock_enabled': '无版权或仅 30 秒试听时自动匹配完整音源。',
  'backend.netease_unblock_sources': '逗号分隔，如 pyncmd,kuwo,kugou,qq；留空用默认。',
  'backend.qqmusic_default_quality': '仅影响新点播。',
  'backend.qqmusic_auto_renew_enabled': '仅对扫码登录生效，手动 Cookie 不自动续期。',
  'backend.kugou_default_quality': 'flac/high 需 VIP 权限。',
  'backend.jellyfin_url': '如 http://192.168.1.10:8096，勿以 / 结尾。',
  'backend.jellyfin_quality': 'direct 原文件直传，其余由服务端转码。',
  'backend.audio_fx_admin_only': '开启后普通访客不显示音效入口。',
  'voice.ducking_enabled': '频道有人说话时自动压低背景音乐。',
  'voice.ducking_volume_percent': '范围 0–100，默认 30%。',
  'voice.auto_pause_empty_channel': '有成员回到频道后自动恢复。',
  'backend.remove_played_from_queue': '循环模式下自动保留；仍记录在最近播放。',
  'backend.saved_queues_enabled': '支持网页与 !save / !load / !queues。',
  'backend.radio_enabled': '队列放空时自动接管续播。',
  'backend.radio_fallback_playlist': '填写网易云歌单 ID 或完整链接。',
  'backend.radio_avoid_repeat_count': '0 表示不去重，默认 30。',
  'backend.upload_media_enabled': '支持音视频，播完自动清理临时文件。',
  'backend.upload_media_max_mb': '范围 5–2048 MiB。',
  'backend.api_tokens': '多个用逗号分隔。',
  'voice.pcm_buffer_seconds': '范围 1–30 秒，不限制歌曲时长。',
  'backend.direct_url_allow_private': '仅播放局域网流媒体时开启。',
}

const qualityOptions: Record<string, string[]> = {
  'backend.playback_exhausted_action': ['SKIP', 'WAIT'],
  'backend.radio_mode': ['similar_song', 'personal_fm', 'playlist'],
  'web.log_level': ['DEBUG', 'INFO', 'WARN', 'ERROR'],
  'backend.log_level': ['DEBUG', 'INFO', 'WARNING', 'ERROR'],
  'voice.log_level': ['DEBUG', 'INFO', 'WARNING', 'ERROR'],
  'backend.netease_default_quality': [
    'auto',
    'standard',
    'higher',
    'exhigh',
    'lossless',
    'hires',
    'jyeffect',
    'sky',
    'dolby',
    'jymaster',
    'vivid',
  ],
  'backend.qqmusic_default_quality': ['m4a', '128', '320'],
  'backend.kugou_default_quality': ['128', '320', 'flac', 'high'],
  'backend.jellyfin_auth_mode': ['apikey', 'userpass'],
  'backend.jellyfin_quality': ['direct', '320', '192', '128'],
  'backend.spotify_bridge_target': ['auto', 'ytdlp', 'netease', 'qqmusic', 'kugou'],
  'backend.bot_locale': ['zh-CN', 'zh-TW', 'en-US', 'ja-JP', 'ko-KR', 'de-DE', 'ru-RU'],
  'voice.driver': ['teamspeak', 'discord'],
}

function sameAliasList(a: string[], b: string[]): boolean {
  if (a.length !== b.length) return false
  for (let i = 0; i < a.length; i++) {
    if (a[i].trim().toLowerCase() !== b[i].trim().toLowerCase()) return false
  }
  return true
}

function normalizeAliasList(raw: unknown): string[] {
  if (!Array.isArray(raw)) return []
  const seen = new Set<string>()
  const out: string[] = []
  for (const item of raw) {
    const token = String(item || '').trim()
    if (!token) continue
    const key = token.toLowerCase()
    if (seen.has(key)) continue
    seen.add(key)
    out.push(token)
  }
  return out
}

function buildDemoCommandsPayload() {
  return {
    prefix: commandPrefix,
    require_prefix: commandRequirePrefix,
    discord_prefix: String(settings['voice.discord_command_prefix'] ?? '!'),
    commands: DEMO_COMMAND_SPECS.map((spec) => {
      const override = commandOverrides[spec.id]
      const enabled = override ? override.enabled : true
      const aliases = override ? [...override.aliases] : [...spec.default_aliases]
      const customized = !enabled || !sameAliasList(aliases, spec.default_aliases)
      return {
        ...spec,
        default_aliases: [...spec.default_aliases],
        aliases,
        enabled,
        customized,
      }
    }),
  }
}

export function resetDemo() {
  queue = initialQueue()
  nextId = queue.length + 1
  currentId = queue[0]?.id ?? null
  playing = false
  position = 24
  updatedAt = Date.now()
  volume = 65
  shuffled = false
  repeat = 'all'
  history = initialHistory()
  nextHistoryId = history.length + 1
  fx = { pan: 0, width: 1, swap_lr: false, bass_db: 0, reverb_mix: 0, preset: 'none' }
  sleepTimerMode = 'off'
  sleepTimerEndsAtMs = null
  demoStartedAt = Date.now()
  demoCaches = initialDemoCaches()
  commandPrefix = ''
  commandRequirePrefix = false
  commandOverrides = {}
  savedQueues = [
    {
      id: 1,
      name: 'Late Night Focus',
      description: '',
      item_count: Math.min(3, queue.length),
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      tracks: queue.slice(0, 3).map((t) => ({ ...t })),
    },
  ]
  nextSavedQueueId = 2
  settings = initialSettings()
  applyPending = false
}

function choose(id: number | null) {
  currentId = id
  position = 0
  updatedAt = Date.now()
  playing = id !== null
  const selected = queue.find((item) => item.id === id)
  if (selected) {
    history = [
      {
        ...selected,
        id: nextHistoryId++,
        played_at: new Date().toISOString(),
        requested_by: 'Demo',
      },
      ...history,
    ].slice(0, 200)
  }
}

function resolveSleepTimerState() {
  if (sleepTimerMode === 'minutes' && sleepTimerEndsAtMs !== null) {
    const remainingMs = sleepTimerEndsAtMs - Date.now()
    if (remainingMs <= 0) {
      playing = false
      sleepTimerMode = 'off'
      sleepTimerEndsAtMs = null
    } else {
      return {
        ok: true,
        active: true,
        mode: 'minutes' as SleepTimerMode,
        remaining_seconds: Math.ceil(remainingMs / 1000),
        ends_at: new Date(sleepTimerEndsAtMs).toISOString(),
      }
    }
  }
  if (sleepTimerMode === 'after_track') {
    const selected = queue.find((item) => item.id === currentId)
    const remaining = selected && selected.duration > 0 ? Math.max(0, Math.ceil(selected.duration - position)) : 0
    return {
      ok: true,
      active: true,
      mode: 'after_track' as SleepTimerMode,
      remaining_seconds: remaining,
      ends_at: null,
    }
  }
  return {
    ok: true,
    active: false,
    mode: 'off' as SleepTimerMode,
    remaining_seconds: 0,
    ends_at: null,
  }
}

function buildDemoHistoryStats(days: number) {
  const now = Date.now()
  const cutoff = days > 0 ? now - days * 86_400_000 : 0
  const filtered = days > 0
    ? history.filter((entry) => {
        const ts = Date.parse(entry.played_at)
        return Number.isFinite(ts) && ts >= cutoff
      })
    : history

  const trackMap = new Map<
    string,
    { track_id: string; title: string; artist: string; cover_url: string; source: string; plays: number }
  >()
  const requesterMap = new Map<string, number>()
  const sourceMap = new Map<string, number>()
  const hourlyCounts = new Array<number>(24).fill(0)
  const dailyMap = new Map<string, number>()

  let totalDuration = 0
  for (const entry of filtered) {
    totalDuration += Math.max(0, Number(entry.duration) || 0)
    const source = (entry.track_id || '').includes(':') ? entry.track_id.split(':')[0].toLowerCase() : 'netease'
    const key = entry.track_id || `${source}:${entry.title}`
    const existing = trackMap.get(key)
    if (existing) {
      existing.plays += 1
    } else {
      trackMap.set(key, {
        track_id: key,
        title: entry.title,
        artist: entry.artist,
        cover_url: entry.artwork || fallbackCover,
        source,
        plays: 1,
      })
    }

    const reqName = entry.requested_by || 'Demo'
    requesterMap.set(reqName, (requesterMap.get(reqName) || 0) + 1)
    sourceMap.set(source, (sourceMap.get(source) || 0) + 1)

    const dt = new Date(entry.played_at)
    if (!Number.isNaN(dt.getTime())) {
      hourlyCounts[dt.getHours()] += 1
      const dateKey = dt.toISOString().slice(0, 10)
      dailyMap.set(dateKey, (dailyMap.get(dateKey) || 0) + 1)
    }
  }

  return {
    days,
    total_plays: filtered.length,
    unique_tracks: trackMap.size,
    total_duration_seconds: Math.round(totalDuration),
    top_tracks: Array.from(trackMap.values())
      .sort((a, b) => b.plays - a.plays || a.title.localeCompare(b.title))
      .slice(0, 10),
    top_requesters: Array.from(requesterMap.entries())
      .map(([name, plays]) => ({ name, plays }))
      .sort((a, b) => b.plays - a.plays || a.name.localeCompare(b.name))
      .slice(0, 10),
    source_breakdown: Array.from(sourceMap.entries())
      .map(([source, plays]) => ({ source, plays }))
      .sort((a, b) => b.plays - a.plays),
    hourly_activity: hourlyCounts.map((plays, hour) => ({ hour, plays })),
    daily_trend: Array.from(dailyMap.entries())
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([date, plays]) => ({ date, plays })),
  }
}

function buildDemoCachePayload() {
  const selected = queue.find((item) => item.id === currentId)
  const total_bytes =
    demoCaches.bilibili.bytes + demoCaches.ytdlp.bytes + demoCaches.uploads.bytes
  const total_files =
    demoCaches.bilibili.files + demoCaches.ytdlp.files + demoCaches.uploads.files
  return {
    caches: {
      bilibili: { ...demoCaches.bilibili },
      ytdlp: { ...demoCaches.ytdlp },
      uploads: { ...demoCaches.uploads },
    },
    total_bytes,
    total_files,
    runtime: {
      uptime_seconds: Math.max(1, Math.floor((Date.now() - demoStartedAt) / 1000) + 3600),
      voice_driver: String(settings['voice.driver'] || 'teamspeak'),
      voice_connected: true,
      voice_state: selected ? (playing ? 'STATE_PLAYING' : 'STATE_PAUSED') : 'STATE_IDLE',
      queue_count: queue.length,
      sse_clients: 2,
    },
  }
}

function updateClock() {
  const now = Date.now()
  if (sleepTimerMode === 'minutes' && sleepTimerEndsAtMs !== null && now >= sleepTimerEndsAtMs) {
    if (playing) {
      const elapsedUntilExpiry = Math.max(0, (sleepTimerEndsAtMs - updatedAt) / 1000)
      position += elapsedUntilExpiry
    }
    updatedAt = now
    playing = false
    sleepTimerMode = 'off'
    sleepTimerEndsAtMs = null
    const selected = queue.find((item) => item.id === currentId)
    if (selected && selected.duration > 0) {
      position = Math.min(position, selected.duration)
    }
    return
  }
  if (playing) position += (now - updatedAt) / 1000
  updatedAt = now
  const selected = queue.find((item) => item.id === currentId)
  if (selected && selected.duration > 0 && position >= selected.duration) {
    if (sleepTimerMode === 'after_track') {
      playing = false
      position = 0
      sleepTimerMode = 'off'
      sleepTimerEndsAtMs = null
    } else if (repeat === 'one') position %= selected.duration
    else advance(1)
  }
}

function advance(direction: number) {
  const index = queue.findIndex((item) => item.id === currentId)
  const shouldConsume =
    direction > 0 &&
    index >= 0 &&
    (repeat === 'none' || (Boolean(settings['backend.remove_played_from_queue']) && repeat !== 'all' && repeat !== 'one'))
  if (shouldConsume) {
    queue.splice(index, 1)
    if (!queue.length) {
      choose(null)
      return
    }
    const nextIdx = shuffled && queue.length > 1 ? Math.floor(Math.random() * queue.length) : Math.min(index, queue.length - 1)
    choose(queue[nextIdx]?.id ?? null)
    return
  }
  let next = index + direction
  if (shuffled && queue.length > 1) {
    next = (index + 1 + Math.floor(Math.random() * (queue.length - 1))) % queue.length
  }
  if (repeat === 'all' && queue.length) {
    next = (next + queue.length) % queue.length
  }
  choose(queue[next]?.id ?? null)
}

function demoSettingGroup(key: string): string {
  if (key.startsWith('backend.playback_')) return 'recovery'
  if (key.startsWith('backend.radio_')) return 'radio'
  if (
    key === 'backend.remove_played_from_queue' ||
    key === 'backend.saved_queues_enabled' ||
    key === 'backend.auto_resume_queue_on_startup' ||
    key === 'backend.upload_media_enabled' ||
    key === 'backend.upload_media_max_mb'
  ) {
    return 'queue_behavior'
  }
  if (key === 'backend.audio_fx_admin_only') return 'audio'
  if (key === 'backend.api_tokens') return 'access'
  if (key.startsWith('voice.serverquery_')) return 'serverquery'
  if (key === 'voice.log_level' || key === 'voice.pcm_buffer_seconds' || key === 'voice.state_file') {
    return 'backend'
  }
  if (key.includes('netease_')) return 'music_netease'
  if (key.includes('qqmusic_')) return 'music_qqmusic'
  if (key.includes('kugou_')) return 'music_kugou'
  if (key.includes('jellyfin_')) return 'music_jellyfin'
  if (key.includes('bilibili_')) return 'music'
  if (
    key.includes('ytdlp_') ||
    key.includes('local_music') ||
    key.includes('direct_url') ||
    key.includes('spotify_')
  ) {
    return 'music_universal'
  }
  if (
    key.startsWith('voice.ducking_') ||
    key === 'voice.auto_pause_empty_channel' ||
    key === 'voice.loudnorm_enabled' ||
    key === 'backend.chat_announce_enabled' ||
    key === 'backend.bot_locale'
  ) {
    return 'voice_behavior'
  }
  if (key === 'backend.ts_description_sync_enabled') {
    return 'teamspeak'
  }
  if (key.startsWith('backend.levels_')) {
    return 'levels'
  }
  if (key === 'voice.driver' || key.startsWith('voice.discord_')) {
    return 'discord'
  }
  if (key.startsWith('voice.')) {
    return 'teamspeak'
  }
  if (key.startsWith('web.')) {
    return 'web'
  }
  return 'backend'
}

function demoSettingType(key: string, value: string | number | boolean) {
  if (DEMO_PASSWORD_KEYS.has(key)) return 'password'
  if (DEMO_SENSITIVE_KEYS.has(key)) return 'secret'
  if (DEMO_MULTILINE_KEYS.has(key)) return 'multiline'
  if (qualityOptions[key]) return 'select'
  if (typeof value === 'boolean') return 'boolean'
  if (typeof value === 'number') return 'integer'
  if (key.endsWith('_base') || key.endsWith('_url')) return 'url'
  return 'string'
}

const DEMO_MINIMUMS: Record<string, number> = {
  'backend.playback_retry_count': 0,
  'backend.playback_retry_initial_delay_seconds': 5,
  'backend.playback_retry_max_delay_seconds': 5,
  'backend.playback_cooldown_seconds': 30,
  'backend.playback_failed_tracks_before_cooldown': 1,
  'backend.upload_media_max_mb': 5,
  'backend.bilibili_max_duration_minutes': 0,
  'backend.bilibili_audio_cache_ttl_hours': 0,
  'backend.bilibili_audio_cache_max_mb': 0,
  'backend.bilibili_audio_partial_ttl_minutes': 0,
  'backend.ytdlp_max_duration_minutes': 0,
  'backend.ytdlp_max_playlist_items': 1,
  'backend.ytdlp_audio_cache_ttl_hours': 0,
  'backend.ytdlp_audio_cache_max_mb': 0,
  'voice.ducking_volume_percent': 0,
  'voice.ducking_attack_ms': 0,
  'voice.ducking_hold_ms': 0,
  'voice.ducking_release_ms': 0,
  'voice.pcm_buffer_seconds': 1,
  'voice.discord_auto_leave_seconds': 0,
  'backend.levels_server_id': 1,
  'backend.levels_poll_seconds': 10,
}

const DEMO_MAXIMUMS: Record<string, number> = {
  'backend.playback_retry_count': 10,
  'backend.playback_retry_initial_delay_seconds': 300,
  'backend.playback_retry_max_delay_seconds': 3600,
  'backend.playback_cooldown_seconds': 3600,
  'backend.playback_failed_tracks_before_cooldown': 100,
  'backend.upload_media_max_mb': 2048,
  'backend.bilibili_max_duration_minutes': 10080,
  'backend.bilibili_audio_cache_ttl_hours': 8760,
  'backend.bilibili_audio_cache_max_mb': 1048576,
  'backend.bilibili_audio_partial_ttl_minutes': 10080,
  'backend.ytdlp_max_duration_minutes': 10080,
  'backend.ytdlp_max_playlist_items': 200,
  'backend.ytdlp_audio_cache_ttl_hours': 8760,
  'backend.ytdlp_audio_cache_max_mb': 1048576,
  'voice.ducking_volume_percent': 100,
  'voice.ducking_attack_ms': 5000,
  'voice.ducking_hold_ms': 10000,
  'voice.ducking_release_ms': 5000,
  'voice.pcm_buffer_seconds': 30,
  'voice.discord_auto_leave_seconds': 86400,
  'backend.levels_server_id': 65535,
  'backend.levels_poll_seconds': 3600,
}

function demoSettingMinimum(key: string): number | null {
  if (key in DEMO_MINIMUMS) return DEMO_MINIMUMS[key]
  if (key.endsWith('_port')) return 1
  return null
}

function demoSettingMaximum(key: string): number | null {
  if (key in DEMO_MAXIMUMS) return DEMO_MAXIMUMS[key]
  if (key.endsWith('_port')) return 65535
  return null
}

function payload() {
  return {
    fields: Object.entries(settings).map(([key, value]) => ({
      key,
      value,
      label: labels[key] || key,
      group: demoSettingGroup(key),
      type: demoSettingType(key, value),
      sensitive: DEMO_SENSITIVE_KEYS.has(key),
      configured: !DEMO_SENSITIVE_KEYS.has(key),
      restart: key.startsWith('voice.') ? 'voice' : 'none',
      minimum: demoSettingMinimum(key),
      maximum: demoSettingMaximum(key),
      options: qualityOptions[key] ?? [],
      help: demoSettingHelp[key] || '',
    })),
    assets: [],
    bootstrap: { demo: true },
    apply_pending: applyPending,
  }
}

function check(id: string, label: string, detail: string) {
  return { id, label, status: 'success', detail, action: '', group: 'backend', required: true }
}

function formatLrcTag(seconds: number): string {
  const mins = Math.floor(seconds / 60)
  const secs = (seconds - mins * 60).toFixed(2).padStart(5, '0')
  return `${String(mins).padStart(2, '0')}:${secs}`
}

function enrichDemoLyricsWithWords(lines: SnapshotLyricLine[]) {
  return lines.map((line, idx) => {
    const next = lines[idx + 1]
    const span = next ? Math.max(0.8, next.time - line.time) : 4.0
    const words = synthesizeDemoWords(line.text, line.time, span)
    return {
      ...line,
      end_time: Number((line.time + span).toFixed(3)),
      ...(words.length ? { words } : {}),
    }
  })
}

function resolveLyricsForItem(itemId: number) {
  const queued = queue.find((item) => item.id === itemId)
  if (queued) {
    const neteaseMatch = /^netease:(\d+)$/.exec(queued.track_id)
    if (neteaseMatch) {
      const lines = data.lyricsBySongId[neteaseMatch[1]]
      if (lines?.length) return enrichDemoLyricsWithWords(lines)
    }
    return [{ time: 0, text: `${queued.title} · 暂无离线演示歌词` }]
  }
  const bySong = data.lyricsBySongId[String(itemId)]
  if (bySong?.length) return enrichDemoLyricsWithWords(bySong)
  return [{ time: 0, text: '欢迎来到 TSBot 在线体验' }]
}

function toPlaylistPayload(pl: SnapshotPlaylist) {
  const tracks = pl.trackIds
    .map((id) => songById.get(id))
    .filter((s): s is SnapshotSong => Boolean(s))
  return {
    id: pl.id,
    name: pl.name,
    coverImgUrl: pl.cover || fallbackCover,
    picUrl: pl.cover || fallbackCover,
    creator: { nickname: pl.creator },
    description: pl.description,
    trackCount: pl.trackCount || tracks.length,
    playCount: pl.playCount,
    tags: pl.tags,
    tracks: tracks.map(toNeteaseSong),
  }
}

const demoUserQrPolls = new Map<string, number>()

const DEMO_QR_SVG_DATA_URL =
  'data:image/svg+xml;utf8,' +
  encodeURIComponent(
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">' +
      '<rect width="120" height="120" fill="#ffffff"/>' +
      '<rect x="10" y="10" width="32" height="32" fill="none" stroke="#111827" stroke-width="6"/>' +
      '<rect x="20" y="20" width="12" height="12" fill="#111827"/>' +
      '<rect x="78" y="10" width="32" height="32" fill="none" stroke="#111827" stroke-width="6"/>' +
      '<rect x="88" y="20" width="12" height="12" fill="#111827"/>' +
      '<rect x="10" y="78" width="32" height="32" fill="none" stroke="#111827" stroke-width="6"/>' +
      '<rect x="20" y="88" width="12" height="12" fill="#111827"/>' +
      '<rect x="52" y="18" width="14" height="14" fill="#2563eb"/>' +
      '<rect x="52" y="52" width="16" height="16" fill="#111827"/>' +
      '<rect x="76" y="54" width="12" height="12" fill="#2563eb"/>' +
      '<rect x="92" y="74" width="16" height="16" fill="#111827"/>' +
      '<rect x="56" y="82" width="14" height="14" fill="#111827"/>' +
      '<rect x="74" y="92" width="12" height="12" fill="#2563eb"/>' +
    '</svg>',
  )

export function demoRequest(path: string, init: RequestInit = {}): unknown {
  const url = new URL(path, 'https://demo.invalid')
  const route = url.pathname
  const method = init.method || 'GET'
  const body = typeof init.body === 'string' ? JSON.parse(init.body) : {}
  const auth = {
    initialized: true,
    authenticated: true,
    must_change_password: false,
    username: 'demo',
    csrf_token: '',
  }
  updateClock()
  let result: unknown

  const demoFeatures = {
    remove_played_from_queue: Boolean(settings['backend.remove_played_from_queue']),
    saved_queues_enabled: Boolean(settings['backend.saved_queues_enabled']),
    auto_resume_queue_on_startup: Boolean(settings['backend.auto_resume_queue_on_startup']),
    radio_enabled: Boolean(settings['backend.radio_enabled']),
    radio_mode: String(settings['backend.radio_mode'] || 'similar_song'),
    upload_media_enabled: Boolean(settings['backend.upload_media_enabled']),
    upload_media_max_mb: Number(settings['backend.upload_media_max_mb'] || 200),
    netease_enabled: Boolean(settings['backend.netease_enabled']),
    qqmusic_enabled: Boolean(settings['backend.qqmusic_enabled']),
    bilibili_enabled: Boolean(settings['backend.bilibili_enabled']),
    kugou_enabled: Boolean(settings['backend.kugou_enabled']),
    jellyfin_enabled: Boolean(settings['backend.jellyfin_enabled']),
    ytdlp_enabled: Boolean(settings['backend.ytdlp_enabled']),
    direct_url_enabled: Boolean(settings['backend.direct_url_enabled']),
    local_music_enabled: Boolean(settings['backend.local_music_enabled']),
    spotify_bridge_enabled: Boolean(settings['backend.spotify_bridge_enabled']),
    qqmusic_auto_renew_enabled: Boolean(settings['backend.qqmusic_auto_renew_enabled']),
    qqmusic_configured: true,
    bot_locale: String(settings['backend.bot_locale'] || 'zh-CN'),
  }

  if (method === 'GET' && route === '/auth/status') result = auth
  else if (method === 'GET' && route === '/features') result = demoFeatures
  else if (method === 'GET' && route === '/config/public') {
    result = {
      app_name: settings['web.app_name'],
      app_icon: '',
      log_level: String(settings['web.log_level'] || 'WARN'),
      audio_fx_admin_only: Boolean(settings['backend.audio_fx_admin_only']),
      features: demoFeatures,
      music_quality: {
        netease: {
          default: settings['backend.netease_default_quality'],
          options: qualityOptions['backend.netease_default_quality'],
        },
        qqmusic: {
          default: settings['backend.qqmusic_default_quality'],
          options: qualityOptions['backend.qqmusic_default_quality'],
        },
        kugou: {
          default: settings['backend.kugou_default_quality'],
          options: qualityOptions['backend.kugou_default_quality'],
        },
        jellyfin: {
          default: settings['backend.jellyfin_quality'],
          options: qualityOptions['backend.jellyfin_quality'],
        },
      },
    }
  } else if (method === 'GET' && route === '/voice/status') {
    const selected = queue.find((item) => item.id === currentId)
    const { ok: _ok, ...sleepTimer } = resolveSleepTimerState()
    result = {
      state: selected ? (playing ? 'playing' : 'paused') : 'idle',
      track_id: selected?.id,
      source_track_id: selected?.track_id || '',
      source: selected?.track_id ? selected.track_id.split(':')[0] : '',
      now_playing_title: selected?.title || '',
      now_playing_artist: selected?.artist || '',
      now_playing_album: selected?.album || '',
      artwork_url: selected?.artwork || '',
      current_time: position,
      duration: selected?.duration || 0,
      volume_percent: volume,
      is_shuffled: shuffled,
      repeat_mode: repeat,
      voice_connected: true,
      teamspeak_connected: true,
      voice_config_revision: 'demo',
      sleep_timer: sleepTimer,
    }
  } else if (route === '/voice/sleep-timer' && method === 'GET') {
    result = resolveSleepTimerState()
  } else if (route === '/voice/sleep-timer' && method === 'PUT') {
    const mode = String(body.mode || '').trim().toLowerCase()
    if (mode === 'off') {
      sleepTimerMode = 'off'
      sleepTimerEndsAtMs = null
    } else if (mode === 'after_track') {
      sleepTimerMode = 'after_track'
      sleepTimerEndsAtMs = null
    } else if (mode === 'minutes') {
      const minutes = Number(body.minutes)
      if (!Number.isFinite(minutes) || minutes <= 0) {
        throw new Error('定时分钟数必须大于 0')
      }
      const clamped = Math.min(1440, minutes)
      sleepTimerMode = 'minutes'
      sleepTimerEndsAtMs = Date.now() + Math.round(clamped * 60_000)
    } else {
      throw new Error('不支持的睡眠定时模式')
    }
    result = resolveSleepTimerState()
  } else if (route === '/voice/sleep-timer' && method === 'DELETE') {
    sleepTimerMode = 'off'
    sleepTimerEndsAtMs = null
    result = resolveSleepTimerState()
  } else if (route === '/queue' && method === 'GET') result = queue
  else if (route === '/queue' && method === 'DELETE') {
    queue = []
    choose(null)
    result = { ok: true }
  } else if (route === '/queue/deduplicate' && method === 'POST') {
    const seen = new Map<string, number>()
    const nextQueue: Track[] = []
    let removed = 0
    for (const item of queue) {
      const key = String(item.track_id || `${item.title}\0${item.artist}`)
      const existingId = seen.get(key)
      if (existingId !== undefined) {
        removed += 1
        if (currentId === item.id) {
          currentId = existingId
        }
      } else {
        seen.set(key, item.id)
        nextQueue.push(item)
      }
    }
    queue = nextQueue
    result = { ok: true, removed, remaining: queue.length }
  } else if (route === '/queue/shuffle-order' && method === 'POST') {
    const originalIds = queue.map((item) => item.id)
    for (let i = queue.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1))
      const tmp = queue[i]
      queue[i] = queue[j]
      queue[j] = tmp
    }
    if (queue.length > 1 && queue.every((item, idx) => item.id === originalIds[idx])) {
      const first = queue[0]
      queue[0] = queue[1]
      queue[1] = first
    }
    result = { ok: true, count: queue.length }
  } else if (route === '/queue/reorder' && method === 'POST') {
    const ids = body.track_ids as number[]
    if (
      !Array.isArray(ids) ||
      ids.length !== queue.length ||
      new Set(ids).size !== queue.length ||
      ids.some((id) => !queue.some((item) => item.id === id))
    ) {
      throw new Error('队列顺序无效')
    }
    queue = ids.map((id) => queue.find((item) => item.id === id)!)
    result = { ok: true }
  } else if (/^\/queue\/\d+\/play$/.test(route) && method === 'POST') {
    const id = Number(route.split('/')[2])
    if (!queue.some((item) => item.id === id)) throw new Error('队列项目不存在')
    choose(id)
    result = { ok: true }
  } else if (/^\/queue\/\d+$/.test(route) && method === 'DELETE') {
    const id = Number(route.split('/')[2])
    queue = queue.filter((item) => item.id !== id)
    if (currentId === id) choose(queue[0]?.id ?? null)
    result = { ok: true }
  } else if (/^\/queue\/(netease|qqmusic|bilibili)$/.test(route) && method === 'POST') {
    const source = route.split('/')[2]
    let item: Track
    if (source === 'bilibili') {
      const bv = String(body.video_id || '')
      const vid =
        data.bilibiliVideos.find((v) => v.video_id === bv) ??
        data.bilibiliVideos[0]
      item = vid
        ? {
            id: nextId++,
            title: vid.title,
            artist: vid.artist,
            album: vid.album,
            artwork: vid.cover || fallbackCover,
            duration: Math.max(1, Math.round(vid.duration_ms / 1000)),
            track_id: `bilibili:${vid.video_id}`,
          }
        : toQueueTrack(data.songs[0], nextId++, source)
    } else if (source === 'qqmusic' && data.qqSongs.length) {
      const mid = String(body.song_mid || body.track_id || '')
      const qSong =
        data.qqSongs.find((s) => s.mid === mid || String(s.id) === mid) ??
        data.qqSongs[0]
      item = {
        id: nextId++,
        title: qSong.name,
        artist: qSong.artists.join(' / '),
        album: qSong.album,
        artwork: qSong.cover || fallbackCover,
        duration: qSong.durationSec,
        track_id: `qqmusic:${qSong.mid}`,
      }
    } else {
      const rawKey = String(body.track_id || body.song_id || body.song_mid || body.id || '')
      const song = songById.get(Number(rawKey)) || data.songs[0]
      item = toQueueTrack(song, nextId++, source)
    }
    queue.push(item)
    if (body.play_now) choose(item.id)
    result = { ok: true, id: item.id, source_url: '' }
  } else if (route === '/voice/fx' && method === 'PUT') {
    const nextPreset =
      typeof body.preset === 'string'
        ? (VALID_FX_PRESETS.has(body.preset) ? body.preset : 'none')
        : fx.preset
    fx = {
      pan: body.pan !== undefined ? Number(body.pan) : fx.pan,
      width: body.width !== undefined ? Number(body.width) : fx.width,
      swap_lr: body.swap_lr !== undefined ? Boolean(body.swap_lr) : fx.swap_lr,
      bass_db: body.bass_db !== undefined ? Number(body.bass_db) : fx.bass_db,
      reverb_mix: body.reverb_mix !== undefined ? Number(body.reverb_mix) : fx.reverb_mix,
      preset: nextPreset,
    }
    result = { ok: true, ...fx }
  } else if (route.startsWith('/voice/') && method !== 'GET') {
    if (route === '/voice/play') {
      if (currentId === null) choose(queue[0]?.id ?? null)
      else playing = true
    } else if (route === '/voice/pause') playing = false
    else if (route === '/voice/stop') choose(null)
    else if (route === '/voice/next') advance(1)
    else if (route === '/voice/previous') advance(-1)
    else if (route === '/voice/seek') {
      const maxDur = queue.find((item) => item.id === currentId)?.duration || 0
      position = Math.min(Math.max(0, Number(body.time) || 0), maxDur)
    } else if (route === '/voice/volume') {
      volume = Math.min(100, Math.max(0, Number(body.volume_percent) || 0))
    } else if (route === '/voice/shuffle') shuffled = !!body.enabled
    else if (route === '/voice/repeat') {
      repeat = ['none', 'once', 'one', 'all'].includes(body.mode) ? body.mode : 'none'
    } else throw new Error('演示模式不支持此操作')
    result = { ok: true }
  } else if (route === '/voice/fx' && method === 'GET') result = fx
  else if (route === '/search' && method === 'GET') {
    const keyword = (url.searchParams.get('keywords') || '').trim().toLowerCase()
    const isDemoShowcase = keyword === 'tsbot'
    const songs = isDemoShowcase
      ? data.songs.slice(0, 6)
      : data.songs.filter((song) =>
          `${song.name} ${song.artists.join(' ')} ${song.album}`.toLowerCase().includes(keyword),
        )
    result = { raw: { result: { songs: songs.map(toNeteaseSong), songCount: songs.length } } }
  } else if (route === '/qqmusic/search/songs' && method === 'GET') {
    const keyword = (url.searchParams.get('keywords') || '').trim().toLowerCase()
    const isDemoShowcase = keyword === 'tsbot'
    if (data.qqSongs.length) {
      const songs = (isDemoShowcase
        ? data.qqSongs.slice(0, 6)
        : data.qqSongs.filter((s) => `${s.name} ${s.artists.join(' ')} ${s.album}`.toLowerCase().includes(keyword))
      ).map(toQqSongPayload)
      result = { songs }
    } else {
      const songs = (isDemoShowcase
        ? data.songs.slice(2, 8)
        : data.songs.filter((song) => `${song.name} ${song.artists.join(' ')} ${song.album}`.toLowerCase().includes(keyword))
      ).map((song) => ({
        ...toNeteaseSong(song),
        mid: `demo${song.id}`,
        singer: song.artists.map((name) => ({ name })),
        album: { name: song.album },
        interval: song.durationSec,
      }))
      result = { songs }
    }
  } else if (route === '/sources/ytdlp/search' && method === 'GET') {
    const keyword = (url.searchParams.get('keywords') || '').trim().toLowerCase()
    const isDemoShowcase = keyword === 'tsbot'
    const samples = [
      {
        track_id: 'ytdlp:demo0001',
        source: 'ytdlp',
        video_id: 'jfKfPfyJRdk',
        extractor: 'Youtube',
        title: 'lofi hip hop radio - beats to relax/study to',
        artist: 'Lofi Girl',
        album: 'YouTube Live',
        duration_ms: null,
        is_live: true,
        cover_url: fallbackCover,
        webpage_url: 'https://www.youtube.com/watch?v=jfKfPfyJRdk',
      },
      {
        track_id: 'ytdlp:demo0002',
        source: 'ytdlp',
        video_id: 'MVPTGNGiI-4',
        extractor: 'Youtube',
        title: 'Midnight Synthwave Drive (Analog Mix)',
        artist: 'RetroFM Demo',
        album: 'YouTube',
        duration_ms: 264000,
        is_live: false,
        cover_url: fallbackCover,
        webpage_url: 'https://www.youtube.com/watch?v=MVPTGNGiI-4',
      },
      {
        track_id: 'ytdlp:demo0003',
        source: 'ytdlp',
        video_id: 'sc-ambient-01',
        extractor: 'Soundcloud',
        title: 'Northern Lights — Ambient Piano Session',
        artist: 'Nordic Keys',
        album: 'SoundCloud',
        duration_ms: 218000,
        is_live: false,
        cover_url: fallbackCover,
        webpage_url: 'https://soundcloud.com/demo/northern-lights',
      },
    ]
    const items =
      !keyword || isDemoShowcase
        ? samples
        : samples.filter((s) => `${s.title} ${s.artist} ${s.extractor} ${s.album}`.toLowerCase().includes(keyword))
    result = { ok: true, items, count: items.length }
  } else if (route === '/sources/ytdlp/resolve' && method === 'POST') {
    const targetUrl = String(body.url || '').trim()
    result = {
      ok: true,
      is_playlist: Boolean(body.allow_playlist),
      playlist_title: body.allow_playlist ? 'Demo Playlist' : '',
      items: [
        {
          track_id: `ytdlp:demo${Date.now()}`,
          source: 'ytdlp',
          extractor: 'yt-dlp',
          title: `Resolved Stream (${targetUrl.slice(0, 42)})`,
          artist: 'yt-dlp Demo',
          album: 'Universal',
          duration_ms: 215000,
          is_live: false,
          cover_url: fallbackCover,
          webpage_url: targetUrl,
        },
      ],
      skipped: 0,
      truncated: false,
    }
  } else if (route === '/queue/ytdlp' && method === 'POST') {
    const id = nextId++
    queue.push({
      id,
      title: String(body.title || body.url || 'yt-dlp Track'),
      artist: String(body.artist || 'YouTube / yt-dlp'),
      album: String(body.album || 'yt-dlp'),
      artwork: String(body.cover_url || fallbackCover),
      duration: body.duration_ms ? Math.round(Number(body.duration_ms) / 1000) : 210,
      track_id: `ytdlp:demo${id}`,
    })
    if (body.play_now) choose(id)
    result = { ok: true, id, ids: [id], count: 1, skipped: 0, truncated: false, playlist_title: '' }
  } else if (route === '/queue/url' && method === 'POST') {
    const id = nextId++
    const title = String(body.title || body.url || 'Direct Stream')
    queue.push({
      id,
      title,
      artist: String(body.artist || 'Internet Radio'),
      album: 'Direct Stream',
      artwork: fallbackCover,
      duration: 0,
      track_id: `url:demo${id}`,
    })
    if (body.play_now) choose(id)
    result = { ok: true, id, title, source: 'url' }
  } else if (route === '/sources/local' && method === 'GET') {
    const subdir = (url.searchParams.get('dir') || '').trim()
    const q = (url.searchParams.get('q') || '').trim().toLowerCase()
    const allLocal = [
      { track_id: 'local:demo1', source: 'local', path: 'OST/01 - Joe Hisaishi - Summer.flac', filename: '01 - Joe Hisaishi - Summer.flac', ext: 'flac', size_bytes: 28400120, title: 'Summer', artist: 'Joe Hisaishi', album: 'OST', duration_ms: 194000, has_lyrics: true },
      { track_id: 'local:demo2', source: 'local', path: 'Chill/Night Coffee.mp3', filename: 'Night Coffee.mp3', ext: 'mp3', size_bytes: 8420100, title: 'Night Coffee', artist: 'LoFi Lab', album: 'Chill', duration_ms: 212000, has_lyrics: false },
      { track_id: 'local:demo3', source: 'local', path: 'Ambient Rain.opus', filename: 'Ambient Rain.opus', ext: 'opus', size_bytes: 5120400, title: 'Ambient Rain', artist: 'Studio Demo', album: 'Local', duration_ms: 245000, has_lyrics: true },
    ]
    const filtered = q === 'tsbot'
      ? allLocal
      : q
        ? allLocal.filter((i) => `${i.title} ${i.artist} ${i.album} ${i.path}`.toLowerCase().includes(q))
        : subdir
          ? allLocal.filter((i) => i.path.startsWith(`${subdir}/`))
          : allLocal.filter((i) => !i.path.includes('/'))
    result = {
      ok: true,
      exists: true,
      subdir,
      parent: '',
      directories: !subdir && !q ? [{ name: 'OST', path: 'OST' }, { name: 'Chill', path: 'Chill' }] : [],
      items: filtered,
      total: filtered.length,
      has_more: false,
    }
  } else if (route === '/queue/local' && method === 'POST') {
    const id = nextId++
    const p = String(body.path || 'Local Track')
    const base = p.split('/').pop() || p
    queue.push({
      id,
      title: base.replace(/\.[^.]+$/, ''),
      artist: 'Local Library',
      album: 'Local',
      artwork: fallbackCover,
      duration: 210,
      track_id: `local:demo${id}`,
    })
    if (body.play_now) choose(id)
    result = { ok: true, id, ids: [id], count: 1, source: 'local' }
  } else if (route === '/bilibili/search/videos' && method === 'GET') {
    const keyword = (url.searchParams.get('keywords') || '').trim().toLowerCase()
    const isDemoShowcase = keyword === 'tsbot'
    const items = (isDemoShowcase
      ? data.bilibiliVideos.slice(0, 5)
      : data.bilibiliVideos.filter((v) =>
          `${v.title} ${v.artist} ${v.album} ${v.description}`.toLowerCase().includes(keyword),
        )
    ).map((v) => ({
      video_id: v.video_id,
      title: v.title,
      artist: v.artist,
      album: v.album,
      artwork_url: v.cover || fallbackCover,
      duration_ms: v.duration_ms,
      description: v.description || '交互演示数据，来自公开快照。',
    }))
    result = { items, has_more: false }
  } else if (route === '/netease/search/hot') {
    result = { result: { hots: data.hotKeywords.map((first) => ({ first })) } }
  } else if (route === '/netease/search/default') {
    result = { data: { showKeyword: data.defaultKeyword } }
  } else if (route === '/netease/search/suggest') {
    const keyword = (url.searchParams.get('keywords') || '').trim().toLowerCase()
    const matches = data.songs
      .filter((s) => s.name.toLowerCase().includes(keyword))
      .slice(0, 6)
      .map((s) => ({ keyword: s.name }))
    result = { result: { allMatch: matches } }
  } else if (route === '/netease/playlist/categories') {
    result = { sub: [{ name: '全部' }, ...data.categories.map((name) => ({ name }))] }
  } else if (route === '/netease/playlist/search') {
    const kw = (url.searchParams.get('keywords') || '').trim().toLowerCase()
    const limit = Math.max(1, Math.min(50, Number(url.searchParams.get('limit') || 30)))
    const offset = Math.max(0, Number(url.searchParams.get('offset') || 0))
    const matched = kw
      ? data.playlists.filter((p) => {
          const hay = [
            p.name,
            p.description,
            p.creator,
            ...(p.tags || []),
          ]
            .join(' ')
            .toLowerCase()
          return hay.includes(kw)
        })
      : []
    const page = matched.slice(offset, offset + limit).map(toPlaylistPayload)
    result = {
      playlists: page,
      total: matched.length,
      offset,
      limit,
      has_more: offset + page.length < matched.length,
      result: {
        playlists: page,
        playlistCount: matched.length,
      },
    }
  } else if (route === '/netease/playlists') {
    const demoPlaylists = data.playlists.map(toPlaylistPayload)
    const created = [
      {
        id: demoPlaylists[0]?.id ?? 990001,
        name: 'TSBot 演示账号喜欢的音乐',
        coverImgUrl: demoPlaylists[0]?.coverImgUrl || fallbackCover,
        trackCount: Math.min(12, data.songs.length),
        playCount: 1280,
        description: '个人红心歌单（演示）',
        tags: ['我喜欢'],
        creator: { userId: 10086, nickname: 'TSBot 演示账号' },
        subscribed: false,
        specialType: 5,
        privacy: 0,
        is_liked: true,
        category: 'created',
      },
      ...(demoPlaylists[1]
        ? [
            {
              ...demoPlaylists[1],
              creator: { userId: 10086, nickname: 'TSBot 演示账号' },
              subscribed: false,
              specialType: 0,
              privacy: 0,
              is_liked: false,
              category: 'created',
            },
          ]
        : []),
      ...(demoPlaylists[2]
        ? [
            {
              ...demoPlaylists[2],
              name: `${demoPlaylists[2].name}（私密自建）`,
              creator: { userId: 10086, nickname: 'TSBot 演示账号' },
              subscribed: false,
              specialType: 0,
              privacy: 10,
              is_liked: false,
              category: 'created',
            },
          ]
        : []),
    ]
    const collected = demoPlaylists.slice(3).map((pl) => ({
      ...pl,
      subscribed: true,
      specialType: 0,
      privacy: 0,
      is_liked: false,
      category: 'collected',
    }))
    const all = [...created, ...collected]
    result = {
      code: 200,
      uid: '10086',
      nickname: 'TSBot 演示账号',
      playlist: all,
      created,
      collected,
      total: all.length,
      has_more: false,
    }
  } else if (/^\/netease\/playlist\/\d+\/detail$/.test(route)) {
    const pid = Number(route.split('/')[3])
    const found = data.playlists.find((p) => p.id === pid) ?? data.playlists[0]
    result = { playlist: toPlaylistPayload(found) }
  } else if (
    ['/netease/playlist/top', '/netease/playlist/highquality', '/netease/recommend/playlists'].includes(route)
  ) {
    const cat = (url.searchParams.get('cat') || '').trim()
    const filtered =
      cat && cat !== '全部'
        ? data.playlists.filter((p) => p.tags.includes(cat) || p.name.includes(cat))
        : data.playlists
    const playlists = (filtered.length ? filtered : data.playlists).map(toPlaylistPayload)
    result = { playlists, result: playlists }
  } else if (route === '/netease/toplist') {
    const freqs = ['刚刚更新', '每天更新', '每周四更新', '每周五更新']
    result = {
      list: data.playlists.slice(0, 8).map((pl, idx) => ({
        id: String(pl.id),
        name: pl.name,
        coverImgUrl: pl.cover || fallbackCover,
        updateFrequency: freqs[idx % freqs.length],
        description: pl.description,
        playCount: pl.playCount,
        trackCount: pl.trackCount || pl.trackIds.length,
      })),
    }
  } else if (route === '/netease/recommend/songs') {
    const reasons = ['根据你的红心推荐', '超 78% 人单曲循环', '近期热门好评', '与你常听风格契合']
    result = {
      requires_login: false,
      songs: data.songs.slice(0, 12).map((s, idx) => ({
        ...toNeteaseSong(s),
        fee: idx % 3 === 0 ? 1 : 0,
        reason: reasons[idx % reasons.length],
      })),
    }
  } else if (route === '/netease/personal-fm') {
    const offset = Math.floor(Math.random() * Math.max(1, data.songs.length - 4))
    result = {
      requires_login: false,
      songs: data.songs.slice(offset, offset + 5).map(toNeteaseSong),
    }
  } else if (route === '/netease/qr/key' && method === 'GET') {
    const unikey = `demo-ne-${Date.now()}`
    demoUserQrPolls.set(unikey, 0)
    result = { code: 200, data: { unikey } }
  } else if (route === '/netease/qr/create' && method === 'GET') {
    result = { code: 200, data: { qrurl: 'https://music.163.com/', qrimg: DEMO_QR_SVG_DATA_URL } }
  } else if (route === '/netease/qr/check' && method === 'GET') {
    const key = url.searchParams.get('key') || ''
    const polls = (demoUserQrPolls.get(key) ?? 0) + 1
    demoUserQrPolls.set(key, polls)
    if (polls < 2) {
      result = { code: 802, message: '演示模式：已扫码，模拟确认中...' }
    } else {
      demoUserQrPolls.delete(key)
      result = { code: 803, message: '授权登录成功（演示）', cookie: 'MUSIC_U=demo_personal_netease_session' }
    }
  } else if (route === '/qqmusic/user/qr/start' && method === 'POST') {
    const sessionId = `demo-qq-${Date.now()}`
    demoUserQrPolls.set(sessionId, 0)
    result = {
      ok: true,
      session_id: sessionId,
      qr_image_base64: DEMO_QR_SVG_DATA_URL,
      expires_in: 180,
    }
  } else if (route === '/qqmusic/user/qr/check' && method === 'GET') {
    const sid = url.searchParams.get('session_id') || ''
    const polls = (demoUserQrPolls.get(sid) ?? 0) + 1
    demoUserQrPolls.set(sid, polls)
    if (polls < 2) {
      result = { status: 'scanning', message: '演示模式：已扫码，模拟确认中...' }
    } else {
      demoUserQrPolls.delete(sid)
      result = {
        status: 'authorized',
        uin: '10001',
        cookie: 'uin=o10001; qqmusic_uin=10001; qm_keyst=demo_personal_qq_key; qqmusic_key=demo_personal_qq_key; login_type=2; tmeLoginType=2',
        session_bundle: 'demo_encrypted_qq_renewal_bundle_v1',
        has_renewal: true,
        expires_at: Math.floor(Date.now() / 1000) + 72 * 3600,
        message: '演示模式登录成功',
      }
    }
  } else if (route === '/qqmusic/user/refresh' && method === 'POST') {
    const bundle = String(body.session_bundle || '').trim()
    if (!bundle) {
      result = { ok: false, status: 'reauth_required', message: '缺少自动续期凭据' }
    } else {
      result = {
        ok: true,
        status: 'refreshed',
        uin: '10001',
        cookie: 'uin=o10001; qqmusic_uin=10001; qm_keyst=demo_refreshed_qq_key; qqmusic_key=demo_refreshed_qq_key; login_type=2; tmeLoginType=2',
        session_bundle: 'demo_encrypted_qq_renewal_bundle_v2',
        has_renewal: true,
        expires_at: Math.floor(Date.now() / 1000) + 72 * 3600,
        message: '演示模式：QQ 音乐个人 Key 已续期',
      }
    }
  } else if (route === '/qqmusic/user/cookie/validate' && method === 'POST') {
    const raw = String(body.cookie || '').trim()
    if (!raw) throw new Error('Cookie 不能为空')
    result = { ok: true, uin: '10001', nickname: 'TSBot 演示账号', cookie: raw }
  } else if (route === '/bilibili/user/qr/start' && method === 'POST') {
    const sessionId = `demo-bili-${Date.now()}`
    demoUserQrPolls.set(sessionId, 0)
    result = {
      ok: true,
      session_id: sessionId,
      qr_url: 'https://www.bilibili.com/',
      qr_image_base64: DEMO_QR_SVG_DATA_URL,
      expires_in: 180,
    }
  } else if (route === '/bilibili/user/qr/check' && method === 'GET') {
    const sid = url.searchParams.get('session_id') || ''
    const polls = (demoUserQrPolls.get(sid) ?? 0) + 1
    demoUserQrPolls.set(sid, polls)
    if (polls < 2) {
      result = { status: 'scanned', message: '演示模式：已扫码，模拟确认中...' }
    } else {
      demoUserQrPolls.delete(sid)
      result = {
        status: 'authorized',
        mid: 946974,
        uname: 'TSBot B站演示号',
        cookie: 'SESSDATA=demo_personal_bili_sess; DedeUserID=946974',
        message: '演示模式登录成功',
      }
    }
  } else if (route === '/bilibili/user/cookie/validate' && method === 'POST') {
    const raw = String(body.cookie || '').trim()
    if (!raw) throw new Error('Cookie 不能为空')
    result = { ok: true, mid: 946974, uname: 'TSBot B站演示号', cookie: raw }
  } else if (route === '/netease/likes') {
    result = {
      songs: data.songs.slice(0, 12).map(toNeteaseSong),
      has_more: false,
      offset: 0,
      limit: 200,
    }
  } else if (route === '/qqmusic/likes' && method === 'GET') {
    const qqTracks = data.qqSongs.map((s) => ({
      id: String(s.id),
      source: 'qqmusic',
      track_id: `qqmusic:${s.mid}`,
      song_mid: s.mid,
      name: s.name,
      title: s.name,
      artist: s.artists.join(', '),
      album: s.album,
      album_mid: '',
      artwork_url: s.cover || fallbackCover,
      ar: s.artists.map((name) => ({ name })),
      al: { name: s.album, picUrl: s.cover || fallbackCover },
      dt: s.durationSec * 1000,
      duration_ms: s.durationSec * 1000,
    }))
    result = {
      logged_in: true,
      uin: '10001',
      nickname: 'TSBot 演示账号',
      liked_playlist_id: '646422645',
      total: qqTracks.length,
      songs: qqTracks,
      playlists: [
        {
          id: '646422645',
          source: 'qqmusic',
          kind: 'playlist',
          name: '我喜欢',
          coverImgUrl: qqTracks[0]?.artwork_url || '',
          song_count: qqTracks.length,
          trackCount: qqTracks.length,
          playCount: 1280,
          dirid: 201,
          is_liked: true,
          category: 'created',
          creator: { nickname: 'TSBot 演示账号' },
          url: 'https://y.qq.com/n/ryqq/playlist/646422645',
        },
        {
          id: '9319884303',
          source: 'qqmusic',
          kind: 'playlist',
          name: 'KTV 精选（演示）',
          coverImgUrl: qqTracks[1]?.artwork_url || qqTracks[0]?.artwork_url || '',
          song_count: qqTracks.length,
          trackCount: qqTracks.length,
          playCount: 320,
          dirid: 1,
          is_liked: false,
          category: 'created',
          creator: { nickname: 'TSBot 演示账号' },
          url: 'https://y.qq.com/n/ryqq/playlist/9319884303',
        },
      ],
    }
  } else if (/^\/qqmusic\/playlist\/[^/]+\/detail$/.test(route) && method === 'GET') {
    const pid = decodeURIComponent(route.split('/')[3] || '')
    const qqTracks = data.qqSongs.map((s) => ({
      id: String(s.id),
      source: 'qqmusic',
      track_id: `qqmusic:${s.mid}`,
      song_mid: s.mid,
      name: s.name,
      title: s.name,
      artist: s.artists.join(', '),
      album: s.album,
      album_mid: '',
      artwork_url: s.cover || fallbackCover,
      ar: s.artists.map((name) => ({ name })),
      al: { name: s.album, picUrl: s.cover || fallbackCover },
      dt: s.durationSec * 1000,
      duration_ms: s.durationSec * 1000,
    }))
    result = {
      playlist: {
        id: pid,
        source: 'qqmusic',
        kind: 'playlist',
        name: pid === '646422645' ? '我喜欢' : `QQ 音乐歌单 ${pid}`,
        coverImgUrl: qqTracks[0]?.artwork_url || '',
        description: '演示模式 QQ 音乐歌单详情',
        playCount: 1280,
        trackCount: qqTracks.length,
        createTime: Date.now() - 86400_000 * 30,
        creator: { nickname: 'TSBot 演示账号', avatarUrl: '' },
        url: `https://y.qq.com/n/ryqq/playlist/${pid}`,
        tracks: qqTracks,
      },
    }
  } else if (route === '/queue/qqmusic/playlist' && method === 'POST') {
    const addedIds: number[] = []
    for (const s of data.qqSongs) {
      const item: Track = {
        id: nextId++,
        track_id: `qqmusic:${s.mid}`,
        title: s.name,
        artist: s.artists.join(' / '),
        album: s.album,
        artwork: s.cover || fallbackCover,
        duration: s.durationSec,
      }
      queue.push(item)
      addedIds.push(item.id)
    }
    if (body.play_first && addedIds.length) {
      choose(addedIds[0])
      playing = true
    }
    result = { ok: true, added: addedIds.length, failed: 0, title: 'QQ 音乐演示歌单', playback_error: '' }
  } else if (route === '/bilibili/user/collections' && method === 'GET') {
    const reqMid = Number(url.searchParams.get('mid') || 946974) || 946974
    const firstCover = data.bilibiliVideos[0]?.cover || fallbackCover
    const secondCover = data.bilibiliVideos[1]?.cover || firstCover
    result = {
      logged_in: true,
      mid: reqMid,
      uname: 'TSBot B站演示号',
      created: [
        {
          kind: 'fav',
          id: 3600132992,
          mid: reqMid,
          title: '默认收藏夹 · 演示音乐',
          cover: firstCover,
          media_count: data.bilibiliVideos.length,
          creator: 'TSBot B站演示号',
          category: 'created',
          attr: 0,
          intro: '演示 B 站自建收藏夹',
          url: `https://space.bilibili.com/${reqMid}/favlist?fid=3600132992`,
        },
      ],
      collected: [
        {
          kind: 'season',
          id: 2046621,
          mid: 946974,
          title: '治愈系钢琴现场合集（演示）',
          cover: secondCover,
          media_count: data.bilibiliVideos.length,
          creator: 'Demo UP',
          category: 'collected',
          attr: 0,
          intro: '演示 B 站收藏合集',
          url: 'https://space.bilibili.com/946974/channel/collectiondetail?sid=2046621',
        },
      ],
      warnings: [],
    }
  } else if (route === '/bilibili/collections/resolve' && method === 'GET') {
    const kindParam = String(url.searchParams.get('kind') || '').trim().toLowerCase()
    const rawUrl = String(url.searchParams.get('url') || '').trim()
    const isSeason = kindParam === 'season' || rawUrl.includes('collectiondetail') || rawUrl.includes('sid=')
    const colId = Number(url.searchParams.get('collection_id') || (isSeason ? 2046621 : 3600132992)) || 3600132992
    const colMid = Number(url.searchParams.get('mid') || 946974) || 946974
    const items = data.bilibiliVideos.map((v) => ({
      video_id: v.video_id,
      track_id: `bilibili:${v.video_id}`,
      title: v.title,
      duration_ms: v.duration_ms,
      artwork_url: v.cover || fallbackCover,
      artist: v.artist,
    }))
    result = {
      kind: isSeason ? 'season' : 'fav',
      id: colId,
      mid: colMid,
      title: isSeason ? '治愈系钢琴现场合集（演示）' : '默认收藏夹 · 演示音乐',
      total: items.length,
      truncated: false,
      cover: items[0]?.artwork_url || '',
      creator: isSeason ? 'Demo UP' : 'TSBot B站演示号',
      description: '演示模式 B 站收藏夹/合集详情',
      url: rawUrl || (isSeason
        ? `https://space.bilibili.com/${colMid}/channel/collectiondetail?sid=${colId}`
        : `https://space.bilibili.com/${colMid}/favlist?fid=${colId}`),
      items,
    }
  } else if (route === '/queue/bilibili/collection' && method === 'POST') {
    const ids: number[] = []
    for (const v of data.bilibiliVideos) {
      const item: Track = {
        id: nextId++,
        track_id: `bilibili:${v.video_id}`,
        title: v.title,
        artist: v.artist,
        album: 'B站收藏/合集',
        artwork: v.cover || fallbackCover,
        duration: Math.round((v.duration_ms || 0) / 1000),
      }
      queue.push(item)
      ids.push(item.id)
    }
    if (body.play_now && ids.length) {
      choose(ids[0])
      playing = true
    }
    result = {
      ok: true,
      kind: body.kind || 'fav',
      collection_id: Number(body.collection_id || 3600132992),
      title: '演示 B 站列表',
      total: ids.length,
      truncated: false,
      count: ids.length,
      skipped: 0,
      ids,
      id: ids[0] || 0,
    }
  } else if (/^\/lyrics\/\d+$/.test(route)) {
    const itemId = Number(route.split('/')[2])
    result = { lyrics: resolveLyricsForItem(itemId) }
  } else if (/^\/netease\/song\/\d+\/lyric$/.test(route)) {
    const songId = route.split('/')[3]
    const lines = data.lyricsBySongId[songId] ?? []
    const lrc = lines.map((ln) => `[${formatLrcTag(ln.time)}]${ln.text}`).join('\n')
    const tlyric = lines
      .filter((ln) => Boolean(ln.trans))
      .map((ln) => `[${formatLrcTag(ln.time)}]${ln.trans}`)
      .join('\n')
    result = { lrc: { lyric: lrc }, tlyric: { lyric: tlyric } }
  } else if (/^\/qqmusic\/song\/[^/]+\/lyric$/.test(route)) {
    const songMid = route.split('/')[3]
    const rawId = songMid.replace(/^demo/, '')
    const lines = data.lyricsBySongId[rawId] ?? [{ time: 0, text: '欢迎来到 TSBot 在线体验' }]
    result = {
      lyric: {
        lyric: lines.map((ln) => ({ time: formatLrcTag(ln.time), lyric: ln.text })),
      },
    }
  } else if (route === '/history/stats' && method === 'GET') {
    const rawDays = url.searchParams.get('days')
    const days = rawDays === null || rawDays === '' ? 30 : Math.max(0, Math.floor(Number(rawDays) || 0))
    result = buildDemoHistoryStats(days)
  } else if (route === '/history' && method === 'GET') {
    result = history.map((item) => ({ ...item }))
  } else if (/^\/history\/\d+\/replay$/.test(route) && method === 'POST') {
    const source = history.find((item) => item.id === Number(route.split('/')[2]))
    if (!source) throw new Error('历史记录不存在')
    const { played_at: _playedAt, requested_by: _requestedBy, ...trackBase } = source
    const item: Track = { ...trackBase, id: nextId++ }
    queue.push(item)
    if (url.searchParams.get('play_now') === 'true') choose(item.id)
    result = { ok: true, id: item.id }
  } else if (route === '/admin/cache' && method === 'GET') {
    result = buildDemoCachePayload()
  } else if (route === '/admin/cache/clear' && method === 'POST') {
    const target = String(body.target || '').trim().toLowerCase()
    if (!['bilibili', 'ytdlp', 'uploads', 'all'].includes(target)) {
      throw new Error('无效的缓存清理目标')
    }
    const keys: Array<keyof DemoCacheState> =
      target === 'all' ? ['bilibili', 'ytdlp', 'uploads'] : [target as keyof DemoCacheState]
    let cleared_files = 0
    let cleared_bytes = 0
    for (const key of keys) {
      cleared_files += demoCaches[key].files
      cleared_bytes += demoCaches[key].bytes
      demoCaches[key].files = 0
      demoCaches[key].bytes = 0
    }
    result = {
      ok: true,
      cleared_files,
      cleared_bytes,
      ...buildDemoCachePayload(),
    }
  } else if (route === '/admin/commands' && method === 'GET') {
    result = buildDemoCommandsPayload()
  } else if (route === '/admin/commands' && method === 'PUT') {
    const prevDiscordPrefix = String(settings['voice.discord_command_prefix'] ?? '!')
    if (body.reset) {
      commandPrefix = ''
      commandRequirePrefix = false
      settings['voice.discord_command_prefix'] = '!'
      commandOverrides = {}
    } else {
      if (body.prefix !== undefined) {
        commandPrefix = String(body.prefix ?? '').trim()
      }
      if (body.require_prefix !== undefined) {
        commandRequirePrefix = Boolean(body.require_prefix)
      }
      if (body.discord_prefix !== undefined) {
        settings['voice.discord_command_prefix'] = String(body.discord_prefix ?? '').trim()
      }
      if (body.commands && typeof body.commands === 'object') {
        for (const spec of DEMO_COMMAND_SPECS) {
          const entry = body.commands[spec.id]
          if (!entry || typeof entry !== 'object') continue
          const enabled = entry.enabled !== false
          const aliases = normalizeAliasList(entry.aliases)
          if (enabled && sameAliasList(aliases, spec.default_aliases)) {
            delete commandOverrides[spec.id]
          } else {
            commandOverrides[spec.id] = { enabled, aliases }
          }
        }
      }
    }
    const nextDiscordPrefix = String(settings['voice.discord_command_prefix'] ?? '!')
    const restart_required = nextDiscordPrefix !== prevDiscordPrefix ? ['voice'] : []
    result = { ok: true, restart_required, ...buildDemoCommandsPayload() }
  } else if (route === '/admin/settings' && method === 'GET') result = payload()
  else if (route === '/admin/settings' && method === 'PUT') {
    const values = body.values || {}
    for (const [key, val] of Object.entries(values)) {
      if (!Object.prototype.hasOwnProperty.call(settings, key)) {
        throw new Error('演示模式不接收密码或平台凭据')
      }
      if (DEMO_SENSITIVE_KEYS.has(key) && val !== '' && val !== null && val !== undefined) {
        throw new Error('演示模式不接收密码或平台凭据')
      }
    }
    const nextSettings = { ...settings }
    for (const [key, val] of Object.entries(values)) {
      if (DEMO_SENSITIVE_KEYS.has(key)) continue
      nextSettings[key] = val as string | number | boolean
    }
    settings = nextSettings
    applyPending = !body.apply
    result = { ...payload(), ok: true, voice_restart_requested: false }
  } else if (route === '/admin/diagnostics' && method === 'GET') {
    result = {
      demo: true,
      ready: true,
      driver: String(settings['voice.driver'] || 'teamspeak'),
      deployment_mode: 'aio',
      version: '1.4.8',
      checks: [
        check('backend', '后端与数据库', '模拟后端与数据库读取正常'),
        check('encryption', '启动加密密钥', '模拟自动持久化加密密钥已就绪 (data/.cookie_key)'),
        { ...check('voice', 'Voice 服务', '模拟语音服务就绪（耗时 6 ms）'), latency_ms: 6 },
        check('teamspeak', 'TeamSpeak 连接', '模拟机器人已连接；未连接真实服务器'),
        { ...check('netease', '网易云 API（可选）', '模拟音乐接口就绪（耗时 42 ms）；已登录演示账号'), latency_ms: 42 },
        check('ffmpeg', 'FFmpeg 音频引擎', '已检测到内置 FFmpeg（Demo 模拟）'),
        check('disk_space', '数据目录与磁盘空间', '数据目录可写，当前可用空间约 128.0 GiB（Demo 模拟）'),
      ],
    }
  } else if (route === '/admin/diagnostics/report' && method === 'GET') {
    result = {
      demo: true,
      ready: true,
      driver: String(settings['voice.driver'] || 'teamspeak'),
      version: '1.4.8',
      generated_at: new Date().toISOString(),
      markdown: [
        '### NeteaseTSBot Sanitized Diagnostics Report (Demo)',
        '',
        '- **Version**: `v1.4.8`',
        `- **Voice Driver**: \`${String(settings['voice.driver'] || 'teamspeak')}\``,
        '- **Overall Ready**: `Yes (Demo Simulation)`',
        '',
        '_Note: Demo mode simulated output. Cookies, tokens, and secrets are never included._',
      ].join('\n'),
    }
  } else if (route === '/admin/diagnostics/test-tone' && method === 'POST') {
    result = {
      ok: true,
      demo: true,
      duration_s: 3.0,
      title: 'TSBot 3s Test Tone (Demo)',
    }
  } else if (route === '/admin/radio/test' && method === 'POST') {
    const mode = String(settings['backend.radio_mode'] || 'similar_song')
    const sample = data.songs[Math.floor(Math.random() * data.songs.length)] || data.songs[0]
    const item = toQueueTrack(sample, nextId++, 'netease')
    queue.push(item)
    choose(item.id)
    playing = true
    result = {
      ok: true,
      item_id: item.id,
      trial: false,
      source_mode: mode,
      title: item.title,
      artist: item.artist,
      song_id: item.track_id.replace(/^netease:/, ''),
    }
  } else if (
    (route === '/admin/backup/export' || route === '/api/manager/backup/export') &&
    method === 'GET'
  ) {
    const isMulti = route.startsWith('/api/manager/')
    const includeSec = url.searchParams.get('include_secrets') !== 'false'
    result = {
      demo: true,
      schema_version: 1,
      app_version: '1.4.8',
      created_at: new Date().toISOString(),
      scope: isMulti ? 'multi' : 'single',
      include_secrets: includeSec,
      bots: isMulti
        ? demoManagedBots.map((b) => ({ id: b.id, name: b.name, driver: b.driver, is_default: b.is_default }))
        : [{ id: 'default', name: '主机器人', driver: 'teamspeak', is_default: true }],
    }
  } else if (
    (route === '/admin/backup/inspect' || route === '/api/manager/backup/inspect') &&
    method === 'POST'
  ) {
    result = {
      valid: true,
      schema_version: 1,
      app_version: '1.4.8',
      created_at: new Date().toISOString(),
      scope: demoManagedBots.length > 1 ? 'multi' : 'single',
      include_secrets: true,
      has_cookie_key: true,
      has_extra_bots: demoManagedBots.length > 1,
      bot_count: demoManagedBots.length,
      bots: demoManagedBots.map((b) => ({ id: b.id, name: b.name, driver: b.driver, is_default: b.is_default })),
      file_count: 5,
      total_bytes: 245760,
      warnings: ['演示模式仅模拟备份校验与恢复流程，不会修改真实数据。'],
    }
  } else if (
    (route === '/admin/backup/restore' || route === '/api/manager/backup/restore') &&
    method === 'POST'
  ) {
    result = {
      ok: true,
      scope: demoManagedBots.length > 1 ? 'multi' : 'single',
      include_secrets: true,
      restored_extra_bots: demoManagedBots.filter((b) => !b.is_default).map((b) => b.id),
      pre_restore_backup: './data/backups/pre-restore-demo',
      relogin_required: false,
      restart_recommended: false,
      warnings: [],
    }
  } else if (route === '/api/manager/capabilities' && method === 'GET') {
    result = {
      enabled: true,
      mode: 'aio',
      bot_count: demoManagedBots.length,
      max_bots: 20,
    }
  } else if (route === '/api/manager/auth' && method === 'GET') {
    result = { authenticated: true, must_change_password: false, csrf_token: 'demo-manager-csrf' }
  } else if (route === '/api/manager/bots' && method === 'GET') {
    result = {
      mode: 'aio',
      max_bots: 20,
      bots: demoManagedBots.map((b) => ({ ...b })),
      servers: demoManagedBots.map((b) => ({ id: b.id, name: b.name })),
    }
  } else if (route === '/api/manager/bots' && method === 'POST') {
    const name = String(body.name || '').trim()
    if (!name) throw new Error('机器人名称不能为空')
    const rawId = String(body.id || '').trim().toLowerCase()
    const slug = rawId || `bot-${nextDemoBotPortOffset}`
    if (demoManagedBots.some((b) => b.id === slug)) throw new Error(`机器人 ID '${slug}' 已存在`)
    const offset = nextDemoBotPortOffset++
    const created: DemoManagedBot = {
      id: slug,
      name,
      is_default: false,
      driver: body.driver === 'discord' ? 'discord' : 'teamspeak',
      auto_start: body.auto_start !== false,
      status: body.start_now === false ? 'stopped' : 'running',
      backend_port: 8100 + offset,
      grpc_port: 50100 + offset,
      teamspeak_connected: body.start_now !== false,
      playback_state: 'STATE_IDLE',
      now_playing_title: '',
      console_url: `/s/${slug}/search`,
    }
    demoManagedBots.push(created)
    result = {
      ok: true,
      bot: { ...created },
      cloned_admin_password: body.clone_admin_password !== false,
      servers: demoManagedBots.map((b) => ({ id: b.id, name: b.name })),
    }
  } else if (/^\/api\/manager\/bots\/[^/]+$/.test(route) && (method === 'PATCH' || method === 'PUT')) {
    const bid = decodeURIComponent(route.split('/')[4] || '')
    const found = demoManagedBots.find((b) => b.id === bid)
    if (!found) throw new Error('未找到机器人实例')
    if (typeof body.name === 'string' && body.name.trim()) found.name = body.name.trim()
    if (typeof body.auto_start === 'boolean' && !found.is_default) found.auto_start = body.auto_start
    result = { ok: true, bot: { ...found } }
  } else if (/^\/api\/manager\/bots\/[^/]+\/(start|stop|restart)$/.test(route) && method === 'POST') {
    const parts = route.split('/')
    const bid = decodeURIComponent(parts[4] || '')
    const action = parts[5]
    const found = demoManagedBots.find((b) => b.id === bid)
    if (!found || found.is_default) throw new Error('该实例不支持此操作')
    if (action === 'stop') {
      found.status = 'stopped'
      found.teamspeak_connected = false
    } else {
      found.status = 'running'
      found.teamspeak_connected = true
    }
    result = { ok: true, bot: { ...found } }
  } else if (/^\/api\/manager\/bots\/[^/]+$/.test(route) && method === 'DELETE') {
    const bid = decodeURIComponent(route.split('/')[4] || '')
    if (bid === 'default') throw new Error('主机器人实例不可删除')
    demoManagedBots = demoManagedBots.filter((b) => b.id !== bid)
    result = {
      ok: true,
      deleted: bid,
      purged: url.searchParams.get('purge_data') === 'true',
      servers: demoManagedBots.map((b) => ({ id: b.id, name: b.name })),
    }
  } else if (route === '/admin/version' && method === 'GET') {
    result = {
      current_version: '1.4.8',
      latest_version: '1.4.8',
      update_available: false,
      release_url: 'https://github.com/yichen11818/NeteaseTSBot/releases',
      release_name: 'v1.4.8',
      release_notes: [
        '### v1.4.8 更新摘要',
        '- 新增 Web 端歌单关键词搜索（GET /netease/playlist/search，发现歌单页支持分页、返回保留搜索态与一键入队，#51）',
        '- 新增「我的喜欢 → 网易云音乐 → 我的歌单」个人歌单查看（自建/收藏/私密标识，严格按个人浏览器 Cookie 隔离，#51）',
        '- 歌单详情优先透传个人 X-Netease-Cookie 并修复暗色主题顶栏渐变发白问题',
      ].join('\n'),
      published_at: new Date().toISOString(),
      prerelease: false,
      assets: [],
      deployment_mode: 'aio',
      reachable: true,
    }
  } else if (route === '/saved-queues' && method === 'GET') {
    result = {
      enabled: true,
      items: savedQueues.map(({ tracks: _tracks, ...meta }) => meta),
    }
  } else if (route === '/saved-queues' && method === 'POST') {
    const name = String(body.name || '').trim()
    if (!name) throw new Error('清单名称不能为空')
    if (!queue.length) throw new Error('当前播放队列为空')
    const nowIso = new Date().toISOString()
    const existing = savedQueues.find((q) => q.name.toLowerCase() === name.toLowerCase())
    let entry: SavedQueueDemo
    if (existing) {
      existing.tracks = queue.map((t) => ({ ...t }))
      existing.item_count = existing.tracks.length
      existing.updated_at = nowIso
      entry = existing
    } else {
      entry = {
        id: nextSavedQueueId++,
        name,
        description: String(body.description || ''),
        item_count: queue.length,
        created_at: nowIso,
        updated_at: nowIso,
        tracks: queue.map((t) => ({ ...t })),
      }
      savedQueues.unshift(entry)
    }
    const { tracks: _tracks, ...meta } = entry
    result = { ok: true, saved_queue: { ...meta, skipped_uploads: 0 } }
  } else if (/^\/saved-queues\/\d+\/load$/.test(route) && method === 'POST') {
    const id = Number(route.split('/')[2])
    const found = savedQueues.find((q) => q.id === id)
    if (!found) throw new Error('未找到对应的已存队列清单')
    const mode = body.mode === 'append' ? 'append' : 'replace'
    const cloned = found.tracks.map((t) => ({ ...t, id: nextId++ }))
    if (mode === 'replace') {
      queue = cloned
      if (cloned.length && body.auto_play !== false) choose(cloned[0].id)
    } else {
      queue.push(...cloned)
      if (currentId === null && cloned.length && body.auto_play !== false) choose(cloned[0].id)
    }
    result = { ok: true, loaded_count: cloned.length, mode }
  } else if (/^\/saved-queues\/\d+$/.test(route) && method === 'DELETE') {
    const id = Number(route.split('/')[2])
    savedQueues = savedQueues.filter((q) => q.id !== id)
    result = { ok: true }
  } else if (route === '/kugou/search' && method === 'GET') {
    const keyword = (url.searchParams.get('keywords') || '').trim().toLowerCase()
    const isDemoShowcase = keyword === 'tsbot'
    const songs = (isDemoShowcase
      ? data.songs.slice(4, 10)
      : data.songs.filter((song) => `${song.name} ${song.artists.join(' ')} ${song.album}`.toLowerCase().includes(keyword))
    ).map((song) => ({
      id: `demo${song.id}hash|0|0`,
      name: song.name,
      artist: song.artists.join(' / '),
      album: song.album,
      duration_ms: song.durationSec * 1000,
      cover_url: song.cover || fallbackCover,
    }))
    result = { songs, total: songs.length }
  } else if (route === '/kugou/playlists' && method === 'GET') {
    result = {
      playlists: data.playlists.slice(0, 6).map((p) => ({
        id: String(p.id),
        name: p.name,
        cover_url: p.cover || fallbackCover,
        track_count: p.trackCount,
      })),
    }
  } else if (/^\/kugou\/playlist\/[^/]+$/.test(route) && method === 'GET') {
    const pid = decodeURIComponent(route.slice('/kugou/playlist/'.length))
    const found = data.playlists.find((p) => String(p.id) === pid) ?? data.playlists[0]
    const tracks = (found?.trackIds || [])
      .map((id) => songById.get(id))
      .filter((s): s is SnapshotSong => Boolean(s))
    const sourceSongs = tracks.length ? tracks : data.songs.slice(0, 6)
    result = {
      songs: sourceSongs.map((song) => ({
        id: `demo${song.id}hash|0|0`,
        name: song.name,
        artist: song.artists.join(' / '),
        album: song.album,
        duration_ms: song.durationSec * 1000,
        cover_url: song.cover || fallbackCover,
      })),
    }
  } else if (route === '/kugou/fm' && method === 'GET') {
    result = {
      songs: data.songs.slice(0, 5).map((song) => ({
        id: `demo${song.id}hash|0|0`,
        name: song.name,
        artist: song.artists.join(' / '),
        album: song.album,
        duration_ms: song.durationSec * 1000,
        cover_url: song.cover || fallbackCover,
      })),
    }
  } else if (route === '/queue/kugou' && method === 'POST') {
    const id = nextId++
    const item: Track = {
      id,
      title: String(body.title || body.song_id || 'Kugou Track'),
      artist: String(body.artist || 'Kugou'),
      album: String(body.album || ''),
      artwork: String(body.cover_url || fallbackCover),
      duration: body.duration_ms ? Math.max(1, Math.round(Number(body.duration_ms) / 1000)) : 210,
      track_id: `kugou:${String(body.song_id || id)}`,
    }
    queue.push(item)
    if (body.play_now) choose(id)
    result = { ok: true, id }
  } else if (route === '/jellyfin/status' && method === 'GET') {
    const enabled = Boolean(settings['backend.jellyfin_enabled'])
    result = { enabled, configured: enabled }
  } else if (route === '/jellyfin/search' && method === 'GET') {
    const keyword = (url.searchParams.get('keywords') || '').trim().toLowerCase()
    const isDemoShowcase = keyword === 'tsbot'
    const matched = isDemoShowcase
      ? data.songs.slice(0, 5)
      : data.songs.filter((song) =>
          `${song.name} ${song.artists.join(' ')} ${song.album}`.toLowerCase().includes(keyword),
        )
    result = {
      songs: matched.map((song) => ({
        id: `jf_demo_${song.id}`,
        name: song.name,
        artist: song.artists.join(' / '),
        album: song.album,
        duration_ms: song.durationSec * 1000,
        cover_url: song.cover || fallbackCover,
      })),
      albums: [],
      playlists: [],
    }
  } else if (route === '/jellyfin/library' && method === 'GET') {
    const sample = data.songs.slice(0, 6).map((song) => ({
      id: `jf_demo_${song.id}`,
      name: song.name,
      artist: song.artists.join(' / '),
      album: song.album,
      duration_ms: song.durationSec * 1000,
      cover_url: song.cover || fallbackCover,
    }))
    result = { latest_albums: [], most_played: sample, favorites: sample.slice(0, 3), playlists: [] }
  } else if (route === '/queue/jellyfin' && method === 'POST') {
    const id = nextId++
    const item: Track = {
      id,
      title: String(body.title || body.item_id || 'Jellyfin Track'),
      artist: String(body.artist || 'Jellyfin'),
      album: String(body.album || ''),
      artwork: String(body.cover_url || fallbackCover),
      duration: body.duration_ms ? Math.max(1, Math.round(Number(body.duration_ms) / 1000)) : 210,
      track_id: `jellyfin:${String(body.item_id || id)}`,
    }
    queue.push(item)
    if (body.play_now) choose(id)
    result = { ok: true, id }
  } else if (route === '/upload/media' && method === 'GET') {
    result = {
      enabled: Boolean(settings['backend.upload_media_enabled']),
      max_mb: Number(settings['backend.upload_media_max_mb'] || 200),
      items: [],
    }
  } else if (route === '/resolve/share' && method === 'POST') {
    const text = String(body.text || '').trim()
    const spotifyFullMatch = /(?<![/?&=a-z0-9._-])https?:\/\/open\.spotify\.com\/(?:intl-[a-z]{2}(?:-[a-z]{2})?\/)?(track|playlist|album)\/([a-z0-9]+)/i.exec(text)
    const spotifyShortMatch = !spotifyFullMatch
      ? /(?<![/?&=a-z0-9._-])https?:\/\/spotify\.link\/([a-z0-9_-]+)/i.exec(text)
      : null
    if (!/https?:\/\//i.test(text)) {
      result = { matched: false }
    } else if ((spotifyFullMatch || spotifyShortMatch) && !settings['backend.spotify_bridge_enabled']) {
      result = { matched: false }
    } else if (spotifyFullMatch && (spotifyFullMatch[1].toLowerCase() === 'playlist' || spotifyFullMatch[1].toLowerCase() === 'album')) {
      const kind = spotifyFullMatch[1].toLowerCase() as 'playlist' | 'album'
      const spotifyId = spotifyFullMatch[2]
      const picked = data.songs.slice(0, Math.min(3, data.songs.length))
      let firstQueuedId: number | null = null
      if (body.enqueue) {
        for (const song of picked) {
          const item = toQueueTrack(song, nextId++, 'netease')
          queue.push(item)
          if (firstQueuedId === null) firstQueuedId = item.id
        }
        if (body.play_now && firstQueuedId !== null) choose(firstQueuedId)
      }
      result = {
        matched: true,
        kind,
        platform: 'spotify',
        id: spotifyId,
        enqueued: Boolean(body.enqueue),
        added: picked.length,
        title: kind === 'album' ? 'Demo Spotify Album' : 'Demo Spotify Playlist',
      }
    } else if (spotifyFullMatch || spotifyShortMatch) {
      const spotifyId = spotifyFullMatch ? spotifyFullMatch[2] : spotifyShortMatch![1]
      const sample = data.songs[0]
      const item = toQueueTrack(sample, nextId++, 'netease')
      if (body.enqueue) {
        queue.push(item)
        if (body.play_now) choose(item.id)
      }
      result = {
        matched: true,
        kind: 'song',
        platform: 'spotify',
        id: spotifyId,
        enqueued: Boolean(body.enqueue),
        queue_id: body.enqueue ? item.id : undefined,
        title: sample.name,
        artist: sample.artists.join(' / '),
      }
    } else {
      const sample = data.songs[0]
      const item = toQueueTrack(sample, nextId++, 'netease')
      if (body.enqueue) {
        queue.push(item)
        if (body.play_now) choose(item.id)
      }
      result = {
        matched: true,
        kind: 'song',
        platform: 'netease',
        id: String(sample.id),
        enqueued: Boolean(body.enqueue),
        queue_id: body.enqueue ? item.id : undefined,
        title: sample.name,
        artist: sample.artists.join(' / '),
      }
    }
  } else if (route === '/admin/qqmusic/refresh' && method === 'POST') {
    const nowIso = new Date().toISOString()
    const nextIso = new Date(Date.now() + 86_400_000).toISOString()
    result = {
      ok: true,
      result: 'refreshed',
      message: '演示模式：已模拟续期 QQ 音乐凭据',
      session: {
        renewal_status: 'scheduled',
        auto_renew_enabled: true,
        has_renewal_material: true,
        uin: '10001',
        authorized_at: nowIso,
        last_refresh_at: nowIso,
        next_refresh_at: nextIso,
        failures: 0,
        last_error: '',
      },
    }
  } else if (
    ['/admin/status', '/admin/qqmusic/status', '/admin/bilibili/status', '/admin/kugou/status', '/qqmusic/login/status'].includes(route) &&
    method === 'GET'
  ) {
    const nowIso = new Date().toISOString()
    const nextIso = new Date(Date.now() + 86_400_000).toISOString()
    result = {
      admin_cookie_set: true,
      logged_in: true,
      nickname: route === '/admin/kugou/status' ? 'TSBot Demo' : undefined,
      playwright_available: true,
      demo: true,
      session:
        route === '/admin/qqmusic/status'
          ? {
              renewal_status: 'scheduled',
              auto_renew_enabled: true,
              has_renewal_material: true,
              uin: '10001',
              authorized_at: nowIso,
              last_refresh_at: nowIso,
              next_refresh_at: nextIso,
              failures: 0,
              last_error: '',
            }
          : undefined,
    }
  } else {
    throw new Error('演示模式不连接真实账号或服务。请部署后使用此功能。')
  }

  // Match JSON transport semantics; callers must not mutate the shared demo state.
  return JSON.parse(JSON.stringify(result))
}

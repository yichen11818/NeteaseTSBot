export type AggregatedSourceId =
  | 'netease'
  | 'qqmusic'
  | 'kugou'
  | 'jellyfin'
  | 'bilibili'
  | 'ytdlp'
  | 'local'

export type SearchPlatformId =
  | 'all'
  | AggregatedSourceId
  | 'url'
  | 'upload'

export type UniversalMode = 'ytdlp' | 'url' | 'local'

export interface SourceFeatureFlags {
  netease_enabled: boolean
  qqmusic_enabled: boolean
  bilibili_enabled: boolean
  kugou_enabled: boolean
  jellyfin_enabled: boolean
  ytdlp_enabled: boolean
  direct_url_enabled: boolean
  local_music_enabled: boolean
  upload_media_enabled: boolean
  spotify_bridge_enabled: boolean
}

export const DEFAULT_SOURCE_FEATURES: SourceFeatureFlags = {
  netease_enabled: true,
  qqmusic_enabled: true,
  bilibili_enabled: true,
  kugou_enabled: true,
  jellyfin_enabled: false,
  ytdlp_enabled: true,
  direct_url_enabled: true,
  local_music_enabled: true,
  upload_media_enabled: false,
  spotify_bridge_enabled: true,
}

export function parseSourceFeatures(raw: unknown): SourceFeatureFlags {
  const data = (raw && typeof raw === 'object' ? raw : {}) as Record<string, unknown>
  return {
    netease_enabled: data.netease_enabled !== false,
    qqmusic_enabled: data.qqmusic_enabled !== false,
    bilibili_enabled: data.bilibili_enabled !== false,
    kugou_enabled: data.kugou_enabled !== false,
    jellyfin_enabled: Boolean(data.jellyfin_enabled),
    ytdlp_enabled: data.ytdlp_enabled !== false,
    direct_url_enabled: data.direct_url_enabled !== false,
    local_music_enabled: data.local_music_enabled !== false,
    upload_media_enabled: Boolean(data.upload_media_enabled),
    spotify_bridge_enabled: data.spotify_bridge_enabled !== false,
  }
}

export interface UniversalSourceAvailability {
  ytdlpEnabled?: boolean
  directUrlEnabled?: boolean
  localMusicEnabled?: boolean
}

export function getEnabledUniversalModes(flags: UniversalSourceAvailability): UniversalMode[] {
  const modes: UniversalMode[] = []
  if (flags.ytdlpEnabled !== false) modes.push('ytdlp')
  if (flags.directUrlEnabled !== false) modes.push('url')
  if (flags.localMusicEnabled !== false) modes.push('local')
  return modes
}

export function hasAnyUniversalSource(flags: Pick<SourceFeatureFlags, 'ytdlp_enabled' | 'direct_url_enabled' | 'local_music_enabled'>): boolean {
  return Boolean(flags.ytdlp_enabled || flags.direct_url_enabled || flags.local_music_enabled)
}

export function resolveUniversalMode(
  current: UniversalMode | null | undefined,
  flags: UniversalSourceAvailability,
): UniversalMode | null {
  const enabled = getEnabledUniversalModes(flags)
  if (!enabled.length) return null
  if (current && enabled.includes(current)) return current
  return enabled[0]
}

export function getEnabledSearchableSources(flags: SourceFeatureFlags): AggregatedSourceId[] {
  const list: AggregatedSourceId[] = []
  if (flags.netease_enabled) list.push('netease')
  if (flags.qqmusic_enabled) list.push('qqmusic')
  if (flags.kugou_enabled) list.push('kugou')
  if (flags.jellyfin_enabled) list.push('jellyfin')
  if (flags.bilibili_enabled) list.push('bilibili')
  if (flags.ytdlp_enabled) list.push('ytdlp')
  if (flags.local_music_enabled) list.push('local')
  return list
}

export function canUseAggregatedSearch(flags: SourceFeatureFlags): boolean {
  return getEnabledSearchableSources(flags).length >= 2
}

export function getEnabledSearchPlatforms(flags: SourceFeatureFlags): SearchPlatformId[] {
  const list: SearchPlatformId[] = []
  if (flags.netease_enabled) list.push('netease')
  if (flags.qqmusic_enabled) list.push('qqmusic')
  if (flags.kugou_enabled) list.push('kugou')
  if (flags.jellyfin_enabled) list.push('jellyfin')
  if (flags.bilibili_enabled) list.push('bilibili')
  if (flags.ytdlp_enabled) list.push('ytdlp')
  if (flags.direct_url_enabled) list.push('url')
  if (flags.local_music_enabled) list.push('local')
  if (flags.upload_media_enabled) list.push('upload')
  return list
}

export function resolveSelectedPlatform(
  current: SearchPlatformId,
  flags: SourceFeatureFlags,
): SearchPlatformId | null {
  const enabled = getEnabledSearchPlatforms(flags)
  if (!enabled.length) return null
  if (current === 'all') {
    return canUseAggregatedSearch(flags) ? 'all' : enabled[0]
  }
  if (enabled.includes(current)) return current
  return enabled[0]
}

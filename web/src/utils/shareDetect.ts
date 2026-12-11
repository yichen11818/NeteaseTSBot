/**
 * Detect whether a user-pasted search query looks like a supported app share copy
 * or share short link that should be resolved via `POST /resolve/share`.
 */
export type SharePlatform = 'netease' | 'qqmusic' | 'bilibili' | 'kugou' | 'ytdlp' | 'spotify'

export interface ShareSourceFlags {
  neteaseEnabled?: boolean
  qqmusicEnabled?: boolean
  bilibiliEnabled?: boolean
  kugouEnabled?: boolean
  ytdlpEnabled?: boolean
  spotifyBridgeEnabled?: boolean
}

const SHARE_URL_MATCHERS: Array<{ platform: SharePlatform; pattern: RegExp }> = [
  { platform: 'netease', pattern: /https?:\/\/(?:163cn\.tv|163cn\.link)\/[^\s<>()[\]]+/i },
  { platform: 'netease', pattern: /https?:\/\/(?:y\.)?music\.163\.com\/[^\s<>()[\]]+/i },
  { platform: 'qqmusic', pattern: /https?:\/\/(?:c\d*\.|i\.)?y\.qq\.com\/[^\s<>()[\]]+/i },
  { platform: 'bilibili', pattern: /https?:\/\/b23\.tv\/[^\s<>()[\]]+/i },
  { platform: 'bilibili', pattern: /https?:\/\/(?:www\.|m\.)?bilibili\.com\/video\/[^\s<>()[\]]+/i },
  { platform: 'kugou', pattern: /https?:\/\/(?:t\d*\.|m\.|www\.)?kugou\.com\/[^\s<>()[\]]+/i },
  { platform: 'ytdlp', pattern: /https?:\/\/(?:(?:www\.|m\.|music\.)?youtube\.com\/(?:watch|playlist)|youtu\.be\/)[^\s<>()[\]]+/i },
  {
    platform: 'spotify',
    pattern: /(?<![/?&=a-z0-9._-])https?:\/\/open\.spotify\.com\/(?:intl-[a-z]{2}(?:-[a-z]{2})?\/)?(?:track|playlist|album)\/[a-z0-9]+[^\s<>()[\]]*/i,
  },
  {
    platform: 'spotify',
    pattern: /(?<![/?&=a-z0-9._-])https?:\/\/spotify\.link\/[a-z0-9_-]+[^\s<>()[\]]*/i,
  },
]

export function detectSharePlatform(raw: string): SharePlatform | null {
  const text = String(raw || '').trim()
  if (!text) return null
  for (const matcher of SHARE_URL_MATCHERS) {
    if (matcher.pattern.test(text)) return matcher.platform
  }
  return null
}

export function isSharePlatformEnabled(platform: SharePlatform | null, flags?: ShareSourceFlags): boolean {
  if (!platform) return false
  if (!flags) return true
  switch (platform) {
    case 'netease':
      return flags.neteaseEnabled !== false
    case 'qqmusic':
      return flags.qqmusicEnabled !== false
    case 'bilibili':
      return flags.bilibiliEnabled !== false
    case 'kugou':
      return flags.kugouEnabled !== false
    case 'ytdlp':
      return flags.ytdlpEnabled !== false
    case 'spotify':
      return flags.spotifyBridgeEnabled !== false
  }
}

export function looksLikeShareText(raw: string, flags?: ShareSourceFlags): boolean {
  const platform = detectSharePlatform(raw)
  return isSharePlatformEnabled(platform, flags)
}

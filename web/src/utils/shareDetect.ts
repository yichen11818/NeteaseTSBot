/**
 * Detect whether a user-pasted search query looks like a supported app share copy
 * or share short link that should be resolved via `POST /resolve/share`.
 */
const SHARE_URL_PATTERNS: RegExp[] = [
  /https?:\/\/(?:163cn\.tv|163cn\.link)\/[^\s<>()[\]]+/i,
  /https?:\/\/(?:y\.)?music\.163\.com\/[^\s<>()[\]]+/i,
  /https?:\/\/(?:c\d*\.|i\.)?y\.qq\.com\/[^\s<>()[\]]+/i,
  /https?:\/\/b23\.tv\/[^\s<>()[\]]+/i,
  /https?:\/\/(?:www\.|m\.)?bilibili\.com\/video\/[^\s<>()[\]]+/i,
  /https?:\/\/(?:t\d*\.|m\.|www\.)?kugou\.com\/[^\s<>()[\]]+/i,
  /https?:\/\/(?:(?:www\.|m\.|music\.)?youtube\.com\/(?:watch|playlist)|youtu\.be\/)[^\s<>()[\]]+/i,
]

export function looksLikeShareText(raw: string): boolean {
  const text = String(raw || '').trim()
  if (!text) return false
  return SHARE_URL_PATTERNS.some((re) => re.test(text))
}

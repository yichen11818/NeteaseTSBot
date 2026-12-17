import { apiUrl } from '../api'

// Old search results and browser favorites can still contain HTTP CDN URLs.
export function artworkUrl(value: unknown): string {
  const raw = String(value ?? '').trim()
  if (!raw || raw.startsWith('?')) return ''
  if (raw.startsWith('/api/') && !raw.startsWith('/api/servers/')) {
    return apiUrl(raw.slice(4))
  }
  const url = raw.startsWith('//') ? `https:${raw}` : raw
  try {
    const parsed = new URL(url)
    if (
      parsed.protocol === 'http:'
      && (
        parsed.hostname === 'hdslb.com'
        || parsed.hostname.endsWith('.hdslb.com')
        || parsed.hostname === 'y.gtimg.cn'
        || parsed.hostname.endsWith('.gtimg.cn')
      )
    ) {
      return url.replace(/^http:/i, 'https:')
    }
  } catch { /* Keep local demo assets and relative URLs unchanged. */ }
  return url
}

export function playlistCoverUrl(value: unknown, neteaseParam = '300y300'): string {
  const resolved = artworkUrl(value)
  if (!resolved) return ''
  if (neteaseParam && /^https?:\/\/[^/]*music\.126\.net\//i.test(resolved) && !resolved.includes('?')) {
    return `${resolved}?param=${neteaseParam}`
  }
  return resolved
}

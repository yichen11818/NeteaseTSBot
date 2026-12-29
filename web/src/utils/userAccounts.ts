import { readServerStorage, removeServerStorage, writeServerStorage } from '../servers'

export type PersonalAccountPlatform = 'netease' | 'qqmusic' | 'bilibili'

export const USER_NETEASE_COOKIE_KEY = 'tsbot_user_netease_cookie'
export const USER_QQMUSIC_COOKIE_KEY = 'tsbot_user_qqmusic_cookie'
export const USER_QQMUSIC_SESSION_KEY = 'tsbot_user_qqmusic_session'
export const USER_QQMUSIC_EXPIRES_AT_KEY = 'tsbot_user_qqmusic_expires_at'
export const USER_BILIBILI_COOKIE_KEY = 'tsbot_user_bilibili_cookie'

const NETEASE_COOKIE_ALLOWLIST = new Set(['MUSIC_U', '__csrf', 'NMTID'])
const QQ_REFRESH_LEAD_MS = 24 * 60 * 60 * 1000

export function sanitizeLocalNeteaseCookie(raw: string): string {
  const cleaned = String(raw || '')
    .replace(/^cookie:\s*/i, '')
    .replace(/[\r\n]/g, '')
    .trim()
  if (!cleaned) return ''
  const kept: string[] = []
  const seen = new Set<string>()
  for (const segment of cleaned.split(';')) {
    const idx = segment.indexOf('=')
    if (idx <= 0) continue
    const k = segment.slice(0, idx).trim()
    const v = segment.slice(idx + 1).trim()
    if (!k || !v || !NETEASE_COOKIE_ALLOWLIST.has(k) || seen.has(k)) continue
    seen.add(k)
    kept.push(`${k}=${v}`)
  }
  return kept.length > 0 ? kept.join('; ') : cleaned
}

export function getUserNeteaseCookie(): string {
  return readServerStorage(USER_NETEASE_COOKIE_KEY)
}

export function setUserNeteaseCookie(cookie: string): void {
  const cleaned = sanitizeLocalNeteaseCookie(cookie)
  if (cleaned) writeServerStorage(USER_NETEASE_COOKIE_KEY, cleaned)
  else removeServerStorage(USER_NETEASE_COOKIE_KEY)
}

export function clearUserNeteaseCookie(): void {
  removeServerStorage(USER_NETEASE_COOKIE_KEY)
}

export function getUserQqCookie(): string {
  return readServerStorage(USER_QQMUSIC_COOKIE_KEY)
}

export function setUserQqCookie(cookie: string): void {
  const cleaned = cookie.trim()
  if (cleaned) writeServerStorage(USER_QQMUSIC_COOKIE_KEY, cleaned)
  else removeServerStorage(USER_QQMUSIC_COOKIE_KEY)
}

export function getUserQqSession(): string {
  return readServerStorage(USER_QQMUSIC_SESSION_KEY)
}

export function getUserQqExpiresAt(): number | null {
  const raw = readServerStorage(USER_QQMUSIC_EXPIRES_AT_KEY)
  if (!raw) return null
  const num = Number(raw)
  return Number.isFinite(num) && num > 0 ? num : null
}

export function setUserQqSession(sessionBundle: string, expiresAt?: number | null): void {
  const cleaned = String(sessionBundle || '').trim()
  if (cleaned) {
    writeServerStorage(USER_QQMUSIC_SESSION_KEY, cleaned)
    if (typeof expiresAt === 'number' && Number.isFinite(expiresAt) && expiresAt > 0) {
      // Backend returns Unix seconds; store milliseconds consistently for Date.now() comparisons.
      const ms = expiresAt < 1e12 ? Math.round(expiresAt * 1000) : Math.round(expiresAt)
      writeServerStorage(USER_QQMUSIC_EXPIRES_AT_KEY, String(ms))
    } else {
      removeServerStorage(USER_QQMUSIC_EXPIRES_AT_KEY)
    }
  } else {
    removeServerStorage(USER_QQMUSIC_SESSION_KEY)
    removeServerStorage(USER_QQMUSIC_EXPIRES_AT_KEY)
  }
}

export function hasUserQqRenewal(): boolean {
  return Boolean(getUserQqSession())
}

export function shouldRefreshUserQqSession(nowMs = Date.now(), leadMs = QQ_REFRESH_LEAD_MS): boolean {
  if (!getUserQqSession()) return false
  const expiresAtMs = getUserQqExpiresAt()
  if (expiresAtMs === null) return false
  return expiresAtMs - nowMs <= leadMs
}

export function clearUserQqCookie(): void {
  removeServerStorage(USER_QQMUSIC_COOKIE_KEY)
  removeServerStorage(USER_QQMUSIC_SESSION_KEY)
  removeServerStorage(USER_QQMUSIC_EXPIRES_AT_KEY)
}

export function getUserBilibiliCookie(): string {
  return readServerStorage(USER_BILIBILI_COOKIE_KEY)
}

export function setUserBilibiliCookie(cookie: string): void {
  const cleaned = cookie.trim()
  if (cleaned) writeServerStorage(USER_BILIBILI_COOKIE_KEY, cleaned)
  else removeServerStorage(USER_BILIBILI_COOKIE_KEY)
}

export function clearUserBilibiliCookie(): void {
  removeServerStorage(USER_BILIBILI_COOKIE_KEY)
}

export function neteaseUserHeaders(): Record<string, string> {
  const cookie = getUserNeteaseCookie()
  return cookie ? { 'X-Netease-Cookie': cookie } : {}
}

export function qqUserHeaders(): Record<string, string> {
  const headers: Record<string, string> = {}
  const cookie = getUserQqCookie()
  const session = getUserQqSession()
  if (cookie) headers['X-QQMusic-Cookie'] = cookie
  if (session) headers['X-QQMusic-Session'] = session
  return headers
}

export function bilibiliUserHeaders(): Record<string, string> {
  const cookie = getUserBilibiliCookie()
  return cookie ? { 'X-Bilibili-Cookie': cookie } : {}
}

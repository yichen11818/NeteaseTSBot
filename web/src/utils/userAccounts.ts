import { readServerStorage, removeServerStorage, writeServerStorage } from '../servers'

export type PersonalAccountPlatform = 'netease' | 'qqmusic' | 'bilibili'

export const USER_NETEASE_COOKIE_KEY = 'tsbot_user_netease_cookie'
export const USER_QQMUSIC_COOKIE_KEY = 'tsbot_user_qqmusic_cookie'
export const USER_BILIBILI_COOKIE_KEY = 'tsbot_user_bilibili_cookie'

export function getUserNeteaseCookie(): string {
  return readServerStorage(USER_NETEASE_COOKIE_KEY)
}

export function setUserNeteaseCookie(cookie: string): void {
  const cleaned = cookie.trim()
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

export function clearUserQqCookie(): void {
  removeServerStorage(USER_QQMUSIC_COOKIE_KEY)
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

export function qqUserHeaders(): Record<string, string> {
  const cookie = getUserQqCookie()
  return cookie ? { 'X-QQMusic-Cookie': cookie } : {}
}

export function bilibiliUserHeaders(): Record<string, string> {
  const cookie = getUserBilibiliCookie()
  return cookie ? { 'X-Bilibili-Cookie': cookie } : {}
}

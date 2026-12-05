export type ThemeId = 'light' | 'dark' | 'forest' | 'midnight'

/** Kept for callers that only distinguish light from dark chrome. */
export type ThemeMode = ThemeId

export interface ThemeOption {
  id: ThemeId
  name: string
  summary: string
  /** Swatches shown by the store: page, panel, accent. */
  swatches: [string, string, string]
  darkChrome: boolean
}

export const THEMES: ThemeOption[] = [
  {
    id: 'light',
    name: '浅色',
    summary: '默认的白色界面，蓝色强调色。',
    swatches: ['#f9fafb', '#ffffff', '#2563eb'],
    darkChrome: false,
  },
  {
    id: 'dark',
    name: '深色',
    summary: '夜间使用的深灰界面，蓝色强调色。',
    swatches: ['#111827', '#1f2937', '#60a5fa'],
    darkChrome: true,
  },
  {
    id: 'forest',
    name: '苔原',
    summary: '浅色底加青绿色强调，长时间看着更柔和。',
    swatches: ['#f4f8f5', '#ffffff', '#0f9d76'],
    darkChrome: false,
  },
  {
    id: 'midnight',
    name: '午夜',
    summary: '深蓝紫底加品红强调，适合暗房和投影。',
    swatches: ['#0f1024', '#1b1c36', '#c084fc'],
    darkChrome: true,
  },
]

const THEME_STORAGE_KEY = 'tsbot-theme-mode'
const THEME_CHANGE_EVENT = 'tsbot:theme-changed'

const THEME_IDS = new Set<ThemeId>(THEMES.map((theme) => theme.id))

export function isThemeId(value: unknown): value is ThemeId {
  return typeof value === 'string' && THEME_IDS.has(value as ThemeId)
}

export function themeOption(id: ThemeId): ThemeOption {
  return THEMES.find((theme) => theme.id === id) ?? THEMES[0]
}

function readStoredTheme(): ThemeId | null {
  try {
    const value = localStorage.getItem(THEME_STORAGE_KEY)
    if (isThemeId(value)) return value
  } catch {
  }
  return null
}

function detectPreferredTheme(): ThemeId {
  if (typeof window !== 'undefined' && window.matchMedia?.('(prefers-color-scheme: dark)').matches) {
    return 'dark'
  }
  return 'light'
}

export function getInitialTheme(): ThemeId {
  return readStoredTheme() || detectPreferredTheme()
}

export function getCurrentTheme(): ThemeId {
  if (typeof document === 'undefined') return 'light'
  for (const theme of THEMES) {
    if (document.body.classList.contains(`theme-${theme.id}`)) return theme.id
  }
  return 'light'
}

export function applyTheme(mode: ThemeId): void {
  const option = themeOption(mode)
  for (const theme of THEMES) {
    document.documentElement.classList.toggle(`theme-${theme.id}`, theme.id === mode)
    document.body.classList.toggle(`theme-${theme.id}`, theme.id === mode)
  }
  // Legacy hooks (theme-dark selectors) keep working for the dark palettes.
  document.documentElement.classList.toggle('theme-dark', option.darkChrome)
  document.body.classList.toggle('theme-dark', option.darkChrome)
  document.documentElement.style.colorScheme = option.darkChrome ? 'dark' : 'light'
  try {
    localStorage.setItem(THEME_STORAGE_KEY, mode)
  } catch {
  }
  window.dispatchEvent(new CustomEvent(THEME_CHANGE_EVENT, { detail: mode }))
}

export function onThemeChange(handler: (mode: ThemeId) => void): () => void {
  const listener = (event: Event) => handler((event as CustomEvent<ThemeId>).detail)
  window.addEventListener(THEME_CHANGE_EVENT, listener)
  return () => window.removeEventListener(THEME_CHANGE_EVENT, listener)
}

export function initializeTheme(): ThemeId {
  const mode = getInitialTheme()
  applyTheme(mode)
  return mode
}

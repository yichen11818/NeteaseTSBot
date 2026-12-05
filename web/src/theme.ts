export type ThemeId =
  | 'light'
  | 'dark'
  | 'forest'
  | 'midnight'
  | 'lotus'
  | 'ember'
  | 'indigo'
  | 'harbor'

/** Kept for callers that only distinguish light from dark chrome. */
export type ThemeMode = ThemeId

export interface ThemeVars {
  page: string
  panel: string
  subtle: string
  border: string
  text: string
  muted: string
  accent: string
  accentStrong: string
  accentSoft: string
  accentLine: string
}

export interface ThemeOption {
  id: ThemeId
  name: string
  summary: string
  /** Swatches shown by the gallery: page, panel, accent. */
  swatches: [string, string, string]
  darkChrome: boolean
  vars: ThemeVars
}

const LIGHT_VARS: ThemeVars = {
  page: '#f9fafb',
  panel: '#ffffff',
  subtle: '#f3f4f6',
  border: '#e5e7eb',
  text: '#111827',
  muted: '#6b7280',
  accent: '#2563eb',
  accentStrong: '#1d4ed8',
  accentSoft: '#eff6ff',
  accentLine: '#bfdbfe',
}

const DARK_VARS: ThemeVars = {
  page: '#0a0a0c',
  panel: '#18181b',
  subtle: '#27272a',
  border: '#3f3f46',
  text: '#f4f4f5',
  muted: '#a1a1aa',
  accent: '#60a5fa',
  accentStrong: '#93c5fd',
  accentSoft: '#1e293b',
  accentLine: '#1e40af',
}

export const THEMES: ThemeOption[] = [
  {
    id: 'light',
    name: '浅色',
    summary: '默认的白色界面，蓝色强调色。',
    swatches: ['#f9fafb', '#ffffff', '#2563eb'],
    darkChrome: false,
    vars: LIGHT_VARS,
  },
  {
    id: 'dark',
    name: '深色',
    summary: '夜间使用的深灰界面，蓝色强调色。',
    swatches: ['#0a0a0c', '#18181b', '#60a5fa'],
    darkChrome: true,
    vars: DARK_VARS,
  },
  {
    id: 'forest',
    name: '苔原',
    summary: '浅色底加青绿色强调，长时间看着更柔和。',
    swatches: ['#f4f8f5', '#ffffff', '#0f9d76'],
    darkChrome: false,
    vars: {
      page: '#f4f8f5',
      panel: '#ffffff',
      subtle: '#eaf3ee',
      border: '#d6e6dd',
      text: '#12211a',
      muted: '#5a6b63',
      accent: '#0f9d76',
      accentStrong: '#0b7d5d',
      accentSoft: '#e8f7f1',
      accentLine: '#a7e8d2',
    },
  },
  {
    id: 'midnight',
    name: '午夜',
    summary: '深蓝紫底加品红强调，适合暗房和投影。',
    swatches: ['#0f1024', '#1b1c36', '#a855f7'],
    darkChrome: true,
    vars: {
      page: '#0f1024',
      panel: '#1b1c36',
      subtle: '#23244a',
      border: '#2e3060',
      text: '#e9e9f7',
      muted: '#a3a4c6',
      accent: '#a855f7',
      accentStrong: '#c084fc',
      accentSoft: '#2c1b4d',
      accentLine: '#5b3a94',
    },
  },
  {
    id: 'lotus',
    name: '莲',
    summary: '奶油白底配湖水青，清爽偏冷。',
    swatches: ['#fcfff6', '#ffffff', '#2fbac7'],
    darkChrome: false,
    vars: {
      page: '#fcfff6',
      panel: '#ffffff',
      subtle: '#eef6ea',
      border: '#dbe7d4',
      text: '#16241c',
      muted: '#5f7064',
      accent: '#2fbac7',
      accentStrong: '#1d8f9c',
      accentSoft: '#e4f8fa',
      accentLine: '#a6e6ec',
    },
  },
  {
    id: 'ember',
    name: '余烬',
    summary: '暖白底加珊瑚红强调，像落日下的收音机。',
    swatches: ['#fffdf7', '#ffffff', '#ff4f63'],
    darkChrome: false,
    vars: {
      page: '#fffdf7',
      panel: '#ffffff',
      subtle: '#fdf1e6',
      border: '#f0ddc9',
      text: '#2b1c14',
      muted: '#7a6455',
      accent: '#ff4f63',
      accentStrong: '#d92c46',
      accentSoft: '#ffedf0',
      accentLine: '#ffc2cc',
    },
  },
  {
    id: 'indigo',
    name: '靛蓝',
    summary: '深靛底加薰衣草紫强调，安静但不沉闷。',
    swatches: ['#141631', '#1e2142', '#b875e8'],
    darkChrome: true,
    vars: {
      page: '#141631',
      panel: '#1e2142',
      subtle: '#282c55',
      border: '#363a6b',
      text: '#eceafd',
      muted: '#a6a8cc',
      accent: '#b875e8',
      accentStrong: '#d0a1f5',
      accentSoft: '#2f2557',
      accentLine: '#5a4790',
    },
  },
  {
    id: 'harbor',
    name: '港湾',
    summary: '深海军蓝底配清透青，像夜里的海面。',
    swatches: ['#0c1a2b', '#132639', '#2fbac7'],
    darkChrome: true,
    vars: {
      page: '#0c1a2b',
      panel: '#132639',
      subtle: '#1b3448',
      border: '#26475f',
      text: '#e6f1f7',
      muted: '#9db3c4',
      accent: '#2fbac7',
      accentStrong: '#5adbe6',
      accentSoft: '#123646',
      accentLine: '#2a6b7a',
    },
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
  const stamped = document.body.dataset.theme
  if (isThemeId(stamped)) return stamped
  return 'light'
}

export function applyTheme(mode: ThemeId): void {
  const option = themeOption(mode)
  const vars = option.vars

  for (const theme of THEMES) {
    document.documentElement.classList.toggle(`theme-${theme.id}`, theme.id === mode)
    document.body.classList.toggle(`theme-${theme.id}`, theme.id === mode)
  }
  // Legacy hooks (theme-dark selectors) keep working for the dark palettes.
  document.documentElement.classList.toggle('theme-dark', option.darkChrome)
  document.body.classList.toggle('theme-dark', option.darkChrome)

  document.body.dataset.theme = mode
  document.body.dataset.tone = option.darkChrome ? 'dark' : 'light'

  for (const [key, value] of Object.entries(vars)) {
    document.body.style.setProperty(`--t-${key}`, value)
  }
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

export type ThemeId =
  | 'light'
  | 'dark'
  | 'forest'
  | 'midnight'
  | 'lotus'
  | 'ember'
  | 'indigo'
  | 'harbor'
  | 'sakura'
  | 'opal'
  | 'emerald'
  | 'peach'
  | 'tide'
  | 'orchid'
  | 'sunset'
  | 'bloom'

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
  {
    id: 'sakura',
    name: '樱',
    summary: '淡紫白底配樱花粉，来自 Iridescent cloud 的柔光。',
    swatches: ['#fbf7fa', '#ffffff', '#e9748a'],
    darkChrome: false,
    vars: {
      page: '#fbf7fa',
      panel: '#ffffff',
      subtle: '#f5edf2',
      border: '#e8d8e1',
      text: '#2c1f27',
      muted: '#77606d',
      accent: '#e9748a',
      accentStrong: '#c4506a',
      accentSoft: '#fdeef2',
      accentLine: '#f6c4d1',
    },
  },
  {
    id: 'opal',
    name: '蛋白石',
    summary: '近白底配冰蓝与淡紫，像乳光石的反光。',
    swatches: ['#f8fbff', '#ffffff', '#5fb8cf'],
    darkChrome: false,
    vars: {
      page: '#f8fbff',
      panel: '#ffffff',
      subtle: '#eef4fb',
      border: '#dbe6f3',
      text: '#1a2432',
      muted: '#64748b',
      accent: '#5fb8cf',
      accentStrong: '#3d93aa',
      accentSoft: '#eaf6fb',
      accentLine: '#b8e2ee',
    },
  },
  {
    id: 'emerald',
    name: '翡翠',
    summary: '白底配翠绿强调，来自 Emerald 预设。',
    swatches: ['#f4fbf6', '#ffffff', '#22c79a'],
    darkChrome: false,
    vars: {
      page: '#f4fbf6',
      panel: '#ffffff',
      subtle: '#e9f7ef',
      border: '#d3ecdd',
      text: '#12261c',
      muted: '#5b7266',
      accent: '#22c79a',
      accentStrong: '#129670',
      accentSoft: '#e6faf3',
      accentLine: '#a7ecd7',
    },
  },
  {
    id: 'peach',
    name: '蜜桃',
    summary: '暖白底配珊瑚粉，来自 Peach glow。',
    swatches: ['#fff6f0', '#ffffff', '#f08a8c'],
    darkChrome: false,
    vars: {
      page: '#fff6f0',
      panel: '#ffffff',
      subtle: '#fdeee6',
      border: '#f3dbcf',
      text: '#2f1d18',
      muted: '#7d635a',
      accent: '#f08a8c',
      accentStrong: '#cf6366',
      accentSoft: '#ffeef0',
      accentLine: '#f8c7c9',
    },
  },
  {
    id: 'tide',
    name: '潮汐',
    summary: '深靛底配电蓝，来自 Electric tide。',
    swatches: ['#1b1f3a', '#242a4a', '#6fd8f2'],
    darkChrome: true,
    vars: {
      page: '#1b1f3a',
      panel: '#242a4a',
      subtle: '#2e3559',
      border: '#3d4570',
      text: '#e8f2ff',
      muted: '#a3b0d0',
      accent: '#6fd8f2',
      accentStrong: '#9ce8fb',
      accentSoft: '#1d3350',
      accentLine: '#3c6b8c',
    },
  },
  {
    id: 'orchid',
    name: '兰花',
    summary: '深紫底配薰衣草，来自 Orchid。',
    swatches: ['#241b38', '#2e2448', '#b387e8'],
    darkChrome: true,
    vars: {
      page: '#241b38',
      panel: '#2e2448',
      subtle: '#3a2e58',
      border: '#4a3c6e',
      text: '#f0e9fb',
      muted: '#b3a4cc',
      accent: '#b387e8',
      accentStrong: '#cba6f2',
      accentSoft: '#372a55',
      accentLine: '#5f4a8c',
    },
  },
  {
    id: 'sunset',
    name: '落日',
    summary: '深梅底配琥珀橙，来自 Sunset。',
    swatches: ['#2a1a2e', '#38223c', '#ffae3f'],
    darkChrome: true,
    vars: {
      page: '#2a1a2e',
      panel: '#38223c',
      subtle: '#452b4a',
      border: '#5a3a60',
      text: '#fbeee4',
      muted: '#c3a9b8',
      accent: '#ffae3f',
      accentStrong: '#ffc873',
      accentSoft: '#43283a',
      accentLine: '#8a5a3f',
    },
  },
  {
    id: 'bloom',
    name: '午夜绽放',
    summary: '近黑底配樱紫，来自 Midnight bloom。',
    swatches: ['#12142e', '#1b1e3e', '#f6c6e2'],
    darkChrome: true,
    vars: {
      page: '#12142e',
      panel: '#1b1e3e',
      subtle: '#252a52',
      border: '#333a6b',
      text: '#f0eefb',
      muted: '#a6a6c9',
      accent: '#b387e8',
      accentStrong: '#f6c6e2',
      accentSoft: '#2a2350',
      accentLine: '#5a4a8f',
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

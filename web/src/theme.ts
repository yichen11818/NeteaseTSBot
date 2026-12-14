import { getHostPreferredTheme, hostStorageKey, onHostThemeChange } from './hostRuntime'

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
  accentInk: string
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
  page: '#f6f7fb',
  panel: '#ffffff',
  subtle: '#eef1f6',
  border: '#e1e6ef',
  text: '#111827',
  muted: '#526071',
  accent: '#2563eb',
  accentStrong: '#1d4ed8',
  accentSoft: '#ecf3ff',
  accentLine: '#c2d8fe',
  accentInk: '#ffffff',
}

const DARK_VARS: ThemeVars = {
  page: '#0d1015',
  panel: '#151922',
  subtle: '#1f2532',
  border: '#2e3646',
  text: '#f1f5f9',
  muted: '#9aa5b6',
  accent: '#60a5fa',
  accentStrong: '#93c5fd',
  accentSoft: '#18253b',
  accentLine: '#2b4773',
  accentInk: '#071324',
}

export const THEMES: ThemeOption[] = [
  {
    id: 'light',
    name: '浅色',
    summary: '清爽的云白界面，经典蓝色强调。',
    swatches: ['#f6f7fb', '#ffffff', '#2563eb'],
    darkChrome: false,
    vars: LIGHT_VARS,
  },
  {
    id: 'dark',
    name: '深色',
    summary: '夜间使用的碳黑灰底，配柔和天蓝强调。',
    swatches: ['#0d1015', '#151922', '#60a5fa'],
    darkChrome: true,
    vars: DARK_VARS,
  },
  {
    id: 'forest',
    name: '苔原',
    summary: '浅雾绿底配松针深绿，长时间浏览更柔和。',
    swatches: ['#f3f6f3', '#ffffff', '#26734d'],
    darkChrome: false,
    vars: {
      page: '#f3f6f3',
      panel: '#ffffff',
      subtle: '#e7eee8',
      border: '#d2dfd4',
      text: '#142218',
      muted: '#4b5f51',
      accent: '#26734d',
      accentStrong: '#1c593b',
      accentSoft: '#e5f3ec',
      accentLine: '#b0dbc5',
      accentInk: '#ffffff',
    },
  },
  {
    id: 'midnight',
    name: '午夜',
    summary: '深邃夜蓝紫底配电光堇紫，适合暗室与投影。',
    swatches: ['#0c0e1d', '#14172e', '#c084fc'],
    darkChrome: true,
    vars: {
      page: '#0c0e1d',
      panel: '#14172e',
      subtle: '#1e2242',
      border: '#2f3561',
      text: '#edf0ff',
      muted: '#9da4c8',
      accent: '#c084fc',
      accentStrong: '#d8b4fe',
      accentSoft: '#251c44',
      accentLine: '#4c3887',
      accentInk: '#1a092e',
    },
  },
  {
    id: 'lotus',
    name: '莲',
    summary: '素瓷浅白底配湖水青绿，清冷通透。',
    swatches: ['#f4f9f8', '#ffffff', '#0e7a84'],
    darkChrome: false,
    vars: {
      page: '#f4f9f8',
      panel: '#ffffff',
      subtle: '#e6f1f0',
      border: '#cfe2e0',
      text: '#112224',
      muted: '#486063',
      accent: '#0e7a84',
      accentStrong: '#0a5e66',
      accentSoft: '#e4f5f6',
      accentLine: '#a5dce0',
      accentInk: '#ffffff',
    },
  },
  {
    id: 'ember',
    name: '余烬',
    summary: '暖米白底配绯红珊瑚，像落日余晖下的收音机。',
    swatches: ['#fcf8f3', '#ffffff', '#d13047'],
    darkChrome: false,
    vars: {
      page: '#fcf8f3',
      panel: '#ffffff',
      subtle: '#f5ebe0',
      border: '#e8d6c3',
      text: '#271a13',
      muted: '#6b5447',
      accent: '#d13047',
      accentStrong: '#b02035',
      accentSoft: '#fef2f4',
      accentLine: '#f6bfc8',
      accentInk: '#ffffff',
    },
  },
  {
    id: 'indigo',
    name: '靛蓝',
    summary: '蓝染深靛底配长春花蓝，沉静而不沉闷。',
    swatches: ['#0f1426', '#171e36', '#818cf8'],
    darkChrome: true,
    vars: {
      page: '#0f1426',
      panel: '#171e36',
      subtle: '#212a4a',
      border: '#313e69',
      text: '#eaf0ff',
      muted: '#9aa6cc',
      accent: '#818cf8',
      accentStrong: '#a5b4fc',
      accentSoft: '#1f274c',
      accentLine: '#3c4c91',
      accentInk: '#0a0f26',
    },
  },
  {
    id: 'harbor',
    name: '港湾',
    summary: '深海岩灰底配清透碧青，像夜色中的海港。',
    swatches: ['#0a1620', '#112230', '#2dd4bf'],
    darkChrome: true,
    vars: {
      page: '#0a1620',
      panel: '#112230',
      subtle: '#193042',
      border: '#27465c',
      text: '#e6f4f8',
      muted: '#93b2c2',
      accent: '#2dd4bf',
      accentStrong: '#5eead4',
      accentSoft: '#112f38',
      accentLine: '#215d6b',
      accentInk: '#04211d',
    },
  },
  {
    id: 'sakura',
    name: '樱',
    summary: '柔粉丝绒底配山茶玫瑰，轻盈明快。',
    swatches: ['#fbf6f9', '#ffffff', '#c43b62'],
    darkChrome: false,
    vars: {
      page: '#fbf6f9',
      panel: '#ffffff',
      subtle: '#f3e8ef',
      border: '#e5d2de',
      text: '#2a1c24',
      muted: '#6c5362',
      accent: '#c43b62',
      accentStrong: '#a22a4c',
      accentSoft: '#fef0f4',
      accentLine: '#f2bdcd',
      accentInk: '#ffffff',
    },
  },
  {
    id: 'opal',
    name: '蛋白石',
    summary: '冰瓷蓝白底配晴海钴蓝，像乳光石的微光。',
    swatches: ['#f3f8fc', '#ffffff', '#1c6ea4'],
    darkChrome: false,
    vars: {
      page: '#f3f8fc',
      panel: '#ffffff',
      subtle: '#e6eff8',
      border: '#d0dfee',
      text: '#132131',
      muted: '#4d6075',
      accent: '#1c6ea4',
      accentStrong: '#145480',
      accentSoft: '#e4f1fa',
      accentLine: '#aed4ee',
      accentInk: '#ffffff',
    },
  },
  {
    id: 'emerald',
    name: '翡翠',
    summary: '清透浅碧底配翡翠青绿，明净有活力。',
    swatches: ['#effaf6', '#ffffff', '#087e64'],
    darkChrome: false,
    vars: {
      page: '#effaf6',
      panel: '#ffffff',
      subtle: '#e2f4ed',
      border: '#cae6dc',
      text: '#0f241d',
      muted: '#446358',
      accent: '#087e64',
      accentStrong: '#05614c',
      accentSoft: '#e7f8f3',
      accentLine: '#a2dfd0',
      accentInk: '#ffffff',
    },
  },
  {
    id: 'peach',
    name: '蜜桃',
    summary: '暖杏奶白底配陶橘强调，柔和治愈。',
    swatches: ['#fcf5f0', '#ffffff', '#b94623'],
    darkChrome: false,
    vars: {
      page: '#fcf5f0',
      panel: '#ffffff',
      subtle: '#f5e8de',
      border: '#e9d3c3',
      text: '#2b1a12',
      muted: '#6e5446',
      accent: '#b94623',
      accentStrong: '#963518',
      accentSoft: '#fdf2ed',
      accentLine: '#f3c6b6',
      accentInk: '#ffffff',
    },
  },
  {
    id: 'tide',
    name: '潮汐',
    summary: '深海钴蓝底配清冽冰青，通透利落。',
    swatches: ['#0c1728', '#13233b', '#38bdf8'],
    darkChrome: true,
    vars: {
      page: '#0c1728',
      panel: '#13233b',
      subtle: '#1b3150',
      border: '#2a476e',
      text: '#e8f3ff',
      muted: '#95aecb',
      accent: '#38bdf8',
      accentStrong: '#7dd3fc',
      accentSoft: '#132c45',
      accentLine: '#265985',
      accentInk: '#051b2a',
    },
  },
  {
    id: 'orchid',
    name: '兰花',
    summary: '暮紫丝绒底配淡兰花紫，优雅舒缓。',
    swatches: ['#191225', '#231a34', '#d89cf6'],
    darkChrome: true,
    vars: {
      page: '#191225',
      panel: '#231a34',
      subtle: '#2f2445',
      border: '#433460',
      text: '#f3ecfc',
      muted: '#b5a3cf',
      accent: '#d89cf6',
      accentStrong: '#e7bdfa',
      accentSoft: '#312147',
      accentLine: '#5d3d85',
      accentInk: '#1f0b2c',
    },
  },
  {
    id: 'sunset',
    name: '落日',
    summary: '暖梅暗底配琥珀金橙，温润护眼。',
    swatches: ['#1c121c', '#271a27', '#f6ad49'],
    darkChrome: true,
    vars: {
      page: '#1c121c',
      panel: '#271a27',
      subtle: '#352335',
      border: '#4b334b',
      text: '#fbf0e6',
      muted: '#c3a7b6',
      accent: '#f6ad49',
      accentStrong: '#fbc678',
      accentSoft: '#382328',
      accentLine: '#754c32',
      accentInk: '#231103',
    },
  },
  {
    id: 'bloom',
    name: '午夜绽放',
    summary: '暗夜炭底配绯樱粉光，浪漫克制。',
    swatches: ['#17111a', '#221927', '#f48fb1'],
    darkChrome: true,
    vars: {
      page: '#17111a',
      panel: '#221927',
      subtle: '#302336',
      border: '#46344e',
      text: '#f9edf4',
      muted: '#c1a5b6',
      accent: '#f48fb1',
      accentStrong: '#f9b4cb',
      accentSoft: '#341e30',
      accentLine: '#6c3c60',
      accentInk: '#250a15',
    },
  },
]

const THEME_STORAGE_KEY = hostStorageKey('tsbot-theme-mode')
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
  const hostTheme = getHostPreferredTheme()
  if (hostTheme) return hostTheme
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

export function applyTheme(mode: ThemeId, persist = true): void {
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
  document.body.style.setProperty('--t-accent-strong', vars.accentStrong)
  document.body.style.setProperty('--t-accent-soft', vars.accentSoft)
  document.body.style.setProperty('--t-accent-line', vars.accentLine)
  document.body.style.setProperty('--t-accent-ink', vars.accentInk)
  document.documentElement.style.colorScheme = option.darkChrome ? 'dark' : 'light'

  if (persist) {
    try {
      localStorage.setItem(THEME_STORAGE_KEY, mode)
    } catch {
    }
  }
  window.dispatchEvent(new CustomEvent(THEME_CHANGE_EVENT, { detail: mode }))
}

export function onThemeChange(handler: (mode: ThemeId) => void): () => void {
  const listener = (event: Event) => handler((event as CustomEvent<ThemeId>).detail)
  window.addEventListener(THEME_CHANGE_EVENT, listener)
  return () => window.removeEventListener(THEME_CHANGE_EVENT, listener)
}

export function initializeTheme(): ThemeId {
  const hasStored = Boolean(readStoredTheme())
  const mode = getInitialTheme()
  applyTheme(mode, hasStored)
  onHostThemeChange((hostTheme) => {
    if (!readStoredTheme()) {
      applyTheme(hostTheme, false)
    }
  })
  return mode
}

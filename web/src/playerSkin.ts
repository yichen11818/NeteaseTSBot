import {
  AURORA_DEFAULTS,
  AURORA_SPEED,
  FLOW_DEFAULTS,
  FLOW_SPEED,
  SKY_DEFAULTS,
  SKY_SPEED,
  type AmbientFieldParams,
} from './utils/ambientCanvas'
import { AMBIENT_PRESETS } from './utils/ambientPresets'
import { hostStorageKey } from './hostRuntime'

export type PlayerSkinId = 'classic' | 'flow' | 'sky' | 'aurora' | 'mesh'
export type PlayerLayoutId = 'split' | 'stage' | 'amll' | 'vinyl' | 'deck'

export interface PlayerSkinStop {
  name: string
  hex: string
}

export type SkinMode = 'flow' | 'sky' | 'aurora' | 'mesh'

export interface PlayerSkin {
  id: PlayerSkinId
  name: string
  presetName: string
  summary: string
  /** Four colour stops used by the skin renderer and accent bars. */
  stops: PlayerSkinStop[]
  /** Renderer used for this skin. */
  mode: SkinMode
  /** Mode parameters (Scale, Distortion/Warp/Fold, Swirl/Wind/Drift, Dir). */
  params?: AmbientFieldParams
  /** Animation speed (0..100). */
  speed: number
  /** Soften radius in px (adds to 20px base blur on Mesh). */
  soften: number
  /** Film grain intensity (0..100 -> 0..0.45 overlay opacity). */
  grain: number
  /** Outer backdrop fallback colour. */
  plate: string
  lightText: boolean
  /** Canonical ink colour for titles and metadata on this skin. */
  ink: string
}

export interface PlayerLayoutOption {
  id: PlayerLayoutId
  name: string
  shortName: string
  summary: string
  badge?: string
}

export interface SkinCustomOverride {
  presetId?: string
  presetName?: string
  stops?: PlayerSkinStop[]
  params?: AmbientFieldParams
  speed?: number
  soften?: number
  grain?: number
  lightText?: boolean
  ink?: string
  plate?: string
}

const FLOW_DEFAULT_PRESET = AMBIENT_PRESETS.flow[0]
const SKY_DEFAULT_PRESET = AMBIENT_PRESETS.sky[0]
const AURORA_DEFAULT_PRESET = AMBIENT_PRESETS.aurora[0]
const MESH_DEFAULT_PRESET = AMBIENT_PRESETS.mesh[0]

export const PLAYER_SKINS: PlayerSkin[] = [
  {
    id: 'classic',
    name: '经典',
    presetName: '',
    summary: '保留原来的播放页：模糊封面与光斑。',
    stops: [],
    mode: 'flow',
    speed: 0,
    soften: 0,
    grain: 0,
    plate: '#000000',
    lightText: true,
    ink: '#FFFFFF',
  },
  {
    id: 'flow',
    name: '流光 Flow',
    presetName: FLOW_DEFAULT_PRESET.label,
    summary: '晨汐 · Morning Tide，OKLab 域扭曲流光渐变。',
    stops: FLOW_DEFAULT_PRESET.stops,
    mode: 'flow',
    params: { ...(FLOW_DEFAULT_PRESET.params ?? FLOW_DEFAULTS) },
    speed: FLOW_DEFAULT_PRESET.speed ?? FLOW_SPEED,
    soften: FLOW_DEFAULT_PRESET.soften,
    grain: FLOW_DEFAULT_PRESET.grain,
    plate: FLOW_DEFAULT_PRESET.plate,
    lightText: FLOW_DEFAULT_PRESET.lightText,
    ink: FLOW_DEFAULT_PRESET.ink,
  },
  {
    id: 'sky',
    name: '晴空 Sky',
    presetName: SKY_DEFAULT_PRESET.label,
    summary: '晴澜 · Clear Horizon，多层视差云海与天光渐变。',
    stops: SKY_DEFAULT_PRESET.stops,
    mode: 'sky',
    params: { ...(SKY_DEFAULT_PRESET.params ?? SKY_DEFAULTS) },
    speed: SKY_DEFAULT_PRESET.speed ?? SKY_SPEED,
    soften: SKY_DEFAULT_PRESET.soften,
    grain: SKY_DEFAULT_PRESET.grain,
    plate: SKY_DEFAULT_PRESET.plate,
    lightText: SKY_DEFAULT_PRESET.lightText,
    ink: SKY_DEFAULT_PRESET.ink,
  },
  {
    id: 'aurora',
    name: '极光 Aurora',
    presetName: AURORA_DEFAULT_PRESET.label,
    summary: '北境 · Polar Emerald，极夜闪烁星幕与三层磁极光。',
    stops: AURORA_DEFAULT_PRESET.stops,
    mode: 'aurora',
    params: { ...(AURORA_DEFAULT_PRESET.params ?? AURORA_DEFAULTS) },
    speed: AURORA_DEFAULT_PRESET.speed ?? AURORA_SPEED,
    soften: AURORA_DEFAULT_PRESET.soften,
    grain: AURORA_DEFAULT_PRESET.grain,
    plate: AURORA_DEFAULT_PRESET.plate,
    lightText: AURORA_DEFAULT_PRESET.lightText,
    ink: AURORA_DEFAULT_PRESET.ink,
  },
  {
    id: 'mesh',
    name: '柔雾 Mesh',
    presetName: MESH_DEFAULT_PRESET.label,
    summary: '丁香 · Lilac Haze，多层柔焦椭圆光晕渐变。',
    stops: MESH_DEFAULT_PRESET.stops,
    mode: 'mesh',
    speed: MESH_DEFAULT_PRESET.speed,
    soften: MESH_DEFAULT_PRESET.soften,
    grain: MESH_DEFAULT_PRESET.grain,
    plate: MESH_DEFAULT_PRESET.plate,
    lightText: MESH_DEFAULT_PRESET.lightText,
    ink: MESH_DEFAULT_PRESET.ink,
  },
]

export const PLAYER_LAYOUTS: PlayerLayoutOption[] = [
  { id: 'split', name: '经典两栏', shortName: '两栏', summary: '左专辑封面与毛玻璃控制卡，右大屏渐隐同步歌词。' },
  { id: 'stage', name: '居中画板', shortName: '画板', summary: '圆角渐变画板舞台，居中衬线曲名、封面缩略与控制栏。' },
  { id: 'amll', name: '逐字流体', shortName: '逐字', summary: 'Liquid Glass 视差封面、实时波形条与平滑扫字动效歌词。', badge: 'AMLL' },
  { id: 'vinyl', name: '黑胶唱机', shortName: '黑胶', summary: '12 寸细纹旋转黑胶、金属唱臂自动落针与伴随歌词。', badge: 'LP' },
  { id: 'deck', name: 'Hi-Fi 磁带', shortName: '磁带', summary: '透明磁带随进度精确卷带与双声道 LED VU 电平表。', badge: 'Hi-Fi' },
]

const SKIN_STORAGE_KEY = hostStorageKey('tsbot-player-skin')
const SKIN_CHANGE_EVENT = 'tsbot:player-skin-changed'
const LAYOUT_STORAGE_KEY = hostStorageKey('tsbot-player-layout')
const LAYOUT_CHANGE_EVENT = 'tsbot:player-layout-changed'
const OVERRIDE_STORAGE_KEY = hostStorageKey('tsbot-player-skin-overrides-v2')
const OVERRIDE_CHANGE_EVENT = 'tsbot:player-skin-override-changed'
const COVER_SYNC_STORAGE_KEY = hostStorageKey('tsbot-player-cover-sync')
const COVER_SYNC_CHANGE_EVENT = 'tsbot:player-cover-sync-changed'

const SKIN_IDS = new Set<PlayerSkinId>(PLAYER_SKINS.map((skin) => skin.id))
const LAYOUT_IDS = new Set<PlayerLayoutId>(PLAYER_LAYOUTS.map((layout) => layout.id))

function isSkinId(value: unknown): value is PlayerSkinId {
  return typeof value === 'string' && SKIN_IDS.has(value as PlayerSkinId)
}

function isLayoutId(value: unknown): value is PlayerLayoutId {
  return typeof value === 'string' && LAYOUT_IDS.has(value as PlayerLayoutId)
}

export function normalizePlayerLayout(value: unknown): PlayerLayoutId {
  if (value === 'studio') return 'stage'
  return isLayoutId(value) ? value : 'split'
}

export function playerSkinOption(id: PlayerSkinId): PlayerSkin {
  return PLAYER_SKINS.find((skin) => skin.id === id) ?? PLAYER_SKINS[0]
}

export function getInitialPlayerSkin(): PlayerSkinId {
  try {
    const stored = localStorage.getItem(SKIN_STORAGE_KEY)
    if (isSkinId(stored)) return stored
  } catch {
  }
  return 'classic'
}

export function getCurrentPlayerSkin(): PlayerSkinId {
  if (typeof document === 'undefined') return 'classic'
  const stamped = document.body.dataset.playerSkin
  return isSkinId(stamped) ? stamped : 'classic'
}

export function applyPlayerSkin(id: PlayerSkinId): void {
  if (typeof document !== 'undefined') {
    document.body.dataset.playerSkin = id
  }
  try {
    localStorage.setItem(SKIN_STORAGE_KEY, id)
  } catch {
  }
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent(SKIN_CHANGE_EVENT, { detail: id }))
  }
}

export function onPlayerSkinChange(handler: (id: PlayerSkinId) => void): () => void {
  const listener = (event: Event) => handler((event as CustomEvent<PlayerSkinId>).detail)
  window.addEventListener(SKIN_CHANGE_EVENT, listener)
  return () => window.removeEventListener(SKIN_CHANGE_EVENT, listener)
}

export function getInitialPlayerLayout(): PlayerLayoutId {
  try {
    return normalizePlayerLayout(localStorage.getItem(LAYOUT_STORAGE_KEY))
  } catch {
  }
  return 'split'
}

export function getCurrentPlayerLayout(): PlayerLayoutId {
  if (typeof document !== 'undefined') {
    const stamped = document.body.dataset.playerLayout
    if (stamped !== undefined) return normalizePlayerLayout(stamped)
  }
  return getInitialPlayerLayout()
}

export function applyPlayerLayout(id: PlayerLayoutId): void {
  if (typeof document !== 'undefined') {
    document.body.dataset.playerLayout = id
  }
  try {
    localStorage.setItem(LAYOUT_STORAGE_KEY, id)
  } catch {
  }
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent(LAYOUT_CHANGE_EVENT, { detail: id }))
  }
}

export function onPlayerLayoutChange(handler: (id: PlayerLayoutId) => void): () => void {
  const listener = (event: Event) => handler((event as CustomEvent<PlayerLayoutId>).detail)
  window.addEventListener(LAYOUT_CHANGE_EVENT, listener)
  return () => window.removeEventListener(LAYOUT_CHANGE_EVENT, listener)
}

export function getInitialCoverSync(): boolean {
  try {
    return localStorage.getItem(COVER_SYNC_STORAGE_KEY) === 'true'
  } catch {
    return false
  }
}

export function getCurrentCoverSync(): boolean {
  if (typeof document !== 'undefined') {
    const stamped = document.body.dataset.playerCoverSync
    if (stamped === 'true') return true
    if (stamped === 'false') return false
  }
  return getInitialCoverSync()
}

export function applyCoverSync(enabled: boolean): void {
  if (typeof document !== 'undefined') {
    document.body.dataset.playerCoverSync = enabled ? 'true' : 'false'
  }
  try {
    localStorage.setItem(COVER_SYNC_STORAGE_KEY, enabled ? 'true' : 'false')
  } catch {
  }
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent(COVER_SYNC_CHANGE_EVENT, { detail: enabled }))
  }
}

export function onCoverSyncChange(handler: (enabled: boolean) => void): () => void {
  const listener = (event: Event) => handler((event as CustomEvent<boolean>).detail)
  window.addEventListener(COVER_SYNC_CHANGE_EVENT, listener)
  return () => window.removeEventListener(COVER_SYNC_CHANGE_EVENT, listener)
}

function readAllOverrides(): Partial<Record<SkinMode, SkinCustomOverride>> {
  try {
    const raw = localStorage.getItem(OVERRIDE_STORAGE_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw)
    return parsed && typeof parsed === 'object' ? (parsed as Partial<Record<SkinMode, SkinCustomOverride>>) : {}
  } catch {
    return {}
  }
}

function writeAllOverrides(map: Partial<Record<SkinMode, SkinCustomOverride>>): void {
  try {
    if (Object.keys(map).length === 0) localStorage.removeItem(OVERRIDE_STORAGE_KEY)
    else localStorage.setItem(OVERRIDE_STORAGE_KEY, JSON.stringify(map))
  } catch {
  }
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent(OVERRIDE_CHANGE_EVENT))
  }
}

export function getSkinOverride(mode: SkinMode): SkinCustomOverride | undefined {
  return readAllOverrides()[mode]
}

export function hasSkinOverride(mode: SkinMode): boolean {
  const ov = getSkinOverride(mode)
  return Boolean(ov && Object.keys(ov).length > 0)
}

export function saveSkinOverride(mode: SkinMode, patch: SkinCustomOverride, replace = false): void {
  const map = readAllOverrides()
  const prev = replace ? {} : (map[mode] ?? {})
  map[mode] = {
    ...prev,
    ...patch,
    params: patch.params ? { ...prev.params, ...patch.params } : prev.params,
  }
  writeAllOverrides(map)
}

export function resetSkinOverride(mode: SkinMode): void {
  const map = readAllOverrides()
  delete map[mode]
  writeAllOverrides(map)
}

export function onSkinOverrideChange(handler: () => void): () => void {
  const listener = () => handler()
  window.addEventListener(OVERRIDE_CHANGE_EVENT, listener)
  return () => window.removeEventListener(OVERRIDE_CHANGE_EVENT, listener)
}

export function resolvePlayerSkin(id: PlayerSkinId): PlayerSkin {
  const base = playerSkinOption(id)
  if (base.id === 'classic') return base
  const ov = getSkinOverride(base.mode)
  if (!ov) return base
  return {
    ...base,
    presetName: ov.presetName ?? base.presetName,
    stops: ov.stops?.length ? ov.stops : base.stops,
    params: ov.params ? ({ ...base.params, ...ov.params } as AmbientFieldParams) : base.params,
    speed: ov.speed ?? base.speed,
    soften: ov.soften ?? base.soften,
    grain: ov.grain ?? base.grain,
    lightText: ov.lightText ?? base.lightText,
    ink: ov.ink ?? base.ink,
    plate: ov.plate ?? base.plate,
  }
}

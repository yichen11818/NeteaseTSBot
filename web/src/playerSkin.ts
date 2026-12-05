export type PlayerSkinId = 'classic' | 'flow' | 'sky' | 'aurora' | 'mesh'

export interface PlayerSkinStop {
  name: string
  hex: string
  /** Normalised position inside the canvas. */
  x: number
  y: number
  /** Relative radius, 0..1 of the canvas diagonal. */
  size: number
}

export type SkinMode = 'flow' | 'sky' | 'aurora' | 'mesh'

export interface PlayerSkin {
  id: PlayerSkinId
  name: string
  summary: string
  /** Four colour spots, exactly like the gradient builder. */
  stops: PlayerSkinStop[]
  /** Renderer used for this skin. */
  mode: SkinMode
  /** Backdrop behind the canvas plate. */
  plate: string
  lightText: boolean
}

export const PLAYER_SKINS: PlayerSkin[] = [
  {
    id: 'classic',
    name: '经典',
    summary: '保留原来的播放页：模糊封面与光斑。',
    stops: [],
    mode: 'flow',
    plate: '#000000',
    lightText: true,
  },
  {
    id: 'flow',
    name: 'Flow',
    summary: '乳光粉紫，Iridescent cloud 的四色分布。',
    stops: [
      { name: 'Moon white', hex: '#EAF4FC', x: 0.12, y: 0.22, size: 0.85 },
      { name: 'Lapis', hex: '#1E50A2', x: 0.55, y: 0.1, size: 0.5 },
      { name: 'Peach pink', hex: '#F09199', x: 0.38, y: 0.48, size: 0.95 },
      { name: 'Ancient purple', hex: '#895B8A', x: 0.86, y: 0.78, size: 0.75 },
    ],
    mode: 'flow',
    plate: '#f6f2f4',
    lightText: false,
  },
  {
    id: 'sky',
    name: 'Sky',
    summary: '湖蓝到深靛，Lagoon 的四色分布。',
    stops: [
      { name: 'Mint', hex: '#EAFBF7', x: 0.1, y: 0.18, size: 0.8 },
      { name: 'Aqua', hex: '#5CE3E6', x: 0.62, y: 0.22, size: 0.7 },
      { name: 'Lagoon', hex: '#0F9CC2', x: 0.3, y: 0.7, size: 0.9 },
      { name: 'Deep sea', hex: '#274A78', x: 0.88, y: 0.62, size: 0.65 },
    ],
    mode: 'sky',
    plate: '#eef7f9',
    lightText: false,
  },
  {
    id: 'aurora',
    name: 'Aurora',
    summary: '兰粉与紫罗兰，Orchid 的四色分布。',
    stops: [
      { name: 'Frost', hex: '#DFFBFF', x: 0.14, y: 0.2, size: 0.85 },
      { name: 'Aurora', hex: '#5CE3E6', x: 0.48, y: 0.36, size: 0.8 },
      { name: 'Deep sea', hex: '#274A78', x: 0.72, y: 0.2, size: 0.6 },
      { name: 'Violet', hex: '#4A3894', x: 0.3, y: 0.82, size: 0.8 },
    ],
    mode: 'aurora',
    plate: '#161b34',
    lightText: false,
  },
  {
    id: 'mesh',
    name: 'Mesh',
    summary: '暖橙红与梅紫，Sunset 的四色分布。',
    stops: [
      { name: 'Cream', hex: '#FFE9C4', x: 0.16, y: 0.16, size: 0.8 },
      { name: 'Amber', hex: '#FFAE3F', x: 0.55, y: 0.3, size: 0.7 },
      { name: 'Coral', hex: '#F0574D', x: 0.8, y: 0.2, size: 0.55 },
      { name: 'Plum', hex: '#5D2A66', x: 0.35, y: 0.85, size: 0.75 },
    ],
    mode: 'mesh',
    plate: '#fdf3ec',
    lightText: false,
  },
]

const SKIN_STORAGE_KEY = 'tsbot-player-skin'
const SKIN_CHANGE_EVENT = 'tsbot:player-skin-changed'
const SKIN_IDS = new Set<PlayerSkinId>(PLAYER_SKINS.map((skin) => skin.id))

function isSkinId(value: unknown): value is PlayerSkinId {
  return typeof value === 'string' && SKIN_IDS.has(value as PlayerSkinId)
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
  document.body.dataset.playerSkin = id
  try {
    localStorage.setItem(SKIN_STORAGE_KEY, id)
  } catch {
  }
  window.dispatchEvent(new CustomEvent(SKIN_CHANGE_EVENT, { detail: id }))
}

export function onPlayerSkinChange(handler: (id: PlayerSkinId) => void): () => void {
  const listener = (event: Event) => handler((event as CustomEvent<PlayerSkinId>).detail)
  window.addEventListener(SKIN_CHANGE_EVENT, listener)
  return () => window.removeEventListener(SKIN_CHANGE_EVENT, listener)
}

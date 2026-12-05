export type PlayerSkinId = 'classic' | 'flow' | 'sky' | 'aurora' | 'mesh'

export interface PlayerSkin {
  id: PlayerSkinId
  name: string
  summary: string
  /** CSS background used by the preview tile and the player itself. */
  preview: string
  /** Deep gradients need light text on the player bar. */
  lightText: boolean
}

export const PLAYER_SKINS: PlayerSkin[] = [
  {
    id: 'classic',
    name: '经典',
    summary: '默认的封面取色背景，不加额外渐变。',
    preview: 'linear-gradient(160deg, #667eea 0%, #764ba2 100%)',
    lightText: false,
  },
  {
    id: 'flow',
    name: 'Flow',
    summary: '柔和流动的乳光，像打了柔焦的封面。',
    preview:
      'radial-gradient(circle at 18% 28%, #eaf4fc 0%, transparent 55%), radial-gradient(circle at 78% 18%, #f09199 0%, transparent 50%), radial-gradient(circle at 62% 88%, #c4b5f7 0%, transparent 55%), linear-gradient(120deg, #fdfbff, #f4f6ff)',
    lightText: false,
  },
  {
    id: 'sky',
    name: 'Sky',
    summary: '天空渐变，从清晨蓝过渡到暮色紫。',
    preview:
      'linear-gradient(120deg, #dff6ff 0%, #bde6ff 35%, #9ec8f5 60%, #c4b5f7 100%)',
    lightText: false,
  },
  {
    id: 'aurora',
    name: 'Aurora',
    summary: '极光配色，绿紫交叠的深色条。',
    preview:
      'linear-gradient(120deg, #0b5f51 0%, #22c79a 28%, #4c5be0 62%, #9678ce 100%)',
    lightText: true,
  },
  {
    id: 'mesh',
    name: 'Mesh',
    summary: '网格色块拼贴，暖冷对冲。',
    preview:
      'radial-gradient(circle at 15% 20%, #ffc24b 0%, transparent 45%), radial-gradient(circle at 85% 25%, #f4664d 0%, transparent 45%), radial-gradient(circle at 30% 85%, #6fd8f2 0%, transparent 50%), radial-gradient(circle at 80% 80%, #b387e8 0%, transparent 50%), linear-gradient(#fff6f0, #fff6f0)',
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
  const skin = playerSkinOption(id)
  document.body.dataset.playerSkin = id
  document.body.style.setProperty('--player-skin-bg', skin.preview)
  document.body.style.setProperty('--player-skin-light-text', skin.lightText ? '1' : '0')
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

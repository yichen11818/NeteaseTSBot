/**
 * Original NeteaseTSBot Ambient Canvas Engine.
 *
 * Implements four independent animated/static backdrop renderers:
 *  - flow:   Iterated fBm domain-warped OKLab silk field with Lissajous anchors
 *  - sky:    Directional parallax multi-deck value-noise cloudscape with self-shadowing
 *  - aurora: Polar night sky with twinkled tiled starfields and 3-layer magnetic curtains
 *  - mesh:   Layered elliptical CSS radial bloom over a diagonal OKLab base
 *
 * Includes W3C WCAG 2.1 luminance/contrast utilities, standard OKLab conversions,
 * deterministic monochrome film grain tile generation, and Canvas2D CPU fallbacks.
 */

export type AmbientMode = 'flow' | 'sky' | 'aurora' | 'mesh'

export interface AmbientFieldParams {
  scale: number
  distortion: number
  swirl: number
  dir?: number
}

export interface MeshAnchor {
  x: number
  y: number
  rx: number
  ry: number
}

export interface ReadableInkResult {
  lightText: boolean
  ink: string
  plate: string
}

export const AMBIENT_INIT_PHASE = 4.2
export const AMBIENT_CLOCK_SCALE = 0.85
export const GRAIN_TILE_SIZE = 192

export const FLOW_DEFAULTS: AmbientFieldParams = { scale: 52, distortion: 58, swirl: 24 }
export const SKY_DEFAULTS: AmbientFieldParams = { scale: 48, distortion: 46, swirl: 36, dir: 0 }
export const AURORA_DEFAULTS: AmbientFieldParams = { scale: 50, distortion: 54, swirl: 34, dir: 0 }

export const FLOW_SPEED = 28
export const SKY_SPEED = 20
export const AURORA_SPEED = 24

export const MESH_ANCHORS: ReadonlyArray<MeshAnchor> = [
  { x: 14, y: 18, rx: 68, ry: 56 },
  { x: 84, y: 22, rx: 60, ry: 68 },
  { x: 76, y: 80, rx: 74, ry: 58 },
  { x: 20, y: 84, rx: 58, ry: 66 },
  { x: 52, y: 46, rx: 78, ry: 64 },
  { x: 40, y: 12, rx: 54, ry: 48 },
]

const FALLBACK_STOPS = ['#EDF3FB', '#3B6FD8', '#F299A8', '#6E63B5']

function clamp01(value: number): number {
  return value < 0 ? 0 : value > 1 ? 1 : value
}

function clampByte(value: number): number {
  return Math.max(0, Math.min(255, Math.round(value)))
}

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t
}

function smoothstep(edge0: number, edge1: number, x: number): number {
  const t = clamp01((x - edge0) / Math.max(1e-6, edge1 - edge0))
  return t * t * (3 - 2 * t)
}

/* ── Standard Color & WCAG Math ───────────────────────────────────────── */

export function hexToRgb(hex: string): [number, number, number] {
  const clean = hex.trim().replace(/^#/, '')
  if (!/^[0-9a-fA-F]{6}$/.test(clean)) return [0, 0, 0]
  const n = parseInt(clean, 16)
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255]
}

export function rgbToHex(r: number, g: number, b: number): string {
  const toHex = (c: number) => clampByte(c).toString(16).padStart(2, '0').toUpperCase()
  return `#${toHex(r)}${toHex(g)}${toHex(b)}`
}

export function srgbToLinear(channel: number): number {
  const c = clamp01(channel / 255)
  return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4)
}

export function linearToSrgb(linear: number): number {
  const c = clamp01(linear)
  const encoded = c <= 0.0031308 ? 12.92 * c : 1.055 * Math.pow(c, 1 / 2.4) - 0.055
  return clampByte(encoded * 255)
}

export function relativeLuminance(r: number, g: number, b: number): number {
  return 0.2126 * srgbToLinear(r) + 0.7152 * srgbToLinear(g) + 0.0722 * srgbToLinear(b)
}

export function hexLuminance(hex: string): number {
  const [r, g, b] = hexToRgb(hex)
  return relativeLuminance(r, g, b)
}

export function contrastRatio(hexA: string, hexB: string): number {
  const lumA = hexLuminance(hexA)
  const lumB = hexLuminance(hexB)
  const bright = Math.max(lumA, lumB)
  const dark = Math.min(lumA, lumB)
  return (bright + 0.05) / (dark + 0.05)
}

export function rgbToOklab(r: number, g: number, b: number): [number, number, number] {
  const lr = srgbToLinear(r)
  const lg = srgbToLinear(g)
  const lb = srgbToLinear(b)

  const l = Math.cbrt(0.4122214708 * lr + 0.5363325363 * lg + 0.0514459929 * lb)
  const m = Math.cbrt(0.2119034982 * lr + 0.6806995451 * lg + 0.1073969566 * lb)
  const s = Math.cbrt(0.0883024619 * lr + 0.2817188376 * lg + 0.6299787005 * lb)

  return [
    0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
  ]
}

export function oklabToRgb(L: number, a: number, b: number): [number, number, number] {
  const l = Math.pow(L + 0.3963377774 * a + 0.2158037573 * b, 3)
  const m = Math.pow(L - 0.1055613458 * a - 0.0638541728 * b, 3)
  const s = Math.pow(L - 0.0894841775 * a - 1.291485548 * b, 3)

  const lr = +4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
  const lg = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
  const lb = -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s

  return [linearToSrgb(lr), linearToSrgb(lg), linearToSrgb(lb)]
}

export function hexToOklab(hex: string): [number, number, number] {
  const [r, g, b] = hexToRgb(hex)
  return rgbToOklab(r, g, b)
}

export function oklabToHex(L: number, a: number, b: number): string {
  const [r, g, bCh] = oklabToRgb(L, a, b)
  return rgbToHex(r, g, bCh)
}

export function sortHexesByLuminance(hexes: string[], descending = true): string[] {
  const normalized = normalizeStops(hexes)
  return [...normalized].sort((left, right) => {
    const diff = hexLuminance(left) - hexLuminance(right)
    return descending ? -diff : diff
  })
}

export function pickReadableInk(hexes: string[]): ReadableInkResult {
  const palette = normalizeStops(hexes)
  const avgLum = palette.reduce((sum, hex) => sum + hexLuminance(hex), 0) / palette.length
  const lightText = avgLum < 0.34

  // Build an unobtrusive plate backing tinted slightly by the base stop.
  const [darkest] = sortHexesByLuminance(palette, false)
  const [brightest] = sortHexesByLuminance(palette, true)
  const [dl, da, db] = hexToOklab(darkest)
  const [bl, ba, bb] = hexToOklab(brightest)

  const plate = lightText
    ? oklabToHex(Math.min(0.24, Math.max(0.14, dl * 0.75)), da * 0.55, db * 0.55)
    : oklabToHex(Math.max(0.92, Math.min(0.97, bl * 0.5 + 0.48)), ba * 0.28, bb * 0.28)

  return {
    lightText,
    ink: lightText ? '#FFFFFF' : '#1F2329',
    plate,
  }
}

function normalizeStops(hexes: string[]): [string, string, string, string] {
  const clean = hexes.filter((h) => /^#[0-9a-fA-F]{6}$/.test(h.trim())).map((h) => h.trim().toUpperCase())
  const base = clean.length ? clean : FALLBACK_STOPS
  return [
    base[0] ?? FALLBACK_STOPS[0],
    base[1] ?? base[0] ?? FALLBACK_STOPS[1],
    base[2] ?? base[1] ?? base[0] ?? FALLBACK_STOPS[2],
    base[3] ?? base[0] ?? FALLBACK_STOPS[3],
  ]
}

/* ── CSS Builders & Film Grain ────────────────────────────────────────── */

export function meshBlurPx(soften: number, compact: boolean): number {
  const clamped = Math.max(0, Math.min(48, soften))
  return compact ? Math.max(12, Math.round(14 + clamped * 0.65)) : Math.round(20 + clamped)
}

export function meshScale(blurPx: number): number {
  return 1 + Math.max(0, blurPx) * 0.0065
}

export function buildMeshCssBackground(hexes: string[]): string {
  const [c0, c1, c2, c3] = normalizeStops(hexes)
  const ringOrder = [c0, c1, c2, c3, c1, c0]
  const layers = MESH_ANCHORS.map((anchor, idx) => {
    const color = ringOrder[idx] ?? c0
    const midAlpha = idx % 2 === 0 ? 'D8' : 'CC'
    return `radial-gradient(${anchor.rx}% ${anchor.ry}% at ${anchor.x}% ${anchor.y}%, ${color} 0%, ${color}${midAlpha} 34%, ${color}00 76%)`
  })
  layers.push(`linear-gradient(142deg, ${c0} 0%, ${c3} 100%)`)
  return layers.join(', ')
}

export function buildBandGradient(hexes: string[]): string {
  const stops = normalizeStops(hexes)
  const parts = stops.map((hex, i) => `${hex} ${((i + 0.5) / stops.length * 100).toFixed(1)}%`)
  return `linear-gradient(90deg in oklab, ${parts.join(', ')})`
}

export function buildStageBackdrop(hexes: string[], lightText: boolean): string {
  const stops = normalizeStops(hexes)
  const veil = lightText ? 'rgba(9, 12, 20, 0.56)' : 'rgba(255, 255, 255, 0.44)'
  const corner = lightText ? 'rgba(18, 22, 34, 0.72)' : 'rgba(244, 242, 238, 0.62)'
  return `linear-gradient(160deg, ${veil} 0%, ${corner} 100%), linear-gradient(135deg in oklab, ${stops[0]} 0%, ${stops[1]} 36%, ${stops[2]} 70%, ${stops[3]} 100%)`
}

export function buildFallbackCssBackground(mode: AmbientMode, hexes: string[]): string {
  if (mode === 'mesh') return buildMeshCssBackground(hexes)
  const [c0, c1, c2, c3] = normalizeStops(hexes)
  if (mode === 'sky') {
    const ordered = sortHexesByLuminance([c0, c1, c2, c3], true)
    return `linear-gradient(180deg in oklab, ${ordered[3]} 0%, ${ordered[2]} 38%, ${ordered[1]} 72%, ${ordered[0]} 100%)`
  }
  if (mode === 'aurora') {
    const ordered = sortHexesByLuminance([c0, c1, c2, c3], false)
    return `linear-gradient(0deg in oklab, ${ordered[0]} 0%, ${ordered[1]} 36%, ${ordered[2]} 72%, ${ordered[3]} 100%)`
  }
  return `linear-gradient(135deg in oklab, ${c0} 0%, ${c1} 35%, ${c2} 68%, ${c3} 100%)`
}

export function grainOpacity(grain: number): number {
  return Math.min(0.45, Math.max(0, grain) * 0.0045)
}

const grainCache = new Map<number, string>()

export function grainDataUrl(size = GRAIN_TILE_SIZE): string {
  const dim = Math.max(32, Math.min(512, Math.round(size)))
  const cached = grainCache.get(dim)
  if (cached) return cached
  if (typeof document === 'undefined') return ''

  const offscreen = document.createElement('canvas')
  offscreen.width = dim
  offscreen.height = dim
  const ctx = offscreen.getContext('2d')
  if (!ctx) return ''

  const img = ctx.createImageData(dim, dim)
  const data = img.data
  let seed = 0x5f3759df
  const nextRand = () => {
    seed ^= seed << 13
    seed ^= seed >>> 17
    seed ^= seed << 5
    return (seed >>> 0) / 0xffffffff
  }

  for (let i = 0; i < data.length; i += 4) {
    // Triangular distribution monochrome noise centered around mid-gray.
    const tri = (nextRand() + nextRand()) * 0.5
    const v = clampByte(tri * 255)
    data[i] = v
    data[i + 1] = v
    data[i + 2] = v
    data[i + 3] = 255
  }
  ctx.putImageData(img, 0, 0)
  const url = offscreen.toDataURL('image/png')
  grainCache.set(dim, url)
  return url
}

/* ── CPU 2D Value Noise & Mode Fallbacks ──────────────────────────────── */

function fract(x: number): number {
  return x - Math.floor(x)
}

function hash2D(ix: number, iy: number): number {
  return fract(Math.sin(ix * 127.1 + iy * 311.7) * 43758.5453123)
}

function valueNoise2D(x: number, y: number): number {
  const ix = Math.floor(x)
  const iy = Math.floor(y)
  const fx = x - ix
  const fy = y - iy
  const ux = fx * fx * (3 - 2 * fx)
  const uy = fy * fy * (3 - 2 * fy)

  const a = hash2D(ix, iy)
  const b = hash2D(ix + 1, iy)
  const c = hash2D(ix, iy + 1)
  const d = hash2D(ix + 1, iy + 1)

  return lerp(lerp(a, b, ux), lerp(c, d, ux), uy)
}

function fbm2D(x: number, y: number, octaves = 4): number {
  let sum = 0
  let amp = 0.5
  let fx = x
  let fy = y
  for (let i = 0; i < octaves; i++) {
    sum += amp * valueNoise2D(fx, fy)
    fx = fx * 2.02 + 17.3
    fy = fy * 2.02 - 9.7
    amp *= 0.5
  }
  return sum
}

function hexVec01(hex: string): [number, number, number] {
  const [r, g, b] = hexToRgb(hex)
  return [r / 255, g / 255, b / 255]
}

function rotateDirCpu(nx: number, ny: number, dir: number): [number, number] {
  const d = ((Math.round(dir) % 4) + 4) % 4
  if (d === 1) return [1 - ny, nx]
  if (d === 2) return [1 - nx, 1 - ny]
  if (d === 3) return [ny, 1 - nx]
  return [nx, ny]
}

export function renderFlowCpu(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  hexes: string[],
  params: AmbientFieldParams = FLOW_DEFAULTS,
  t = AMBIENT_INIT_PHASE,
  fast = false,
): void {
  const stops = normalizeStops(hexes)
  const labs = stops.map(hexToOklab)
  const rgbs = stops.map(hexVec01)
  const img = ctx.createImageData(width, height)
  const out = img.data

  const scaleFactor = lerp(0.85, 2.35, clamp01(params.scale / 100))
  const warpAmp = lerp(0.05, 0.85, clamp01(params.distortion / 100))
  const swirlAmp = lerp(0, 1.35, clamp01(params.swirl / 100))
  const sigma = 0.28 + 0.08 * (1 - clamp01(params.scale / 100))

  // Drifting Lissajous color anchors
  const anchors: Array<[number, number]> = [
    [0.24 + 0.16 * Math.sin(t * 0.29 + 0.4), 0.26 + 0.15 * Math.cos(t * 0.23 + 1.1)],
    [0.76 + 0.15 * Math.cos(t * 0.25 + 2.2), 0.28 + 0.17 * Math.sin(t * 0.31 + 0.7)],
    [0.74 + 0.16 * Math.sin(t * 0.21 + 3.9), 0.75 + 0.15 * Math.cos(t * 0.27 + 2.5)],
    [0.26 + 0.17 * Math.cos(t * 0.33 + 5.1), 0.74 + 0.16 * Math.sin(t * 0.19 + 4.2)],
  ]

  const octaves = fast ? 2 : 3
  const invW = 1 / Math.max(1, width - 1)
  const invH = 1 / Math.max(1, height - 1)

  for (let py = 0; py < height; py++) {
    const v = py * invH
    for (let px = 0; px < width; px++) {
      const u = px * invW
      const dx = u - 0.5
      const dy = v - 0.5
      const rDist = Math.hypot(dx, dy)
      const angle = swirlAmp * Math.exp(-rDist * 2.1) * Math.sin(t * 0.18 + rDist * 3.0)
      const ca = Math.cos(angle)
      const sa = Math.sin(angle)
      const rx = 0.5 + dx * ca - dy * sa
      const ry = 0.5 + dx * sa + dy * ca

      const fx = rx * scaleFactor * 1.4
      const fy = ry * scaleFactor * 1.4
      const qx = fbm2D(fx + t * 0.08, fy - t * 0.06, octaves) - 0.5
      const qy = fbm2D(fx + 5.2 - t * 0.05, fy + 1.3 + t * 0.07, octaves) - 0.5
      const wx = clamp01(rx + qx * warpAmp)
      const wy = clamp01(ry + qy * warpAmp)

      let wSum = 0
      let c0 = 0
      let c1 = 0
      let c2 = 0
      for (let i = 0; i < 4; i++) {
        const ax = wx - anchors[i][0]
        const ay = wy - anchors[i][1]
        const w = Math.exp(-(ax * ax + ay * ay) / sigma) + 1e-4
        wSum += w
        if (fast) {
          c0 += w * rgbs[i][0]
          c1 += w * rgbs[i][1]
          c2 += w * rgbs[i][2]
        } else {
          c0 += w * labs[i][0]
          c1 += w * labs[i][1]
          c2 += w * labs[i][2]
        }
      }

      const idx = (py * width + px) * 4
      const ridge = 1 + (qx + qy) * 0.08
      if (fast) {
        out[idx] = clampByte(c0 / wSum * ridge * 255)
        out[idx + 1] = clampByte(c1 / wSum * ridge * 255)
        out[idx + 2] = clampByte(c2 / wSum * ridge * 255)
      } else {
        const [rr, rg, rb] = oklabToRgb(clamp01(c0 / wSum * ridge), c1 / wSum, c2 / wSum)
        out[idx] = rr
        out[idx + 1] = rg
        out[idx + 2] = rb
      }
      out[idx + 3] = 255
    }
  }
  ctx.putImageData(img, 0, 0)
}

export function renderSkyCpu(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  hexes: string[],
  params: AmbientFieldParams = SKY_DEFAULTS,
  t = AMBIENT_INIT_PHASE,
  fast = false,
): void {
  const ordered = sortHexesByLuminance(hexes, true).map(hexToOklab)
  const cloudCrown = ordered[0]
  const cloudShadow = ordered[1]
  const midSky = ordered[2]
  const zenithSky = ordered[3]

  const img = ctx.createImageData(width, height)
  const out = img.data
  const invW = 1 / Math.max(1, width - 1)
  const invH = 1 / Math.max(1, height - 1)
  const scale = lerp(1.5, 4.2, clamp01(params.scale / 100))
  const warp = lerp(0.08, 0.75, clamp01(params.distortion / 100))
  const wind = lerp(0.02, 0.24, clamp01(params.swirl / 100))
  const dir = params.dir ?? 0
  const octaves = fast ? 2 : 4

  for (let py = 0; py < height; py++) {
    const ny = py * invH
    for (let px = 0; px < width; px++) {
      const [u, v] = rotateDirCpu(px * invW, ny, dir)

      const skyMix = smoothstep(0.0, 0.92, 1 - v)
      const skyL = lerp(cloudShadow[0] * 0.94, lerp(midSky[0], zenithSky[0], smoothstep(0.3, 1.0, skyMix)), skyMix)
      const skyA = lerp(cloudShadow[1], lerp(midSky[1], zenithSky[1], smoothstep(0.3, 1.0, skyMix)), skyMix)
      const skyB = lerp(cloudShadow[2], lerp(midSky[2], zenithSky[2], smoothstep(0.3, 1.0, skyMix)), skyMix)

      const sx = u * scale + t * wind
      const sy = v * scale * 1.65 - t * wind * 0.25
      const nWarp = (fbm2D(sx * 0.8 + 4.1, sy * 0.8 + 2.3, octaves) - 0.5) * warp
      const deck1 = fbm2D(sx + nWarp, sy + nWarp * 0.7, octaves)
      const deck2 = fbm2D(sx * 1.7 - t * wind * 0.5, sy * 1.7 + 7.4, octaves)
      const density = smoothstep(0.42, 0.78, deck1 * 0.68 + deck2 * 0.32) * (0.35 + 0.65 * smoothstep(0.05, 0.75, 1 - v * 0.65))

      const shade = smoothstep(0.28, 0.76, deck1)
      const clL = lerp(cloudShadow[0], cloudCrown[0], shade)
      const clA = lerp(cloudShadow[1], cloudCrown[1], shade)
      const clB = lerp(cloudShadow[2], cloudCrown[2], shade)

      const [r, g, b] = oklabToRgb(lerp(skyL, clL, density), lerp(skyA, clA, density), lerp(skyB, clB, density))
      const idx = (py * width + px) * 4
      out[idx] = r
      out[idx + 1] = g
      out[idx + 2] = b
      out[idx + 3] = 255
    }
  }
  ctx.putImageData(img, 0, 0)
}

export function renderAuroraCpu(
  ctx: CanvasRenderingContext2D,
  width: number,
  height: number,
  hexes: string[],
  params: AmbientFieldParams = AURORA_DEFAULTS,
  t = AMBIENT_INIT_PHASE,
  fast = false,
): void {
  const ordered = sortHexesByLuminance(hexes, false).map(hexVec01)
  const night = ordered[0]
  const horizon = ordered[1]
  const midGlow = ordered[2]
  const rimGlow = ordered[3]

  const img = ctx.createImageData(width, height)
  const out = img.data
  const invW = 1 / Math.max(1, width - 1)
  const invH = 1 / Math.max(1, height - 1)
  const freq = lerp(1.4, 3.6, clamp01(params.scale / 100))
  const fold = lerp(0.06, 0.34, clamp01(params.distortion / 100))
  const drift = lerp(0.05, 0.45, clamp01(params.swirl / 100))
  const dir = params.dir ?? 0
  const octaves = fast ? 2 : 3

  for (let py = 0; py < height; py++) {
    const ny = py * invH
    for (let px = 0; px < width; px++) {
      const [u, v] = rotateDirCpu(px * invW, ny, dir)

      const skyT = smoothstep(0.0, 1.0, v)
      let r = lerp(night[0], horizon[0], skyT * 0.55)
      let g = lerp(night[1], horizon[1], skyT * 0.55)
      let b = lerp(night[2], horizon[2], skyT * 0.55)

      // Faint twinkling stars
      const starHash = hash2D(Math.floor(u * 96), Math.floor(v * 64))
      if (starHash > 0.992 && v < 0.76) {
        const tw = 0.5 + 0.5 * Math.sin(t * 2.2 + starHash * 120)
        const sAmp = tw * 0.65 * (1 - v * 0.8)
        r += sAmp
        g += sAmp
        b += sAmp
      }

      // Two wavy vertical aurora curtains
      for (let layer = 0; layer < 2; layer++) {
        const yCenter = layer === 0 ? 0.46 : 0.38
        const phase = t * drift * (layer === 0 ? 1.0 : -0.75) + layer * 2.1
        const wave = Math.sin(u * freq * Math.PI * 2 + phase) * 0.08 +
          (fbm2D(u * freq * 1.4 + phase * 0.4, layer * 5.3, octaves) - 0.5) * fold
        const baseY = yCenter + wave
        const distUp = baseY - v
        const dy = distUp >= 0 ? distUp : -distUp * 4.5
        const curtain = Math.exp(-dy * (layer === 0 ? 7.5 : 10.5))
        const rays = 0.55 + 0.55 * fbm2D(u * 14 + phase * 0.6, v * 1.4, octaves)
        const intensity = curtain * rays * (layer === 0 ? 0.85 : 0.62)
        const rimWeight = smoothstep(0.08, 0.0, Math.abs(distUp))

        const cr = lerp(midGlow[0], rimGlow[0], rimWeight)
        const cg = lerp(midGlow[1], rimGlow[1], rimWeight)
        const cb = lerp(midGlow[2], rimGlow[2], rimWeight)
        r = Math.min(1, r + cr * intensity)
        g = Math.min(1, g + cg * intensity)
        b = Math.min(1, b + cb * intensity)
      }

      const idx = (py * width + px) * 4
      out[idx] = clampByte(r * 255)
      out[idx + 1] = clampByte(g * 255)
      out[idx + 2] = clampByte(b * 255)
      out[idx + 3] = 255
    }
  }
  ctx.putImageData(img, 0, 0)
}

/* ── Original WebGL1 Shaders ──────────────────────────────────────────── */

const QUAD_VERTEX_SHADER = `
attribute vec2 a_pos;
varying vec2 v_uv;
void main() {
  v_uv = a_pos * 0.5 + 0.5;
  gl_Position = vec4(a_pos, 0.0, 1.0);
}
`

const GLSL_NOISE_COMMON = `
precision highp float;
varying vec2 v_uv;
uniform vec2 u_res;
uniform float u_time;
uniform float u_scale;
uniform float u_warp;
uniform float u_swirl;
uniform float u_dir;
uniform vec3 u_c0;
uniform vec3 u_c1;
uniform vec3 u_c2;
uniform vec3 u_c3;

float hash21(vec2 p) {
  p = fract(p * vec2(123.34, 456.21));
  p += dot(p, p + 45.32);
  return fract(p.x * p.y);
}

float vnoise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  float a = hash21(i);
  float b = hash21(i + vec2(1.0, 0.0));
  float c = hash21(i + vec2(0.0, 1.0));
  float d = hash21(i + vec2(1.0, 1.0));
  return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

float fbm4(vec2 p) {
  float v = 0.0;
  float a = 0.5;
  mat2 rot = mat2(0.80, -0.60, 0.60, 0.80);
  for (int i = 0; i < 4; i++) {
    v += a * vnoise(p);
    p = rot * p * 2.03 + vec2(17.1, 31.7);
    a *= 0.5;
  }
  return v;
}

float fbm5(vec2 p) {
  float v = 0.0;
  float a = 0.5;
  mat2 rot = mat2(0.80, -0.60, 0.60, 0.80);
  for (int i = 0; i < 5; i++) {
    v += a * vnoise(p);
    p = rot * p * 2.01 + vec2(11.3, 23.9);
    a *= 0.5;
  }
  return v;
}

vec2 rotateQuarter(vec2 uv, float dir) {
  float d = mod(floor(dir + 0.5), 4.0);
  if (d < 0.5) return uv;
  if (d < 1.5) return vec2(1.0 - uv.y, uv.x);
  if (d < 2.5) return vec2(1.0 - uv.x, 1.0 - uv.y);
  return vec2(uv.y, 1.0 - uv.x);
}
`

const FLOW_FRAGMENT_SHADER = `${GLSL_NOISE_COMMON}
float cbrtf(float x) {
  return sign(x) * pow(max(abs(x), 1e-7), 1.0 / 3.0);
}

vec3 srgbToOklab(vec3 c) {
  vec3 lo = c / 12.92;
  vec3 hi = pow((max(c, 0.0) + 0.055) / 1.055, vec3(2.4));
  vec3 lin = mix(lo, hi, step(vec3(0.04045), c));
  float l = cbrtf(0.4122214708 * lin.r + 0.5363325363 * lin.g + 0.0514459929 * lin.b);
  float m = cbrtf(0.2119034982 * lin.r + 0.6806995451 * lin.g + 0.1073969566 * lin.b);
  float s = cbrtf(0.0883024619 * lin.r + 0.2817188376 * lin.g + 0.6299787005 * lin.b);
  return vec3(
    0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s
  );
}

vec3 oklabToSrgb(vec3 lab) {
  float l = lab.x + 0.3963377774 * lab.y + 0.2158037573 * lab.z;
  float m = lab.x - 0.1055613458 * lab.y - 0.0638541728 * lab.z;
  float s = lab.x - 0.0894841775 * lab.y - 1.2914855480 * lab.z;
  l = l * l * l;
  m = m * m * m;
  s = s * s * s;
  vec3 lin = vec3(
    +4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
  );
  lin = clamp(lin, 0.0, 1.0);
  vec3 lo = 12.92 * lin;
  vec3 hi = 1.055 * pow(lin, vec3(1.0 / 2.4)) - 0.055;
  return mix(lo, hi, step(vec3(0.0031308), lin));
}

void main() {
  float aspect = u_res.x / max(1.0, u_res.y);
  vec2 centered = v_uv - 0.5;
  vec2 p = vec2(centered.x * aspect, centered.y);

  // Subtle swirling vortex around canvas center
  float rCenter = length(p);
  float twist = u_swirl * 1.45 * exp(-rCenter * 1.6) * sin(u_time * 0.22 + rCenter * 2.4);
  float cs = cos(twist);
  float sn = sin(twist);
  p = mat2(cs, -sn, sn, cs) * p;

  float freq = mix(0.85, 2.35, u_scale);
  float warpAmp = mix(0.06, 0.78, u_warp);
  vec2 fp = p * freq + vec2(3.1, 1.7);
  vec2 q = vec2(
    fbm4(fp + vec2(u_time * 0.09, -u_time * 0.06)) - 0.5,
    fbm4(fp + vec2(5.2, 1.3) + vec2(-u_time * 0.07, u_time * 0.08)) - 0.5
  );
  vec2 r = vec2(
    fbm4(fp + warpAmp * 1.6 * q + vec2(1.7, 9.2) - vec2(u_time * 0.06, u_time * 0.04)) - 0.5,
    fbm4(fp + warpAmp * 1.6 * q + vec2(8.3, 2.8) + vec2(u_time * 0.05, -u_time * 0.07)) - 0.5
  );

  vec2 warped = p + q * warpAmp * 0.55 + r * warpAmp * 0.65;

  // Four Lissajous-orbiting color wells
  vec2 a0 = vec2(-0.34 * aspect, -0.26) + 0.16 * vec2(sin(u_time * 0.31), cos(u_time * 0.23));
  vec2 a1 = vec2( 0.36 * aspect, -0.24) + 0.16 * vec2(cos(u_time * 0.27 + 1.2), sin(u_time * 0.29 + 0.4));
  vec2 a2 = vec2( 0.32 * aspect,  0.28) + 0.16 * vec2(sin(u_time * 0.21 + 2.6), cos(u_time * 0.33 + 1.8));
  vec2 a3 = vec2(-0.32 * aspect,  0.26) + 0.16 * vec2(cos(u_time * 0.19 + 4.0), sin(u_time * 0.25 + 3.1));

  float sigma = mix(0.32, 0.18, u_scale);
  float w0 = exp(-dot(warped - a0, warped - a0) / sigma);
  float w1 = exp(-dot(warped - a1, warped - a1) / sigma);
  float w2 = exp(-dot(warped - a2, warped - a2) / sigma);
  float w3 = exp(-dot(warped - a3, warped - a3) / sigma);
  float wSum = w0 + w1 + w2 + w3 + 1e-4;

  vec3 lab = (
    srgbToOklab(u_c0) * w0 +
    srgbToOklab(u_c1) * w1 +
    srgbToOklab(u_c2) * w2 +
    srgbToOklab(u_c3) * w3
  ) / wSum;

  // Soft silk fold modulation preserves highlights without dulling chroma
  float fold = clamp((r.x + r.y) * 0.5 + 0.5, 0.0, 1.0);
  lab.x = clamp(lab.x + (smoothstep(0.2, 0.85, fold) - 0.5) * 0.055, 0.0, 1.0);

  gl_FragColor = vec4(oklabToSrgb(lab), 1.0);
}
`

const SKY_FRAGMENT_SHADER = `${GLSL_NOISE_COMMON}
float cloudDensity(vec2 p, float warpAmt, float wind) {
  vec2 q = vec2(
    fbm4(p * 0.7 + vec2(u_time * wind * 0.6, 1.4)) - 0.5,
    fbm4(p * 0.7 + vec2(4.9, -u_time * wind * 0.4)) - 0.5
  );
  float base = fbm5(p + q * warpAmt);
  float detail = fbm4(p * 2.1 - vec2(u_time * wind * 0.9, 2.3));
  return smoothstep(0.40, 0.79, base * 0.72 + detail * 0.28);
}

void main() {
  vec2 uv = rotateQuarter(v_uv, u_dir);
  float aspect = u_res.x / max(1.0, u_res.y);

  // u_c0..u_c3 are sorted bright -> deep
  float h = clamp(uv.y, 0.0, 1.0);
  vec3 skyCol = mix(u_c1, u_c2, smoothstep(0.05, 0.58, h));
  skyCol = mix(skyCol, u_c3, smoothstep(0.45, 0.98, h));
  skyCol = mix(u_c0 * 0.96, skyCol, smoothstep(0.0, 0.22, h));

  float scale = mix(1.4, 3.9, u_scale);
  float warpAmt = mix(0.12, 0.85, u_warp);
  float wind = mix(0.03, 0.22, u_swirl);

  // Parallax upper and lower cloud decks
  vec2 pFar = vec2(uv.x * aspect * scale + u_time * wind * 0.7, uv.y * scale * 1.4 - u_time * wind * 0.15);
  vec2 pNear = vec2(uv.x * aspect * scale * 1.45 + u_time * wind * 1.15 + 3.4, uv.y * scale * 2.1 - u_time * wind * 0.25);

  float dFar = cloudDensity(pFar, warpAmt, wind) * smoothstep(0.02, 0.65, h);
  float dNear = cloudDensity(pNear, warpAmt * 1.1, wind) * smoothstep(0.06, 0.85, h);

  // Directional sun self-shadow offset
  float dSun = cloudDensity(pNear + vec2(0.08, 0.11), warpAmt, wind);
  float lit = smoothstep(0.18, 0.72, 0.5 + (dNear - dSun) * 1.35);

  vec3 farCloud = mix(u_c1, u_c0, 0.72);
  vec3 nearCloud = mix(mix(u_c2, u_c1, 0.65), u_c0, lit);

  vec3 col = mix(skyCol, farCloud, dFar * 0.68);
  col = mix(col, nearCloud, clamp(dNear * 0.92, 0.0, 1.0));

  gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
`

const AURORA_FRAGMENT_SHADER = `${GLSL_NOISE_COMMON}
float starField(vec2 uv, float tiles, float threshold, float twinkleSpeed) {
  vec2 gv = uv * tiles;
  vec2 id = floor(gv);
  vec2 local = fract(gv) - 0.5;
  float h = hash21(id);
  if (h < threshold) return 0.0;
  vec2 jitter = vec2(hash21(id + 13.7), hash21(id + 29.1)) - 0.5;
  float dist = length(local - jitter * 0.62);
  float core = smoothstep(0.16, 0.015, dist);
  float twinkle = 0.52 + 0.48 * sin(u_time * twinkleSpeed + h * 180.0);
  return core * twinkle;
}

vec3 auroraLayer(vec2 uv, float yCenter, float freq, float foldAmt, float phase, float bandSharpness, vec3 bodyCol, vec3 rimCol) {
  float nFold = fbm4(vec2(uv.x * freq * 1.2 + phase * 0.25, yCenter * 9.0)) - 0.5;
  float baseline = yCenter
    + 0.068 * sin(uv.x * freq * 3.8 + phase)
    + 0.036 * cos(uv.x * freq * 7.2 - phase * 1.3)
    + foldAmt * 0.22 * nFold;

  float distUp = uv.y - baseline;
  float falloff = distUp >= 0.0 ? distUp * bandSharpness : -distUp * (bandSharpness * 4.2);
  float curtain = exp(-falloff);

  // Horizontally compressed vertical ray streaks
  float rays = fbm5(vec2(uv.x * freq * 8.5 + phase * 0.45, uv.y * 1.2 - u_time * 0.04));
  float streaks = mix(0.45, 1.35, smoothstep(0.25, 0.78, rays));

  float verticalColor = smoothstep(0.02, 0.24, max(0.0, distUp));
  vec3 tint = mix(rimCol, bodyCol, verticalColor);
  float rimBoost = 1.0 + 0.45 * exp(-abs(distUp) * 32.0);
  return tint * curtain * streaks * rimBoost;
}

void main() {
  vec2 uv = rotateQuarter(v_uv, u_dir);
  float aspect = u_res.x / max(1.0, u_res.y);
  vec2 suv = vec2(uv.x * aspect, uv.y);

  // u_c0..u_c3 sorted darkest -> brightest
  float skyH = clamp(uv.y, 0.0, 1.0);
  vec3 sky = mix(u_c1 * 0.58 + u_c0 * 0.42, u_c0, smoothstep(0.0, 0.78, skyH));

  float freq = mix(0.95, 2.5, u_scale);
  float foldAmt = mix(0.18, 0.92, u_warp);
  float drift = mix(0.08, 0.55, u_swirl);
  float t = u_time * drift;

  vec3 a1 = auroraLayer(vec2(uv.x, uv.y), 0.36, freq, foldAmt, t * 1.0, 6.2, u_c2, u_c3);
  vec3 a2 = auroraLayer(vec2(uv.x, uv.y), 0.50, freq * 1.25, foldAmt * 0.85, -t * 0.78 + 2.4, 7.6, u_c1, u_c2);
  vec3 a3 = auroraLayer(vec2(uv.x, uv.y), 0.62, freq * 0.85, foldAmt * 0.7, t * 0.55 + 4.7, 8.8, mix(u_c1, u_c2, 0.5), u_c3);

  vec3 aurora = a1 * 0.78 + a2 * 0.56 + a3 * 0.38;
  float auroraLuma = dot(aurora, vec3(0.299, 0.587, 0.114));

  // Twinkling stars dimmed behind bright aurora curtains
  float starsFar = starField(suv, 56.0, 0.986, 1.9) * 0.55;
  float starsNear = starField(suv + 0.37, 28.0, 0.992, 2.8) * 0.85;
  float starMask = smoothstep(0.12, 0.88, skyH) * clamp(1.0 - auroraLuma * 1.6, 0.05, 1.0);

  vec3 col = sky + vec3(starsFar + starsNear) * mix(vec3(0.92, 0.95, 1.0), u_c3, 0.25) * starMask;
  col += aurora;

  // Soft horizon glow near bottom edge
  float horizonReflect = exp(-skyH * 7.5) * 0.18;
  col += mix(u_c1, u_c2, 0.45) * horizonReflect;

  // Smooth soft-clipping to prevent channel blowouts
  col = col / (1.0 + col * 0.22);
  gl_FragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
`

interface CachedProgramState {
  gl: WebGLRenderingContext
  program: WebGLProgram
  mode: 'flow' | 'sky' | 'aurora'
  buffer: WebGLBuffer
  uniforms: {
    res: WebGLUniformLocation | null
    time: WebGLUniformLocation | null
    scale: WebGLUniformLocation | null
    warp: WebGLUniformLocation | null
    swirl: WebGLUniformLocation | null
    dir: WebGLUniformLocation | null
    c0: WebGLUniformLocation | null
    c1: WebGLUniformLocation | null
    c2: WebGLUniformLocation | null
    c3: WebGLUniformLocation | null
  }
}

const glCache = new WeakMap<HTMLCanvasElement, CachedProgramState>()
const glBroken = new WeakSet<HTMLCanvasElement>()
let cachedGlSupport: boolean | null = null

export function isWebGlAvailable(): boolean {
  if (cachedGlSupport !== null) return cachedGlSupport
  if (typeof document === 'undefined') {
    cachedGlSupport = false
    return false
  }
  try {
    const testCanvas = document.createElement('canvas')
    const gl =
      testCanvas.getContext('webgl', { failIfMajorPerformanceCaveat: false }) ||
      testCanvas.getContext('experimental-webgl')
    cachedGlSupport = Boolean(gl)
  } catch {
    cachedGlSupport = false
  }
  return cachedGlSupport
}

function compileShader(gl: WebGLRenderingContext, type: number, source: string, label: string): WebGLShader {
  const shader = gl.createShader(type)
  if (!shader) throw new Error('Unable to create WebGL shader')
  gl.shaderSource(shader, source)
  gl.compileShader(shader)
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    const log = gl.getShaderInfoLog(shader) || 'Unknown shader compile error'
    gl.deleteShader(shader)
    throw new Error(`[ambientCanvas:${label}] Shader error: ${log}`)
  }
  return shader
}

function getOrCreateGlProgram(
  canvas: HTMLCanvasElement,
  mode: 'flow' | 'sky' | 'aurora',
): CachedProgramState {
  const existing = glCache.get(canvas)
  if (existing && existing.mode === mode && !existing.gl.isContextLost()) {
    return existing
  }

  const gl =
    existing?.gl && !existing.gl.isContextLost()
      ? existing.gl
      : (canvas.getContext('webgl', {
          alpha: false,
          antialias: false,
          depth: false,
          stencil: false,
          preserveDrawingBuffer: true,
        }) as WebGLRenderingContext | null)

  if (!gl) {
    throw new Error(`[ambientCanvas:${mode}] WebGL context unavailable`)
  }

  if (existing) {
    gl.deleteProgram(existing.program)
    gl.deleteBuffer(existing.buffer)
  }

  const fragSource =
    mode === 'sky'
      ? SKY_FRAGMENT_SHADER
      : mode === 'aurora'
        ? AURORA_FRAGMENT_SHADER
        : FLOW_FRAGMENT_SHADER

  const vs = compileShader(gl, gl.VERTEX_SHADER, QUAD_VERTEX_SHADER, `${mode}:vs`)
  const fs = compileShader(gl, gl.FRAGMENT_SHADER, fragSource, `${mode}:fs`)

  const program = gl.createProgram()
  if (!program) {
    gl.deleteShader(vs)
    gl.deleteShader(fs)
    throw new Error('Unable to create WebGL program')
  }
  gl.attachShader(program, vs)
  gl.attachShader(program, fs)
  gl.linkProgram(program)
  gl.deleteShader(vs)
  gl.deleteShader(fs)

  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    const log = gl.getProgramInfoLog(program) || 'Unknown link error'
    gl.deleteProgram(program)
    throw new Error(`[ambientCanvas:${mode}] Link error: ${log}`)
  }

  const buffer = gl.createBuffer()
  if (!buffer) {
    gl.deleteProgram(program)
    throw new Error('Unable to allocate vertex buffer')
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer)
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW)

  const posLoc = gl.getAttribLocation(program, 'a_pos')
  gl.enableVertexAttribArray(posLoc)
  gl.vertexAttribPointer(posLoc, 2, gl.FLOAT, false, 0, 0)

  const state: CachedProgramState = {
    gl,
    program,
    mode,
    buffer,
    uniforms: {
      res: gl.getUniformLocation(program, 'u_res'),
      time: gl.getUniformLocation(program, 'u_time'),
      scale: gl.getUniformLocation(program, 'u_scale'),
      warp: gl.getUniformLocation(program, 'u_warp'),
      swirl: gl.getUniformLocation(program, 'u_swirl'),
      dir: gl.getUniformLocation(program, 'u_dir'),
      c0: gl.getUniformLocation(program, 'u_c0'),
      c1: gl.getUniformLocation(program, 'u_c1'),
      c2: gl.getUniformLocation(program, 'u_c2'),
      c3: gl.getUniformLocation(program, 'u_c3'),
    },
  }
  glCache.set(canvas, state)
  return state
}

function renderWebGlMode(
  canvas: HTMLCanvasElement,
  mode: 'flow' | 'sky' | 'aurora',
  hexes: string[],
  params: AmbientFieldParams,
  t: number,
): boolean {
  if (glBroken.has(canvas) || !isWebGlAvailable()) return false
  try {
    const state = getOrCreateGlProgram(canvas, mode)
    const { gl, program, uniforms, buffer } = state

    const ordered =
      mode === 'sky'
        ? sortHexesByLuminance(hexes, true)
        : mode === 'aurora'
          ? sortHexesByLuminance(hexes, false)
          : normalizeStops(hexes)

    const vecs = ordered.map(hexVec01)

    gl.viewport(0, 0, canvas.width, canvas.height)
    gl.useProgram(program)
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer)

    const posLoc = gl.getAttribLocation(program, 'a_pos')
    gl.enableVertexAttribArray(posLoc)
    gl.vertexAttribPointer(posLoc, 2, gl.FLOAT, false, 0, 0)

    if (uniforms.res) gl.uniform2f(uniforms.res, canvas.width, canvas.height)
    if (uniforms.time) gl.uniform1f(uniforms.time, t)
    if (uniforms.scale) gl.uniform1f(uniforms.scale, clamp01(params.scale / 100))
    if (uniforms.warp) gl.uniform1f(uniforms.warp, clamp01(params.distortion / 100))
    if (uniforms.swirl) gl.uniform1f(uniforms.swirl, clamp01(params.swirl / 100))
    if (uniforms.dir) gl.uniform1f(uniforms.dir, params.dir ?? 0)

    if (uniforms.c0) gl.uniform3f(uniforms.c0, vecs[0][0], vecs[0][1], vecs[0][2])
    if (uniforms.c1) gl.uniform3f(uniforms.c1, vecs[1][0], vecs[1][1], vecs[1][2])
    if (uniforms.c2) gl.uniform3f(uniforms.c2, vecs[2][0], vecs[2][1], vecs[2][2])
    if (uniforms.c3) gl.uniform3f(uniforms.c3, vecs[3][0], vecs[3][1], vecs[3][2])

    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4)
    return true
  } catch (err) {
    glBroken.add(canvas)
    console.warn(`[ambientCanvas:${mode}] WebGL unavailable, falling back to CPU:`, err)
    return false
  }
}

export function renderFlow(
  canvas: HTMLCanvasElement,
  hexes: string[],
  params: AmbientFieldParams = FLOW_DEFAULTS,
  t = AMBIENT_INIT_PHASE,
  fast = false,
): void {
  if (renderWebGlMode(canvas, 'flow', hexes, params, t)) return
  const ctx = canvas.getContext('2d')
  if (ctx) renderFlowCpu(ctx, canvas.width, canvas.height, hexes, params, t, fast)
}

export function renderSky(
  canvas: HTMLCanvasElement,
  hexes: string[],
  params: AmbientFieldParams = SKY_DEFAULTS,
  t = AMBIENT_INIT_PHASE,
  fast = false,
): void {
  if (renderWebGlMode(canvas, 'sky', hexes, params, t)) return
  const ctx = canvas.getContext('2d')
  if (ctx) renderSkyCpu(ctx, canvas.width, canvas.height, hexes, params, t, fast)
}

export function renderAurora(
  canvas: HTMLCanvasElement,
  hexes: string[],
  params: AmbientFieldParams = AURORA_DEFAULTS,
  t = AMBIENT_INIT_PHASE,
  fast = false,
): void {
  if (renderWebGlMode(canvas, 'aurora', hexes, params, t)) return
  const ctx = canvas.getContext('2d')
  if (ctx) renderAuroraCpu(ctx, canvas.width, canvas.height, hexes, params, t, fast)
}

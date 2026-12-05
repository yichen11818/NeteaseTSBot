import type { PlayerSkinStop, SkinMode } from '../playerSkin'
import { hexToOklab, oklabToHex, pickReadableInk, rgbToOklab } from './ambientCanvas'

export interface ExtractedCoverPalette {
  stops: PlayerSkinStop[]
  lightText: boolean
  ink: string
  plate: string
}

interface ColorBucket {
  count: number
  sumL: number
  sumA: number
  sumB: number
}

interface Centroid {
  L: number
  a: number
  b: number
  chroma: number
  score: number
}

const SAMPLE_DIM = 36
const MAX_CACHE_ENTRIES = 64
const paletteCache = new Map<string, ExtractedCoverPalette | null>()

function clamp(v: number, min: number, max: number): number {
  return v < min ? min : v > max ? max : v
}

function oklabDist(x: [number, number, number], y: [number, number, number]): number {
  const dl = x[0] - y[0]
  const da = x[1] - y[1]
  const db = x[2] - y[2]
  return Math.sqrt(dl * dl + da * da + db * db)
}

function withLightness(lab: [number, number, number], targetL: number, chromaScale = 1, minChroma = 0): [number, number, number] {
  const chroma = Math.hypot(lab[1], lab[2])
  let nextA = lab[1] * chromaScale
  let nextB = lab[2] * chromaScale
  const nextChroma = Math.hypot(nextA, nextB)
  if (minChroma > 0 && chroma > 0.015 && nextChroma < minChroma) {
    const boost = minChroma / nextChroma
    nextA *= boost
    nextB *= boost
  }
  // Gently tame chroma near extreme black/white so sRGB gamut stays clean.
  const lClamped = clamp(targetL, 0.12, 0.96)
  const gamutCap = lClamped > 0.88 ? 0.11 : lClamped < 0.24 ? 0.10 : 0.22
  const curC = Math.hypot(nextA, nextB)
  if (curC > gamutCap) {
    const shrink = gamutCap / curC
    nextA *= shrink
    nextB *= shrink
  }
  return [lClamped, nextA, nextB]
}

/**
 * Deterministically extracts a 4-stop palette from RGBA pixel data, quantized in OKLab
 * and adapted to the active ambient canvas mode (`flow`, `sky`, `aurora`, or `mesh`).
 */
export function extractPaletteFromPixels(
  rgba: ArrayLike<number>,
  width: number,
  height: number,
  mode: SkinMode,
): ExtractedCoverPalette | null {
  const pixelCount = Math.min(Math.floor(rgba.length / 4), Math.max(0, width * height))
  if (pixelCount <= 0) return null

  const buckets = new Map<string, ColorBucket>()
  let validPixels = 0

  for (let i = 0; i < pixelCount; i++) {
    const off = i * 4
    const alpha = rgba[off + 3] ?? 0
    if (alpha < 180) continue
    validPixels++

    const [L, a, b] = rgbToOklab(rgba[off] ?? 0, rgba[off + 1] ?? 0, rgba[off + 2] ?? 0)
    const chroma = Math.hypot(a, b)
    const lBand = L < 0.38 ? 0 : L < 0.68 ? 1 : 2
    const key =
      chroma < 0.028
        ? `N:${lBand}`
        : `H:${Math.floor(((Math.atan2(b, a) + Math.PI) / (Math.PI * 2)) * 12) % 12}:${lBand}`

    const cur = buckets.get(key)
    if (cur) {
      cur.count++
      cur.sumL += L
      cur.sumA += a
      cur.sumB += b
    } else {
      buckets.set(key, { count: 1, sumL: L, sumA: a, sumB: b })
    }
  }

  if (validPixels < 8 || buckets.size === 0) return null

  const centroids: Centroid[] = []
  for (const bucket of buckets.values()) {
    const L = bucket.sumL / bucket.count
    const a = bucket.sumA / bucket.count
    const b = bucket.sumB / bucket.count
    const chroma = Math.hypot(a, b)
    // Favor saturated accent regions alongside substantial background masses.
    const score = Math.sqrt(bucket.count) * (0.45 + chroma * 4.5)
    centroids.push({ L, a, b, chroma, score })
  }
  centroids.sort((left, right) => right.score - left.score)

  const picked: Centroid[] = []
  for (const minDist of [0.14, 0.08, 0.03, 0]) {
    for (const candidate of centroids) {
      if (picked.length >= 4) break
      const already = picked.some(
        (existing) => oklabDist([existing.L, existing.a, existing.b], [candidate.L, candidate.a, candidate.b]) < minDist,
      )
      if (!already) picked.push(candidate)
    }
    if (picked.length >= 4) break
  }

  while (picked.length < 4) {
    const seed = picked[picked.length - 1] ?? centroids[0]
    const shift = picked.length % 2 === 0 ? 0.12 : -0.12
    const nextL = clamp(seed.L + shift, 0.16, 0.92)
    picked.push({ L: nextL, a: seed.a * 0.85, b: seed.b * 0.85, chroma: seed.chroma * 0.85, score: seed.score * 0.5 })
  }

  const byVibrance = [...picked].sort((l, r) => r.chroma - l.chroma)
  const byBright = [...picked].sort((l, r) => r.L - l.L)
  const dominant = picked[0]
  const vibrant = byVibrance[0]
  const secondary = byVibrance[1] ?? picked[1]
  const brightest = byBright[0]
  const darkest = byBright[byBright.length - 1]

  if (mode === 'aurora') {
    const s0 = oklabToHex(...withLightness([darkest.L, darkest.a, darkest.b], 0.16, 0.75))
    const s1 = oklabToHex(...withLightness([dominant.L, dominant.a, dominant.b], 0.32, 0.9))
    const s2 = oklabToHex(...withLightness([vibrant.L, vibrant.a, vibrant.b], 0.72, 1.15, 0.11))
    const s3 = oklabToHex(...withLightness([brightest.L, brightest.a, brightest.b], 0.92, 0.75))
    const plate = oklabToHex(...withLightness(hexToOklab(s0), 0.13, 0.65))
    const labels = ['深空', '地平', '极光', '辉光']
    const hexes = [s0, s1, s2, s3]
    return {
      stops: hexes.map((hex, i) => ({ name: labels[i], hex })),
      lightText: true,
      ink: '#FFFFFF',
      plate,
    }
  }

  if (mode === 'sky') {
    const baseHue: [number, number, number] = [dominant.L, dominant.a, dominant.b]
    const accentHue: [number, number, number] = [vibrant.L, vibrant.a, vibrant.b]
    const s0 = oklabToHex(...withLightness(accentHue, 0.95, 0.25))
    const s1 = oklabToHex(...withLightness(baseHue, 0.80, 0.65))
    const s2 = oklabToHex(...withLightness(accentHue, 0.64, 0.85))
    const s3 = oklabToHex(...withLightness(baseHue, 0.48, 0.90))
    const hexes = [s0, s1, s2, s3]
    const readability = pickReadableInk(hexes)
    const labels = ['云冠', '天青', '流云', '苍穹']
    return {
      stops: hexes.map((hex, i) => ({ name: labels[i], hex })),
      ...readability,
    }
  }

  // `flow` & `mesh`: preserve true cover colors in [highlight, vibrant, secondary, base].
  const rawFour: Array<[number, number, number]> = [
    [brightest.L, brightest.a, brightest.b],
    [vibrant.L, vibrant.a, vibrant.b],
    [secondary.L, secondary.a, secondary.b],
    [darkest.L, darkest.a, darkest.b],
  ]

  // Lift slightly only if every extracted tone is nearly pitch-black so waves remain visible.
  const meanL = rawFour.reduce((s, c) => s + c[0], 0) / 4
  const hexes = rawFour.map((lab, idx) => {
    if (meanL < 0.22 && idx === 0) {
      return oklabToHex(...withLightness(lab, 0.42, 1.15))
    }
    if (meanL < 0.22 && idx === 1) {
      return oklabToHex(...withLightness(lab, 0.34, 1.15))
    }
    return oklabToHex(clamp(lab[0], 0.1, 0.96), lab[1], lab[2])
  })

  const readability = pickReadableInk(hexes)
  const labels = ['高光', '主色', '点缀', '衬底']
  return {
    stops: hexes.map((hex, i) => ({ name: labels[i], hex })),
    ...readability,
  }
}

function setCachedPalette(key: string, value: ExtractedCoverPalette | null): void {
  if (paletteCache.size >= MAX_CACHE_ENTRIES) {
    const oldest = paletteCache.keys().next().value
    if (oldest !== undefined) paletteCache.delete(oldest)
  }
  paletteCache.set(key, value)
}

export async function extractCoverPalette(
  url: string,
  mode: SkinMode,
): Promise<ExtractedCoverPalette | null> {
  const cleanUrl = url.trim()
  if (!cleanUrl || typeof document === 'undefined' || typeof Image === 'undefined') {
    return null
  }

  const cacheKey = `${mode}|${cleanUrl}`
  if (paletteCache.has(cacheKey)) {
    return paletteCache.get(cacheKey) ?? null
  }

  const result = await new Promise<ExtractedCoverPalette | null>((resolve) => {
    const img = new Image()
    let settled = false
    const timer = window.setTimeout(() => {
      if (!settled) {
        settled = true
        resolve(null)
      }
    }, 5000)

    const finish = (palette: ExtractedCoverPalette | null) => {
      if (settled) return
      settled = true
      window.clearTimeout(timer)
      resolve(palette)
    }

    img.crossOrigin = 'anonymous'
    img.referrerPolicy = 'no-referrer'

    img.onload = () => {
      try {
        const canvas = document.createElement('canvas')
        canvas.width = SAMPLE_DIM
        canvas.height = SAMPLE_DIM
        const ctx = canvas.getContext('2d', { willReadFrequently: true })
        if (!ctx) {
          finish(null)
          return
        }
        ctx.drawImage(img, 0, 0, SAMPLE_DIM, SAMPLE_DIM)
        const data = ctx.getImageData(0, 0, SAMPLE_DIM, SAMPLE_DIM).data
        finish(extractPaletteFromPixels(data, SAMPLE_DIM, SAMPLE_DIM, mode))
      } catch {
        // SecurityError when remote host omits CORS headers -> return null cleanly.
        finish(null)
      }
    }

    img.onerror = () => finish(null)
    img.src = cleanUrl
  })

  setCachedPalette(cacheKey, result)
  return result
}

import { describe, expect, it } from 'vitest'
import {
  PLAYER_LAYOUTS,
  PLAYER_SKINS,
  normalizePlayerLayout,
  playerSkinOption,
  resolvePlayerSkin,
} from '../playerSkin'
import {
  AMBIENT_INIT_PHASE,
  AURORA_DEFAULTS,
  AURORA_SPEED,
  FLOW_DEFAULTS,
  FLOW_SPEED,
  SKY_DEFAULTS,
  SKY_SPEED,
  buildBandGradient,
  buildFallbackCssBackground,
  buildMeshCssBackground,
  buildStageBackdrop,
  contrastRatio,
  grainOpacity,
  hexLuminance,
  hexToOklab,
  hexToRgb,
  meshBlurPx,
  meshScale,
  oklabToHex,
  pickReadableInk,
  renderAuroraCpu,
  renderFlowCpu,
  renderSkyCpu,
  rgbToHex,
  sortHexesByLuminance,
} from './ambientCanvas'
import { AMBIENT_PRESETS } from './ambientPresets'
import { extractPaletteFromPixels } from './coverPalette'

function makeMockCanvasCtx() {
  let lastImage: { data: Uint8ClampedArray; width: number; height: number } | null = null
  const ctx = {
    createImageData(width: number, height: number) {
      return { data: new Uint8ClampedArray(width * height * 4), width, height }
    },
    putImageData(img: { data: Uint8ClampedArray; width: number; height: number }) {
      lastImage = img
    },
  } as unknown as CanvasRenderingContext2D
  return {
    ctx,
    getLastImage: () => lastImage,
  }
}

function assertValidNonUniformImage(data: Uint8ClampedArray, width: number, height: number) {
  expect(data.length).toBe(width * height * 4)
  let firstRgb = ''
  let distinctCount = 0
  const seen = new Set<string>()
  for (let i = 0; i < data.length; i += 4) {
    expect(data[i + 3]).toBe(255)
    const key = `${data[i]},${data[i + 1]},${data[i + 2]}`
    if (!firstRgb) firstRgb = key
    seen.add(key)
    if (seen.size > distinctCount) distinctCount = seen.size
  }
  expect(distinctCount).toBeGreaterThan(4)
}

describe('ambientCanvas color, contrast & OKLab math', () => {
  it('converts hex/RGB, computes luminance and WCAG contrast ratio', () => {
    expect(hexToRgb('#EDF3FB')).toEqual([237, 243, 251])
    expect(rgbToHex(237, 243, 251)).toBe('#EDF3FB')
    expect(hexLuminance('#000000')).toBe(0)
    expect(hexLuminance('#FFFFFF')).toBeCloseTo(1, 5)
    expect(contrastRatio('#FFFFFF', '#000000')).toBeCloseTo(21, 3)
  })

  it('round-trips curated preset hex stops through OKLab within +/-1 byte', () => {
    for (const presets of Object.values(AMBIENT_PRESETS)) {
      for (const preset of presets) {
        for (const stop of preset.stops) {
          const orig = hexToRgb(stop.hex)
          const [L, a, b] = hexToOklab(stop.hex)
          const restored = hexToRgb(oklabToHex(L, a, b))
          expect(Math.abs(restored[0] - orig[0])).toBeLessThanOrEqual(1)
          expect(Math.abs(restored[1] - orig[1])).toBeLessThanOrEqual(1)
          expect(Math.abs(restored[2] - orig[2])).toBeLessThanOrEqual(1)
        }
      }
    }
  })

  it('chooses accessible ink and sorts stops by luminance', () => {
    const darkInk = pickReadableInk(['#0D162E', '#1D4B63', '#2E7D6B', '#141B38'])
    expect(darkInk.lightText).toBe(true)
    expect(darkInk.ink).toBe('#FFFFFF')

    const lightInk = pickReadableInk(['#EDF3FB', '#D2E2FA', '#F7D2D9', '#E6E1F7'])
    expect(lightInk.lightText).toBe(false)
    expect(lightInk.ink).toBe('#1F2329')

    const sortedDesc = sortHexesByLuminance(['#101426', '#FFFFFF', '#5AD8E6', '#2A4FD0'], true)
    expect(sortedDesc[0]).toBe('#FFFFFF')
    expect(sortedDesc[3]).toBe('#101426')
  })
})

describe('ambientCanvas CSS & grain builders', () => {
  it('builds Mesh layers, blur/scale math, grain opacity, band gradient, and stage backdrop', () => {
    const stops = ['#F2F6FC', '#C0A4E0', '#F3B8C8', '#9AD1EC']
    const meshBg = buildMeshCssBackground(stops)
    expect(meshBg).toContain('radial-gradient(')
    expect(meshBg).toContain('linear-gradient(142deg, #F2F6FC 0%, #9AD1EC 100%)')

    expect(meshBlurPx(8, false)).toBe(28)
    expect(meshBlurPx(8, true)).toBe(19)
    expect(meshScale(28)).toBeCloseTo(1 + 28 * 0.0065, 6)

    expect(grainOpacity(0)).toBe(0)
    expect(grainOpacity(6)).toBeCloseTo(0.027, 6)
    expect(grainOpacity(200)).toBe(0.45)

    const band = buildBandGradient(stops)
    expect(band).toBe(
      'linear-gradient(90deg in oklab, #F2F6FC 12.5%, #C0A4E0 37.5%, #F3B8C8 62.5%, #9AD1EC 87.5%)',
    )

    expect(buildStageBackdrop(stops, false)).toContain('rgba(255, 255, 255, 0.44)')
    expect(buildStageBackdrop(stops, true)).toContain('rgba(9, 12, 20, 0.56)')
    expect(buildFallbackCssBackground('sky', stops)).toContain('180deg in oklab')
    expect(buildFallbackCssBackground('aurora', stops)).toContain('0deg in oklab')
  })
})

describe('ambientCanvas CPU fallbacks', () => {
  it('renders Flow, Sky, and Aurora CPU modes with opaque non-uniform pixels', () => {
    const { ctx, getLastImage } = makeMockCanvasCtx()

    renderFlowCpu(ctx, 18, 12, ['#EDF3FB', '#3B6FD8', '#F299A8', '#6E63B5'], FLOW_DEFAULTS, AMBIENT_INIT_PHASE, false)
    assertValidNonUniformImage(getLastImage()!.data, 18, 12)

    renderFlowCpu(ctx, 18, 12, ['#EDF3FB', '#3B6FD8', '#F299A8', '#6E63B5'], FLOW_DEFAULTS, AMBIENT_INIT_PHASE, true)
    assertValidNonUniformImage(getLastImage()!.data, 18, 12)

    renderSkyCpu(ctx, 18, 12, ['#F2F8FF', '#A8D4FF', '#5D9FEF', '#2F69C8'], SKY_DEFAULTS, AMBIENT_INIT_PHASE, false)
    assertValidNonUniformImage(getLastImage()!.data, 18, 12)

    renderAuroraCpu(ctx, 18, 12, ['#0D162E', '#1D4B63', '#39D99B', '#DCFCEB'], AURORA_DEFAULTS, AMBIENT_INIT_PHASE, false)
    assertValidNonUniformImage(getLastImage()!.data, 18, 12)
  })
})

describe('PLAYER_SKINS, PLAYER_LAYOUTS & AMBIENT_PRESETS', () => {
  it('ships 5 skins, 5 layouts (with legacy studio migration), and 24 valid original presets', () => {
    expect(PLAYER_SKINS).toHaveLength(5)
    expect(PLAYER_LAYOUTS.map((l) => l.id)).toEqual(['split', 'stage', 'amll', 'vinyl', 'deck'])
    expect(normalizePlayerLayout('studio')).toBe('stage')
    expect(normalizePlayerLayout('vinyl')).toBe('vinyl')
    expect(normalizePlayerLayout('unknown')).toBe('split')

    const seenIds = new Set<string>()
    const hexPattern = /^#[0-9A-F]{6}$/
    for (const mode of ['flow', 'sky', 'aurora', 'mesh'] as const) {
      expect(AMBIENT_PRESETS[mode]).toHaveLength(6)
      for (const preset of AMBIENT_PRESETS[mode]) {
        expect(seenIds.has(preset.id)).toBe(false)
        seenIds.add(preset.id)
        expect(preset.stops).toHaveLength(4)
        for (const stop of preset.stops) {
          expect(stop.hex).toMatch(hexPattern)
        }
      }
    }

    expect(playerSkinOption('flow').speed).toBe(FLOW_SPEED)
    expect(playerSkinOption('sky').speed).toBe(SKY_SPEED)
    expect(playerSkinOption('aurora').speed).toBe(AURORA_SPEED)
    for (const skinId of ['flow', 'sky', 'aurora', 'mesh'] as const) {
      const base = playerSkinOption(skinId)
      const resolved = resolvePlayerSkin(skinId)
      expect(resolved.stops).toEqual(base.stops)
      expect(resolved.params).toEqual(base.params)
    }
  })
})

describe('coverPalette pixel extractor', () => {
  it('returns null for transparent buffers and extracts vibrant cover colors safely', () => {
    const empty = new Uint8ClampedArray(16 * 16 * 4)
    expect(extractPaletteFromPixels(empty, 16, 16, 'flow')).toBeNull()

    // Synthetic dark night sky with magenta, gold, and cyan firework clusters.
    const w = 16
    const h = 16
    const rgba = new Uint8ClampedArray(w * h * 4)
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const idx = (y * w + x) * 4
        let r = 14
        let g = 18
        let b = 34
        if (x < 6 && y < 6) {
          r = 236
          g = 72
          b = 153
        } else if (x >= 6 && x < 12 && y >= 4 && y < 10) {
          r = 250
          g = 190
          b = 65
        } else if (x >= 10 && y >= 10) {
          r = 56
          g = 212
          b = 232
        }
        rgba[idx] = r
        rgba[idx + 1] = g
        rgba[idx + 2] = b
        rgba[idx + 3] = 255
      }
    }

    const flowPalette = extractPaletteFromPixels(rgba, w, h, 'flow')
    expect(flowPalette).not.toBeNull()
    expect(flowPalette!.stops).toHaveLength(4)
    for (const stop of flowPalette!.stops) {
      expect(stop.hex).toMatch(/^#[0-9A-F]{6}$/)
    }

    const auroraPalette = extractPaletteFromPixels(rgba, w, h, 'aurora')
    expect(auroraPalette).not.toBeNull()
    expect(auroraPalette!.lightText).toBe(true)
    expect(auroraPalette!.ink).toBe('#FFFFFF')

    // Monochrome bright white cover must still resolve 4 valid hex stops cleanly.
    const mono = new Uint8ClampedArray(16 * 16 * 4)
    for (let i = 0; i < mono.length; i += 4) {
      mono[i] = 240
      mono[i + 1] = 240
      mono[i + 2] = 240
      mono[i + 3] = 255
    }
    const skyMono = extractPaletteFromPixels(mono, 16, 16, 'sky')
    expect(skyMono).not.toBeNull()
    expect(skyMono!.stops).toHaveLength(4)
  })
})

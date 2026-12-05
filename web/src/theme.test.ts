import { describe, expect, it } from 'vitest'
import { THEMES, type ThemeId } from './theme'

const HEX_COLOR_RE = /^#[0-9a-f]{6}$/i

const FORBIDDEN_REFS = [
  /iridescent cloud/i,
  /peach glow/i,
  /electric tide/i,
  /midnight bloom/i,
  /emerald 预设/i,
  /\borchid\b/i,
  /\bsunset\b/i,
  /来自\s+[A-Z]/,
]

function relativeLuminance(hex: string): number {
  const clean = hex.slice(1)
  const channels = [0, 2, 4].map((offset) => {
    const v = parseInt(clean.slice(offset, offset + 2), 16) / 255
    return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]
}

function contrastRatio(a: string, b: string): number {
  const lumA = relativeLuminance(a)
  const lumB = relativeLuminance(b)
  return (Math.max(lumA, lumB) + 0.05) / (Math.min(lumA, lumB) + 0.05)
}

describe('THEMES catalog and WCAG contrast', () => {
  it('contains all 16 unique theme IDs evenly split between light and dark', () => {
    const expected: ThemeId[] = [
      'light',
      'dark',
      'forest',
      'midnight',
      'lotus',
      'ember',
      'indigo',
      'harbor',
      'sakura',
      'opal',
      'emerald',
      'peach',
      'tide',
      'orchid',
      'sunset',
      'bloom',
    ]
    expect(THEMES.map((theme) => theme.id)).toEqual(expected)
    expect(new Set(THEMES.map((theme) => theme.id)).size).toBe(16)
    expect(THEMES.filter((theme) => !theme.darkChrome)).toHaveLength(8)
    expect(THEMES.filter((theme) => theme.darkChrome)).toHaveLength(8)
  })

  it('uses valid 6-digit hex values and original Chinese descriptions', () => {
    for (const theme of THEMES) {
      for (const swatch of theme.swatches) {
        expect(swatch, `${theme.id} swatch`).toMatch(HEX_COLOR_RE)
      }
      for (const [token, value] of Object.entries(theme.vars)) {
        expect(value, `${theme.id}.${token}`).toMatch(HEX_COLOR_RE)
      }
      for (const pattern of FORBIDDEN_REFS) {
        expect(theme.name, `${theme.id} name`).not.toMatch(pattern)
        expect(theme.summary, `${theme.id} summary`).not.toMatch(pattern)
      }
    }
  })

  it('meets WCAG contrast thresholds across every console theme', () => {
    for (const theme of THEMES) {
      const v = theme.vars
      expect(contrastRatio(v.text, v.page), `${theme.id} text/page`).toBeGreaterThanOrEqual(10)
      expect(contrastRatio(v.text, v.panel), `${theme.id} text/panel`).toBeGreaterThanOrEqual(10)
      expect(contrastRatio(v.muted, v.page), `${theme.id} muted/page`).toBeGreaterThanOrEqual(4.5)
      expect(contrastRatio(v.muted, v.panel), `${theme.id} muted/panel`).toBeGreaterThanOrEqual(4.5)
      expect(contrastRatio(v.accent, v.accentInk), `${theme.id} accent/accentInk`).toBeGreaterThanOrEqual(4.5)
      expect(contrastRatio(v.accentStrong, v.accentInk), `${theme.id} accentStrong/accentInk`).toBeGreaterThanOrEqual(4.5)
      expect(contrastRatio(v.accent, v.panel), `${theme.id} accent/panel`).toBeGreaterThanOrEqual(4.5)
      expect(contrastRatio(v.text, v.accentSoft), `${theme.id} text/accentSoft`).toBeGreaterThanOrEqual(10)
      expect(contrastRatio(v.accent, v.accentSoft), `${theme.id} accent/accentSoft`).toBeGreaterThanOrEqual(4.3)
    }
  })
})

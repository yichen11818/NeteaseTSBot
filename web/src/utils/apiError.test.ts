import { readdirSync, readFileSync } from 'node:fs'
import { join, relative } from 'node:path'
import { describe, expect, it } from 'vitest'
import { parseApiErrorMessage } from './apiError'

function walkFiles(dir: string): string[] {
  const out: string[] = []
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const full = join(dir, entry.name)
    if (entry.isDirectory()) {
      out.push(...walkFiles(full))
    } else if (entry.isFile() && /\.(ts|vue)$/.test(entry.name)) {
      out.push(full)
    }
  }
  return out
}

describe('parseApiErrorMessage', () => {
  it('extracts JSON detail, validation fields, and HTML proxy errors', () => {
    expect(parseApiErrorMessage(400, JSON.stringify({ detail: '无效备份包' }))).toBe('无效备份包')
    expect(parseApiErrorMessage(422, JSON.stringify({ detail: { fields: { port: '必须是整数' } } }))).toBe(
      'port: 必须是整数',
    )
    expect(parseApiErrorMessage(413, '<html><body>413 Request Entity Too Large</body></html>')).toContain('413')
    expect(parseApiErrorMessage(502, '<!doctype html><html>502 Bad Gateway</html>')).toContain('502')
  })

  it('keeps non-api UI modules free of direct demo/api or non-core api.ts imports for embedded hosts (WebSpeak)', () => {
    const srcRoot = join(__dirname, '..')
    const offenders: string[] = []
    for (const file of walkFiles(srcRoot)) {
      const rel = relative(srcRoot, file).replace(/\\/g, '/')
      if (rel === 'api.ts' || rel.startsWith('demo/') || rel.endsWith('.test.ts')) {
        continue
      }
      const content = readFileSync(file, 'utf-8')
      if (/from\s+['"][^'"]*demo\/api['"]|import\(['"][^'"]*demo\/api['"]\)/.test(content)) {
        offenders.push(`${rel}: direct demo/api import`)
      }
      if (/import\s*\{[^}]*\bparseApiErrorMessage\b[^}]*\}\s*from\s*['"]\.\.?\/api['"]/.test(content)) {
        offenders.push(`${rel}: imports parseApiErrorMessage from api.ts instead of utils/apiError`)
      }
    }
    expect(offenders).toEqual([])
  })
})

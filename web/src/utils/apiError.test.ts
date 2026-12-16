import { describe, expect, it } from 'vitest'
import { createApiError, extractApiErrorFields, parseApiErrorMessage } from './apiError'

describe('parseApiErrorMessage', () => {
  it('extracts JSON detail, validation fields, nested errors, and HTML proxy errors', () => {
    expect(parseApiErrorMessage(400, JSON.stringify({ detail: '无效备份包' }))).toBe('无效备份包')
    expect(parseApiErrorMessage(422, JSON.stringify({ detail: { fields: { port: '必须是整数' } } }))).toBe(
      'port: 必须是整数',
    )
    expect(parseApiErrorMessage(500, JSON.stringify({ error: { message: 'proxy rejected' } }))).toBe('proxy rejected')
    expect(parseApiErrorMessage(413, '<html><body>413 Request Entity Too Large</body></html>')).toContain('413')
    expect(parseApiErrorMessage(502, '<!doctype html><html>502 Bad Gateway</html>')).toContain('502')
    expect(parseApiErrorMessage(504, '<html>504 Gateway Timeout</html>')).toContain('504')
    expect(parseApiErrorMessage(403, '403: forbidden')).toBe('forbidden')
  })

  it('attaches HTTP status and per-field validation errors via createApiError', () => {
    const raw = JSON.stringify({
      detail: { fields: { 'voice.ts3_port': '必须是整数', 'backend.levels_thresholds': '必须是合法的 JSON 对象' } },
    })
    expect(extractApiErrorFields(raw)).toEqual({
      'voice.ts3_port': '必须是整数',
      'backend.levels_thresholds': '必须是合法的 JSON 对象',
    })
    const err = createApiError(422, raw)
    expect(err).toBeInstanceOf(Error)
    expect(err.status).toBe(422)
    expect(err.fields).toEqual({
      'voice.ts3_port': '必须是整数',
      'backend.levels_thresholds': '必须是合法的 JSON 对象',
    })
    expect(err.message).toContain('voice.ts3_port: 必须是整数')
  })
})

import { describe, expect, it } from 'vitest'
import { keepAfterPlayChecked, keepAfterPlayDisabled } from './keepAfterPlay'

describe('keep after play policy', () => {
  it('forces checked and disabled in single-loop mode', () => {
    expect(keepAfterPlayChecked('one', false)).toBe(true)
    expect(keepAfterPlayDisabled('one')).toBe(true)
  })

  it('uses the stored value in other modes', () => {
    expect(keepAfterPlayChecked('none', false)).toBe(false)
    expect(keepAfterPlayChecked('all', true)).toBe(true)
    expect(keepAfterPlayDisabled('none')).toBe(false)
    expect(keepAfterPlayDisabled('all')).toBe(false)
  })
})

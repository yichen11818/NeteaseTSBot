import { describe, expect, it } from 'vitest'
import { hasTimedWords, synthesizeDemoWords, wordSweepProgress } from './lyricsWord'
import { demoRequest } from '../demo/api'

describe('YRC word-by-word lyrics helpers', () => {
  it('computes normalized word progress for past, active, and upcoming lines', () => {
    const word = { start: 10.0, duration: 2.0, text: '风' }
    expect(wordSweepProgress(word, 0, 'past')).toBe(1)
    expect(wordSweepProgress(word, 99, 'upcoming')).toBe(0)
    expect(wordSweepProgress(word, 9.5, 'active')).toBe(0)
    expect(wordSweepProgress(word, 11.0, 'active')).toBeCloseTo(0.5, 4)
    expect(wordSweepProgress(word, 12.5, 'active')).toBe(1)
    expect(wordSweepProgress({ start: 5.0, duration: 0, text: '!' }, 5.0, 'active')).toBe(1)
  })

  it('detects timed words and synthesizes demo word tokens', () => {
    expect(hasTimedWords({ time: 0, text: 'plain' })).toBe(false)
    const words = synthesizeDemoWords('晴天 Hello world', 1.0, 3.0)
    expect(words.length).toBeGreaterThanOrEqual(4)
    expect(words.map((w) => w.text).join('')).toBe('晴天 Hello world')
    expect(hasTimedWords({ time: 1.0, text: '晴天 Hello world', words })).toBe(true)
  })

  it('exposes enhanced NetEase endpoints and word-timed lyrics in Demo API', () => {
    const toplist = demoRequest('/netease/toplist') as { list: Array<{ id: string; name: string }> }
    expect(toplist.list.length).toBeGreaterThan(0)

    const daily = demoRequest('/netease/recommend/songs') as { requires_login: boolean; songs: unknown[] }
    expect(daily.requires_login).toBe(false)
    expect(daily.songs.length).toBeGreaterThan(0)

    const fm = demoRequest('/netease/personal-fm') as { requires_login: boolean; songs: unknown[] }
    expect(fm.requires_login).toBe(false)
    expect(fm.songs.length).toBeGreaterThan(0)

    const lyrics = demoRequest('/lyrics/1') as { lyrics: Array<{ words?: unknown[] }> }
    expect(lyrics.lyrics.length).toBeGreaterThan(0)
    expect(lyrics.lyrics.some((line) => Array.isArray(line.words) && line.words.length > 0)).toBe(true)
  })
})

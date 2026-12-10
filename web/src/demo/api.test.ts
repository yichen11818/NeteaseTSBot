import { beforeEach, describe, expect, it, vi } from 'vitest'
import { demoRequest, resetDemo } from './api'
import snapshot from './snapshot.json'

const get = (path: string): any => demoRequest(path)
const send = (path: string, body: unknown = {}, method = 'POST'): any =>
  demoRequest(path, { method, body: JSON.stringify(body) })

beforeEach(() => {
  vi.useRealTimers()
  resetDemo()
})

describe('offline demo behavior', () => {
  it('searches real snapshot tracks and updates the queue without a network request', () => {
    const fetch = vi.fn(() => {
      throw new Error('network forbidden')
    })
    vi.stubGlobal('fetch', fetch)
    try {
      const target = snapshot.songs[snapshot.songs.length - 1]
      const songs = get(`/search?keywords=${encodeURIComponent(target.name)}`).raw.result.songs
      const exact = songs.find((item: any) => item.id === target.id)
      expect(exact).toBeDefined()

      const initialLen = get('/queue').length
      const added = send('/queue/netease', { track_id: String(target.id), play_now: true })
      expect(get('/voice/status').now_playing_title).toBe(target.name)
      expect(get('/voice/status').track_id).toBe(added.id)
      expect(get('/queue').find((item: any) => item.id === added.id).duration).toBe(target.durationSec)
      expect(get('/voice/status').duration).toBe(target.durationSec)
      expect(get('/queue')).toHaveLength(initialLen + 1)
      expect(fetch).not.toHaveBeenCalled()
    } finally {
      vi.unstubAllGlobals()
    }
  })

  it('keeps playback position paused and resumes the simulated clock', () => {
    vi.useFakeTimers()
    send('/voice/play')
    vi.advanceTimersByTime(3000)
    expect(get('/voice/status').current_time).toBe(27)
    send('/voice/pause')
    vi.advanceTimersByTime(3000)
    expect(get('/voice/status').current_time).toBe(27)
    send('/voice/seek', { time: 50 })
    send('/voice/play')
    vi.advanceTimersByTime(1000)
    expect(get('/voice/status').current_time).toBe(51)
  })

  it('handles reordering, removing the current item and clearing the queue', () => {
    const ids = get('/queue').map((item: any) => item.id) as number[]
    const reversed = [...ids].reverse()
    send('/queue/reorder', { track_ids: reversed })
    expect(get('/queue').map((item: any) => item.id)).toEqual(reversed)
    expect(() => send('/queue/reorder', { track_ids: [ids[0], ids[0], ids[1]] })).toThrow('无效')
    send('/queue/1', {}, 'DELETE')
    expect(get('/voice/status').track_id).toBe(reversed[0])
    send('/queue', {}, 'DELETE')
    expect(get('/queue')).toEqual([])
    expect(get('/voice/status').state).toBe('idle')
  })

  it('serves real timed lyrics in seconds for queued tracks and switches with queue changes', () => {
    const status = get('/voice/status')
    const firstLyrics = get(`/lyrics/${status.track_id}`).lyrics as Array<{ time: number; text: string }>
    expect(firstLyrics.length).toBeGreaterThanOrEqual(8)
    for (let i = 1; i < firstLyrics.length; i++) {
      expect(firstLyrics[i].time).toBeGreaterThanOrEqual(firstLyrics[i - 1].time)
    }
    expect(Math.max(...firstLyrics.map((ln) => ln.time))).toBeLessThanOrEqual(status.duration + 15)

    send('/queue/2/play')
    const nextStatus = get('/voice/status')
    const secondLyrics = get(`/lyrics/${nextStatus.track_id}`).lyrics as Array<{ time: number; text: string }>
    expect(secondLyrics.length).toBeGreaterThanOrEqual(8)
    expect(secondLyrics).not.toEqual(firstLyrics)

    expect(get('/netease/playlist/top').playlists.length).toBeGreaterThanOrEqual(4)
    expect(get('/netease/search/hot').result.hots.length).toBeGreaterThanOrEqual(5)
  })

  it('returns independent response data and resets changed state', () => {
    get('/queue')[0].title = 'mutated'
    expect(get('/queue')[0].title).not.toBe('mutated')
    send('/admin/settings', { values: { 'voice.ts3_host': 'changed.example' }, apply: false }, 'PUT')
    expect(get('/admin/settings').apply_pending).toBe(true)
    resetDemo()
    expect(get('/admin/settings').fields.find((field: any) => field.key === 'voice.ts3_host').value).toBe('ts.example.com')
  })

  it('rejects real credentials, uploads and unknown routes instead of falling through to fetch', () => {
    expect(() => send('/admin/cookie', { cookie: 'do-not-send' })).toThrow('演示模式')
    expect(() => send('/auth/login', { password: 'do-not-send' })).toThrow('演示模式')
    expect(() => send('/admin/settings', { values: { 'voice.ts3_server_password': 'secret' } }, 'PUT')).toThrow('凭据')
    expect(() => send('/admin/settings', { values: { constructor: 'invalid' } }, 'PUT')).toThrow('凭据')
    expect(() => send('/admin/assets/web-app-icon', {}, 'PUT')).toThrow('演示模式')
    expect(() => send('/upload/media', {}, 'POST')).toThrow('演示模式')
    expect(() => get('/unknown')).toThrow('演示模式')
  })

  it('supports demo saved queues, kugou search, feature flags, and qq managed status', () => {
    const features = get('/features')
    expect(features.saved_queues_enabled).toBe(true)
    expect(features.kugou_enabled).toBe(true)
    expect(features.qqmusic_configured).toBe(true)
    expect(get('/config/public').features.qqmusic_configured).toBe(true)

    const saved = send('/saved-queues', { name: 'Demo Mix' })
    expect(saved.ok).toBe(true)
    const list = get('/saved-queues').items
    expect(list.some((item: any) => item.name === 'Demo Mix')).toBe(true)
    const targetId = list.find((item: any) => item.name === 'Demo Mix').id
    const loaded = send(`/saved-queues/${targetId}/load`, { mode: 'append' })
    expect(loaded.ok).toBe(true)

    const kg = get('/kugou/search?keywords=')
    expect(kg.songs.length).toBeGreaterThan(0)
    const kgPlaylists = get('/kugou/playlists').playlists
    expect(kgPlaylists.length).toBeGreaterThan(0)
    const kgPlaylistTracks = get(`/kugou/playlist/${encodeURIComponent(kgPlaylists[0].id)}`)
    expect(kgPlaylistTracks.songs.length).toBeGreaterThan(0)
    expect(kgPlaylistTracks.songs[0]).toMatchObject({
      id: expect.any(String),
      name: expect.any(String),
      artist: expect.any(String),
    })
    const qqSt = get('/admin/qqmusic/status')
    expect(qqSt.session?.renewal_status).toBe('scheduled')
  })
})

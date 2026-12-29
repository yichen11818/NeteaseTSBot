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

  it('supports audio fx presets, admin commands editor, and Spotify share resolution in demo mode', () => {
    expect(get('/voice/fx').preset).toBe('none')
    const updatedFx = send('/voice/fx', { preset: 'nightcore', bass_db: 6 }, 'PUT')
    expect(updatedFx).toMatchObject({ ok: true, preset: 'nightcore', bass_db: 6 })
    expect(get('/voice/fx').preset).toBe('nightcore')

    const initialCmds = get('/admin/commands')
    expect(initialCmds.discord_prefix).toBe('!')
    expect(initialCmds.commands.length).toBeGreaterThanOrEqual(10)

    const savedCmds = send(
      '/admin/commands',
      {
        prefix: '!,.,/',
        require_prefix: true,
        discord_prefix: '?',
        commands: {
          play: { enabled: true, aliases: ['play', 'music', '点播'] },
          clear: { enabled: false, aliases: ['clear'] },
        },
      },
      'PUT',
    )
    expect(savedCmds.ok).toBe(true)
    expect(savedCmds.restart_required).toEqual(['voice'])
    expect(savedCmds.prefix).toBe('!,.,/')
    expect(savedCmds.require_prefix).toBe(true)
    expect(savedCmds.discord_prefix).toBe('?')
    const playCmd = savedCmds.commands.find((c: any) => c.id === 'play')
    const clearCmd = savedCmds.commands.find((c: any) => c.id === 'clear')
    expect(playCmd.customized).toBe(true)
    expect(playCmd.aliases).toEqual(['play', 'music', '点播'])
    expect(clearCmd.enabled).toBe(false)
    expect(clearCmd.customized).toBe(true)

    const resetCmds = send('/admin/commands', { reset: true }, 'PUT')
    expect(resetCmds.ok).toBe(true)
    expect(resetCmds.restart_required).toEqual(['voice'])
    expect(resetCmds.prefix).toBe('')
    expect(resetCmds.require_prefix).toBe(false)
    expect(resetCmds.discord_prefix).toBe('!')
    expect(resetCmds.commands.every((c: any) => !c.customized && c.enabled)).toBe(true)

    const spTrack = send('/resolve/share', {
      text: 'https://open.spotify.com/intl-zh/track/4cOdK2wGLETKBW3PvgPWqT',
      enqueue: true,
      play_now: true,
    })
    expect(spTrack).toMatchObject({
      matched: true,
      kind: 'song',
      platform: 'spotify',
      id: '4cOdK2wGLETKBW3PvgPWqT',
      enqueued: true,
    })

    const spPlaylist = send('/resolve/share', {
      text: 'https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M',
      enqueue: true,
    })
    expect(spPlaylist).toMatchObject({
      matched: true,
      kind: 'playlist',
      platform: 'spotify',
      id: '37i9dQZF1DXcBWIGoYBM5M',
      enqueued: true,
    })
    expect(spPlaylist.added).toBeGreaterThan(0)

    const spShort = send('/resolve/share', {
      text: 'https://spotify.link/abc123',
      enqueue: false,
    })
    expect(spShort).toMatchObject({
      matched: true,
      kind: 'song',
      platform: 'spotify',
      id: 'abc123',
      enqueued: false,
    })
  })

  it('exposes all new runtime settings and reflects live source toggles in /features', () => {
    const initial = get('/admin/settings')
    const byKey = new Map<string, any>(initial.fields.map((f: any) => [f.key, f]))

    const expectedMeta: Array<[string, string, string, unknown]> = [
      ['voice.ts3_avatar_enabled', 'teamspeak', 'boolean', true],
      ['voice.ts3_dynamic_cover_avatar', 'teamspeak', 'boolean', false],
      ['backend.ts_description_sync_enabled', 'teamspeak', 'boolean', true],
      ['backend.chat_announce_enabled', 'voice_behavior', 'boolean', true],
      ['voice.discord_auto_join_enabled', 'discord', 'boolean', true],
      ['voice.discord_voice_status_enabled', 'discord', 'boolean', true],
      ['backend.netease_enabled', 'music_netease', 'boolean', true],
      ['backend.qqmusic_enabled', 'music_qqmusic', 'boolean', true],
      ['backend.bilibili_enabled', 'music', 'boolean', true],
      ['backend.ytdlp_enabled', 'music_universal', 'boolean', true],
      ['backend.direct_url_enabled', 'music_universal', 'boolean', true],
      ['backend.local_music_enabled', 'music_universal', 'boolean', true],
      ['backend.levels_enabled', 'levels', 'boolean', false],
      ['backend.levels_webquery_url', 'levels', 'url', 'http://127.0.0.1:10080'],
      ['backend.levels_api_key', 'levels', 'secret', ''],
      ['backend.levels_server_id', 'levels', 'integer', 1],
      ['backend.levels_poll_seconds', 'levels', 'integer', 60],
      ['backend.levels_db', 'levels', 'string', './data/levels.db'],
      ['backend.levels_thresholds', 'levels', 'multiline', '{}'],
      ['backend.levels_protected_groups', 'levels', 'string', '6'],
      ['backend.levels_excluded_uids', 'levels', 'string', ''],
      ['backend.levels_afk_channels', 'levels', 'string', ''],
    ]

    for (const [key, group, type, value] of expectedMeta) {
      const field = byKey.get(key)
      expect(field, `missing demo setting ${key}`).toBeDefined()
      expect(field.group, `wrong group for ${key}`).toBe(group)
      expect(field.type, `wrong type for ${key}`).toBe(type)
      expect(field.value, `wrong default value for ${key}`).toBe(value)
      expect(field.label, `missing label for ${key}`).toBeTruthy()
    }
    expect(byKey.get('backend.levels_api_key').sensitive).toBe(true)
    expect(byKey.get('backend.levels_api_key').configured).toBe(false)

    // Non-empty secret values are rejected, while empty values from form drafts are allowed.
    expect(() =>
      send('/admin/settings', { values: { 'backend.levels_api_key': 'top-secret' }, apply: true }, 'PUT'),
    ).toThrow('凭据')

    expect(get('/features')).toMatchObject({
      netease_enabled: true,
      qqmusic_enabled: true,
      bilibili_enabled: true,
      kugou_enabled: true,
      jellyfin_enabled: false,
      ytdlp_enabled: true,
      direct_url_enabled: true,
      local_music_enabled: true,
      upload_media_enabled: false,
      spotify_bridge_enabled: true,
    })

    send(
      '/admin/settings',
      {
        values: {
          'backend.netease_enabled': false,
          'backend.bilibili_enabled': false,
          'backend.ytdlp_enabled': false,
          'backend.direct_url_enabled': false,
          'backend.local_music_enabled': false,
          'backend.spotify_bridge_enabled': false,
          'backend.levels_api_key': '',
        },
        apply: true,
      },
      'PUT',
    )

    expect(get('/features')).toMatchObject({
      netease_enabled: false,
      qqmusic_enabled: true,
      bilibili_enabled: false,
      ytdlp_enabled: false,
      direct_url_enabled: false,
      local_music_enabled: false,
      spotify_bridge_enabled: false,
    })
    expect(get('/config/public').features.netease_enabled).toBe(false)
    expect(
      send('/resolve/share', {
        text: 'https://open.spotify.com/track/4cOdK2wGLETKBW3PvgPWqT',
        enqueue: true,
      }),
    ).toEqual({ matched: false })
  })

  it('supports queue deduplicate and shuffle-order in demo mode', () => {
    const initialQueue = get('/queue')
    expect(initialQueue.length).toBeGreaterThanOrEqual(2)

    const firstSongId = String(initialQueue[0].track_id).replace(/^netease:/, '')
    send('/queue/netease', { track_id: firstSongId, play_now: false })
    send('/queue/netease', { track_id: firstSongId, play_now: false })
    expect(get('/queue').length).toBe(initialQueue.length + 2)

    const dedup = send('/queue/deduplicate')
    expect(dedup).toEqual({
      ok: true,
      removed: 2,
      remaining: initialQueue.length,
    })
    expect(get('/queue')).toHaveLength(initialQueue.length)
    expect(send('/queue/deduplicate')).toEqual({
      ok: true,
      removed: 0,
      remaining: initialQueue.length,
    })

    const beforeIds = get('/queue').map((item: any) => item.id) as number[]
    const shuffled = send('/queue/shuffle-order')
    expect(shuffled).toEqual({ ok: true, count: beforeIds.length })
    const afterIds = get('/queue').map((item: any) => item.id) as number[]
    expect(afterIds).toHaveLength(beforeIds.length)
    expect([...afterIds].sort((a, b) => a - b)).toEqual([...beforeIds].sort((a, b) => a - b))
    expect(afterIds).not.toEqual(beforeIds)
  })

  it('supports sleep timer endpoints, status exposure, and automatic pause on expiry', () => {
    vi.useFakeTimers()
    expect(get('/voice/sleep-timer')).toEqual({
      ok: true,
      active: false,
      mode: 'off',
      remaining_seconds: 0,
      ends_at: null,
    })
    expect(get('/voice/status').sleep_timer).toEqual({
      active: false,
      mode: 'off',
      remaining_seconds: 0,
      ends_at: null,
    })

    send('/voice/play')
    const timerMinutes = send('/voice/sleep-timer', { mode: 'minutes', minutes: 10 }, 'PUT')
    expect(timerMinutes.ok).toBe(true)
    expect(timerMinutes.active).toBe(true)
    expect(timerMinutes.mode).toBe('minutes')
    expect(timerMinutes.remaining_seconds).toBe(600)
    expect(timerMinutes.ends_at).toBeTruthy()
    expect(get('/voice/status').sleep_timer.mode).toBe('minutes')

    vi.advanceTimersByTime(10 * 60_000 + 1000)
    const afterExpiryStatus = get('/voice/status')
    expect(afterExpiryStatus.state).toBe('paused')
    expect(afterExpiryStatus.sleep_timer.active).toBe(false)

    const afterTrack = send('/voice/sleep-timer', { mode: 'after_track' }, 'PUT')
    expect(afterTrack).toMatchObject({ ok: true, active: true, mode: 'after_track', ends_at: null })
    const cleared = send('/voice/sleep-timer', {}, 'DELETE')
    expect(cleared).toEqual({
      ok: true,
      active: false,
      mode: 'off',
      remaining_seconds: 0,
      ends_at: null,
    })
  })

  it('computes live history stats across date ranges and after new plays', () => {
    const stats7 = get('/history/stats?days=7')
    const stats30 = get('/history/stats?days=30')
    const statsAll = get('/history/stats?days=0')

    expect(stats7.days).toBe(7)
    expect(stats30.days).toBe(30)
    expect(statsAll.days).toBe(0)
    expect(statsAll.total_plays).toBeGreaterThanOrEqual(stats30.total_plays)
    expect(stats30.total_plays).toBeGreaterThanOrEqual(stats7.total_plays)
    expect(stats30.unique_tracks).toBeGreaterThan(0)
    expect(stats30.total_duration_seconds).toBeGreaterThan(0)
    expect(stats30.top_tracks.length).toBeGreaterThan(0)
    expect(stats30.top_tracks[0]).toMatchObject({
      track_id: expect.any(String),
      title: expect.any(String),
      artist: expect.any(String),
      source: expect.any(String),
      plays: expect.any(Number),
    })
    expect(stats30.top_requesters.length).toBeGreaterThan(0)
    expect(stats30.source_breakdown.length).toBeGreaterThan(0)
    expect(stats30.hourly_activity).toHaveLength(24)
    expect(stats30.daily_trend.length).toBeGreaterThan(0)

    const prevPlays = stats30.total_plays
    send('/queue/2/play')
    const updatedStats = get('/history/stats?days=30')
    expect(updatedStats.total_plays).toBe(prevPlays + 1)
  })

  it('supports admin cache status, selective clear, clear all, and bot_locale setting', () => {
    const cache = get('/admin/cache')
    expect(cache.total_files).toBe(7)
    expect(cache.total_bytes).toBe(10_485_760 + 5_242_880 + 2_097_152)
    expect(cache.caches.bilibili.files).toBe(4)
    expect(cache.caches.ytdlp.files).toBe(2)
    expect(cache.caches.uploads.files).toBe(1)
    expect(cache.runtime).toMatchObject({
      voice_driver: 'teamspeak',
      voice_connected: true,
      queue_count: get('/queue').length,
      sse_clients: expect.any(Number),
    })

    const clearedBili = send('/admin/cache/clear', { target: 'bilibili' })
    expect(clearedBili.ok).toBe(true)
    expect(clearedBili.cleared_files).toBe(4)
    expect(clearedBili.cleared_bytes).toBe(10_485_760)
    expect(clearedBili.caches.bilibili.files).toBe(0)
    expect(clearedBili.total_files).toBe(3)

    const clearedAll = send('/admin/cache/clear', { target: 'all' })
    expect(clearedAll.ok).toBe(true)
    expect(clearedAll.cleared_files).toBe(3)
    expect(clearedAll.total_files).toBe(0)
    expect(clearedAll.total_bytes).toBe(0)

    const settingsRes = get('/admin/settings')
    const botLocaleField = settingsRes.fields.find((f: any) => f.key === 'backend.bot_locale')
    expect(botLocaleField).toBeDefined()
    expect(botLocaleField.group).toBe('voice_behavior')
    expect(botLocaleField.type).toBe('select')
    expect(botLocaleField.value).toBe('zh-CN')
    expect(botLocaleField.options).toContain('en-US')
    expect(get('/features').bot_locale).toBe('zh-CN')

    send('/admin/settings', { values: { 'backend.bot_locale': 'en-US' }, apply: true }, 'PUT')
    expect(get('/features').bot_locale).toBe('en-US')
    expect(get('/config/public').features.bot_locale).toBe('en-US')
  })

  it('populates every non-custom SettingsView group and supports multi-source demo search', () => {
    const settingsRes = get('/admin/settings')
    const groupsWithFields = new Set(settingsRes.fields.map((f: any) => f.group))
    const requiredGroups = [
      'recovery',
      'teamspeak',
      'voice_behavior',
      'queue_behavior',
      'discord',
      'music_netease',
      'music_qqmusic',
      'music_kugou',
      'music_jellyfin',
      'music_universal',
      'audio',
      'music',
      'web',
      'backend',
      'access',
      'serverquery',
      'levels',
    ]
    for (const group of requiredGroups) {
      expect(groupsWithFields.has(group), `demo settings group "${group}" is empty`).toBe(true)
    }

    const recoveryFields = settingsRes.fields.filter((f: any) => f.group === 'recovery')
    expect(recoveryFields).toHaveLength(7)

    // Multi-source showcase search returns tracks across enabled platforms
    expect(get('/search?keywords=TSBot').raw.result.songs.length).toBeGreaterThan(0)
    expect(get('/qqmusic/search/songs?keywords=TSBot').songs.length).toBeGreaterThan(0)
    expect(get('/kugou/search?keywords=TSBot').songs.length).toBeGreaterThan(0)
    expect(get('/bilibili/search/videos?keywords=TSBot').items.length).toBeGreaterThan(0)
    expect(get('/sources/ytdlp/search?keywords=TSBot').items.length).toBeGreaterThan(0)
    expect(get('/sources/local?q=TSBot').items.length).toBeGreaterThan(0)
    expect(get('/jellyfin/search?keywords=TSBot').songs.length).toBeGreaterThan(0)

    const queuedJf = send('/queue/jellyfin', { item_id: 'jf_demo_1', title: 'JF Song', artist: 'Artist', play_now: false })
    expect(queuedJf.ok).toBe(true)
  })

  it('supports diagnostics report export, 3s test tone, and version check in demo mode', () => {
    const diag = get('/admin/diagnostics')
    expect(diag.ready).toBe(true)
    expect(diag.version).toBeTruthy()
    expect(diag.checks.length).toBeGreaterThanOrEqual(4)

    const report = get('/admin/diagnostics/report')
    expect(report.markdown).toContain('NeteaseTSBot Sanitized Diagnostics Report')

    const tone = send('/admin/diagnostics/test-tone', {})
    expect(tone.ok).toBe(true)
    expect(tone.duration_s).toBe(3)

    const ver = get('/admin/version')
    expect(ver.current_version).toBeTruthy()
    expect(ver.update_available).toBe(false)
    expect(ver.release_notes).toContain('v1.4.8')

    const plSearch = get('/netease/playlist/search?keywords=%E6%97%A5%E8%AF%AD&limit=10&offset=0')
    expect(Array.isArray(plSearch.playlists)).toBe(true)
    expect(plSearch.playlists.length).toBeGreaterThan(0)
    expect(plSearch.total).toBeGreaterThanOrEqual(plSearch.playlists.length)

    const personalPl = get('/netease/playlists')
    expect(personalPl.uid).toBeTruthy()
    expect(Array.isArray(personalPl.created)).toBe(true)
    expect(personalPl.created.length).toBeGreaterThan(0)
    expect(personalPl.created[0].is_liked).toBe(true)
    expect(Array.isArray(personalPl.collected)).toBe(true)
    expect(personalPl.playlist.length).toBe(personalPl.created.length + personalPl.collected.length)

    const settingsPayload = get('/admin/settings')
    const radioEnabled = settingsPayload.fields.find((f: any) => f.key === 'backend.radio_enabled')
    expect(radioEnabled?.value).toBe(false)
    const removePlayed = settingsPayload.fields.find((f: any) => f.key === 'backend.remove_played_from_queue')
    expect(removePlayed?.value).toBe(false)
    expect(get('/features').remove_played_from_queue).toBe(false)

    const radioRes = send('/admin/radio/test', {})
    expect(radioRes.ok).toBe(true)
    expect(radioRes.title).toBeTruthy()

    const exp = get('/api/manager/backup/export?include_secrets=true')
    expect(exp.scope).toBe('multi')
    const insp = send('/api/manager/backup/inspect', { filename: 'demo.zip' })
    expect(insp.valid).toBe(true)
    const rest = send('/api/manager/backup/restore', { filename: 'demo.zip' })
    expect(rest.ok).toBe(true)
  })
})

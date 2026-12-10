import { afterEach, describe, expect, it, vi } from 'vitest'
import { artworkUrl } from './artwork'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
  vi.resetModules()
})

describe('cover URLs', () => {
  it('upgrades Bilibili covers from old results and saved favorites without changing image transforms', () => {
    expect(artworkUrl(' http://i0.hdslb.com/bfs/archive/cover.jpg@320w_200h.webp '))
      .toBe('https://i0.hdslb.com/bfs/archive/cover.jpg@320w_200h.webp')
    expect(artworkUrl('//i2.hdslb.com/bfs/archive/cover.jpg')).toBe('https://i2.hdslb.com/bfs/archive/cover.jpg')
    expect(artworkUrl('https://i1.hdslb.com/bfs/archive/cover.jpg')).toBe('https://i1.hdslb.com/bfs/archive/cover.jpg')
  })

  it('preserves demo assets and other providers', () => {
    for (const url of ['/NeteaseTSBot/demo-cover.svg', 'https://p1.music.126.net/cover.jpg?param=100y100', 'http://example.com/hdslb.com.jpg']) {
      expect(artworkUrl(url)).toBe(url)
    }
    expect(artworkUrl(null)).toBe('')
  })

  it('rewrites relative /api/... cover URLs for multi-server mode and custom VITE_API_BASE', async () => {
    expect(artworkUrl('/api/jellyfin/image/abc?tag=1')).toBe('/api/jellyfin/image/abc?tag=1')

    vi.stubGlobal('window', { location: { pathname: '/s/friends/search' } })
    vi.resetModules()
    const multiServer = await import('./artwork')
    expect(multiServer.artworkUrl('/api/jellyfin/image/abc?tag=1'))
      .toBe('/api/servers/friends/jellyfin/image/abc?tag=1')
    expect(multiServer.artworkUrl('/api/servers/friends/jellyfin/image/abc?tag=1'))
      .toBe('/api/servers/friends/jellyfin/image/abc?tag=1')

    vi.unstubAllGlobals()
    vi.stubEnv('VITE_API_BASE', 'https://bot.example/api')
    vi.resetModules()
    const customBase = await import('./artwork')
    expect(customBase.artworkUrl('/api/jellyfin/image/abc?tag=1'))
      .toBe('https://bot.example/api/jellyfin/image/abc?tag=1')
  })
})

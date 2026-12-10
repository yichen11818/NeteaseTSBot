import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  buildTrackFavoritePayload,
  getFavoriteSongKey,
  getFavoriteSongs,
  isFavoriteSong,
  parseTrackRef,
  toggleFavoriteSong,
} from './favorites'

beforeEach(() => {
  const store = new Map<string, string>()
  vi.stubGlobal('localStorage', {
    getItem: (key: string) => store.get(key) ?? null,
    setItem: (key: string, value: string) => store.set(key, value),
    removeItem: (key: string) => store.delete(key),
  })
})

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('favorites multi-source normalization and backward compatibility', () => {
  it('parses track_id references across Netease, QQ Music, Bilibili, Kugou, and Jellyfin', () => {
    expect(parseTrackRef('netease:1901371647')).toEqual({
      source: 'netease',
      track_id: 'netease:1901371647',
      song_id: '1901371647',
    })
    expect(parseTrackRef('qqmusic:001abcXYZ')).toEqual({
      source: 'qqmusic',
      track_id: 'qqmusic:001abcXYZ',
      song_mid: '001abcXYZ',
    })
    expect(parseTrackRef('bilibili:BV1xx411c7mD?p=2')).toEqual({
      source: 'bilibili',
      track_id: 'bilibili:BV1xx411c7mD',
      video_id: 'BV1xx411c7mD',
    })
    expect(parseTrackRef('kugou:abc123hash|0|0')).toEqual({
      source: 'kugou',
      track_id: 'kugou:abc123hash|0|0',
      song_id: 'abc123hash|0|0',
    })
    expect(parseTrackRef('jellyfin:item-99')).toEqual({
      source: 'jellyfin',
      track_id: 'jellyfin:item-99',
      item_id: 'item-99',
    })
  })

  it('bookmarks queue items using canonical track_id instead of raw SQLite row id', () => {
    const neteasePayload = buildTrackFavoritePayload({
      id: 3,
      track_id: 'netease:1901371647',
      title: 'Netease Track',
      artist: 'Artist A',
      album: 'Album A',
      duration: 210,
    })
    expect(toggleFavoriteSong(neteasePayload)).toBe(true)
    expect(isFavoriteSong(1901371647)).toBe(true)
    expect(isFavoriteSong(3)).toBe(false)

    const qqPayload = buildTrackFavoritePayload({
      id: 4,
      track_id: 'qqmusic:001abcXYZ',
      title: 'QQ Track',
      artist: 'Artist B',
      album: 'Album B',
      duration: 185,
    })
    expect(toggleFavoriteSong(qqPayload)).toBe(true)
    expect(isFavoriteSong({ mid: '001abcXYZ' })).toBe(true)

    const kugouPayload = buildTrackFavoritePayload({
      id: 5,
      track_id: 'kugou:demo99hash|0|0',
      title: 'Kugou Track',
      artist: 'Artist C',
      album: 'Album C',
      duration: 200,
    })
    expect(toggleFavoriteSong(kugouPayload)).toBe(true)
    expect(isFavoriteSong('kugou:demo99hash|0|0')).toBe(true)

    const jellyfinPayload = buildTrackFavoritePayload({
      id: 6,
      track_id: 'jellyfin:jf-item-7',
      title: 'Jellyfin Track',
      artist: 'Artist D',
      album: 'Album D',
      artwork: '/api/jellyfin/image/jf-item-7?tag=1',
      duration: 240,
    })
    expect(toggleFavoriteSong(jellyfinPayload)).toBe(true)
    expect(isFavoriteSong('jellyfin:jf-item-7')).toBe(true)

    const saved = getFavoriteSongs()
    expect(saved).toHaveLength(4)

    const neteaseSaved = saved.find((s) => s.source === 'netease')!
    expect(neteaseSaved.id).toBe(1901371647)
    expect(neteaseSaved.song_id).toBe('1901371647')

    const qqSaved = saved.find((s) => s.source === 'qqmusic')!
    expect(qqSaved.song_mid).toBe('001abcXYZ')
    expect(qqSaved.artist).toBe('Artist B')
    expect(qqSaved.album).toBe('Album B')

    const kugouSaved = saved.find((s) => s.source === 'kugou')!
    expect(kugouSaved.song_id).toBe('demo99hash|0|0')

    const jellyfinSaved = saved.find((s) => s.source === 'jellyfin')!
    expect(jellyfinSaved.item_id).toBe('jf-item-7')
    expect(jellyfinSaved.artwork_url).toBe('/api/jellyfin/image/jf-item-7?tag=1')
  })

  it('stays backward-compatible with legacy localStorage favorites', () => {
    localStorage.setItem(
      'tsbot:fav:songs',
      JSON.stringify([
        {
          id: 5201314,
          name: 'Legacy Netease Song',
          ar: [{ name: 'Legacy Artist' }],
          al: { name: 'Legacy Album', picUrl: 'https://p1.music.126.net/a.jpg' },
          dt: 215000,
          _fav_at: 1700000000000,
        },
      ]),
    )
    const loaded = getFavoriteSongs()
    expect(loaded).toHaveLength(1)
    expect(loaded[0]).toMatchObject({
      id: 5201314,
      source: 'netease',
      track_id: 'netease:5201314',
      song_id: '5201314',
      name: 'Legacy Netease Song',
      artist: 'Legacy Artist',
      album: 'Legacy Album',
      _fav_at: 1700000000000,
    })
    expect(getFavoriteSongKey(loaded[0])).toBe('netease:5201314')
    expect(isFavoriteSong(5201314)).toBe(true)
  })
})

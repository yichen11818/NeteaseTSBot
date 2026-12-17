import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  buildFavoritePlaylistRoute,
  buildTrackFavoritePayload,
  getFavoritePlaylistKey,
  getFavoritePlaylists,
  getFavoriteSongKey,
  getFavoriteSongs,
  isFavoritePlaylist,
  isFavoriteSong,
  parseTrackRef,
  removeFavoritePlaylist,
  replaceFavoriteSong,
  toggleFavoritePlaylist,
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

  it('does not misclassify QQ Music or Jellyfin IDs containing bv/av substrings as Bilibili', () => {
    const qqPayload = buildTrackFavoritePayload({
      id: 11,
      track_id: 'qqmusic:001bv9XYZ',
      title: 'QQ Song With BV',
      artist: 'QQ Artist',
      duration: 215,
    })
    expect(toggleFavoriteSong(qqPayload)).toBe(true)

    const jfPayload = buildTrackFavoritePayload({
      id: 12,
      track_id: 'jellyfin:av12345',
      title: 'Jellyfin Track With AV',
      artist: 'JF Artist',
      duration: 180,
    })
    expect(toggleFavoriteSong(jfPayload)).toBe(true)

    const saved = getFavoriteSongs()
    const qqSaved = saved.find((s) => s.track_id === 'qqmusic:001bv9XYZ')!
    expect(qqSaved).toBeDefined()
    expect(qqSaved.source).toBe('qqmusic')
    expect(qqSaved.song_mid).toBe('001bv9XYZ')
    expect(qqSaved.video_id).toBeUndefined()
    expect(qqSaved.webpage_url).toBeUndefined()

    const jfSaved = saved.find((s) => s.track_id === 'jellyfin:av12345')!
    expect(jfSaved).toBeDefined()
    expect(jfSaved.source).toBe('jellyfin')
    expect(jfSaved.item_id).toBe('av12345')
    expect(jfSaved.video_id).toBeUndefined()
    expect(jfSaved.webpage_url).toBeUndefined()
  })

  it('heals previously corrupted QQ/Jellyfin bookmarks that erroneously stored a Bilibili video_id', () => {
    localStorage.setItem(
      'tsbot:fav:songs',
      JSON.stringify([
        {
          id: 999,
          name: 'Legacy Corrupted QQ',
          source: 'qqmusic',
          track_id: 'qqmusic:001bv9XYZ',
          song_mid: '001bv9XYZ',
          video_id: 'BV9XYZ',
        },
      ]),
    )
    const [loaded] = getFavoriteSongs()
    expect(loaded.source).toBe('qqmusic')
    expect(loaded.song_mid).toBe('001bv9XYZ')
    expect(loaded.video_id).toBeUndefined()
  })

  it('preserves replay metadata for ytdlp, url, and local bookmarks and long track durations (>1000s)', () => {
    const ytdlpPayload = buildTrackFavoritePayload({
      id: 21,
      track_id: 'ytdlp:demo0002',
      source: 'ytdlp',
      video_id: 'bv123fakeYT',
      webpage_url: 'https://www.youtube.com/watch?v=MVPTGNGiI-4',
      source_url: 'https://www.youtube.com/watch?v=MVPTGNGiI-4',
      title: 'Midnight Synthwave Drive',
      artist: 'RetroFM',
      album: 'YouTube',
      duration: 1500,
    })
    expect(toggleFavoriteSong(ytdlpPayload)).toBe(true)

    const urlPayload = buildTrackFavoritePayload({
      id: 22,
      track_id: 'url:stream01',
      source: 'url',
      source_url: 'https://radio.example.com/live.mp3',
      title: 'Night Radio',
      artist: 'FM 99',
    })
    expect(toggleFavoriteSong(urlPayload)).toBe(true)

    const localPayload = buildTrackFavoritePayload({
      id: 23,
      track_id: 'local:0123456789abcdef',
      source: 'local',
      source_url: 'OST/01 - Summer.flac',
      title: 'Summer',
      artist: 'Joe Hisaishi',
      duration: 194,
    })
    expect(toggleFavoriteSong(localPayload)).toBe(true)

    const saved = getFavoriteSongs()
    const ytSaved = saved.find((s) => s.track_id === 'ytdlp:demo0002')!
    expect(ytSaved.source).toBe('ytdlp')
    expect(ytSaved.video_id).toBeUndefined()
    expect(ytSaved.webpage_url).toBe('https://www.youtube.com/watch?v=MVPTGNGiI-4')
    expect(ytSaved.source_url).toBe('https://www.youtube.com/watch?v=MVPTGNGiI-4')
    expect(ytSaved.dt).toBe(1_500_000)

    const urlSaved = saved.find((s) => s.track_id === 'url:stream01')!
    expect(urlSaved.source).toBe('url')
    expect(urlSaved.source_url).toBe('https://radio.example.com/live.mp3')
    expect(urlSaved.webpage_url).toBe('https://radio.example.com/live.mp3')

    const localSaved = saved.find((s) => s.track_id === 'local:0123456789abcdef')!
    expect(localSaved.source).toBe('local')
    expect(localSaved.path).toBe('OST/01 - Summer.flac')
    expect(localSaved.source_url).toBe('OST/01 - Summer.flac')
    expect(localSaved.dt).toBe(194_000)
  })

  it('supports NetEase, QQ Music, and Bilibili folder/season/pages playlist bookmarks with legacy compatibility', () => {
    localStorage.setItem(
      'tsbot:fav:playlists',
      JSON.stringify([
        {
          id: 998877,
          name: 'Legacy NetEase Playlist',
          coverImgUrl: 'https://p1.music.126.net/old.jpg',
          creator: { nickname: 'OldUser' },
          _fav_at: 1700000000000,
        },
      ]),
    )

    expect(isFavoritePlaylist(998877)).toBe(true)
    expect(getFavoritePlaylists()[0]).toMatchObject({
      id: 998877,
      source: 'netease',
      kind: 'playlist',
      key: 'netease:998877',
    })

    // Bookmark QQ Music playlist (with broken relative cover "?n=1" sanitized away)
    expect(
      toggleFavoritePlaylist({
        id: '646422645',
        source: 'qqmusic',
        name: 'QQ 我喜欢',
        coverImgUrl: '?n=1',
        trackCount: 1395,
        creator: { nickname: 'Galaxy' },
      }),
    ).toBe(true)

    // Bookmark Bilibili fav folder & UGC season & multi-P video
    expect(
      toggleFavoritePlaylist({
        id: 3600132992,
        source: 'bilibili',
        kind: 'fav',
        mid: 946974,
        name: 'B站默认收藏夹',
        cover: '//i0.hdslb.com/bfs/archive/fav.jpg',
        media_count: 18,
        creator: 'UP_A',
        url: 'https://space.bilibili.com/946974/favlist?fid=3600132992',
      }),
    ).toBe(true)
    expect(
      toggleFavoritePlaylist({
        id: 2046621,
        source: 'bilibili',
        kind: 'season',
        mid: 946974,
        name: 'B站钢琴合集',
        cover: 'http://i1.hdslb.com/bfs/archive/season.jpg',
        total: 10,
        creator: 'UP_B',
      }),
    ).toBe(true)
    expect(
      toggleFavoritePlaylist({
        id: 'BV1xx411c7mD',
        source: 'bilibili',
        kind: 'pages',
        name: '多P现场',
        url: 'https://www.bilibili.com/video/BV1xx411c7mD',
      }),
    ).toBe(true)

    const all = getFavoritePlaylists()
    expect(all).toHaveLength(5)

    const qqSaved = all.find((p) => p.source === 'qqmusic')!
    expect(qqSaved.coverImgUrl).toBeUndefined()
    expect(getFavoritePlaylistKey(qqSaved)).toBe('qqmusic:646422645')
    expect(buildFavoritePlaylistRoute(qqSaved)).toBe('/playlist/646422645?source=qqmusic')
    expect(isFavoritePlaylist({ source: 'qqmusic', id: '646422645' })).toBe(true)
    // Numeric id lookup without source only matches NetEase legacy key
    expect(isFavoritePlaylist(646422645)).toBe(false)

    const seasonSaved = all.find((p) => p.source === 'bilibili' && p.kind === 'season')!
    expect(getFavoritePlaylistKey(seasonSaved)).toBe('bilibili:season:2046621')
    expect(buildFavoritePlaylistRoute(seasonSaved)).toBe('/playlist/2046621?source=bilibili&kind=season&mid=946974')

    const pagesSaved = all.find((p) => p.source === 'bilibili' && p.kind === 'pages')!
    expect(getFavoritePlaylistKey(pagesSaved)).toBe('bilibili:pages:BV1xx411c7mD')

    removeFavoritePlaylist(seasonSaved)
    expect(isFavoritePlaylist(seasonSaved)).toBe(false)
    expect(getFavoritePlaylists()).toHaveLength(4)
  })

  it('repairs stale/corrupted song bookmarks in-place while preserving _fav_at and deduplicating', () => {
    localStorage.setItem(
      'tsbot:fav:songs',
      JSON.stringify([
        {
          id: 999999,
          name: 'Newest Song',
          ar: [{ name: 'Artist N' }],
          _fav_at: 1700000003000,
        },
        {
          id: 42,
          name: '有理想',
          ar: [{ name: '李荣浩' }],
          _fav_at: 1700000002000,
        },
        {
          id: 186016,
          name: '晴天',
          ar: [{ name: '周杰伦' }],
          _fav_at: 1700000001000,
        },
      ]),
    )

    const before = getFavoriteSongs()
    const stale = before.find((s) => s.id === 42)!
    const repaired = replaceFavoriteSong(stale, {
      id: 407450218,
      name: '有理想',
      ar: [{ name: '李荣浩' }],
      al: { name: '有理想', picUrl: 'https://p1.music.126.net/cover.jpg' },
      dt: 234000,
    })

    expect(repaired).not.toBeNull()
    expect(repaired!.id).toBe(407450218)
    expect(repaired!.song_id).toBe('407450218')
    expect(repaired!._fav_at).toBe(1700000002000)

    const after = getFavoriteSongs()
    expect(after).toHaveLength(3)
    expect(after.map((s) => s.id)).toEqual([999999, 407450218, 186016])

    // Replacing an entry with a target that already exists deduplicates cleanly
    const deduped = replaceFavoriteSong(after[2], {
      id: 407450218,
      name: '有理想',
      ar: [{ name: '李荣浩' }],
    })
    expect(deduped).not.toBeNull()
    const finalSongs = getFavoriteSongs()
    expect(finalSongs).toHaveLength(2)
    expect(finalSongs.map((s) => s.id)).toEqual([999999, 407450218])
  })
})

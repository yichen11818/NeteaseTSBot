import { describe, expect, it } from 'vitest'
import {
  buildAggregatedEnqueueRequest,
  buildAggregatedSearchUrl,
  interleaveAggregatedResults,
  normalizeAggregatedSourceItems,
  type AggregatedTrack,
} from './aggregatedSearch'
import {
  canUseAggregatedSearch,
  getEnabledSearchableSources,
  parseSourceFeatures,
  resolveSelectedPlatform,
} from './sourceFeatures'

describe('aggregatedSearch', () => {
  it('detects enabled searchable sources and enables aggregated search when >= 2 are active', () => {
    const flags = parseSourceFeatures({
      netease_enabled: true,
      qqmusic_enabled: true,
      kugou_enabled: false,
      jellyfin_enabled: true,
      bilibili_enabled: false,
      ytdlp_enabled: true,
      direct_url_enabled: true,
      local_music_enabled: true,
      upload_media_enabled: true,
    })
    expect(getEnabledSearchableSources(flags)).toEqual(['netease', 'qqmusic', 'jellyfin', 'ytdlp', 'local'])
    expect(canUseAggregatedSearch(flags)).toBe(true)
    expect(resolveSelectedPlatform('all', flags)).toBe('all')

    const single = parseSourceFeatures({
      netease_enabled: false,
      qqmusic_enabled: true,
      kugou_enabled: false,
      jellyfin_enabled: false,
      bilibili_enabled: false,
      ytdlp_enabled: false,
      direct_url_enabled: true,
      local_music_enabled: false,
    })
    expect(getEnabledSearchableSources(single)).toEqual(['qqmusic'])
    expect(canUseAggregatedSearch(single)).toBe(false)
    expect(resolveSelectedPlatform('all', single)).toBe('qqmusic')
  })

  it('builds valid search endpoints for every searchable source', () => {
    expect(buildAggregatedSearchUrl('netease', '周杰伦', 8)).toContain('/search?keywords=')
    expect(buildAggregatedSearchUrl('qqmusic', 'Lemon', 8)).toBe('/qqmusic/search/songs?keywords=Lemon&limit=8&page=1')
    expect(buildAggregatedSearchUrl('kugou', 'Lemon', 8)).toBe('/kugou/search?keywords=Lemon&limit=8&page=1')
    expect(buildAggregatedSearchUrl('jellyfin', 'Lemon', 8)).toBe('/jellyfin/search?keywords=Lemon&limit=8')
    expect(buildAggregatedSearchUrl('bilibili', 'Lemon', 8)).toBe('/bilibili/search/videos?keywords=Lemon&limit=8&page=1')
    expect(buildAggregatedSearchUrl('ytdlp', 'Lemon', 8)).toBe('/sources/ytdlp/search?keywords=Lemon&limit=6')
    expect(buildAggregatedSearchUrl('local', 'Lemon', 8)).toBe('/sources/local?q=Lemon&limit=8')
  })

  it('normalizes and builds enqueue requests for all 7 searchable sources', () => {
    const netease = normalizeAggregatedSourceItems('netease', {
      raw: { result: { songs: [{ id: 101, name: 'Lemon', ar: [{ name: '米津玄師' }], al: { name: 'Lemon', picUrl: 'https://img/1.jpg' }, dt: 256000 }] } },
    })
    expect(netease[0]).toMatchObject({ uid: 'netease:101', title: 'Lemon', artist: '米津玄師', durationMs: 256000 })
    expect(buildAggregatedEnqueueRequest(netease[0], true).endpoint).toBe('/queue/netease')

    const qq = normalizeAggregatedSourceItems('qqmusic', {
      songs: [{ mid: '001abc', name: '晴天', singer: [{ name: '周杰伦' }], album: { name: '叶惠美', mid: 'alb1' }, interval: 269 }],
    })
    expect(qq[0]).toMatchObject({ uid: 'qqmusic:001abc', title: '晴天', artist: '周杰伦', durationMs: 269000 })
    expect(buildAggregatedEnqueueRequest(qq[0], false)).toMatchObject({
      endpoint: '/queue/qqmusic',
      payload: { song_mid: '001abc', play_now: false },
    })

    const kugou = normalizeAggregatedSourceItems('kugou', {
      songs: [{ id: 'hash1|0|0', name: '夜曲', artist: '周杰伦', album: '十一月的萧邦', duration_ms: 226000, cover_url: 'https://img/kg.jpg' }],
    })
    expect(buildAggregatedEnqueueRequest(kugou[0], true)).toMatchObject({
      endpoint: '/queue/kugou',
      payload: { song_id: 'hash1|0|0', play_now: true },
    })

    const jellyfin = normalizeAggregatedSourceItems('jellyfin', {
      songs: [{ id: 'jf1', name: 'Summer', artist: 'Joe Hisaishi', album: 'OST', duration_ms: 194000 }],
    })
    expect(buildAggregatedEnqueueRequest(jellyfin[0], false)).toMatchObject({
      endpoint: '/queue/jellyfin',
      payload: { item_id: 'jf1', play_now: false },
    })

    const bili = normalizeAggregatedSourceItems('bilibili', {
      items: [{ video_id: 'BV1xx411c7mD', title: 'Live', artist: 'UP', duration_ms: 180000, page_count: 3 }],
    })
    expect(bili[0].badgeExtra).toBe('3P')
    expect(buildAggregatedEnqueueRequest(bili[0], true)).toMatchObject({
      endpoint: '/queue/bilibili',
      payload: { video_id: 'BV1xx411c7mD?p=1', include_all_pages: false, play_now: true },
    })

    const ytdlp = normalizeAggregatedSourceItems('ytdlp', {
      items: [{ track_id: 'ytdlp:1', title: 'Lofi', artist: 'Lofi Girl', extractor: 'Youtube', is_live: true, webpage_url: 'https://youtu.be/abc' }],
    })
    expect(ytdlp[0].badgeExtra).toBe('LIVE')
    expect(buildAggregatedEnqueueRequest(ytdlp[0], false)).toMatchObject({
      endpoint: '/queue/ytdlp',
      payload: { url: 'https://youtu.be/abc', play_now: false },
    })

    const local = normalizeAggregatedSourceItems('local', {
      items: [{ track_id: 'local:1', path: 'OST/Summer.flac', title: 'Summer', artist: 'Joe', ext: 'flac', duration_ms: 194000 }],
    })
    expect(local[0].badgeExtra).toBe('FLAC')
    expect(buildAggregatedEnqueueRequest(local[0], true)).toMatchObject({
      endpoint: '/queue/local',
      payload: { path: 'OST/Summer.flac', recursive: false, play_now: true },
    })
  })

  it('interleaves multi-source results round-robin so every source surfaces near the top', () => {
    const mk = (source: AggregatedTrack['source'], n: number): AggregatedTrack => ({
      uid: `${source}:${n}`,
      source,
      title: `${source}-${n}`,
      artist: 'Artist',
      album: '',
      artworkUrl: '',
      favoritePayload: {},
      raw: {},
    })
    const interleaved = interleaveAggregatedResults(
      {
        netease: [mk('netease', 1), mk('netease', 2)],
        qqmusic: [mk('qqmusic', 1)],
        bilibili: [mk('bilibili', 1), mk('bilibili', 2), mk('bilibili', 3)],
      },
      ['netease', 'qqmusic', 'bilibili'],
    )
    expect(interleaved.map((t) => t.uid)).toEqual([
      'netease:1',
      'qqmusic:1',
      'bilibili:1',
      'netease:2',
      'bilibili:2',
      'bilibili:3',
    ])
  })
})

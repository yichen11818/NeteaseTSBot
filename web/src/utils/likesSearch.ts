// WeakMap-backed lowercase haystack cache: O(N) build once per song object,
// O(N) zero-allocation substring scan per keystroke, automatically GC'd when song arrays are replaced.
const haystackCache = new WeakMap<object, string>()

function getSongArtists(song: any): string {
  if (typeof song?.artist === 'string' && song.artist) return song.artist
  return ((song?.ar || song?.artists || song?.singer) || [])
    .map((artist: any) => artist?.name)
    .filter(Boolean)
    .join(', ')
}

function getSongAlbum(song: any): string {
  if (typeof song?.album === 'string' && song.album) return song.album.trim()
  return String(song?.al?.name || song?.album?.name || '').trim()
}

function getSearchHaystack(song: any): string {
  if (song && typeof song === 'object') {
    const cached = haystackCache.get(song)
    if (cached !== undefined) return cached
    const built = `${String(song?.name || song?.title || '')}\0${getSongArtists(song)}\0${getSongAlbum(song)}`.toLowerCase()
    haystackCache.set(song, built)
    return built
  }
  return ''
}

export function filterLikedSongs(songs: any[], query: string): any[] {
  const normalizedQuery = query.trim().toLowerCase()
  if (!normalizedQuery) return songs

  const matched: any[] = []
  for (let i = 0; i < songs.length; i++) {
    const song = songs[i]
    if (getSearchHaystack(song).includes(normalizedQuery)) {
      matched.push(song)
    }
  }
  return matched
}

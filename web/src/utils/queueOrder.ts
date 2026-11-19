export function replaceVisibleOrder<Track extends { id: number }>(tracks: Track[], ordered: Track[]): Track[] {
  const visible = new Set(ordered.map(track => track.id))
  let index = 0
  return tracks.map(track => visible.has(track.id) ? ordered[index++] : track)
}

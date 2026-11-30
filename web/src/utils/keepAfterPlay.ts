export type RepeatMode = 'none' | 'one' | 'all'

export function keepAfterPlayChecked(
  repeatMode: RepeatMode,
  keepAfterPlay: boolean,
): boolean {
  return repeatMode === 'one' || keepAfterPlay
}

export function keepAfterPlayDisabled(repeatMode: RepeatMode): boolean {
  return repeatMode === 'one'
}

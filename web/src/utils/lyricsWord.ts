export interface LyricWord {
  start: number
  duration: number
  text: string
}

export interface LyricLine {
  time: number
  text: string
  end_time?: number
  trans?: string
  romaji?: string
  words?: LyricWord[]
}

export type LyricLineState = 'past' | 'active' | 'upcoming'

export function hasTimedWords(line: LyricLine | null | undefined): boolean {
  return Boolean(line && Array.isArray(line.words) && line.words.length > 0)
}

/**
 * Compute normalized [0, 1] karaoke progress for an individual YRC word token.
 */
export function wordSweepProgress(
  word: LyricWord,
  currentTime: number,
  lineState: LyricLineState,
): number {
  if (lineState === 'past') return 1
  if (lineState === 'upcoming') return 0
  if (!Number.isFinite(currentTime)) return 0
  const start = Number(word.start) || 0
  const duration = Number(word.duration) || 0
  if (currentTime < start) return 0
  if (duration <= 0.001) return 1
  return Math.max(0, Math.min(1, (currentTime - start) / duration))
}

/**
 * Synthesize evenly spaced demo word timings for a line when showcasing YRC
 * karaoke animation in Demo mode without a live NetEase API backend.
 */
export function synthesizeDemoWords(text: string, lineStart: number, lineDuration: number): LyricWord[] {
  const tokens = text.match(/[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]|[^\s\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]+\s*|\s+/g)
  if (!tokens || tokens.length === 0) return []
  const safeSpan = Math.max(0.6, Math.min(lineDuration, 8.0))
  const step = safeSpan / tokens.length
  return tokens.map((token, idx) => ({
    start: Number((lineStart + idx * step).toFixed(3)),
    duration: Number(Math.max(0.08, step * 0.92).toFixed(3)),
    text: token,
  }))
}

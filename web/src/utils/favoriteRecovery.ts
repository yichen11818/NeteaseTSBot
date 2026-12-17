import type { FavoriteSong } from './favorites'

const BRACKET_TAG_RE = /[(\[（【《][^()\[\]（）【】《》]*[)\]）】》]/g
const NON_WORD_RE = /[^\p{L}\p{N}]+/gu
const ARTIST_SPLIT_RE = /[,/&、;；×]|(?:\s+(?:feat\.?|ft\.?|with|x)\s+)/i

const HARD_REJECT_TAGS = ['伴奏', '纯音乐', '消音', 'karaoke', 'instrumental', 'dj版', '铃声', '片段']
const SOFT_PENALTY_TAGS = ['翻唱', 'cover', 'live', '现场', 'remix']

const NON_RECOVERABLE_RE = /\b(?:401|409|429)\b|unauthorized|superseded|rate\s*limit|too\s*many|过于频繁|network\s*error|failed\s*to\s*fetch|voice.*offline|语音服务未连接/i
const RECOVERABLE_RE = /\b(?:402|403|404)\b|not\s*found|removed|unavailable|no\s*copyright|copyright|region\s*restricted|requires\s*vip|paid\s*account|未找到|已下架|无版权|不可用|不可播|未返回可播放|无法播放|可能需要\s*vip/i
const DEAD_ID_RE = /\b404\b|not\s*found|song\s*removed|未找到.*(?:id|mid|曲目|歌曲)/i

export function isRecoverablePlaybackError(error: unknown): boolean {
  const msg = String((error as any)?.message ?? error ?? '').trim()
  if (!msg) return false
  if (NON_RECOVERABLE_RE.test(msg)) return false
  return RECOVERABLE_RE.test(msg)
}

export function isDeadTrackIdError(error: unknown): boolean {
  const msg = String((error as any)?.message ?? error ?? '').trim()
  if (!msg) return false
  return DEAD_ID_RE.test(msg)
}

export function shouldPreferQqFirst(song: Pick<FavoriteSong, 'artwork_url' | 'al'>): boolean {
  const art = String(song?.artwork_url || song?.al?.picUrl || '').toLowerCase()
  return art.includes('gtimg.cn') || art.includes('y.qq.com')
}

function normalizeMatchText(text: string): string {
  return String(text || '')
    .normalize('NFKC')
    .toLowerCase()
    .replace(NON_WORD_RE, '')
    .trim()
}

function stripBracketTags(text: string): string {
  return String(text || '')
    .normalize('NFKC')
    .replace(BRACKET_TAG_RE, ' ')
    .trim()
}

function splitArtistTokens(artist?: string): string[] {
  const raw = String(artist || '').normalize('NFKC').trim()
  if (!raw) return []
  const tokens: string[] = []
  for (const part of raw.split(ARTIST_SPLIT_RE)) {
    const norm = normalizeMatchText(part)
    if (norm && !tokens.includes(norm)) {
      tokens.push(norm)
    }
  }
  return tokens
}

export function scoreTrackMatch(
  target: { title: string; artist?: string },
  candidate: { title: string; artist?: string },
): number {
  const normTarget = normalizeMatchText(target.title)
  const normCand = normalizeMatchText(candidate.title)
  if (!normTarget || !normCand) return -1

  const rawTargetLow = String(target.title || '').normalize('NFKC').toLowerCase()
  const rawCandLow = String(candidate.title || '').normalize('NFKC').toLowerCase()

  for (const tag of HARD_REJECT_TAGS) {
    if (rawCandLow.includes(tag) && !rawTargetLow.includes(tag)) {
      return -1
    }
  }
  if (/\bdj\b/.test(rawCandLow) && !/\bdj\b/.test(rawTargetLow)) {
    return -1
  }

  const strippedTarget = normalizeMatchText(stripBracketTags(target.title))
  const strippedCand = normalizeMatchText(stripBracketTags(candidate.title))

  let titleScore = -1
  if (normTarget === normCand) {
    titleScore = 100
  } else if (strippedTarget && strippedTarget === strippedCand) {
    titleScore = 85
  } else {
    const baseTarget = strippedTarget || normTarget
    const baseCand = strippedCand || normCand
    const shorter = baseTarget.length <= baseCand.length ? baseTarget : baseCand
    const longer = baseTarget.length <= baseCand.length ? baseCand : baseTarget
    if (shorter.length >= 2 && longer.includes(shorter) && shorter.length / Math.max(longer.length, 1) >= 0.55) {
      titleScore = 60
    }
  }

  if (titleScore < 0) return -1

  let penalty = 0
  for (const tag of SOFT_PENALTY_TAGS) {
    if (rawCandLow.includes(tag) && !rawTargetLow.includes(tag)) {
      penalty += 25
      break
    }
  }

  const targetArtists = splitArtistTokens(target.artist)
  const candArtists = splitArtistTokens(candidate.artist)
  let artistBonus = 0

  if (targetArtists.length > 0) {
    if (candArtists.length > 0) {
      let overlap = 0
      for (const ta of targetArtists) {
        if (candArtists.some((ca) => ta === ca || (ta.length >= 2 && ca.length >= 2 && (ta.includes(ca) || ca.includes(ta))))) {
          overlap += 1
        }
      }
      if (overlap === targetArtists.length) {
        artistBonus = 80
      } else if (overlap > 0) {
        artistBonus = 60
      } else if (titleScore === 100 && normTarget.length >= 2 && penalty === 0) {
        artistBonus = -30
      } else {
        artistBonus = -50
      }
    } else if (titleScore < 85) {
      artistBonus = -30
    }
  } else if (titleScore < 85) {
    return -1
  }

  const total = titleScore + artistBonus - penalty
  return total >= 70 ? total : -1
}

export interface CheatSheetCommand {
  id: string
  category: string
  label_zh: string
  label_en: string
  usage?: string
  aliases: string[]
  enabled: boolean
}

export interface BuildCheatSheetOptions {
  appName?: string
  prefix: string
  requirePrefix: boolean
  discordPrefix?: string
  commands: readonly CheatSheetCommand[]
  isEn?: boolean
}

const CATEGORY_ORDER = ['playback', 'queue', 'sources', 'audio', 'system'] as const

const CATEGORY_TITLES: Record<string, { zh: string; en: string }> = {
  playback: { zh: '🎵 播放与控制', en: '🎵 Playback & Controls' },
  queue: { zh: '📋 队列与歌单', en: '📋 Queue & Saved Lists' },
  sources: { zh: '🔍 多音源点歌', en: '🔍 Multi-Source Requests' },
  audio: { zh: '🎛️ 音效与定时', en: '🎛️ Audio FX & Timer' },
  system: { zh: 'ℹ️ 状态与帮助', en: 'ℹ️ Status & Help' },
}

function normalizeCategory(raw: string): string {
  const val = String(raw || '').trim().toLowerCase()
  if (val === 'source') return 'sources'
  return val || 'system'
}

export function primaryCommandPrefix(prefix: string, requirePrefix: boolean): string {
  const tokens = String(prefix || '')
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean)
  if (tokens.length > 0) return tokens[0]
  return requirePrefix ? '!' : ''
}

export function buildCommandCheatSheet(opts: BuildCheatSheetOptions): string {
  const isEn = Boolean(opts.isEn)
  const appName = (opts.appName || 'TSBot').trim() || 'TSBot'
  const activePrefix = primaryCommandPrefix(opts.prefix, opts.requirePrefix)
  const discordPrefix = (opts.discordPrefix || '!').trim()

  const enabled = opts.commands.filter((cmd) => cmd.enabled !== false && cmd.aliases.length > 0)
  const groups = new Map<string, CheatSheetCommand[]>()
  for (const cmd of enabled) {
    const cat = normalizeCategory(cmd.category)
    const bucket = groups.get(cat) || []
    bucket.push(cmd)
    groups.set(cat, bucket)
  }

  const lines: string[] = []
  if (isEn) {
    lines.push(`=== ${appName} Channel Music Command Cheat Sheet ===`)
    if (opts.requirePrefix) {
      lines.push(`Prefix required: "${activePrefix}" (Discord text: "${discordPrefix}", plus native /slash commands)`)
    } else if (activePrefix) {
      lines.push(`Prefix: "${activePrefix}" (optional bare words supported; Discord text: "${discordPrefix}")`)
    } else {
      lines.push(`Prefix: Optional "!" or send command words directly (Discord text: "${discordPrefix}" or /slash)`)
    }
  } else {
    lines.push(`=== ${appName} 频道点歌指令速查表 ===`)
    if (opts.requirePrefix) {
      lines.push(`触发规则：必须携带前缀「${activePrefix}」（Discord 文本前缀「${discordPrefix}」，另支持原生 /slash 斜杠指令）`)
    } else if (activePrefix) {
      lines.push(`触发规则：前缀「${activePrefix}」（同时兼容直接发送指令词；Discord 文本前缀「${discordPrefix}」）`)
    } else {
      lines.push(`触发规则：直接发送指令词或加可选「!」（Discord 默认前缀「${discordPrefix}」或原生 /slash 斜杠指令）`)
    }
  }
  lines.push('')

  const orderedCategories = [
    ...CATEGORY_ORDER.filter((c) => groups.has(c)),
    ...Array.from(groups.keys()).filter((c) => !(CATEGORY_ORDER as readonly string[]).includes(c)),
  ]

  for (const cat of orderedCategories) {
    const list = groups.get(cat) || []
    if (!list.length) continue
    const titleMeta = CATEGORY_TITLES[cat]
    lines.push(titleMeta ? (isEn ? titleMeta.en : titleMeta.zh) : cat.toUpperCase())
    for (const cmd of list) {
      const displayAliases = cmd.aliases
        .slice(0, 3)
        .map((a) => `${activePrefix}${a}`)
        .join(' / ')
      const label = isEn ? cmd.label_en || cmd.label_zh : cmd.label_zh || cmd.label_en
      lines.push(`  • ${displayAliases} — ${label}`)
    }
    lines.push('')
  }

  lines.push(
    isEn
      ? 'Tip: You can also paste NetEase / QQ Music / Bilibili / YouTube / Spotify links or share text directly!'
      : '提示：支持直接粘贴网易云 / QQ 音乐 / B 站 / YouTube / Spotify 链接或 App 分享文案自动识别点歌！',
  )

  return lines.join('\n')
}

import { getCurrentInstance, getCurrentScope, onScopeDispose, onUnmounted, unref, type MaybeRefOrGetter } from 'vue'

export type ShortcutCategory = 'playback' | 'navigation' | 'general'

export interface ShortcutDefinition {
  readonly id: string
  readonly category: ShortcutCategory
  readonly keys: readonly string[]
  readonly altKeys?: readonly string[]
  readonly labelZh: string
  readonly labelEn: string
  readonly descZh?: string
  readonly descEn?: string
}

export const SHORTCUT_DEFINITIONS: readonly ShortcutDefinition[] = [
  {
    id: 'command-palette',
    category: 'general',
    keys: ['Ctrl', 'K'],
    altKeys: ['⌘', 'K'],
    labelZh: '命令面板',
    labelEn: 'Command Palette',
    descZh: '快速搜歌、切主题、切音效或跳转页面',
    descEn: 'Search tracks, switch themes, apply FX, or jump to views',
  },
  {
    id: 'play-pause',
    category: 'playback',
    keys: ['Space'],
    labelZh: '播放 / 暂停',
    labelEn: 'Play / Pause',
    descZh: '切换当前曲目播放状态（聚焦按钮或链接时跳过）',
    descEn: 'Toggle playback (skipped when a button or link is focused)',
  },
  {
    id: 'next-track',
    category: 'playback',
    keys: ['N'],
    labelZh: '切歌 / 下一首',
    labelEn: 'Next Track',
    descZh: '跳过当前曲目播放队列下一首',
    descEn: 'Skip to the next track in the queue',
  },
  {
    id: 'toggle-mute',
    category: 'playback',
    keys: ['M'],
    labelZh: '静音 / 取消静音',
    labelEn: 'Mute / Unmute',
    descZh: '快速切换机器人输出静音状态',
    descEn: 'Toggle bot audio mute state',
  },
  {
    id: 'volume-up',
    category: 'playback',
    keys: ['Shift', '↑'],
    altKeys: ['+'],
    labelZh: '音量 +5%',
    labelEn: 'Volume +5%',
    descZh: '也支持 ] 键提高输出音量',
    descEn: 'Also supports ] to raise output volume',
  },
  {
    id: 'volume-down',
    category: 'playback',
    keys: ['Shift', '↓'],
    altKeys: ['-'],
    labelZh: '音量 -5%',
    labelEn: 'Volume -5%',
    descZh: '也支持 [ 键降低输出音量',
    descEn: 'Also supports [ to lower output volume',
  },
  {
    id: 'toggle-lyrics',
    category: 'navigation',
    keys: ['L'],
    labelZh: '全屏歌词播放器',
    labelEn: 'Fullscreen Lyrics Player',
    descZh: '在全景歌词播放页与当前页面之间切换',
    descEn: 'Toggle between the panoramic lyrics player and previous view',
  },
  {
    id: 'toggle-queue',
    category: 'navigation',
    keys: ['Q'],
    labelZh: '迷你队列抽屉',
    labelEn: 'Mini Queue Drawer',
    descZh: '在右侧快速展开或收起待播队列',
    descEn: 'Slide open or close the upcoming queue drawer',
  },
  {
    id: 'shortcuts-help',
    category: 'general',
    keys: ['?'],
    labelZh: '快捷键帮助',
    labelEn: 'Keyboard Shortcuts Help',
    descZh: '查看全部全局快捷键说明',
    descEn: 'Show all available keyboard shortcuts',
  },
  {
    id: 'escape',
    category: 'general',
    keys: ['Esc'],
    labelZh: '关闭弹窗 / 抽屉',
    labelEn: 'Close Modal / Drawer',
    descZh: '关闭当前打开的面板、命令框或抽屉',
    descEn: 'Dismiss any active modal, palette, or drawer',
  },
] as const

export interface GlobalShortcutHandlers {
  toggleCommandPalette?: () => void
  togglePlayPause?: () => void
  nextTrack?: () => void
  toggleMute?: () => void
  volumeUp?: () => void
  volumeDown?: () => void
  toggleLyrics?: () => void
  toggleQueueDrawer?: () => void
  toggleShortcutsHelp?: () => void
  escape?: () => void
}

export interface ShortcutTargetLike {
  addEventListener: (type: 'keydown', listener: (event: KeyboardEvent) => void) => void
  removeEventListener: (type: 'keydown', listener: (event: KeyboardEvent) => void) => void
}

export interface UseGlobalShortcutsOptions {
  enabled?: MaybeRefOrGetter<boolean>
  target?: ShortcutTargetLike | null
}

interface ElementLike {
  tagName?: string
  isContentEditable?: boolean
  getAttribute?: (name: string) => string | null
  closest?: (selector: string) => unknown
}

function asElementLike(value: unknown): ElementLike | null {
  if (!value || typeof value !== 'object') return null
  return value as ElementLike
}

function resolveEventTarget(event: KeyboardEvent): ElementLike | null {
  const fromEvent = asElementLike(event.target)
  if (fromEvent && (fromEvent.tagName || fromEvent.getAttribute || fromEvent.isContentEditable !== undefined)) {
    return fromEvent
  }
  if (typeof document !== 'undefined' && document.activeElement) {
    return asElementLike(document.activeElement)
  }
  return null
}

export function isEditableTarget(target: unknown): boolean {
  const el = asElementLike(target)
  if (!el) return false

  const tag = String(el.tagName || '').toUpperCase()
  if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') {
    return true
  }

  if (el.isContentEditable === true) {
    return true
  }

  const contentEditable = el.getAttribute?.('contenteditable')
  if (contentEditable === '' || contentEditable === 'true' || contentEditable === 'plaintext-only') {
    return true
  }

  if (typeof el.closest === 'function') {
    try {
      if (el.closest('input, textarea, select, [contenteditable="true"], [contenteditable=""], [contenteditable="plaintext-only"]')) {
        return true
      }
    } catch {
      // Ignore selector errors on non-standard element mocks.
    }
  }

  return false
}

export function isInteractiveSpaceTarget(target: unknown): boolean {
  const el = asElementLike(target)
  if (!el) return false

  const tag = String(el.tagName || '').toUpperCase()
  if (tag === 'BUTTON' || tag === 'A' || tag === 'SUMMARY') {
    return true
  }

  const role = String(el.getAttribute?.('role') || '').toLowerCase()
  if (role === 'button' || role === 'link' || role === 'menuitem' || role === 'tab' || role === 'switch') {
    return true
  }

  if (typeof el.closest === 'function') {
    try {
      if (el.closest('button, a[href], summary, [role="button"], [role="link"]')) {
        return true
      }
    } catch {
      // Ignore selector errors on non-standard element mocks.
    }
  }

  return false
}

function isEnabled(option: MaybeRefOrGetter<boolean> | undefined): boolean {
  if (option === undefined) return true
  if (typeof option === 'function') return Boolean(option())
  return Boolean(unref(option))
}

export function useGlobalShortcuts(
  handlers: GlobalShortcutHandlers,
  options: UseGlobalShortcutsOptions = {},
) {
  const target: ShortcutTargetLike | null =
    options.target !== undefined
      ? options.target
      : typeof window !== 'undefined'
        ? window
        : null

  let disposed = false

  function handleKeydown(event: KeyboardEvent): void {
    if (disposed || !isEnabled(options.enabled)) return
    if (event.defaultPrevented) return

    const key = event.key || ''
    const lowerKey = key.toLowerCase()

    // Ctrl+K / Cmd+K always works, even inside inputs.
    if ((event.ctrlKey || event.metaKey) && !event.altKey && lowerKey === 'k') {
      if (event.repeat) return
      event.preventDefault()
      handlers.toggleCommandPalette?.()
      return
    }

    // Escape always works, even inside inputs.
    if (key === 'Escape' && !event.ctrlKey && !event.metaKey && !event.altKey) {
      handlers.escape?.()
      return
    }

    // Ignore IME composition and any other modifier combinations.
    if (event.isComposing || event.ctrlKey || event.metaKey || event.altKey) {
      return
    }

    const eventTarget = resolveEventTarget(event)
    if (isEditableTarget(eventTarget)) {
      return
    }

    // Space: toggle play/pause (skip if button/link has focus).
    if (event.code === 'Space' || key === ' ') {
      if (event.repeat || isInteractiveSpaceTarget(eventTarget)) return
      event.preventDefault()
      handlers.togglePlayPause?.()
      return
    }

    // Volume Up (+5%): Shift+ArrowUp, +, =, or ]
    if ((event.shiftKey && key === 'ArrowUp') || key === '+' || key === '=' || key === ']') {
      event.preventDefault()
      handlers.volumeUp?.()
      return
    }

    // Volume Down (-5%): Shift+ArrowDown, -, or [
    if ((event.shiftKey && key === 'ArrowDown') || key === '-' || key === '[') {
      event.preventDefault()
      handlers.volumeDown?.()
      return
    }

    // Shortcuts Help: ? (Shift+/)
    if (key === '?' || (event.shiftKey && key === '/')) {
      if (event.repeat) return
      event.preventDefault()
      handlers.toggleShortcutsHelp?.()
      return
    }

    if (event.repeat) return

    switch (lowerKey) {
      case 'n':
        event.preventDefault()
        handlers.nextTrack?.()
        return
      case 'm':
        event.preventDefault()
        handlers.toggleMute?.()
        return
      case 'l':
        event.preventDefault()
        handlers.toggleLyrics?.()
        return
      case 'q':
        event.preventDefault()
        handlers.toggleQueueDrawer?.()
        return
    }
  }

  target?.addEventListener('keydown', handleKeydown)

  function cleanup(): void {
    if (disposed) return
    disposed = true
    target?.removeEventListener('keydown', handleKeydown)
  }

  if (getCurrentInstance()) {
    onUnmounted(cleanup)
  } else if (getCurrentScope()) {
    onScopeDispose(cleanup)
  }

  return {
    cleanup,
    handleKeydown,
  }
}

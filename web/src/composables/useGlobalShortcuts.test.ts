import { effectScope, ref } from 'vue'
import { describe, expect, it, vi } from 'vitest'
import {
  SHORTCUT_DEFINITIONS,
  isEditableTarget,
  useGlobalShortcuts,
  type GlobalShortcutHandlers,
  type ShortcutTargetLike,
} from './useGlobalShortcuts'

function createMockTarget(): ShortcutTargetLike & {
  emitKeydown: (init: Omit<Partial<KeyboardEvent>, 'target'> & { key: string; target?: any }) => KeyboardEvent
  listenerCount: () => number
} {
  const listeners = new Set<(event: KeyboardEvent) => void>()

  return {
    addEventListener(_type, listener) {
      listeners.add(listener)
    },
    removeEventListener(_type, listener) {
      listeners.delete(listener)
    },
    listenerCount() {
      return listeners.size
    },
    emitKeydown(init) {
      let prevented = Boolean(init.defaultPrevented)
      const event = {
        key: init.key,
        code: init.code ?? '',
        ctrlKey: Boolean(init.ctrlKey),
        metaKey: Boolean(init.metaKey),
        shiftKey: Boolean(init.shiftKey),
        altKey: Boolean(init.altKey),
        repeat: Boolean(init.repeat),
        isComposing: Boolean(init.isComposing),
        target: init.target ?? { tagName: 'BODY' },
        get defaultPrevented() {
          return prevented
        },
        preventDefault: vi.fn(() => {
          prevented = true
        }),
      } as unknown as KeyboardEvent

      for (const listener of Array.from(listeners)) {
        listener(event)
      }
      return event
    },
  }
}

function createHandlers(): Required<GlobalShortcutHandlers> {
  return {
    toggleCommandPalette: vi.fn(),
    togglePlayPause: vi.fn(),
    nextTrack: vi.fn(),
    toggleMute: vi.fn(),
    volumeUp: vi.fn(),
    volumeDown: vi.fn(),
    toggleLyrics: vi.fn(),
    toggleQueueDrawer: vi.fn(),
    toggleShortcutsHelp: vi.fn(),
    escape: vi.fn(),
  }
}

describe('useGlobalShortcuts', () => {
  it('ignores single-key shortcuts when focus is inside editable inputs', () => {
    const target = createMockTarget()
    const handlers = createHandlers()
    const { cleanup } = useGlobalShortcuts(handlers, { target })

    const editableTargets = [
      { tagName: 'INPUT' },
      { tagName: 'TEXTAREA' },
      { tagName: 'SELECT' },
      { tagName: 'DIV', isContentEditable: true },
      { tagName: 'DIV', getAttribute: (name: string) => (name === 'contenteditable' ? 'true' : null) },
      { tagName: 'SPAN', closest: (sel: string) => (sel.includes('contenteditable') ? {} : null) },
    ]

    for (const el of editableTargets) {
      expect(isEditableTarget(el)).toBe(true)
      target.emitKeydown({ key: ' ', code: 'Space', target: el })
      target.emitKeydown({ key: 'n', target: el })
      target.emitKeydown({ key: 'm', target: el })
      target.emitKeydown({ key: 'l', target: el })
      target.emitKeydown({ key: 'q', target: el })
      target.emitKeydown({ key: '?', shiftKey: true, target: el })
      target.emitKeydown({ key: 'ArrowUp', shiftKey: true, target: el })
    }

    expect(handlers.togglePlayPause).not.toHaveBeenCalled()
    expect(handlers.nextTrack).not.toHaveBeenCalled()
    expect(handlers.toggleMute).not.toHaveBeenCalled()
    expect(handlers.toggleLyrics).not.toHaveBeenCalled()
    expect(handlers.toggleQueueDrawer).not.toHaveBeenCalled()
    expect(handlers.toggleShortcutsHelp).not.toHaveBeenCalled()
    expect(handlers.volumeUp).not.toHaveBeenCalled()

    cleanup()
  })

  it('always triggers Ctrl+K / Meta+K and Escape even when an input is focused', () => {
    const target = createMockTarget()
    const handlers = createHandlers()
    const { cleanup } = useGlobalShortcuts(handlers, { target })

    const inputEl = { tagName: 'INPUT' }
    const textareaEl = { tagName: 'TEXTAREA' }

    const evCtrl = target.emitKeydown({ key: 'k', ctrlKey: true, target: inputEl })
    expect(handlers.toggleCommandPalette).toHaveBeenCalledTimes(1)
    expect(evCtrl.preventDefault).toHaveBeenCalledTimes(1)

    const evMeta = target.emitKeydown({ key: 'K', metaKey: true, target: textareaEl })
    expect(handlers.toggleCommandPalette).toHaveBeenCalledTimes(2)
    expect(evMeta.preventDefault).toHaveBeenCalledTimes(1)

    target.emitKeydown({ key: 'Escape', target: inputEl })
    expect(handlers.escape).toHaveBeenCalledTimes(1)

    cleanup()
  })

  it('handles Space, N, M, L, Q, ?, and volume shortcuts on non-editable targets', () => {
    const target = createMockTarget()
    const handlers = createHandlers()
    const { cleanup } = useGlobalShortcuts(handlers, { target })

    const spaceEv = target.emitKeydown({ key: ' ', code: 'Space' })
    expect(handlers.togglePlayPause).toHaveBeenCalledTimes(1)
    expect(spaceEv.preventDefault).toHaveBeenCalledTimes(1)

    target.emitKeydown({ key: 'n' })
    target.emitKeydown({ key: 'N', shiftKey: true })
    expect(handlers.nextTrack).toHaveBeenCalledTimes(2)

    target.emitKeydown({ key: 'm' })
    target.emitKeydown({ key: 'M', shiftKey: true })
    expect(handlers.toggleMute).toHaveBeenCalledTimes(2)

    target.emitKeydown({ key: 'l' })
    target.emitKeydown({ key: 'L', shiftKey: true })
    expect(handlers.toggleLyrics).toHaveBeenCalledTimes(2)

    target.emitKeydown({ key: 'q' })
    target.emitKeydown({ key: 'Q', shiftKey: true })
    expect(handlers.toggleQueueDrawer).toHaveBeenCalledTimes(2)

    target.emitKeydown({ key: '?', shiftKey: true })
    target.emitKeydown({ key: '/', shiftKey: true })
    expect(handlers.toggleShortcutsHelp).toHaveBeenCalledTimes(2)

    target.emitKeydown({ key: 'ArrowUp', shiftKey: true })
    target.emitKeydown({ key: '+' })
    target.emitKeydown({ key: ']' })
    expect(handlers.volumeUp).toHaveBeenCalledTimes(3)

    target.emitKeydown({ key: 'ArrowDown', shiftKey: true })
    target.emitKeydown({ key: '-' })
    target.emitKeydown({ key: '[' })
    expect(handlers.volumeDown).toHaveBeenCalledTimes(3)

    // Plain ArrowUp / ArrowDown must NOT hijack page scrolling.
    target.emitKeydown({ key: 'ArrowUp' })
    target.emitKeydown({ key: 'ArrowDown' })
    expect(handlers.volumeUp).toHaveBeenCalledTimes(3)
    expect(handlers.volumeDown).toHaveBeenCalledTimes(3)

    cleanup()
  })

  it('skips Space when focus is on a button or link so native click works', () => {
    const target = createMockTarget()
    const handlers = createHandlers()
    const { cleanup } = useGlobalShortcuts(handlers, { target })

    const buttonEv = target.emitKeydown({ key: ' ', code: 'Space', target: { tagName: 'BUTTON' } })
    const linkEv = target.emitKeydown({ key: ' ', code: 'Space', target: { tagName: 'A' } })
    const roleBtnEv = target.emitKeydown({
      key: ' ',
      code: 'Space',
      target: { tagName: 'DIV', getAttribute: (name: string) => (name === 'role' ? 'button' : null) },
    })

    expect(handlers.togglePlayPause).not.toHaveBeenCalled()
    expect(buttonEv.preventDefault).not.toHaveBeenCalled()
    expect(linkEv.preventDefault).not.toHaveBeenCalled()
    expect(roleBtnEv.preventDefault).not.toHaveBeenCalled()

    cleanup()
  })

  it('ignores single-key shortcuts when Ctrl/Meta/Alt modifiers are held', () => {
    const target = createMockTarget()
    const handlers = createHandlers()
    const { cleanup } = useGlobalShortcuts(handlers, { target })

    target.emitKeydown({ key: 'n', ctrlKey: true })
    target.emitKeydown({ key: 'm', metaKey: true })
    target.emitKeydown({ key: 'q', altKey: true })
    target.emitKeydown({ key: 'l', ctrlKey: true })

    expect(handlers.nextTrack).not.toHaveBeenCalled()
    expect(handlers.toggleMute).not.toHaveBeenCalled()
    expect(handlers.toggleQueueDrawer).not.toHaveBeenCalled()
    expect(handlers.toggleLyrics).not.toHaveBeenCalled()

    cleanup()
  })

  it('cleans up listener on manual cleanup and Vue effectScope disposal', () => {
    const target = createMockTarget()
    const handlers = createHandlers()

    const { cleanup } = useGlobalShortcuts(handlers, { target })
    expect(target.listenerCount()).toBe(1)

    cleanup()
    expect(target.listenerCount()).toBe(0)

    target.emitKeydown({ key: 'q' })
    expect(handlers.toggleQueueDrawer).not.toHaveBeenCalled()

    const enabled = ref(true)
    const scope = effectScope()
    scope.run(() => {
      useGlobalShortcuts(handlers, { target, enabled })
    })
    expect(target.listenerCount()).toBe(1)

    enabled.value = false
    target.emitKeydown({ key: 'q' })
    expect(handlers.toggleQueueDrawer).not.toHaveBeenCalled()

    enabled.value = true
    target.emitKeydown({ key: 'q' })
    expect(handlers.toggleQueueDrawer).toHaveBeenCalledTimes(1)

    scope.stop()
    expect(target.listenerCount()).toBe(0)

    target.emitKeydown({ key: 'q' })
    expect(handlers.toggleQueueDrawer).toHaveBeenCalledTimes(1)
  })

  it('exports bilingual shortcut definitions for the help modal', () => {
    expect(SHORTCUT_DEFINITIONS.length).toBeGreaterThanOrEqual(9)
    const ids = new Set(SHORTCUT_DEFINITIONS.map((item) => item.id))
    expect(ids.has('command-palette')).toBe(true)
    expect(ids.has('play-pause')).toBe(true)
    expect(ids.has('next-track')).toBe(true)
    expect(ids.has('toggle-mute')).toBe(true)
    expect(ids.has('toggle-lyrics')).toBe(true)
    expect(ids.has('toggle-queue')).toBe(true)
    expect(ids.has('shortcuts-help')).toBe(true)
    expect(ids.has('escape')).toBe(true)
  })
})

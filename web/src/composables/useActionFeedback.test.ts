import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import {
  emitActionFeedback,
  onActionFeedback,
  useActionFeedback,
  type ActionFeedbackEventDetail,
} from './useActionFeedback'

describe('useActionFeedback', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.useRealTimers()
  })

  it('transitions idle -> pending -> done -> idle and dedupes concurrent clicks on the same key', async () => {
    const fb = useActionFeedback(1500, 600)
    let resolveTask!: (val: number) => void
    const calls = vi.fn(() => new Promise<number>((resolve) => { resolveTask = resolve }))

    expect(fb.stateOf('song:1:q')).toBe('idle')

    const p1 = fb.run('song:1:q', calls)
    expect(fb.isPending('song:1:q')).toBe(true)
    expect(fb.stateOf('song:1:q')).toBe('pending')

    // Duplicate click on the same key while in flight is ignored
    const p2 = fb.run('song:1:q', calls)
    expect(calls).toHaveBeenCalledTimes(1)
    expect(await p2).toBeUndefined()

    // Different keys remain independently clickable
    const otherRes = await fb.run('song:2:q', async () => 'ok')
    expect(otherRes).toBe('ok')
    expect(fb.isDone('song:2:q')).toBe(true)
    expect(fb.isPending('song:1:q')).toBe(true)

    resolveTask(42)
    expect(await p1).toBe(42)
    expect(fb.isPending('song:1:q')).toBe(false)
    expect(fb.isDone('song:1:q')).toBe(true)
    expect(fb.stateOf('song:1:q')).toBe('done')

    vi.advanceTimersByTime(1500)
    expect(fb.isDone('song:1:q')).toBe(false)
    expect(fb.stateOf('song:1:q')).toBe('idle')
    fb.clearAll()
  })

  it('transitions to error briefly on failure and invokes onError without throwing', async () => {
    const fb = useActionFeedback(1500, 500)
    const onError = vi.fn()

    await fb.run(
      'song:err:q',
      async () => {
        throw new Error('network down')
      },
      { onError },
    )

    expect(onError).toHaveBeenCalledTimes(1)
    expect(fb.isError('song:err:q')).toBe(true)
    expect(fb.stateOf('song:err:q')).toBe('error')

    vi.advanceTimersByTime(500)
    expect(fb.isError('song:err:q')).toBe(false)
    expect(fb.stateOf('song:err:q')).toBe('idle')
    fb.clearAll()
  })

  it('dispatches and unsubscribes global action feedback events', () => {
    vi.stubGlobal('window', new EventTarget())
    const received: ActionFeedbackEventDetail[] = []
    const off = onActionFeedback((detail) => received.push(detail))

    emitActionFeedback({ action: 'queue', title: '晴天', count: 1, message: '已加入队列「晴天」' })
    expect(received).toHaveLength(1)
    expect(received[0]).toMatchObject({ action: 'queue', title: '晴天', count: 1 })

    off()
    emitActionFeedback({ action: 'play', title: '七里香' })
    expect(received).toHaveLength(1)
  })
})

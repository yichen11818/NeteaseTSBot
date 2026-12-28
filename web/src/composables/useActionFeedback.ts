import { getCurrentInstance, onUnmounted, ref } from 'vue'

export type ActionFeedbackState = 'idle' | 'pending' | 'done' | 'error'

export interface ActionFeedbackEventDetail {
  action: 'queue' | 'play' | 'bookmark' | 'unbookmark' | 'info'
  title?: string
  count?: number
  message?: string
  toastType?: 'success' | 'info' | 'error'
}

export const ACTION_FEEDBACK_EVENT = 'tsbot:action-feedback'

export function emitActionFeedback(detail: ActionFeedbackEventDetail): void {
  if (typeof window === 'undefined') return
  window.dispatchEvent(new CustomEvent<ActionFeedbackEventDetail>(ACTION_FEEDBACK_EVENT, { detail }))
}

export function onActionFeedback(
  handler: (detail: ActionFeedbackEventDetail) => void,
): () => void {
  if (typeof window === 'undefined') return () => {}
  const listener = (event: Event) => {
    const detail = (event as CustomEvent<ActionFeedbackEventDetail | undefined>).detail
    if (detail) handler(detail)
  }
  window.addEventListener(ACTION_FEEDBACK_EVENT, listener)
  return () => window.removeEventListener(ACTION_FEEDBACK_EVENT, listener)
}

export interface RunActionOptions<T> {
  doneMs?: number
  errorMs?: number
  onSuccess?: (result: T) => void
  onError?: (err: unknown) => void
}

export function useActionFeedback(defaultDoneMs = 1600, defaultErrorMs = 650) {
  const pendingKeys = ref<Set<string>>(new Set())
  const doneKeys = ref<Set<string>>(new Set())
  const errorKeys = ref<Set<string>>(new Set())
  const timers = new Map<string, ReturnType<typeof setTimeout>>()

  function clearTimer(timerKey: string) {
    const handle = timers.get(timerKey)
    if (handle !== undefined) {
      clearTimeout(handle)
      timers.delete(timerKey)
    }
  }

  function mutateSet(target: typeof pendingKeys, key: string, add: boolean) {
    const next = new Set(target.value)
    if (add) next.add(key)
    else next.delete(key)
    target.value = next
  }

  function isPending(key: string): boolean {
    return pendingKeys.value.has(key)
  }

  function isDone(key: string): boolean {
    return doneKeys.value.has(key)
  }

  function isError(key: string): boolean {
    return errorKeys.value.has(key)
  }

  function stateOf(key: string): ActionFeedbackState {
    if (pendingKeys.value.has(key)) return 'pending'
    if (doneKeys.value.has(key)) return 'done'
    if (errorKeys.value.has(key)) return 'error'
    return 'idle'
  }

  function markDone(key: string, ms = defaultDoneMs) {
    clearTimer(`done:${key}`)
    clearTimer(`err:${key}`)
    mutateSet(errorKeys, key, false)
    mutateSet(doneKeys, key, true)
    if (ms > 0) {
      const handle = setTimeout(() => {
        timers.delete(`done:${key}`)
        mutateSet(doneKeys, key, false)
      }, ms)
      timers.set(`done:${key}`, handle)
    }
  }

  function markError(key: string, ms = defaultErrorMs) {
    clearTimer(`done:${key}`)
    clearTimer(`err:${key}`)
    mutateSet(doneKeys, key, false)
    mutateSet(errorKeys, key, true)
    if (ms > 0) {
      const handle = setTimeout(() => {
        timers.delete(`err:${key}`)
        mutateSet(errorKeys, key, false)
      }, ms)
      timers.set(`err:${key}`, handle)
    }
  }

  function clear(key: string) {
    clearTimer(`done:${key}`)
    clearTimer(`err:${key}`)
    mutateSet(pendingKeys, key, false)
    mutateSet(doneKeys, key, false)
    mutateSet(errorKeys, key, false)
  }

  function clearAll() {
    for (const handle of timers.values()) {
      clearTimeout(handle)
    }
    timers.clear()
    pendingKeys.value = new Set()
    doneKeys.value = new Set()
    errorKeys.value = new Set()
  }

  async function run<T>(
    key: string,
    task: () => Promise<T>,
    opts: RunActionOptions<T> = {},
  ): Promise<T | undefined> {
    if (!key || isPending(key)) return undefined
    clearTimer(`done:${key}`)
    clearTimer(`err:${key}`)
    mutateSet(doneKeys, key, false)
    mutateSet(errorKeys, key, false)
    mutateSet(pendingKeys, key, true)
    try {
      const result = await task()
      mutateSet(pendingKeys, key, false)
      markDone(key, opts.doneMs ?? defaultDoneMs)
      opts.onSuccess?.(result)
      return result
    } catch (err) {
      mutateSet(pendingKeys, key, false)
      markError(key, opts.errorMs ?? defaultErrorMs)
      if (opts.onError) {
        opts.onError(err)
        return undefined
      }
      throw err
    }
  }

  if (getCurrentInstance()) {
    onUnmounted(clearAll)
  }

  return {
    pendingKeys,
    doneKeys,
    errorKeys,
    isPending,
    isDone,
    isError,
    stateOf,
    markDone,
    markError,
    clear,
    clearAll,
    run,
  }
}

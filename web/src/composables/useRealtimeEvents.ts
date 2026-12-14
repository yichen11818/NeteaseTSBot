import { getCurrentScope, onScopeDispose, ref } from 'vue'
import { apiUrl } from '../api'
import { DEMO_MODE } from '../demoMode'
import { hostSupportsRealtimeEvents } from '../hostRuntime'

export type RealtimeEventType = 'status' | 'queue' | 'fx' | 'features' | 'hello'

export interface RealtimeEventDetail<T = any> {
  type: RealtimeEventType
  data: T
}

export type RealtimeEventHandler<T = any> = (data: T, type: RealtimeEventType) => void

export const REALTIME_EVENT_NAMES: readonly RealtimeEventType[] = [
  'status',
  'queue',
  'fx',
  'features',
  'hello',
] as const

export const SSE_CUSTOM_EVENT = 'tsbot:sse'
export const SERVER_CHANGED_EVENT = 'tsbot:server-changed'

const BASE_RECONNECT_DELAY_MS = 1500
const MAX_RECONNECT_DELAY_MS = 20_000

export const sseConnected = ref(false)
export const lastEventAt = ref(0)

let eventSource: EventSource | null = null
let reconnectTimer: number | null = null
let reconnectAttempts = 0
let subscriberCount = 0
let serverListenerAttached = false
let stopped = true

function canUseEventSource(): boolean {
  if (DEMO_MODE || !hostSupportsRealtimeEvents()) return false
  if (typeof window === 'undefined') return false
  if (typeof EventSource === 'undefined') return false
  return true
}

function clearReconnectTimer(): void {
  if (reconnectTimer !== null) {
    window.clearTimeout(reconnectTimer)
    reconnectTimer = null
  }
}

function closeSource(): void {
  if (eventSource) {
    try {
      eventSource.close()
    } catch {
      // Ignore close failures on already-closed streams.
    }
    eventSource = null
  }
}

function parseEventPayload(raw: unknown): unknown {
  if (typeof raw !== 'string') return raw
  const trimmed = raw.trim()
  if (!trimmed) return null
  try {
    return JSON.parse(trimmed)
  } catch {
    return trimmed
  }
}

function dispatchRealtimeEvent(type: RealtimeEventType, data: unknown): void {
  if (typeof window === 'undefined') return
  window.dispatchEvent(
    new CustomEvent<RealtimeEventDetail>(SSE_CUSTOM_EVENT, {
      detail: { type, data },
    }),
  )
}

function nextReconnectDelayMs(): number {
  const delay = BASE_RECONNECT_DELAY_MS * Math.pow(2, reconnectAttempts)
  reconnectAttempts += 1
  return Math.min(MAX_RECONNECT_DELAY_MS, Math.round(delay))
}

function scheduleReconnect(): void {
  if (stopped || !canUseEventSource()) return
  if (reconnectTimer !== null) return
  const delay = nextReconnectDelayMs()
  reconnectTimer = window.setTimeout(() => {
    reconnectTimer = null
    if (!stopped) {
      openConnection()
    }
  }, delay)
}

function openConnection(): void {
  if (stopped || !canUseEventSource()) return
  clearReconnectTimer()
  closeSource()

  let url: string
  try {
    url = apiUrl('/events')
  } catch {
    sseConnected.value = false
    scheduleReconnect()
    return
  }

  let source: EventSource
  try {
    source = new EventSource(url, { withCredentials: true })
  } catch {
    sseConnected.value = false
    scheduleReconnect()
    return
  }

  eventSource = source

  source.onopen = () => {
    if (eventSource !== source) return
    sseConnected.value = true
    reconnectAttempts = 0
  }

  source.onerror = () => {
    if (eventSource !== source) return
    sseConnected.value = false
    closeSource()
    scheduleReconnect()
  }

  for (const eventName of REALTIME_EVENT_NAMES) {
    source.addEventListener(eventName, (event: Event) => {
      if (eventSource !== source) return
      const message = event as MessageEvent
      sseConnected.value = true
      reconnectAttempts = 0
      lastEventAt.value = Date.now()
      dispatchRealtimeEvent(eventName, parseEventPayload(message.data))
    })
  }
}

function handleServerChanged(): void {
  if (stopped || !canUseEventSource()) return
  reconnectRealtimeEvents()
}

function attachServerListener(): void {
  if (serverListenerAttached || typeof window === 'undefined') return
  window.addEventListener(SERVER_CHANGED_EVENT, handleServerChanged)
  serverListenerAttached = true
}

function detachServerListener(): void {
  if (!serverListenerAttached || typeof window === 'undefined') return
  window.removeEventListener(SERVER_CHANGED_EVENT, handleServerChanged)
  serverListenerAttached = false
}

export function connectRealtimeEvents(): void {
  if (!canUseEventSource()) return
  stopped = false
  attachServerListener()
  if (eventSource || reconnectTimer !== null) return
  openConnection()
}

export function disconnectRealtimeEvents(): void {
  stopped = true
  clearReconnectTimer()
  closeSource()
  detachServerListener()
  reconnectAttempts = 0
  sseConnected.value = false
}

export function reconnectRealtimeEvents(): void {
  if (!canUseEventSource()) return
  stopped = false
  attachServerListener()
  reconnectAttempts = 0
  sseConnected.value = false
  openConnection()
}

function acquireConnection(): void {
  subscriberCount += 1
  connectRealtimeEvents()
}

function releaseConnection(): void {
  subscriberCount = Math.max(0, subscriberCount - 1)
  if (subscriberCount === 0) {
    disconnectRealtimeEvents()
  }
}

export function onRealtimeEvent<T = any>(
  types: RealtimeEventType | readonly RealtimeEventType[],
  handler: RealtimeEventHandler<T>,
): () => void {
  if (typeof window === 'undefined') {
    return () => {}
  }

  const typeSet = new Set<RealtimeEventType>(Array.isArray(types) ? types : [types])
  let active = true

  const listener = (event: Event) => {
    if (!active) return
    const detail = (event as CustomEvent<RealtimeEventDetail<T>>).detail
    if (!detail || !typeSet.has(detail.type)) return
    handler(detail.data, detail.type)
  }

  window.addEventListener(SSE_CUSTOM_EVENT, listener)
  acquireConnection()

  const stop = () => {
    if (!active) return
    active = false
    window.removeEventListener(SSE_CUSTOM_EVENT, listener)
    releaseConnection()
  }

  if (getCurrentScope()) {
    onScopeDispose(stop)
  }

  return stop
}

export function useRealtimeEvents() {
  let released = false
  acquireConnection()

  const stop = () => {
    if (released) return
    released = true
    releaseConnection()
  }

  if (getCurrentScope()) {
    onScopeDispose(stop)
  }

  return {
    sseConnected,
    lastEventAt,
    onRealtimeEvent,
    connect: connectRealtimeEvents,
    disconnect: stop,
    reconnect: reconnectRealtimeEvents,
  }
}

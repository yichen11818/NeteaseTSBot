import { getCsrfToken } from './session'
import { DEMO_MODE } from './demoMode'
import { currentServerId } from './servers'
import { parseApiErrorMessage } from './utils/apiError'

export { parseApiErrorMessage }

const RAW_API_BASE = import.meta.env?.VITE_API_BASE || '/api'
const DEFAULT_API_BASE = String(RAW_API_BASE).replace(/\/+$/, '')
const RAW_API_TOKEN = import.meta.env?.VITE_API_TOKEN || ''
const API_TOKEN = String(RAW_API_TOKEN).trim()

function apiBase(): string {
  const id = currentServerId()
  return id ? `/api/servers/${id}` : DEFAULT_API_BASE
}

export function apiUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) return path
  const normalized = path.startsWith('/') ? path : `/${path}`
  return `${apiBase()}${normalized}`
}

function buildHeaders(extraHeaders?: Record<string, string>, contentType?: string): Record<string, string> {
  const headers: Record<string, string> = { ...(extraHeaders || {}) }

  const hasAuthHeader = Object.keys(headers).some((key) => {
    const lower = key.toLowerCase()
    return lower === 'authorization' || lower === 'x-api-token'
  })

  if (API_TOKEN && !hasAuthHeader) {
    headers.Authorization = `Bearer ${API_TOKEN}`
  }

  const hasContentType = Object.keys(headers).some((key) => key.toLowerCase() === 'content-type')
  if (contentType && !hasContentType) {
    headers['Content-Type'] = contentType
  }

  const csrfToken = getCsrfToken()
  if (csrfToken && !Object.keys(headers).some((key) => key.toLowerCase() === 'x-csrf-token')) {
    headers['X-CSRF-Token'] = csrfToken
  }

  return headers
}

async function requestJson<T>(
  path: string,
  init: RequestInit,
): Promise<T> {
  if (DEMO_MODE) {
    const { demoRequest } = await import('./demo/api')
    return demoRequest(path, init) as T
  }
  const r = await fetch(`${apiBase()}${path}`, { ...init, credentials: 'include' })
  if (!r.ok) {
    const text = await r.text()
    throw new Error(parseApiErrorMessage(r.status, text))
  }
  return (await r.json()) as T
}

export async function apiGet<T>(path: string, extraHeaders?: Record<string, string>): Promise<T> {
  return await requestJson<T>(
    path,
    {
      headers: buildHeaders(extraHeaders),
    },
  )
}

export async function apiPost<T>(path: string, body: any, extraHeaders?: Record<string, string>): Promise<T> {
  return await requestJson<T>(
    path,
    {
      method: 'POST',
      headers: buildHeaders(extraHeaders, 'application/json'),
      body: JSON.stringify(body),
    },
  )
}

export async function apiPut<T>(path: string, body: any, extraHeaders?: Record<string, string>): Promise<T> {
  return await requestJson<T>(
    path,
    {
      method: 'PUT',
      headers: buildHeaders(extraHeaders, 'application/json'),
      body: JSON.stringify(body),
    },
  )
}

export async function apiDelete<T>(path: string, extraHeaders?: Record<string, string>): Promise<T> {
  return await requestJson<T>(
    path,
    {
      method: 'DELETE',
      headers: buildHeaders(extraHeaders),
    },
  )
}

export async function apiPutFile<T>(path: string, file: File, extraHeaders?: Record<string, string>): Promise<T> {
  return await requestJson<T>(
    path,
    {
      method: 'PUT',
      headers: buildHeaders(extraHeaders, file.type || 'application/octet-stream'),
      body: file,
    },
  )
}

export async function apiPostFile<T>(
  path: string,
  file: File,
  options?: {
    extraHeaders?: Record<string, string>
    onProgress?: (percent: number) => void
  },
): Promise<T> {
  if (DEMO_MODE) {
    const { demoRequest } = await import('./demo/api')
    return demoRequest(path, { method: 'POST', body: file }) as T
  }
  const headers = buildHeaders(options?.extraHeaders, file.type || 'application/octet-stream')
  if (typeof XMLHttpRequest === 'undefined') {
    return await requestJson<T>(path, { method: 'POST', headers, body: file })
  }
  return await new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${apiBase()}${path}`, true)
    xhr.withCredentials = true
    for (const [k, v] of Object.entries(headers)) {
      xhr.setRequestHeader(k, v)
    }
    xhr.upload.onprogress = (ev) => {
      if (ev.lengthComputable && ev.total > 0 && options?.onProgress) {
        options.onProgress(Math.min(100, Math.round((ev.loaded / ev.total) * 100)))
      }
    }
    xhr.onload = () => {
      const text = (xhr.responseText || '').trim()
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          resolve(JSON.parse(text) as T)
        } catch {
          reject(new Error('Invalid JSON response'))
        }
        return
      }
      reject(new Error(parseApiErrorMessage(xhr.status, text)))
    }
    xhr.onerror = () => reject(new Error('Network error during upload'))
    xhr.onabort = () => reject(new Error('Upload aborted'))
    xhr.send(file)
  })
}

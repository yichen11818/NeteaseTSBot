/* Minimal PWA service worker for TSBot.
 * Strictly bypasses all /api/ and /events (SSE) requests so API and realtime streams remain network-only.
 */
const CACHE_NAME = 'tsbot-static-v1'

self.addEventListener('install', (event) => {
  event.waitUntil(self.skipWaiting())
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))),
      )
      .then(() => self.clients.claim()),
  )
})

function shouldBypass(request, url) {
  if (request.method !== 'GET') return true
  if (url.origin !== self.location.origin) return true
  if (url.pathname === '/api' || url.pathname.startsWith('/api/')) return true
  if (url.pathname === '/events' || url.pathname.endsWith('/events')) return true
  if (url.pathname.endsWith('/servers.json')) return true
  const accept = request.headers.get('accept') || ''
  if (accept.includes('text/event-stream')) return true
  return false
}

function isCacheableStaticAsset(url) {
  return (
    url.pathname.includes('/assets/') ||
    url.pathname.endsWith('/favicon.svg') ||
    url.pathname.endsWith('/manifest.webmanifest')
  )
}

self.addEventListener('fetch', (event) => {
  const { request } = event
  let url
  try {
    url = new URL(request.url)
  } catch {
    return
  }

  if (shouldBypass(request, url)) {
    return
  }

  event.respondWith(
    fetch(request)
      .then((response) => {
        if (response && response.ok && response.type === 'basic' && isCacheableStaticAsset(url)) {
          const copy = response.clone()
          caches.open(CACHE_NAME).then((cache) => cache.put(request, copy)).catch(() => {})
        }
        return response
      })
      .catch(() => caches.match(request)),
  )
})

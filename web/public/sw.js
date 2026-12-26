// Lulu's offline shell: caches the app's own files so it opens instantly on the phone.
// Never caches /api/ (your data always comes live from the laptop).
const CACHE = 'lulu-shell-v4'

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(['/', '/manifest.webmanifest', '/icon-192.png'])))
  self.skipWaiting()
})

self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))))
  self.clients.claim()
})

self.addEventListener('fetch', e => {
  const url = new URL(e.request.url)
  if (e.request.method !== 'GET' || url.origin !== location.origin || url.pathname.startsWith('/api/')) return
  // Network first (so updates show up), cache as fallback when the laptop is unreachable.
  e.respondWith(
    fetch(e.request)
      .then(res => {
        if (res.ok) { const copy = res.clone(); caches.open(CACHE).then(c => c.put(e.request, copy)) }
        return res
      })
      .catch(() => caches.match(e.request).then(r => r || caches.match('/')))
  )
})
// Lulu's own notifications: the server encrypts each alert for this phone; show it, open Lulu on tap.
self.addEventListener('push', e => {
  let d = { title: 'Lulu', body: '' }
  try { d = { ...d, ...e.data.json() } } catch { if (e.data) d.body = e.data.text() }
  e.waitUntil(self.registration.showNotification(d.title, { body: d.body, icon: '/icon-192.png', badge: '/icon-192.png', data: { url: d.url || '/' } }))
})

self.addEventListener('notificationclick', e => {
  e.notification.close()
  const url = e.notification.data?.url || '/'
  e.waitUntil(self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(list => {
    for (const c of list) if ('focus' in c) { c.postMessage({ open: url }); return c.focus() }   // the open app goes to that page itself
    return self.clients.openWindow(url)
  }))
})
// Cups_Y1106

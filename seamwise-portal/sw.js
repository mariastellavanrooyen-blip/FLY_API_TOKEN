// Seamwise portal app: makes it installable and shows a friendly page when offline.
// Pages with client data are never stored on the device (they always come from the server),
// so nothing private stays behind on a shared phone or laptop.
const CACHE = 'seamwise-portal-v1';
const SHELL = ['offline.html', 'assets/portal.css?v=2', 'assets/app.js?v=1', 'assets/favicon.svg', 'assets/icons/icon-192.png', 'assets/icons/icon-512.png'];

self.addEventListener('install', e => e.waitUntil(caches.open(CACHE).then(c => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener('activate', e => e.waitUntil(
  caches.keys().then(keys => Promise.all(keys.filter(k => k.startsWith('seamwise-portal-') && k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim())
));
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== location.origin) return;
  if (req.mode === 'navigate') { e.respondWith(fetch(req).catch(() => caches.match('offline.html'))); return; }
  if (/\/assets\//.test(new URL(req.url).pathname)) e.respondWith(caches.match(req).then(hit => hit || fetch(req)));
});

/* 3odesic service worker (generated at build time from src/sw-template.js).
 * - Precaches the app, so it works offline. (Python runs on 3odesic.run, whose own service
 *   worker keeps it: see src/sw-run-template.js.)
 * - Adds cross-origin isolation headers (needed to interrupt runaway Python) on hosts that
 *   can't set them. */
const VERSION = '__VERSION__';
const CACHE = '3o-' + VERSION;
const PRECACHE = self.__PRECACHE__;

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches
      .open(CACHE)
      .then((cache) => cache.addAll(['./', ...PRECACHE]))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith('3o-') && k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

function isolate(response) {
  if (!response || response.status === 0 || response.type === 'opaque') return response;
  const headers = new Headers(response.headers);
  headers.set('Cross-Origin-Opener-Policy', 'same-origin');
  headers.set('Cross-Origin-Embedder-Policy', 'require-corp');
  headers.set('Cross-Origin-Resource-Policy', 'same-origin');
  return new Response(response.body, { status: response.status, statusText: response.statusText, headers });
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (req.mode === 'navigate') {
    // network first, so a new version shows up; the cached shell when offline. Only the app's
    // own page is kept: a link's page (/g/<id>) is the same app with the link's title in it.
    const root = url.pathname === new URL('./', self.location.href).pathname;
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res.ok && root) {
            const copy = res.clone();
            void caches.open(CACHE).then((c) => c.put('./', copy));
          }
          return isolate(res);
        })
        .catch(() => caches.open(CACHE).then((c) => c.match('./', { ignoreVary: true })).then(isolate)),
    );
    return;
  }
  event.respondWith(
    caches
      .open(CACHE)
      .then((c) => c.match(req, { ignoreSearch: true, ignoreVary: true }))
      .then((hit) => (hit ? isolate(hit) : fetch(req).then(isolate))),
  );
});

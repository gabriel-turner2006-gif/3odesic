/* 3odesic service worker (generated at build time from src/sw-template.js).
 * - Precaches the whole app, Python and numpy included, so it works offline.
 * - Caches other Python packages (scipy, scikit-learn, …) the first time a graph imports
 *   them, from 3odesic or the Pyodide CDN, in a cache that outlives app updates (package
 *   file names carry their version).
 * - Adds cross-origin isolation headers (needed to interrupt runaway Python) on hosts
 *   that can't set them. */
const VERSION = '__VERSION__';
const CACHE = '3o-' + VERSION;
const PRECACHE = self.__PRECACHE__;
const PACKAGES = '3o-packages';
const PACKAGE_FILE = /\/pyodide\/.*\.(whl|zip|tar|tgz)$/;
const CDN = 'https://cdn.jsdelivr.net';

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
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith('3o-') && k !== CACHE && k !== PACKAGES).map((k) => caches.delete(k))))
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

/** Cache-first for a package file; stored after the first successful download. */
function packageFile(req, wrap) {
  return caches.open(PACKAGES).then((c) =>
    c.match(req, { ignoreSearch: true, ignoreVary: true }).then((hit) =>
      hit
        ? wrap(hit)
        : fetch(req).then((res) => {
          if (res.ok) void c.put(req, res.clone());
          return wrap(res);
        }),
    ),
  );
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin === CDN && PACKAGE_FILE.test(url.pathname)) {
    event.respondWith(packageFile(req, (r) => r));
    return;
  }
  if (url.origin !== self.location.origin) return;
  if (req.mode === 'navigate') {
    // network first, so a new version shows up; the cached shell when offline
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res.ok) {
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
      .then((hit) => (hit ? isolate(hit) : PACKAGE_FILE.test(url.pathname) ? packageFile(req, isolate) : fetch(req).then(isolate))),
  );
});

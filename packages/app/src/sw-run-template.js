/* 3odesic.run service worker (generated at build time from src/sw-run-template.js).
 * Keeps Python for offline use: the frame, the worker and Pyodide with numpy on install, and
 * other packages (scipy, scikit-learn, …, from here or the Pyodide CDN) the first time a graph
 * imports them.
 * Graphs' code runs on this site and can write to its caches. So nothing is served from a cache
 * unless it matches this build's sha256 for it (or, for a package, the sha256 in Pyodide's
 * lockfile): one graph can't leave code behind for the next. */
const VERSION = '__VERSION__';
const CACHE = '3o-run-' + VERSION;
const PACKAGES = '3o-run-packages';
/** Each file kept on install (relative to this file), with its sha256. */
const FILES = self.__FILES__;
const APP_ORIGIN = '__APP_ORIGIN__';
const PACKAGE_FILE = /\/pyodide\/.*\.(whl|zip|tar|tgz)$/;
const CDN = 'https://cdn.jsdelivr.net';

const base = new URL('./', self.location.href);
const expected = new Map(Object.entries(FILES).map(([path, hash]) => [new URL(path, base).href, hash]));
const frameUrl = new URL('run.html', base).href;

async function sha256(buf) {
  const d = new Uint8Array(await crypto.subtle.digest('SHA-256', buf));
  return Array.from(d, (b) => b.toString(16).padStart(2, '0')).join('');
}

const TYPES = { html: 'text/html; charset=utf-8', js: 'text/javascript; charset=utf-8', mjs: 'text/javascript; charset=utf-8', json: 'application/json', wasm: 'application/wasm' };

/** The headers 3odesic.run sends, made here: those in a cache can't be trusted either. */
function headersFor(url) {
  const path = new URL(url).pathname;
  const ext = path.slice(path.lastIndexOf('.') + 1);
  const h = new Headers({ 'Content-Type': TYPES[ext] || 'application/octet-stream', 'Cross-Origin-Embedder-Policy': 'require-corp' });
  if (url === frameUrl) {
    const port = self.location.port;
    const ancestors = self.location.hostname === 'run.localhost' ? `http://localhost:${port} http://127.0.0.1:${port}` : APP_ORIGIN;
    h.set('Cross-Origin-Resource-Policy', 'cross-origin');
    h.set('Content-Security-Policy', `frame-ancestors ${ancestors}`);
  } else {
    h.set('Cross-Origin-Resource-Policy', new URL(url).origin === self.location.origin ? 'same-origin' : 'cross-origin');
  }
  return h;
}

/** A response from the cache, if what is there is exactly what should be. */
async function verified(cacheName, url, want) {
  const cache = await caches.open(cacheName);
  const hit = await cache.match(url, { ignoreSearch: true, ignoreVary: true });
  if (!hit) return null;
  const buf = await hit.arrayBuffer();
  if ((await sha256(buf)) === want) return new Response(buf, { status: 200, headers: headersFor(url) });
  await cache.delete(url, { ignoreSearch: true, ignoreVary: true });
  return null;
}

/** Download a file, and keep it if it is the one expected. (One that isn't, say from a newer
 * version, is still served: the network is trusted, only the caches aren't.) With `strict`, a
 * file that isn't the one expected is an error. */
async function download(cacheName, url, want, strict = false) {
  const res = await fetch(url, { cache: 'no-cache' });
  const buf = await res.arrayBuffer();
  const good = res.ok && (await sha256(buf)) === want;
  if (good) await (await caches.open(cacheName)).put(url, new Response(buf.slice(0), { status: 200 }));
  else if (strict) throw new Error(`${url} isn't the file this version expects`);
  return new Response(buf, { status: res.status, headers: headersFor(url) });
}

self.addEventListener('install', (event) => {
  event.waitUntil(Promise.all([...expected].map(([url, want]) => download(CACHE, url, want, true))).then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE && k !== PACKAGES).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

/** The sha256 of each package file, from Pyodide's lockfile (itself checked, above). */
let lockHashes = null;
async function packageHash(url) {
  if (!lockHashes) {
    const lockUrl = new URL('pyodide/pyodide-lock.json', base).href;
    const res = (await verified(CACHE, lockUrl, expected.get(lockUrl))) ?? (await download(CACHE, lockUrl, expected.get(lockUrl)));
    const lock = await res.json();
    const dir = new URL('pyodide/', base);
    lockHashes = new Map(Object.values(lock.packages).map((p) => [new URL(p.file_name, dir).href, p.sha256]));
  }
  return lockHashes.get(url);
}

async function packageFile(req) {
  const url = req.url.split('?')[0];
  const want = await packageHash(url);
  if (!want) return fetch(req);
  return (await verified(PACKAGES, url, want)) ?? download(PACKAGES, url, want);
}

async function file(req, url) {
  const want = expected.get(url);
  if (req.mode === 'navigate') {
    // the frame page: from the network when online, so a new version shows up straight away
    try {
      const res = await fetch(req);
      if (res.ok) {
        // with the headers that isolate it, also on hosts that don't send them
        const headers = new Headers(res.headers);
        for (const [k, v] of headersFor(url)) headers.set(k, v);
        return new Response(res.body, { status: res.status, statusText: res.statusText, headers });
      }
    } catch {
      // offline
    }
  }
  return (await verified(CACHE, url, want)) ?? download(CACHE, url, want);
}

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin === CDN && PACKAGE_FILE.test(url.pathname)) {
    event.respondWith(packageFile(req));
    return;
  }
  if (url.origin !== self.location.origin) return;
  const key = url.origin + url.pathname;
  if (expected.has(key)) event.respondWith(file(req, key));
  else if (PACKAGE_FILE.test(url.pathname)) event.respondWith(packageFile(req));
});

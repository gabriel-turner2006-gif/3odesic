import react from '@vitejs/plugin-react';
import { createHash } from 'node:crypto';
import { cpSync, existsSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { extname, join, normalize, relative, resolve, sep } from 'node:path';
import type { IncomingMessage, ServerResponse } from 'node:http';
import type { Plugin } from 'vite';
import { handle, type ShareEnv } from './worker/share.ts';
import { memoryBucket, sqliteDatabase } from './worker/sqlite.ts';
import { defineConfig } from 'vitest/config';

const THREO_SRC = resolve(import.meta.dirname, '../threo-py/src/threo');

// Cross-origin isolation lets the kernel be interrupted (SharedArrayBuffer) when code runs too long.
const ISOLATION_HEADERS = {
  'Cross-Origin-Opener-Policy': 'same-origin',
  'Cross-Origin-Embedder-Policy': 'require-corp',
  'Cross-Origin-Resource-Policy': 'same-origin',
};

function walk(dir: string, out: string[] = [], ext = '.py'): string[] {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) {
      // local/ is the `threo` command's server and _app/ the local build: not for the browser
      if (!['__pycache__', '_static', '_app', 'local'].includes(name)) walk(p, out, ext);
    } else if (name.endsWith(ext) && name !== '__main__.py') out.push(p);
  }
  return out;
}

/** `virtual:threo-sources`: the threo package's .py files, written into Pyodide at boot. */
function threoSources(): Plugin {
  const id = 'virtual:threo-sources';
  const resolved = '\0' + id;
  return {
    name: 'threo-sources',
    resolveId: (s) => (s === id ? resolved : null),
    load(s) {
      if (s !== resolved) return null;
      const files: Record<string, string> = {};
      const binary: Record<string, string> = {};
      const key = (p: string) => 'threo/' + relative(THREO_SRC, p).split('\\').join('/');
      for (const p of walk(THREO_SRC)) {
        this.addWatchFile(p);
        files[key(p)] = readFileSync(p, 'utf8');
      }
      // the pretrained models' weights (threo/_weights/*.npz)
      for (const p of walk(THREO_SRC, [], '.npz')) {
        this.addWatchFile(p);
        binary[key(p)] = readFileSync(p).toString('base64');
      }
      return `export default ${JSON.stringify(files)};\nexport const binary = ${JSON.stringify(binary)};`;
    },
    configureServer(server) {
      server.watcher.add(THREO_SRC);
      server.watcher.on('change', (file) => {
        if (file.startsWith(THREO_SRC) && (file.endsWith('.py') || file.endsWith('.npz'))) {
          const mod = server.moduleGraph.getModuleById(resolved);
          if (mod) server.moduleGraph.invalidateModule(mod);
          server.ws.send({ type: 'full-reload' });
        }
      });
    },
  };
}

/** `virtual:3o-channel`: how the page reaches Python. On the website, a frame from 3odesic.run
 * (the `run` build) that runs a Pyodide worker, so a graph's code can't reach the app's storage;
 * in the local app (`--mode localapp`), a WebSocket to the `threo` command, without the worker
 * at all. The dev server keeps a worker in the page itself. */
function channel(mode: string, command: string): Plugin {
  const name = mode === 'localapp' ? 'channel-socket.ts' : command === 'serve' ? 'channel-worker.ts' : 'channel-frame.ts';
  const file = resolve(import.meta.dirname, 'src/kernel', name);
  return {
    name: '3o-channel',
    enforce: 'pre',
    resolveId: (s) => (s === 'virtual:3o-channel' ? file : null),
  };
}

const PUBLIC = resolve(import.meta.dirname, 'public');
/** Where the `run` build goes: the files 3odesic.run serves. */
const RUN_OUT = resolve(import.meta.dirname, 'dist-run');

/** The app's public files: everything but Python, which 3odesic.run serves. */
function appPublic(): Plugin {
  return {
    name: '3o-app-public',
    apply: 'build',
    generateBundle() {
      for (const name of readdirSync(PUBLIC)) {
        if (name === 'pyodide' || statSync(join(PUBLIC, name)).isDirectory()) continue;
        this.emitFile({ type: 'asset', fileName: name, source: readFileSync(join(PUBLIC, name)) });
      }
    },
  };
}

/** The `run` build's extras: Pyodide, and how 3odesic.run serves its files. Only the frame page
 * may be put in a frame, and only by the app. */
function runFiles(appOrigin: string): Plugin {
  return {
    name: '3o-run-files',
    apply: 'build',
    writeBundle() {
      cpSync(join(PUBLIC, 'pyodide'), join(RUN_OUT, 'pyodide'), { recursive: true });
      for (const name of ['favicon.ico', 'favicon.svg']) cpSync(join(PUBLIC, name), join(RUN_OUT, name));
      writeFileSync(
        join(RUN_OUT, '_headers'),
        `# 3odesic.run: the frame the app runs Python in (src/run/frame.ts).
/run.html
  Cross-Origin-Embedder-Policy: require-corp
  Cross-Origin-Resource-Policy: cross-origin
  Content-Security-Policy: frame-ancestors ${appOrigin}
  Cache-Control: no-cache
/assets/*
  Cross-Origin-Embedder-Policy: require-corp
  Cross-Origin-Resource-Policy: same-origin
/pyodide/*
  Cross-Origin-Resource-Policy: same-origin
/sw.js
  Cache-Control: no-cache
`,
      );
      writeFileSync(join(RUN_OUT, '_redirects'), `/ ${appOrigin}/ 301\n`);
    },
  };
}

const TYPES: Record<string, string> = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.json': 'application/json',
  '.wasm': 'application/wasm',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon',
};

/** `vite preview` serves the `run` build too, as run.localhost (another site to the browser),
 * with the headers 3odesic.run sends. */
function runPreview(): Plugin {
  return {
    name: '3o-run-preview',
    configurePreviewServer(server) {
      server.middlewares.use((req, res, next) => {
        const host = req.headers.host ?? '';
        if (!host.startsWith('run.localhost')) return next();
        const path = decodeURIComponent((req.url ?? '/').split('?')[0]);
        const file = normalize(join(RUN_OUT, path));
        if (!file.startsWith(RUN_OUT + sep) || !existsSync(file) || statSync(file).isDirectory()) {
          res.statusCode = 404;
          res.end('not found');
          return;
        }
        const port = host.split(':')[1] ?? '';
        res.setHeader('Content-Type', TYPES[extname(file)] ?? 'application/octet-stream');
        res.setHeader('Cross-Origin-Embedder-Policy', 'require-corp');
        res.setHeader('Cross-Origin-Opener-Policy', 'unsafe-none');
        if (path === '/run.html') {
          res.setHeader('Cross-Origin-Resource-Policy', 'cross-origin');
          res.setHeader('Content-Security-Policy', `frame-ancestors http://localhost:${port} http://127.0.0.1:${port}`);
          res.setHeader('Cache-Control', 'no-cache');
        } else {
          res.setHeader('Cross-Origin-Resource-Policy', 'same-origin');
        }
        res.end(readFileSync(file));
      });
    },
  };
}

/** Share links (worker/share.ts) in `vite` and `vite preview`, as the 3odesic Worker answers
 * them, with D1 on Node's SQLite and R2 in memory: links last until the server stops. */
function shareLinks(): Plugin {
  type Middleware = (req: IncomingMessage, res: ServerResponse, next: () => void) => void;
  const middleware = (indexHtml: (url: string) => Promise<string>): Middleware => {
    let env: Promise<ShareEnv> | null = null;
    return (req, res, next) => {
      const host = req.headers.host ?? '';
      const path = (req.url ?? '/').split('?')[0];
      if (host.startsWith('run.localhost') || !(path.startsWith('/api/') || path.startsWith('/g/'))) return next();
      env ??= sqliteDatabase().then((DB) => ({
        DB,
        GRAPHS: memoryBucket(),
        ASSETS: { fetch: async (r: Request) => new Response(await indexHtml(new URL(r.url).pathname)) },
      }));
      void (async () => {
        const chunks: Buffer[] = [];
        for await (const chunk of req) chunks.push(chunk as Buffer);
        const headers = new Headers();
        for (const [k, v] of Object.entries(req.headers)) if (typeof v === 'string') headers.set(k, v);
        headers.set('CF-Connecting-IP', req.socket.remoteAddress ?? 'unknown');
        const body = chunks.length && req.method !== 'GET' && req.method !== 'HEAD' ? Buffer.concat(chunks) : undefined;
        const request = new Request(`http://${host}${req.url}`, { method: req.method, headers, body });
        let out: Response | null;
        try {
          out = await handle(request, await env);
        } catch (e) {
          out = new Response(`Share links need Node's SQLite: run with NODE_OPTIONS=--experimental-sqlite (Node before 22.13). ${(e as Error).message}`, { status: 503 });
        }
        if (!out) return next();
        res.statusCode = out.status;
        out.headers.forEach((v, k) => res.setHeader(k, v));
        res.end(Buffer.from(await out.arrayBuffer()));
      })().catch(next);
    };
  };
  return {
    name: '3o-share-links',
    configureServer(server) {
      server.middlewares.use(middleware((url) => server.transformIndexHtml(url, readFileSync(resolve(import.meta.dirname, 'index.html'), 'utf8'))));
    },
    configurePreviewServer(server) {
      server.middlewares.use(middleware(async () => readFileSync(resolve(import.meta.dirname, 'dist/index.html'), 'utf8')));
    },
  };
}

/** The local app's extras: its icons (not the whole public folder, which holds Pyodide), and no
 * web app manifest (the address carries a one-time token, so it can't be installed). */
function localApp(): Plugin {
  const pub = resolve(import.meta.dirname, 'public');
  return {
    name: '3o-local-app',
    apply: 'build',
    transformIndexHtml: (html) => html.replace(/\s*<link rel="manifest"[^>]*>/, ''),
    generateBundle() {
      for (const name of ['favicon.ico', 'favicon.svg', 'apple-touch-icon.png']) {
        this.emitFile({ type: 'asset', fileName: name, source: readFileSync(join(pub, name)) });
      }
    },
  };
}

/** Builds sw.js with the list of the files to keep for offline use: for the app, all of it;
 * for 3odesic.run (`run`), the frame, the worker and Python's boot files (numpy included),
 * each with its sha256, which its service worker checks before serving anything from a cache. */
function serviceWorker(kind: 'app' | 'run', appOrigin: string): Plugin {
  let outDir = 'dist';
  return {
    name: '3o-service-worker',
    apply: 'build',
    configResolved(c) {
      outDir = c.build.outDir;
    },
    closeBundle() {
      const root = resolve(import.meta.dirname, outDir);
      const files: string[] = [];
      const visit = (dir: string) => {
        for (const name of readdirSync(dir)) {
          const p = join(dir, name);
          if (statSync(p).isDirectory()) visit(p);
          else if (!name.startsWith('.') && !['sw.js', '_headers', '_redirects'].includes(name)) files.push(p);
        }
      };
      visit(root);
      // Python packages beyond the boot set are kept on first use, not on install.
      const bootList = join(root, 'pyodide', '.boot.json');
      if (existsSync(bootList)) {
        const boot = new Set((JSON.parse(readFileSync(bootList, 'utf8')) as string[]).map((f) => join(root, 'pyodide', f)));
        const pyDir = join(root, 'pyodide') + sep;
        for (let i = files.length - 1; i >= 0; i--) if (files[i].startsWith(pyDir) && !boot.has(files[i])) files.splice(i, 1);
      }
      const url = (p: string) => './' + relative(root, p).split('\\').join('/');
      const version = createHash('sha256');
      let sw: string;
      if (kind === 'run') {
        const hashes: Record<string, string> = {};
        for (const p of files) {
          hashes[url(p)] = createHash('sha256').update(readFileSync(p)).digest('hex');
          version.update(url(p) + hashes[url(p)]);
        }
        sw = readFileSync(resolve(import.meta.dirname, 'src/sw-run-template.js'), 'utf8')
          .replace('self.__FILES__', JSON.stringify(hashes))
          .replace('__APP_ORIGIN__', appOrigin);
      } else {
        for (const p of files) version.update(p + statSync(p).size + statSync(p).mtimeMs);
        sw = readFileSync(resolve(import.meta.dirname, 'src/sw-template.js'), 'utf8').replace('self.__PRECACHE__', JSON.stringify(files.map(url)));
      }
      writeFileSync(join(root, 'sw.js'), sw.replace('__VERSION__', version.digest('hex').slice(0, 12)));
    },
  };
}

/** The threo package serves the local build from here (see threo/local/server.py). */
const LOCAL_OUT = resolve(import.meta.dirname, '../threo-py/src/threo/_app');

export default defineConfig(({ mode, command }) => {
  const local = mode === 'localapp';
  /** The `run` build: what 3odesic.run serves (the frame Python runs in). */
  const run = mode === 'run';
  const appOrigin = process.env.VITE_APP_ORIGIN ?? 'https://3odesic.com';
  const extras = local ? [localApp()] : run ? [runFiles(appOrigin), serviceWorker('run', appOrigin)] : [appPublic(), serviceWorker('app', appOrigin), runPreview(), shareLinks()];
  return {
    base: './',
    plugins: [react(), threoSources(), channel(mode, command), ...extras],
    // the threo sources go to the Python worker, not into the page's bundle
    worker: { format: 'es', plugins: () => [threoSources()] },
    server: { headers: ISOLATION_HEADERS, port: 5173 },
    preview: { headers: ISOLATION_HEADERS },
    optimizeDeps: { exclude: ['pyodide'] },
    build: {
      target: 'es2022',
      chunkSizeWarningLimit: 1500,
      // the public folder holds Python, which only 3odesic.run serves: each build takes its part
      copyPublicDir: false,
      ...(local ? { outDir: LOCAL_OUT, emptyOutDir: true } : {}),
      ...(run ? { outDir: RUN_OUT, emptyOutDir: true, rollupOptions: { input: resolve(import.meta.dirname, 'run.html') } } : {}),
    },
    test: {
      environment: 'node',
      include: ['src/**/*.test.ts', 'worker/**/*.test.ts'],
      // the share links' tests use Node's SQLite for D1 (flagged before Node 22.13)
      execArgv: ['--experimental-sqlite', '--disable-warning=ExperimentalWarning'],
    },
  };
});

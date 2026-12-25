import react from '@vitejs/plugin-react';
import { createHash } from 'node:crypto';
import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { join, relative, resolve, sep } from 'node:path';
import type { Plugin } from 'vite';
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

/** `virtual:3o-channel`: how the page reaches Python. A Pyodide worker on the website; in the
 * local app (`--mode localapp`), a WebSocket to the `threo` command, without the worker at all. */
function channel(mode: string): Plugin {
  const file = resolve(import.meta.dirname, 'src/kernel', mode === 'localapp' ? 'channel-socket.ts' : 'channel-worker.ts');
  return {
    name: '3o-channel',
    enforce: 'pre',
    resolveId: (s) => (s === 'virtual:3o-channel' ? file : null),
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

/** Builds sw.js with the list of every emitted file, so the whole app (Python included) works offline. */
function serviceWorker(): Plugin {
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
          else if (!name.startsWith('.') && name !== 'sw.js' && name !== '_headers') files.push(p);
        }
      };
      visit(root);
      // Python packages beyond the boot set are cached on first use, not on install.
      const bootList = join(root, 'pyodide', '.boot.json');
      if (existsSync(bootList)) {
        const boot = new Set((JSON.parse(readFileSync(bootList, 'utf8')) as string[]).map((f) => join(root, 'pyodide', f)));
        const pyDir = join(root, 'pyodide') + sep;
        for (let i = files.length - 1; i >= 0; i--) if (files[i].startsWith(pyDir) && !boot.has(files[i])) files.splice(i, 1);
      }
      const h = createHash('sha256');
      const urls = files.map((p) => {
        h.update(p);
        h.update(String(statSync(p).size));
        h.update(String(statSync(p).mtimeMs));
        return './' + relative(root, p).split('\\').join('/');
      });
      const template = readFileSync(resolve(import.meta.dirname, 'src/sw-template.js'), 'utf8');
      const sw = template
        .replace('self.__PRECACHE__', JSON.stringify(urls))
        .replace('__VERSION__', h.digest('hex').slice(0, 12));
      writeFileSync(join(root, 'sw.js'), sw);
    },
  };
}

/** The threo package serves the local build from here (see threo/local/server.py). */
const LOCAL_OUT = resolve(import.meta.dirname, '../threo-py/src/threo/_app');

export default defineConfig(({ mode }) => {
  const local = mode === 'localapp';
  return {
    base: './',
    plugins: [react(), threoSources(), channel(mode), ...(local ? [localApp()] : [serviceWorker()])],
    // the threo sources go to the Python worker, not into the page's bundle
    worker: { format: 'es', plugins: () => [threoSources()] },
    server: { headers: ISOLATION_HEADERS, port: 5173 },
    preview: { headers: ISOLATION_HEADERS },
    optimizeDeps: { exclude: ['pyodide'] },
    build: {
      target: 'es2022',
      chunkSizeWarningLimit: 1500,
      ...(local ? { outDir: LOCAL_OUT, emptyOutDir: true, copyPublicDir: false } : {}),
    },
    test: { environment: 'node', include: ['src/**/*.test.ts'] },
  };
});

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

function walk(dir: string, out: string[] = []): string[] {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) {
      if (name !== '__pycache__' && name !== '_static') walk(p, out);
    } else if (name.endsWith('.py')) out.push(p);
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
      for (const p of walk(THREO_SRC)) {
        this.addWatchFile(p);
        files['threo/' + relative(THREO_SRC, p).split('\\').join('/')] = readFileSync(p, 'utf8');
      }
      return `export default ${JSON.stringify(files)};`;
    },
    configureServer(server) {
      server.watcher.add(THREO_SRC);
      server.watcher.on('change', (file) => {
        if (file.startsWith(THREO_SRC) && file.endsWith('.py')) {
          const mod = server.moduleGraph.getModuleById(resolved);
          if (mod) server.moduleGraph.invalidateModule(mod);
          server.ws.send({ type: 'full-reload' });
        }
      });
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

export default defineConfig({
  base: './',
  plugins: [react(), threoSources(), serviceWorker()],
  // the threo sources go to the Python worker, not into the page's bundle
  worker: { format: 'es', plugins: () => [threoSources()] },
  server: { headers: ISOLATION_HEADERS, port: 5173 },
  preview: { headers: ISOLATION_HEADERS },
  optimizeDeps: { exclude: ['pyodide'] },
  build: { target: 'es2022', chunkSizeWarningLimit: 1500 },
  test: { environment: 'node', include: ['src/**/*.test.ts'] },
});

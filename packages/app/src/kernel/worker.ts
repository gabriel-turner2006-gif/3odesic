/// <reference lib="webworker" />
/**
 * The Python side of 3odesic: Pyodide + numpy + threo, running threo.kernel.Kernel.
 * Messages are queued and coalesced (only the newest edit / drag / viewport matters), then
 * handed to the kernel one at a time.
 */
import threoSources from 'virtual:threo-sources';
import type { FromWorker, KernelMsg, SyncCell, ToWorker } from './protocol';

declare const self: DedicatedWorkerGlobalScope;

interface PyProxy {
  toJs(opts?: unknown): unknown;
  destroy(): void;
  (...args: unknown[]): unknown;
  handle(msg: unknown): Promise<unknown>;
}
interface Pyodide {
  loadPackage(names: string[] | string): Promise<unknown>;
  loadPackagesFromImports(code: string, opts?: { messageCallback?: (m: string) => void; errorCallback?: (m: string) => void }): Promise<unknown>;
  runPython(code: string): unknown;
  runPythonAsync(code: string): Promise<unknown>;
  toPy(v: unknown): PyProxy;
  setInterruptBuffer(buf: Uint8Array): void;
  FS: { mkdirTree(p: string): void; writeFile(p: string, data: string): void };
  globals: { get(name: string): PyProxy; set(name: string, v: unknown): void };
}

const post = (m: FromWorker, transfer: Transferable[] = []) => self.postMessage(m, transfer);

let py: Pyodide | null = null;
let kernel: PyProxy | null = null;
let interrupt: Uint8Array | null = null;
const queue: KernelMsg[] = [];
let pumping = false;

self.onmessage = (e: MessageEvent<ToWorker>) => {
  const m = e.data;
  if (m.type === 'init') void boot(threoSources, m.interrupt, m.seed, m.base);
  else if (m.type === 'msg') enqueue(m.msg);
  else if (m.type === 'call') void call(m.id, m.fn, m.args);
};

async function boot(files: Record<string, string>, buf: SharedArrayBuffer | null, seed: number, base: string) {
  try {
    post({ type: 'boot', stage: 'Loading Python…' });
    const url = new URL('pyodide/', base).href; // `base` is absolute (resolved against the page)
    const mod = (await import(/* @vite-ignore */ url + 'pyodide.mjs')) as {
      loadPyodide(cfg: Record<string, unknown>): Promise<Pyodide>;
    };
    py = await mod.loadPyodide({
      indexURL: url,
      packageBaseUrl: url,
      stdout: (s: string) => post({ type: 'log', text: s }),
      stderr: (s: string) => post({ type: 'log', text: s }),
    });
    post({ type: 'boot', stage: 'Loading numpy…' });
    await py.loadPackage(['numpy']);
    post({ type: 'boot', stage: 'Starting threo…' });
    const root = '/home/pyodide/lib';
    for (const [path, src] of Object.entries(files)) {
      const full = `${root}/${path}`;
      py.FS.mkdirTree(full.slice(0, full.lastIndexOf('/')));
      py.FS.writeFile(full, src);
    }
    if (buf) {
      interrupt = new Uint8Array(buf);
      py.setInterruptBuffer(interrupt);
    }
    py.globals.set('_3o_emit', emit);
    py.globals.set('_3o_cell_start', (id: string) => post({ type: 'cell-start', id }));
    py.runPython(`
import sys
sys.path.insert(0, ${JSON.stringify(root)})
import threo
from threo.kernel import Kernel, api_reference, preimport as _3o_preimport
import json as _json
_3o_kernel = Kernel(emit=_3o_emit, seed=${Math.floor(seed)}, on_cell_start=_3o_cell_start)
`);
    kernel = py.globals.get('_3o_kernel');
    const version = String(py.runPython('sys.version.split()[0]'));
    post({ type: 'ready', python: version });
    // the reference waits until the graph has drawn (or a moment has passed)
    setTimeout(sendManifest, 2000);
    void pump();
  } catch (err) {
    post({ type: 'boot-error', error: String((err as Error)?.stack || err) });
  }
}

/** Called from Python with the update JSON and a list of raw array buffers. */
function emit(text: string, bufs: PyProxy) {
  const raw = (bufs.toJs() as Uint8Array[]).map((u8) => u8.buffer.slice(u8.byteOffset, u8.byteOffset + u8.byteLength) as ArrayBuffer);
  const hydrate = (v: unknown): unknown => {
    if (Array.isArray(v)) return v.map(hydrate);
    if (v && typeof v === 'object') {
      const o = v as Record<string, unknown>;
      if ('$buf' in o) {
        const b = raw[o.$buf as number];
        return o.dtype === 'u8' ? new Uint8Array(b) : new Float64Array(b);
      }
      const out: Record<string, unknown> = {};
      for (const k in o) out[k] = hydrate(o[k]);
      return out;
    }
    return v;
  };
  const update = hydrate(JSON.parse(text));
  post({ type: 'update', update: update as never }, raw);
}

function enqueue(m: KernelMsg) {
  // Coalesce: keep only the newest message of the same kind where older ones are obsolete.
  for (let i = queue.length - 1; i >= 0; i--) {
    const q = queue[i];
    const obsolete =
      (m.type === 'sync' && q.type === 'sync' && (q.origin !== 'explicit' || m.origin === 'explicit')) ||
      (m.type === 'viewport' && q.type === 'viewport') ||
      (m.type === 'drag' && q.type === 'drag' && q.phase === 'move' && q.id === m.id && q.index === m.index) ||
      (m.type === 'widget' && q.type === 'widget' && q.id === m.id && m.value !== undefined && q.value !== undefined);
    if (obsolete) {
      if (m.type === 'sync' && q.type === 'sync' && q.timeouts?.length) {
        m = { ...m, timeouts: [...new Set([...(m.timeouts ?? []), ...q.timeouts])] };
      }
      queue.splice(i, 1);
    }
  }
  queue.push(m);
  void pump();
}

let manifestSent = false;

/** The threo reference for the Reference page, editor hovers and completions. */
function sendManifest() {
  if (manifestSent || !py) return;
  manifestSent = true;
  const reference = JSON.parse(String(py.runPython('_json.dumps(api_reference())')));
  post({ type: 'manifest', manifest: reference.entries, categories: reference.categories });
}

async function pump() {
  if (pumping || !kernel || !py) return;
  pumping = true;
  let handled = 0;
  try {
    while (queue.length) {
      handled++;
      const m = queue.shift()!;
      if (interrupt) interrupt[0] = 0;
      if (m.type === 'sync') await preparePackages(m.cells);
      const origin = 'origin' in m ? m.origin : m.type === 'drag' ? 'drag' : m.type === 'widget' ? 'widget' : m.type;
      post({ type: 'busy', origin });
      const pyMsg = py.toPy(m);
      try {
        await kernel.handle(pyMsg);
      } catch (err) {
        post({ type: 'log', text: `kernel error: ${String((err as Error)?.message || err)}` });
      } finally {
        pyMsg.destroy();
      }
      post({ type: 'idle' });
    }
  } finally {
    pumping = false;
    if (handled) sendManifest();
  }
}

/** Cell code whose imports are loaded, by cell id. */
const prepared = new Map<string, string>();

/**
 * Before cells run: load the Python packages that new or edited cells import (scipy,
 * scikit-learn, … from 3odesic, anything else in the Pyodide distribution from its CDN), then
 * import them once. Neither counts against the time limit for runs started by typing, and the
 * top bar says what is loading.
 */
async function preparePackages(cells: SyncCell[]) {
  if (!py) return;
  const fresh = cells.filter((c) => c.kind === 'code' && prepared.get(c.id) !== c.code);
  let shown = false;
  const show = (text: string) => {
    shown = true;
    post({ type: 'packages', text });
  };
  const preimport = py.globals.get('_3o_preimport');
  try {
    for (const c of fresh) {
      prepared.set(c.id, c.code);
      if (!/\bimport\b/.test(c.code)) continue;
      let failed = false;
      await py.loadPackagesFromImports(c.code, {
        messageCallback: (msg) => {
          if (msg.startsWith('Loading ')) show(msg + '…');
        },
        errorCallback: (msg) => {
          failed = true;
          post({ type: 'log', text: msg });
        },
      });
      if (failed) prepared.delete(c.id); // try again on the next change (e.g. back online)
      preimport(c.code, (name: string) => show(`Importing ${name}…`));
    }
  } catch (err) {
    post({ type: 'log', text: `loading packages: ${String((err as Error)?.message || err)}` });
  } finally {
    preimport.destroy();
    if (shown) post({ type: 'packages', text: null });
  }
}

async function call(id: number, fn: string, args: unknown[]) {
  if (!kernel || !py) {
    post({ type: 'reply', id, error: 'kernel not ready' });
    return;
  }
  const pyMsg = py.toPy({ type: 'call', fn, args });
  try {
    const value = await kernel.handle(pyMsg);
    post({ type: 'reply', id, value: String(value) });
  } catch (err) {
    post({ type: 'reply', id, error: String((err as Error)?.message || err) });
  } finally {
    pyMsg.destroy();
  }
}

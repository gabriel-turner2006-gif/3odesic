/**
 * The frame Python runs in, on 3odesic.run. It starts the Pyodide worker and passes messages
 * between it and the app's page, and nothing else: it keeps no data, and it takes orders only
 * from the app. Whatever comes from the worker is the graph's own code talking, and the app
 * treats it as such.
 */
import type { ToWorker } from '../kernel/protocol';
import { parentAllowed } from './origins';

const parent = new URLSearchParams(location.search).get('parent') ?? '';

/** Every ArrayBuffer in a message, so they move to the page instead of being copied. */
function buffers(value: unknown, out: Transferable[] = [], depth = 0): Transferable[] {
  if (depth > 12 || value === null || typeof value !== 'object') return out;
  if (value instanceof ArrayBuffer) {
    if (!out.includes(value)) out.push(value);
  } else if (ArrayBuffer.isView(value)) {
    if (value.buffer instanceof ArrayBuffer && !out.includes(value.buffer)) out.push(value.buffer);
  } else if (Array.isArray(value)) {
    for (const v of value) buffers(v, out, depth + 1);
  } else {
    for (const v of Object.values(value)) buffers(v, out, depth + 1);
  }
  return out;
}

function start(): void {
  const send = (m: unknown, transfer: Transferable[] = []) => window.parent.postMessage(m, parent, transfer);
  // with SharedArrayBuffer, runaway code is interrupted rather than Python restarted
  const flag = globalThis.crossOriginIsolated && typeof SharedArrayBuffer !== 'undefined' ? new Uint8Array(new SharedArrayBuffer(1)) : null;
  let worker: Worker | null = null;

  window.addEventListener('message', (e: MessageEvent) => {
    if (e.source !== window.parent || e.origin !== parent) return;
    const m = e.data as { type?: string; seed?: number } | null;
    if (m?.type === 'init' && !worker) {
      worker = new Worker(new URL('../kernel/worker.ts', import.meta.url), { type: 'module' });
      worker.onmessage = (w) => {
        try {
          send(w.data, buffers(w.data));
        } catch {
          send(w.data); // something in it can't move: copy it
        }
      };
      worker.onerror = (err) => send({ type: 'boot-error', error: String(err.message || err) });
      const init: ToWorker = { type: 'init', interrupt: flag ? (flag.buffer as SharedArrayBuffer) : null, seed: Number(m.seed) || 0, base: new URL('./', location.href).href };
      worker.postMessage(init);
    } else if ((m?.type === 'msg' || m?.type === 'call') && worker) {
      worker.postMessage(m);
    } else if (m?.type === 'interrupt' && flag) {
      flag[0] = 2;
    }
  });

  if (import.meta.env.PROD && 'serviceWorker' in navigator) {
    // keeps Python for offline use; it checks every file it serves against the build's own list
    void navigator.serviceWorker.register('./sw.js').catch(() => {});
  }
  send({ type: 'frame-ready', interruptible: flag !== null });
}

if (window.parent !== window && parentAllowed(parent)) start();
else document.body.textContent = 'This page runs Python for 3odesic.com.';

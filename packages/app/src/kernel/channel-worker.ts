import type { Channel, ChannelEvents } from './channel';
import type { FromWorker, ToWorker } from './protocol';

/** Pyodide can be interrupted only when the page is cross-origin isolated (SharedArrayBuffer). */
export const INTERRUPTIBLE = typeof SharedArrayBuffer !== 'undefined' && globalThis.crossOriginIsolated === true;

/** Python in a Web Worker (Pyodide), as on 3odesic.com. */
export function openChannel(seed: number, events: ChannelEvents): Channel {
  const sab = INTERRUPTIBLE ? new SharedArrayBuffer(1) : null;
  const flag = sab ? new Uint8Array(sab) : null;
  const worker = new Worker(new URL('./worker.ts', import.meta.url), { type: 'module' });
  const post = (m: ToWorker) => worker.postMessage(m);
  worker.onmessage = (e: MessageEvent<FromWorker>) => events.message(e.data);
  worker.onerror = (e) => events.error(String(e.message || e));
  post({ type: 'init', interrupt: sab, seed, base: new URL(import.meta.env.BASE_URL, document.baseURI).href });
  return {
    send: (msg) => post({ type: 'msg', msg }),
    call: (id, fn, args) => post({ type: 'call', id, fn, args }),
    interrupt() {
      if (!flag) return false;
      flag[0] = 2;
      return true;
    },
    close: () => worker.terminate(),
  };
}

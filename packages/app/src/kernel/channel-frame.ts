import { runOrigin } from '../run/origins';
import type { Channel, ChannelEvents } from './channel';
import type { FromWorker, KernelMsg } from './protocol';

/** Runaway Python can be interrupted when this page is cross-origin isolated: the frame then
 * is too (it is allowed to be), and can share memory with its worker. */
export const INTERRUPTIBLE = typeof SharedArrayBuffer !== 'undefined' && globalThis.crossOriginIsolated === true;

type ToFrame = { type: 'init'; seed: number } | { type: 'msg'; msg: KernelMsg } | { type: 'call'; id: number; fn: string; args: unknown[] } | { type: 'interrupt' };

/** A frame that never answers: offline on a first visit, or blocked. */
const FRAME_TIMEOUT = 30_000;

/**
 * Python in a frame from 3odesic.run (src/run/frame.ts), as on 3odesic.com. A graph's code
 * runs on that other site, so it can't reach this page's storage: the graphs and files kept
 * here. Everything that comes back is data from that code, and is handled as such.
 */
export function openChannel(seed: number, events: ChannelEvents): Channel {
  const origin = runOrigin();
  const frame = document.createElement('iframe');
  frame.src = `${origin}/run.html?parent=${encodeURIComponent(location.origin)}`;
  frame.allow = 'cross-origin-isolated';
  frame.title = 'Python';
  frame.tabIndex = -1;
  frame.setAttribute('aria-hidden', 'true');
  frame.dataset.testid = 'python-frame';
  // on screen (1 px, see-through): browsers slow down frames that are hidden
  frame.style.cssText = 'position:fixed;right:0;bottom:0;width:1px;height:1px;border:0;opacity:0;pointer-events:none';

  let ready = false;
  let interruptible = false;
  const pending: ToFrame[] = [];
  const post = (m: ToFrame) => {
    if (ready && frame.contentWindow) frame.contentWindow.postMessage(m, origin);
    else pending.push(m);
  };
  const onMessage = (e: MessageEvent) => {
    if (e.source !== frame.contentWindow || e.origin !== origin) return;
    const d = e.data as { type?: unknown; interruptible?: unknown } | null;
    if (!d || typeof d !== 'object' || typeof d.type !== 'string') return;
    if (d.type === 'frame-ready') {
      if (ready) return;
      ready = true;
      clearTimeout(timer);
      interruptible = d.interruptible === true;
      frame.contentWindow!.postMessage({ type: 'init', seed } satisfies ToFrame, origin);
      for (const m of pending.splice(0)) frame.contentWindow!.postMessage(m, origin);
      return;
    }
    events.message(d as FromWorker);
  };
  window.addEventListener('message', onMessage);
  const timer = setTimeout(() => {
    if (!ready) events.error(`Couldn't start Python: ${new URL(origin).host} didn't answer. Check the connection and reload.`);
  }, FRAME_TIMEOUT);
  document.body.appendChild(frame);

  return {
    send: (msg) => post({ type: 'msg', msg }),
    call: (id, fn, args) => post({ type: 'call', id, fn, args }),
    interrupt() {
      if (!ready || !interruptible) return false;
      post({ type: 'interrupt' });
      return true;
    },
    close() {
      clearTimeout(timer);
      window.removeEventListener('message', onMessage);
      frame.remove();
    },
  };
}

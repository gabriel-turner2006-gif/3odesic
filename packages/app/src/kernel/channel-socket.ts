import { TOKEN } from '../local';
import type { Channel, ChannelEvents } from './channel';
import { decodeUpdate } from './hydrate';
import type { FromWorker, KernelUpdate } from './protocol';

/** The computer's own Python can always be interrupted. */
export const INTERRUPTIBLE = true;

/** Python on this computer, through the `threo` command's WebSocket (threo/local/server.py). */
export function openChannel(seed: number, events: ChannelEvents): Channel {
  const url = new URL('ws', location.href);
  url.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
  url.search = `?token=${encodeURIComponent(TOKEN)}`;
  const sock = new WebSocket(url);
  sock.binaryType = 'arraybuffer';
  const waiting: string[] = [];
  let done = false;
  const fail = (text: string) => {
    if (done) return;
    done = true;
    events.error(text);
  };
  const send = (m: object) => {
    const text = JSON.stringify(m);
    if (sock.readyState === WebSocket.OPEN) sock.send(text);
    else if (sock.readyState === WebSocket.CONNECTING) waiting.push(text);
  };
  sock.onopen = () => {
    sock.send(JSON.stringify({ type: 'init', seed }));
    for (const text of waiting) sock.send(text);
    waiting.length = 0;
  };
  sock.onmessage = (e: MessageEvent<string | ArrayBuffer>) => {
    if (typeof e.data !== 'string') {
      events.message({ type: 'update', update: decodeUpdate(e.data) as KernelUpdate });
      return;
    }
    const m = JSON.parse(e.data) as FromWorker | { type: 'replaced' };
    if (m.type === 'replaced') fail('This graph was opened in another tab. Reload this tab to use it here instead.');
    else events.message(m);
  };
  sock.onclose = () => fail('Python stopped: the threo command is no longer running. Run it again to carry on.');
  return {
    send: (msg) => send({ type: 'msg', msg }),
    call: (id, fn, args) => send({ type: 'call', id, fn, args }),
    interrupt() {
      send({ type: 'interrupt' });
      return true;
    },
    close() {
      done = true;
      sock.close();
    },
  };
}

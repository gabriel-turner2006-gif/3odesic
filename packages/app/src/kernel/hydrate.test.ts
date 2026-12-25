import { describe, expect, it } from 'vitest';
import { decodeUpdate } from './hydrate';

/** Builds a frame the way threo/local/server.py's Socket.send_update does. */
function frame(update: unknown, bufs: Uint8Array[]): ArrayBuffer {
  const enc = new TextEncoder();
  const header = enc.encode(JSON.stringify(update));
  const sizes = enc.encode(JSON.stringify(bufs.map((b) => b.byteLength)));
  const out = new Uint8Array(8 + header.length + sizes.length + bufs.reduce((n, b) => n + b.byteLength, 0));
  const view = new DataView(out.buffer);
  view.setUint32(0, header.length, true);
  view.setUint32(4, sizes.length, true);
  out.set(header, 8);
  out.set(sizes, 8 + header.length);
  let off = 8 + header.length + sizes.length;
  for (const b of bufs) {
    out.set(b, off);
    off += b.byteLength;
  }
  return out.buffer;
}

describe('decodeUpdate', () => {
  it('puts float and byte arrays back in place, whatever their offset in the frame', () => {
    const xs = new Float64Array([1.5, -2, 3e10]);
    const mask = new Uint8Array([1, 0, 1]);
    const update = { type: 'update', ops: [{ op: 'add', data: { x: { $buf: 0, dtype: 'f64' }, m: { $buf: 1, dtype: 'u8' } } }], résumé: 'é' };
    const out = decodeUpdate(frame(update, [new Uint8Array(xs.buffer), mask])) as typeof update & { ops: { data: { x: Float64Array; m: Uint8Array } }[] };
    expect(Array.from(out.ops[0].data.x)).toEqual([1.5, -2, 3e10]);
    expect(Array.from(out.ops[0].data.m)).toEqual([1, 0, 1]);
    expect(out.résumé).toBe('é');
  });
});

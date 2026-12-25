/**
 * Updates from Python carry their arrays separately from the JSON (no number-to-text round
 * trip): `{"$buf": i, "dtype": "f64"}` in the JSON stands for raw buffer i. This puts the
 * typed arrays back in place. Each buffer must be its own ArrayBuffer (Float64Array needs
 * 8-byte alignment).
 */
export function hydrate(v: unknown, raw: ArrayBuffer[]): unknown {
  if (Array.isArray(v)) return v.map((x) => hydrate(x, raw));
  if (v && typeof v === 'object') {
    const o = v as Record<string, unknown>;
    if ('$buf' in o) {
      const b = raw[o.$buf as number];
      return o.dtype === 'u8' ? new Uint8Array(b) : new Float64Array(b);
    }
    const out: Record<string, unknown> = {};
    for (const k in o) out[k] = hydrate(o[k], raw);
    return out;
  }
  return v;
}

/**
 * A binary update from the `threo` command's server (threo/local/server.py, Socket.send_update):
 * header length and sizes length (u32, little-endian), the update JSON, a JSON list of buffer
 * sizes, then the buffers.
 */
export function decodeUpdate(buf: ArrayBuffer): unknown {
  const view = new DataView(buf);
  const headerLen = view.getUint32(0, true);
  const sizesLen = view.getUint32(4, true);
  const text = new TextDecoder();
  let off = 8;
  const header = text.decode(new Uint8Array(buf, off, headerLen));
  off += headerLen;
  const sizes = JSON.parse(text.decode(new Uint8Array(buf, off, sizesLen))) as number[];
  off += sizesLen;
  const raw = sizes.map((n) => {
    const b = buf.slice(off, off + n);
    off += n;
    return b;
  });
  return hydrate(JSON.parse(header), raw);
}

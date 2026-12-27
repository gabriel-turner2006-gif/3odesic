import type { NumArray } from '@3odesic/protocol';

/** A picture's bytes (a Uint8Array from the kernel, or numbers in JSON) as canvas pixel data. */
export function toBytes(a: ArrayLike<number> | undefined | null): Uint8ClampedArray {
  if (!a) return new Uint8ClampedArray(0);
  if (a instanceof Uint8ClampedArray) return a;
  if (a instanceof Uint8Array) return new Uint8ClampedArray(a.buffer, a.byteOffset, a.byteLength);
  return Uint8ClampedArray.from(a, (v) => Number(v) || 0);
}

/** Normalise a protocol array (Float64Array, or numbers with null for NaN) to a Float64Array. */
export function toF64(a: NumArray | undefined | null): Float64Array {
  if (!a) return new Float64Array(0);
  if (a instanceof Float64Array) return a;
  const out = new Float64Array(a.length);
  for (let i = 0; i < a.length; i++) {
    const v = a[i];
    out[i] = v == null ? NaN : Number(v);
  }
  return out;
}

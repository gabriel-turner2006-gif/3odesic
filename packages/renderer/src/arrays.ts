import type { NumArray } from '@3odesic/protocol';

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

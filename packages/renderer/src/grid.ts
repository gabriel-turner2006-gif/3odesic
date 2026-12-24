/** Grid spacing and tick labels, Desmos-style: major steps of 1, 2 or 5 × 10^k. */

export interface GridStep {
  major: number;
  minor: number;
}

export function niceStep(pxPerUnit: number, targetPx = 110): GridStep {
  const raw = targetPx / pxPerUnit;
  const e = Math.floor(Math.log10(raw));
  const base = Math.pow(10, e);
  const f = raw / base;
  const m = f < 1.5 ? 1 : f < 3.5 ? 2 : f < 7.5 ? 5 : 10;
  const major = m * base;
  const minor = major / (m === 2 ? 4 : 5);
  return { major, minor };
}

/** Multiples of `step` within [min, max]. */
export function ticks(min: number, max: number, step: number, limit = 2000): number[] {
  const start = Math.ceil(min / step);
  const end = Math.floor(max / step);
  const out: number[] = [];
  if (end - start > limit) return out;
  for (let k = start; k <= end; k++) out.push(k * step);
  return out;
}

const SUPERSCRIPT: Record<string, string> = {
  '-': '⁻',
  '0': '⁰',
  '1': '¹',
  '2': '²',
  '3': '³',
  '4': '⁴',
  '5': '⁵',
  '6': '⁶',
  '7': '⁷',
  '8': '⁸',
  '9': '⁹',
};

export function superscript(n: number): string {
  return String(n)
    .split('')
    .map((c) => SUPERSCRIPT[c] ?? c)
    .join('');
}

/** Label for a tick at `v` on a grid with major step `step`. */
export function formatTick(v: number, step: number): string {
  if (Math.abs(v) < Math.abs(step) * 1e-9) return '0';
  const s = Math.abs(step);
  if (s >= 1e6 || s < 1e-4 || Math.abs(v) >= 1e7) {
    const exp = Math.floor(Math.log10(Math.abs(v)) + 1e-12);
    const mant = v / Math.pow(10, exp);
    const m = Number(mant.toPrecision(3));
    const mantStr = m === 1 ? '' : m === -1 ? '−' : `${String(m).replace('-', '−')}×`;
    return `${mantStr}10${superscript(exp)}`;
  }
  const decimals = Math.max(0, -Math.floor(Math.log10(s) + 1e-9));
  return v.toFixed(decimals).replace('-', '−');
}

/** Coordinates shown when a point is selected. */
export function formatCoord(v: number): string {
  if (!Number.isFinite(v)) return 'undefined';
  if (v === 0) return '0';
  const a = Math.abs(v);
  if (a >= 1e6 || a < 1e-4) return v.toExponential(3).replace('-', '−');
  return String(Number(a >= 1 ? v.toFixed(4) : v.toPrecision(4))).replace('-', '−');
}

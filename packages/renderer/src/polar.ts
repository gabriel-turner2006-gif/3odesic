/** Geometry for the polar grid and for dragging points in polar coordinates. */

export interface Rect {
  xmin: number;
  xmax: number;
  ymin: number;
  ymax: number;
}

/** Smallest and largest distance from the origin to a rectangle. */
export function radialRange(r: Rect): { near: number; far: number } {
  const dx = Math.max(r.xmin, 0, -r.xmax);
  const dy = Math.max(r.ymin, 0, -r.ymax);
  const far = Math.max(Math.hypot(r.xmin, r.ymin), Math.hypot(r.xmin, r.ymax), Math.hypot(r.xmax, r.ymin), Math.hypot(r.xmax, r.ymax));
  return { near: Math.hypot(dx, dy), far };
}

/** The directions [lo, hi] (radians) from the origin that cross a rectangle, or null for all of them. */
export function visibleAngles(r: Rect): [number, number] | null {
  if (r.xmin <= 0 && r.xmax >= 0 && r.ymin <= 0 && r.ymax >= 0) return null;
  const mid = Math.atan2((r.ymin + r.ymax) / 2, (r.xmin + r.xmax) / 2);
  let lo = Infinity;
  let hi = -Infinity;
  for (const x of [r.xmin, r.xmax]) {
    for (const y of [r.ymin, r.ymax]) {
      let d = Math.atan2(y, x) - mid;
      d -= 2 * Math.PI * Math.round(d / (2 * Math.PI));
      lo = Math.min(lo, d);
      hi = Math.max(hi, d);
    }
  }
  return [mid + lo, mid + hi];
}

function gcd(a: number, b: number): number {
  return b === 0 ? a : gcd(b, a % b);
}

/** `num/den` of π as a label: 0, π/6, π/2, 2π/3, π, 11π/6… */
export function piFraction(num: number, den: number): string {
  if (num === 0) return '0';
  const g = gcd(Math.abs(num), den);
  const n = num / g;
  const d = den / g;
  const top = n === 1 ? 'π' : n === -1 ? '−π' : `${String(n).replace('-', '−')}π`;
  return d === 1 ? top : `${top}/${d}`;
}

/** The part of segment (x1, y1)–(x2, y2) inside a rectangle (Liang–Barsky), or null. */
export function clipSegment(x1: number, y1: number, x2: number, y2: number, r: Rect): [number, number, number, number] | null {
  const dx = x2 - x1;
  const dy = y2 - y1;
  let t0 = 0;
  let t1 = 1;
  const edges: [number, number][] = [
    [-dx, x1 - r.xmin],
    [dx, r.xmax - x1],
    [-dy, y1 - r.ymin],
    [dy, r.ymax - y1],
  ];
  for (const [p, q] of edges) {
    if (p === 0) {
      if (q < 0) return null;
      continue;
    }
    const t = q / p;
    if (p < 0) t0 = Math.max(t0, t);
    else t1 = Math.min(t1, t);
    if (t0 > t1) return null;
  }
  return [x1 + t0 * dx, y1 + t0 * dy, x1 + t1 * dx, y1 + t1 * dy];
}

/**
 * Where a drag of the point (ox, oy) to (x, y) lands: on the point's line through the origin
 * (`r`), on its circle about the origin (`theta`), or anywhere. `dir` is the line's direction,
 * remembered for when the point passes through the origin.
 */
export function constrainDrag(mode: string | null | undefined, ox: number, oy: number, x: number, y: number, dir?: [number, number] | null): [number, number] {
  if (mode === 'x') return [x, oy];
  if (mode === 'y') return [ox, y];
  const n = Math.hypot(ox, oy);
  if (mode === 'r') {
    const u: [number, number] | null | undefined = n > 1e-300 ? [ox / n, oy / n] : dir;
    if (!u) return [x, y];
    const t = x * u[0] + y * u[1];
    return [t * u[0], t * u[1]];
  }
  if (mode === 'theta') {
    const m = Math.hypot(x, y);
    return m > 0 ? [(x * n) / m, (y * n) / m] : [ox, oy];
  }
  return [x, y];
}

/**
 * How far along the ray from (px, py) in direction (dx, dy) it leaves a rectangle, or null if it
 * never crosses it.
 */
export function rayExit(px: number, py: number, dx: number, dy: number, r: Rect): number | null {
  let tIn = 0;
  let tOut = Infinity;
  for (const [p, d, lo, hi] of [
    [px, dx, r.xmin, r.xmax],
    [py, dy, r.ymin, r.ymax],
  ]) {
    if (Math.abs(d) < 1e-12) {
      if (p < lo || p > hi) return null;
      continue;
    }
    const a = (lo - p) / d;
    const b = (hi - p) / d;
    tIn = Math.max(tIn, Math.min(a, b));
    tOut = Math.min(tOut, Math.max(a, b));
  }
  return tOut >= tIn && Number.isFinite(tOut) ? tOut : null;
}

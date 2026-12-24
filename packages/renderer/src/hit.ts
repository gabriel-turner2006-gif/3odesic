import type { Viewport } from './viewport';

/** Index of the point nearest to screen position (sx, sy) within `radius` px, or -1. */
export function hitPoint(xs: Float64Array, ys: Float64Array, vp: Viewport, sx: number, sy: number, radius: number): number {
  let best = -1;
  let bestD = radius * radius;
  for (let i = 0; i < xs.length; i++) {
    const dx = vp.sx(xs[i]) - sx;
    const dy = vp.sy(ys[i]) - sy;
    const d = dx * dx + dy * dy;
    if (d <= bestD) {
      bestD = d;
      best = i;
    }
  }
  return best;
}

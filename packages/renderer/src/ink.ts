/** A finished stroke shown until the ink it was sent to comes back with it. */
export interface PendingStroke {
  id: string;
  /** How many strokes the ink holds before this one. */
  strokes: number;
  xs: number[];
  ys: number[];
}

/** How many strokes an ink object holds (NaN separates them). */
export function strokeCount(xs: ArrayLike<number>): number {
  let n = 0;
  let inStroke = false;
  for (let i = 0; i < xs.length; i++) {
    const ok = Number.isFinite(xs[i]);
    if (ok && !inStroke) n++;
    inStroke = ok;
  }
  return n;
}

/** The strokes still on their way: each is kept until its ink holds it, and undo or clear (an
 * ink with fewer strokes than before) drops them all. `counts` and `before` give each ink
 * object's stroke count now and at the last update. */
export function stillPending(pending: PendingStroke[], counts: Map<string, number>, before: Map<string, number>): PendingStroke[] {
  return pending.filter((p) => {
    const n = counts.get(p.id);
    return n !== undefined && n >= (before.get(p.id) ?? n) && n <= p.strokes;
  });
}

/** Marching squares: line segments where a sampled field crosses `level`. */

export interface Field {
  xmin: number;
  xmax: number;
  ymin: number;
  ymax: number;
  nx: number;
  ny: number;
  values: Float64Array;
}

// For each of the 16 corner cases, pairs of crossed edges (0 bottom, 1 right, 2 top, 3 left).
// Cases 5 and 10 (saddles) are resolved with the cell-centre value.
const TABLE: number[][] = [
  [], [3, 0], [0, 1], [3, 1], [1, 2], [], [0, 2], [3, 2],
  [2, 3], [0, 2], [], [1, 2], [3, 1], [0, 1], [3, 0], [],
];

export function contour(f: Field, level = 0): Float64Array {
  const { nx, ny, values } = f;
  if (nx < 2 || ny < 2) return new Float64Array(0);
  const dx = (f.xmax - f.xmin) / (nx - 1);
  const dy = (f.ymax - f.ymin) / (ny - 1);
  const out: number[] = [];
  const ex = [0, 0, 0, 0];
  const ey = [0, 0, 0, 0];
  for (let j = 0; j < ny - 1; j++) {
    const y0 = f.ymin + j * dy;
    for (let i = 0; i < nx - 1; i++) {
      const v00 = values[j * nx + i] - level;
      const v10 = values[j * nx + i + 1] - level;
      const v01 = values[(j + 1) * nx + i] - level;
      const v11 = values[(j + 1) * nx + i + 1] - level;
      if (!(Number.isFinite(v00) && Number.isFinite(v10) && Number.isFinite(v01) && Number.isFinite(v11))) continue;
      const c = (v00 > 0 ? 1 : 0) | (v10 > 0 ? 2 : 0) | (v11 > 0 ? 4 : 0) | (v01 > 0 ? 8 : 0);
      if (c === 0 || c === 15) continue;
      const x0 = f.xmin + i * dx;
      // edge crossing points by linear interpolation
      ex[0] = x0 + dx * interp(v00, v10);
      ey[0] = y0;
      ex[1] = x0 + dx;
      ey[1] = y0 + dy * interp(v10, v11);
      ex[2] = x0 + dx * interp(v01, v11);
      ey[2] = y0 + dy;
      ex[3] = x0;
      ey[3] = y0 + dy * interp(v00, v01);
      let pairs: number[];
      if (c === 5 || c === 10) {
        const centreAbove = (v00 + v10 + v01 + v11) / 4 > 0;
        if (c === 5) pairs = centreAbove ? [0, 1, 2, 3] : [3, 0, 1, 2];
        else pairs = centreAbove ? [3, 0, 1, 2] : [0, 1, 2, 3];
      } else {
        pairs = TABLE[c];
      }
      for (let k = 0; k < pairs.length; k += 2) {
        out.push(ex[pairs[k]], ey[pairs[k]], ex[pairs[k + 1]], ey[pairs[k + 1]]);
      }
    }
  }
  return Float64Array.from(out);
}

function interp(a: number, b: number): number {
  const d = a - b;
  return d === 0 ? 0.5 : a / d;
}

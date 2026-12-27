import { describe, expect, it } from 'vitest';
import { formatCoord, formatTick, niceStep, ticks } from '../src/grid';
import { contour, regionMask } from '../src/marching';
import { hitPoint } from '../src/hit';
import { stillPending, strokeCount, type PendingStroke } from '../src/ink';
import { SceneStore } from '../src/scene';
import { Viewport } from '../src/viewport';
import { toF64 } from '../src/arrays';
import { clipSegment, constrainDrag, piFraction, radialRange, rayExit, visibleAngles } from '../src/polar';

describe('grid', () => {
  it('picks 1-2-5 major steps', () => {
    expect(niceStep(40).major).toBe(2); // 110px / 40 = 2.75 → 2
    expect(niceStep(100).major).toBe(1);
    expect(niceStep(400).major).toBe(0.2);
    expect(niceStep(20).major).toBe(5);
    expect(niceStep(1).major).toBe(100);
    expect(niceStep(40).minor).toBe(0.5);
  });
  it('lists ticks inside a range', () => {
    expect(ticks(-1.1, 2.3, 1)).toEqual([-1, 0, 1, 2]);
    expect(ticks(0, 1, 0.25)).toEqual([0, 0.25, 0.5, 0.75, 1]);
  });
  it('formats labels like Desmos', () => {
    expect(formatTick(0.2 * 3, 0.2)).toBe('0.6');
    expect(formatTick(-4, 2)).toBe('−4');
    expect(formatTick(0.05, 0.05)).toBe('0.05');
    expect(formatTick(2e6, 1e6)).toBe('2×10⁶');
    expect(formatTick(1e-5, 1e-5)).toBe('10⁻⁵');
    expect(formatTick(1e-12, 1)).toBe('0');
  });
  it('formats coordinates compactly', () => {
    expect(formatCoord(0.41116617)).toBe('0.4112');
    expect(formatCoord(12.345678)).toBe('12.3457');
    expect(formatCoord(-3)).toBe('−3');
  });
});

describe('viewport', () => {
  it('round-trips world and screen coordinates', () => {
    const vp = new Viewport();
    vp.resize(800, 600);
    vp.fit(-10, 10, -10, 10);
    expect(vp.scale).toBe(30);
    expect(vp.sx(0)).toBe(400);
    expect(vp.sy(0)).toBe(300);
    expect(vp.wx(vp.sx(3.5))).toBeCloseTo(3.5);
    expect(vp.ymax).toBeCloseTo(10);
    expect(vp.xmax).toBeCloseTo(13.333, 2);
  });
  it('zooms about the cursor', () => {
    const vp = new Viewport();
    vp.resize(800, 600);
    vp.fit(-10, 10, -10, 10);
    const wx = vp.wx(600);
    const wy = vp.wy(100);
    vp.zoomAt(600, 100, 2);
    expect(vp.wx(600)).toBeCloseTo(wx);
    expect(vp.wy(100)).toBeCloseTo(wy);
    expect(vp.scale).toBe(60);
  });
  it('pans by pixels', () => {
    const vp = new Viewport();
    vp.resize(100, 100);
    vp.fit(-1, 1, -1, 1);
    vp.panBy(50, 0);
    expect(vp.cx).toBeCloseTo(-1);
  });
});

describe('marching squares', () => {
  it('traces a circle', () => {
    const n = 41;
    const values = new Float64Array(n * n);
    for (let j = 0; j < n; j++)
      for (let i = 0; i < n; i++) {
        const x = -2 + (4 * i) / (n - 1);
        const y = -2 + (4 * j) / (n - 1);
        values[j * n + i] = x * x + y * y - 1;
      }
    const seg = contour({ xmin: -2, xmax: 2, ymin: -2, ymax: 2, nx: n, ny: n, values });
    expect(seg.length).toBeGreaterThan(40);
    for (let k = 0; k < seg.length; k += 2) {
      expect(Math.hypot(seg[k], seg[k + 1])).toBeCloseTo(1, 1);
    }
  });
  it('returns nothing for a field without crossings', () => {
    const values = new Float64Array(9).fill(1);
    expect(contour({ xmin: 0, xmax: 1, ymin: 0, ymax: 1, nx: 3, ny: 3, values }).length).toBe(0);
  });
});

describe('region shading', () => {
  it('shades a finer image whose edge follows the interpolated boundary', () => {
    // field = x + 0.5 on x in [-1, 1] (5 columns): inside where x > 0, between samples 2 and 3
    const nx = 5;
    const ny = 2;
    const values = new Float64Array(nx * ny);
    for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) values[j * nx + i] = -1 + i * 0.5 + 0.5;
    const k = 4;
    const mask = regionMask({ xmin: -1, xmax: 1, ymin: 0, ymax: 1, nx, ny, values }, k);
    expect(mask.length).toBe(nx * k * ny * k);
    const row = Array.from(mask.slice(0, nx * k));
    // image pixel p covers grid position (p + 0.5) / k - 0.5; x = 0 is grid position 2
    const first = row.indexOf(1);
    expect((first + 0.5) / k - 0.5).toBeGreaterThan(2);
    expect((first - 0.5) / k - 0.5).toBeLessThanOrEqual(2);
    expect(row.slice(first).every((v) => v === 1)).toBe(true);
  });
});

describe('hit testing', () => {
  it('finds the nearest point within the radius', () => {
    const vp = new Viewport();
    vp.resize(200, 200);
    vp.fit(-1, 1, -1, 1);
    const xs = new Float64Array([0, 0.5, 0.52]);
    const ys = new Float64Array([0, 0.5, 0.5]);
    expect(hitPoint(xs, ys, vp, vp.sx(0.53), vp.sy(0.5), 10)).toBe(2);
    expect(hitPoint(xs, ys, vp, vp.sx(-0.9), vp.sy(0.9), 10)).toBe(-1);
  });
});

describe('scene store', () => {
  it('applies upserts, removes and settings, keeping draw order by z', () => {
    const s = new SceneStore();
    s.apply([
      { op: 'upsert', obj: { id: 'b', kind: 'points', z: 2, style: { color: '#000' }, data: { xs: [1, null], ys: [2, 3] } } },
      { op: 'upsert', obj: { id: 'a', kind: 'circle', z: 1, style: { color: '#000' }, data: { cx: 0, cy: 0, r: 1 } } },
      { op: 'settings', settings: { viewport: [0, 1, 0, 1] } },
    ]);
    expect(s.sorted().map((o) => o.id)).toEqual(['a', 'b']);
    const xs = s.objects.get('b')!.data as { xs: Float64Array };
    expect(xs.xs).toBeInstanceOf(Float64Array);
    expect(Number.isNaN(xs.xs[1])).toBe(true);
    expect(s.settings.viewport).toEqual([0, 1, 0, 1]);
    s.apply([{ op: 'remove', id: 'a' }]);
    expect(s.sorted().map((o) => o.id)).toEqual(['b']);
  });
  it('normalises arrays once', () => {
    const f = new Float64Array([1, 2]);
    expect(toF64(f)).toBe(f);
    expect(Array.from(toF64([1, null]))).toEqual([1, NaN]);
  });
  it('keeps a picture as bytes, drawn under the rest of its cell', () => {
    const s = new SceneStore();
    const bytes = new Uint8Array([10, 20, 30, 255]);
    const image = { xmin: 0, xmax: 1, ymin: 0, ymax: 1, nx: 1, ny: 1, rgba: bytes };
    s.apply([
      { op: 'upsert', obj: { id: 'p', kind: 'points', z: 1, style: { color: '#000' }, data: { xs: [0], ys: [0] } } },
      { op: 'upsert', obj: { id: 'i', kind: 'image', z: 1, style: { color: '#000' }, data: image } },
      { op: 'upsert', obj: { id: 'j', kind: 'image', z: 1, style: { color: '#000' }, data: { ...image, rgba: [1, 2, 3, 300] } } },
    ]);
    expect(s.sorted().map((o) => o.id)).toEqual(['i', 'j', 'p']);
    const kernel = s.objects.get('i')!.data as unknown as { rgba: Uint8ClampedArray };
    expect(kernel.rgba).toBeInstanceOf(Uint8ClampedArray);
    expect(kernel.rgba.buffer).toBe(bytes.buffer); // the kernel's bytes, not a copy
    const json = s.objects.get('j')!.data as unknown as { rgba: Uint8ClampedArray };
    expect(Array.from(json.rgba)).toEqual([1, 2, 3, 255]);
  });
});

describe('polar', () => {
  it('labels angles as fractions of π', () => {
    expect([0, 1, 2, 3, 4, 6, 8, 11, 12].map((k) => piFraction(k, 6))).toEqual(['0', 'π/6', 'π/3', 'π/2', '2π/3', 'π', '4π/3', '11π/6', '2π']);
    expect(piFraction(-1, 4)).toBe('−π/4');
  });

  it('measures how far a view is from the origin, and which directions cross it', () => {
    expect(radialRange({ xmin: -1, xmax: 1, ymin: -1, ymax: 1 })).toEqual({ near: 0, far: Math.SQRT2 });
    const r = radialRange({ xmin: 3, xmax: 5, ymin: -1, ymax: 1 });
    expect(r.near).toBe(3);
    expect(r.far).toBeCloseTo(Math.hypot(5, 1));
    expect(visibleAngles({ xmin: -1, xmax: 1, ymin: -1, ymax: 1 })).toBeNull();
    const [lo, hi] = visibleAngles({ xmin: 1, xmax: 2, ymin: -1, ymax: 1 })!;
    expect(lo).toBeCloseTo(-Math.PI / 4);
    expect(hi).toBeCloseTo(Math.PI / 4);
    // across the negative x-axis the window doesn't wrap the wrong way round
    const [a, b] = visibleAngles({ xmin: -2, xmax: -1, ymin: -1, ymax: 1 })!;
    expect(b - a).toBeCloseTo(Math.PI / 2);
    expect((a + b) / 2).toBeCloseTo(Math.PI);
  });

  it('clips rays to the view and finds where they leave it', () => {
    const box = { xmin: -1, xmax: 1, ymin: -1, ymax: 1 };
    expect(clipSegment(0, 0, 10, 10, box)).toEqual([0, 0, 1, 1]);
    expect(clipSegment(2, 2, 10, 10, box)).toBeNull();
    expect(rayExit(0, 0, 1, 0, box)).toBe(1);
    expect(rayExit(-5, 0, 1, 0, box)).toBe(6);
    expect(rayExit(-5, 0, -1, 0, box)).toBeNull();
    expect(rayExit(-5, 3, 1, 0, box)).toBeNull();
  });

  it('keeps a dragged point on its ray or its circle', () => {
    expect(constrainDrag('r', 3, 4, 10, 0)).toEqual([expect.closeTo(3.6), expect.closeTo(4.8)]);
    expect(constrainDrag('r', 3, 4, -3, -4)).toEqual([expect.closeTo(-3), expect.closeTo(-4)]); // through the origin
    expect(constrainDrag('r', 0, 0, 1, 1, [1, 0])).toEqual([1, 0]);
    expect(constrainDrag('theta', 3, 4, 0, 1)).toEqual([0, 5]);
    expect(constrainDrag('theta', 3, 4, 0, 0)).toEqual([3, 4]);
    expect(constrainDrag('x', 3, 4, 7, 9)).toEqual([7, 4]);
    expect(constrainDrag('xy', 3, 4, 7, 9)).toEqual([7, 9]);
  });
});

describe('ink', () => {
  it('counts strokes between NaN gaps', () => {
    expect(strokeCount([])).toBe(0);
    expect(strokeCount([1, 2, NaN, 3])).toBe(2);
    expect(strokeCount([NaN, 1, NaN, NaN, 2, 3, NaN])).toBe(2);
  });

  it('shows a stroke until its ink holds it, even when updates come late', () => {
    const stroke = (strokes: number): PendingStroke => ({ id: 'a', strokes, xs: [0], ys: [0] });
    const at = (n: number) => new Map([['a', n]]);
    const both = [stroke(2), stroke(3)]; // two strokes drawn on an ink holding 2
    // an update from before either arrived keeps both
    expect(stillPending(both, at(2), at(2))).toEqual(both);
    // the first arrives: only the second is still on its way
    expect(stillPending(both, at(3), at(2))).toEqual([both[1]]);
    expect(stillPending(both, at(4), at(3))).toEqual([]);
    // undo or clear drops them, and so does the ink going away
    expect(stillPending(both, at(0), at(2))).toEqual([]);
    expect(stillPending(both, new Map(), at(2))).toEqual([]);
  });
});

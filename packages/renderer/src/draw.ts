import type { GridField } from '@3odesic/protocol';
import { formatCoord, formatTick, niceStep, ticks } from './grid';
import { contour, regionMask } from './marching';
import { clipSegment, piFraction, radialRange, rayExit, visibleAngles, type Rect } from './polar';
import type { Obj } from './scene';
import type { Viewport } from './viewport';

export interface DrawOpts {
  color: string;
  highlighted: boolean;
}

const FONT = '12px system-ui, -apple-system, "Segoe UI", sans-serif';
const LABEL_FONT = '14px system-ui, -apple-system, "Segoe UI", sans-serif';
const MAX_PX = 1e5;

function clampPx(v: number): number {
  return v > MAX_PX ? MAX_PX : v < -MAX_PX ? -MAX_PX : v;
}

function dash(ctx: CanvasRenderingContext2D, line: string | undefined, width: number): void {
  if (line === 'dashed') ctx.setLineDash([width * 4, width * 3]);
  else if (line === 'dotted') ctx.setLineDash([0.1, width * 2.5]);
  else ctx.setLineDash([]);
}

// ------------------------------------------------------------------------------------------
// grid

const MINOR = 'rgba(0,0,0,0.055)';
const MAJOR = 'rgba(0,0,0,0.16)';
/** Rays of the polar grid: every π/12, the even ones (every π/6) major and labelled. */
const RAYS = 24;

export function drawGrid(ctx: CanvasRenderingContext2D, vp: Viewport, showGrid: boolean, showAxes: boolean, polar = false): void {
  const { major, minor } = niceStep(vp.scale);
  const { width: W, height: H } = vp;
  if (showGrid && polar) {
    drawPolarGrid(ctx, vp, major, minor);
  } else if (showGrid) {
    ctx.lineWidth = 1;
    ctx.strokeStyle = MINOR;
    ctx.beginPath();
    for (const x of ticks(vp.xmin, vp.xmax, minor)) {
      const sx = Math.round(vp.sx(x)) + 0.5;
      ctx.moveTo(sx, 0);
      ctx.lineTo(sx, H);
    }
    for (const y of ticks(vp.ymin, vp.ymax, minor)) {
      const sy = Math.round(vp.sy(y)) + 0.5;
      ctx.moveTo(0, sy);
      ctx.lineTo(W, sy);
    }
    ctx.stroke();
    ctx.strokeStyle = MAJOR;
    ctx.beginPath();
    for (const x of ticks(vp.xmin, vp.xmax, major)) {
      const sx = Math.round(vp.sx(x)) + 0.5;
      ctx.moveTo(sx, 0);
      ctx.lineTo(sx, H);
    }
    for (const y of ticks(vp.ymin, vp.ymax, major)) {
      const sy = Math.round(vp.sy(y)) + 0.5;
      ctx.moveTo(0, sy);
      ctx.lineTo(W, sy);
    }
    ctx.stroke();
  }
  if (showAxes) drawAxes(ctx, vp, major);
  if (showGrid && polar) drawAngleLabels(ctx, vp);
}

function rectOf(vp: Viewport): Rect {
  return { xmin: vp.xmin, xmax: vp.xmax, ymin: vp.ymin, ymax: vp.ymax };
}

/** Circles about the origin at the square grid's spacing, and rays every π/12. */
function drawPolarGrid(ctx: CanvasRenderingContext2D, vp: Viewport, major: number, minor: number): void {
  const rect = rectOf(vp);
  const { near, far } = radialRange(rect);
  const win = visibleAngles(rect);
  ctx.lineWidth = 1;
  for (const [step, isMajor] of [
    [minor, false],
    [major, true],
  ] as const) {
    const k0 = Math.max(1, Math.ceil(near / step));
    const k1 = Math.floor(far / step);
    if (k1 - k0 > 1500) continue;
    ctx.strokeStyle = isMajor ? MAJOR : MINOR;
    ctx.beginPath();
    for (let k = k0; k <= k1; k++) {
      const r = k * step;
      if (!isMajor && Math.abs(r / major - Math.round(r / major)) < 1e-9) continue;
      circlePath(ctx, vp, r, win);
    }
    ctx.stroke();
  }
  for (const isMajor of [false, true]) {
    ctx.strokeStyle = isMajor ? MAJOR : MINOR;
    ctx.beginPath();
    for (let k = isMajor ? 0 : 1; k < RAYS; k += 2) {
      const a = (k * 2 * Math.PI) / RAYS;
      const seg = clipSegment(0, 0, far * 1.01 * Math.cos(a), far * 1.01 * Math.sin(a), rect);
      if (!seg) continue;
      ctx.moveTo(vp.sx(seg[0]), vp.sy(seg[1]));
      ctx.lineTo(vp.sx(seg[2]), vp.sy(seg[3]));
    }
    ctx.stroke();
  }
}

function circlePath(ctx: CanvasRenderingContext2D, vp: Viewport, r: number, win: [number, number] | null): void {
  const R = r * vp.scale;
  if (R < 2e4 || !win) {
    // small enough for the canvas to draw exactly
    ctx.moveTo(vp.sx(0) + R, vp.sy(0));
    ctx.arc(vp.sx(0), vp.sy(0), R, 0, 2 * Math.PI);
    return;
  }
  // a huge circle: only the arc in view, computed in world units to keep its precision
  const [lo, hi] = win;
  const n = Math.min(4000, Math.max(8, Math.ceil(((hi - lo) * R) / 4)));
  for (let i = 0; i <= n; i++) {
    const a = lo + ((hi - lo) * i) / n;
    const sx = vp.sx(r * Math.cos(a));
    const sy = vp.sy(r * Math.sin(a));
    if (i === 0) ctx.moveTo(sx, sy);
    else ctx.lineTo(sx, sy);
  }
}

/** π/6, π/3… where each major ray leaves the view. */
function drawAngleLabels(ctx: CanvasRenderingContext2D, vp: Viewport): void {
  const inset = { xmin: 24, xmax: vp.width - 24, ymin: 14, ymax: vp.height - 28 };
  const ox = vp.sx(0);
  const oy = vp.sy(0);
  ctx.font = FONT;
  ctx.lineJoin = 'round';
  ctx.textAlign = 'center';
  ctx.textBaseline = 'middle';
  for (let k = 0; k < RAYS; k += 2) {
    const a = (k * 2 * Math.PI) / RAYS;
    const dx = Math.cos(a);
    const dy = -Math.sin(a);
    const t = rayExit(ox, oy, dx, dy, inset);
    if (t === null) continue;
    let x = ox + dx * t;
    let y = oy + dy * t;
    // on the axes, step aside from the axis' own numbers (they sit below the x-axis and left of the y-axis)
    const onX = k % (RAYS / 2) === 0;
    const onY = k % (RAYS / 4) === 0 && !onX;
    if (onX) y -= 11;
    if (onY) x += 8;
    ctx.textAlign = onY ? 'left' : 'center';
    haloText(ctx, piFraction(k, RAYS / 2), x, y, '#6b6b6b');
  }
}

function drawAxes(ctx: CanvasRenderingContext2D, vp: Viewport, major: number): void {
  const { width: W, height: H } = vp;
  const ax = vp.sx(0);
  const ay = vp.sy(0);
  ctx.strokeStyle = '#1f1f1f';
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  if (ay >= 0 && ay <= H) {
    ctx.moveTo(0, Math.round(ay) + 0.5);
    ctx.lineTo(W, Math.round(ay) + 0.5);
  }
  if (ax >= 0 && ax <= W) {
    ctx.moveTo(Math.round(ax) + 0.5, 0);
    ctx.lineTo(Math.round(ax) + 0.5, H);
  }
  ctx.stroke();

  // labels: pinned to the edge when the axis is off-screen
  ctx.font = FONT;
  ctx.lineJoin = 'round';
  const labelY = Math.min(Math.max(ay + 4, 4), H - 18);
  ctx.textAlign = 'center';
  ctx.textBaseline = 'top';
  for (const x of ticks(vp.xmin, vp.xmax, major)) {
    if (Math.abs(x) < major * 1e-9) continue;
    const sx = vp.sx(x);
    if (sx < 12 || sx > W - 12) continue;
    haloText(ctx, formatTick(x, major), sx, labelY);
  }
  const rightSide = ax < 40;
  const labelX = rightSide ? Math.max(ax + 6, 6) : Math.min(ax - 6, W - 6);
  ctx.textAlign = rightSide ? 'left' : 'right';
  ctx.textBaseline = 'middle';
  for (const y of ticks(vp.ymin, vp.ymax, major)) {
    if (Math.abs(y) < major * 1e-9) continue;
    const sy = vp.sy(y);
    if (sy < 10 || sy > H - 10) continue;
    haloText(ctx, formatTick(y, major), labelX, sy);
  }
  if (ax >= -20 && ax <= W + 20 && ay >= -20 && ay <= H + 20) {
    ctx.textAlign = 'right';
    ctx.textBaseline = 'top';
    haloText(ctx, '0', ax - 5, ay + 4);
  }
}

function haloText(ctx: CanvasRenderingContext2D, text: string, x: number, y: number, color = '#3a3a3a'): void {
  ctx.lineWidth = 3;
  ctx.strokeStyle = 'rgba(255,255,255,0.95)';
  ctx.strokeText(text, x, y);
  ctx.fillStyle = color;
  ctx.fillText(text, x, y);
}

// ------------------------------------------------------------------------------------------
// objects

export function drawObject(ctx: CanvasRenderingContext2D, vp: Viewport, o: Obj, opts: DrawOpts): void {
  const style = o.style;
  ctx.globalAlpha = style.opacity ?? 1;
  ctx.strokeStyle = opts.color;
  ctx.fillStyle = opts.color;
  const width = (style.width ?? 2.5) + (opts.highlighted ? 1.5 : 0);
  ctx.lineWidth = width;
  ctx.lineCap = 'round';
  ctx.lineJoin = 'round';
  dash(ctx, style.line, width);
  switch (o.kind) {
    case 'points':
      drawPoints(ctx, vp, o.data.xs as Float64Array, o.data.ys as Float64Array, (style.size ?? 9) + (opts.highlighted ? 3 : 0), !!style.drag, style.label);
      break;
    case 'fn':
      if (o.data.axis === 'y') strokePath(ctx, vp, o.data.ys as Float64Array, o.data.xs as Float64Array, false);
      else strokePath(ctx, vp, o.data.xs as Float64Array, o.data.ys as Float64Array, false);
      break;
    case 'polyline':
      strokePath(ctx, vp, o.data.xs as Float64Array, o.data.ys as Float64Array, !!o.data.closed);
      break;
    case 'ink':
      drawInk(ctx, vp, o.data.xs as ArrayLike<number>, o.data.ys as ArrayLike<number>, width);
      break;
    case 'line':
      drawLine(ctx, vp, o.data.x1, o.data.y1, o.data.x2, o.data.y2, o.data.extend);
      break;
    case 'vector':
      drawVector(ctx, vp, o.data.x1, o.data.y1, o.data.x2, o.data.y2, width);
      break;
    case 'polygon':
      drawPolygon(ctx, vp, o.data.xs as Float64Array, o.data.ys as Float64Array, style.fill ?? 0.35);
      break;
    case 'circle':
      drawCircle(ctx, vp, o.data.cx, o.data.cy, o.data.r, style.fill ?? 0);
      break;
    case 'label':
      ctx.font = LABEL_FONT;
      ctx.textAlign = 'left';
      ctx.textBaseline = 'bottom';
      ctx.setLineDash([]);
      haloText(ctx, o.data.text, vp.sx(o.data.x) + 6, vp.sy(o.data.y) - 4, opts.color);
      break;
    case 'implicit':
      drawSegments(ctx, vp, contour(o.data as GridField & { values: Float64Array }, 0));
      break;
    case 'region':
      drawRegion(ctx, vp, o, opts.color, style.fill ?? 0.3);
      break;
    case 'bars':
      drawBars(ctx, vp, o.data.xs as Float64Array, o.data.heights as Float64Array, o.data.width, style.fill ?? 0.35);
      break;
    case 'image':
      drawImage(ctx, vp, o);
      break;
  }
  ctx.globalAlpha = 1;
  ctx.setLineDash([]);
}

function drawPoints(ctx: CanvasRenderingContext2D, vp: Viewport, xs: Float64Array, ys: Float64Array, size: number, draggable: boolean, label: string | null | undefined): void {
  const r = size / 2;
  const W = vp.width + r;
  const H = vp.height + r;
  if (draggable && xs.length <= 2000) {
    const a = ctx.globalAlpha;
    ctx.globalAlpha = a * 0.22;
    ctx.beginPath();
    for (let i = 0; i < xs.length; i++) {
      const sx = vp.sx(xs[i]);
      const sy = vp.sy(ys[i]);
      if (!(sx > -r - 6 && sx < W + 6 && sy > -r - 6 && sy < H + 6)) continue;
      ctx.moveTo(sx + r + 4, sy);
      ctx.arc(sx, sy, r + 4, 0, Math.PI * 2);
    }
    ctx.fill();
    ctx.globalAlpha = a;
  }
  ctx.beginPath();
  for (let i = 0; i < xs.length; i++) {
    const sx = vp.sx(xs[i]);
    const sy = vp.sy(ys[i]);
    if (!(sx > -r && sx < W && sy > -r && sy < H)) continue;
    ctx.moveTo(sx + r, sy);
    ctx.arc(sx, sy, r, 0, Math.PI * 2);
  }
  ctx.fill();
  if (label && xs.length <= 200) {
    ctx.font = LABEL_FONT;
    ctx.textAlign = 'left';
    ctx.textBaseline = 'bottom';
    ctx.setLineDash([]);
    for (let i = 0; i < xs.length; i++) {
      const text = label === 'coords' ? `(${formatCoord(xs[i])}, ${formatCoord(ys[i])})` : label;
      haloText(ctx, text, vp.sx(xs[i]) + r + 3, vp.sy(ys[i]) - r, ctx.fillStyle as string);
    }
  }
}

function strokePath(ctx: CanvasRenderingContext2D, vp: Viewport, xs: Float64Array, ys: Float64Array, closed: boolean): void {
  ctx.beginPath();
  let pen = false;
  const n = Math.min(xs.length, ys.length);
  for (let i = 0; i < n; i++) {
    const x = xs[i];
    const y = ys[i];
    if (!Number.isFinite(x) || !Number.isFinite(y)) {
      pen = false;
      continue;
    }
    const sx = clampPx(vp.sx(x));
    const sy = clampPx(vp.sy(y));
    if (pen) ctx.lineTo(sx, sy);
    else {
      ctx.moveTo(sx, sy);
      pen = true;
    }
  }
  if (closed) ctx.closePath();
  ctx.stroke();
}

/** Pen strokes, NaN between strokes. A stroke that doesn't move (a tap) is a dot. */
export function drawInk(ctx: CanvasRenderingContext2D, vp: Viewport, xs: ArrayLike<number>, ys: ArrayLike<number>, width: number): void {
  const n = Math.min(xs.length, ys.length);
  ctx.setLineDash([]);
  ctx.beginPath();
  const dots: [number, number][] = [];
  let start = -1;
  let sx0 = 0;
  let sy0 = 0;
  let moved = false;
  for (let i = 0; i <= n; i++) {
    const ok = i < n && Number.isFinite(xs[i]) && Number.isFinite(ys[i]);
    if (!ok) {
      if (start >= 0 && !moved) dots.push([sx0, sy0]);
      start = -1;
      continue;
    }
    const sx = clampPx(vp.sx(xs[i]));
    const sy = clampPx(vp.sy(ys[i]));
    if (start < 0) {
      start = i;
      sx0 = sx;
      sy0 = sy;
      moved = false;
      ctx.moveTo(sx, sy);
    } else {
      ctx.lineTo(sx, sy);
      if (Math.abs(sx - sx0) + Math.abs(sy - sy0) > 0.5) moved = true;
    }
  }
  ctx.stroke();
  if (dots.length) {
    ctx.beginPath();
    for (const [x, y] of dots) {
      ctx.moveTo(x + width * 1.1, y);
      ctx.arc(x, y, width * 1.1, 0, Math.PI * 2);
    }
    ctx.fill();
  }
}

function drawSegments(ctx: CanvasRenderingContext2D, vp: Viewport, seg: Float64Array): void {
  ctx.beginPath();
  for (let i = 0; i < seg.length; i += 4) {
    ctx.moveTo(vp.sx(seg[i]), vp.sy(seg[i + 1]));
    ctx.lineTo(vp.sx(seg[i + 2]), vp.sy(seg[i + 3]));
  }
  ctx.stroke();
}

function drawLine(ctx: CanvasRenderingContext2D, vp: Viewport, x1: number, y1: number, x2: number, y2: number, extend: string): void {
  let ax = x1;
  let ay = y1;
  let bx = x2;
  let by = y2;
  const dx = x2 - x1;
  const dy = y2 - y1;
  const len = Math.hypot(dx, dy);
  if (len > 0 && extend !== 'none') {
    const span = Math.hypot(vp.xmax - vp.xmin, vp.ymax - vp.ymin);
    const far = (Math.hypot(vp.cx - x1, vp.cy - y1) + span * 2) / len;
    bx = x1 + dx * far;
    by = y1 + dy * far;
    if (extend === 'both') {
      ax = x1 - dx * far;
      ay = y1 - dy * far;
    }
  }
  ctx.beginPath();
  ctx.moveTo(clampPx(vp.sx(ax)), clampPx(vp.sy(ay)));
  ctx.lineTo(clampPx(vp.sx(bx)), clampPx(vp.sy(by)));
  ctx.stroke();
}

function drawVector(ctx: CanvasRenderingContext2D, vp: Viewport, x1: number, y1: number, x2: number, y2: number, width: number): void {
  const sx1 = vp.sx(x1);
  const sy1 = vp.sy(y1);
  const sx2 = vp.sx(x2);
  const sy2 = vp.sy(y2);
  const ang = Math.atan2(sy2 - sy1, sx2 - sx1);
  const head = 8 + width * 2;
  ctx.beginPath();
  ctx.moveTo(sx1, sy1);
  ctx.lineTo(sx2 - Math.cos(ang) * head * 0.6, sy2 - Math.sin(ang) * head * 0.6);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.beginPath();
  ctx.moveTo(sx2, sy2);
  ctx.lineTo(sx2 - Math.cos(ang - 0.42) * head, sy2 - Math.sin(ang - 0.42) * head);
  ctx.lineTo(sx2 - Math.cos(ang + 0.42) * head, sy2 - Math.sin(ang + 0.42) * head);
  ctx.closePath();
  ctx.fill();
}

function drawPolygon(ctx: CanvasRenderingContext2D, vp: Viewport, xs: Float64Array, ys: Float64Array, fill: number): void {
  if (xs.length < 2) return;
  ctx.beginPath();
  ctx.moveTo(vp.sx(xs[0]), vp.sy(ys[0]));
  for (let i = 1; i < xs.length; i++) ctx.lineTo(vp.sx(xs[i]), vp.sy(ys[i]));
  ctx.closePath();
  if (fill > 0) {
    const a = ctx.globalAlpha;
    ctx.globalAlpha = a * fill;
    ctx.fill();
    ctx.globalAlpha = a;
  }
  ctx.stroke();
}

function drawCircle(ctx: CanvasRenderingContext2D, vp: Viewport, cx: number, cy: number, r: number, fill: number): void {
  const rs = Math.abs(r * vp.scale);
  if (!Number.isFinite(rs) || rs > 1e7) return;
  ctx.beginPath();
  ctx.arc(vp.sx(cx), vp.sy(cy), rs, 0, Math.PI * 2);
  if (fill > 0) {
    const a = ctx.globalAlpha;
    ctx.globalAlpha = a * fill;
    ctx.fill();
    ctx.globalAlpha = a;
  }
  ctx.stroke();
}

function drawBars(ctx: CanvasRenderingContext2D, vp: Viewport, xs: Float64Array, hs: Float64Array, w: number, fill: number): void {
  const y0 = vp.sy(0);
  ctx.setLineDash([]);
  ctx.lineWidth = Math.min(ctx.lineWidth, 2);
  for (let i = 0; i < xs.length; i++) {
    if (!Number.isFinite(hs[i])) continue;
    const left = vp.sx(xs[i] - w / 2);
    const right = vp.sx(xs[i] + w / 2);
    const top = vp.sy(hs[i]);
    ctx.beginPath();
    ctx.rect(left, Math.min(top, y0), right - left, Math.abs(y0 - top));
    const a = ctx.globalAlpha;
    ctx.globalAlpha = a * fill;
    ctx.fill();
    ctx.globalAlpha = a;
    ctx.stroke();
  }
}

const regionCache = new WeakMap<object, { color: string; fill: number; canvas: HTMLCanvasElement | OffscreenCanvas; boundary: Float64Array }>();

function drawRegion(ctx: CanvasRenderingContext2D, vp: Viewport, o: Obj, color: string, fill: number): void {
  const f = o.data as GridField & { values: Float64Array };
  let cached = regionCache.get(o.data);
  if (!cached || cached.color !== color || cached.fill !== fill) {
    // shade a finer image than the grid (about 1.5 screen px per image px), interpolating the
    // field, so the edge of the shading follows the boundary line
    const cellPx = Math.abs(vp.sx(f.xmin + (f.xmax - f.xmin) / Math.max(1, f.nx - 1)) - vp.sx(f.xmin));
    const k = Math.max(1, Math.min(6, Math.round(cellPx / 1.5), Math.floor(Math.sqrt(1.5e6 / (f.nx * f.ny)))));
    const W = f.nx * k;
    const H = f.ny * k;
    const canvas = makeCanvas(W, H);
    const c2 = canvas.getContext('2d') as CanvasRenderingContext2D | null;
    if (!c2) return;
    const img = c2.createImageData(W, H);
    const [r, g, b] = parseColor(color);
    const alpha = Math.round(255 * Math.min(1, Math.max(0, fill)));
    const mask = regionMask(f, k);
    const px = new Uint32Array(img.data.buffer);
    const rgba = new Uint32Array(new Uint8Array([r, g, b, alpha]).buffer)[0];
    for (let n = 0; n < mask.length; n++) if (mask[n]) px[n] = rgba;
    c2.putImageData(img, 0, 0);
    cached = { color, fill, canvas, boundary: contour(f, 0.5) };
    regionCache.set(o.data, cached);
  }
  const dx = (f.xmax - f.xmin) / Math.max(1, f.nx - 1);
  const dy = (f.ymax - f.ymin) / Math.max(1, f.ny - 1);
  const left = vp.sx(f.xmin - dx / 2);
  const top = vp.sy(f.ymax + dy / 2);
  const right = vp.sx(f.xmax + dx / 2);
  const bottom = vp.sy(f.ymin - dy / 2);
  ctx.imageSmoothingEnabled = true;
  ctx.drawImage(cached.canvas as CanvasImageSource, left, top, right - left, bottom - top);
  ctx.lineWidth = 2;
  drawSegments(ctx, vp, cached.boundary);
}

type Canvas = HTMLCanvasElement | OffscreenCanvas;

/** Each picture's pixels, put on a canvas of its own size once, and drawn from there. */
const imageCache = new WeakMap<object, Canvas>();
/** The canvas each image object last used, so one that changes every frame (a game) reuses it. */
const imageCanvases = new Map<string, Canvas>();

function drawImage(ctx: CanvasRenderingContext2D, vp: Viewport, o: Obj): void {
  if (o.kind !== 'image') return;
  const d = o.data;
  const nx = Math.floor(d.nx);
  const ny = Math.floor(d.ny);
  const rgba = d.rgba as Uint8ClampedArray;
  if (!(nx > 0 && ny > 0) || rgba.length < nx * ny * 4) return;
  let canvas = imageCache.get(d);
  if (!canvas) {
    canvas = imageCanvases.get(o.id);
    if (!canvas || canvas.width !== nx || canvas.height !== ny) canvas = makeCanvas(nx, ny);
    const c2 = canvas.getContext('2d') as CanvasRenderingContext2D | null;
    if (!c2) return;
    const pixels = rgba.length === nx * ny * 4 ? rgba : rgba.subarray(0, nx * ny * 4);
    c2.putImageData(new ImageData(pixels as Uint8ClampedArray<ArrayBuffer>, nx, ny), 0, 0);
    imageCache.set(d, canvas);
    if (imageCanvases.size > 256) imageCanvases.clear();
    imageCanvases.set(o.id, canvas);
  }
  const left = vp.sx(d.xmin);
  const top = vp.sy(d.ymax);
  const right = vp.sx(d.xmax);
  const bottom = vp.sy(d.ymin);
  ctx.imageSmoothingEnabled = !!d.smooth;
  ctx.drawImage(canvas as CanvasImageSource, left, top, right - left, bottom - top);
  ctx.imageSmoothingEnabled = true;
}

function makeCanvas(w: number, h: number): HTMLCanvasElement | OffscreenCanvas {
  if (typeof OffscreenCanvas !== 'undefined') return new OffscreenCanvas(w, h);
  const c = document.createElement('canvas');
  c.width = w;
  c.height = h;
  return c;
}

export function parseColor(color: string): [number, number, number] {
  const m = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(color.trim());
  if (m) {
    let hex = m[1];
    if (hex.length === 3) hex = hex.split('').map((c) => c + c).join('');
    const n = parseInt(hex, 16);
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
  }
  const rgb = /rgba?\(([^)]+)\)/.exec(color);
  if (rgb) {
    const [r, g, b] = rgb[1].split(',').map((v) => parseFloat(v));
    return [r || 0, g || 0, b || 0];
  }
  return [40, 40, 40];
}

export function drawSelection(ctx: CanvasRenderingContext2D, vp: Viewport, x: number, y: number, color: string, size: number): void {
  const sx = vp.sx(x);
  const sy = vp.sy(y);
  ctx.globalAlpha = 1;
  ctx.setLineDash([]);
  ctx.strokeStyle = color;
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.arc(sx, sy, size / 2 + 5, 0, Math.PI * 2);
  ctx.stroke();
  ctx.font = LABEL_FONT;
  ctx.textAlign = 'left';
  ctx.textBaseline = 'bottom';
  haloText(ctx, `(${formatCoord(x)}, ${formatCoord(y)})`, sx + size / 2 + 6, sy - size / 2 - 2, '#4a4a4a');
}

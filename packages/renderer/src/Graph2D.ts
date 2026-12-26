import type { SceneOp, SceneSnapshot } from '@3odesic/protocol';
import { drawGrid, drawInk, drawObject, drawSelection } from './draw';
import { hitPoint } from './hit';
import { stillPending, strokeCount, type PendingStroke } from './ink';
import { constrainDrag } from './polar';
import { SceneStore, type Obj } from './scene';
import { injectStyles } from './styles';
import { Viewport, type ViewState } from './viewport';

export interface DragEvent {
  id: string;
  owner: string | null;
  index: number;
  x: number;
  y: number;
  phase: 'move' | 'end';
}

export interface Selection {
  id: string;
  owner: string | null;
  index: number;
  x: number;
  y: number;
}

export interface GraphOptions {
  onDrag?: (e: DragEvent) => void;
  onViewportChange?: (v: ViewState) => void;
  onSelect?: (s: Selection | null) => void;
  onClick?: (x: number, y: number) => void;
  /** A stroke drawn with the pen on the `ink` object `id`, in graph coordinates. */
  onInk?: (id: string, xs: number[], ys: number[]) => void;
  /** A key pressed (`down`) or released while the graph has focus, by the browser's name for it
   * ("ArrowLeft", "a", " "; letters in lower case). `null` releases every key: focus left. */
  onKey?: (key: string | null, down: boolean) => void;
  showControls?: boolean;
  /** Default view when nothing else is set. */
  home?: [number, number, number, number];
}

export interface Overrides {
  hidden?: Set<string>;
  colors?: Map<string, string>;
}

type Mode =
  | { kind: 'idle' }
  | { kind: 'pan'; lastX: number; lastY: number; moved: number; startX: number; startY: number }
  | { kind: 'drag'; id: string; index: number; moved: number; startX: number; startY: number }
  | { kind: 'ink'; id: string; xs: number[]; ys: number[]; lastX: number; lastY: number }
  | { kind: 'pinch' };

const SCROLL_KEYS = new Set(['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', ' ', 'PageUp', 'PageDown', 'Home', 'End']);

const DEFAULT_HOME: [number, number, number, number] = [-10, 10, -7, 7];
const HIT_RADIUS = 12;

const ICON_PEN =
  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17 3l4 4L8 20l-5 1 1-5z"/><path d="M14 6l4 4"/></svg>';

const ICON_HOME =
  '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 11l9-8 9 8"/><path d="M5 10v10h14V10"/></svg>';

/** A 2D graph: grid, axes and scene objects on a canvas, with pan, zoom and point dragging. */
export class Graph2D {
  readonly el: HTMLDivElement;
  readonly vp = new Viewport();
  readonly scene = new SceneStore();
  private canvas: HTMLCanvasElement;
  private ctx: CanvasRenderingContext2D;
  private opts: GraphOptions;
  private raf = 0;
  private mode: Mode = { kind: 'idle' };
  private pointers = new Map<number, { x: number; y: number }>();
  private pinchDist = 0;
  private pinchMid: { x: number; y: number } | null = null;
  /** Whether a drag on empty space draws (when the graph has ink) rather than moving the graph. */
  private pen = true;
  private penButton: HTMLButtonElement | null = null;
  /** The ink object strokes go to: the last one drawn. */
  private inkTarget: string | null = null;
  private pending: PendingStroke[] = [];
  /** Keys held down, so each press is sent once and a lost focus releases them. */
  private heldKeys = new Set<string>();
  /** How many strokes each ink object held at the last update. */
  private inkCounts = new Map<string, number>();
  private selection: { id: string; index: number } | null = null;
  private highlight: string | null = null;
  private overrides: Overrides = {};
  private editor: HTMLDivElement | null = null;
  private ro: ResizeObserver | null = null;
  private homeView: [number, number, number, number];
  private dragFrame = 0;
  private pendingDrag: DragEvent | null = null;
  private showGrid = true;
  private showAxes = true;
  private showPolar = false;
  /** The line a point dragged with drag="r" moves along, kept for when it passes the origin. */
  private dragDir: { id: string; index: number; dir: [number, number] } | null = null;
  private dpr = 1;

  constructor(container: HTMLElement, opts: GraphOptions = {}) {
    injectStyles();
    this.opts = opts;
    this.homeView = opts.home ?? DEFAULT_HOME;
    this.el = document.createElement('div');
    this.el.className = 'threo-graph';
    this.canvas = document.createElement('canvas');
    this.el.appendChild(this.canvas);
    const ctx = this.canvas.getContext('2d');
    if (!ctx) throw new Error('canvas 2d context unavailable');
    this.ctx = ctx;
    container.appendChild(this.el);
    if (opts.showControls !== false) this.addControls();
    this.bindEvents();
    this.measure();
    this.vp.fit(...this.homeView);
    if (typeof ResizeObserver !== 'undefined') {
      this.ro = new ResizeObserver(() => {
        this.measure();
        this.render();
        this.emitViewport();
      });
      this.ro.observe(this.el);
    }
    this.render();
  }

  // -- public API -------------------------------------------------------------------------

  applyOps(ops: SceneOp[]): void {
    const { settings } = this.scene.apply(ops);
    if (settings) this.applySettings(settings, true);
    this.updateInk();
    this.render();
  }

  setSnapshot(s: SceneSnapshot): void {
    this.scene.setSnapshot(s);
    this.applySettings(this.scene.settings, true);
    this.updateInk();
    this.render();
  }

  setOverrides(o: Overrides): void {
    this.overrides = o;
    this.updateInk();
    this.render();
  }

  /** Draw with the pen (true) or move the graph (false) when dragging on empty space. */
  setPen(on: boolean): void {
    this.pen = on;
    this.updateInk();
  }

  /** Whether dragging on empty space draws right now. */
  get drawing(): boolean {
    return this.pen && this.inkTarget !== null;
  }

  setHighlight(owner: string | null): void {
    if (owner === this.highlight) return;
    this.highlight = owner;
    this.render();
  }

  setViewport(xmin: number, xmax: number, ymin: number, ymax: number, emit = true): void {
    this.vp.fit(xmin, xmax, ymin, ymax);
    this.render();
    if (emit) this.emitViewport();
  }

  /** Show or hide the grid lines and the axes, and choose a square or polar grid. */
  setDisplay(d: { grid?: boolean; axes?: boolean; polar?: boolean }): void {
    this.applySettings(d, false);
    this.render();
  }

  setHome(xmin: number, xmax: number, ymin: number, ymax: number): void {
    this.homeView = [xmin, xmax, ymin, ymax];
  }

  getViewport(): ViewState {
    return this.vp.state();
  }

  home(): void {
    const v = this.scene.settings.viewport ?? this.homeView;
    this.setViewport(v[0], v[1], v[2], v[3]);
  }

  zoom(factor: number): void {
    this.vp.zoomAt(this.vp.width / 2, this.vp.height / 2, factor);
    this.render();
    this.emitViewport();
  }

  /** Screen position (relative to the graph element) of a point of a `points` object. */
  screenOf(id: string, index = 0): { x: number; y: number } | null {
    const o = this.scene.objects.get(id);
    if (!o || o.kind !== 'points') return null;
    const xs = o.data.xs as Float64Array;
    const ys = o.data.ys as Float64Array;
    if (index >= xs.length) return null;
    return { x: this.vp.sx(xs[index]), y: this.vp.sy(ys[index]) };
  }

  debug(): { viewport: ViewState; objects: { id: string; kind: string; owner: string | null; n: number; color: string }[] } {
    return {
      viewport: this.vp.state(),
      objects: this.scene.sorted().map((o) => ({
        id: o.id,
        kind: o.kind,
        owner: o.owner ?? null,
        n: 'xs' in o.data ? (o.data.xs as Float64Array).length : 1,
        color: o.style.color,
      })),
    };
  }

  destroy(): void {
    window.removeEventListener('blur', this.onWindowBlur);
    cancelAnimationFrame(this.raf);
    this.ro?.disconnect();
    this.el.remove();
  }

  // -- rendering ----------------------------------------------------------------------------

  render(): void {
    if (this.raf) return;
    this.raf = requestAnimationFrame(() => {
      this.raf = 0;
      this.draw();
    });
  }

  /**
   * The graph as a picture of `width`×`height` CSS pixels, `scale` device pixels each (a link's
   * preview is 600×315 at 2×). It is centred where the screen is, and shows as much of what the
   * screen shows as fits the picture's shape. The selection and highlight aren't drawn.
   */
  picture(width: number, height: number, scale = 2): HTMLCanvasElement {
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(width * scale);
    canvas.height = Math.round(height * scale);
    const ctx = canvas.getContext('2d');
    if (!ctx) throw new Error('canvas 2d context unavailable');
    const vp = new Viewport();
    vp.resize(width, height);
    vp.cx = this.vp.cx;
    vp.cy = this.vp.cy;
    // covering the picture: curves are worked out for what the screen shows, so nothing beyond it
    vp.scale = this.vp.scale * Math.max(width / this.vp.width, height / this.vp.height);
    ctx.setTransform(scale, 0, 0, scale, 0, 0);
    this.paint(ctx, vp, false);
    return canvas;
  }

  private draw(): void {
    this.ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    this.paint(this.ctx, this.vp, true);
  }

  /** Draw the graph; `live` adds what only the screen shows (strokes being drawn, the selection). */
  private paint(ctx: CanvasRenderingContext2D, vp: Viewport, live: boolean): void {
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, vp.width, vp.height);
    drawGrid(ctx, vp, this.showGrid, this.showAxes, this.showPolar);
    const hidden = this.overrides.hidden;
    const colors = this.overrides.colors;
    for (const o of this.scene.sorted()) {
      if (o.style.hidden) continue;
      const owner = o.owner ?? '';
      if (hidden && hidden.has(owner)) continue;
      const color = colors?.get(owner) ?? o.style.color ?? '#262626';
      drawObject(ctx, vp, o, { color, highlighted: live && !!owner && owner === this.highlight });
    }
    if (!live) return;
    this.drawStrokesInProgress();
    const sel = this.selected();
    if (sel) {
      const { o, x, y } = sel;
      drawSelection(ctx, vp, x, y, this.overrides.colors?.get(o.owner ?? '') ?? o.style.color, o.style.size ?? 9);
    }
  }

  private selected(): { o: Obj; x: number; y: number } | null {
    if (!this.selection) return null;
    const o = this.scene.objects.get(this.selection.id);
    if (!o || o.kind !== 'points') return null;
    const xs = o.data.xs as Float64Array;
    const ys = o.data.ys as Float64Array;
    const i = this.selection.index;
    if (i >= xs.length) return null;
    return { o, x: xs[i], y: ys[i] };
  }

  private measure(): void {
    const rect = this.el.getBoundingClientRect();
    const w = rect.width || this.el.clientWidth || 800;
    const h = rect.height || this.el.clientHeight || 600;
    const cx = this.vp.cx;
    const cy = this.vp.cy;
    this.vp.resize(w, h);
    this.vp.cx = cx;
    this.vp.cy = cy;
    this.dpr = Math.max(1, Math.min(3, window.devicePixelRatio || 1));
    this.canvas.width = Math.round(w * this.dpr);
    this.canvas.height = Math.round(h * this.dpr);
  }

  private applySettings(s: { viewport?: [number, number, number, number]; grid?: boolean; axes?: boolean; polar?: boolean }, moveView: boolean): void {
    if (s.grid !== undefined) this.showGrid = s.grid;
    if (s.axes !== undefined) this.showAxes = s.axes;
    if (s.polar !== undefined) this.showPolar = s.polar;
    if (s.viewport && moveView) {
      const [a, b, c, d] = s.viewport;
      this.vp.fit(a, b, c, d);
      this.emitViewport();
    }
  }

  private emitViewport(): void {
    this.opts.onViewportChange?.(this.vp.state());
  }

  /** Strokes not yet in the ink object: the one being drawn and those on their way to the kernel. */
  private drawStrokesInProgress(): void {
    const m = this.mode;
    const strokes = this.pending.map((p) => ({ id: p.id, xs: p.xs, ys: p.ys }));
    if (m.kind === 'ink') strokes.push({ id: m.id, xs: m.xs, ys: m.ys });
    for (const st of strokes) {
      const o = this.scene.objects.get(st.id);
      if (!o) continue;
      const ctx = this.ctx;
      const color = this.overrides.colors?.get(o.owner ?? '') ?? o.style.color ?? '#262626';
      const width = o.style.width ?? 2.5;
      ctx.globalAlpha = o.style.opacity ?? 1;
      ctx.strokeStyle = color;
      ctx.fillStyle = color;
      ctx.lineWidth = width;
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';
      drawInk(ctx, this.vp, st.xs, st.ys, width);
      ctx.globalAlpha = 1;
    }
  }

  /** Find the ink object strokes go to, show the pen button when there is one, and drop pending
   * strokes the kernel has taken in. */
  private updateInk(): void {
    let target: string | null = null;
    const hidden = this.overrides.hidden;
    for (const o of this.scene.sorted()) {
      if (o.kind !== 'ink' || o.style.hidden) continue;
      if (hidden && hidden.has(o.owner ?? '')) continue;
      target = o.id;
    }
    this.inkTarget = target;
    const counts = new Map<string, number>();
    for (const o of this.scene.objects.values()) if (o.kind === 'ink') counts.set(o.id, strokeCount(o.data.xs as ArrayLike<number>));
    this.pending = stillPending(this.pending, counts, this.inkCounts);
    this.inkCounts = counts;
    if (this.penButton) {
      this.penButton.hidden = target === null;
      this.penButton.classList.toggle('active', this.pen);
      this.penButton.setAttribute('aria-pressed', String(this.pen));
      this.penButton.title = this.pen ? 'Drawing (click to move the graph instead)' : 'Moving the graph (click to draw)';
    }
  }

  // -- interaction ----------------------------------------------------------------------

  private addControls(): void {
    const box = document.createElement('div');
    box.className = 'threo-controls';
    const mk = (label: string, title: string, fn: () => void, html?: string) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.title = title;
      b.setAttribute('aria-label', title);
      if (html) b.innerHTML = html;
      else b.textContent = label;
      b.addEventListener('click', (e) => {
        e.stopPropagation();
        fn();
      });
      b.addEventListener('pointerdown', (e) => e.stopPropagation());
      box.appendChild(b);
    };
    mk('+', 'Zoom in', () => this.zoom(1.5));
    mk('−', 'Zoom out', () => this.zoom(1 / 1.5));
    mk('', 'Default view', () => this.home(), ICON_HOME);
    mk('', 'Draw', () => this.setPen(!this.pen), ICON_PEN);
    this.penButton = box.lastElementChild as HTMLButtonElement;
    this.penButton.classList.add('threo-pen');
    this.penButton.hidden = true;
    this.el.appendChild(box);
  }

  private local(e: { clientX: number; clientY: number }): { x: number; y: number } {
    const r = this.el.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  }

  /** Top-most point under the cursor. */
  private hit(sx: number, sy: number, draggableOnly: boolean): { o: Obj; index: number } | null {
    const objs = this.scene.sorted();
    const hidden = this.overrides.hidden;
    for (let k = objs.length - 1; k >= 0; k--) {
      const o = objs[k];
      if (o.kind !== 'points' || o.style.hidden) continue;
      if (hidden && hidden.has(o.owner ?? '')) continue;
      if (draggableOnly && !o.style.drag) continue;
      const r = Math.max(HIT_RADIUS, (o.style.size ?? 9) / 2 + 4);
      const i = hitPoint(o.data.xs as Float64Array, o.data.ys as Float64Array, this.vp, sx, sy, r);
      if (i >= 0) return { o, index: i };
    }
    return null;
  }

  private bindEvents(): void {
    const el = this.el;
    el.addEventListener('pointerdown', (e) => this.onDown(e));
    el.addEventListener('pointermove', (e) => this.onMove(e));
    el.addEventListener('pointerup', (e) => this.onUp(e));
    el.addEventListener('pointercancel', (e) => this.onUp(e));
    el.addEventListener('dblclick', (e) => this.onDblClick(e));
    // clicking the graph gives it the keyboard, for threo.on_key and threo.keydown
    el.tabIndex = 0;
    el.addEventListener('keydown', (e) => this.onKeyEvent(e, true));
    el.addEventListener('keyup', (e) => this.onKeyEvent(e, false));
    el.addEventListener('blur', () => this.releaseKeys());
    // keys let go of while another window or tab has the keyboard never send their keyup here
    window.addEventListener('blur', this.onWindowBlur);
    el.addEventListener(
      'wheel',
      (e) => {
        e.preventDefault();
        const p = this.local(e);
        const k = e.ctrlKey ? 0.01 : 0.0018;
        const dy = e.deltaMode === 1 ? e.deltaY * 16 : e.deltaY;
        this.vp.zoomAt(p.x, p.y, Math.exp(-dy * k));
        this.render();
        this.emitViewport();
      },
      { passive: false },
    );
  }

  private onDown(e: PointerEvent): void {
    if (this.editor && this.editor.contains(e.target as Node)) return;
    if (document.activeElement !== this.el && !(e.target as HTMLElement).closest?.('button')) this.el.focus({ preventScroll: true });
    this.closeEditor(true);
    const p = this.local(e);
    this.pointers.set(e.pointerId, p);
    this.el.setPointerCapture?.(e.pointerId);
    if (this.pointers.size === 2) {
      // a second finger: move and zoom the graph (a stroke just started is dropped)
      const [a, b] = [...this.pointers.values()];
      this.pinchDist = Math.hypot(a.x - b.x, a.y - b.y);
      this.pinchMid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
      this.mode = { kind: 'pinch' };
      this.render();
      return;
    }
    const target = this.hit(p.x, p.y, true);
    if (target) {
      this.mode = { kind: 'drag', id: target.o.id, index: target.index, moved: 0, startX: p.x, startY: p.y };
      this.el.style.cursor = 'grabbing';
      return;
    }
    if (this.drawing && e.button === 0) {
      this.mode = { kind: 'ink', id: this.inkTarget!, xs: [this.vp.wx(p.x)], ys: [this.vp.wy(p.y)], lastX: p.x, lastY: p.y };
      this.select(null, 0);
      this.render();
      return;
    }
    this.mode = { kind: 'pan', lastX: p.x, lastY: p.y, moved: 0, startX: p.x, startY: p.y };
  }

  private onKeyEvent(e: KeyboardEvent, down: boolean): void {
    if (!this.opts.onKey || e.target !== this.el) return; // not while typing coordinates
    if (e.key === 'Meta') {
      // while ⌘ is down, a Mac sends no keyup for the other keys: let go of them all as it goes
      // down, and again as it comes up (one still held comes back with its next auto-repeat)
      this.releaseKeys();
      return;
    }
    // shortcuts stay shortcuts; but a key held before ⌘, Ctrl or Alt still lets go
    if (down && (e.ctrlKey || e.metaKey || e.altKey)) return;
    const key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    if (down) {
      if (SCROLL_KEYS.has(e.key)) e.preventDefault(); // the arrows and space don't scroll the page
      if (this.heldKeys.has(key)) return; // auto-repeat
      this.heldKeys.add(key);
    } else if (!this.heldKeys.delete(key)) return;
    this.opts.onKey(key, down);
  }

  private onWindowBlur = (): void => this.releaseKeys();

  private releaseKeys(): void {
    if (!this.heldKeys.size) return;
    this.heldKeys.clear();
    this.opts.onKey?.(null, false);
  }

  private onMove(e: PointerEvent): void {
    const p = this.local(e);
    if (this.pointers.has(e.pointerId)) this.pointers.set(e.pointerId, p);
    const m = this.mode;
    if (m.kind === 'pinch' && this.pointers.size === 2) {
      const [a, b] = [...this.pointers.values()];
      const d = Math.hypot(a.x - b.x, a.y - b.y);
      const mid = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
      if (this.pinchMid) this.vp.panBy(mid.x - this.pinchMid.x, mid.y - this.pinchMid.y);
      if (this.pinchDist > 0) this.vp.zoomAt(mid.x, mid.y, d / this.pinchDist);
      this.pinchDist = d;
      this.pinchMid = mid;
      this.render();
      this.emitViewport();
      return;
    }
    if (m.kind === 'ink') {
      if (Math.hypot(p.x - m.lastX, p.y - m.lastY) >= 1) {
        m.xs.push(this.vp.wx(p.x));
        m.ys.push(this.vp.wy(p.y));
        m.lastX = p.x;
        m.lastY = p.y;
        this.render();
      }
      return;
    }
    if (m.kind === 'pan') {
      m.moved = Math.max(m.moved, Math.hypot(p.x - m.startX, p.y - m.startY));
      if (m.moved > 2) {
        this.vp.panBy(p.x - m.lastX, p.y - m.lastY);
        m.lastX = p.x;
        m.lastY = p.y;
        this.el.style.cursor = 'move';
        this.render();
        this.emitViewport();
      }
      return;
    }
    if (m.kind === 'drag') {
      m.moved = Math.max(m.moved, Math.hypot(p.x - m.startX, p.y - m.startY));
      if (m.moved < 2) return;
      this.moveTo(m.id, m.index, this.vp.wx(p.x), this.vp.wy(p.y), 'move');
      return;
    }
    // hover
    if (e.pointerType === 'mouse') {
      const t = this.hit(p.x, p.y, false);
      this.el.style.cursor = t ? (t.o.style.drag ? 'grab' : 'pointer') : this.drawing ? 'crosshair' : 'default';
    }
  }

  private onUp(e: PointerEvent): void {
    this.pointers.delete(e.pointerId);
    const m = this.mode;
    const p = this.local(e);
    this.mode = this.pointers.size > 0 ? { kind: 'pinch' } : { kind: 'idle' };
    if (this.pointers.size < 2) this.pinchMid = null;
    this.el.style.cursor = this.drawing ? 'crosshair' : 'default';
    if (m.kind === 'ink') {
      if (e.type === 'pointercancel') {
        this.render();
        return;
      }
      const o = this.scene.objects.get(m.id);
      if (o && o.kind === 'ink') {
        // shown until the ink holds it: `strokes` is how many the ink will hold before it
        const ahead = strokeCount(o.data.xs as ArrayLike<number>) + this.pending.filter((q) => q.id === m.id).length;
        this.pending.push({ id: m.id, strokes: ahead, xs: m.xs, ys: m.ys });
        this.opts.onInk?.(m.id, m.xs, m.ys);
      }
      this.render();
      return;
    }
    if (m.kind === 'drag') {
      if (m.moved >= 2) {
        this.moveTo(m.id, m.index, this.vp.wx(p.x), this.vp.wy(p.y), 'end');
      } else {
        this.select(m.id, m.index);
      }
      return;
    }
    if (m.kind === 'pan' && m.moved <= 2) {
      const t = this.hit(p.x, p.y, false);
      if (t) {
        this.select(t.o.id, t.index);
      } else {
        this.select(null, 0);
        this.opts.onClick?.(this.vp.wx(p.x), this.vp.wy(p.y));
      }
    }
  }

  private select(id: string | null, index: number): void {
    if (id === null) {
      if (this.selection) {
        this.selection = null;
        this.opts.onSelect?.(null);
        this.render();
      }
      return;
    }
    this.selection = { id, index };
    const sel = this.selected();
    if (sel) this.opts.onSelect?.({ id, owner: sel.o.owner ?? null, index, x: sel.x, y: sel.y });
    this.render();
  }

  /** Move a draggable point locally (instant feedback) and report it. */
  moveTo(id: string, index: number, x: number, y: number, phase: 'move' | 'end'): void {
    const o = this.scene.objects.get(id);
    if (!o || o.kind !== 'points') return;
    const xs = o.data.xs as Float64Array;
    const ys = o.data.ys as Float64Array;
    if (index >= xs.length) return;
    const mode = o.style.drag;
    const ox = xs[index];
    const oy = ys[index];
    const same = this.dragDir && this.dragDir.id === id && this.dragDir.index === index;
    const n = Math.hypot(ox, oy);
    if (mode === 'r' && n > 0) this.dragDir = { id, index, dir: [ox / n, oy / n] };
    [x, y] = constrainDrag(mode, ox, oy, x, y, same ? this.dragDir!.dir : null);
    xs[index] = x;
    ys[index] = y;
    this.selection = { id, index };
    this.render();
    const ev: DragEvent = { id, owner: o.owner ?? null, index, x, y, phase };
    if (phase === 'end') {
      cancelAnimationFrame(this.dragFrame);
      this.dragFrame = 0;
      this.pendingDrag = null;
      this.opts.onDrag?.(ev);
      return;
    }
    this.pendingDrag = ev;
    if (!this.dragFrame) {
      this.dragFrame = requestAnimationFrame(() => {
        this.dragFrame = 0;
        if (this.pendingDrag) this.opts.onDrag?.(this.pendingDrag);
        this.pendingDrag = null;
      });
    }
  }

  private onDblClick(e: MouseEvent): void {
    const p = this.local(e);
    const t = this.hit(p.x, p.y, false);
    if (!t) return;
    e.preventDefault();
    this.select(t.o.id, t.index);
    if (t.o.style.drag) this.openEditor(t.o, t.index);
  }

  private openEditor(o: Obj, index: number): void {
    this.closeEditor(false);
    if (o.kind !== 'points') return;
    const xs = o.data.xs as Float64Array;
    const ys = o.data.ys as Float64Array;
    const box = document.createElement('div');
    box.className = 'threo-editor';
    const ix = document.createElement('input');
    const iy = document.createElement('input');
    ix.value = String(Number(xs[index].toPrecision(10)));
    iy.value = String(Number(ys[index].toPrecision(10)));
    ix.setAttribute('aria-label', 'x');
    iy.setAttribute('aria-label', 'y');
    box.append('(', ix, ', ', iy, ')');
    box.style.left = `${Math.min(this.vp.sx(xs[index]) + 14, this.vp.width - 200)}px`;
    box.style.top = `${Math.max(this.vp.sy(ys[index]) - 46, 4)}px`;
    const commit = () => {
      const x = parseFloat(ix.value);
      const y = parseFloat(iy.value);
      if (Number.isFinite(x) && Number.isFinite(y)) this.moveTo(o.id, index, x, y, 'end');
    };
    for (const input of [ix, iy]) {
      input.addEventListener('keydown', (ev) => {
        ev.stopPropagation();
        if (ev.key === 'Enter') {
          commit();
          this.closeEditor(false);
        } else if (ev.key === 'Escape') {
          this.closeEditor(false);
        }
      });
    }
    (box as HTMLDivElement & { _commit?: () => void })._commit = commit;
    this.el.appendChild(box);
    this.editor = box;
    ix.focus();
    ix.select();
  }

  private closeEditor(commit: boolean): void {
    if (!this.editor) return;
    const ed = this.editor as HTMLDivElement & { _commit?: () => void };
    this.editor = null;
    if (commit) ed._commit?.();
    ed.remove();
  }
}

import { create } from 'zustand';
import type { ApiCategory, ApiEntry, CellResult, KernelUpdate, Origin } from '../kernel/protocol';
import { cell, moveBlock, newId, type Cell, type CellMeta, type CellType, type GraphDoc } from './doc';
import { starterDoc } from './examples';

export interface KernelState {
  status: 'booting' | 'ready' | 'error';
  stage: string;
  python?: string;
  /** The local app: the Python program cells run in. */
  executable?: string;
  error?: string;
  busy: boolean;
  limited: boolean;
  active: number;
  /** Python packages loading before a run, e.g. "Loading scikit-learn, scipy…". */
  loading?: string;
}

interface FocusRequest {
  id: string;
  at: 'start' | 'end';
  nonce: number;
}

export interface Store {
  doc: GraphDoc;
  results: Record<string, CellResult>;
  kernel: KernelState;
  manifest: ApiEntry[];
  categories: ApiCategory[];
  /** The Reference page: open or not, and an entry to show first. */
  reference: { open: boolean; focus: string | null; nonce: number };
  focus: FocusRequest | null;
  /** Cell whose plots are highlighted (the focused cell, or one clicked on the graph). */
  active: string | null;
  /** Bumped on every document change; `origin` says what kind of change it was. */
  change: { n: number; origin: Origin; structural: boolean };
  past: GraphDoc[];
  future: GraphDoc[];
  /** Bumped when a different document is opened (the graph re-fits its view). */
  loaded: number;

  setDoc(doc: GraphDoc, origin?: Origin): void;
  setCode(id: string, code: string, origin?: Origin): void;
  addCell(after: string | null, type?: CellType, code?: string): string;
  deleteCell(id: string, focusPrev?: boolean): void;
  moveCell(id: string, dir: -1 | 1): void;
  /** Drag and drop: move a cell (or a folder with its contents) before `before`, into `parent`. */
  moveTo(id: string, before: string | null, parent: string | null): void;
  setMeta(id: string, meta: Partial<CellMeta>): void;
  setTitle(title: string): void;
  setViewport(v: [number, number, number, number]): void;
  setSettings(s: Partial<GraphDoc['settings']>): void;
  setSeed(seed: number): void;
  /** Add (base64) or remove (null) files the graph keeps. Not an edit of the cells: undo
   * leaves files alone, and the kernel isn't asked to re-run anything here. */
  setFiles(files: Record<string, string | null>): void;
  /** What is now written on these cells' inks (null: nothing), as the kernel reports it. Like
   * files, not an edit of the cells: undo leaves it alone (the ink's own undo takes back strokes). */
  setInk(ink: Record<string, number[][][] | null>): void;
  requestFocus(id: string, at?: 'start' | 'end'): void;
  setActive(id: string | null): void;
  undo(): void;
  redo(): void;
  applyUpdate(u: KernelUpdate): void;
  setKernel(k: Partial<KernelState>): void;
  setManifest(m: ApiEntry[], categories: ApiCategory[]): void;
  openReference(name?: string): void;
  closeReference(): void;
  /** Append code cells at the end of the graph (replacing a lone empty cell); returns their ids. */
  addCells(codes: string[]): string[];
}

/** When each kind of edit (typing in a cell, moving a slider…) was last made. */
const recent = new Map<string, number>();

/** Undo steps for an edit of this kind. An edit joins the step it is part of when an edit of the
 * same kind came less than a moment before it, so one undo takes back a burst of typing or a
 * whole slider drag, however long it went on (and two sliders animating at once make one step
 * each, not one a frame). `fresh` always starts a step, and nothing joins a step from before it. */
function snapshot(s: Store, kind: string, fresh = false): Pick<Store, 'past' | 'future'> {
  const now = Date.now();
  const joins = !fresh && now - (recent.get(kind) ?? -Infinity) < 900;
  if (fresh) recent.clear();
  for (const [k, at] of recent) if (now - at >= 900) recent.delete(k);
  recent.set(kind, now);
  if (joins) return { past: s.past, future: s.future };
  return { past: [...s.past.slice(-150), s.doc], future: [] };
}

function bump(s: Store, origin: Origin, structural: boolean) {
  return { change: { n: s.change.n + 1, origin, structural } };
}

export const useStore = create<Store>((set, get) => ({
  doc: starterDoc(),
  results: {},
  kernel: { status: 'booting', stage: 'Starting…', busy: false, limited: false, active: 0 },
  manifest: [],
  categories: [],
  reference: { open: false, focus: null, nonce: 0 },
  focus: null,
  active: null,
  change: { n: 0, origin: 'load', structural: true },
  past: [],
  future: [],
  loaded: 0,

  setDoc(doc, origin = 'load') {
    recent.clear();
    set((s) => ({ doc, results: {}, past: [], future: [], active: null, loaded: s.loaded + 1, ...bump(s, origin, true) }));
  },

  setCode(id, code, origin = 'typing') {
    set((s) => {
      const cells = s.doc.cells.map((c) => (c.id === id ? { ...c, code } : c));
      return { doc: { ...s.doc, cells }, ...snapshot(s, `${origin}:${id}`), ...bump(s, origin, false) };
    });
  },

  addCell(after, type = 'code', code = '') {
    const s = get();
    const idx = after ? s.doc.cells.findIndex((c) => c.id === after) : s.doc.cells.length - 1;
    const ref = idx >= 0 ? s.doc.cells[idx] : null;
    const parent = ref ? (ref.type === 'folder' ? ref.id : ref.parent ?? null) : null;
    const c: Cell = { ...cell(code, type), parent: type === 'folder' ? null : parent };
    // a cell added after a folder header goes inside it, after the folder's last child
    let insertAt = idx + 1;
    if (ref && ref.type === 'folder' && type === 'folder') {
      while (insertAt < s.doc.cells.length && s.doc.cells[insertAt].parent === ref.id) insertAt++;
    }
    const cells = [...s.doc.cells];
    cells.splice(insertAt, 0, c);
    set((st) => ({
      doc: { ...st.doc, cells },
      // what is typed straight into the new cell is part of adding it
      ...snapshot(st, `typing:${c.id}`, true),
      ...bump(st, 'typing', true),
      focus: { id: c.id, at: 'end', nonce: Math.random() },
    }));
    return c.id;
  },

  deleteCell(id, focusPrev = true) {
    const s = get();
    const idx = s.doc.cells.findIndex((c) => c.id === id);
    if (idx < 0) return;
    const target = s.doc.cells[idx];
    // deleting a folder deletes its contents too
    const doomed = new Set([id, ...s.doc.cells.filter((c) => target.type === 'folder' && c.parent === id).map((c) => c.id)]);
    let cells = s.doc.cells.filter((c) => !doomed.has(c.id));
    if (cells.length === 0) cells = [cell('')];
    const prev = cells[Math.max(0, Math.min(idx - 1, cells.length - 1))];
    const results = { ...s.results };
    for (const d of doomed) delete results[d];
    set((st) => ({
      doc: { ...st.doc, cells },
      results,
      ...snapshot(st, 'delete', true),
      ...bump(st, 'typing', true),
      focus: focusPrev && prev ? { id: prev.id, at: 'end', nonce: Math.random() } : st.focus,
    }));
  },

  moveCell(id, dir) {
    const s = get();
    const cells = [...s.doc.cells];
    const i = cells.findIndex((c) => c.id === id);
    const j = i + dir;
    if (i < 0 || j < 0 || j >= cells.length) return;
    [cells[i], cells[j]] = [cells[j], cells[i]];
    const moved = { ...cells[j] };
    if (moved.type !== 'folder') {
      const neighbour = cells[j - 1];
      moved.parent = neighbour ? (neighbour.type === 'folder' ? neighbour.id : neighbour.parent ?? null) : null;
    }
    cells[j] = moved;
    set((st) => ({ doc: { ...st.doc, cells }, ...snapshot(st, 'move', true), ...bump(st, 'typing', true) }));
  },

  moveTo(id, before, parent) {
    const s = get();
    const cells = moveBlock(s.doc.cells, id, before, parent);
    if (cells === s.doc.cells) return;
    set((st) => ({ doc: { ...st.doc, cells }, ...snapshot(st, 'move', true), ...bump(st, 'typing', true) }));
  },

  setMeta(id, meta) {
    set((s) => ({
      doc: { ...s.doc, cells: s.doc.cells.map((c) => (c.id === id ? { ...c, meta: { ...c.meta, ...meta } } : c)) },
      ...snapshot(s, `meta:${id}:${Object.keys(meta).join(',')}`),
    }));
  },

  setTitle(title) {
    set((s) => ({ doc: { ...s.doc, title } }));
  },

  setViewport(v) {
    set((s) => ({ doc: { ...s.doc, viewport: v } }));
  },

  setSettings(settings) {
    set((s) => ({ doc: { ...s.doc, settings: { ...s.doc.settings, ...settings } } }));
  },

  setSeed(seed) {
    set((s) => ({ doc: { ...s.doc, seed } }));
  },

  requestFocus(id, at = 'end') {
    set({ focus: { id, at, nonce: Math.random() } });
  },

  setActive(id) {
    if (get().active !== id) set({ active: id });
  },

  setFiles(files) {
    set((s) => {
      const next = { ...(s.doc.files ?? {}) };
      for (const [name, data] of Object.entries(files)) {
        if (data === null) delete next[name];
        else next[name] = data;
      }
      return { doc: { ...s.doc, files: Object.keys(next).length ? next : undefined } };
    });
  },

  setInk(ink) {
    set((s) => {
      const next = { ...(s.doc.ink ?? {}) };
      for (const [id, strokes] of Object.entries(ink)) {
        if (strokes === null) delete next[id];
        else next[id] = strokes;
      }
      return { doc: { ...s.doc, ink: Object.keys(next).length ? next : undefined } };
    });
  },

  undo() {
    const s = get();
    const prev = s.past[s.past.length - 1];
    if (!prev) return;
    recent.clear();
    // undo is for the cells: the graph's files and ink stay as they are
    set((st) => ({ doc: { ...prev, files: st.doc.files, ink: st.doc.ink }, past: st.past.slice(0, -1), future: [st.doc, ...st.future], ...bump(st, 'explicit', true) }));
  },

  redo() {
    const s = get();
    const next = s.future[0];
    if (!next) return;
    recent.clear();
    set((st) => ({ doc: { ...next, files: st.doc.files, ink: st.doc.ink }, past: [...st.past, st.doc], future: st.future.slice(1), ...bump(st, 'explicit', true) }));
  },

  applyUpdate(u) {
    if (!u.results || Object.keys(u.results).length === 0) {
      if (get().kernel.active !== u.active) set((s) => ({ kernel: { ...s.kernel, active: u.active } }));
      return;
    }
    set((s) => {
      const known = new Set(s.doc.cells.map((c) => c.id));
      const results = { ...s.results };
      for (const [id, r] of Object.entries(u.results)) if (known.has(id)) results[id] = r;
      return { results, kernel: { ...s.kernel, active: u.active } };
    });
  },

  setKernel(k) {
    set((s) => ({ kernel: { ...s.kernel, ...k } }));
  },

  setManifest(manifest, categories) {
    set({ manifest, categories });
  },

  openReference(name) {
    set((s) => ({ reference: { open: true, focus: name ?? null, nonce: s.reference.nonce + 1 } }));
  },

  closeReference() {
    set((s) => ({ reference: { ...s.reference, open: false, focus: null } }));
  },

  addCells(codes) {
    const s = get();
    const added = codes.map((code) => cell(code));
    const only = s.doc.cells.length === 1 ? s.doc.cells[0] : null;
    const keep = only && only.type === 'code' && !only.code.trim() ? [] : s.doc.cells;
    set((st) => ({
      doc: { ...st.doc, cells: [...keep, ...added] },
      ...snapshot(st, 'add', true),
      ...bump(st, 'typing', true),
      focus: added.length ? { id: added[0].id, at: 'end', nonce: Math.random() } : st.focus,
    }));
    return added.map((c) => c.id);
  },
}));

export function cellIndex(doc: GraphDoc, id: string): number {
  return doc.cells.findIndex((c) => c.id === id);
}

export { newId };

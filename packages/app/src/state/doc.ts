/** The saved form of a 3odesic graph (`.3o.json`). */
export type CellType = 'code' | 'note' | 'folder';

export interface CellMeta {
  hidden?: boolean;
  color?: string;
  collapsed?: boolean;
  slider?: { min: number; max: number; step: number };
}

export interface Cell {
  id: string;
  type: CellType;
  code: string;
  /** Folder this cell sits in. */
  parent?: string | null;
  meta: CellMeta;
}

export interface GraphDoc {
  format: '3odesic';
  version: 1;
  title: string;
  seed: number;
  viewport: [number, number, number, number] | null;
  /** `polar` draws circles and rays instead of a square grid. */
  settings: { grid: boolean; axes: boolean; polar: boolean };
  cells: Cell[];
  /** Files the graph keeps, as base64: files dropped onto it and files its cells wrote. Cells
   * open them by name. (With the `threo` command they are files in the folder instead.) */
  files?: Record<string, string>;
  /** What was written on the graph with the pen: for each cell that makes inks (`threo.ink()`), the
   * strokes of each one, in the order the cell makes them, each stroke as `[x0, y0, x1, y1, …]`. */
  ink?: InkKept;
}

export type InkKept = Record<string, number[][][]>;

/** A name a graph's file can have: no folders, nothing hidden (as in threo.kernel). */
export const FILE_NAME = /^[A-Za-z0-9_][A-Za-z0-9_ .()+-]{0,119}$/;
/** The biggest file a graph on the website keeps (in the browser and its .3o.json), as in threo.kernel. */
export const MAX_FILE = 25 * 1024 * 1024;
const BASE64 = /^[A-Za-z0-9+/]*={0,2}$/;

/** Whether this is a file a graph can keep: a good name, and base64 of at most MAX_FILE bytes.
 * Files come from places that could send anything (a shared graph, a graph's code). */
export function validFile(name: string, data: unknown): data is string {
  return FILE_NAME.test(name) && typeof data === 'string' && data.length % 4 === 0 && data.length <= (Math.ceil(MAX_FILE / 3) + 1) * 4 && BASE64.test(data) && (data.length / 4) * 3 - (data.endsWith('==') ? 2 : data.endsWith('=') ? 1 : 0) <= MAX_FILE;
}

function validFiles(f: unknown): Record<string, string> | undefined {
  if (!f || typeof f !== 'object') return undefined;
  const out: Record<string, string> = {};
  for (const [name, data] of Object.entries(f as Record<string, unknown>)) {
    if (validFile(name, data)) out[name] = data;
  }
  return Object.keys(out).length ? out : undefined;
}

/** The most numbers a graph's ink holds (as in threo.kernel). */
const MAX_INK_NUMBERS = 400_000;

/** A graph's ink, checked (it can come from anywhere: a shared graph, a file, a graph's code):
 * strokes of finite numbers, for cells the graph has (`cells`), or for any cell if not given. */
export function validInk(ink: unknown, cells?: Set<string>): InkKept | undefined {
  if (!ink || typeof ink !== 'object' || Array.isArray(ink)) return undefined;
  const out: InkKept = {};
  let budget = MAX_INK_NUMBERS;
  for (const [id, inks] of Object.entries(ink as Record<string, unknown>)) {
    if ((cells && !cells.has(id)) || !Array.isArray(inks)) continue;
    const cell = inks.map((strokes) =>
      (Array.isArray(strokes) ? strokes : []).filter((s): s is number[] => {
        const ok = Array.isArray(s) && s.length > 0 && s.length % 2 === 0 && s.length <= budget && s.every((v) => typeof v === 'number' && Number.isFinite(v));
        if (ok) budget -= s.length;
        return ok;
      }),
    );
    if (cell.some((strokes) => strokes.length)) out[id] = cell;
  }
  return Object.keys(out).length ? out : undefined;
}

export function newId(): string {
  return Math.random().toString(36).slice(2, 10);
}

export function newSeed(): number {
  return Math.floor(Math.random() * 2 ** 31);
}

export function cell(code: string, type: CellType = 'code', extra: Partial<Cell> = {}): Cell {
  return { id: newId(), type, code, meta: {}, parent: null, ...extra };
}

export function emptyDoc(): GraphDoc {
  return {
    format: '3odesic',
    version: 1,
    title: 'Untitled graph',
    seed: newSeed(),
    viewport: null,
    settings: { grid: true, axes: true, polar: false },
    cells: [cell('')],
  };
}

/** A graph made from a script's parts (split at `# %%` markers or statements). */
export function docFromScript(title: string, parts: string[]): GraphDoc {
  const doc = emptyDoc();
  doc.title = title;
  doc.cells = parts.map((p) => cell(p.replace(/^# %%[^\n]*\n?/, '')));
  if (!doc.cells.length) doc.cells = [cell('')];
  return doc;
}

/** `[xmin, xmax, ymin, ymax]` with finite numbers and a positive width and height. */
function validViewport(v: unknown): v is [number, number, number, number] {
  return Array.isArray(v) && v.length === 4 && v.every((n) => typeof n === 'number' && Number.isFinite(n)) && v[1] > v[0] && v[3] > v[2];
}

export function parseDoc(text: string): GraphDoc {
  const d = JSON.parse(text) as Partial<GraphDoc>;
  if (d.format !== '3odesic' || !Array.isArray(d.cells)) throw new Error('not a 3odesic graph file');
  const cells: Cell[] = d.cells.map((c) => ({
    id: String(c.id || newId()),
    type: (['code', 'note', 'folder'] as const).includes(c.type) ? c.type : 'code',
    code: String(c.code ?? ''),
    parent: c.parent ?? null,
    meta: c.meta ?? {},
  }));
  // only for cells the graph has (the open graph keeps a deleted cell's ink, so undo brings it back)
  const ink = validInk(d.ink, new Set(cells.map((c) => c.id)));
  return {
    format: '3odesic',
    version: 1,
    title: d.title || 'Untitled graph',
    seed: typeof d.seed === 'number' ? d.seed : newSeed(),
    viewport: validViewport(d.viewport) ? d.viewport : null,
    settings: { grid: d.settings?.grid ?? true, axes: d.settings?.axes ?? true, polar: d.settings?.polar ?? false },
    cells,
    ...(validFiles(d.files) ? { files: validFiles(d.files) } : {}),
    ...(ink ? { ink } : {}),
  };
}

const NUMBER_CELL = /^(\s*[A-Za-z_][A-Za-z_0-9]*\s*=\s*)(-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)(\s*)$/;

/**
 * Move a cell (a folder brings its contents) to just before `before` (or the end), inside
 * folder `parent` (or top level). Returns the same array if nothing changes.
 */
export function moveBlock(cells: Cell[], id: string, before: string | null, parent: string | null): Cell[] {
  const target = cells.find((c) => c.id === id);
  if (!target) return cells;
  const ids = new Set([id, ...(target.type === 'folder' ? cells.filter((c) => c.parent === id).map((c) => c.id) : [])]);
  if (before && ids.has(before)) return cells;
  const newParent = target.type === 'folder' ? null : parent;
  const block = cells.filter((c) => ids.has(c.id)).map((c) => (c.id === id ? { ...c, parent: newParent } : c));
  const rest = cells.filter((c) => !ids.has(c.id));
  const at = before ? rest.findIndex((c) => c.id === before) : rest.length;
  rest.splice(at < 0 ? rest.length : at, 0, ...block);
  const same = rest.every((c, i) => c.id === cells[i].id) && (target.parent ?? null) === newParent;
  return same ? cells : rest;
}

/** `name = <number>` cells get a slider. Returns the name and value, or null. */
export function numberCell(code: string): { name: string; value: number } | null {
  if (code.includes('\n')) return null;
  const m = NUMBER_CELL.exec(code);
  if (!m) return null;
  return { name: m[1].split('=')[0].trim(), value: parseFloat(m[2]) };
}

/** Replace the number in a `name = <number>` cell, keeping the rest of the text. */
export function setNumber(code: string, value: number, step: number): string {
  const m = NUMBER_CELL.exec(code);
  if (!m) return code;
  return m[1] + formatNumber(value, step) + m[3];
}

export function formatNumber(v: number, step: number): string {
  const decimals = step > 0 ? Math.max(0, Math.min(10, Math.ceil(-Math.log10(step) - 1e-9))) : 3;
  const s = v.toFixed(decimals);
  return decimals > 0 ? s.replace(/\.?0+$/, '') || '0' : s;
}

/** A step that gives about 2000 positions over the range, rounded to a power of ten. */
export function autoStep(min: number, max: number): number {
  const span = Math.abs(max - min) || 1;
  return Number(Math.pow(10, Math.floor(Math.log10(span / 2000))).toPrecision(1));
}

export function defaultSlider(value: number): { min: number; max: number; step: number } {
  const a = Math.abs(value);
  const max = a <= 10 ? 10 : Math.pow(10, Math.ceil(Math.log10(a)));
  const min = value < 0 || a <= 10 ? -max : 0;
  return { min, max, step: autoStep(min, max) };
}

/** Export as a Python script that runs with `pip install threo`. Cells are ordered so it runs top to bottom. */
export function toPython(doc: GraphDoc, order: string[] | null, fns: Record<string, string[]> = {}): string {
  const byId = new Map(doc.cells.map((c) => [c.id, c]));
  const code = doc.cells.filter((c) => c.type === 'code' && c.code.trim());
  const ordered = order ? order.map((id) => byId.get(id)).filter((c): c is Cell => !!c && c.type === 'code' && !!c.code.trim()) : code;
  const lines = [
    `# ${doc.title}`,
    '# Exported from 3odesic. Run it with:  pip install threo  &&  python this_file.py',
    '# (cells are listed in dependency order so the script runs top to bottom)',
    'import math',
    '',
    'import numpy as np',
    'import threo',
    '',
  ];
  const { grid, axes, polar } = doc.settings;
  if (!grid || !axes || polar) {
    const args = [grid ? '' : 'show=False', axes ? '' : 'axes=False', polar ? 'polar=True' : ''].filter(Boolean);
    lines.push(`threo.grid(${args.join(', ')})`, '');
  }
  if (ordered.some((c) => /\bawait\b/.test(c.code))) {
    lines.push('# note: cells using top-level `await` need an async runner (e.g. Jupyter) to run locally', '');
  }
  for (const note of doc.cells.filter((c) => c.type === 'note' && c.code.trim())) {
    lines.push(...note.code.split('\n').map((l) => `# ${l}`));
  }
  if (Object.keys(fns).length) {
    lines.push('# functions are wrapped in threo.fn so math on them (f**2, a*f, f + g) works as it does in 3odesic', '');
  }
  for (const c of ordered) {
    const n = doc.cells.indexOf(c) + 1;
    lines.push('', `# %% cell ${n}`, c.code.replace(/\s+$/, ''));
    for (const name of fns[c.id] ?? []) lines.push(`${name} = threo.fn(${name})`);
  }
  lines.push('');
  return lines.join('\n');
}

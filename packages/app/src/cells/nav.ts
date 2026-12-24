import type { Cell, GraphDoc } from '../state/doc';
import { useStore } from '../state/store';

/** Cells that are on screen (children of collapsed folders are not). */
export function visibleCells(doc: GraphDoc): Cell[] {
  const collapsed = new Set(doc.cells.filter((c) => c.type === 'folder' && c.meta.collapsed).map((c) => c.id));
  return doc.cells.filter((c) => !c.parent || !collapsed.has(c.parent));
}

/** Move keyboard focus to the cell before (-1) or after (+1) `id`. */
export function focusSibling(id: string, dir: -1 | 1): boolean {
  const s = useStore.getState();
  const cells = visibleCells(s.doc);
  const i = cells.findIndex((c) => c.id === id);
  const target = cells[i + dir];
  if (!target) return false;
  s.requestFocus(target.id, dir < 0 ? 'end' : 'start');
  return true;
}

/** Names defined by cells other than `id` (from the kernel's analysis). */
export function definedNames(id: string): string[] {
  const { results } = useStore.getState();
  const out: string[] = [];
  for (const [cid, r] of Object.entries(results)) if (cid !== id) out.push(...r.defs);
  return out;
}

/** The colours a cell's plots are drawn in (UI override first). */
export function cellColor(c: Cell, plots: { color: string }[] | undefined): string | null {
  if (c.meta.color) return c.meta.color;
  return plots?.find((p) => p.color)?.color ?? null;
}

/**
 * Where a dragged cell lands. Cells are dragged by their number tab and dropped between other
 * cells, into or out of folders (as in Desmos). Folders move with everything inside them.
 */
import type { Cell } from '../state/doc';

/** A cell on screen, with its vertical extent in the list's content coordinates. */
export interface Row {
  cell: Cell;
  top: number;
  bottom: number;
}

export interface DropTarget {
  /** Insert before this cell (null: at the very end). */
  before: string | null;
  /** The folder it ends up in (null: top level). */
  parent: string | null;
  /** Where to draw the drop line. */
  y: number;
  /** Dropped onto a collapsed folder (it goes in at the end). */
  into?: string;
}

/** The cell and, for a folder, everything inside it: what moves together. */
export function blockIds(cells: Cell[], id: string): Set<string> {
  const c = cells.find((x) => x.id === id);
  const ids = new Set([id]);
  if (c?.type === 'folder') for (const x of cells) if (x.parent === id) ids.add(x.id);
  return ids;
}

/** The cell right after a folder's contents (null if the folder ends the list). */
export function afterFolder(cells: Cell[], folderId: string): string | null {
  let j = cells.findIndex((c) => c.id === folderId) + 1;
  while (j > 0 && j < cells.length && cells[j].parent === folderId) j++;
  return cells[j]?.id ?? null;
}

/**
 * The drop target for a pointer at (x, y). At the end of an open folder the pointer's x decides:
 * right of `indentX` keeps the cell inside the folder, left of it puts it after the folder.
 */
export function findTarget(rows: Row[], cells: Cell[], dragId: string, x: number, y: number, indentX: number): DropTarget | null {
  const dragged = cells.find((c) => c.id === dragId);
  if (!dragged || !rows.length) return null;
  const isFolder = dragged.type === 'folder';

  if (!isFolder) {
    for (const r of rows) {
      const c = r.cell;
      if (c.type !== 'folder' || !c.meta.collapsed || c.id === dragged.parent) continue;
      const band = (r.bottom - r.top) * 0.25;
      if (y > r.top + band && y < r.bottom - band) return { before: afterFolder(cells, c.id), parent: c.id, y: r.top, into: c.id };
    }
  }

  let best: DropTarget | null = null;
  let bestDist = Infinity;
  for (let i = 0; i <= rows.length; i++) {
    const above = rows[i - 1]?.cell;
    const below = rows[i]?.cell;
    const gy = rows[i] ? rows[i].top : rows[i - 1].bottom;
    const dist = Math.abs(y - gy);
    if (dist > bestDist) continue;
    let parent: string | null;
    if (below?.parent) {
      if (isFolder) continue; // folders don't nest
      parent = below.parent;
    } else {
      const open = above ? (above.type === 'folder' && !above.meta.collapsed ? above.id : (above.parent ?? null)) : null;
      parent = open && !isFolder && x > indentX ? open : null;
    }
    best = { before: below ? below.id : null, parent, y: gy };
    bestDist = dist;
  }
  return best;
}

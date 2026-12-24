import { describe, expect, it } from 'vitest';
import { cell, moveBlock, type Cell } from '../state/doc';
import { findTarget, type Row } from './dragdrop';

function make(): Cell[] {
  // a, [F: f1, f2], b
  const a = cell('a = 1');
  const F = cell('F', 'folder');
  const f1 = { ...cell('f1 = 1'), parent: F.id };
  const f2 = { ...cell('f2 = 2'), parent: F.id };
  const b = cell('b = 2');
  return [a, F, f1, f2, b];
}
const ids = (cs: Cell[]) => cs.map((c) => c.code);
const rowsOf = (cs: Cell[]): Row[] => cs.map((c, i) => ({ cell: c, top: i * 40, bottom: i * 40 + 40 }));

describe('moveBlock', () => {
  it('moves a cell before another, keeping its folder unless told', () => {
    const cs = make();
    expect(ids(moveBlock(cs, cs[4].id, cs[0].id, null))).toEqual(['b = 2', 'a = 1', 'F', 'f1 = 1', 'f2 = 2']);
  });
  it('moves a cell into and out of a folder', () => {
    const cs = make();
    const into = moveBlock(cs, cs[0].id, cs[3].id, cs[1].id);
    expect(ids(into)).toEqual(['F', 'f1 = 1', 'a = 1', 'f2 = 2', 'b = 2']);
    expect(into[2].parent).toBe(cs[1].id);
    const out = moveBlock(cs, cs[2].id, null, null);
    expect(ids(out)).toEqual(['a = 1', 'F', 'f2 = 2', 'b = 2', 'f1 = 1']);
    expect(out[4].parent).toBeNull();
  });
  it('moves a folder with its contents', () => {
    const cs = make();
    expect(ids(moveBlock(cs, cs[1].id, null, null))).toEqual(['a = 1', 'b = 2', 'F', 'f1 = 1', 'f2 = 2']);
  });
  it('returns the same array when nothing changes', () => {
    const cs = make();
    expect(moveBlock(cs, cs[0].id, cs[1].id, null)).toBe(cs);
    expect(moveBlock(cs, cs[1].id, cs[2].id, null)).toBe(cs); // a folder into itself
  });
});

describe('findTarget', () => {
  const cs = make();
  const rows = rowsOf(cs);
  it('drops between top-level cells', () => {
    expect(findTarget(rows, cs, cs[4].id, 0, 2, 100)).toMatchObject({ before: cs[0].id, parent: null });
  });
  it('drops between cells in a folder, into the folder', () => {
    expect(findTarget(rows, cs, cs[0].id, 0, 118, 100)).toMatchObject({ before: cs[3].id, parent: cs[1].id });
  });
  it('at the end of a folder, x decides inside or after', () => {
    expect(findTarget(rows, cs, cs[0].id, 150, 161, 100)).toMatchObject({ before: cs[4].id, parent: cs[1].id });
    expect(findTarget(rows, cs, cs[0].id, 50, 161, 100)).toMatchObject({ before: cs[4].id, parent: null });
  });
  it('folders only drop at the top level', () => {
    expect(findTarget(rows, cs, cs[1].id, 150, 118, 100)?.parent).toBeNull();
  });
  it('drops onto a collapsed folder', () => {
    const closed = cs.map((c) => (c.type === 'folder' ? { ...c, meta: { collapsed: true } } : c));
    const visible = closed.filter((c) => !c.parent);
    const t = findTarget(rowsOf(visible), closed, closed[4].id, 0, 60, 100);
    expect(t).toMatchObject({ into: closed[1].id, parent: closed[1].id, before: closed[4].id });
  });
});

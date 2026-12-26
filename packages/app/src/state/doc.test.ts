import { describe, expect, it, test } from 'vitest';
import { cell, emptyDoc, MAX_FILE, parseDoc, toPython, validFile, validInk } from './doc';

describe('graph settings', () => {
  it('reads older files without a polar setting as a square grid', () => {
    const d = parseDoc(JSON.stringify({ format: '3odesic', cells: [], settings: { grid: true, axes: false } }));
    expect(d.settings).toEqual({ grid: true, axes: false, polar: false });
  });

  it('exports a polar or hidden grid so the script draws the same graph', () => {
    const d = { ...emptyDoc(), cells: [cell('threo.plot(lambda theta: 1 + threo.cos(theta))')] };
    expect(toPython(d, null)).not.toContain('threo.grid(');
    expect(toPython({ ...d, settings: { grid: true, axes: true, polar: true } }, null)).toContain('threo.grid(polar=True)\n');
    expect(toPython({ ...d, settings: { grid: false, axes: false, polar: false } }, null)).toContain('threo.grid(show=False, axes=False)\n');
  });
});

test('a graph keeps only files that are what they claim: a good name, base64, at most 25 MB', () => {
  expect(validFile('notes.txt', btoa('hello'))).toBe(true);
  expect(validFile('empty.bin', '')).toBe(true);
  expect(validFile('notes.txt', '!')).toBe(false);
  expect(validFile('notes.txt', 'aGVsbG8')).toBe(false); // not padded to a multiple of 4
  expect(validFile('notes.txt', 'aG=sbG8=')).toBe(false); // padding only at the end
  expect(validFile('notes.txt', null)).toBe(false);
  expect(validFile('../escape.txt', btoa('x'))).toBe(false);
  expect(validFile('.hidden', btoa('x'))).toBe(false);
  // just under 25 MB, and just over
  const most = 'A'.repeat(Math.floor(MAX_FILE / 3) * 4);
  expect(validFile('big.bin', most)).toBe(true);
  expect(validFile('big.bin', most + 'AAAA')).toBe(false);
  // a shared or opened graph drops files that aren't
  const doc = parseDoc(JSON.stringify({ format: '3odesic', cells: [], files: { 'ok.txt': btoa('ok'), 'bad.txt': 'not base64!' } }));
  expect(Object.keys(doc.files ?? {})).toEqual(['ok.txt']);
});

test("a graph keeps what was written on its inks, for its own cells, and only strokes of numbers", () => {
  const cells = [{ id: 'a', type: 'code', code: 'ink = threo.ink()' }, { id: 'b', type: 'code', code: 'x = 1' }];
  const ink = {
    a: [[[0, 0, 1, 1], [2, 2], [1, 2, 3], ['x', 1], [NaN, 1], []], 'not strokes', [[4, 4]]],
    b: [[]], // nothing written
    gone: [[[0, 0]]], // a cell the graph doesn't have
  };
  const doc = parseDoc(JSON.stringify({ format: '3odesic', cells, ink }));
  // NaN is null in JSON: left out like the other strokes that aren't numbers; each ink keeps its place
  expect(doc.ink).toEqual({ a: [[[0, 0, 1, 1], [2, 2]], [], [[4, 4]]] });
  expect(parseDoc(JSON.stringify({ format: '3odesic', cells, ink: [1, 2] })).ink).toBeUndefined();
  expect(validInk({ x: [[[0, 0]]] })).toEqual({ x: [[[0, 0]]] }); // any cell, when none are given
  expect(validInk({ x: [[new Array(400_002).fill(0)]] })).toBeUndefined(); // too much
});

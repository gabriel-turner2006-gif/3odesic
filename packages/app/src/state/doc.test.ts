import { describe, expect, it } from 'vitest';
import { cell, emptyDoc, parseDoc, toPython } from './doc';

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

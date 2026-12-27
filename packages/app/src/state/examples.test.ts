import { describe, expect, it } from 'vitest';
import { EXAMPLES, fromScript } from './examples';

describe('examples from scripts', () => {
  it("turns a script's opening comment into the note and each # %% part into a cell", () => {
    const cells = fromScript(
      '# Title: what it is.\n# More of the same paragraph.\n#\n# A second paragraph.\n#\n# Open with: threo x.py\nimport numpy as np\nimport threo\n\n# %%\nx = 1\n\n# %% the next one\n# a comment\ny = x + 1\n\n\n',
    );
    expect(cells.map((c) => [c.type, c.code])).toEqual([
      ['note', 'Title: what it is. More of the same paragraph.\nA second paragraph.'],
      ['code', 'x = 1'],
      ['code', '# a comment\ny = x + 1'],
    ]);
  });

  it('opens Outliers as a note and its game, without a grid', () => {
    const doc = EXAMPLES.find((e) => e.name === 'Outliers')!.make();
    expect(doc.title).toBe('Outliers');
    expect(doc.settings).toMatchObject({ grid: false, axes: false });
    const [note, ...code] = doc.cells;
    expect(note.type).toBe('note');
    expect(note.code).toMatch(/^Outliers: a first-person shooter/);
    expect(note.code).not.toMatch(/import|Open with/);
    expect(code.length).toBeGreaterThan(8);
    expect(code.every((c) => c.type === 'code' && c.code.trim() && !c.code.includes('# %%'))).toBe(true);
    expect(code.some((c) => c.code.includes('@threo.loop'))).toBe(true);
  });
});

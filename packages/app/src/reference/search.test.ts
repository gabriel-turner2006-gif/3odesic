import { describe, expect, it } from 'vitest';
import type { ApiEntry } from '../kernel/protocol';
import { adaptExample, parseDoc, search } from './search';

function entry(name: string, summary = '', extra: Partial<ApiEntry> = {}): ApiEntry {
  return { name, signature: '()', kind: 'function', category: 'C', summary, doc: '', example: [], defs: [], members: [], ...extra };
}

describe('search', () => {
  const all = [
    entry('stdev', 'Sample standard deviation.'),
    entry('mean', 'Arithmetic mean.'),
    entry('normaldist', 'Normal distribution with mean mu.'),
    entry('nn.MLP', 'A fully connected network.'),
    entry('Circle', 'A circle.', { members: [{ name: '.area', doc: 'The area inside it.' }] }),
  ];
  it('ranks names first, then summaries, then everything else', () => {
    expect(search(all, 'mean').map((e) => e.name)).toEqual(['mean', 'normaldist']);
    expect(search(all, 'threo.mean')[0].name).toBe('mean');
    expect(search(all, 'mlp')[0].name).toBe('nn.MLP');
    expect(search(all, 'area').map((e) => e.name)).toEqual(['Circle']);
  });
  it('needs every word to match, and an empty query keeps everything in order', () => {
    expect(search(all, 'standard deviation').map((e) => e.name)).toEqual(['stdev']);
    expect(search(all, 'mean banana')).toEqual([]);
    expect(search(all, '  ')).toBe(all);
  });
});

describe('adding examples', () => {
  it('renames names the graph already uses, but not strings, attributes or keywords', () => {
    const cells = ['X = [1, 2]\nY = X\nthreo.plot(X, Y, label="X")', 'P.X + f(X=1)'];
    expect(adaptExample(cells, ['X', 'Y'], new Set(['X', 'X2']))).toEqual([
      'X3 = [1, 2]\nY = X3\nthreo.plot(X3, Y, label="X")',
      'P.X + f(X=1)',
    ]);
  });
  it('leaves an example alone when nothing clashes', () => {
    const cells = ['a = 1'];
    expect(adaptExample(cells, ['a'], new Set(['b']))).toBe(cells);
  });
});

describe('docs', () => {
  it('splits paragraphs, lists and indented code', () => {
    const blocks = parseDoc('First line\ncontinues.\n\n* one\n* two\n  more\n\nExample:\n\n    h = threo.plot(P)\n\n    h.color = "red"\n\nAfter.');
    expect(blocks).toEqual([
      { kind: 'p', text: 'First line continues.' },
      { kind: 'list', items: ['one', 'two more'] },
      { kind: 'p', text: 'Example:' },
      { kind: 'code', text: 'h = threo.plot(P)\n\nh.color = "red"' },
      { kind: 'p', text: 'After.' },
    ]);
  });
});

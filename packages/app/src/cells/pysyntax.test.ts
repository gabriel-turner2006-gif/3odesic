import { describe, expect, it } from 'vitest';
import { enterAction, scan } from './pysyntax';

const at = (code: string) => enterAction(code, code.length).kind;

describe('scan', () => {
  it('counts brackets outside strings and comments', () => {
    expect(scan('f(a, [1, 2').depth).toBe(2);
    expect(scan('s = "(" + \'[\'').depth).toBe(0);
    expect(scan('x = 1  # (').depth).toBe(0);
  });

  it('notices unterminated triple-quoted strings', () => {
    expect(scan('s = """abc').openString).toBe(true);
    expect(scan('s = """abc"""').openString).toBe(false);
    expect(scan("s = '''a\\'''").openString).toBe(true);
  });

  it('finds the last significant character, ignoring comments', () => {
    expect(scan('for i in range(3):  # loop').last).toBe(':');
    expect(scan('x = {"a": 1}').last).toBe('}');
  });
});

describe('enterAction', () => {
  it('makes a new cell after a complete statement', () => {
    expect(at('X = threo.unirandom(100, 0, 1)')).toBe('newcell');
    expect(at('')).toBe('newcell');
    expect(at('threo.plot(P)')).toBe('newcell');
  });

  it('keeps typing inside open brackets, blocks and strings', () => {
    expect(at('X = threo.unirandom(100,')).toBe('newline');
    expect(at('def f(x):')).toBe('newline');
    expect(at('def f(x):\n    return x')).toBe('newline');
    expect(at('s = """hello')).toBe('newline');
    expect(at('x = 1 + \\')).toBe('newline');
    expect(at('@threo.loop(fps=30)')).toBe('newline');
  });

  it('ends an indented block on an empty line', () => {
    const code = 'def f(x):\n    return x\n    ';
    expect(enterAction(code, code.length)).toEqual({ kind: 'endblock', from: 'def f(x):\n    return x'.length });
  });

  it('inserts a newline when the cursor is not at the end', () => {
    expect(enterAction('a = 1\nb = 2', 5).kind).toBe('newline');
  });

  it('treats a complete multi-line statement at the end as done', () => {
    expect(at('P = threo.pointarray(X,\n    Y)')).toBe('newcell');
    expect(at('x = [1,\n     2] + \\\n    [3]')).toBe('newcell');
    expect(at('if True:\n    y = (1,\n2)')).toBe('newline');
  });

  it('drops a trailing empty line when finishing a cell', () => {
    expect(enterAction('x = 1\n', 6)).toEqual({ kind: 'endblock', from: 5 });
  });
});

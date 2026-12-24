/**
 * Just enough Python lexing to decide what Enter should do, following the REPL's rules:
 * a complete statement makes a new cell; an open bracket, a trailing `:` or an indented
 * block keeps typing in the same cell.
 */

export interface PyScan {
  /** Unclosed ( [ { */
  depth: number;
  /** Inside an unterminated triple-quoted string. */
  openString: boolean;
  /** Last character that is not whitespace or part of a comment. */
  last: string;
  /** The text ends with a line-continuation backslash. */
  continuation: boolean;
  /** Where the last logical line (statement) starts. */
  logicalStart: number;
}

export function scan(text: string): PyScan {
  let depth = 0;
  let last = '';
  let logicalStart = 0;
  let i = 0;
  const n = text.length;
  while (i < n) {
    const ch = text[i];
    if (ch === '#') {
      while (i < n && text[i] !== '\n') i++;
      continue;
    }
    if (ch === '"' || ch === "'") {
      const triple = text.startsWith(ch.repeat(3), i);
      const quote = triple ? ch.repeat(3) : ch;
      i += quote.length;
      let closed = false;
      while (i < n) {
        if (text[i] === '\\') {
          i += 2;
          continue;
        }
        if (!triple && text[i] === '\n') break; // unterminated one-line string: let Python report it
        if (text.startsWith(quote, i)) {
          i += quote.length;
          closed = true;
          break;
        }
        i++;
      }
      if (!closed && triple) return { depth, openString: true, last: ch, continuation: false, logicalStart };
      last = ch;
      continue;
    }
    if (ch === '\\' && text[i + 1] === '\n') {
      i += 2;
      continue;
    }
    if (ch === '\n' && depth === 0) logicalStart = i + 1;
    if (ch === '(' || ch === '[' || ch === '{') depth++;
    else if (ch === ')' || ch === ']' || ch === '}') depth = Math.max(0, depth - 1);
    if (!/\s/.test(ch)) last = ch;
    i++;
  }
  const continuation = /\\[ \t]*$/.test(text) && !/#[^\n]*\\[ \t]*$/.test(text);
  return { depth, openString: false, last, continuation, logicalStart };
}

export type EnterAction =
  /** Insert a newline (with indentation) in this cell. */
  | { kind: 'newline' }
  /** The statement is complete: make a new cell below. */
  | { kind: 'newcell' }
  /** An empty line ended an indented block: drop that line and make a new cell. */
  | { kind: 'endblock'; from: number };

/** What Enter does with the cursor at `cursor` in `code`. */
export function enterAction(code: string, cursor: number): EnterAction {
  if (code.slice(cursor).trim() !== '') return { kind: 'newline' };
  const before = code.slice(0, cursor);
  const s = scan(before);
  if (s.openString || s.depth > 0 || s.continuation || s.last === ':') return { kind: 'newline' };
  const lineStart = before.lastIndexOf('\n') + 1;
  const line = before.slice(lineStart);
  // an empty last line finishes the cell (and ends any block), like a blank line in the REPL
  if (line.trim() === '' && lineStart > 0) return { kind: 'endblock', from: lineStart - 1 };
  if (/^\s*@/.test(line)) return { kind: 'newline' };
  // inside an indented block: keep going until an empty line
  if (/^[ \t]/.test(before.slice(s.logicalStart))) return { kind: 'newline' };
  return { kind: 'newcell' };
}

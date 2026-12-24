/** The Reference page's logic, kept free of React so it can be tested: search, examples, docs. */
import type { ApiEntry } from '../kernel/protocol';

/** Entries matching every word of `query`, best first (names beat summaries beat the rest). */
export function search(entries: ApiEntry[], query: string): ApiEntry[] {
  const terms = query
    .toLowerCase()
    .replace(/\bthreo\./g, '')
    .split(/[\s,()]+/)
    .filter(Boolean);
  if (!terms.length) return entries;
  const scored: { e: ApiEntry; s: number; i: number }[] = [];
  entries.forEach((e, i) => {
    const s = score(e, terms);
    if (s !== null) scored.push({ e, s, i });
  });
  return scored.sort((a, b) => b.s - a.s || a.i - b.i).map((x) => x.e);
}

function score(e: ApiEntry, terms: string[]): number | null {
  const name = e.name.toLowerCase();
  const short = name.startsWith('nn.') ? name.slice(3) : name;
  const summary = e.summary.toLowerCase();
  let rest: string | null = null;
  let total = 0;
  for (const t of terms) {
    if (name === t || short === t) total += 100;
    else if (short.startsWith(t) || name.startsWith(t)) total += 60;
    else if (name.includes(t)) total += 35;
    else if (summary.includes(t)) total += 12 + Math.max(0, 6 - summary.length / 20); // focused summaries first
    else {
      rest ??= [e.category, e.doc, ...e.members.flatMap((m) => [m.name, m.doc]), ...e.example].join(' ').toLowerCase();
      if (!rest.includes(t)) return null;
      total += 4;
    }
  }
  return total;
}

/**
 * An example's cells, with the names it defines renamed where the graph already uses them
 * (`X` → `X2`), so adding it never clashes with the user's own cells. Strings are left alone, as
 * are keyword arguments (written `name=value`, without spaces, in the examples).
 */
export function adaptExample(cells: string[], defs: string[], taken: Set<string>): string[] {
  const renames = new Map<string, string>();
  const used = new Set([...taken, ...defs]);
  for (const d of defs) {
    if (!taken.has(d)) continue;
    let i = 2;
    while (used.has(`${d}${i}`)) i++;
    renames.set(d, `${d}${i}`);
    used.add(`${d}${i}`);
  }
  if (!renames.size) return cells;
  const names = [...renames.keys()].map((n) => n.replace(/[^\w]/g, '')).join('|');
  const word = new RegExp(`(?<![.\\w])(${names})(?!\\w|=(?!=))`, 'g');
  const strings = /("(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*')/;
  return cells.map((code) =>
    code
      .split(strings)
      .map((part, i) => (i % 2 ? part : part.replace(word, (m) => renames.get(m) ?? m)))
      .join(''),
  );
}

export type DocBlock = { kind: 'p'; text: string } | { kind: 'code'; text: string } | { kind: 'list'; items: string[] };

/** Docstring text as paragraphs, bulleted lists and (indented) code blocks. */
export function parseDoc(text: string): DocBlock[] {
  const out: DocBlock[] = [];
  const lines = text.split('\n');
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) {
      i++;
      continue;
    }
    if (/^ {2,}\S/.test(line)) {
      const code: string[] = [];
      while (i < lines.length && (/^ {2,}/.test(lines[i]) || (!lines[i].trim() && /^ {2,}\S/.test(lines[i + 1] ?? '')))) {
        code.push(lines[i]);
        i++;
      }
      const indent = Math.min(...code.filter((l) => l.trim()).map((l) => l.length - l.trimStart().length));
      out.push({ kind: 'code', text: code.map((l) => l.slice(indent)).join('\n') });
      continue;
    }
    if (/^[*-] /.test(line)) {
      const items: string[] = [];
      while (i < lines.length && lines[i].trim()) {
        if (/^[*-] /.test(lines[i])) items.push(lines[i].slice(2).trim());
        else items[items.length - 1] += ' ' + lines[i].trim();
        i++;
      }
      out.push({ kind: 'list', items });
      continue;
    }
    const para: string[] = [];
    while (i < lines.length && lines[i].trim() && !/^ {2,}\S/.test(lines[i]) && !/^[*-] /.test(lines[i])) {
      para.push(lines[i].trim());
      i++;
    }
    out.push({ kind: 'p', text: para.join(' ') });
  }
  return out;
}

import { get, set } from 'idb-keyval';
import { bridge } from './bridge';
import { cell, emptyDoc, parseDoc, toPython, type GraphDoc } from './doc';
import { useStore } from './store';

const KEY = '3o:current';

/** The graph saved in this browser, if any. */
export async function loadSaved(): Promise<GraphDoc | null> {
  try {
    const text = await get<string>(KEY);
    return text ? parseDoc(text) : null;
  } catch {
    return null;
  }
}

/** Save the document to IndexedDB shortly after each change. */
export function startAutosave(): void {
  let timer: ReturnType<typeof setTimeout> | null = null;
  useStore.subscribe((s, prev) => {
    if (s.doc === prev.doc) return;
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => {
      void set(KEY, JSON.stringify(useStore.getState().doc)).catch(() => {});
    }, 400);
  });
}

function download(name: string, text: string, type: string): void {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function fileBase(title: string): string {
  return (title.trim() || 'graph').replace(/[^\w\- ]+/g, '').replace(/\s+/g, '-').toLowerCase() || 'graph';
}

export function saveFile(): void {
  const doc = useStore.getState().doc;
  download(`${fileBase(doc.title)}.3o.json`, JSON.stringify(doc, null, 2), 'application/json');
}

/** Export as a `.py` script with the cells in dependency order. */
export async function exportPython(): Promise<void> {
  const doc = useStore.getState().doc;
  let order: string[] | null = null;
  let fns: Record<string, string[]> = {};
  try {
    const out = JSON.parse(await bridge.kernel.call('export_order')) as { order: string[]; fns: Record<string, string[]> };
    order = out.order;
    fns = out.fns ?? {};
  } catch {
    order = null;
  }
  download(`${fileBase(doc.title)}.py`, toPython(doc, order, fns), 'text/x-python');
}

/** Open a `.3o.json` graph, or a `.py` file (split into cells at `# %%` markers or statements). */
export async function openFile(file: File): Promise<void> {
  const text = await file.text();
  if (file.name.endsWith('.py')) {
    let parts: string[];
    try {
      parts = JSON.parse(await bridge.kernel.call('split', [text]));
    } catch {
      parts = [text];
    }
    const doc = emptyDoc();
    doc.title = file.name.replace(/\.py$/, '');
    doc.cells = parts.map((p) => cell(p.replace(/^# %%[^\n]*\n?/, '')));
    if (!doc.cells.length) doc.cells = [cell('')];
    useStore.getState().setDoc(doc);
    return;
  }
  useStore.getState().setDoc(parseDoc(text));
}

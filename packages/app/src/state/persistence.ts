import { bridge } from './bridge';
import { server, useLocalFile, type FileInfo } from '../local';
import { docFromScript, emptyDoc, parseDoc, toPython, type GraphDoc } from './doc';
import { startGraph } from './graphs';
import { useStore } from './store';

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

/** Open a `.3o.json` graph, or a `.py` file (split into cells at `# %%` markers or statements),
 * as a new graph in the list. */
export async function openFile(file: File): Promise<void> {
  const text = await file.text();
  if (file.name.endsWith('.py')) {
    let parts: string[];
    try {
      parts = JSON.parse(await bridge.kernel.call('split', [text]));
    } catch {
      parts = [text];
    }
    await startGraph(docFromScript(file.name.replace(/\.py$/, ''), parts), { keep: true, foreign: true });
    return;
  }
  await startGraph(parseDoc(text), { keep: true, foreign: true });
}

// -- the local app: the graph is a file in a folder, saved as it changes ----------------------

/** The document as last loaded from or saved to the file: unchanged documents aren't written. */
let lastSaved = '';

/** What counts as a change. Before a graph's first save, moving the view doesn't: the graph
 * fits its view when it opens, and that alone shouldn't create a file. */
function saveKey(doc: GraphDoc, exists: boolean): string {
  return JSON.stringify(exists ? doc : { ...doc, viewport: null });
}
let saving: Promise<void> | null = null;
let again = false;

/** The document a file holds (or starts as): its graph, a script's cells, or a new graph. */
export function docFromInfo(info: FileInfo): GraphDoc {
  if (info.doc) return parseDoc(JSON.stringify(info.doc));
  if (info.cells) return docFromScript(info.title, info.cells);
  const doc = emptyDoc();
  if (info.title !== 'untitled' && !/^untitled-\d+$/.test(info.title)) doc.title = info.title;
  return doc;
}

/** Show a file's graph (it isn't written until it changes). */
function show(info: FileInfo, doc: GraphDoc = docFromInfo(info)): void {
  lastSaved = saveKey(doc, info.exists);
  useLocalFile.getState().set({ name: info.name, folder: info.folder, exists: info.exists, source: info.source, error: null });
  document.title = `${info.name} · 3odesic`;
  useStore.getState().setDoc(doc);
}

/** Write the graph to its file if it changed since it was loaded or last saved. */
export function saveLocal(): Promise<void> {
  if (saving) {
    again = true;
    return saving;
  }
  saving = (async () => {
    do {
      again = false;
      const doc = useStore.getState().doc;
      const exists = useLocalFile.getState().file?.exists ?? false;
      if (saveKey(doc, exists) === lastSaved) continue;
      useLocalFile.getState().set({ saving: true });
      try {
        const out = await server.save(doc);
        lastSaved = saveKey(doc, true);
        useLocalFile.getState().set({ exists: out.exists, source: null, saving: false, error: null });
      } catch (e) {
        useLocalFile.getState().set({ saving: false, error: (e as Error).message });
        break;
      }
    } while (again);
  })().finally(() => {
    saving = null;
  });
  return saving;
}

/** Load the file the `threo` command opened, and save changes to it. */
export async function startLocal(): Promise<void> {
  show(await server.doc());
  let timer: ReturnType<typeof setTimeout> | null = null;
  useStore.subscribe((s, prev) => {
    if (s.doc === prev.doc) return;
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => void saveLocal(), 400);
  });
  // a last save when the tab closes (best effort: the request may not finish)
  window.addEventListener('pagehide', () => void saveLocal());
}

/** Switch to another graph or script in the folder (after saving this one). */
export async function openLocal(name: string): Promise<void> {
  await saveLocal();
  show(await server.open(name));
}

/** Start a new graph file (named after `stem`), holding `doc` or an empty graph. */
export async function newLocal(stem: string, doc?: GraphDoc): Promise<void> {
  await saveLocal();
  const info = await server.create(stem);
  show(info, doc);
}


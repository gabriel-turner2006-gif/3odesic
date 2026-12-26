import { create } from 'zustand';
import { delMany, get, getMany, set, setMany, update } from 'idb-keyval';
import { bridge } from './bridge';
import { parseDoc, type GraphDoc } from './doc';
import { useStore } from './store';

/**
 * The graphs kept in this browser (on the website; the `threo` command keeps them as files).
 *
 * Each graph is saved under its own id, so opening another graph, an example or a shared link
 * never replaces one. A graph is kept once it is changed: opening an example or a link and only
 * looking at it adds nothing to the list. The next visit reopens the graph saved last.
 *
 * A graph from elsewhere (a link or a file) is "foreign": its code wasn't written here, so it
 * never shares a Python with another graph (Bridge.opening).
 */
export interface GraphEntry {
  id: string;
  title: string;
  /** When it was last changed or opened (ms since 1970). */
  at: number;
  /** It came from a link or a file. */
  foreign?: boolean;
}

const INDEX = '3o:graphs';
const LAST = '3o:last';
const docKey = (id: string) => `3o:graph:${id}`;
/** A graph's files, saved apart from the rest: they can be large and rarely change. */
const filesKey = (id: string) => `3o:graph-files:${id}`;
/** Where the one graph was saved before the list (moved into the list on first load). */
const OLD = '3o:current';
const OLD_FILES = '3o:current-files';

type Files = GraphDoc['files'];

export const useGraphs = create<{ list: GraphEntry[]; current: string | null }>(() => ({ list: [], current: null }));

/** The open graph's id in the list, or null until it is changed (and kept). */
let current: string | null = null;
/** An unkept graph as it was opened, to tell when it is first changed. */
let opened: { key: string; files: Files } | null = null;
/** The document `show` opened: not a change. */
let shown: GraphDoc | null = null;
/** The files last written for the open graph. */
let savedFiles: Files | null = null;
/** The open graph came from a link or a file. */
let foreign = false;
/** The address is the open graph's link (/g/<id>): it goes back to the app's own when the graph
 * is kept or another opens, so a reload never brings back the link's version. */
let atLink = false;
let timer: ReturnType<typeof setTimeout> | null = null;
/** Saves, one after another. */
let queue: Promise<void> = Promise.resolve();
/** When the list was last written for the open graph (its time needn't move on every keystroke). */
let listed = { id: '', title: '', at: 0 };

function graphId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(9));
  return [...bytes].map((b) => (b % 36).toString(36)).join('') + Date.now().toString(36).slice(-3);
}

/** What counts as a change: not the view, which a graph fits when it opens. */
function contentKey(doc: GraphDoc): string {
  const { files: _files, viewport: _viewport, ...rest } = doc;
  return JSON.stringify(rest);
}

function sameFiles(a: Files, b: Files): boolean {
  const ka = Object.keys(a ?? {});
  return ka.length === Object.keys(b ?? {}).length && ka.every((k) => a![k] === b?.[k]);
}

function sorted(list: GraphEntry[]): GraphEntry[] {
  return [...list].sort((a, b) => b.at - a.at);
}

async function readList(): Promise<GraphEntry[]> {
  const list = await get<GraphEntry[]>(INDEX);
  return Array.isArray(list) ? list.filter((e) => e && typeof e.id === 'string') : [];
}

async function refresh(): Promise<void> {
  useGraphs.setState({ list: sorted(await readList()), current });
}

/** Move the graph saved before there was a list into it. */
async function migrate(): Promise<void> {
  const [index, old] = await getMany<unknown>([INDEX, OLD]);
  if (index || typeof old !== 'string') return;
  let title = 'Untitled graph';
  try {
    title = parseDoc(old).title;
  } catch {
    return;
  }
  const id = graphId();
  const files = await get<Files>(OLD_FILES);
  await setMany([
    [docKey(id), old],
    [filesKey(id), files ?? {}],
  ]);
  await setMany([
    [INDEX, [{ id, title, at: Date.now() }]],
    [LAST, id],
  ]);
  await delMany([OLD, OLD_FILES]);
}

function leaveLink(): void {
  if (atLink) history.replaceState(null, '', '/');
  atLink = false;
}

/** Show a graph: `id` is its place in the list, or null for one that isn't kept until changed. */
function show(doc: GraphDoc, id: string | null, from: { foreign?: boolean; link?: boolean } = {}): void {
  leaveLink();
  bridge.opening(!!from.foreign);
  current = id;
  opened = id ? null : { key: contentKey(doc), files: doc.files };
  savedFiles = id ? doc.files : null;
  foreign = !!from.foreign;
  atLink = !!from.link;
  shown = doc;
  useGraphs.setState({ current: id });
  useStore.getState().setDoc(doc);
}

async function load(id: string): Promise<GraphDoc | null> {
  try {
    const [text, files] = await getMany<unknown>([docKey(id), filesKey(id)]);
    if (typeof text !== 'string') return null;
    const doc = parseDoc(text);
    return files && typeof files === 'object' && Object.keys(files).length ? parseDoc(JSON.stringify({ ...doc, files })) : doc;
  } catch {
    return null;
  }
}

async function save(): Promise<void> {
  const doc = useStore.getState().doc;
  if (doc === shown) return;
  if (!current) {
    if (!opened || (contentKey(doc) === opened.key && sameFiles(doc.files, opened.files))) return;
    current = graphId();
    opened = null;
    useGraphs.setState({ current });
    leaveLink();
  }
  const id = current;
  const { files, ...rest } = doc;
  await set(docKey(id), JSON.stringify(rest));
  if (files !== savedFiles) {
    await set(filesKey(id), files ?? {});
    savedFiles = files;
  }
  const now = Date.now();
  if (listed.id !== id || listed.title !== doc.title || now - listed.at > 60_000) {
    await update<GraphEntry[]>(INDEX, (list) => {
      const rest = (Array.isArray(list) ? list : []).filter((e) => e.id !== id);
      return [...rest, { id, title: doc.title, at: now, ...(foreign ? { foreign: true } : {}) }];
    });
    await set(LAST, id);
    listed = { id, title: doc.title, at: now };
    await refresh();
  }
}

function saveSoon(): void {
  if (timer) clearTimeout(timer);
  timer = setTimeout(() => {
    timer = null;
    queue = queue.then(save).catch(() => {});
  }, 400);
}

/** Save the open graph now if it has changes waiting. */
export function flush(): Promise<void> {
  if (timer) {
    clearTimeout(timer);
    timer = null;
    queue = queue.then(save).catch(() => {});
  }
  return queue;
}

/** Load the list (moving an older saved graph into it), and keep the open graph saved. */
export async function startGraphs(): Promise<void> {
  try {
    await migrate();
  } catch {
    // an older browser store that can't be read: start a list anyway
  }
  await refresh().catch(() => {});
  useStore.subscribe((s, prev) => {
    if (s.doc !== prev.doc && s.doc !== shown) saveSoon();
  });
  window.addEventListener('pagehide', () => void flush());
  document.addEventListener('visibilitychange', () => document.visibilityState === 'hidden' && void flush());
}

/** Reopen the graph saved last. False if there is none. */
export async function openLast(): Promise<boolean> {
  const id = await get<string>(LAST).catch(() => undefined);
  const doc = id ? await load(id) : null;
  if (!id || !doc) return false;
  show(doc, id, { foreign: await isForeign(id) });
  void touch(id);
  return true;
}

async function isForeign(id: string): Promise<boolean> {
  return (await readList()).some((e) => e.id === id && e.foreign);
}

/** Keep the graph on screen as an unkept graph: the opening example when the page starts, or a
 * graph just deleted (`from` says where it came from). */
export function adopt(from: { foreign?: boolean } = {}): void {
  const doc = useStore.getState().doc;
  current = null;
  opened = { key: contentKey(doc), files: doc.files };
  shown = doc;
  savedFiles = null;
  foreign = !!from.foreign;
}

/** Mark a graph as opened now: it moves to the top of the list, and is the one reopened next. */
async function touch(id: string): Promise<void> {
  const now = Date.now();
  await update<GraphEntry[]>(INDEX, (list) => (Array.isArray(list) ? list : []).map((e) => (e.id === id ? { ...e, at: now } : e)));
  await set(LAST, id);
  listed = { id, title: useStore.getState().doc.title, at: now };
  await refresh();
}

/** Open a graph from the list (after saving the open one). */
export async function openGraph(id: string): Promise<void> {
  await flush();
  const doc = await load(id);
  if (!doc) throw new Error('it is no longer saved in this browser');
  show(doc, id, { foreign: await isForeign(id) });
  await touch(id);
}

/**
 * Open a graph that isn't in the list yet: a new graph, an example, a file or a shared link
 * (after saving the open one). It is kept once it is changed, or straight away with `keep`.
 * `foreign`: it came from a file or a link; `link`: the address is its link's.
 */
export async function startGraph(doc: GraphDoc, opts: { keep?: boolean; foreign?: boolean; link?: boolean } = {}): Promise<void> {
  await flush();
  show(doc, null, { foreign: opts.foreign || opts.link, link: opts.link });
  if (opts.keep) {
    // kept as it is: as though it had just changed
    opened = { key: '', files: undefined };
    shown = null;
    queue = queue.then(save).catch(() => {});
    await queue;
  }
}

/** Keep the open graph in the list now, if it isn't yet (sharing a graph keeps it). */
export async function keep(): Promise<void> {
  if (!current) {
    if (timer) clearTimeout(timer);
    timer = null;
    opened = { key: '', files: undefined };
    shown = null;
    queue = queue.then(save).catch(() => {});
  }
  await flush();
}

/** Delete a graph from this browser. Deleting the open graph leaves it on screen, unkept (as a
 * new graph), so nothing vanishes from under the pointer; changing it keeps it again. */
export async function deleteGraph(id: string): Promise<void> {
  if (id === current) {
    if (timer) clearTimeout(timer);
    timer = null;
    await queue;
    adopt({ foreign });
    useGraphs.setState({ current: null });
  }
  await update<GraphEntry[]>(INDEX, (list) => (Array.isArray(list) ? list : []).filter((e) => e.id !== id));
  await delMany([docKey(id), filesKey(id)]);
  if ((await get<string>(LAST)) === id) await set(LAST, (await readList()).sort((a, b) => b.at - a.at)[0]?.id ?? '');
  if (listed.id === id) listed = { id: '', title: '', at: 0 };
  await refresh();
}

/** The open graph's id in the list (null until it is kept). */
export function currentGraph(): string | null {
  return current;
}

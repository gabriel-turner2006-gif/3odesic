import { create } from 'zustand';
import { get, update } from 'idb-keyval';
import { bridge } from './bridge';
import { parseDoc, validInk, type GraphDoc } from './doc';
import { currentGraph, keep, startGraph } from './graphs';

/**
 * Share links: a copy of the graph published at 3odesic.com/g/<id> (worker/share.ts keeps it).
 * There are no accounts: the browser that shares a link keeps the key that takes it down.
 */
export interface SharedLink {
  id: string;
  url: string;
  /** Takes the link down: only this browser has it. */
  key: string;
  title: string;
  at: number;
  /** The graph in this browser it was shared from (null if it wasn't kept). */
  graph: string | null;
  /** What was shared (a hash of the graph without its view), to tell when the graph has changed since. */
  sig: string;
}

const SHARES = '3o:shares';
/** A link's path. */
export const LINK = /^\/g\/([A-Za-z0-9]{10})\/?$/;
/** The most a shared graph unpacks to (a link is at most 5 MB packed). */
const MAX_UNPACKED = 64 * 1024 * 1024;
const MAX_PICTURE = 380 * 1024;

export const useShares = create<{ links: SharedLink[] }>(() => ({ links: [] }));

export async function loadShares(): Promise<void> {
  const links = await get<SharedLink[]>(SHARES).catch(() => undefined);
  useShares.setState({ links: Array.isArray(links) ? links : [] });
}

/** The graph as it is shared: `format` first, which is how the Worker recognises one. Ink goes
 * only for the cells it has (the open graph keeps a deleted cell's, for undo). */
function serialize(doc: GraphDoc): string {
  const { format: _format, version: _version, ink: _ink, ...rest } = doc;
  const ink = validInk(doc.ink, new Set(doc.cells.map((c) => c.id)));
  return JSON.stringify({ format: '3odesic', version: 1, ...rest, ...(ink ? { ink } : {}) });
}

/** What a link holds, apart from where the view is (moving around isn't a change). */
export async function signature(doc: GraphDoc): Promise<string> {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(serialize({ ...doc, viewport: null })));
  return [...new Uint8Array(digest).slice(0, 16)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

async function gzip(text: string): Promise<Blob> {
  return new Response(new Blob([text]).stream().pipeThrough(new CompressionStream('gzip'))).blob();
}

/** Unpack a shared graph, stopping at MAX_UNPACKED bytes (a small file can unpack to a huge one). */
async function gunzip(body: ReadableStream<Uint8Array<ArrayBuffer>>): Promise<string> {
  const reader = body.pipeThrough(new DecompressionStream('gzip')).getReader();
  const decoder = new TextDecoder();
  let bytes = 0;
  let text = '';
  for (;;) {
    const { value, done } = await reader.read();
    if (done) return text + decoder.decode();
    bytes += value.byteLength;
    if (bytes > MAX_UNPACKED) {
      void reader.cancel();
      throw new Error('the graph is too big to open');
    }
    text += decoder.decode(value, { stream: true });
  }
}

function blob(canvas: HTMLCanvasElement, type: string, quality?: number): Promise<Blob | null> {
  return new Promise((done) => canvas.toBlob(done, type, quality));
}

/** The link's preview picture: the graph as it is on screen when this is called, 1200×630
 * (PNG, or JPEG if that's too big). */
export async function picture(): Promise<Blob | null> {
  const canvas = bridge.graph?.picture(600, 315, 2);
  if (!canvas) return null;
  const png = await blob(canvas, 'image/png');
  if (png && png.size <= MAX_PICTURE) return png;
  const jpeg = await blob(canvas, 'image/jpeg', 0.85);
  return jpeg && jpeg.size <= MAX_PICTURE ? jpeg : null;
}

async function failure(res: Response, what: string): Promise<Error> {
  const body = (await res.json().catch(() => null)) as { error?: string } | null;
  return new Error(body?.error ?? `${what} (${res.status})`);
}

function offline(e: unknown): Error {
  return e instanceof TypeError ? new Error("3odesic can't be reached. Are you online?") : (e as Error);
}

/** Publish the graph at a new link. The graph is kept in this browser's list first, if it wasn't yet. */
export async function share(doc: GraphDoc, preview: Blob | null): Promise<SharedLink> {
  await keep();
  const text = serialize(doc);
  const form = new FormData();
  form.set('graph', await gzip(text), 'graph.json.gz');
  form.set('title', doc.title);
  if (preview) form.set('preview', preview, preview.type === 'image/jpeg' ? 'preview.jpg' : 'preview.png');
  let res: Response;
  try {
    res = await fetch('/api/graphs', { method: 'POST', body: form });
  } catch (e) {
    throw offline(e);
  }
  if (!res.ok) throw await failure(res, "3odesic couldn't share the graph");
  const out = (await res.json()) as { id: string; key: string; url: string };
  const link: SharedLink = { id: out.id, url: out.url, key: out.key, title: doc.title, at: Date.now(), graph: currentGraph(), sig: await signature(doc) };
  // the link is public now: it is in the list on screen whatever happens, so it can be taken down
  useShares.setState((s) => ({ links: [...s.links, link] }));
  try {
    await update<SharedLink[]>(SHARES, (list) => [...(Array.isArray(list) ? list : []), link]);
  } catch (e) {
    // without its key saved, the link couldn't be taken down after this visit: take it down now
    const reason = (e as Error).message;
    try {
      await unshare(link.id);
    } catch {
      throw new Error(`The link was made, but this browser couldn't save its key (${reason}), and taking it down failed too. Take it down from "Links you've shared" before you close this page.`);
    }
    throw new Error(`This browser couldn't save the link's key (${reason}), so the link was taken down again. Free some space in the browser and try again.`);
  }
  return link;
}

/** Take a link down: it stops working for everyone. */
export async function unshare(id: string): Promise<void> {
  const link = useShares.getState().links.find((l) => l.id === id);
  if (!link) return;
  let res: Response;
  try {
    res = await fetch(`/api/graphs/${id}`, { method: 'DELETE', headers: { Authorization: `Bearer ${link.key}` } });
  } catch (e) {
    throw offline(e);
  }
  // 404: it's gone already
  if (!res.ok && res.status !== 404) throw await failure(res, "3odesic couldn't take the link down");
  useShares.setState((s) => ({ links: s.links.filter((l) => l.id !== id) }));
  await update<SharedLink[]>(SHARES, (list) => (Array.isArray(list) ? list : []).filter((l) => l.id !== id)).catch(() => {});
}

/** Open the graph at a link, as a graph of the visitor's own: it joins their list once they change
 * it, and the address goes back to 3odesic.com/ then (so reloading keeps their changes). */
export async function openShared(id: string): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`/api/graphs/${id}`);
  } catch (e) {
    throw offline(e);
  }
  if (!res.ok || !res.body) throw await failure(res, "3odesic couldn't open the graph");
  let doc: GraphDoc;
  try {
    doc = parseDoc(await gunzip(res.body));
  } catch (e) {
    throw new Error(`The link's graph can't be opened: ${(e as Error).message}`);
  }
  await startGraph(doc, { link: true });
}

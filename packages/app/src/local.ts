import { create } from 'zustand';

/**
 * The local app: 3odesic served by the `threo` command (threo/local/), with cells running on
 * the computer's own Python and graphs saved as files in a folder. Built with
 * `vite build --mode localapp`; the website build leaves all of this out.
 */
export const LOCAL = import.meta.env.MODE === 'localapp';

/** The session's secret, from the address the `threo` command opened. */
export const TOKEN = LOCAL ? (new URLSearchParams(location.search).get('token') ?? '') : '';

/** The graph file being edited, as the server describes it. */
export interface FileInfo {
  name: string;
  folder: string;
  /** False until the graph is first saved (new graphs, examples and imported scripts). */
  exists: boolean;
  title: string;
  /** The saved graph, if the file exists. */
  doc: unknown | null;
  /** A script opened as a graph: its cells. */
  cells: string[] | null;
  /** The script those cells came from. */
  source: string | null;
}

export interface FolderFile {
  name: string;
  kind: 'graph' | 'script';
  current: boolean;
}

export interface LocalFile {
  name: string;
  folder: string;
  exists: boolean;
  source: string | null;
  saving: boolean;
  error: string | null;
}

export const useLocalFile = create<{ file: LocalFile | null; set(f: Partial<LocalFile>): void }>((set) => ({
  file: null,
  set: (f) => set((s) => ({ file: { ...(s.file ?? { name: '', folder: '', exists: false, source: null, saving: false, error: null }), ...f } })),
}));

async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: { 'Content-Type': 'application/json', 'X-Threo-Token': TOKEN },
  });
  const body = (await res.json().catch(() => ({}))) as { error?: string };
  if (!res.ok) throw new Error(body.error || `${res.status} ${res.statusText}`);
  return body as T;
}

export const server = {
  doc: () => api<FileInfo>('api/doc'),
  save: (doc: unknown) => api<{ name: string; exists: boolean }>('api/doc', { method: 'PUT', body: JSON.stringify(doc) }),
  files: () => api<{ folder: string; files: FolderFile[] }>('api/files'),
  open: (name: string) => api<FileInfo>('api/open', { method: 'POST', body: JSON.stringify({ name }) }),
  create: (stem: string) => api<FileInfo>('api/new', { method: 'POST', body: JSON.stringify({ stem }) }),
};

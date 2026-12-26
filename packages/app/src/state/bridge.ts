import type { Graph2D } from '@3odesic/renderer';
import { KernelClient } from '../kernel/client';
import { LOCAL } from '../local';
import type { KernelUpdate, SyncCell } from '../kernel/protocol';
import { FILE_NAME, validFile, validInk, type InkKept } from './doc';
import { useStore } from './store';

/**
 * Wires the store, the kernel worker and the graph together:
 * document edits → (debounced) kernel syncs; kernel updates → results + scene ops.
 */
/** The most base64 a file message carries with the `threo` command (a multiple of 4, so each
 * piece decodes by itself): 6 MiB of the file, well under the server's 64 MiB a message. */
export const PIECE_CHARS = 8 * 1024 * 1024;

export class Bridge {
  kernel: KernelClient;
  graph: Graph2D | null = null;
  private pendingOps: KernelUpdate['ops'] = [];
  private syncTimer: ReturnType<typeof setTimeout> | null = null;
  private lastSync = '';
  private timeouts: string[] = [];
  private viewportTimer: ReturnType<typeof setTimeout> | null = null;
  /** The files the kernel has, so only changes are sent, and files it wrote aren't sent back. */
  private kernelFiles = new Map<string, string>();
  private transfers: Promise<unknown> = Promise.resolve();
  /** A graph from elsewhere (a link or a file) has run in this Python: its code may have left
   * something behind to read the next graph, so the next graph gets a new Python. */
  private foreignRan = false;
  /** This Python has been given a graph's code or files, which a graph from elsewhere mustn't see. */
  private exposed = false;
  /** The graph's ink as the kernel has it (the same object as the document's when they agree),
   * or null when it doesn't have the graph's ink yet. */
  private kernelInk: InkKept | undefined | null = null;

  constructor() {
    const st = useStore.getState();
    this.kernel = new KernelClient(
      {
        onBoot: (stage) => useStore.getState().setKernel({ status: 'booting', stage }),
        onReady: (python, executable) => {
          useStore.getState().setKernel({ status: 'ready', stage: 'Ready', python, executable });
          const g = this.graph;
          if (g) this.sendViewport(g.getViewport());
          // a new Python has none of the graph's files: they go first, so cells can open them
          this.kernelFiles.clear();
          void this.transfer(() => {
            this.syncFiles(true);
            this.lastSync = '';
            this.sync('load', true);
          });
        },
        onManifest: (manifest, categories) => useStore.getState().setManifest(manifest, categories),
        onBootError: (error) => useStore.getState().setKernel({ status: 'error', error }),
        onUpdate: (u) => this.onUpdate(u),
        onBusy: (busy, limited) => useStore.getState().setKernel({ busy, limited }),
        onPackages: (text) => useStore.getState().setKernel({ loading: text ?? undefined }),
        onRestart: (hung) => {
          if (hung) this.timeouts.push(hung);
          this.graph?.applyOps([{ op: 'clear' }]);
        },
      },
      st.doc.seed,
    );
    useStore.subscribe((s, prev) => {
      if (s.change.n !== prev.change.n && s.change.origin === 'load') {
        // another graph: its files and then its cells, together, so that the old graph's cells
        // never run on the new graph's files
        if (this.syncTimer) clearTimeout(this.syncTimer);
        void this.transfer(() => this.sync('load', this.syncFiles(true)));
        return;
      }
      if (s.change.n !== prev.change.n) this.scheduleSync();
      if (s.doc.files !== prev.doc.files) void this.transfer(() => this.syncFiles());
    });
  }

  /**
   * Another graph is about to open (before it is loaded into the store). A graph from elsewhere
   * never shares a Python with another graph: it gets a new one if this one has seen another
   * graph's code or files, and the graph after it gets a new one too. Graphs made in this
   * browser (and the examples) share one, so switching between them stays instant.
   */
  opening(foreign: boolean): void {
    if (this.kernel.started && (this.foreignRan || (foreign && this.exposed))) {
      this.kernelFiles.clear();
      this.kernelInk = null;
      this.lastSync = '';
      this.timeouts = [];
      useStore.getState().setKernel({ status: 'booting', stage: 'Starting Python…', busy: false, active: 0, loading: undefined });
      this.kernel.fresh();
    }
    this.foreignRan = foreign;
    this.exposed = false;
  }

  /** Run a file transfer once the ones before it are done, so that the pieces of two big files
   * (with the `threo` command) never interleave. */
  transfer<T>(job: () => T | Promise<T>): Promise<T> {
    const done = this.transfers.then(job);
    this.transfers = done.catch(() => undefined);
    return done;
  }

  start(): void {
    this.kernel.start();
  }

  attachGraph(g: Graph2D | null): void {
    this.graph = g;
    if (g && this.pendingOps.length) {
      g.applyOps(this.pendingOps);
      this.pendingOps = [];
    }
  }

  private onUpdate(u: KernelUpdate): void {
    if (u.ops.length) {
      if (this.graph) this.graph.applyOps(u.ops);
      else this.pendingOps.push(...u.ops);
    }
    if (u.files) {
      // from the graph's code, which could send anything: only what a graph can keep
      const files = Object.fromEntries(Object.entries(u.files).filter(([name, data]) => (data === null && FILE_NAME.test(name)) || validFile(name, data)));
      for (const [name, data] of Object.entries(files)) {
        if (data === null) this.kernelFiles.delete(name);
        else this.kernelFiles.set(name, data);
      }
      if (!LOCAL) useStore.getState().setFiles(files);
    }
    if (u.ink) this.keepInk(u.ink);
    if (u.filesTooBig?.length) {
      const names = u.filesTooBig.join(', ');
      const one = u.filesTooBig.length === 1;
      // after this update is shown, so the message doesn't hold it up
      setTimeout(() =>
        alert(
          `${names} ${one ? 'is' : 'are'} bigger than the 25 MB a graph on the website keeps, so this graph won't keep ${one ? 'it' : 'them'}: ` +
            `cells can use ${one ? 'it' : 'them'} until this page is closed. For bigger files, run 3odesic on your own Python (pip install threo, then threo).`,
        ),
      );
    }
    useStore.getState().applyUpdate(u);
  }

  /** Keep what was written on the graph's inks (from the graph's code, so checked), for the
   * graph's own cells: an update from before another graph opened says nothing about it. */
  private keepInk(reported: Record<string, number[][][] | null>): void {
    const st = useStore.getState();
    const cells = new Set(st.doc.cells.map((c) => c.id));
    const ink: Record<string, number[][][] | null> = {};
    for (const [id, strokes] of Object.entries(reported)) {
      if (cells.has(id)) ink[id] = strokes === null ? null : validInk({ [id]: strokes })?.[id] ?? null;
    }
    if (!Object.keys(ink).length) return;
    const agreed = this.kernelInk === st.doc.ink;
    st.setInk(ink);
    if (agreed) this.kernelInk = useStore.getState().doc.ink;
  }

  /** Send the kernel the graph's files that it doesn't have yet (and say which are gone), and
   * say whether there were any. `opening`: a graph was just opened, and its cells are sent next;
   * with the `threo` command, files already in the folder are kept rather than overwritten by
   * the graph's copies. */
  syncFiles(opening = false): boolean {
    if (!this.kernel.ready) return false;
    const files = useStore.getState().doc.files ?? {};
    const out: Record<string, string | null> = {};
    for (const [name, data] of Object.entries(files)) if (this.kernelFiles.get(name) !== data) out[name] = data;
    if (!LOCAL) for (const name of this.kernelFiles.keys()) if (!(name in files)) out[name] = null;
    if (!Object.keys(out).length) return false;
    for (const [name, data] of Object.entries(out)) {
      if (data === null) this.kernelFiles.delete(name);
      else this.kernelFiles.set(name, data);
    }
    if (Object.values(out).some((d) => d !== null)) this.exposed = true;
    this.sendFiles(out, { ...(opening ? { defer: true } : {}), ...(LOCAL && opening ? { keep: true } : {}) });
    return true;
  }

  /** Send files to the kernel. With the `threo` command they go over a WebSocket, whose messages
   * can't be too big: one file at a time, a big one in pieces. */
  private sendFiles(files: Record<string, string | null>, flags: { keep?: boolean; defer?: boolean }): void {
    if (!LOCAL) {
      this.kernel.send({ type: 'files', files, ...flags });
      return;
    }
    const names = Object.keys(files);
    names.forEach((name, i) => {
      const data = files[name];
      const pieces = data === null ? [null] : Array.from({ length: Math.max(1, Math.ceil(data.length / PIECE_CHARS)) }, (_, k) => data.slice(k * PIECE_CHARS, (k + 1) * PIECE_CHARS));
      pieces.forEach((piece, k) => this.sendFilePiece(name, piece, { ...flags, append: k > 0, more: i < names.length - 1 || k < pieces.length - 1 }));
    });
  }

  /** One file, or a piece of one (`append`: after the pieces before it). `more`: more files or
   * pieces are coming, and cells that read them wait for the last. */
  sendFilePiece(name: string, data: string | null, flags: { keep?: boolean; defer?: boolean; append?: boolean; more?: boolean }): void {
    this.kernel.send({
      type: 'files',
      files: { [name]: data },
      ...(flags.keep ? { keep: true } : {}),
      ...(flags.defer ? { defer: true } : {}),
      ...(flags.append ? { append: true } : {}),
      ...(flags.more ? { more: true } : {}),
    });
  }

  private scheduleSync(): void {
    const { origin, structural } = useStore.getState().change;
    if (this.syncTimer) clearTimeout(this.syncTimer);
    const delay = origin === 'typing' && !structural ? 120 : 0;
    this.syncTimer = setTimeout(() => this.sync(origin), delay);
  }

  /** Send the current cells (and the graph's ink, if the kernel doesn't have it); the kernel
   * works out what changed. */
  sync(origin = useStore.getState().change.origin, force = false): void {
    this.syncTimer = null;
    if (!this.kernel.ready) return;
    const doc = useStore.getState().doc;
    const cells: SyncCell[] = doc.cells.map((c) => ({ id: c.id, code: c.code, kind: c.type }));
    const key = JSON.stringify(cells) + doc.seed;
    const sendInk = force || origin === 'load' || doc.ink !== this.kernelInk;
    if (!force && key === this.lastSync && !this.timeouts.length && !sendInk) return;
    this.lastSync = key;
    const timeouts = this.timeouts;
    this.timeouts = [];
    if (cells.some((c) => c.code.trim())) this.exposed = true;
    this.kernel.send({ type: 'sync', cells, origin, seed: doc.seed, ...(timeouts.length ? { timeouts } : {}), ...(sendInk ? { ink: doc.ink ?? {} } : {}) });
    if (sendInk) this.kernelInk = doc.ink;
  }

  run(ids?: string[]): void {
    this.sync('explicit');
    this.kernel.send({ type: 'run', ids, origin: 'explicit' });
  }

  /** New random seed: every cell's random numbers change. */
  reroll(seed: number): void {
    useStore.getState().setSeed(seed);
    this.kernel.setSeed(seed);
    this.sync('explicit');
  }

  sendViewport(v: { xmin: number; xmax: number; ymin: number; ymax: number; width: number; height: number }): void {
    if (this.viewportTimer) clearTimeout(this.viewportTimer);
    this.viewportTimer = setTimeout(() => {
      this.kernel.send({ type: 'viewport', ...v });
    }, 30);
  }
}

export const bridge = new Bridge();

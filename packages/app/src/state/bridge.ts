import type { Graph2D } from '@3odesic/renderer';
import { KernelClient } from '../kernel/client';
import { LOCAL } from '../local';
import type { KernelUpdate, SyncCell } from '../kernel/protocol';
import { useStore } from './store';

/**
 * Wires the store, the kernel worker and the graph together:
 * document edits → (debounced) kernel syncs; kernel updates → results + scene ops.
 */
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
          this.syncFiles(true);
          this.lastSync = '';
          this.sync('load');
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
      if (s.change.n !== prev.change.n) this.scheduleSync();
      if (s.doc.files !== prev.doc.files) this.syncFiles(s.change.n !== prev.change.n && s.change.origin === 'load');
    });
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
      for (const [name, data] of Object.entries(u.files)) {
        if (data === null) this.kernelFiles.delete(name);
        else this.kernelFiles.set(name, data);
      }
      if (!LOCAL) useStore.getState().setFiles(u.files);
    }
    useStore.getState().applyUpdate(u);
  }

  /** Send the kernel the graph's files that it doesn't have yet (and say which are gone).
   * `opening`: a graph was just opened; with the `threo` command, files already in the folder
   * are kept rather than overwritten by the graph's copies. */
  syncFiles(opening = false): void {
    if (!this.kernel.ready) return;
    const files = useStore.getState().doc.files ?? {};
    const out: Record<string, string | null> = {};
    for (const [name, data] of Object.entries(files)) if (this.kernelFiles.get(name) !== data) out[name] = data;
    if (!LOCAL) for (const name of this.kernelFiles.keys()) if (!(name in files)) out[name] = null;
    if (!Object.keys(out).length) return;
    for (const [name, data] of Object.entries(out)) {
      if (data === null) this.kernelFiles.delete(name);
      else this.kernelFiles.set(name, data);
    }
    this.kernel.send({ type: 'files', files: out, ...(LOCAL && opening ? { keep: true } : {}) });
  }

  /** Files added by the person (dropped, or chosen from the menu). On the website the graph keeps
   * them; with the `threo` command they are written to the folder. */
  addFiles(files: Record<string, string>): void {
    if (LOCAL) {
      for (const [name, data] of Object.entries(files)) this.kernelFiles.set(name, data);
      this.kernel.send({ type: 'files', files });
    } else useStore.getState().setFiles(files);
  }

  private scheduleSync(): void {
    const { origin, structural } = useStore.getState().change;
    if (this.syncTimer) clearTimeout(this.syncTimer);
    const delay = origin === 'typing' && !structural ? 120 : 0;
    this.syncTimer = setTimeout(() => this.sync(origin), delay);
  }

  /** Send the current cells; the kernel works out what changed. */
  sync(origin = useStore.getState().change.origin, force = false): void {
    this.syncTimer = null;
    if (!this.kernel.ready) return;
    const cells: SyncCell[] = useStore.getState().doc.cells.map((c) => ({ id: c.id, code: c.code, kind: c.type }));
    const key = JSON.stringify(cells) + useStore.getState().doc.seed;
    if (!force && key === this.lastSync && !this.timeouts.length) return;
    this.lastSync = key;
    const timeouts = this.timeouts;
    this.timeouts = [];
    const seed = useStore.getState().doc.seed;
    this.kernel.send({ type: 'sync', cells, origin, seed, ...(timeouts.length ? { timeouts } : {}) });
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

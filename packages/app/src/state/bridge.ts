import type { Graph2D } from '@3odesic/renderer';
import { KernelClient } from '../kernel/client';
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

  constructor() {
    const st = useStore.getState();
    this.kernel = new KernelClient(
      {
        onBoot: (stage) => useStore.getState().setKernel({ status: 'booting', stage }),
        onReady: (python, executable) => {
          useStore.getState().setKernel({ status: 'ready', stage: 'Ready', python, executable });
          const g = this.graph;
          if (g) this.sendViewport(g.getViewport());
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
    useStore.getState().applyUpdate(u);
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

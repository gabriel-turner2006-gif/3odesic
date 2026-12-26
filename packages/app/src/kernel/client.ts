import { INTERRUPTIBLE, openChannel } from 'virtual:3o-channel';
import type { Channel } from './channel';
import type { ApiCategory, ApiEntry, FromWorker, KernelMsg, KernelUpdate, Origin } from './protocol';

/** Time a run may take before it is interrupted, by origin. Explicit runs have no limit. */
const LIMITS: Partial<Record<Origin | string, number>> = {
  typing: 1500,
  slider: 1500,
  drag: 1500,
  widget: 3000,
  ink: 3000,
  key: 1500,
  viewport: 3000,
  load: 8000,
};

export interface KernelEvents {
  onBoot(stage: string): void;
  onReady(python: string, executable?: string): void;
  onManifest(manifest: ApiEntry[], categories: ApiCategory[]): void;
  onBootError(error: string): void;
  onUpdate(u: KernelUpdate): void;
  onBusy(busy: boolean, limited: boolean): void;
  /** What is loading before a run ("Loading scikit-learn, scipy…"), or null. */
  onPackages(text: string | null): void;
  /** Called when Python had to be restarted because code hung without interrupt support. */
  onRestart(hungCell: string | null): void;
}

/** Main-thread handle on Python (a worker on the website, the computer's own in the local app). */
export class KernelClient {
  private channel: Channel | null = null;
  private calls = new Map<number, { resolve: (v: string) => void; reject: (e: Error) => void }>();
  private nextCall = 1;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private runningCell: string | null = null;
  private busy = false;
  ready = false;
  /** Runaway code can be interrupted (otherwise Python is restarted). */
  readonly isolated = INTERRUPTIBLE;

  constructor(private events: KernelEvents, private seed: number) {}

  /** Whether Python has been started (it may still be booting). */
  get started(): boolean {
    return this.channel !== null;
  }

  start(): void {
    this.ready = false;
    this.channel = openChannel(this.seed, {
      message: (m) => this.onMessage(m),
      error: (text) => this.events.onBootError(text),
    });
  }

  send(msg: KernelMsg): void {
    this.channel?.send(msg);
  }

  call(fn: string, args: unknown[] = []): Promise<string> {
    const id = this.nextCall++;
    return new Promise((resolve, reject) => {
      this.calls.set(id, { resolve, reject });
      this.channel?.call(id, fn, args);
    });
  }

  /** Stop whatever is running: interrupt Python, pause loops, cancel async cells. */
  stop(): void {
    if (!this.channel?.interrupt() && this.busy) this.restart();
    this.send({ type: 'stop' });
  }

  setSeed(seed: number): void {
    this.seed = seed;
  }

  private onMessage(m: FromWorker): void {
    switch (m.type) {
      case 'boot':
        this.events.onBoot(m.stage);
        break;
      case 'ready':
        this.ready = true;
        this.events.onReady(m.python, m.executable);
        break;
      case 'manifest':
        this.events.onManifest(m.manifest, m.categories);
        break;
      case 'boot-error':
        this.events.onBootError(m.error);
        break;
      case 'busy': {
        this.busy = true;
        this.runningCell = null;
        const limit = LIMITS[m.origin];
        this.clearTimer();
        if (limit) this.timer = setTimeout(() => this.timeout(), limit);
        this.events.onBusy(true, !!limit);
        break;
      }
      case 'idle':
        this.busy = false;
        this.clearTimer();
        this.events.onBusy(false, false);
        break;
      case 'packages':
        this.events.onPackages(m.text);
        break;
      case 'cell-start':
        this.runningCell = m.id;
        break;
      case 'update':
        this.events.onUpdate(m.update);
        break;
      case 'reply': {
        const c = this.calls.get(m.id);
        this.calls.delete(m.id);
        if (c) m.error ? c.reject(new Error(m.error)) : c.resolve(m.value ?? '');
        break;
      }
      case 'log':
        console.debug('[python]', m.text);
        break;
    }
  }

  private timeout(): void {
    this.timer = null;
    if (!this.busy) return;
    if (!this.channel?.interrupt()) this.restart();
  }

  /** Without SharedArrayBuffer the only way to stop runaway code is a fresh worker. */
  private restart(): void {
    this.renew(this.runningCell);
  }

  /** A new Python, sharing nothing with the one before: what a graph's code left behind (a
   * JavaScript listener, a module it changed) can't reach the next graph. */
  fresh(): void {
    this.renew(null);
  }

  private renew(hung: string | null): void {
    this.clearTimer();
    this.channel?.close();
    this.busy = false;
    for (const c of this.calls.values()) c.reject(new Error('kernel restarted'));
    this.calls.clear();
    this.events.onBusy(false, false);
    this.start();
    this.events.onRestart(hung);
  }

  private clearTimer(): void {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
  }
}

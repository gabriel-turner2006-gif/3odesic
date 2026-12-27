import type { SceneObject, SceneOp, SceneSnapshot, Settings } from '@3odesic/protocol';
import { toBytes, toF64 } from './arrays';

/** Objects with every numeric array normalised to Float64Array. */
export type Obj = SceneObject;

export function normalize(obj: SceneObject): Obj {
  const d = obj.data as unknown as Record<string, unknown>;
  const nd: Record<string, unknown> = { ...d };
  for (const key of ['xs', 'ys', 'values', 'heights']) {
    if (key in d) nd[key] = toF64(d[key] as Float64Array);
  }
  if (obj.kind === 'image') nd.rgba = toBytes(d.rgba as ArrayLike<number>);
  return { ...obj, style: { ...obj.style }, data: nd } as unknown as Obj;
}

export class SceneStore {
  objects = new Map<string, Obj>();
  settings: Settings = {};
  private order: Obj[] | null = null;
  version = 0;

  apply(ops: SceneOp[]): { settings?: Settings } {
    let settings: Settings | undefined;
    for (const op of ops) {
      if (op.op === 'upsert') {
        this.objects.set(op.obj.id, normalize(op.obj));
      } else if (op.op === 'remove') {
        this.objects.delete(op.id);
      } else if (op.op === 'clear') {
        this.objects.clear();
      } else if (op.op === 'settings') {
        this.settings = { ...this.settings, ...op.settings };
        settings = op.settings;
      }
    }
    this.order = null;
    this.version++;
    return { settings };
  }

  setSnapshot(s: SceneSnapshot): void {
    this.objects.clear();
    this.settings = { ...(s.settings ?? {}) };
    for (const o of s.objects) this.objects.set(o.id, normalize(o));
    this.order = null;
    this.version++;
  }

  /** Objects in draw order (z, then insertion). */
  sorted(): Obj[] {
    if (!this.order) {
      const arr = [...this.objects.values()];
      const idx = new Map(arr.map((o, i) => [o.id, i]));
      arr.sort((a, b) => (a.z ?? 0) - (b.z ?? 0) || layer(a) - layer(b) || idx.get(a.id)! - idx.get(b.id)!);
      this.order = arr;
    }
    return this.order;
  }

  touch(): void {
    this.version++;
  }
}

/** Draw order within the same z: pictures, shaded areas, then curves, then points, then labels (as in Desmos). */
function layer(o: Obj): number {
  switch (o.kind) {
    case 'image':
      return -1;
    case 'region':
    case 'polygon':
    case 'bars':
      return 0;
    case 'points':
      return 2;
    case 'label':
      return 3;
    default:
      return 1;
  }
}

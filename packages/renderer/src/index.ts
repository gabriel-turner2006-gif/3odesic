import type { SceneSnapshot } from '@3odesic/protocol';
import { Graph2D, type GraphOptions } from './Graph2D';

export { Graph2D } from './Graph2D';
export type { DragEvent, GraphOptions, Overrides, Selection } from './Graph2D';
export { Viewport } from './viewport';
export type { ViewState } from './viewport';
export { niceStep, formatTick, formatCoord, ticks } from './grid';
export { contour } from './marching';
export { SceneStore, normalize } from './scene';

/** Mount a graph showing a fixed scene (used by threo's standalone HTML pages). */
export function mountStatic(el: HTMLElement, snapshot: SceneSnapshot, opts: GraphOptions = {}): Graph2D {
  const g = new Graph2D(el, opts);
  g.setSnapshot(snapshot);
  const vp = snapshot.settings?.viewport;
  if (vp) g.setHome(vp[0], vp[1], vp[2], vp[3]);
  (window as unknown as { __threoGraph?: Graph2D }).__threoGraph = g;
  return g;
}

import { Graph2D } from '@3odesic/renderer';
import { useEffect, useRef } from 'react';
import { bridge } from '../state/bridge';
import type { GraphDoc } from '../state/doc';
import { useStore } from '../state/store';

const DEFAULT_VIEW: [number, number, number, number] = [-10, 10, -7, 7];

/** Cells hidden from the graph and colour overrides, from cell metadata (folders hide their contents). */
function overridesOf(doc: GraphDoc) {
  const hiddenFolders = new Set(doc.cells.filter((c) => c.type === 'folder' && c.meta.hidden).map((c) => c.id));
  const hidden = new Set<string>();
  const colors = new Map<string, string>();
  for (const c of doc.cells) {
    if (c.meta.hidden || (c.parent && hiddenFolders.has(c.parent))) hidden.add(c.id);
    if (c.meta.color) colors.set(c.id, c.meta.color);
  }
  return { hidden, colors };
}

function overridesKey(doc: GraphDoc): string {
  return doc.cells.map((c) => `${c.id}:${c.meta.hidden ? 1 : 0}:${c.meta.color ?? ''}:${c.parent ?? ''}`).join('|');
}

export function GraphView() {
  const host = useRef<HTMLDivElement>(null);
  const graph = useRef<Graph2D | null>(null);
  const active = useStore((s) => s.active);
  const loaded = useStore((s) => s.loaded);
  const settings = useStore((s) => s.doc.settings);
  const oKey = useStore((s) => overridesKey(s.doc));

  useEffect(() => {
    let saveTimer: ReturnType<typeof setTimeout> | null = null;
    const home = useStore.getState().doc.viewport ?? DEFAULT_VIEW;
    const g = new Graph2D(host.current!, {
      home,
      onDrag: (e) => bridge.kernel.send({ type: 'drag', id: e.id, index: e.index, x: e.x, y: e.y, phase: e.phase }),
      onViewportChange: (v) => {
        bridge.sendViewport(v);
        if (saveTimer) clearTimeout(saveTimer);
        saveTimer = setTimeout(() => useStore.getState().setViewport([v.xmin, v.xmax, v.ymin, v.ymax]), 400);
      },
      onSelect: (s) => {
        if (!s?.owner) return;
        useStore.getState().setActive(s.owner);
        document.querySelector(`[data-cell-id="${CSS.escape(s.owner)}"]`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
      },
      onClick: (x, y) => bridge.kernel.send({ type: 'click', x, y }),
      onInk: (id, xs, ys) => bridge.kernel.send({ type: 'ink', id, xs, ys }),
      onKey: (key, down) => bridge.kernel.send(key === null ? { type: 'key', all: true } : { type: 'key', key, down }),
    });
    graph.current = g;
    bridge.attachGraph(g);
    bridge.sendViewport(g.getViewport());
    return () => {
      if (saveTimer) clearTimeout(saveTimer);
      bridge.attachGraph(null);
      g.destroy();
      graph.current = null;
    };
  }, []);

  // a different document was opened: go to its view
  useEffect(() => {
    const g = graph.current;
    if (!g || loaded === 0) return;
    const v = useStore.getState().doc.viewport ?? DEFAULT_VIEW;
    g.setHome(v[0], v[1], v[2], v[3]);
    g.setViewport(v[0], v[1], v[2], v[3]);
  }, [loaded]);

  useEffect(() => {
    graph.current?.setOverrides(overridesOf(useStore.getState().doc));
  }, [oKey]);

  useEffect(() => {
    graph.current?.setHighlight(active);
  }, [active]);

  useEffect(() => {
    graph.current?.setDisplay(settings);
  }, [settings]);

  return <div className="graph" ref={host} data-testid="graph" />;
}

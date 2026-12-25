import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react';
import { CellList } from './cells/CellList';
import { KeyBar } from './cells/KeyBar';
import { GraphView } from './graph/GraphView';
import * as I from './icons';
import { useLayout } from './layout';
import { Reference } from './reference/Reference';
import { GraphTools, TopBar } from './TopBar';
import { useStore } from './state/store';

const MIN_PANEL = 280;
/** Phones: the graph's share of the height, between these. */
const MIN_SPLIT = 0.18;
const MAX_SPLIT = 0.8;

const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
const stored = (key: string) => Number(localStorage.getItem(key)) || null;

/**
 * Side by side (cells left, graph right) on wide and short screens; on phones in portrait the
 * graph is on top and the cells below, as in Desmos. The elements stay the same in every
 * layout (only their order and sizes change), so the graph and the editors are never rebuilt
 * when a phone is rotated.
 */
export function App() {
  const { stacked, short, touch, width: W } = useLayout();
  const [panel, setPanel] = useState(() => stored('3o:panel'));
  const [split, setSplit] = useState(() => stored('3o:split') ?? 0.45);
  const [collapsed, setCollapsed] = useState(false);
  const boot = useStore((s) => s.kernel);
  const reference = useStore((s) => s.reference.open);
  const main = useRef<HTMLElement>(null);
  const drag = useRef<{ x: number; w: number } | null>(null);

  // the cells panel: as dragged, else 480px on wide screens and 46% on narrower ones
  const width = clamp(panel ?? (W >= 1100 ? 480 : Math.round(W * 0.46)), MIN_PANEL, Math.max(MIN_PANEL, W - 260));

  useEffect(() => {
    if (panel) localStorage.setItem('3o:panel', String(Math.round(panel)));
  }, [panel]);
  useEffect(() => {
    localStorage.setItem('3o:split', split.toFixed(3));
  }, [split]);

  /** Phones: drag the cells toolbar up or down to share the height with the graph. */
  const grab = (e: ReactPointerEvent) => {
    const box = main.current?.getBoundingClientRect();
    if (!box || e.button !== 0) return;
    e.preventDefault();
    const target = e.currentTarget as HTMLElement;
    target.setPointerCapture(e.pointerId);
    const offset = e.clientY - (box.top + (collapsed ? box.height : split * box.height));
    const move = (ev: PointerEvent) => {
      const f = (ev.clientY - offset - box.top) / box.height;
      if (f > 0.92) setCollapsed(true);
      else {
        setCollapsed(false);
        setSplit(clamp(f, MIN_SPLIT, MAX_SPLIT));
      }
    };
    const up = () => {
      target.removeEventListener('pointermove', move);
      target.removeEventListener('pointerup', up);
      target.removeEventListener('pointercancel', up);
    };
    target.addEventListener('pointermove', move);
    target.addEventListener('pointerup', up);
    target.addEventListener('pointercancel', up);
  };

  const cls = ['app', stacked ? 'stacked' : 'side', short ? 'short' : '', touch ? 'touch' : '', collapsed ? 'collapsed' : ''].join(' ');
  return (
    <div className={cls}>
      <TopBar stacked={stacked} />
      <main className="main" ref={main}>
        <section className="panel" style={stacked ? undefined : { width }} data-testid="panel">
          <CellList
            tools={stacked ? <GraphTools /> : null}
            onGrab={stacked ? grab : undefined}
            trailing={
              stacked ? (
                <button className="icon-btn" title={collapsed ? 'Show cells' : 'Hide cells'} onClick={() => setCollapsed(!collapsed)} data-testid="toggle-cells">
                  {collapsed ? <I.Up /> : <I.Down />}
                </button>
              ) : (
                <button className="icon-btn" title="Hide cells" onClick={() => setCollapsed(true)} data-testid="toggle-cells">
                  <I.ChevronLeft />
                </button>
              )
            }
          />
        </section>
        <div
          className="resizer"
          role="separator"
          aria-orientation="vertical"
          onPointerDown={(e) => {
            (e.target as HTMLElement).setPointerCapture(e.pointerId);
            drag.current = { x: e.clientX, w: width };
          }}
          onPointerMove={(e) => {
            if (!drag.current) return;
            setPanel(clamp(drag.current.w + e.clientX - drag.current.x, MIN_PANEL, W - 240));
          }}
          onPointerUp={() => (drag.current = null)}
        />
        <section className="graph-wrap" style={stacked && !collapsed ? { flexBasis: `${split * 100}%` } : undefined}>
          <GraphView />
          {collapsed && !stacked ? (
            <button className="expand-panel icon-btn" title="Show cells" onClick={() => setCollapsed(false)}>
              <I.ChevronRight />
            </button>
          ) : null}
          {boot.status !== 'ready' ? (
            <div className={'boot' + (boot.status === 'error' ? ' error' : '')} data-testid="boot">
              {boot.status === 'error' ? (
                <>
                  <b>Python could not start.</b>
                  <pre>{boot.error}</pre>
                </>
              ) : (
                <>
                  <span className="spinner" /> {boot.stage}
                </>
              )}
            </div>
          ) : null}
        </section>
      </main>
      {touch ? <KeyBar /> : null}
      {reference ? <Reference /> : null}
    </div>
  );
}

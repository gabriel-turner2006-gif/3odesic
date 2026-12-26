import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent } from 'react';
import { CellList } from './cells/CellList';
import { KeyBar } from './cells/KeyBar';
import { GraphView } from './graph/GraphView';
import * as I from './icons';
import { useLayout } from './layout';
import { Reference } from './reference/Reference';
import { GraphTools, TopBar } from './TopBar';
import { LOCAL } from './local';
import { addFiles } from './state/files';
import { openFile } from './state/persistence';
import { notify, useNotice } from './state/notice';
import { useStore } from './state/store';

const MIN_PANEL = 280;
/** Phones: the graph's share of the height, between these. */
const MIN_SPLIT = 0.18;
const MAX_SPLIT = 0.8;

function Notice() {
  const text = useNotice((s) => s.text);
  if (!text) return null;
  return (
    <div className="notice" role="status" data-testid="notice">
      <I.Warning />
      <span>{text}</span>
      <button className="icon-btn" title="Close" onClick={() => notify(null)}>
        <I.Close />
      </button>
    </div>
  );
}

/** Files dropped on the page: a graph (or a script) opens; anything else is data, added to the
 * graph (or, with the `threo` command, to its folder) with a cell that opens it. */
function dropped(list: File[]) {
  const graph = list.length === 1 && !LOCAL && /\.(3o\.json|3o|py)$/i.test(list[0].name) ? list[0] : null;
  const fail = (e: unknown) => alert(`Couldn't add ${list.map((f) => f.name).join(', ')}: ${(e as Error).message}`);
  if (graph) void openFile(graph).catch(fail);
  else void addFiles(list).catch(fail);
}

/** Whether files are being dragged over the page, and taking them when they're dropped. The
 * listeners capture, so the code editors don't paste a dropped file's text. */
function useFileDrop(): boolean {
  const [over, setOver] = useState(false);
  useEffect(() => {
    let depth = 0;
    const files = (e: DragEvent) => !!e.dataTransfer?.types.includes('Files');
    const enter = (e: DragEvent) => {
      if (!files(e)) return;
      e.preventDefault();
      depth++;
      setOver(true);
    };
    const move = (e: DragEvent) => {
      if (!files(e)) return;
      e.preventDefault();
      e.dataTransfer!.dropEffect = 'copy';
    };
    const leave = (e: DragEvent) => {
      if (!files(e)) return;
      depth = Math.max(0, depth - 1);
      if (!depth) setOver(false);
    };
    const drop = (e: DragEvent) => {
      if (!files(e)) return;
      e.preventDefault();
      e.stopPropagation();
      depth = 0;
      setOver(false);
      const list = [...(e.dataTransfer?.files ?? [])];
      if (list.length) dropped(list);
    };
    window.addEventListener('dragenter', enter, true);
    window.addEventListener('dragover', move, true);
    window.addEventListener('dragleave', leave, true);
    window.addEventListener('drop', drop, true);
    return () => {
      window.removeEventListener('dragenter', enter, true);
      window.removeEventListener('dragover', move, true);
      window.removeEventListener('dragleave', leave, true);
      window.removeEventListener('drop', drop, true);
    };
  }, []);
  return over;
}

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
  const dropping = useFileDrop();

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
          <Notice />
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
      {dropping ? (
        <div className="drop-zone" data-testid="drop-zone">
          <div>
            <b>Drop to add to this graph</b>
            <span>{LOCAL ? 'Files are copied into the folder, for cells to open.' : 'Data (CSV, JSON, images…) is saved with the graph. A .3o.json graph opens.'}</span>
          </div>
        </div>
      ) : null}
    </div>
  );
}

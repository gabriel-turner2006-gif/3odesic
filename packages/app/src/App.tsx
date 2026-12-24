import { useEffect, useRef, useState } from 'react';
import { CellList } from './cells/CellList';
import { GraphView } from './graph/GraphView';
import * as I from './icons';
import { Reference } from './reference/Reference';
import { TopBar } from './TopBar';
import { useStore } from './state/store';

const MIN = 300;

export function App() {
  const [width, setWidth] = useState(() => Number(localStorage.getItem('3o:panel')) || 480);
  const [collapsed, setCollapsed] = useState(false);
  const boot = useStore((s) => s.kernel);
  const reference = useStore((s) => s.reference.open);
  const drag = useRef<{ x: number; w: number } | null>(null);

  useEffect(() => {
    localStorage.setItem('3o:panel', String(Math.round(width)));
  }, [width]);

  return (
    <div className="app">
      <TopBar />
      <main className="main">
        {collapsed ? (
          <button className="expand-panel icon-btn" title="Show cells" onClick={() => setCollapsed(false)}>
            <I.ChevronRight />
          </button>
        ) : (
          <>
            <section className="panel" style={{ width }}>
              <CellList />
              <button className="collapse-panel icon-btn" title="Hide cells" onClick={() => setCollapsed(true)}>
                <I.ChevronLeft />
              </button>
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
                const max = window.innerWidth - 240;
                setWidth(Math.max(MIN, Math.min(max, drag.current.w + e.clientX - drag.current.x)));
              }}
              onPointerUp={() => (drag.current = null)}
            />
          </>
        )}
        <section className="graph-wrap">
          <GraphView />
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
      {reference ? <Reference /> : null}
    </div>
  );
}

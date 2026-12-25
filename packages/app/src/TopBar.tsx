import { useEffect, useRef, useState, type ReactNode } from 'react';
import logo from '../../../brand/logo-white.svg';
import mark from '../../../brand/mark.svg';
import * as I from './icons';
import { useFlip } from './layout';
import { bridge } from './state/bridge';
import { emptyDoc, newSeed } from './state/doc';
import { EXAMPLES } from './state/examples';
import { exportPython, openFile, saveFile } from './state/persistence';
import { useStore } from './state/store';

function Popover({ button, children, className }: { button: (open: boolean, toggle: () => void) => ReactNode; children: (close: () => void) => ReactNode; className?: string }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const pop = useRef<HTMLDivElement>(null);
  useFlip(open, pop);
  useEffect(() => {
    if (!open) return;
    const close = (e: PointerEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false);
    };
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false);
    window.addEventListener('pointerdown', close);
    window.addEventListener('keydown', esc);
    return () => {
      window.removeEventListener('pointerdown', close);
      window.removeEventListener('keydown', esc);
    };
  }, [open]);
  return (
    <div className="pop-anchor" ref={ref}>
      {button(open, () => setOpen(!open))}
      {open ? (
        <div ref={pop} className={'popover ' + (className ?? '')}>
          {children(() => setOpen(false))}
        </div>
      ) : null}
    </div>
  );
}

function KernelStatus() {
  const k = useStore((s) => s.kernel);
  if (k.status === 'error') {
    return (
      <span className="status error" title={k.error}>
        <I.Warning /> <span className="label">Python failed to start</span>
      </span>
    );
  }
  if (k.status === 'booting') {
    return (
      <span className="status" data-testid="kernel-status">
        <span className="spinner" /> <span className="label">{k.stage}</span>
      </span>
    );
  }
  if (k.loading) {
    return (
      <span className="status busy" data-testid="kernel-status">
        <span className="spinner" /> <span className="label">{k.loading}</span>
      </span>
    );
  }
  const running = k.busy || k.active > 0;
  return (
    <span className="status-group">
      <span className={'status' + (running ? ' busy' : '')} data-testid="kernel-status" title={bridge.kernel.isolated ? '' : 'Runaway code is stopped by restarting Python (this page is not cross-origin isolated)'}>
        {k.busy ? <span className="spinner" /> : <span className="ok-dot" />}
        <span className="label">{k.busy ? 'running' : k.active > 0 ? `${k.active} running` : `Python ${k.python ?? ''}`}</span>
      </span>
      {running ? (
        <button className="btn small stop" onClick={() => bridge.kernel.stop()} title="Stop (Ctrl+.)" data-testid="stop">
          <I.Stop /> <span className="label">Stop</span>
        </button>
      ) : null}
    </span>
  );
}

/** Undo, redo, reroll and the graph settings: in the top bar, or in the cells toolbar on phones. */
export function GraphTools() {
  const settings = useStore((s) => s.doc.settings);
  const canUndo = useStore((s) => s.past.length > 0);
  const canRedo = useStore((s) => s.future.length > 0);
  return (
    <div className="tools">
      <button className="icon-btn" title="Undo (⌘Z)" disabled={!canUndo} onClick={() => useStore.getState().undo()}>
        <I.Undo />
      </button>
      <button className="icon-btn" title="Redo (⇧⌘Z)" disabled={!canRedo} onClick={() => useStore.getState().redo()}>
        <I.Redo />
      </button>
      <button className="icon-btn" title="Reroll random numbers" data-testid="reroll" onClick={() => bridge.reroll(newSeed())}>
        <I.Shuffle />
      </button>
      <Popover
        className="menu settings"
        button={(open, toggle) => (
          <button className={'icon-btn' + (open ? ' on' : '')} title="Graph settings" onClick={toggle}>
            <I.Gear />
          </button>
        )}
      >
        {() => (
          <>
            <label>
              <input type="checkbox" checked={settings.grid} onChange={(e) => useStore.getState().setSettings({ grid: e.target.checked })} />
              Grid
            </label>
            <label>
              <input type="checkbox" checked={settings.axes} onChange={(e) => useStore.getState().setSettings({ axes: e.target.checked })} />
              Axes
            </label>
            <label className={settings.grid ? '' : 'off'}>
              <input type="checkbox" checked={settings.polar} disabled={!settings.grid} onChange={(e) => useStore.getState().setSettings({ polar: e.target.checked })} data-testid="polar-grid" />
              Polar grid
            </label>
          </>
        )}
      </Popover>
    </div>
  );
}

export function TopBar({ stacked }: { stacked: boolean }) {
  const title = useStore((s) => s.doc.title);
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const mod = e.metaKey || e.ctrlKey;
      if (mod && e.key === 's') {
        e.preventDefault();
        saveFile();
      } else if (mod && e.key === 'o') {
        e.preventDefault();
        fileInput.current?.click();
      } else if (mod && e.key === '.') {
        e.preventDefault();
        bridge.kernel.stop();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  return (
    <header className="topbar">
      <div className="brand" title="3odesic">
        <img className="brand-logo" src={logo} alt="3odesic" />
        <img className="brand-mark" src={mark} alt="3odesic" />
      </div>
      <Popover
        className="menu file-menu"
        button={(open, toggle) => (
          <button className={'icon-btn' + (open ? ' on' : '')} title="Menu" onClick={toggle} data-testid="file-menu">
            <I.Menu />
          </button>
        )}
      >
        {(close) => (
          <>
            <button
              onClick={() => {
                useStore.getState().setDoc(emptyDoc());
                close();
              }}
            >
              New graph
            </button>
            <button
              onClick={() => {
                fileInput.current?.click();
                close();
              }}
            >
              Open… <kbd>⌘O</kbd>
            </button>
            <button
              onClick={() => {
                saveFile();
                close();
              }}
            >
              Save <kbd>⌘S</kbd>
            </button>
            <button
              data-testid="export-py"
              onClick={() => {
                void exportPython();
                close();
              }}
            >
              Export Python (.py)
            </button>
            <div className="menu-sep">Examples</div>
            {EXAMPLES.map((ex) => (
              <button
                key={ex.name}
                onClick={() => {
                  useStore.getState().setDoc(ex.make());
                  close();
                }}
              >
                {ex.name}
              </button>
            ))}
          </>
        )}
      </Popover>
      <input
        className="title"
        value={title}
        aria-label="Graph title"
        onChange={(e) => useStore.getState().setTitle(e.target.value)}
        onKeyDown={(e) => e.key === 'Enter' && (e.target as HTMLInputElement).blur()}
      />
      <div className="spacer" />
      <KernelStatus />
      <button className="ref-open" title="Every threo function, with examples" onClick={() => useStore.getState().openReference()} data-testid="open-reference">
        <I.Book /> <span>Reference</span>
      </button>
      {stacked ? null : <GraphTools />}
      <input
        ref={fileInput}
        type="file"
        accept=".json,.3o,.py,application/json,text/x-python"
        hidden
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (f) void openFile(f).catch((err) => alert(`Could not open ${f.name}: ${(err as Error).message}`));
          e.target.value = '';
        }}
      />
    </header>
  );
}

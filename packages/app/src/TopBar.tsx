import { useEffect, useRef, useState, type ReactNode } from 'react';
import logo from '../../../brand/logo-white.svg';
import mark from '../../../brand/mark.svg';
import * as I from './icons';
import { useFlip } from './layout';
import { bridge } from './state/bridge';
import { emptyDoc, newSeed } from './state/doc';
import { EXAMPLES } from './state/examples';
import { LOCAL, server, useLocalFile, type FolderFile } from './local';
import { addFiles, downloadFile, fileSize, removeFile } from './state/files';
import { ago } from './state/ago';
import { deleteGraph, openGraph, startGraph, useGraphs } from './state/graphs';
import { exportPython, newLocal, openFile, openLocal, saveFile, saveLocal } from './state/persistence';
import { useStore } from './state/store';
import { SharePanel } from './SharePanel';

const MAC = typeof navigator !== 'undefined' && /Mac|iPhone|iPad/.test(navigator.platform);
/** The shortcut key as the computer writes it. */
const MOD = MAC ? '⌘' : 'Ctrl+';

/** Whether a key pressed here is typing (which undoes itself, in a cell or a text box). */
function typingIn(t: EventTarget | null): boolean {
  return t instanceof Element && t.closest('input:not([type=range]):not([type=checkbox]), textarea, [contenteditable], .cm-editor') !== null;
}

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
      <span className="status error" title={k.error} data-testid="kernel-error">
        <I.Warning /> <span className="label">{LOCAL ? 'Not connected' : 'Python failed to start'}</span>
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
      <span
        className={'status' + (running ? ' busy' : '')}
        data-testid="kernel-status"
        title={
          LOCAL
            ? `Cells run on this computer's Python: ${k.executable ?? ''}`
            : bridge.kernel.isolated
              ? ''
              : 'Runaway code is stopped by restarting Python (this page is not cross-origin isolated)'
        }
      >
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
      <button className="icon-btn" title={`Undo (${MOD}Z)`} disabled={!canUndo} onClick={() => useStore.getState().undo()}>
        <I.Undo />
      </button>
      <button className="icon-btn" title={`Redo (${MAC ? '⇧⌘Z' : 'Ctrl+Y'})`} disabled={!canRedo} onClick={() => useStore.getState().redo()}>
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

function failed(what: string) {
  return (e: unknown) => alert(`${what}: ${(e as Error).message}`);
}

/** The files a graph keeps (on the website): download one, or take it out of the graph. */
function GraphFiles() {
  const files = useStore((s) => s.doc.files);
  const names = Object.keys(files ?? {}).sort((a, b) => a.localeCompare(b));
  if (!files || !names.length) return null;
  return (
    <>
      <div className="menu-sep">Files in this graph</div>
      {names.map((n) => (
        <div className="file-row" key={n} data-testid="graph-file">
          <button className="file-name" title={`Download ${n}`} onClick={() => downloadFile(n)}>
            <span>{n}</span>
            <span className="file-size">{fileSize(files[n])}</span>
          </button>
          <button
            className="file-remove"
            title={`Take ${n} out of this graph`}
            onClick={() => {
              if (confirm(`Take ${n} out of this graph? Cells that open it will stop working.`)) removeFile(n);
            }}
          >
            <I.Close />
          </button>
        </div>
      ))}
    </>
  );
}

/** The graphs kept in this browser, newest first: open one, or delete it. */
function YourGraphs({ close }: { close: () => void }) {
  const { list, current } = useGraphs();
  return (
    <>
      <div className="menu-sep first" title="Saved in this browser as you work. A graph you open is added once you change it.">
        Your graphs
      </div>
      {list.map((g) => (
        <div className={'file-row graph-row' + (g.id === current ? ' current' : '')} key={g.id} data-testid="your-graph">
          <button
            className="file-name"
            disabled={g.id === current}
            aria-current={g.id === current ? 'true' : undefined}
            onClick={() => {
              void openGraph(g.id).catch(failed(`Couldn't open ${g.title}`));
              close();
            }}
          >
            <span>{g.title || 'Untitled graph'}</span>
            <span className="file-size">{g.id === current ? 'open' : ago(g.at)}</span>
          </button>
          <button
            className="file-remove"
            title={`Delete ${g.title || 'Untitled graph'} from this browser`}
            onClick={() => {
              if (confirm(`Delete "${g.title || 'Untitled graph'}" from this browser? This can't be undone.`)) void deleteGraph(g.id).catch(failed("Couldn't delete it"));
            }}
          >
            <I.Close />
          </button>
        </div>
      ))}
      {list.length ? null : <div className="menu-empty">None yet. A graph is kept here once you change it.</div>}
    </>
  );
}

/** The website's menu. */
function WebMenu({ close, addFile, openFile }: { close: () => void; addFile: () => void; openFile: () => void }) {
  const [graphs, setGraphs] = useState(false);
  const count = useGraphs((s) => s.list.length);
  if (graphs) return <YourGraphs close={close} />;
  return (
    <>
      <button
        onClick={() => {
          void startGraph(emptyDoc());
          close();
        }}
      >
        New graph
      </button>
      <button data-testid="open-graphs" onClick={() => setGraphs(true)}>
        Your graphs… {count ? <span className="menu-count">{count}</span> : null}
      </button>
      <button
        onClick={() => {
          openFile();
          close();
        }}
      >
        Open a file… <kbd>{MOD}O</kbd>
      </button>
      <button
        title="Download this graph as a .3o.json file"
        onClick={() => {
          saveFile();
          close();
        }}
      >
        Download a copy <kbd>{MOD}S</kbd>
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
      <button
        data-testid="add-file"
        title="Data for cells to open (CSV, JSON, images…): saved with the graph. You can also drop files on the page."
        onClick={() => {
          addFile();
          close();
        }}
      >
        Add a file…
      </button>
      <GraphFiles />
      <div className="menu-sep">Examples</div>
      {EXAMPLES.map((ex) => (
        <button
          key={ex.name}
          onClick={() => {
            void startGraph(ex.make());
            close();
          }}
        >
          {ex.name}
        </button>
      ))}
    </>
  );
}

/** The local app's menu: graphs are files in the folder `threo` was started in. */
function LocalMenu({ close, addFile }: { close: () => void; addFile: () => void }) {
  const [files, setFiles] = useState<FolderFile[] | null>(null);
  const folder = useLocalFile((s) => s.file?.folder ?? '');
  if (files) {
    return (
      <>
        <div className="menu-sep first" title={folder}>
          In {folder.split(/[\\/]/).pop() || folder}
        </div>
        {files.map((f) => (
          <button
            key={f.name}
            className={f.current ? 'current' : ''}
            disabled={f.current}
            onClick={() => {
              void openLocal(f.name).catch(failed(`Couldn't open ${f.name}`));
              close();
            }}
          >
            {f.kind === 'script' ? <I.Code /> : <I.Graph />} {f.name}
          </button>
        ))}
        {files.length ? null : <div className="menu-empty">No graphs or scripts here yet</div>}
      </>
    );
  }
  return (
    <>
      <button
        onClick={() => {
          void newLocal('untitled').catch(failed("Couldn't start a graph"));
          close();
        }}
      >
        New graph
      </button>
      <button data-testid="open-local" onClick={() => void server.files().then((r) => setFiles(r.files), failed("Couldn't list the folder"))}>
        Open…
      </button>
      <button
        onClick={() => {
          void saveLocal();
          close();
        }}
      >
        Save <kbd>{MOD}S</kbd>
      </button>
      <button
        onClick={() => {
          saveFile();
          close();
        }}
      >
        Download a copy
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
      <button
        title="Copy a file into this folder, for cells to open"
        onClick={() => {
          addFile();
          close();
        }}
      >
        Add a file…
      </button>
      <div className="menu-sep">Examples</div>
      {EXAMPLES.map((ex) => (
        <button
          key={ex.name}
          onClick={() => {
            void newLocal(ex.name, ex.make()).catch(failed(`Couldn't open ${ex.name}`));
            close();
          }}
        >
          {ex.name}
        </button>
      ))}
    </>
  );
}

/** The local app: which file the graph is saved in, and whether it's saved. */
function FileChip() {
  const f = useLocalFile((s) => s.file);
  if (!f) return null;
  const state = f.error
    ? `Not saved: ${f.error}`
    : f.saving
      ? 'Saving…'
      : f.exists
        ? 'Saved'
        : f.source
          ? `Made from ${f.source}. Saved here once you change it.`
          : 'Saved here once you change it.';
  return (
    <span className={'file-chip' + (f.error ? ' error' : '')} title={`${f.folder}\n${f.name}\n${state}`} data-testid="file-chip" data-saved={f.exists && !f.saving && !f.error}>
      {f.error ? <I.Warning /> : null}
      {f.name}
    </span>
  );
}

export function TopBar({ stacked }: { stacked: boolean }) {
  const title = useStore((s) => s.doc.title);
  const fileInput = useRef<HTMLInputElement>(null);
  const dataInput = useRef<HTMLInputElement>(null);
  const addFile = () => dataInput.current?.click();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const mod = e.metaKey || e.ctrlKey;
      if (mod && e.key === 's') {
        e.preventDefault();
        if (LOCAL) void saveLocal();
        else saveFile();
      } else if (mod && e.key === 'o' && !LOCAL) {
        e.preventDefault();
        fileInput.current?.click();
      } else if (mod && e.key === '.') {
        e.preventDefault();
        bridge.kernel.stop();
      } else if (mod && /^[zy]$/i.test(e.key) && !e.altKey && !e.defaultPrevented && !typingIn(e.target)) {
        // undo and redo the graph from anywhere: after clicking the buttons, the graph or a slider
        // (in a cell, the cell's own keys do it)
        e.preventDefault();
        const st = useStore.getState();
        if (e.key.toLowerCase() === 'y' || e.shiftKey) st.redo();
        else st.undo();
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
        {(close) =>
          LOCAL ? <LocalMenu close={close} addFile={addFile} /> : <WebMenu close={close} addFile={addFile} openFile={() => fileInput.current?.click()} />
        }
      </Popover>
      <input
        className="title"
        value={title}
        aria-label="Graph title"
        onChange={(e) => useStore.getState().setTitle(e.target.value)}
        onKeyDown={(e) => e.key === 'Enter' && (e.target as HTMLInputElement).blur()}
      />
      {LOCAL ? <FileChip /> : null}
      <div className="spacer" />
      <KernelStatus />
      <button className="ref-open" title="Every threo function, with examples" onClick={() => useStore.getState().openReference()} data-testid="open-reference">
        <I.Book /> <span>Reference</span>
      </button>
      {LOCAL ? null : (
        <Popover
          className="share-pop"
          button={(open, toggle) => (
            <button className={'share-open' + (open ? ' on' : '')} title="Share a link to this graph" onClick={toggle} data-testid="share">
              <I.Share /> <span>Share</span>
            </button>
          )}
        >
          {() => <SharePanel />}
        </Popover>
      )}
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
      <input
        ref={dataInput}
        type="file"
        multiple
        hidden
        data-testid="add-file-input"
        onChange={(e) => {
          const list = [...(e.target.files ?? [])];
          if (list.length) void addFiles(list).catch(failed("Couldn't add the file"));
          e.target.value = '';
        }}
      />
    </header>
  );
}

import { memo, useCallback, useEffect, useRef, useState, type CSSProperties, type ReactNode, type PointerEvent as ReactPointerEvent } from 'react';
import * as I from '../icons';
import { useFlip } from '../layout';
import type { CellResult } from '../kernel/protocol';
import { numberCell, type Cell } from '../state/doc';
import { useStore } from '../state/store';
import { CodeEditor } from './CodeEditor';
import { blockIds, findTarget, type DropTarget, type Row } from './dragdrop';
import { cellColor, focusSibling, visibleCells } from './nav';
import { NumberSlider } from './NumberSlider';
import { Result } from './Result';

const PALETTE = ['#d1473f', '#2f6fbf', '#3a8f4a', '#6b4bb0', '#f08a24', '#262626', '#0e9aa7', '#c2185b'];

/** Shows `true` only once `deps` have stopped changing for `ms`. */
function useSettled(flag: boolean, ms: number, deps: unknown[]): boolean {
  const [settled, setSettled] = useState(false);
  useEffect(() => {
    setSettled(false);
    if (!flag) return;
    const t = setTimeout(() => setSettled(true), ms);
    return () => clearTimeout(t);
  }, [flag, ...deps]); // eslint-disable-line react-hooks/exhaustive-deps
  return flag && settled;
}

function ColorDot({ cell, result }: { cell: Cell; result: CellResult | undefined }) {
  const [menu, setMenu] = useState(false);
  const setMeta = useStore((s) => s.setMeta);
  const ref = useRef<HTMLDivElement>(null);
  const isFolder = cell.type === 'folder';
  const color = isFolder ? '#777' : cellColor(cell, result?.plots);
  useEffect(() => {
    if (!menu) return;
    const close = (e: PointerEvent) => {
      if (!ref.current?.contains(e.target as Node)) setMenu(false);
    };
    window.addEventListener('pointerdown', close);
    return () => window.removeEventListener('pointerdown', close);
  }, [menu]);
  if (!color || (!isFolder && !result?.plotCount)) return null;
  const hidden = !!cell.meta.hidden;
  let press: ReturnType<typeof setTimeout> | null = null;
  return (
    <div className="dot-wrap" ref={ref}>
      <button
        className={'dot' + (hidden ? ' hidden' : '')}
        style={{ '--c': color } as CSSProperties}
        title={hidden ? 'Show (right-click for colour)' : 'Hide (right-click for colour)'}
        data-testid="color-dot"
        onClick={() => setMeta(cell.id, { hidden: !hidden })}
        onContextMenu={(e) => {
          e.preventDefault();
          if (!isFolder) setMenu(true);
        }}
        onPointerDown={(e) => {
          if (e.pointerType === 'touch' && !isFolder) press = setTimeout(() => setMenu(true), 500);
        }}
        onPointerUp={() => press && clearTimeout(press)}
      />
      {menu ? (
        <div className="popover color-menu">
          {PALETTE.map((c) => (
            <button
              key={c}
              className={'swatch' + (cell.meta.color === c ? ' on' : '')}
              style={{ background: c }}
              title={c}
              onClick={() => {
                setMeta(cell.id, { color: c });
                setMenu(false);
              }}
            />
          ))}
          <button
            className="link"
            onClick={() => {
              setMeta(cell.id, { color: undefined });
              setMenu(false);
            }}
          >
            use code's colour
          </button>
        </div>
      ) : null}
    </div>
  );
}

function NoteBody({ cell }: { cell: Cell }) {
  const ref = useRef<HTMLTextAreaElement>(null);
  const focus = useStore((s) => (s.focus?.id === cell.id ? s.focus : null));
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = '0px';
    el.style.height = el.scrollHeight + 'px';
  }, [cell.code]);
  useEffect(() => {
    const el = ref.current;
    if (!focus || !el) return;
    el.focus();
    const pos = focus.at === 'start' ? 0 : el.value.length;
    el.setSelectionRange(pos, pos);
  }, [focus?.nonce]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <textarea
      ref={ref}
      className="note-text"
      value={cell.code}
      placeholder="Note"
      rows={1}
      onFocus={() => useStore.getState().setActive(cell.id)}
      onChange={(e) => useStore.getState().setCode(cell.id, e.target.value)}
      onKeyDown={(e) => {
        const el = e.currentTarget;
        const s = useStore.getState();
        if (e.key === 'Enter' && !e.shiftKey) {
          e.preventDefault();
          s.addCell(cell.id);
        } else if (e.key === 'Backspace' && el.value === '' && s.doc.cells.length > 1) {
          e.preventDefault();
          s.deleteCell(cell.id);
        } else if (e.key === 'ArrowUp' && el.selectionStart === 0 && el.selectionEnd === 0) {
          if (focusSibling(cell.id, -1)) e.preventDefault();
        } else if (e.key === 'ArrowDown' && el.selectionStart === el.value.length) {
          if (focusSibling(cell.id, 1)) e.preventDefault();
        }
      }}
    />
  );
}

function FolderBody({ cell }: { cell: Cell }) {
  const ref = useRef<HTMLInputElement>(null);
  const focus = useStore((s) => (s.focus?.id === cell.id ? s.focus : null));
  const count = useStore((s) => s.doc.cells.filter((c) => c.parent === cell.id).length);
  useEffect(() => {
    if (focus) ref.current?.focus();
  }, [focus?.nonce]); // eslint-disable-line react-hooks/exhaustive-deps
  const collapsed = !!cell.meta.collapsed;
  return (
    <div className="folder-head">
      <button
        className="icon-btn caret"
        title={collapsed ? 'Expand' : 'Collapse'}
        onClick={() => useStore.getState().setMeta(cell.id, { collapsed: !collapsed })}
      >
        {collapsed ? <I.ChevronRight /> : <I.ChevronDown />}
      </button>
      <I.Folder />
      <input
        ref={ref}
        className="folder-title"
        value={cell.code}
        placeholder="Folder"
        onFocus={() => useStore.getState().setActive(cell.id)}
        onChange={(e) => useStore.getState().setCode(cell.id, e.target.value)}
        onKeyDown={(e) => {
          const s = useStore.getState();
          if (e.key === 'Enter') {
            e.preventDefault();
            if (collapsed) s.setMeta(cell.id, { collapsed: false });
            s.addCell(cell.id);
          } else if (e.key === 'ArrowUp') {
            if (focusSibling(cell.id, -1)) e.preventDefault();
          } else if (e.key === 'ArrowDown') {
            if (focusSibling(cell.id, 1)) e.preventDefault();
          }
        }}
      />
      {collapsed ? <span className="muted small">{count} inside</span> : null}
    </div>
  );
}

interface RowProps {
  cell: Cell;
  index: number;
  /** Part of the block being dragged. */
  dragging: boolean;
  /** A collapsed folder the dragged cell would drop into. */
  dropInto: boolean;
  onTabDown(id: string, e: ReactPointerEvent): void;
}

const CellRow = memo(function CellRow({ cell, index, dragging, dropInto, onTabDown }: RowProps) {
  const r = useStore((s) => s.results[cell.id]);
  const isActive = useStore((s) => s.active === cell.id);
  const deleteCell = useStore((s) => s.deleteCell);
  // errors wait until typing pauses, so half-typed code doesn't flash red
  const showSyntax = useSettled(!!r?.syntax, 800, [cell.code]);
  const showError = useSettled(r?.status === 'error', 600, [cell.code]);
  const num = cell.type === 'code' ? numberCell(cell.code) : null;
  const errorLine = showError ? (r?.error?.line ?? null) : showSyntax ? (r?.syntax?.line ?? null) : null;
  const status = showError || showSyntax ? 'error' : r?.status ?? 'idle';
  const nested = !!cell.parent;
  const tab = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = tab.current;
    if (!el) return;
    const hold = (e: TouchEvent) => {
      if (document.body.classList.contains('holding-cell')) e.preventDefault();
    };
    el.addEventListener('touchmove', hold, { passive: false });
    return () => el.removeEventListener('touchmove', hold);
  }, []);
  return (
    <div
      className={['cell', cell.type, isActive ? 'active' : '', nested ? 'nested' : '', 'st-' + status, dragging ? 'dragging' : '', dropInto ? 'drop-into' : ''].join(' ')}
      data-cell-id={cell.id}
      data-testid="cell"
    >
      <div className="tab" ref={tab} title="Drag to move" data-testid="cell-tab" onPointerDown={(e) => onTabDown(cell.id, e)}>
        <span className="num">{index + 1}</span>
        <ColorDot cell={cell} result={r} />
      </div>
      <div className="body">
        {cell.type === 'code' ? (
          <>
            <CodeEditor id={cell.id} code={cell.code} errorLine={errorLine} />
            {num ? <NumberSlider cell={cell} value={num.value} /> : null}
            <Result id={cell.id} r={r} showSyntax={showSyntax} showError={showError} />
          </>
        ) : cell.type === 'note' ? (
          <NoteBody cell={cell} />
        ) : (
          <FolderBody cell={cell} />
        )}
      </div>
      <div className="actions">
        <button className="icon-btn" title="Delete" data-testid="delete-cell" onClick={() => deleteCell(cell.id, false)}>
          <I.Close />
        </button>
      </div>
    </div>
  );
});

function AddMenu() {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const pop = useRef<HTMLDivElement>(null);
  useFlip(open, pop);
  useEffect(() => {
    if (!open) return;
    const close = (e: PointerEvent) => {
      if (!ref.current?.contains(e.target as Node)) setOpen(false);
    };
    window.addEventListener('pointerdown', close);
    return () => window.removeEventListener('pointerdown', close);
  }, [open]);
  const add = (type: Cell['type']) => {
    const s = useStore.getState();
    const last = s.doc.cells[s.doc.cells.length - 1];
    s.addCell(last ? last.id : null, type);
    setOpen(false);
  };
  return (
    <div className="add-menu" ref={ref}>
      <button className="icon-btn add" title="Add" data-testid="add-cell" onClick={() => setOpen(!open)}>
        <I.Plus />
      </button>
      {open ? (
        <div className="popover menu" ref={pop}>
          <button onClick={() => add('code')}>
            <I.Code /> Code
          </button>
          <button onClick={() => add('note')}>
            <I.Note /> Note
          </button>
          <button onClick={() => add('folder')}>
            <I.Folder /> Folder
          </button>
        </div>
      ) : null}
    </div>
  );
}

/** First line of a cell, for the drag ghost. */
function summary(c: Cell): string {
  const first = c.code.split('\n').find((l) => l.trim()) ?? '';
  if (c.type === 'folder') return first || 'Folder';
  return first.trim() || (c.type === 'note' ? 'Note' : 'empty cell');
}

interface DragState {
  id: string;
  x: number;
  y: number;
  target: DropTarget | null;
  block: Set<string>;
}

/** Drag cells by their number tab: between cells, into and out of folders. */
function useCellDrag(list: React.RefObject<HTMLDivElement | null>) {
  const [drag, setDrag] = useState<DragState | null>(null);

  const onTabDown = useCallback(
    (id: string, e: ReactPointerEvent) => {
      if (e.button !== 0 || (e.target as HTMLElement).closest('.dot-wrap')) return;
      e.preventDefault();
      const el = list.current;
      if (!el) return;
      const sx = e.clientX;
      const sy = e.clientY;
      let active = false;
      let last = { x: sx, y: sy };
      let target: DropTarget | null = null;
      let raf = 0;
      const block = blockIds(useStore.getState().doc.cells, id);
      // Touch: a swipe on the tab scrolls the list, so a cell is picked up by holding it first.
      const touch = e.pointerType === 'touch';
      let held = false;
      const hold = touch
        ? setTimeout(() => {
            held = true;
            document.body.classList.add('holding-cell');
            navigator.vibrate?.(8);
          }, 350)
        : null;

      const measure = () => {
        const box = el.getBoundingClientRect();
        const doc = useStore.getState().doc;
        const rows: Row[] = [];
        for (const c of visibleCells(doc)) {
          const r = el.querySelector(`[data-cell-id="${CSS.escape(c.id)}"]`)?.getBoundingClientRect();
          if (r) rows.push({ cell: c, top: r.top - box.top + el.scrollTop, bottom: r.bottom - box.top + el.scrollTop });
        }
        const y = last.y - box.top + el.scrollTop;
        target = findTarget(rows, doc.cells, id, last.x, y, box.left + 44 + 24);
        setDrag({ id, x: last.x, y: last.y, target, block });
      };
      // scroll while the pointer is near the top or bottom edge
      const tick = () => {
        const box = el.getBoundingClientRect();
        const edge = 48;
        const dy = last.y < box.top + edge ? -(box.top + edge - last.y) : last.y > box.bottom - edge ? last.y - (box.bottom - edge) : 0;
        if (dy) {
          el.scrollTop += Math.max(-24, Math.min(24, dy / 2));
          measure();
        }
        raf = requestAnimationFrame(tick);
      };
      const move = (ev: PointerEvent) => {
        last = { x: ev.clientX, y: ev.clientY };
        if (!active) {
          if (Math.hypot(ev.clientX - sx, ev.clientY - sy) < (touch ? 8 : 5)) return;
          if (touch && !held) return end(false); // moved before the hold: the list scrolls instead
          active = true;
          document.body.classList.add('dragging-cell');
          raf = requestAnimationFrame(tick);
        }
        measure();
      };
      const end = (commit: boolean) => {
        window.removeEventListener('pointermove', move);
        window.removeEventListener('pointerup', up);
        window.removeEventListener('pointercancel', cancel);
        window.removeEventListener('keydown', esc);
        cancelAnimationFrame(raf);
        if (hold) clearTimeout(hold);
        document.body.classList.remove('dragging-cell', 'holding-cell');
        const s = useStore.getState();
        if (active && commit && target) s.moveTo(id, target.before, target.parent);
        else if (!active && !held && commit) s.requestFocus(id);
        setDrag(null);
      };
      const up = () => end(true);
      const cancel = () => end(false);
      const esc = (ev: KeyboardEvent) => ev.key === 'Escape' && end(false);
      window.addEventListener('pointermove', move);
      window.addEventListener('pointerup', up);
      window.addEventListener('pointercancel', cancel);
      window.addEventListener('keydown', esc);
    },
    [list],
  );
  return { drag, onTabDown };
}

interface ListProps {
  /** Extra buttons after Add (the graph tools on phones). */
  tools?: ReactNode;
  /** A button at the right end of the toolbar. */
  trailing?: ReactNode;
  /** Phones: dragging the toolbar resizes the graph above it. */
  onGrab?: (e: ReactPointerEvent) => void;
}

export function CellList({ tools, trailing, onGrab }: ListProps = {}) {
  const doc = useStore((s) => s.doc);
  const cells = visibleCells(doc);
  const list = useRef<HTMLDivElement>(null);
  const { drag, onTabDown } = useCellDrag(list);
  const dragged = drag ? doc.cells.find((c) => c.id === drag.id) : null;
  const t = drag?.target;
  return (
    <div className="cell-panel">
      <div
        className={'cell-toolbar' + (onGrab ? ' grab' : '')}
        data-testid="cell-toolbar"
        onPointerDown={onGrab ? (e) => !(e.target as HTMLElement).closest('button, .popover') && onGrab(e) : undefined}
      >
        <AddMenu />
        {tools}
        <span className="toolbar-space">{onGrab ? <span className="grabber" /> : null}</span>
        {trailing}
      </div>
      <div className="cells" data-testid="cells" ref={list}>
        {cells.map((c) => (
          <CellRow
            key={c.id}
            cell={c}
            index={doc.cells.indexOf(c)}
            dragging={!!drag?.block.has(c.id)}
            dropInto={!!t?.into && t.into === c.id}
            onTabDown={onTabDown}
          />
        ))}
        {t && !t.into ? <div className={'drop-line' + (t.parent ? ' nested' : '')} style={{ top: t.y }} data-testid="drop-line" /> : null}
        <div
          className="cells-tail"
          onClick={() => {
            const s = useStore.getState();
            const last = s.doc.cells[s.doc.cells.length - 1];
            if (last && last.type === 'code' && last.code === '') s.requestFocus(last.id);
            else s.addCell(last ? last.id : null);
          }}
        />
      </div>
      {drag && dragged ? (
        <div className="drag-ghost" style={{ left: drag.x + 14, top: drag.y - 14 }}>
          <span className="drag-ghost-num">{doc.cells.indexOf(dragged) + 1}</span>
          {summary(dragged)}
          {drag.block.size > 1 ? <span className="muted"> + {drag.block.size - 1}</span> : null}
        </div>
      ) : null}
    </div>
  );
}

import { useEffect, useState, type ReactNode } from 'react';
import * as I from '../icons';
import type { CellResult, DisplayValue, LoopInfo, WidgetInfo } from '../kernel/protocol';
import { bridge } from '../state/bridge';

/** Number text with `×10^n` drawn as a real exponent. */
export function Num({ text }: { text: string }) {
  const parts = text.split(/×10\^(-?\d+)/);
  if (parts.length === 1) return <>{text}</>;
  return (
    <>
      {parts.map((p, i) =>
        i % 2 ? (
          <span key={i} className="sci">
            ×10<sup>{p}</sup>
          </span>
        ) : (
          p
        ),
      )}
    </>
  );
}

/** The `= value` box under a cell. */
export function Value({ d, dim }: { d: DisplayValue; dim?: boolean }) {
  const [open, setOpen] = useState(false);
  if (d.type === 'scalar') {
    if (d.exact) {
      // a big integer: scientific notation, click for every digit
      return (
        <button
          className={'value value-exact' + (open ? ' open' : '') + (dim ? ' dim' : '')}
          data-testid="value"
          title={open ? 'Show in scientific notation' : `Show all ${d.exact.replace('-', '').length} digits`}
          onClick={() => setOpen(!open)}
        >
          <span className="eq">=</span>
          <span className="value-text">{open ? d.exact : <Num text={d.text ?? ''} />}</span>
        </button>
      );
    }
    return (
      <div className={'value' + (dim ? ' dim' : '')} data-testid="value">
        <span className="eq">=</span>
        <span className="value-text">
          <Num text={d.text ?? ''} />
        </span>
      </div>
    );
  }
  if (d.type === 'text') {
    return (
      <pre className={'value value-pre' + (dim ? ' dim' : '')} data-testid="value">
        {d.text}
      </pre>
    );
  }
  const items = d.items ?? [];
  const n = d.length ?? items.length;
  const [l, r] = d.braces === '{}' ? ['{', '}'] : d.noun === 'element tuple' ? ['(', ')'] : ['[', ']'];
  const preview: string[] = [];
  let width = 0;
  for (const it of items) {
    if (preview.length && width + it.length > 46) break;
    preview.push(it);
    width += it.length + 2;
  }
  const more = n > preview.length;
  return (
    <div className={'value value-list' + (dim ? ' dim' : '')} data-testid="value">
      {open ? (
        <div className="list-full">
          {l}
          {items.map((it, i) => (
            <span key={i} className="list-item">
              <Num text={it} />
              {i < items.length - 1 ? ', ' : ''}
            </span>
          ))}
          {n > items.length ? <span className="list-more">, … {n - items.length} more</span> : null}
          {r}
        </div>
      ) : (
        <span className="value-text">
          <span className="eq">=</span>
          {l}
          <Num text={preview.join(', ')} />
          {more ? ', …' : ''}
          {r}
        </span>
      )}
      <button className="pill" onClick={() => setOpen(!open)} data-testid="list-toggle">
        {n} {d.noun ?? 'element list'}
      </button>
    </div>
  );
}

function SliderWidget({ w }: { w: WidgetInfo }) {
  const [v, setV] = useState(w.value ?? 0);
  const [dragging, setDragging] = useState(false);
  useEffect(() => {
    if (!dragging && w.value !== undefined) setV(w.value);
  }, [w.value, dragging]);
  const step = w.step ?? ((w.max ?? 10) - (w.min ?? 0)) / 1000;
  return (
    <div className="widget slider-widget">
      {w.label ? <span className="widget-label">{w.label}</span> : null}
      <input
        type="range"
        min={w.min}
        max={w.max}
        step={step}
        value={v}
        onPointerDown={() => setDragging(true)}
        onPointerUp={() => setDragging(false)}
        onChange={(e) => {
          const x = parseFloat(e.target.value);
          setV(x);
          bridge.kernel.send({ type: 'widget', id: w.id, value: x });
        }}
      />
      <span className="widget-value">{Number(v.toPrecision(6))}</span>
    </div>
  );
}

function Widgets({ widgets }: { widgets: WidgetInfo[] }) {
  return (
    <div className="widgets">
      {widgets.map((w) =>
        w.kind === 'button' ? (
          <button key={w.id} className="btn widget-button" onClick={() => bridge.kernel.send({ type: 'widget', id: w.id })}>
            {w.label ?? 'button'}
          </button>
        ) : (
          <SliderWidget key={w.id} w={w} />
        ),
      )}
    </div>
  );
}

/** A loop is the cell's program: play / pause, one step at a time, or start over. */
function Loops({ loops }: { loops: LoopInfo[] }) {
  const send = (lp: LoopInfo, m: { running?: boolean; action?: 'step' | 'reset' }) =>
    bridge.kernel.send({ type: 'loop', id: lp.id, ...m });
  return (
    <div className="loops">
      {loops.map((lp) => (
        <div key={lp.id} className={'loop-bar' + (lp.running ? ' on' : '')} data-testid="loop">
          <button
            className="icon-btn round primary"
            title={lp.running ? 'Pause' : 'Play'}
            data-testid="loop-play"
            onClick={() => send(lp, { running: !lp.running })}
          >
            {lp.running ? <I.Pause /> : <I.Play />}
          </button>
          <button className="icon-btn small" title="Step: run one frame" data-testid="loop-step" onClick={() => send(lp, { action: 'step' })}>
            <I.StepForward />
          </button>
          <button
            className="icon-btn small"
            title="Reset: re-run the cells this one uses, back to the start"
            data-testid="loop-reset"
            onClick={() => send(lp, { action: 'reset' })}
          >
            <I.Reset />
          </button>
          <span className="loop-name">{lp.name}</span>
          <span className="loop-meta">
            {lp.finished ? <span className="loop-done">done · </span> : null}
            frame {lp.frame} · {lp.fps} fps
          </span>
        </div>
      ))}
    </div>
  );
}

function ErrorBox({ e, kind = 'error' }: { e: { type: string; message: string; traceback?: string }; kind?: string }) {
  const [open, setOpen] = useState(false);
  const tb = e.traceback?.trim();
  return (
    <div className={'msg ' + kind} data-testid="error">
      <I.Warning />
      <div className="msg-body">
        <span>
          <b>{e.type}</b>
          {e.message ? ': ' + e.message : ''}
        </span>
        {tb ? (
          <button className="link" onClick={() => setOpen(!open)}>
            {open ? 'hide details' : 'details'}
          </button>
        ) : null}
        {open && tb ? <pre className="traceback">{tb}</pre> : null}
      </div>
    </div>
  );
}

interface Props {
  id: string;
  r: CellResult | undefined;
  /** Show a pending syntax error (only once typing pauses). */
  showSyntax: boolean;
  /** Show a runtime error (only once typing pauses). */
  showError: boolean;
}

export function Result({ id, r, showSyntax, showError }: Props) {
  if (!r) return null;
  const parts: ReactNode[] = [];
  const syntax = showSyntax && r.syntax;
  if (syntax) {
    parts.push(
      <ErrorBox key="syntax" e={{ type: 'SyntaxError', message: syntax.message + (syntax.line ? ` (line ${syntax.line})` : '') }} />,
    );
  }
  switch (r.status) {
    case 'error':
      if (r.error && showError) parts.push(<ErrorBox key="err" e={r.error} />);
      break;
    case 'waiting':
      parts.push(
        <div key="wait" className="msg waiting" data-testid="waiting">
          waiting on cell {(r.waiting ?? []).join(', ')}
        </div>,
      );
      break;
    case 'timeout':
      parts.push(
        <div key="timeout" className="msg timeout" data-testid="timeout">
          <I.Clock />
          <span>took too long while you were typing, so it was paused</span>
          <button className="btn small" onClick={() => bridge.run([id])}>
            Run anyway
          </button>
        </div>,
      );
      break;
    case 'interrupted':
      parts.push(
        <div key="stopped" className="msg timeout">
          <I.Stop />
          <span>stopped</span>
          <button className="btn small" onClick={() => bridge.run([id])}>
            Run
          </button>
        </div>,
      );
      break;
  }
  if (r.active) {
    parts.push(
      <div key="active" className="msg running">
        <span className="spinner" />
        <span>running</span>
        <button className="btn small" onClick={() => bridge.kernel.stop()}>
          Stop
        </button>
      </div>,
    );
  }
  if (r.callbackError) parts.push(<ErrorBox key="cb" e={{ ...r.callbackError, type: 'in callback: ' + r.callbackError.type }} />);
  for (const w of r.warnings) {
    parts.push(
      <div key={'w' + w} className="msg warn">
        <I.Warning />
        <span>{w}</span>
      </div>,
    );
  }
  if (r.widgets.length) parts.push(<Widgets key="widgets" widgets={r.widgets} />);
  if (r.loops.length) parts.push(<Loops key="loops" loops={r.loops} />);
  if (r.stdout) {
    parts.push(
      <pre key="out" className="stdout" data-testid="stdout">
        {r.stdout.replace(/\n$/, '')}
      </pre>,
    );
  }
  const showValue = r.display && (r.status === 'ok' || r.status === 'running' || (r.syntax && r.status !== 'error'));
  if (showValue && r.display) parts.push(<Value key="value" d={r.display} dim={!!r.syntax} />);
  if (!parts.length) return null;
  return <div className="result">{parts}</div>;
}

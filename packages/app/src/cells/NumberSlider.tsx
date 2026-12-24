import { useEffect, useRef, useState } from 'react';
import * as I from '../icons';
import { autoStep, defaultSlider, formatNumber, numberCell, setNumber, type Cell } from '../state/doc';
import { useStore } from '../state/store';

function Bound({ value, onCommit, label }: { value: number; onCommit: (v: number) => void; label: string }) {
  const [text, setText] = useState(String(value));
  useEffect(() => setText(String(value)), [value]);
  const commit = () => {
    const v = parseFloat(text);
    if (Number.isFinite(v)) onCommit(v);
    else setText(String(value));
  };
  return (
    <input
      className="bound"
      aria-label={label}
      value={text}
      size={Math.max(2, text.length)}
      onChange={(e) => setText(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => {
        if (e.key === 'Enter') (e.target as HTMLInputElement).blur();
        if (e.key === 'Escape') {
          setText(String(value));
          (e.target as HTMLInputElement).blur();
        }
      }}
    />
  );
}

/** The slider shown under a `name = <number>` cell. Moving it rewrites the number in the code. */
export function NumberSlider({ cell, value }: { cell: Cell; value: number }) {
  const b = cell.meta.slider ?? defaultSlider(value);
  const [playing, setPlaying] = useState(false);
  const setMeta = useStore((s) => s.setMeta);
  const id = cell.id;
  const cur = useRef(value);

  const write = (v: number, step: number) => {
    const s = useStore.getState();
    const c = s.doc.cells.find((x) => x.id === id);
    if (!c) return;
    const snapped = step > 0 ? Math.round(v / step) * step : v;
    const next = setNumber(c.code, snapped, step);
    if (next !== c.code) s.setCode(id, next, 'slider');
  };

  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    let last = performance.now();
    let dir = 1;
    cur.current = value;
    const tick = (now: number) => {
      const dt = Math.min(0.1, (now - last) / 1000);
      last = now;
      const c = useStore.getState().doc.cells.find((x) => x.id === id);
      const nc = c && numberCell(c.code);
      if (!c || !nc) return setPlaying(false);
      const bb = c.meta.slider ?? defaultSlider(nc.value);
      let v = cur.current + (dir * (bb.max - bb.min) * dt) / 4;
      if (v >= bb.max) [v, dir] = [bb.max, -1];
      if (v <= bb.min) [v, dir] = [bb.min, 1];
      cur.current = v;
      write(v, bb.step);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing]); // eslint-disable-line react-hooks/exhaustive-deps

  const setBounds = (min: number, max: number) => {
    if (!(max > min)) return;
    setMeta(id, { slider: { min, max, step: autoStep(min, max) } });
  };

  return (
    <div className="number-slider" data-testid="number-slider">
      <button className="icon-btn round play" title={playing ? 'Pause' : 'Animate'} onClick={() => setPlaying(!playing)}>
        {playing ? <I.Pause /> : <I.Play />}
      </button>
      <Bound label="minimum" value={b.min} onCommit={(v) => setBounds(v, b.max)} />
      <input
        type="range"
        min={b.min}
        max={b.max}
        step={b.step}
        value={Math.min(b.max, Math.max(b.min, value))}
        onChange={(e) => {
          cur.current = parseFloat(e.target.value);
          write(cur.current, b.step);
        }}
        aria-label={`value (${formatNumber(value, b.step)})`}
      />
      <Bound label="maximum" value={b.max} onCommit={(v) => setBounds(b.min, v)} />
    </div>
  );
}

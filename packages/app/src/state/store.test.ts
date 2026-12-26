import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cell, emptyDoc } from './doc';
import { useStore } from './store';

describe('undo', () => {
  let id = '';
  beforeEach(() => {
    vi.useFakeTimers();
    const doc = { ...emptyDoc(), cells: [cell('a = 1')] };
    id = doc.cells[0].id;
    useStore.getState().setDoc(doc);
  });
  afterEach(() => vi.useRealTimers());

  const code = () => useStore.getState().doc.cells[0].code;
  const steps = () => useStore.getState().past.length;

  it('takes back a burst of typing in one step, however long it went on', () => {
    const s = useStore.getState();
    for (const text of ['a = 1', 'a = 10', 'a = 100', 'a = 1000', 'a = 10000', 'a = 100000']) {
      s.setCode(id, text + '0');
      vi.advanceTimersByTime(400);
    }
    expect(steps()).toBe(1);
    vi.advanceTimersByTime(1000); // a pause starts the next step
    s.setCode(id, 'a = 2');
    expect(steps()).toBe(2);
    s.undo();
    expect(code()).toBe('a = 1000000');
    s.undo();
    expect(code()).toBe('a = 1');
    s.redo();
    s.redo();
    expect(code()).toBe('a = 2');
  });

  it('takes back a whole slider drag in one step, and keeps the typing before it', () => {
    const s = useStore.getState();
    s.setCode(id, 'a = 5');
    for (let i = 0; i < 300; i++) {
      s.setCode(id, `a = ${i / 10}`, 'slider');
      vi.advanceTimersByTime(16);
    }
    expect(steps()).toBe(2);
    s.undo();
    expect(code()).toBe('a = 5');
    s.undo();
    expect(code()).toBe('a = 1');
  });

  it('makes one step for each of two sliders animating at once', () => {
    const doc = { ...emptyDoc(), cells: [cell('a = 1'), cell('b = 1')] };
    const [a, b] = doc.cells.map((c) => c.id);
    useStore.getState().setDoc(doc);
    const s = useStore.getState();
    for (let i = 0; i < 300; i++) {
      s.setCode(a, `a = ${i}`, 'slider');
      s.setCode(b, `b = ${i}`, 'slider');
      vi.advanceTimersByTime(16);
    }
    expect(steps()).toBe(2);
    s.undo();
    s.undo();
    expect(useStore.getState().doc.cells.map((c) => c.code)).toEqual(['a = 1', 'b = 1']);
  });

  it('forgets what was undone once something else is changed', () => {
    const s = useStore.getState();
    s.setCode(id, 'a = 5');
    s.undo();
    expect(useStore.getState().future.length).toBe(1);
    s.setCode(id, 'a = 6');
    expect(useStore.getState().future.length).toBe(0);
    s.undo();
    expect(code()).toBe('a = 1');
  });
});

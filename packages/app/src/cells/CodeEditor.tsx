import { EditorState } from '@codemirror/state';
import { EditorView } from '@codemirror/view';
import { useEffect, useRef } from 'react';
import { bridge } from '../state/bridge';
import { useStore } from '../state/store';
import { cellExtensions, setErrorLine, type CellHooks } from './editor';
import { definedNames, focusSibling } from './nav';

interface Props {
  id: string;
  code: string;
  errorLine: number | null;
}

/** One CodeMirror editor, kept in step with the cell's code in the store. */
export function CodeEditor({ id, code, errorLine }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const view = useRef<EditorView | null>(null);
  const focus = useStore((s) => (s.focus?.id === id ? s.focus : null));

  useEffect(() => {
    const hooks: CellHooks = {
      newCell: () => {
        useStore.getState().addCell(id);
      },
      focusPrev: () => focusSibling(id, -1),
      focusNext: () => focusSibling(id, 1),
      deleteIfEmpty: () => {
        const s = useStore.getState();
        if (s.doc.cells.length <= 1) return false;
        s.deleteCell(id);
        return true;
      },
      move: (dir) => {
        useStore.getState().moveCell(id, dir);
        requestAnimationFrame(() => view.current?.focus());
      },
      run: () => bridge.run([id]),
      undo: () => useStore.getState().undo(),
      redo: () => useStore.getState().redo(),
      manifest: () => useStore.getState().manifest,
      openReference: (name) => useStore.getState().openReference(name),
      names: () => definedNames(id),
    };
    const onChange = (text: string) => {
      const cur = useStore.getState().doc.cells.find((c) => c.id === id);
      if (cur && cur.code !== text) useStore.getState().setCode(id, text);
    };
    const onFocus = (focused: boolean) => {
      if (focused) useStore.getState().setActive(id);
    };
    const initial = useStore.getState().doc.cells.find((c) => c.id === id)?.code ?? '';
    const v = new EditorView({
      parent: host.current!,
      state: EditorState.create({ doc: initial, extensions: cellExtensions(hooks, onChange, onFocus) }),
    });
    v.dom.setAttribute('data-cell', id);
    view.current = v;
    return () => {
      v.destroy();
      view.current = null;
    };
  }, [id]);

  // code changed elsewhere (undo, a slider, opening a file)
  useEffect(() => {
    const v = view.current;
    if (!v) return;
    const cur = v.state.doc.toString();
    if (cur === code) return;
    const head = Math.min(v.state.selection.main.head, code.length);
    v.dispatch({ changes: { from: 0, to: cur.length, insert: code }, selection: { anchor: head } });
  }, [code]);

  useEffect(() => {
    view.current?.dispatch({ effects: setErrorLine.of(errorLine) });
  }, [errorLine]);

  useEffect(() => {
    const v = view.current;
    if (!focus || !v) return;
    v.focus();
    const pos = focus.at === 'start' ? 0 : v.state.doc.length;
    v.dispatch({ selection: { anchor: pos }, scrollIntoView: true });
    v.dom.closest('.cell')?.scrollIntoView({ block: 'nearest' });
  }, [focus?.nonce]); // eslint-disable-line react-hooks/exhaustive-deps

  return <div className="cell-editor" ref={host} />;
}

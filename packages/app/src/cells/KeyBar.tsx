import { insertBracket } from '@codemirror/autocomplete';
import { cursorCharLeft, cursorCharRight, indentLess, indentMore } from '@codemirror/commands';
import { EditorView } from '@codemirror/view';
import { useEffect, useState } from 'react';
import * as I from '../icons';

/** The keys a phone keyboard hides behind its symbols page, for writing Python. */
const KEYS: { label: string; text?: string; title?: string; run?: (v: EditorView) => boolean }[] = [
  { label: '⇥', title: 'Indent', run: indentMore },
  { label: '⇤', title: 'Unindent', run: indentLess },
  { label: '(' },
  { label: ')' },
  { label: '[' },
  { label: ']' },
  { label: ':' },
  { label: '=' },
  { label: ',' },
  { label: '.' },
  { label: 'threo.', title: 'threo.' },
  { label: '"' },
  { label: "'" },
  { label: '_' },
  { label: '+' },
  { label: '-' },
  { label: '*' },
  { label: '/' },
  { label: '**' },
  { label: '<' },
  { label: '>' },
  { label: '{' },
  { label: '}' },
  { label: '#' },
  { label: '←', title: 'Left', run: cursorCharLeft },
  { label: '→', title: 'Right', run: cursorCharRight },
];

function focusedEditor(): EditorView | null {
  const dom = document.activeElement?.closest('.cm-editor');
  return dom ? EditorView.findFromDOM(dom as HTMLElement) : null;
}

function press(key: (typeof KEYS)[number]): void {
  const view = focusedEditor();
  if (!view) return;
  if (key.run) {
    key.run(view);
    return;
  }
  const text = key.text ?? key.label;
  // brackets and quotes close themselves, as when typed
  const tr = text.length === 1 ? insertBracket(view.state, text) : null;
  view.dispatch(tr ?? { ...view.state.replaceSelection(text), scrollIntoView: true, userEvent: 'input.type' });
}

/** Whether a code cell is being edited (the on-screen keyboard is up). */
function useEditing(): boolean {
  const [editing, setEditing] = useState(false);
  useEffect(() => {
    let t: ReturnType<typeof setTimeout> | null = null;
    // focus moves out of one cell and into the next: wait a moment before hiding
    const check = () => {
      if (t) clearTimeout(t);
      t = setTimeout(() => setEditing(!!document.activeElement?.closest('.cm-editor')), 60);
    };
    document.addEventListener('focusin', check);
    document.addEventListener('focusout', check);
    return () => {
      if (t) clearTimeout(t);
      document.removeEventListener('focusin', check);
      document.removeEventListener('focusout', check);
    };
  }, []);
  return editing;
}

/** Touch screens: a row of Python symbols above the keyboard while a code cell is edited. */
export function KeyBar() {
  const editing = useEditing();
  if (!editing) return null;
  return (
    <div className="keybar" data-testid="keybar" role="toolbar" aria-label="Python symbols">
      <div className="keybar-keys">
        {KEYS.map((k) => (
          <button
            key={k.label}
            className={'key' + (k.label.length > 2 ? ' wide' : '')}
            title={k.title ?? k.label}
            // keep the editor focused (and the keyboard up)
            onMouseDown={(e) => e.preventDefault()}
            onPointerDown={(e) => e.preventDefault()}
            onClick={() => press(k)}
          >
            {k.label}
          </button>
        ))}
      </div>
      <button
        className="key done"
        title="Hide the keyboard"
        onMouseDown={(e) => e.preventDefault()}
        onClick={() => (document.activeElement as HTMLElement | null)?.blur()}
      >
        <I.ChevronDown />
      </button>
    </div>
  );
}

/** CodeMirror setup for code cells: Python, smart Enter, cell navigation, threo autocomplete. */
import {
  autocompletion,
  closeBrackets,
  closeBracketsKeymap,
  closeCompletion,
  completionKeymap,
  completionStatus,
  type Completion,
  type CompletionContext,
  type CompletionResult,
} from '@codemirror/autocomplete';
import { defaultKeymap, indentLess, indentMore, insertNewlineAndIndent } from '@codemirror/commands';
import { pythonLanguage, python } from '@codemirror/lang-python';
import { bracketMatching, HighlightStyle, indentOnInput, indentUnit, syntaxHighlighting } from '@codemirror/language';
import { EditorState, Prec, RangeSetBuilder, StateEffect, StateField, type Extension } from '@codemirror/state';
import {
  Decoration,
  type DecorationSet,
  EditorView,
  hoverTooltip,
  keymap,
  placeholder,
  ViewPlugin,
  type ViewUpdate,
  WidgetType,
} from '@codemirror/view';
import { tags as t } from '@lezer/highlight';
import type { ApiEntry } from '../kernel/protocol';
import { enterAction } from './pysyntax';

export interface CellHooks {
  /** A complete statement was entered: make a new cell after this one. */
  newCell(): void;
  focusPrev(): boolean;
  focusNext(): boolean;
  deleteIfEmpty(): boolean;
  move(dir: -1 | 1): void;
  run(): void;
  undo(): void;
  redo(): void;
  manifest(): ApiEntry[];
  /** Open the Reference page at this entry. */
  openReference(name: string): void;
  /** Names defined by other cells (for completion). */
  names(): string[];
}

// -- error line marking --------------------------------------------------------------------

export const setErrorLine = StateEffect.define<number | null>();

const errorLineField = StateField.define<DecorationSet>({
  create: () => Decoration.none,
  update(deco, tr) {
    deco = deco.map(tr.changes);
    for (const e of tr.effects) {
      if (e.is(setErrorLine)) {
        const n = e.value;
        if (n == null || n < 1 || n > tr.state.doc.lines) deco = Decoration.none;
        else deco = Decoration.set([Decoration.line({ class: 'cm-errorLine' }).range(tr.state.doc.line(n).from)]);
      }
    }
    return deco;
  },
  provide: (f) => EditorView.decorations.from(f),
});

// -- soft wrapping ---------------------------------------------------------------------------
// The panel is narrow, so long lines wrap. Two things keep wrapped Python readable:
// continuation rows hang under the line's own indentation (plus one level), and lines may
// break after a comma, after ( or [ when what they hold is long, and before a chained `.method`
// (`...).reshape(...)`). Short calls like `unirandom(5)` and dotted names like `threo.unirandom`
// never split, and neither do words like `normrandom`.

class BreakOpportunity extends WidgetType {
  toDOM(): HTMLElement {
    return document.createElement('wbr');
  }
  eq(): boolean {
    return true;
  }
  ignoreEvent(): boolean {
    return false;
  }
}
const wbr = Decoration.widget({ widget: new BreakOpportunity(), side: -1 });

/** Characters from the bracket at `i` to its partner on the same line (Infinity if none). */
function bracketSpan(text: string, i: number): number {
  let depth = 0;
  let quote = '';
  for (let j = i; j < text.length; j++) {
    const ch = text[j];
    if (quote) {
      if (ch === '\\') j++;
      else if (ch === quote) quote = '';
    } else if (ch === '"' || ch === "'") quote = ch;
    else if (ch === '(' || ch === '[' || ch === '{') depth++;
    else if ((ch === ')' || ch === ']' || ch === '}') && --depth === 0) return j - i;
  }
  return Infinity;
}

/** Inside brackets shorter than this, a line never breaks just after the opening bracket. */
const SHORT_BRACKETS = 16;

function wrapDecorations(view: EditorView): DecorationSet {
  const b = new RangeSetBuilder<Decoration>();
  for (const { from, to } of view.visibleRanges) {
    for (let pos = from; pos <= to; ) {
      const line = view.state.doc.lineAt(pos);
      const indent = /^[ \t]*/.exec(line.text)![0].replace(/\t/g, '    ').length;
      const hang = indent + 4;
      b.add(line.from, line.from, Decoration.line({ attributes: { style: `padding-left:${hang}ch;text-indent:-${hang}ch` } }));
      const re = /[([,](?=\S)|(?<=[)\]])\.(?=[A-Za-z_])/g; // after ( [ , and before `).method`
      for (let m = re.exec(line.text); m; m = re.exec(line.text)) {
        if (m.index < indent) continue;
        if ((m[0] === '(' || m[0] === '[') && bracketSpan(line.text, m.index) < SHORT_BRACKETS) continue;
        const at = line.from + m.index + (m[0] === '.' ? 0 : 1);
        b.add(at, at, wbr);
      }
      pos = line.to + 1;
    }
  }
  return b.finish();
}

// Completions open a moment after a keystroke. If Enter has already moved the cursor to a new
// cell by then, the list would open in the cell just left and stay there: close it.
const completionFollowsFocus = ViewPlugin.fromClass(
  class {
    update(u: ViewUpdate) {
      if (completionStatus(u.state) !== null && !u.view.hasFocus) {
        queueMicrotask(() => {
          if (!u.view.hasFocus) closeCompletion(u.view);
        });
      }
    }
  },
);

const softWrap = ViewPlugin.fromClass(
  class {
    decorations: DecorationSet;
    constructor(view: EditorView) {
      this.decorations = wrapDecorations(view);
    }
    update(u: ViewUpdate) {
      if (u.docChanged || u.viewportChanged) this.decorations = wrapDecorations(u.view);
    }
  },
  { decorations: (v) => v.decorations },
);

// -- completion & hover ------------------------------------------------------------------------

function apiCompletion(e: ApiEntry, prefix = ''): Completion {
  return {
    label: e.name.slice(prefix.length),
    type: e.kind === 'module' ? 'namespace' : e.kind === 'value' ? 'constant' : e.kind,
    detail: e.signature.length > 48 ? e.signature.slice(0, 47) + '…)' : e.signature,
    info: e.summary ? e.summary.replace(/`/g, '') : undefined,
  };
}

function threoSource(hooks: CellHooks) {
  return (ctx: CompletionContext): CompletionResult | null => {
    const m = ctx.matchBefore(/\bthreo\.(?:nn\.)?\w*/);
    if (!m) return null;
    // `threo.` lists the package; `threo.nn.` lists the neural-network module
    const prefix = m.text.startsWith('threo.nn.') ? 'nn.' : '';
    const entries = hooks
      .manifest()
      .filter((e) => (prefix ? e.name.startsWith(prefix) : !e.name.includes('.')));
    return {
      from: m.from + 'threo.'.length + prefix.length,
      options: entries.map((e) => apiCompletion(e, prefix)),
      validFor: /^\w*$/,
    };
  };
}

function namesSource(hooks: CellHooks) {
  return (ctx: CompletionContext): CompletionResult | null => {
    const m = ctx.matchBefore(/\w+/);
    if (!m || (m.from === m.to && !ctx.explicit)) return null;
    if (m.from > 0 && ctx.state.sliceDoc(m.from - 1, m.from) === '.') return null;
    const names = ['threo', 'np', 'math', ...hooks.names()];
    return {
      from: m.from,
      options: [...new Set(names)].map((label) => ({ label, type: 'variable', boost: 1 })),
      validFor: /^\w*$/,
    };
  };
}

function threoHover(hooks: CellHooks) {
  return hoverTooltip((view, pos) => {
    const line = view.state.doc.lineAt(pos);
    const text = line.text;
    let a = pos - line.from;
    let b = a;
    while (a > 0 && /\w/.test(text[a - 1])) a--;
    while (b < text.length && /\w/.test(text[b])) b++;
    const before = text.slice(0, a);
    if (a === b || !/\bthreo\.(nn\.)?$/.test(before)) return null;
    const name = (before.endsWith('threo.nn.') ? 'nn.' : '') + text.slice(a, b);
    const entry = hooks.manifest().find((e) => e.name === name);
    if (!entry) return null;
    return {
      pos: line.from + a,
      end: line.from + b,
      above: true,
      create() {
        const dom = document.createElement('div');
        dom.className = 'cm-threoDoc';
        const sig = document.createElement('div');
        sig.className = 'cm-threoDoc-sig';
        sig.textContent = `threo.${entry.name}${entry.signature}`;
        dom.appendChild(sig);
        if (entry.summary) {
          const doc = document.createElement('div');
          doc.className = 'cm-threoDoc-text';
          doc.textContent = entry.summary.replace(/`/g, '');
          dom.appendChild(doc);
        }
        const more = document.createElement('button');
        more.className = 'cm-threoDoc-more';
        more.textContent = 'Example and details in the reference →';
        more.addEventListener('mousedown', (ev) => ev.preventDefault());
        more.addEventListener('click', () => hooks.openReference(entry.name));
        dom.appendChild(more);
        return { dom };
      },
    };
  });
}

// -- keys --------------------------------------------------------------------------------------

function cellKeymap(hooks: CellHooks): Extension {
  return Prec.highest(
    keymap.of([
      {
        key: 'Enter',
        run(view) {
          if (completionStatus(view.state) === 'active') return false;
          const sel = view.state.selection.main;
          if (!sel.empty) return insertNewlineAndIndent(view);
          const action = enterAction(view.state.doc.toString(), sel.head);
          if (action.kind === 'newline') return insertNewlineAndIndent(view);
          if (action.kind === 'endblock') {
            view.dispatch({ changes: { from: action.from, to: view.state.doc.length } });
          }
          hooks.newCell();
          return true;
        },
      },
      { key: 'Shift-Enter', run: insertNewlineAndIndent },
      {
        key: 'Mod-Enter',
        run() {
          hooks.run();
          return true;
        },
      },
      {
        key: 'ArrowUp',
        run(view) {
          if (completionStatus(view.state) === 'active') return false;
          const sel = view.state.selection.main;
          if (!sel.empty || view.state.doc.lineAt(sel.head).number !== 1) return false;
          return hooks.focusPrev();
        },
      },
      {
        key: 'ArrowDown',
        run(view) {
          if (completionStatus(view.state) === 'active') return false;
          const sel = view.state.selection.main;
          if (!sel.empty || view.state.doc.lineAt(sel.head).number !== view.state.doc.lines) return false;
          return hooks.focusNext();
        },
      },
      {
        key: 'Backspace',
        run(view) {
          return view.state.doc.length === 0 && hooks.deleteIfEmpty();
        },
      },
      {
        key: 'Mod-z',
        run() {
          hooks.undo();
          return true;
        },
      },
      {
        key: 'Mod-Shift-z',
        run() {
          hooks.redo();
          return true;
        },
      },
      {
        key: 'Mod-y',
        run() {
          hooks.redo();
          return true;
        },
      },
      {
        key: 'Alt-ArrowUp',
        run() {
          hooks.move(-1);
          return true;
        },
      },
      {
        key: 'Alt-ArrowDown',
        run() {
          hooks.move(1);
          return true;
        },
      },
      { key: 'Tab', run: (v) => (completionStatus(v.state) === 'active' ? false : indentMore(v)) },
      { key: 'Shift-Tab', run: indentLess },
    ]),
  );
}

// -- look --------------------------------------------------------------------------------------

const highlight = HighlightStyle.define([
  { tag: t.keyword, color: '#8a3ab9' },
  { tag: [t.controlKeyword, t.definitionKeyword, t.moduleKeyword], color: '#8a3ab9' },
  { tag: [t.string, t.special(t.string)], color: '#2e7d32' },
  { tag: [t.number, t.bool, t.null], color: '#1c63b7' },
  { tag: t.comment, color: '#8b8b8b', fontStyle: 'italic' },
  { tag: [t.function(t.variableName), t.function(t.propertyName)], color: '#1f4e8c' },
  { tag: t.definition(t.variableName), color: '#1a1a1a', fontWeight: '600' },
  { tag: [t.definition(t.function(t.variableName)), t.className], color: '#b3541e', fontWeight: '600' },
  { tag: t.operator, color: '#555' },
  { tag: t.self, color: '#8a3ab9' },
]);

const theme = EditorView.theme({
  '&': { fontSize: '15px', backgroundColor: 'transparent' },
  '&.cm-focused': { outline: 'none' },
  '.cm-content': {
    fontFamily: 'var(--mono)',
    padding: '0',
    caretColor: '#1f1f1f',
  },
  '.cm-line': { padding: '0', lineHeight: '1.55' },
  '.cm-scroller': { fontFamily: 'var(--mono)', overflowX: 'auto' },
  '.cm-placeholder': { color: '#a6a6a6' },
  '.cm-errorLine': { backgroundColor: 'rgba(209, 71, 63, 0.08)', textDecoration: 'underline wavy rgba(209,71,63,.55)', textUnderlineOffset: '4px' },
  '.cm-matchingBracket': { backgroundColor: 'rgba(47, 111, 191, 0.14)', outline: 'none' },
  '.cm-tooltip': { border: '1px solid #d6d6d6', borderRadius: '6px', boxShadow: '0 4px 16px rgba(0,0,0,.12)', overflow: 'hidden' },
  '.cm-tooltip-autocomplete > ul': { fontFamily: 'var(--mono)', fontSize: '13px', maxHeight: '15em' },
  '.cm-tooltip-autocomplete > ul > li': { padding: '2px 8px' },
  '.cm-tooltip-autocomplete > ul > li[aria-selected]': { background: '#2f6fbf', color: 'white' },
  '.cm-completionDetail': { color: '#888', fontStyle: 'normal', marginLeft: '8px' },
  '.cm-completionInfo': { maxWidth: '360px', padding: '6px 10px', fontSize: '13px', lineHeight: '1.4', whiteSpace: 'pre-wrap' },
});

export function cellExtensions(hooks: CellHooks, onChange: (code: string) => void, onFocus: (focused: boolean) => void): Extension[] {
  return [
    cellKeymap(hooks),
    python(),
    pythonLanguage.data.of({ autocomplete: threoSource(hooks) }),
    pythonLanguage.data.of({ autocomplete: namesSource(hooks) }),
    autocompletion({ icons: false, activateOnTypingDelay: 60 }),
    completionFollowsFocus,
    threoHover(hooks),
    closeBrackets(),
    bracketMatching(),
    indentOnInput(),
    indentUnit.of('    '),
    EditorState.tabSize.of(4),
    syntaxHighlighting(highlight),
    errorLineField,
    keymap.of([...closeBracketsKeymap, ...completionKeymap, ...defaultKeymap]),
    EditorView.lineWrapping,
    softWrap,
    placeholder(''),
    theme,
    EditorView.updateListener.of((u) => {
      if (u.docChanged) onChange(u.state.doc.toString());
      if (u.focusChanged) onFocus(u.view.hasFocus);
    }),
  ];
}

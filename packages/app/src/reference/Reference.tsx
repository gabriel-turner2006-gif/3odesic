/** The Reference page: every threo function, by category, with a search box and examples you
 * can add to the graph. Its contents come from the kernel (threo/_reference.py). */
import { pythonLanguage } from '@codemirror/lang-python';
import { highlightCode, tagHighlighter, tags as t } from '@lezer/highlight';
import { Fragment, memo, useDeferredValue, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import * as I from '../icons';
import type { ApiEntry } from '../kernel/protocol';
import { useStore } from '../state/store';
import { adaptExample, parseDoc, search } from './search';

export function Reference() {
  const entries = useStore((s) => s.manifest);
  const categories = useStore((s) => s.categories);
  const ref = useStore((s) => s.reference);
  const [query, setQuery] = useState('');
  const q = useDeferredValue(query.trim());
  const input = useRef<HTMLInputElement>(null);
  const main = useRef<HTMLDivElement>(null);
  const [current, setCurrent] = useState<string | null>(null);
  const [flash, setFlash] = useState<string | null>(null);

  const results = useMemo(() => (q ? search(entries, q) : entries), [entries, q]);
  const counts = useMemo(() => {
    const m = new Map<string, number>();
    for (const e of results) m.set(e.category, (m.get(e.category) ?? 0) + 1);
    return m;
  }, [results]);

  // open at an entry (from a tooltip), otherwise at the search box
  useEffect(() => {
    if (!ref.focus) {
      input.current?.focus();
      return;
    }
    setQuery('');
    const name = ref.focus;
    requestAnimationFrame(() => {
      document.getElementById(`ref-${name}`)?.scrollIntoView({ block: 'start' });
      setFlash(name);
    });
    const timer = setTimeout(() => setFlash(null), 1600);
    return () => clearTimeout(timer);
  }, [ref.nonce, ref.focus, entries.length]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.preventDefault();
        if (query) setQuery('');
        else useStore.getState().closeReference();
      } else if (e.key === '/' && document.activeElement !== input.current) {
        e.preventDefault();
        input.current?.focus();
        input.current?.select();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [query]);

  // the sidebar follows the category being read
  const onScroll = () => {
    const box = main.current;
    if (!box || q) return;
    let name: string | null = null;
    for (const el of box.querySelectorAll<HTMLElement>('[data-category]')) {
      if (el.offsetTop - box.offsetTop <= box.scrollTop + 60) name = el.dataset.category!;
    }
    setCurrent(name);
  };

  const jump = (category: string) => {
    setQuery('');
    requestAnimationFrame(() => {
      const el = main.current?.querySelector<HTMLElement>(`[data-category="${CSS.escape(category)}"]`);
      if (el && main.current) main.current.scrollTop = el.offsetTop - main.current.offsetTop - 8;
    });
  };

  return (
    <div className="ref" role="dialog" aria-label="threo reference" data-testid="reference">
      <header className="ref-head">
        <h1>
          <I.Book /> <span>threo reference</span>
        </h1>
        <label className="ref-search">
          <I.Search />
          <input
            ref={input}
            value={query}
            placeholder="Search: mean, circle, slider, distance between points…"
            aria-label="Search threo"
            spellCheck={false}
            onChange={(e) => {
              setQuery(e.target.value);
              main.current?.scrollTo({ top: 0 });
            }}
          />
          {query ? (
            <button className="ref-clear" title="Clear (Esc)" onClick={() => setQuery('')}>
              <I.Close />
            </button>
          ) : null}
        </label>
        <div className="ref-tools">
          <span className="ref-count">{q ? `${results.length} ${results.length === 1 ? 'match' : 'matches'}` : `${entries.length} names`}</span>
          <button className="icon-btn ref-close" title="Close (Esc)" onClick={() => useStore.getState().closeReference()}>
            <I.Close />
          </button>
        </div>
      </header>
      <div className="ref-body">
        <nav className="ref-nav" aria-label="Categories">
          {categories.map((c) => (
            <button
              key={c.name}
              className={(!q && (current ?? categories[0]?.name) === c.name ? 'on' : '') + (q && !counts.get(c.name) ? ' empty' : '')}
              onClick={() => jump(c.name)}
            >
              <span>{c.name}</span>
              <span className="n">{q ? counts.get(c.name) ?? 0 : counts.get(c.name)}</span>
            </button>
          ))}
        </nav>
        <div className="ref-main" ref={main} onScroll={onScroll}>
          {!entries.length ? (
            <p className="ref-empty">
              <span className="spinner" /> Loading the reference (Python is starting)…
            </p>
          ) : q ? (
            <section className="ref-section">
              {results.length ? (
                results.map((e) => <Entry key={e.name} entry={e} query={q} showCategory flash={false} />)
              ) : (
                <p className="ref-empty">
                  Nothing matches “{q}”. Try a shorter word, or describe what you want to do (“random”, “area”,
                  “regression”).
                </p>
              )}
            </section>
          ) : (
            categories.map((c) => (
              <section className="ref-section" key={c.name} data-category={c.name}>
                <h2>{c.name}</h2>
                <p className="ref-blurb">{inline(c.blurb)}</p>
                {entries
                  .filter((e) => e.category === c.name)
                  .map((e) => (
                    <Entry key={e.name} entry={e} query="" showCategory={false} flash={flash === e.name} />
                  ))}
              </section>
            ))
          )}
        </div>
      </div>
    </div>
  );
}

const KIND_LABEL: Record<ApiEntry['kind'], string | null> = { function: null, class: 'type', value: 'value', module: 'module' };

const Entry = memo(function Entry({ entry: e, query, showCategory, flash }: { entry: ApiEntry; query: string; showCategory: boolean; flash: boolean }) {
  const blocks = useMemo(() => parseDoc(e.doc), [e.doc]);
  const label = KIND_LABEL[e.kind];
  return (
    <article className={'ref-entry' + (flash ? ' flash' : '')} id={`ref-${e.name}`} data-testid="ref-entry" data-name={e.name}>
      <header className="ref-title">
        <code>
          <span className="ref-prefix">threo.</span>
          <span className="ref-fname">{mark(e.name, query)}</span>
          <span className="ref-sig">{e.signature}</span>
        </code>
        {label ? <span className="ref-badge">{label}</span> : null}
        {showCategory ? <span className="ref-cat">{e.category}</span> : null}
      </header>
      <p className="ref-summary">{inline(e.summary)}</p>
      {e.value !== undefined ? <p className="ref-value">= {e.value}</p> : null}
      {blocks.length ? (
        <div className="ref-doc">
          {blocks.map((b, i) =>
            b.kind === 'p' ? (
              <p key={i}>{inline(b.text)}</p>
            ) : b.kind === 'list' ? (
              <ul key={i}>
                {b.items.map((it, j) => (
                  <li key={j}>{inline(it)}</li>
                ))}
              </ul>
            ) : (
              <Code key={i} code={b.text} />
            ),
          )}
        </div>
      ) : null}
      {e.members.length ? (
        <dl className="ref-members">
          {e.members.map((m) => (
            <Fragment key={m.name}>
              <dt>
                <code>{m.name}</code>
              </dt>
              <dd>{inline(m.doc)}</dd>
            </Fragment>
          ))}
        </dl>
      ) : null}
      {e.example.length ? <Example entry={e} /> : null}
    </article>
  );
});

function Example({ entry }: { entry: ApiEntry }) {
  const [copied, setCopied] = useState(false);
  const cells = entry.example;
  const add = () => {
    const s = useStore.getState();
    const taken = new Set(Object.values(s.results).flatMap((r) => r?.defs ?? []));
    s.addCells(adaptExample(cells, entry.defs, taken));
    s.closeReference();
  };
  const copy = () => {
    void navigator.clipboard?.writeText(cells.join('\n\n')).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1200);
    });
  };
  return (
    <div className="ref-example">
      <div className="ref-example-label">{cells.length > 1 ? `Example · ${cells.length} cells` : 'Example'}</div>
      {cells.map((c, i) => (
        <Code key={i} code={c} cell />
      ))}
      <div className="ref-actions">
        <button className="ref-add" onClick={add} data-testid="ref-add">
          <I.Plus /> Add to graph
        </button>
        <button className="ref-copy" onClick={copy}>
          {copied ? <I.Check /> : <I.Copy />} {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
    </div>
  );
}

// -- text ----------------------------------------------------------------------------------------

/** `code` and **bold** spans in plain text. */
function inline(text: string): ReactNode {
  return text.split(/(`[^`]+`|\*\*[^*]+\*\*)/).map((p, i) =>
    i % 2 === 0 ? p : p.startsWith('`') ? <code key={i}>{p.slice(1, -1)}</code> : <strong key={i}>{p.slice(2, -2)}</strong>,
  );
}

/** The query's words highlighted in a name. */
function mark(name: string, query: string): ReactNode {
  const terms = query.toLowerCase().replace(/\bthreo\./g, '').split(/\s+/).filter(Boolean);
  const lower = name.toLowerCase();
  for (const t of terms) {
    const at = lower.indexOf(t);
    if (at >= 0)
      return (
        <>
          {name.slice(0, at)}
          <mark>{name.slice(at, at + t.length)}</mark>
          {name.slice(at + t.length)}
        </>
      );
  }
  return name;
}

// the editor's colours (see cells/editor.ts)
const highlighter = tagHighlighter([
  { tag: [t.keyword, t.controlKeyword, t.definitionKeyword, t.moduleKeyword, t.self], class: 'tk-kw' },
  { tag: [t.string, t.special(t.string)], class: 'tk-str' },
  { tag: [t.number, t.bool, t.null], class: 'tk-num' },
  { tag: t.comment, class: 'tk-com' },
  { tag: [t.function(t.variableName), t.function(t.propertyName)], class: 'tk-fn' },
  { tag: [t.definition(t.function(t.variableName)), t.className], class: 'tk-def' },
  { tag: t.definition(t.variableName), class: 'tk-var' },
  { tag: t.operator, class: 'tk-op' },
]);

const Code = memo(function Code({ code, cell = false }: { code: string; cell?: boolean }) {
  const spans = useMemo(() => {
    const out: ReactNode[] = [];
    highlightCode(
      code,
      pythonLanguage.parser.parse(code),
      highlighter,
      (text, cls) => out.push(cls ? <span key={out.length} className={cls}>{text}</span> : text),
      () => out.push('\n'),
    );
    return out;
  }, [code]);
  return <pre className={'ref-code' + (cell ? ' ref-cell' : '')}>{spans}</pre>;
});

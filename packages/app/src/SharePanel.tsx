import { useEffect, useRef, useState } from 'react';
import * as I from './icons';
import { ago } from './state/ago';
import { useGraphs } from './state/graphs';
import { picture, share, signature, unshare, useShares, type SharedLink } from './state/share';
import { useStore } from './state/store';

function useCopied(): [boolean, (text: string, field?: HTMLInputElement | null) => void] {
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return;
    const t = setTimeout(() => setCopied(false), 1800);
    return () => clearTimeout(t);
  }, [copied]);
  const copy = (text: string, field?: HTMLInputElement | null) => {
    navigator.clipboard?.writeText(text).then(
      () => setCopied(true),
      // no clipboard (an older browser, or not allowed): the link is selected, to copy by hand
      () => field?.select(),
    );
  };
  return [copied, copy];
}

/** Every link this browser has shared, newest first, to copy or take down. */
function AllLinks({ back }: { back: () => void }) {
  const links = useShares((s) => s.links);
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="share-panel">
      <button className="share-back" onClick={back}>
        <I.ChevronLeft /> Links you've shared
      </button>
      <div className="share-list">
        {[...links].reverse().map((l) => (
          <div className="share-row" key={l.id} data-testid="shared-link">
            <a href={l.url} target="_blank" rel="noopener" title={l.url}>
              <span>{l.title || 'Untitled graph'}</span>
              <span className="share-when">{ago(l.at)}</span>
            </a>
            <button
              className="icon-btn"
              title="Take this link down"
              onClick={() => {
                if (confirm(`Take down the link to "${l.title || 'Untitled graph'}"? It stops working for everyone who has it.`)) {
                  setError(null);
                  unshare(l.id).catch((e: Error) => setError(e.message));
                }
              }}
            >
              <I.Close />
            </button>
          </div>
        ))}
        {links.length ? null : <p className="share-note">None at the moment.</p>}
      </div>
      {error ? (
        <p className="share-error" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  );
}

/** Share: publish the graph at a link anyone can open, copy it, or take it down. */
export function SharePanel() {
  const doc = useStore((s) => s.doc);
  const current = useGraphs((s) => s.current);
  const links = useShares((s) => s.links);
  const [sig, setSig] = useState<string | null>(null);
  const [preview, setPreview] = useState<{ blob: Blob | null; url: string | null } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const [copied, copy] = useCopied();
  const [field, setField] = useState<HTMLInputElement | null>(null);

  useEffect(() => {
    let live = true;
    void signature(doc).then((s) => live && setSig(s));
    return () => {
      live = false;
    };
  }, [doc]);

  /** The picture on show (an object URL, let go when it is replaced or the panel closes). */
  const shownUrl = useRef<string | null>(null);
  const showPicture = (b: Blob | null) => {
    if (shownUrl.current) URL.revokeObjectURL(shownUrl.current);
    shownUrl.current = b ? URL.createObjectURL(b) : null;
    setPreview({ blob: b, url: shownUrl.current });
  };

  // the link's picture: the graph as it is when the panel opens
  useEffect(() => {
    let live = true;
    void picture()
      .catch(() => null)
      .then((b) => live && showPicture(b));
    return () => {
      live = false;
      if (shownUrl.current) URL.revokeObjectURL(shownUrl.current);
      shownUrl.current = null;
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  if (all) return <AllLinks back={() => setAll(false)} />;

  const newest = [...links].reverse();
  const link: SharedLink | undefined = sig ? newest.find((l) => l.sig === sig) : undefined;
  const earlier = link ? undefined : newest.find((l) => current !== null && l.graph === current);

  const create = async () => {
    setError(null);
    setBusy('Making the link…');
    try {
      // the graph and its picture as they are now, together
      const doc = useStore.getState().doc;
      const shot = await picture().catch(() => null);
      showPicture(shot);
      const made = await share(doc, shot);
      copy(made.url);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="share-panel" data-testid="share-panel">
      <div className="share-preview">{preview?.url ? <img src={preview.url} alt="The link's preview picture" data-testid="share-preview" /> : null}</div>
      {link ? (
        <>
          <div className="share-link">
            <I.Link />
            <input ref={setField} readOnly value={link.url} onFocus={(e) => e.target.select()} aria-label="Link to this graph" data-testid="share-url" />
            <button className="btn primary" onClick={() => copy(link.url, field)} data-testid="copy-link">
              {copied ? <I.Check /> : <I.Copy />} {copied ? 'Copied' : 'Copy'}
            </button>
          </div>
          <p className="share-note">Anyone with the link can open a copy of this graph. What they change stays with them.</p>
          <div className="share-actions">
            {typeof navigator.share === 'function' ? (
              <button className="link-btn" onClick={() => void navigator.share({ title: link.title, url: link.url }).catch(() => {})}>
                Send…
              </button>
            ) : null}
            <button
              className="link-btn danger"
              data-testid="take-down"
              onClick={() => {
                if (!confirm('Take this link down? It stops working for everyone who has it.')) return;
                setError(null);
                unshare(link.id).catch((e: Error) => setError(e.message));
              }}
            >
              Take the link down
            </button>
          </div>
        </>
      ) : (
        <>
          <p className="share-note">
            {earlier
              ? 'The graph has changed since you shared it. A new link shares it as it is now; the old link still opens the old version.'
              : 'Make a link anyone can open. They get a copy of the graph as it is now, and what they change stays with them.'}
          </p>
          <button className="btn primary wide" disabled={busy !== null || sig === null || preview === null} onClick={() => void create()} data-testid="create-link">
            {busy ?? (earlier ? 'Make a new link' : 'Make a link')}
          </button>
        </>
      )}
      {error ? (
        <p className="share-error" role="alert" data-testid="share-error">
          {error}
        </p>
      ) : null}
      {links.length ? (
        <button className="link-btn share-all" onClick={() => setAll(true)}>
          Links you've shared ({links.length})
        </button>
      ) : null}
    </div>
  );
}

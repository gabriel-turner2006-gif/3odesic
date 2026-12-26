import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './App';
import { watchViewport } from './layout';
import { bridge } from './state/bridge';
import { emptyDoc } from './state/doc';
import { starterDoc } from './state/examples';
import { adopt, openLast, startGraph, startGraphs, useGraphs } from './state/graphs';
import { LOCAL, useLocalFile } from './local';
import { notify } from './state/notice';
import { startLocal } from './state/persistence';
import { LINK, loadShares, openShared } from './state/share';
import { useStore } from './state/store';
import './styles.css';

declare global {
  interface Window {
    /** Debug hook (used by the end-to-end tests). */
    __3o: unknown;
  }
}

/**
 * The service worker caches the app (and Python) for offline use, and adds the
 * cross-origin isolation headers that let runaway code be interrupted on hosts that
 * can't set them. The first visit reloads once so those headers take effect.
 */
function registerServiceWorker(): void {
  if (!('serviceWorker' in navigator) || !import.meta.env.PROD || LOCAL) return;
  void navigator.serviceWorker.register('./sw.js').then(() => {
    if (globalThis.crossOriginIsolated || sessionStorage.getItem('3o:coi-reload')) return;
    const reload = () => {
      sessionStorage.setItem('3o:coi-reload', '1');
      location.reload();
    };
    if (navigator.serviceWorker.controller) reload();
    else navigator.serviceWorker.addEventListener('controllerchange', reload, { once: true });
  });
}

/** A link's graph that couldn't be opened: say why, and open the visitor's own graph instead. */
async function linkFailed(e: Error): Promise<void> {
  notify(e.message);
  history.replaceState(null, '', '/');
  if (!(await openLast().catch(() => false))) await startGraph(starterDoc());
}

async function main() {
  let start = true;
  let link: string | null = null;
  if (LOCAL) {
    // the `threo` command: the graph is a file on this computer
    try {
      await startLocal();
    } catch (e) {
      start = false;
      useStore.getState().setKernel({ status: 'error', error: `Couldn't open the graph: ${(e as Error).message}` });
    }
  } else {
    // a link (/g/<id>) opens its graph; ?new starts an empty graph, ?fresh the opening example;
    // otherwise the graph open last
    await startGraphs();
    void loadShares();
    const params = new URLSearchParams(location.search);
    link = LINK.exec(location.pathname)?.[1] ?? null;
    if (link) await startGraph({ ...emptyDoc(), title: 'Opening the graph…' });
    else if (params.has('new')) await startGraph(emptyDoc());
    else if (params.has('fresh')) await startGraph(starterDoc());
    else if (!(await openLast().catch(() => false))) adopt();
  }
  watchViewport();
  window.__3o = {
    store: useStore,
    bridge,
    scene: () => bridge.graph?.debug(),
    results: () => useStore.getState().results,
    graph: () => bridge.graph,
    file: () => useLocalFile.getState().file,
    graphs: useGraphs,
  };
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
  if (start) bridge.start();
  // Python starts while the link's graph downloads
  if (link) void openShared(link).catch(linkFailed);
  registerServiceWorker();
}

void main();

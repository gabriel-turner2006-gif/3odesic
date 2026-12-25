import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './App';
import { watchViewport } from './layout';
import { bridge } from './state/bridge';
import { emptyDoc } from './state/doc';
import { LOCAL, useLocalFile } from './local';
import { loadSaved, startAutosave, startLocal } from './state/persistence';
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

async function main() {
  let start = true;
  if (LOCAL) {
    // the `threo` command: the graph is a file on this computer
    try {
      await startLocal();
    } catch (e) {
      start = false;
      useStore.getState().setKernel({ status: 'error', error: `Couldn't open the graph: ${(e as Error).message}` });
    }
  } else {
    // ?new starts an empty graph, ?fresh the welcome example; otherwise reopen the last graph
    const params = new URLSearchParams(location.search);
    if (params.has('new')) useStore.getState().setDoc(emptyDoc());
    else if (!params.has('fresh')) {
      const saved = await loadSaved();
      if (saved) useStore.getState().setDoc(saved);
    }
    startAutosave();
  }
  watchViewport();
  window.__3o = {
    store: useStore,
    bridge,
    scene: () => bridge.graph?.debug(),
    results: () => useStore.getState().results,
    graph: () => bridge.graph,
    file: () => useLocalFile.getState().file,
  };
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App />
    </StrictMode>,
  );
  if (start) bridge.start();
  registerServiceWorker();
}

void main();

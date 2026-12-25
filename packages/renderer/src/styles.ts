const CSS = `
.threo-graph{position:relative;overflow:hidden;touch-action:none;user-select:none;-webkit-user-select:none;background:#fff;width:100%;height:100%}
.threo-graph:focus{outline:none}
.threo-graph:focus-visible{outline:2px solid #2f6fbf55;outline-offset:-2px}
.threo-graph canvas{position:absolute;inset:0;width:100%;height:100%;display:block}
.threo-controls{position:absolute;top:12px;right:12px;display:flex;flex-direction:column;gap:6px;z-index:2}
.threo-controls button{width:34px;height:34px;border:1px solid #d9d9d9;border-radius:7px;background:#fff;color:#444;font:600 18px/1 system-ui,sans-serif;cursor:pointer;box-shadow:0 1px 3px rgba(0,0,0,.08);display:flex;align-items:center;justify-content:center;padding:0}
.threo-controls button:hover{background:#f5f5f5}
.threo-controls button svg{width:17px;height:17px}
.threo-controls button[hidden]{display:none}
.threo-controls button.threo-pen.active{background:#2f6fbf;border-color:#2f6fbf;color:#fff}
.threo-controls button.threo-pen.active:hover{background:#285fa5}
.threo-editor{position:absolute;z-index:3;display:flex;align-items:center;gap:2px;background:#fff;border:1px solid #c9c9c9;border-radius:6px;padding:3px 6px;box-shadow:0 2px 10px rgba(0,0,0,.15);font:14px system-ui,sans-serif;color:#333}
.threo-editor input{width:72px;border:1px solid #ddd;border-radius:4px;padding:2px 4px;font:14px ui-monospace,Menlo,monospace}
.threo-editor input:focus{outline:2px solid #2f6fbf55;border-color:#2f6fbf}
`;

let injected = false;

export function injectStyles(): void {
  if (injected || typeof document === 'undefined') return;
  injected = true;
  const el = document.createElement('style');
  el.setAttribute('data-threo-renderer', '');
  el.textContent = CSS;
  document.head.appendChild(el);
}

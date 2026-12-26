/** Files a graph keeps: adding them (dropped or chosen), downloading and removing them. */
import { LOCAL } from '../local';
import { bridge, PIECE_CHARS } from './bridge';
import { FILE_NAME } from './doc';
import { useStore } from './store';

/** On the website a graph keeps its files in the browser (and in its .3o.json): at most this
 * much each, as in threo.kernel. */
export const MAX_FILE = 25 * 1024 * 1024;

/** A name a graph's file can have, made from any file name. */
export function safeName(name: string): string {
  const clean = name.replace(/[^A-Za-z0-9_ .()+-]/g, '_').replace(/^[ ._]+/, '').slice(0, 120);
  return FILE_NAME.test(clean) ? clean : 'file';
}

function toBase64(buf: ArrayBuffer): string {
  const bytes = new Uint8Array(buf);
  let s = '';
  for (let i = 0; i < bytes.length; i += 0x8000) s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(s);
}

/** How a cell opens a file of this kind, as `name = …` code, or null if there is no usual way. */
export function starterCode(file: string, taken: Set<string>): string | null {
  const dot = file.lastIndexOf('.');
  const ext = dot > 0 ? file.slice(dot + 1).toLowerCase() : '';
  let v = (dot > 0 ? file.slice(0, dot) : file).toLowerCase().replace(/[^a-z0-9_]+/g, '_').replace(/^_+|_+$/g, '') || 'data';
  if (/^\d/.test(v)) v = 'data_' + v;
  if (PY_WORDS.has(v)) v += '_';
  let name = v;
  for (let i = 2; taken.has(name); i++) name = `${v}${i}`;
  const f = JSON.stringify(file);
  switch (ext) {
    case 'csv':
      return `import pandas as pd\n${name} = pd.read_csv(${f})`;
    case 'tsv':
      return `import pandas as pd\n${name} = pd.read_csv(${f}, sep="\\t")`;
    case 'xlsx':
      return `import pandas as pd\nimport openpyxl  # pandas reads .xlsx files with it\n${name} = pd.read_excel(${f})`;
    case 'json':
      return `import json\n${name} = json.load(open(${f}))`;
    case 'npy':
      return `import numpy as np\n${name} = np.load(${f})`;
    case 'npz':
      return `import numpy as np\n${name} = dict(np.load(${f}))`;
    case 'png':
    case 'jpg':
    case 'jpeg':
    case 'gif':
    case 'bmp':
    case 'webp':
      return `import numpy as np\nfrom PIL import Image\n${name} = np.asarray(Image.open(${f}))`;
    case 'txt':
    case 'md':
      return `${name} = open(${f}).read()`;
    default:
      return null;
  }
}

const PY_WORDS = new Set(['and', 'as', 'assert', 'async', 'await', 'break', 'class', 'continue', 'def', 'del', 'elif', 'else', 'except', 'false', 'finally', 'for', 'from', 'global', 'if', 'import', 'in', 'is', 'lambda', 'none', 'nonlocal', 'not', 'or', 'pass', 'raise', 'return', 'true', 'try', 'while', 'with', 'yield', 'threo', 'np', 'pd']);

/** Add files to the graph (or, with the `threo` command, to its folder), and a cell that opens
 * each one no cell mentions yet. */
export async function addFiles(list: File[]): Promise<void> {
  const files: Record<string, string> = {};
  const skipped: string[] = [];
  for (const f of list) {
    if (!LOCAL && f.size > MAX_FILE) {
      skipped.push(f.name);
      continue;
    }
    if (!LOCAL) files[safeName(f.name)] = toBase64(await f.arrayBuffer());
  }
  if (skipped.length) {
    alert(`${skipped.join(', ')}: a graph on the website keeps files up to 25 MB. For bigger data, run 3odesic on your own Python (pip install threo, then threo).`);
  }
  let names: string[];
  if (LOCAL) {
    // written to the folder: sent as they are read, in pieces, as a file can be any size
    const named = list.map((f) => [safeName(f.name), f] as const);
    const step = (PIECE_CHARS / 4) * 3;
    await bridge.transfer(async () => {
      for (const [i, [name, f]] of named.entries()) {
        for (let at = 0; at === 0 || at < f.size; at += step) {
          const piece = toBase64(await f.slice(at, at + step).arrayBuffer());
          bridge.sendFilePiece(name, piece, { append: at > 0, more: i < named.length - 1 || at + step < f.size });
        }
      }
    });
    names = named.map(([name]) => name);
  } else {
    useStore.getState().setFiles(files);
    names = Object.keys(files);
  }
  if (!names.length) return;
  const st = useStore.getState();
  const taken = new Set(Object.values(st.results).flatMap((r) => r.defs ?? []));
  const codes: string[] = [];
  for (const name of names) {
    if (st.doc.cells.some((c) => c.code.includes(name))) continue; // already opened: it re-runs
    const code = starterCode(name, taken);
    if (code) {
      codes.push(code);
      taken.add(code.split('\n').pop()!.split(' = ')[0]);
    }
  }
  if (codes.length) st.addCells(codes);
}

export function removeFile(name: string): void {
  useStore.getState().setFiles({ [name]: null });
}

export function downloadFile(name: string): void {
  const data = useStore.getState().doc.files?.[name];
  if (data === undefined) return; // (an empty file is "")
  const bin = atob(data);
  const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0));
  const url = URL.createObjectURL(new Blob([bytes]));
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** A file's size, from its base64. */
export function fileSize(data: string): string {
  const n = Math.floor((data.length * 3) / 4) - (data.endsWith('==') ? 2 : data.endsWith('=') ? 1 : 0);
  return n < 1024 ? `${n} B` : n < 1024 ** 2 ? `${(n / 1024).toFixed(n < 10240 ? 1 : 0)} KB` : `${(n / 1024 ** 2).toFixed(1)} MB`;
}

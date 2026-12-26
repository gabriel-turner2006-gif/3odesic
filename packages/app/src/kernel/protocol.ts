import type { SceneOp } from '@3odesic/protocol';
import type { InkKept } from '../state/doc';

/** Where a run came from. Runs started by typing, dragging or sliders get a time limit. */
export type Origin = 'typing' | 'load' | 'explicit' | 'drag' | 'widget' | 'slider' | 'viewport' | 'ink' | 'key' | 'files';

export interface SyncCell {
  id: string;
  code: string;
  kind: 'code' | 'note' | 'folder';
}

export type KernelMsg =
  /** `ink`: everything the graph keeps written on its inks, sent when the kernel doesn't have it
   * (a graph opened, or a new Python). */
  | { type: 'sync'; cells: SyncCell[]; origin: Origin; seed?: number; timeouts?: string[]; ink?: InkKept }
  | { type: 'run'; ids?: string[]; origin: Origin }
  | { type: 'drag'; id: string; index: number; x: number; y: number; phase: 'move' | 'end' }
  | { type: 'viewport'; xmin: number; xmax: number; ymin: number; ymax: number; width: number; height: number }
  | { type: 'widget'; id: string; value?: number }
  | { type: 'click'; x: number; y: number }
  | { type: 'ink'; id: string; xs: number[]; ys: number[] }
  /** A key pressed or released on the graph; `all` releases every key (the graph lost focus). */
  | { type: 'key'; key?: string; down?: boolean; all?: boolean }
  /** Files added to the graph (base64) or removed (null). `keep`: don't overwrite files the
   * folder already has (a graph opened with the `threo` command). `defer`: a graph is being
   * opened, so the cells that read these files run with its cells (at the next sync), not now.
   * Big files come in pieces: `append` adds a piece to its file, and `more` says more pieces or
   * files are coming, so the cells that read them wait for the last. */
  | { type: 'files'; files: Record<string, string | null>; keep?: boolean; defer?: boolean; append?: boolean; more?: boolean }
  | { type: 'loop'; id: string; running?: boolean; action?: 'step' | 'reset' }
  | { type: 'stop' }
  | { type: 'reroll'; seed: number };

export interface DisplayValue {
  type: 'scalar' | 'list' | 'text';
  text?: string;
  /** All the digits of a big integer shown in scientific notation. */
  exact?: string;
  items?: string[];
  length?: number;
  noun?: string;
  braces?: string;
}

export interface CellError {
  type: string;
  message: string;
  line: number | null;
  traceback: string;
}

export interface WidgetInfo {
  id: string;
  kind: 'slider' | 'button';
  label: string | null;
  min?: number;
  max?: number;
  step?: number | null;
  value?: number;
}

export interface LoopInfo {
  id: string;
  name: string;
  fps: number;
  running: boolean;
  /** Times the function has run. */
  frame: number;
  /** The function returned False. */
  finished: boolean;
}

export type CellStatus = 'idle' | 'ok' | 'error' | 'waiting' | 'timeout' | 'interrupted' | 'running' | 'syntax';

export interface CellResult {
  id: string;
  status: CellStatus;
  display: DisplayValue | null;
  error: CellError | null;
  waiting: number[] | null;
  duration: number | null;
  syntax: { message: string; line: number | null; col: number | null } | null;
  stdout: string;
  runCount: number;
  defs: string[];
  plots: { id: string; kind: string; color: string }[];
  plotCount: number;
  widgets: WidgetInfo[];
  loops: LoopInfo[];
  callbackError: CellError | null;
  warnings: string[];
  active: boolean;
}

export interface KernelUpdate {
  type: 'update';
  ops: SceneOp[];
  results: Record<string, CellResult>;
  active: number;
  /** Files the cells wrote (base64) or deleted (null), for the graph to keep. */
  files?: Record<string, string | null>;
  /** Files the cells made that are too big for the graph to keep (it lets go of its copy). */
  filesTooBig?: string[];
  /** Cells whose inks were written on (drawn, cleared, undone): what each holds now, for the graph
   * to keep (null: nothing). */
  ink?: Record<string, number[][][] | null>;
}

/** One public name of threo, as the Reference page and autocomplete show it. */
export interface ApiEntry {
  /** "mean", or "nn.MLP" for threo.nn.MLP */
  name: string;
  signature: string;
  kind: 'function' | 'class' | 'value' | 'module';
  category: string;
  /** One plain sentence or two (light markdown: `code`). */
  summary: string;
  /** Anything more, as paragraphs, "* " lists and indented code. */
  doc: string;
  /** Example cells, ready to add to a graph. */
  example: string[];
  /** Names the example defines (renamed when the graph already uses them). */
  defs: string[];
  /** Properties and methods of a type, written as you would use them (".x", "P[i]"). */
  members: { name: string; doc: string }[];
  /** For constants: the value. */
  value?: string;
}

export interface ApiCategory {
  name: string;
  blurb: string;
}

export type ToWorker =
  | { type: 'init'; interrupt: SharedArrayBuffer | null; seed: number; base: string }
  | { type: 'msg'; msg: KernelMsg }
  | { type: 'call'; id: number; fn: string; args: unknown[] };

export type FromWorker =
  | { type: 'boot'; stage: string }
  /** `executable`: the local app says which Python it runs on. */
  | { type: 'ready'; python: string; executable?: string }
  /** The threo reference, sent just after the first run (it isn't needed to draw). */
  | { type: 'manifest'; manifest: ApiEntry[]; categories: ApiCategory[] }
  | { type: 'boot-error'; error: string }
  | { type: 'busy'; origin: string }
  | { type: 'idle' }
  /** Python packages being loaded or imported before a run (null when done). */
  | { type: 'packages'; text: string | null }
  | { type: 'cell-start'; id: string }
  | { type: 'update'; update: KernelUpdate }
  | { type: 'reply'; id: number; value?: string; error?: string }
  | { type: 'log'; text: string };

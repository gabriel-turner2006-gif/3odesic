import type { SceneOp } from '@3odesic/protocol';

/** Where a run came from. Runs started by typing, dragging or sliders get a time limit. */
export type Origin = 'typing' | 'load' | 'explicit' | 'drag' | 'widget' | 'slider' | 'viewport';

export interface SyncCell {
  id: string;
  code: string;
  kind: 'code' | 'note' | 'folder';
}

export type KernelMsg =
  | { type: 'sync'; cells: SyncCell[]; origin: Origin; seed?: number; timeouts?: string[] }
  | { type: 'run'; ids?: string[]; origin: Origin }
  | { type: 'drag'; id: string; index: number; x: number; y: number; phase: 'move' | 'end' }
  | { type: 'viewport'; xmin: number; xmax: number; ymin: number; ymax: number; width: number; height: number }
  | { type: 'widget'; id: string; value?: number }
  | { type: 'click'; x: number; y: number }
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
}

export interface ApiEntry {
  name: string;
  signature: string;
  doc: string;
  kind: 'function' | 'value';
}

export type ToWorker =
  | { type: 'init'; files: Record<string, string>; interrupt: SharedArrayBuffer | null; seed: number; base: string }
  | { type: 'msg'; msg: KernelMsg }
  | { type: 'call'; id: number; fn: string; args: unknown[] };

export type FromWorker =
  | { type: 'boot'; stage: string }
  | { type: 'ready'; python: string; manifest: ApiEntry[] }
  | { type: 'boot-error'; error: string }
  | { type: 'busy'; origin: string }
  | { type: 'idle' }
  /** Python packages being loaded or imported before a run (null when done). */
  | { type: 'packages'; text: string | null }
  | { type: 'cell-start'; id: string }
  | { type: 'update'; update: KernelUpdate }
  | { type: 'reply'; id: number; value?: string; error?: string }
  | { type: 'log'; text: string };

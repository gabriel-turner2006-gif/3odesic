import type { FromWorker, KernelMsg } from './protocol';

/**
 * How the page reaches Python. On 3odesic.com it is a Web Worker running Pyodide
 * (channel-worker.ts); in the local app started by the `threo` command it is a WebSocket to
 * the computer's own Python (channel-socket.ts). The build picks one (`virtual:3o-channel`),
 * so each build carries only its own.
 */
export interface Channel {
  send(msg: KernelMsg): void;
  call(id: number, fn: string, args: unknown[]): void;
  /** Interrupt running Python. False when that isn't possible (the client then restarts it). */
  interrupt(): boolean;
  close(): void;
}

export interface ChannelEvents {
  message(m: FromWorker): void;
  /** The channel failed or closed for good; the text says why. */
  error(text: string): void;
}

export type OpenChannel = (seed: number, events: ChannelEvents) => Channel;

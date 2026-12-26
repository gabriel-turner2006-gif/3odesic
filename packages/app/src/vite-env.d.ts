/// <reference types="vite/client" />

declare module 'virtual:threo-sources' {
  /** The threo package's .py files, by path. */
  const files: Record<string, string>;
  export default files;
  /** Its data files (the pretrained models' weights), base64 by path. */
  export const binary: Record<string, string>;
}

/** The way to Python for this build: a frame from 3odesic.run with a Pyodide worker (website),
 * a worker in the page (dev server) or a WebSocket (local app). */
declare module 'virtual:3o-channel' {
  export const INTERRUPTIBLE: boolean;
  export const openChannel: import('./kernel/channel').OpenChannel;
}

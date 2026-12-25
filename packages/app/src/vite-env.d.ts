/// <reference types="vite/client" />

declare module 'virtual:threo-sources' {
  const files: Record<string, string>;
  export default files;
}

/** The way to Python for this build: a Pyodide worker (website) or a WebSocket (local app). */
declare module 'virtual:3o-channel' {
  export const INTERRUPTIBLE: boolean;
  export const openChannel: import('./kernel/channel').OpenChannel;
}

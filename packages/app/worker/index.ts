/**
 * The 3odesic Worker (../../../wrangler.jsonc). Static files are served without it; it runs only
 * for share links (/api/* and /g/*, see share.ts).
 */
import { handle, type ShareEnv } from './share';

export default {
  async fetch(request: Request, env: ShareEnv): Promise<Response> {
    return (await handle(request, env)) ?? env.ASSETS.fetch(request);
  },
};

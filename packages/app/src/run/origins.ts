/**
 * Python runs on its own site, in a frame: a graph's code (which may be someone else's, opened
 * from a share link) can't reach what the app's site keeps, such as saved graphs and their files.
 *
 * Built for 3odesic.com (the app) and 3odesic.run (Python); other hosts can set VITE_APP_ORIGIN
 * and VITE_RUN_ORIGIN. Previewed on this computer, the app is on localhost (or 127.0.0.1) and
 * Python on run.localhost, at the same port: the browser counts them as different sites.
 */
const APP = (import.meta.env.VITE_APP_ORIGIN as string | undefined) ?? 'https://3odesic.com';
const RUN = (import.meta.env.VITE_RUN_ORIGIN as string | undefined) ?? 'https://3odesic.run';

const LOOPBACK = new Set(['localhost', '127.0.0.1']);

/** Where the frame that runs Python comes from, for the app at `page`. */
export function runOrigin(page: { protocol: string; hostname: string; port: string } = location): string {
  if (LOOPBACK.has(page.hostname)) return `${page.protocol}//run.localhost${page.port ? ':' + page.port : ''}`;
  return RUN;
}

/** Whether the frame at `frame` may run Python for a page from `parent` (an origin). */
export function parentAllowed(parent: string, frame: { hostname: string; port: string } = location): boolean {
  if (frame.hostname === 'run.localhost') {
    try {
      const p = new URL(parent);
      return LOOPBACK.has(p.hostname) && p.port === frame.port && p.origin === parent;
    } catch {
      return false;
    }
  }
  return parent === APP;
}

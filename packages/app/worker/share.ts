/**
 * Share links: a copy of a graph published at 3odesic.com/g/<id>.
 *
 * The graph (gzipped JSON, as the app sends it) and its preview picture are kept in R2. Their
 * titles, the hashes of the keys that take them down, and the totals that keep sharing within
 * Cloudflare's free allowance are kept in D1 (migrations/). There are no accounts: the browser
 * that shares a link keeps its key.
 *
 * This runs in the 3odesic Worker (index.ts) and, for `vite preview` and the tests, in Node
 * (vite.config.ts, share.test.ts). It only uses what both have: Request, Response, crypto and
 * DecompressionStream.
 *
 * A Worker on the free plan has about 10 ms of CPU per request, so a graph isn't unpacked here:
 * the Worker checks that it is a gzipped 3odesic graph from its first bytes, and the app checks
 * the rest when it opens one (src/state/share.ts). Everything served is inert data (JSON or a
 * picture, never a page), so a graph that isn't what it claims to be can't run here.
 */

/** Bytes in memory (not shared memory). */
export type Bytes = Uint8Array<ArrayBuffer>;

/** The part of an R2 bucket used here. */
export interface Bucket {
  put(key: string, value: Bytes, options?: { httpMetadata?: { contentType?: string } }): Promise<unknown>;
  get(key: string): Promise<{ body: ReadableStream; size: number; httpMetadata?: { contentType?: string } } | null>;
  delete(keys: string | string[]): Promise<void>;
}

/** The part of a D1 database used here. */
export interface Database {
  prepare(sql: string): Statement;
  batch(statements: Statement[]): Promise<unknown[]>;
}

export interface Statement {
  bind(...values: (string | number | null)[]): Statement;
  first<T = Record<string, unknown>>(): Promise<T | null>;
  all<T = Record<string, unknown>>(): Promise<{ results: T[] }>;
  run(): Promise<unknown>;
}

export interface ShareEnv {
  /** The app's static files (index.html for /g/<id>). */
  ASSETS: { fetch(request: Request): Promise<Response> };
  GRAPHS: Bucket;
  DB: Database;
}

export const LIMITS = {
  /** A graph, gzipped, files and all. */
  graphBytes: 5 * 1024 * 1024,
  /** Its preview picture (1200×630). */
  previewBytes: 400 * 1024,
  /** Links one address can share in a day. */
  perSender: 30,
  /** Links everyone together can share in a day (each is two R2 writes; R2 allows a million a month free). */
  perDay: 3000,
  /** Everything kept (R2 is free up to 10 GB). */
  totalBytes: 8 * 1024 ** 3,
};
export type Limits = typeof LIMITS;

export interface Options {
  limits?: Partial<Limits>;
  /** The time, for tests. */
  now?: () => number;
}

const ID = '[A-Za-z0-9]{10}';
const DESCRIPTION = 'A live Python graph on 3odesic. Open it to change the code and watch the graph redraw.';

/** Every page the app is served in is cross-origin isolated (see public/_headers). */
const ISOLATION = {
  'Cross-Origin-Opener-Policy': 'same-origin',
  'Cross-Origin-Embedder-Policy': 'require-corp',
  'Cross-Origin-Resource-Policy': 'same-origin',
};

/** Data is only ever data: never sniffed as a page, and sandboxed if opened as one. */
const INERT = {
  'X-Content-Type-Options': 'nosniff',
  'Content-Security-Policy': "default-src 'none'; sandbox",
};

function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', ...INERT, 'Cross-Origin-Resource-Policy': 'same-origin' },
  });
}

function problem(status: number, error: string): Response {
  return json({ error }, status);
}

const ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';

/** `n` random letters and digits (rejection sampling, so each is equally likely). */
export function randomId(n: number): string {
  let out = '';
  while (out.length < n) {
    for (const b of crypto.getRandomValues(new Uint8Array(n * 2))) {
      if (b < 248 && out.length < n) out += ALPHABET[b % 62];
    }
  }
  return out;
}

async function sha256(text: string): Promise<string> {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(text));
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('');
}

export function escapeHtml(s: string): string {
  return s.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
}

/** A title as shown in a link's preview: one line, at most 120 characters. */
export function cleanTitle(v: unknown): string {
  const t = (typeof v === 'string' ? v : '').replace(/[\u0000-\u001f\u007f\u2028\u2029]+/g, ' ').replace(/\s+/g, ' ').trim();
  return [...t].slice(0, 120).join('') || 'Untitled graph';
}

/** Whether these bytes are a gzipped 3odesic graph, from the start of what they unpack to. */
export async function looksLikeGraph(bytes: Bytes): Promise<boolean> {
  if (bytes.length < 18 || bytes[0] !== 0x1f || bytes[1] !== 0x8b || bytes[2] !== 8) return false;
  try {
    const reader = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip')).getReader();
    const decoder = new TextDecoder();
    let text = '';
    while (text.length < 32) {
      const { value, done } = await reader.read();
      if (done) break;
      text += decoder.decode(value, { stream: true });
    }
    void reader.cancel().catch(() => {});
    return /^\{\s*"format"\s*:\s*"3odesic"\s*,/.test(text);
  } catch {
    return false;
  }
}

/** The picture's type, if it is a PNG or a JPEG. */
export function pictureType(b: Bytes): string | null {
  if (b.length > 24 && b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47) return 'image/png';
  if (b.length > 4 && b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff) return 'image/jpeg';
  return null;
}

/** For the daily limit: who shared, without keeping their address. */
async function senderOf(db: Database, ip: string, day: string): Promise<string> {
  const salt = await db.prepare("SELECT value FROM settings WHERE name = 'salt'").first<{ value: string }>();
  return (await sha256(`${salt?.value ?? ''}:${day}:${ip}`)).slice(0, 32);
}

/** POST /api/graphs: a form with `graph` (gzipped JSON), `title`, and an optional `preview`. */
async function publish(request: Request, env: ShareEnv, url: URL, limits: Limits, now: number): Promise<Response> {
  const length = Number(request.headers.get('Content-Length'));
  if (!Number.isFinite(length)) return problem(411, 'The graph was sent without its size.');
  if (length > limits.graphBytes + limits.previewBytes + 64 * 1024) return problem(413, tooBig(length, limits));
  let form: FormData;
  try {
    form = await request.formData();
  } catch {
    return problem(400, "That isn't a graph.");
  }
  const graph = form.get('graph');
  const picture = form.get('preview');
  if (!graph || typeof graph === 'string') return problem(400, "That isn't a graph.");
  if (graph.size > limits.graphBytes) return problem(413, tooBig(graph.size, limits));
  const bytes = new Uint8Array(await graph.arrayBuffer());
  if (!(await looksLikeGraph(bytes))) return problem(400, "That isn't a graph.");
  let image: Bytes | null = null;
  let imageType: string | null = null;
  if (picture && typeof picture !== 'string' && picture.size) {
    if (picture.size > limits.previewBytes) return problem(413, 'The preview picture is too big.');
    image = new Uint8Array(await picture.arrayBuffer());
    imageType = pictureType(image);
    if (!imageType) return problem(400, "The preview isn't a picture.");
  }
  const title = cleanTitle(form.get('title'));
  const size = bytes.length + (image?.length ?? 0);

  const day = new Date(now).toISOString().slice(0, 10);
  const sender = await senderOf(env.DB, request.headers.get('CF-Connecting-IP') ?? 'unknown', day);
  const mine = await env.DB.prepare('SELECT COUNT(*) AS n FROM graphs WHERE sender = ?').bind(sender).first<{ n: number }>();
  if ((mine?.n ?? 0) >= limits.perSender) return problem(429, `You've shared ${limits.perSender} graphs today, the most for one day. You can share more tomorrow.`);
  const counts = await env.DB.prepare("SELECT name, n FROM counts WHERE name IN ('bytes', ?)").bind(`day:${day}`).all<{ name: string; n: number }>();
  const count = (name: string) => counts.results.find((r) => r.name === name)?.n ?? 0;
  if (count(`day:${day}`) >= limits.perDay) return problem(503, "3odesic has shared as many graphs today as it can. You can share this one tomorrow; until then, Download a copy (in the menu) and send the file.");
  if (count('bytes') + size > limits.totalBytes) return problem(507, "3odesic has no room for more shared graphs at the moment. Download a copy (in the menu) and send the file instead.");

  const id = randomId(10);
  const key = randomId(24);
  await env.GRAPHS.put(`g/${id}`, bytes, { httpMetadata: { contentType: 'application/gzip' } });
  if (image && imageType) await env.GRAPHS.put(`p/${id}`, image, { httpMetadata: { contentType: imageType } });
  const startOfDay = Date.parse(`${day}T00:00:00Z`);
  try {
    await env.DB.batch([
      env.DB.prepare('INSERT INTO graphs (id, title, preview, bytes, key, sender, created) VALUES (?, ?, ?, ?, ?, ?, ?)').bind(id, title, image ? 1 : 0, size, await sha256(key), sender, now),
      env.DB.prepare("INSERT INTO counts (name, n) VALUES ('bytes', ?) ON CONFLICT (name) DO UPDATE SET n = n + excluded.n").bind(size),
      env.DB.prepare('INSERT INTO counts (name, n) VALUES (?, 1) ON CONFLICT (name) DO UPDATE SET n = n + 1').bind(`day:${day}`),
      // yesterday's senders aren't needed any more
      env.DB.prepare("UPDATE graphs SET sender = '' WHERE sender != '' AND created < ?").bind(startOfDay),
      env.DB.prepare("DELETE FROM counts WHERE name LIKE 'day:%' AND name < ?").bind(`day:${new Date(startOfDay - 7 * 86_400_000).toISOString().slice(0, 10)}`),
    ]);
  } catch (e) {
    await env.GRAPHS.delete([`g/${id}`, `p/${id}`]);
    throw e;
  }
  return json({ id, key, url: `${url.origin}/g/${id}` }, 201);
}

function tooBig(bytes: number, limits: Limits): string {
  const mb = (n: number) => `${(n / 1024 / 1024).toFixed(1)} MB`;
  return `This graph is too big to share: it is ${mb(bytes)} packed, and a shared graph can be up to ${mb(limits.graphBytes)}. Its files take the most room: take out the ones it doesn't need, or Download a copy (in the menu) and send the file.`;
}

/** GET /api/graphs/<id>: the graph, gzipped, for the app to open. */
async function graph(env: ShareEnv, id: string): Promise<Response> {
  const obj = await env.GRAPHS.get(`g/${id}`);
  if (!obj) return problem(404, 'There is no graph at this link. Its sharer may have taken it down.');
  return new Response(obj.body, {
    headers: { 'Content-Type': 'application/gzip', 'Content-Length': String(obj.size), 'Cache-Control': 'no-cache', ...INERT, 'Cross-Origin-Resource-Policy': 'same-origin' },
  });
}

/** GET /g/<id>.png: the preview picture, for chat apps and social sites. */
async function preview(env: ShareEnv, id: string): Promise<Response> {
  const obj = await env.GRAPHS.get(`p/${id}`);
  if (!obj) return problem(404, 'No picture here.');
  return new Response(obj.body, {
    headers: {
      'Content-Type': obj.httpMetadata?.contentType === 'image/jpeg' ? 'image/jpeg' : 'image/png',
      'Content-Length': String(obj.size),
      'Cache-Control': 'public, max-age=86400',
      ...INERT,
      'Cross-Origin-Resource-Policy': 'cross-origin',
    },
  });
}

/** DELETE /api/graphs/<id> with `Authorization: Bearer <key>`: take a link down. */
async function unpublish(request: Request, env: ShareEnv, id: string): Promise<Response> {
  const key = /^Bearer ([A-Za-z0-9]{24})$/.exec(request.headers.get('Authorization') ?? '')?.[1];
  if (!key) return problem(401, 'Only the browser that shared this link can take it down.');
  const row = await env.DB.prepare('SELECT key, bytes FROM graphs WHERE id = ?').bind(id).first<{ key: string; bytes: number }>();
  if (!row) return problem(404, 'There is no graph at this link any more.');
  if (row.key !== (await sha256(key))) return problem(403, 'Only the browser that shared this link can take it down.');
  await env.GRAPHS.delete([`g/${id}`, `p/${id}`]);
  await env.DB.batch([
    env.DB.prepare('DELETE FROM graphs WHERE id = ?').bind(id),
    env.DB.prepare("UPDATE counts SET n = MAX(0, n - ?) WHERE name = 'bytes'").bind(row.bytes),
  ]);
  return new Response(null, { status: 204, headers: { 'Cache-Control': 'no-store' } });
}

/** The app's page, with the link's title and picture for previews in chats and posts. */
export function withPreview(html: string, g: { title: string; url: string; image: string | null }): string {
  const t = escapeHtml(g.title);
  const tags = [
    '<meta property="og:type" content="website" />',
    '<meta property="og:site_name" content="3odesic" />',
    `<meta property="og:title" content="${t}" />`,
    `<meta property="og:description" content="${DESCRIPTION}" />`,
    `<meta property="og:url" content="${escapeHtml(g.url)}" />`,
    ...(g.image
      ? [
          `<meta property="og:image" content="${escapeHtml(g.image)}" />`,
          '<meta property="og:image:width" content="1200" />',
          '<meta property="og:image:height" content="630" />',
          `<meta property="og:image:alt" content="The graph ${t}" />`,
          '<meta name="twitter:card" content="summary_large_image" />',
        ]
      : ['<meta name="twitter:card" content="summary" />']),
    `<link rel="canonical" href="${escapeHtml(g.url)}" />`,
  ];
  // (functions, so a `$` in a title is only a `$`)
  return html.replace(/<title>[^<]*<\/title>/, () => `<title>${t} · 3odesic</title>`).replace('</head>', () => `  ${tags.join('\n    ')}\n  </head>`);
}

/** GET /g/<id>: the app, which opens the graph (src/main.tsx). */
async function page(env: ShareEnv, url: URL, id: string | null): Promise<Response> {
  const row = id ? await env.DB.prepare('SELECT title, preview FROM graphs WHERE id = ?').bind(id).first<{ title: string; preview: number }>() : null;
  const index = await env.ASSETS.fetch(new Request(new URL('/', url)));
  let html = await index.text();
  if (row) html = withPreview(html, { title: row.title, url: `${url.origin}/g/${id}`, image: row.preview ? `${url.origin}/g/${id}.png` : null });
  return new Response(html, {
    // a link that leads nowhere still opens the app, which says so
    status: row ? 200 : 404,
    headers: { 'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': 'no-cache', ...ISOLATION },
  });
}

/**
 * Answer a request for /api/graphs… or /g/…, or null for any other path (a static file).
 * Requests that change something must come from the app's own site, when they come from a browser.
 */
export async function handle(request: Request, env: ShareEnv, opts: Options = {}): Promise<Response | null> {
  const url = new URL(request.url);
  const path = url.pathname;
  const limits = { ...LIMITS, ...opts.limits };
  const now = opts.now?.() ?? Date.now();
  if (!path.startsWith('/api/') && !path.startsWith('/g/')) return null;
  const method = request.method;
  const origin = request.headers.get('Origin');
  if (method !== 'GET' && method !== 'HEAD' && origin !== null && origin !== url.origin) return problem(403, 'Graphs can only be shared from 3odesic.');
  let m: RegExpExecArray | null;
  try {
    if (path === '/api/graphs') return method === 'POST' ? await publish(request, env, url, limits, now) : problem(405, 'Use POST.');
    if ((m = new RegExp(`^/api/graphs/(${ID})$`).exec(path))) {
      if (method === 'GET' || method === 'HEAD') return await graph(env, m[1]);
      if (method === 'DELETE') return await unpublish(request, env, m[1]);
      return problem(405, 'Use GET or DELETE.');
    }
    if ((m = new RegExp(`^/g/(${ID})\\.png$`).exec(path))) return await preview(env, m[1]);
    if ((m = new RegExp(`^/g/(${ID})/?$`).exec(path))) return await page(env, url, m[1]);
    if (path.startsWith('/g/') && method === 'GET') return await page(env, url, null);
    return problem(404, 'Not found.');
  } catch {
    return problem(500, 'Something went wrong on 3odesic. Try again in a moment.');
  }
}

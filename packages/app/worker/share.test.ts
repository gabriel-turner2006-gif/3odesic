import { beforeEach, describe, expect, test } from 'vitest';
import { cleanTitle, handle, looksLikeGraph, randomId, withPreview, type Bytes, type Database, type Options } from './share';
import { memoryBucket, sqliteDatabase } from './sqlite';

const ORIGIN = 'https://3odesic.com';
const INDEX = '<!doctype html><html><head><meta charset="UTF-8" /><title>3odesic</title></head><body></body></html>';
const PNG = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, ...new Array(40).fill(1)]);

async function gzip(text: string): Promise<Bytes> {
  return new Uint8Array(await new Response(new Blob([text]).stream().pipeThrough(new CompressionStream('gzip'))).arrayBuffer());
}

async function gunzip(bytes: ArrayBuffer): Promise<string> {
  return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text();
}

const GRAPH = JSON.stringify({ format: '3odesic', version: 1, title: 'Parabola', cells: [{ id: 'a', type: 'code', code: 'y = x**2' }] });

let env: { ASSETS: { fetch(r: Request): Promise<Response> }; GRAPHS: ReturnType<typeof memoryBucket>; DB: Database };
let opts: Options;
let now: number;

beforeEach(async () => {
  env = { ASSETS: { fetch: async () => new Response(INDEX) }, GRAPHS: memoryBucket(), DB: await sqliteDatabase() };
  now = Date.parse('2026-12-26T12:00:00Z');
  opts = { now: () => now };
});

function call(path: string, init: RequestInit & { ip?: string } = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  if (init.ip) headers.set('CF-Connecting-IP', init.ip);
  return handle(new Request(ORIGIN + path, { ...init, headers }), env, opts).then((r) => r!);
}

async function share(graph: Bytes | string = GRAPH, extra: { title?: string; preview?: Bytes | null; ip?: string; origin?: string } = {}) {
  const form = new FormData();
  form.set('graph', new Blob([typeof graph === 'string' ? await gzip(graph) : graph]));
  form.set('title', extra.title ?? 'Parabola');
  if (extra.preview !== null) form.set('preview', new Blob([extra.preview ?? PNG]));
  // as a browser sends it: with its size
  const encoded = new Response(form);
  const type = encoded.headers.get('Content-Type')!;
  const body = new Uint8Array(await encoded.arrayBuffer());
  return call('/api/graphs', { method: 'POST', body, headers: { 'Content-Type': type, 'Content-Length': String(body.length), Origin: extra.origin ?? ORIGIN }, ip: extra.ip ?? '203.0.113.7' });
}

async function count(name: string): Promise<number> {
  return (await env.DB.prepare('SELECT n FROM counts WHERE name = ?').bind(name).first<{ n: number }>())?.n ?? 0;
}

describe('share links', () => {
  test('a shared graph is kept, served, previewed and taken down with its key', async () => {
    const res = await share();
    expect(res.status).toBe(201);
    const { id, key, url } = (await res.json()) as { id: string; key: string; url: string };
    expect(id).toMatch(/^[A-Za-z0-9]{10}$/);
    expect(key).toMatch(/^[A-Za-z0-9]{24}$/);
    expect(url).toBe(`${ORIGIN}/g/${id}`);
    expect([...env.GRAPHS.objects.keys()].sort()).toEqual([`g/${id}`, `p/${id}`]);

    // the graph, as it was sent, and only ever as data
    const got = await call(`/api/graphs/${id}`);
    expect(got.status).toBe(200);
    expect(got.headers.get('Content-Type')).toBe('application/gzip');
    expect(got.headers.get('X-Content-Type-Options')).toBe('nosniff');
    expect(got.headers.get('Content-Security-Policy')).toContain('sandbox');
    // checked every time, so a link that is taken down stops working at once
    expect(got.headers.get('Cache-Control')).toBe('no-cache');
    expect(await gunzip(await got.arrayBuffer())).toBe(GRAPH);

    const pic = await call(`/g/${id}.png`);
    expect(pic.headers.get('Content-Type')).toBe('image/png');
    expect(new Uint8Array(await pic.arrayBuffer())).toEqual(PNG);

    // the link's page: the app, isolated, with the graph's title and picture for previews
    const page = await call(`/g/${id}`);
    expect(page.status).toBe(200);
    expect(page.headers.get('Cross-Origin-Embedder-Policy')).toBe('require-corp');
    const html = await page.text();
    expect(html).toContain('<title>Parabola · 3odesic</title>');
    expect(html).toContain(`<meta property="og:image" content="${ORIGIN}/g/${id}.png" />`);
    expect(html).toContain('summary_large_image');

    // someone else's key changes nothing
    expect((await call(`/api/graphs/${id}`, { method: 'DELETE', headers: { Authorization: `Bearer ${randomId(24)}` } })).status).toBe(403);
    expect((await call(`/api/graphs/${id}`, { method: 'DELETE' })).status).toBe(401);
    expect(await count('bytes')).toBeGreaterThan(0);

    expect((await call(`/api/graphs/${id}`, { method: 'DELETE', headers: { Authorization: `Bearer ${key}` } })).status).toBe(204);
    expect(env.GRAPHS.objects.size).toBe(0);
    expect(await count('bytes')).toBe(0);
    expect((await call(`/api/graphs/${id}`)).status).toBe(404);
    const gone = await call(`/g/${id}`);
    expect(gone.status).toBe(404);
    expect(await gone.text()).not.toContain('og:title');
  });

  test("a title can't break out of the page", async () => {
    const res = await share(GRAPH, { title: '</title><script>alert(1)</script> $& "quoted"\n2nd line' });
    const { id } = (await res.json()) as { id: string };
    const html = await (await call(`/g/${id}`)).text();
    expect(html).not.toContain('<script>');
    expect(html).toContain('<title>&#60;/title&#62;&#60;script&#62;alert(1)&#60;/script&#62; $&#38; &#34;quoted&#34; 2nd line · 3odesic</title>');
  });

  test('only gzipped 3odesic graphs and real pictures are kept', async () => {
    expect((await share(JSON.stringify({ format: 'other', cells: [] }))).status).toBe(400);
    expect((await share(new TextEncoder().encode(GRAPH))).status).toBe(400);
    expect((await share('<html><script>alert(1)</script></html>')).status).toBe(400);
    expect((await share(GRAPH, { preview: new TextEncoder().encode('<svg onload=alert(1)>') })).status).toBe(400);
    // no picture is fine: the link's preview is then the title alone
    const res = await share(GRAPH, { preview: null });
    expect(res.status).toBe(201);
    const { id } = (await res.json()) as { id: string };
    expect(await (await call(`/g/${id}`)).text()).not.toContain('og:image');
    expect(env.GRAPHS.objects.size).toBe(1);
  });

  test('the limits keep sharing free', async () => {
    opts.limits = { graphBytes: 2000, perSender: 2, perDay: 4, totalBytes: 100_000 };
    const big = JSON.stringify({ format: '3odesic', version: 1, files: { 'noise.bin': randomId(4000) } });
    const tooBig = await share(big);
    expect(tooBig.status).toBe(413);
    expect(((await tooBig.json()) as { error: string }).error).toMatch(/too big to share/);

    // two a day from one address
    expect((await share(GRAPH, { ip: '198.51.100.1' })).status).toBe(201);
    expect((await share(GRAPH, { ip: '198.51.100.1' })).status).toBe(201);
    expect((await share(GRAPH, { ip: '198.51.100.1' })).status).toBe(429);
    // four a day from everyone
    expect((await share(GRAPH, { ip: '198.51.100.2' })).status).toBe(201);
    expect((await share(GRAPH, { ip: '198.51.100.3' })).status).toBe(201);
    expect((await share(GRAPH, { ip: '198.51.100.4' })).status).toBe(503);

    // the next day: allowed again, and yesterday's senders are forgotten
    now += 86_400_000;
    expect((await share(GRAPH, { ip: '198.51.100.1' })).status).toBe(201);
    const senders = await env.DB.prepare("SELECT name FROM counts WHERE name LIKE 'sender:%'").all<{ name: string }>();
    expect(senders.results.map((r) => r.name.slice(0, 18))).toEqual(['sender:2026-12-27:']);

    // and no more than the storage allows
    opts.limits.totalBytes = (await count('bytes')) + 10;
    expect((await share(GRAPH, { ip: '198.51.100.9' })).status).toBe(507);
  });

  test('taking links down gives back storage but not the day\'s links', async () => {
    opts.limits = { perSender: 2 };
    for (let i = 0; i < 2; i++) {
      const { id, key } = (await (await share()).json()) as { id: string; key: string };
      expect((await call(`/api/graphs/${id}`, { method: 'DELETE', headers: { Authorization: `Bearer ${key}` } })).status).toBe(204);
    }
    expect(await count('bytes')).toBe(0);
    expect((await share()).status).toBe(429);
  });

  test('graphs shared at the same moment take no more than the limits allow', async () => {
    opts.limits = { perDay: 3 };
    const all = await Promise.all(Array.from({ length: 8 }, (_, i) => share(GRAPH, { ip: `192.0.2.${i}` })));
    expect(all.map((r) => r.status).sort()).toEqual([201, 201, 201, 503, 503, 503, 503, 503]);
    expect(await count('day:2026-12-26')).toBe(3);
    expect(env.GRAPHS.objects.size).toBe(6);
  });

  test('a graph that fails to store leaves nothing behind and counts for nothing', async () => {
    const put = env.GRAPHS.put.bind(env.GRAPHS);
    env.GRAPHS.put = async (key, value, options) => {
      if (key.startsWith('p/')) throw new Error('R2 is down');
      return put(key, value, options);
    };
    expect((await share()).status).toBe(500);
    expect(env.GRAPHS.objects.size).toBe(0);
    expect(await count('bytes')).toBe(0);
    expect(await count('day:2026-12-26')).toBe(0);
  });

  test('taking a link down twice at once gives its storage back once', async () => {
    const a = (await (await share()).json()) as { id: string; key: string };
    await share();
    const total = await count('bytes');
    const mine = (await env.DB.prepare('SELECT bytes FROM graphs WHERE id = ?').bind(a.id).first<{ bytes: number }>())!.bytes;
    const del = () => call(`/api/graphs/${a.id}`, { method: 'DELETE', headers: { Authorization: `Bearer ${a.key}` } });
    await Promise.all([del(), del(), del()]);
    expect(await count('bytes')).toBe(total - mine);
    expect(total - mine).toBeGreaterThan(0);
  });

  test('a graph sent without its size is refused before it is read', async () => {
    const form = new FormData();
    form.set('graph', new Blob([await gzip(GRAPH)]));
    const res = await handle(new Request(`${ORIGIN}/api/graphs`, { method: 'POST', body: form }), env, opts);
    expect(res!.status).toBe(411);
    expect(env.GRAPHS.objects.size).toBe(0);
  });

  test('only the app shares and deletes; anything else is left to the static files', async () => {
    expect((await share(GRAPH, { origin: 'https://evil.example' })).status).toBe(403);
    expect(await handle(new Request(`${ORIGIN}/assets/index.js`), env)).toBeNull();
    expect(await handle(new Request(`${ORIGIN}/`), env)).toBeNull();
    expect((await call('/api/graphs/nope')).status).toBe(404);
    expect((await call('/api/graphs', { method: 'GET' })).status).toBe(405);
    // a malformed link still opens the app, which says there is no graph there
    const page = await call('/g/not-a-link');
    expect(page.status).toBe(404);
    expect(await page.text()).toContain('<title>3odesic</title>');
  });
});

describe('pieces', () => {
  test('graphs are recognised from their first bytes', async () => {
    expect(await looksLikeGraph(await gzip(GRAPH))).toBe(true);
    expect(await looksLikeGraph(await gzip('{ "format" : "3odesic", "cells": []}'))).toBe(true);
    expect(await looksLikeGraph(await gzip('{"cells": [], "format": "3odesic"}'))).toBe(false);
    expect(await looksLikeGraph(new Uint8Array([0x1f, 0x8b, 8, 0, 0, 0, 0, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9]))).toBe(false);
  });

  test('titles are one short line', () => {
    expect(cleanTitle('  a\n\tb  ')).toBe('a b');
    expect(cleanTitle('')).toBe('Untitled graph');
    expect(cleanTitle(42)).toBe('Untitled graph');
    expect([...cleanTitle('é'.repeat(300))].length).toBe(120);
  });

  test('previews replace the title and go in the head', () => {
    const html = withPreview(INDEX, { title: 'A & B', url: `${ORIGIN}/g/abcdefghij`, image: null });
    expect(html).toContain('<title>A &#38; B · 3odesic</title>');
    expect(html).toMatch(/og:url" content="https:\/\/3odesic.com\/g\/abcdefghij" \/>[\s\S]*<\/head>/);
    expect(html).toContain('content="summary"');
  });

  test('ids are letters and digits', () => {
    const ids = new Set(Array.from({ length: 500 }, () => randomId(10)));
    expect(ids.size).toBe(500);
    for (const id of ids) expect(id).toMatch(/^[A-Za-z0-9]{10}$/);
  });
});

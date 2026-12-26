import { expect, test, type Page } from '@playwright/test';
import { spawn, type ChildProcessWithoutNullStreams } from 'node:child_process';
import { existsSync, mkdtempSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

/*
 * The local app: the `threo` command serves the local build (`pnpm build:local`) and runs cells
 * on this computer's Python (the threo-py .venv). Each test starts its own `threo` in a fresh
 * folder.
 */

const VENV_PY = resolve(import.meta.dirname, '../../threo-py/.venv/bin/python');
const APP = resolve(import.meta.dirname, '../../threo-py/src/threo/_app/index.html');

/* eslint-disable @typescript-eslint/no-explicit-any */

test.skip(!existsSync(VENV_PY) || !existsSync(APP), 'needs packages/threo-py/.venv and `pnpm build:local`');

interface Threo {
  proc: ChildProcessWithoutNullStreams;
  url: string;
  dir: string;
  output: () => string;
}

async function startThreo(args: (dir: string) => string[], setup?: (dir: string) => void): Promise<Threo> {
  const dir = mkdtempSync(join(tmpdir(), 'threo-local-'));
  setup?.(dir);
  const proc = spawn(VENV_PY, ['-m', 'threo', ...args(dir), '--no-browser'], { cwd: dir });
  let out = '';
  proc.stdout.on('data', (d) => (out += String(d)));
  proc.stderr.on('data', (d) => (out += String(d)));
  const url = await new Promise<string>((ok, fail) => {
    const timer = setTimeout(() => fail(new Error(`threo didn't start:\n${out}`)), 30_000);
    const check = () => {
      const m = /http:\/\/127\.0\.0\.1:\d+\/\?token=\S+/.exec(out);
      if (m) {
        clearTimeout(timer);
        ok(m[0]);
      }
    };
    proc.stdout.on('data', check);
    proc.on('exit', () => fail(new Error(`threo exited:\n${out}`)));
  });
  return { proc, url, dir, output: () => out };
}

async function stopThreo(t: Threo): Promise<void> {
  if (t.proc.exitCode !== null) return;
  const exited = new Promise((ok) => t.proc.on('exit', ok));
  t.proc.kill('SIGINT');
  await exited;
}

async function ready(page: Page) {
  await page.waitForFunction(() => (window as any).__3o?.store.getState().kernel.status === 'ready', null, { timeout: 30_000 });
}

const file = (page: Page) => page.evaluate(() => (window as any).__3o.file());
const results = (page: Page) => page.evaluate(() => (window as any).__3o.results());

test('a new graph runs on local Python and is saved to its file once it changes', async ({ page }) => {
  const t = await startThreo((dir) => [join(dir, 'g.3o.json')]);
  try {
    await page.goto(t.url);
    await ready(page);
    await expect(page.getByTestId('kernel-status')).toHaveAttribute('title', /this computer's Python/);
    await expect(page.getByTestId('file-chip')).toHaveText('g.3o.json');
    await page.waitForTimeout(1000); // the graph fits its view: that alone doesn't create the file
    expect(existsSync(join(t.dir, 'g.3o.json'))).toBe(false);

    await page.locator('.cm-content').first().click();
    await page.keyboard.type('P = threo.pointarray([1, 2, 3], [1, 4, 9])', { delay: 10 });
    await page.keyboard.press('Enter');
    await page.keyboard.type('threo.plot(P)', { delay: 10 });
    await expect.poll(async () => (await page.evaluate(() => (window as any).__3o.scene())).objects.some((o: any) => o.kind === 'points' && o.n === 3)).toBe(true);
    await expect(page.getByTestId('file-chip')).toHaveAttribute('data-saved', 'true');
    const saved = JSON.parse(readFileSync(join(t.dir, 'g.3o.json'), 'utf8'));
    expect(saved.cells.map((c: any) => c.code)).toEqual(['P = threo.pointarray([1, 2, 3], [1, 4, 9])', 'threo.plot(P)']);

    // reopening reads the file
    await page.reload();
    await ready(page);
    await expect.poll(async () => (await page.evaluate(() => (window as any).__3o.scene())).objects.length).toBe(1);
  } finally {
    await stopThreo(t);
  }
  expect(t.output()).toContain('Stopped.');
});

test('runaway code is stopped by the time limit, and Stop ends a running loop', async ({ page }) => {
  const t = await startThreo(() => []);
  try {
    await page.goto(t.url);
    await ready(page);
    const id = await page.evaluate(() => (window as any).__3o.store.getState().doc.cells[0].id);
    await page.evaluate((i) => (window as any).__3o.store.getState().setCode(i, 'import time\nn = 0\nwhile True:\n    n += 1\n    time.sleep(0.001)'), id);
    await expect.poll(async () => (await results(page))[id]?.status, { timeout: 10_000 }).toBe('timeout');

    await page.evaluate((i) => (window as any).__3o.store.getState().setCode(i, 'k = 0\nwhile True:\n    k += 1\n    await threo.frame()'), id);
    await expect(page.getByTestId('stop')).toBeVisible();
    await page.getByTestId('stop').click();
    await expect.poll(async () => (await results(page))[id]?.status).toBe('interrupted');
    await expect(page.getByTestId('stop')).toBeHidden();
  } finally {
    await stopThreo(t);
  }
});

test('scripts open as cells, examples open as new files, and the menu lists the folder', async ({ page }) => {
  const t = await startThreo(
    (dir) => [join(dir, 'parabola.py')],
    (dir) => writeFileSync(join(dir, 'parabola.py'), 'X = threo.seq(-2, 2, 1)\n\nthreo.plot(threo.pointarray(X, X**2))\n'),
  );
  try {
    await page.goto(t.url);
    await ready(page);
    expect((await file(page)).name).toBe('parabola.3o.json');
    await expect.poll(async () => (await page.evaluate(() => (window as any).__3o.scene())).objects.some((o: any) => o.n === 5)).toBe(true);

    await page.getByTestId('file-menu').click();
    await page.locator('.file-menu button', { hasText: 'k-means' }).click();
    await expect.poll(async () => (await file(page)).name).toBe('k-means.3o.json');
    await page.waitForTimeout(1000);
    expect(readdirSync(t.dir).sort()).toEqual(['parabola.py']); // nothing changed, nothing saved

    await page.getByTestId('file-menu').click();
    await page.getByTestId('open-local').click();
    await expect(page.locator('.file-menu button')).toHaveText(['parabola.py']);
    await page.locator('.file-menu button', { hasText: 'parabola.py' }).click();
    await expect.poll(async () => (await file(page)).name).toBe('parabola.3o.json');
    expect(readFileSync(join(t.dir, 'parabola.py'), 'utf8')).toContain('threo.seq(-2, 2, 1)');
  } finally {
    await stopThreo(t);
  }
});

test('a big file dropped on the page reaches the folder whole, in pieces', async ({ page }) => {
  const t = await startThreo(() => []);
  const N = 20_000_000; // more than three pieces
  try {
    await page.goto(t.url);
    await ready(page);
    await page.evaluate(() =>
      (window as any).__3o.store.getState().addCells(["data = open('big.bin', 'rb').read()\nsize = len(data)"]),
    );
    // dropped at the same moment as another big file: their pieces don't get mixed up
    await page.evaluate((n) => {
      const drop = (name: string, size: number, k: number) => {
        const bytes = new Uint8Array(size);
        for (let i = 0; i < size; i++) bytes[i] = (i * k) % 251;
        const dt = new DataTransfer();
        dt.items.add(new File([bytes], name));
        document.body.dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true }));
      };
      drop('big.bin', n, 7);
      drop('other.bin', 15_000_000, 3);
    }, N);
    const id = await page.evaluate(() => (window as any).__3o.store.getState().doc.cells.at(-1).id);
    // the cell that reads it runs once, when the last piece is in
    await expect.poll(async () => (await results(page))[id]?.display?.text, { timeout: 30_000 }).toBe(`${N}`);
    expect((await results(page))[id].runCount).toBe(2);
    const data = readFileSync(join(t.dir, 'big.bin'));
    expect(data.length).toBe(N);
    expect(data.every((b, i) => b === (i * 7) % 251)).toBe(true);
    await expect.poll(() => (existsSync(join(t.dir, 'other.bin')) ? readFileSync(join(t.dir, 'other.bin')).length : 0)).toBe(15_000_000);
    expect(readFileSync(join(t.dir, 'other.bin')).every((b, i) => b === (i * 3) % 251)).toBe(true);
  } finally {
    await stopThreo(t);
  }
});

test('when the threo command stops, the page says so', async ({ page }) => {
  const t = await startThreo(() => []);
  await page.goto(t.url);
  await ready(page);
  await stopThreo(t);
  await expect(page.getByTestId('kernel-error')).toHaveText('Not connected');
  expect(await page.evaluate(() => (window as any).__3o.store.getState().kernel.error)).toContain('threo command');
});

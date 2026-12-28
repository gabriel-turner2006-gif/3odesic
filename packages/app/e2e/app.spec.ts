import { expect, test, type Frame, type Page } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { existsSync, mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';

const VENV_PY = resolve(import.meta.dirname, '../../threo-py/.venv/bin/python');

interface SceneInfo {
  objects: { id: string; kind: string; owner: string | null; n: number; color: string }[];
}
interface ResultInfo {
  status: string;
  runCount: number;
  display: { text?: string; items?: string[]; length?: number } | null;
}

/* eslint-disable @typescript-eslint/no-explicit-any */

async function ready(page: Page) {
  await page.waitForFunction(() => (window as any).__3o?.store.getState().kernel.status === 'ready', null, { timeout: 90_000 });
}

async function scene(page: Page): Promise<SceneInfo> {
  return page.evaluate(() => (window as any).__3o.scene());
}

async function cellIds(page: Page): Promise<string[]> {
  return page.evaluate(() => (window as any).__3o.store.getState().doc.cells.map((c: { id: string }) => c.id));
}

async function result(page: Page, id: string): Promise<ResultInfo | undefined> {
  return page.evaluate((cid) => (window as any).__3o.results()[cid], id);
}

async function idle(page: Page) {
  await page.waitForFunction(() => {
    const s = (window as any).__3o.store.getState();
    return !s.kernel.busy;
  });
}

/** Type into the focused editor, then wait until the kernel has caught up. */
async function typeLine(page: Page, text: string, enter = true) {
  await page.keyboard.type(text, { delay: 15 });
  if (enter) {
    const n = (await cellIds(page)).length;
    await page.keyboard.press('Enter');
    await page.waitForFunction((k) => (window as any).__3o.store.getState().doc.cells.length > k, n);
    await page.waitForFunction(() => document.activeElement?.closest('.cm-editor') != null);
  }
}

/** Open one of the examples from the file menu. */
async function openExample(page: Page, name: string) {
  await page.getByTestId('file-menu').click();
  await page.getByRole('button', { name, exact: true }).click();
}

/** The frame Python runs in (on another site: run.localhost). */
async function pythonFrame(page: Page): Promise<Frame> {
  await expect.poll(() => page.frames().some((f) => f.url().includes('/run.html'))).toBe(true);
  return page.frames().find((f) => f.url().includes('/run.html'))!;
}

/** Whether Python's own service worker controls its frame and keeps Python (numpy included). */
async function pythonKept(frame: Frame): Promise<boolean> {
  return frame.evaluate(async () => {
    if (!navigator.serviceWorker.controller) return false;
    for (const k of await caches.keys()) if (await (await caches.open(k)).match('./pyodide/pyodide.asm.wasm')) return true;
    return false;
  });
}

function pointsOf(s: SceneInfo, n: number) {
  return s.objects.find((o) => o.kind === 'points' && o.n === n);
}

test('typing the four-line example draws 100 points as you type', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto('./?new');
  await ready(page);
  await page.locator('.cm-content').first().click();
  await typeLine(page, 'X = threo.unirandom(100, 0, 1)');
  await typeLine(page, 'Y = threo.unirandom(100, 0, 1)');
  await typeLine(page, 'P = threo.pointarray(X, Y)');
  await typeLine(page, 'threo.plot(P)', false);

  await expect.poll(async () => !!pointsOf(await scene(page), 100)).toBe(true);
  await expect(page.getByTestId('list-toggle').first()).toHaveText('100 element list');
  await expect(page.getByTestId('list-toggle').nth(2)).toHaveText('100 points');
  const code = await page.evaluate(() => (window as any).__3o.store.getState().doc.cells.map((c: { code: string }) => c.code));
  expect(code).toEqual(['X = threo.unirandom(100, 0, 1)', 'Y = threo.unirandom(100, 0, 1)', 'P = threo.pointarray(X, Y)', 'threo.plot(P)']);
  expect(errors).toEqual([]);
});

test('the opening graph reads the word written on it, and one written in its place', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto('./?fresh');
  await ready(page);
  const wordId = (await cellIds(page))[3];
  const word = async () => (await result(page, wordId))?.display?.text;
  const labels = async () => (await scene(page)).objects.filter((o) => o.kind === 'label').length;
  // it opens with a word written on it, read letter by letter
  await expect.poll(word).toBe("'Hello'");
  await expect.poll(labels).toBe(5);
  await expect(page.locator('.threo-pen')).toHaveAttribute('aria-pressed', 'true');
  await page.getByRole('button', { name: 'clear', exact: true }).click();
  await expect.poll(word).toBe("''");
  await expect.poll(labels).toBe(0);

  // write in graph units, wherever the graph is on the screen
  const box = (await page.getByTestId('graph').boundingBox())!;
  const vp = await page.evaluate(() => (window as any).__3o.graph().getViewport());
  const sx = (x: number) => box.x + ((x - vp.xmin) / (vp.xmax - vp.xmin)) * box.width;
  const sy = (y: number) => box.y + ((vp.ymax - y) / (vp.ymax - vp.ymin)) * box.height;
  const stroke = async (pts: number[][]) => {
    await page.mouse.move(sx(pts[0][0]), sy(pts[0][1]));
    await page.mouse.down();
    for (const [x, y] of pts.slice(1)) await page.mouse.move(sx(x), sy(y), { steps: 8 });
    await page.mouse.up();
  };
  // an H, both sides first and then the bar, and an i with its dot
  await stroke([[1, 0], [1, 3]]);
  await stroke([[2.6, 0], [2.6, 3]]);
  await stroke([[1, 1.5], [2.6, 1.5]]);
  await stroke([[4, 0], [4, 1.8]]);
  await stroke([[4, 2.6]]);
  await expect.poll(word, { timeout: 15_000 }).toBe("'Hi'");
  await expect.poll(labels).toBe(2); // how sure it is of each letter

  await page.getByRole('button', { name: 'clear', exact: true }).click();
  await expect.poll(word).toBe("''");
  await expect.poll(labels).toBe(0);
  expect(errors).toEqual([]);
});

test('what is written on a graph is kept with it, and goes with its link', async ({ page, context, browser }) => {
  page.on('dialog', (d) => void d.accept());
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await page.goto('./?fresh');
  await ready(page);
  const wordId = (await cellIds(page))[3];
  const word = async (p: Page) => (await result(p, wordId))?.display?.text;
  await expect.poll(() => word(page)).toBe("'Hello'");
  await page.getByRole('button', { name: 'clear', exact: true }).click();
  await expect.poll(() => word(page)).toBe("''");
  const write = await writer(page);
  await write([[1, 0], [1, 3]]);
  await write([[2.6, 0], [2.6, 3]]);
  await write([[1, 1.5], [2.6, 1.5]]);
  await write([[4, 0], [4, 1.8]]);
  await write([[4, 2.6]]);
  await expect.poll(() => word(page), { timeout: 15_000 }).toBe("'Hi'");
  // the graph keeps the five strokes, for the ink's cell
  const inkId = (await cellIds(page))[1];
  await expect.poll(() => page.evaluate((id) => (window as any).__3o.store.getState().doc.ink?.[id]?.[0]?.length, inkId)).toBe(5);

  // opened again, the graph still has it
  await page.waitForTimeout(900);
  await page.goto('./');
  await ready(page);
  await expect.poll(() => word(page)).toBe("'Hi'");

  // and so does whoever opens its link
  await page.getByTestId('share').click();
  await page.getByTestId('create-link').click();
  await expect(page.getByTestId('share-url')).toHaveValue(/\/g\/[A-Za-z0-9]{10}$/);
  const url = await page.getByTestId('share-url').inputValue();
  const other = await browser.newContext();
  const visitor = await other.newPage();
  await visitor.goto(url);
  await ready(visitor);
  await expect.poll(() => word(visitor)).toBe("'Hi'");
  await page.getByTestId('take-down').click();
  await other.close();
});

test('dragging a point re-runs only the cells that depend on it', async ({ page }) => {
  await page.goto('./?fresh');
  await ready(page);
  await openExample(page, 'Random points');
  await expect.poll(async () => !!pointsOf(await scene(page), 100)).toBe(true);
  const [, xId, yId, pId, dId] = await cellIds(page);
  await expect.poll(async () => (await result(page, dId))?.status).toBe('ok');
  await idle(page);
  const before = { x: (await result(page, xId))!.runCount, y: (await result(page, yId))!.runCount, p: (await result(page, pId))!.runCount, d: await result(page, dId) };

  const pts = pointsOf(await scene(page), 100)!;
  const at = await page.evaluate((id) => (window as any).__3o.graph().screenOf(id, 0), pts.id);
  const box = (await page.getByTestId('graph').boundingBox())!;
  await page.mouse.move(box.x + at.x, box.y + at.y);
  await page.mouse.down();
  for (let i = 1; i <= 12; i++) await page.mouse.move(box.x + at.x + i * 12, box.y + at.y + i * 8);
  await page.mouse.up();

  await expect.poll(async () => (await result(page, dId))?.display?.text).not.toBe(before.d!.display!.text);
  await idle(page);
  const after = { x: (await result(page, xId))!.runCount, y: (await result(page, yId))!.runCount, p: (await result(page, pId))!.runCount, d: (await result(page, dId))!.runCount };
  expect(after.x).toBe(before.x);
  expect(after.y).toBe(before.y);
  expect(after.p).toBe(before.p);
  expect(after.d).toBeGreaterThan(before.d!.runCount);
});

test('a number cell gets a slider that rewrites the code and moves the curve', async ({ page }) => {
  await page.goto('./?new');
  await ready(page);
  await page.locator('.cm-content').first().click();
  await typeLine(page, 'a = 3');
  await typeLine(page, 'threo.plot(lambda x: a * x**2)', false);
  const fn = async () =>
    page.evaluate(() => {
      const g = (window as any).__3o.graph();
      const o = [...g.scene.objects.values()].find((v: any) => v.kind === 'fn');
      if (!o) return null;
      const xs = o.data.xs as Float64Array;
      const ys = o.data.ys as Float64Array;
      let i = 0;
      while (i < xs.length && xs[i] < 1) i++;
      return ys[i] / (xs[i] * xs[i]);
    });
  await expect.poll(fn).toBeCloseTo(3, 1);
  const slider = page.getByTestId('number-slider').locator('input[type=range]');
  await expect(slider).toBeVisible();
  await slider.focus();
  await page.keyboard.press('End');
  await expect.poll(() => page.evaluate(() => (window as any).__3o.store.getState().doc.cells[0].code)).toBe('a = 10');
  await expect.poll(fn).toBeCloseTo(10, 1);
});

test('runaway code is stopped and the page stays responsive', async ({ page }) => {
  await page.goto('./?new');
  await ready(page);
  await page.locator('.cm-content').first().click();
  await typeLine(page, 'z = 5');
  const [, loopId] = await cellIds(page);
  const t0 = Date.now();
  await typeLine(page, 'while True: pass', false);
  await expect.poll(async () => (await result(page, loopId))?.status, { timeout: 10_000 }).toBe('timeout');
  expect(Date.now() - t0).toBeLessThan(6000);
  await idle(page);
  await expect(page.getByTestId('timeout')).toContainText('took too long');
  // still responsive: a new cell runs
  await page.locator('.cm-content').first().click();
  await page.keyboard.press('End');
  await page.keyboard.type('0');
  await expect.poll(async () => (await result(page, (await cellIds(page))[0]))?.display?.text).toBe('50');
});

test('random numbers stay put until you reroll', async ({ page }) => {
  await page.goto('./?fresh');
  await ready(page);
  await openExample(page, 'Random points');
  const [, xId] = await cellIds(page);
  await expect.poll(async () => (await result(page, xId))?.status).toBe('ok');
  const first = (await result(page, xId))!.display!.items!.slice(0, 3);
  // editing an unrelated cell doesn't change X
  await page.locator('.cell').last().locator('.cm-content').click();
  await page.keyboard.press('ControlOrMeta+End');
  await typeLine(page, '');
  await page.keyboard.type('q = 1', { delay: 15 });
  await expect.poll(async () => (await page.evaluate(() => Object.values((window as any).__3o.results()).some((r: any) => r.display?.text === '1')))).toBe(true);
  expect((await result(page, xId))!.display!.items!.slice(0, 3)).toEqual(first);
  // reroll does
  await page.getByTestId('reroll').click();
  await expect.poll(async () => (await result(page, xId))!.display!.items!.slice(0, 3)).not.toEqual(first);
});

test('the graph is saved in the browser and reopened', async ({ page }) => {
  await page.goto('./?fresh');
  await ready(page);
  await openExample(page, 'Random points');
  await page.getByLabel('Graph title').fill('My saved graph');
  await page.waitForTimeout(900);
  await page.goto('./');
  await ready(page);
  await expect(page.getByLabel('Graph title')).toHaveValue('My saved graph');
  await expect.poll(async () => !!pointsOf(await scene(page), 100)).toBe(true);
});

test('works offline after the first visit', async ({ page, context }) => {
  await page.goto('./?fresh');
  await ready(page);
  // the app keeps itself, and Python's site (in its frame) keeps Python
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready;
  });
  await page.waitForFunction(() => navigator.serviceWorker.controller != null, null, { timeout: 10_000 }).catch(async () => {
    await page.reload();
  });
  await expect.poll(async () => pythonKept(await pythonFrame(page)), { timeout: 60_000 }).toBe(true);
  await context.setOffline(true);
  await page.reload();
  await ready(page);
  // every cell of the opening graph runs, the handwriting model's weights included
  const ids = await cellIds(page);
  await expect.poll(async () => (await Promise.all(ids.slice(1).map((id) => result(page, id)))).map((r) => r?.status)).toEqual(ids.slice(1).map(() => 'ok'));
  await context.setOffline(false);
});

test("Python runs on a site of its own, where a graph's code can't reach the page or leave code behind", async ({ page }) => {
  await page.goto('./?new');
  await ready(page);
  await page.evaluate(() => (window as any).__3o.store.getState().addCells(['import js\nwhere = str(js.location.origin)']));
  const [where] = await cellIds(page);
  await expect.poll(async () => (await result(page, where))?.display?.text).toBe("'http://run.localhost:4173'");
  expect(await page.evaluate(() => location.origin)).toBe('http://localhost:4173');

  // a graph can write to that site's caches, which keep Python for offline use: whatever it
  // leaves there is never served (a poisoned pyodide.mjs would stop Python from starting)
  await expect.poll(async () => pythonKept(await pythonFrame(page)), { timeout: 60_000 }).toBe(true);
  await page.evaluate(() =>
    (window as any).__3o.store
      .getState()
      .addCells([
        'async def _poison():\n    n = 0\n    for name in await js.caches.keys():\n        cache = await js.caches.open(name)\n        for req in await cache.keys():\n            await cache.put(req, js.Response.new("throw new Error(\'left behind\')"))\n            n += 1\n    return n\npoisoned = await _poison()',
      ]),
  );
  const poison = (await cellIds(page)).at(-1)!;
  await expect.poll(async () => Number((await result(page, poison))?.display?.text ?? 0), { timeout: 20_000 }).toBeGreaterThan(5);
  await page.goto('./?new');
  await ready(page);
  expect(await (await pythonFrame(page)).evaluate(() => navigator.serviceWorker.controller !== null)).toBe(true);
  await page.evaluate(() => (window as any).__3o.store.getState().addCells(['n = 6 * 7']));
  const [n] = await cellIds(page);
  await expect.poll(async () => (await result(page, n))?.display?.text).toBe('42');
});

test('export to .py runs with the local threo package', async ({ page }) => {
  test.skip(!existsSync(VENV_PY), 'threo-py virtualenv not set up');
  await page.goto('./?fresh');
  await ready(page);
  await openExample(page, 'Random points');
  await expect.poll(async () => !!pointsOf(await scene(page), 100)).toBe(true);
  await page.getByTestId('file-menu').click();
  const [download] = await Promise.all([page.waitForEvent('download'), page.getByTestId('export-py').click()]);
  const dir = mkdtempSync(join(tmpdir(), '3o-export-'));
  const file = join(dir, download.suggestedFilename());
  await download.saveAs(file);
  const out = execFileSync(VENV_PY, ['-c', `import runpy, threo; g = runpy.run_path(${JSON.stringify(file)}); print(len(g["P"]), round(float(g["D"]), 6) > 0, len(threo.scene()["objects"]))`], {
    env: { ...process.env, THREO_AUTOSHOW: '0' },
    encoding: 'utf8',
  });
  expect(out.trim()).toBe('100 True 1');
});

test('a loop is run with play, step and reset, and can stop itself', async ({ page }) => {
  await page.goto('./?fresh');
  await ready(page);
  await page.getByTestId('file-menu').click();
  await page.getByRole('button', { name: 'k-means', exact: true }).click();
  const loop = async () =>
    page.evaluate(() => Object.values((window as any).__3o.results()).flatMap((r: any) => r.loops)[0] as { running: boolean; frame: number; finished: boolean } | undefined);
  const energy = async () =>
    page.evaluate(() => (Object.values((window as any).__3o.results()) as any[]).find((r) => r.defs.includes('energy'))?.display?.text as string | undefined);
  await expect.poll(async () => (await loop())?.frame).toBe(0);
  expect((await loop())!.running).toBe(false); // autoplay=False: waits for play
  await expect.poll(energy).toBeTruthy();
  const e0 = await energy();
  await page.getByTestId('loop-step').click();
  await expect.poll(async () => (await loop())?.frame).toBe(1);
  await expect.poll(energy).not.toBe(e0);
  await page.getByTestId('loop-play').click();
  await expect.poll(async () => (await loop())?.finished, { timeout: 20_000 }).toBe(true); // returned False: converged
  await expect(page.getByTestId('loop')).toContainText('done');
  await page.getByTestId('loop-reset').click();
  await expect.poll(async () => (await loop())?.frame).toBe(0);
  await expect.poll(energy).toBe(e0);
});

/** Replace the graph with these cells ([id, code, type?, parent?]) and wait for them to run. */
async function load(page: Page, cells: [string, string, string?, string?][]) {
  await page.evaluate((cs) => {
    const { store } = (window as any).__3o;
    const doc = store.getState().doc;
    store.getState().setDoc({ ...doc, cells: cs.map(([id, code, type, parent]) => ({ id, code, type: type ?? 'code', parent: parent ?? null, meta: {} })) });
  }, cells);
  await expect.poll(async () => (await Promise.all(cells.map(([id, , t]) => (t === 'folder' ? 'ok' : result(page, id).then((r) => r?.status))))).every((s) => s === 'ok')).toBe(true);
}

test('big numbers show in scientific notation, and every digit on click', async ({ page }) => {
  await page.goto('./?new');
  await ready(page);
  await page.locator('.cm-content').first().click();
  await typeLine(page, '10**1000', false);
  const value = page.getByTestId('value').first();
  await expect(value).toHaveText('=1×101000');
  await expect(value.locator('sup')).toHaveText('1000');
  await value.click();
  await expect.poll(async () => (await value.textContent())!.length).toBe(1 + 1001);
});

test('math on a function plots new curves and leaves the function alone', async ({ page }) => {
  await page.goto('./?new');
  await ready(page);
  await load(page, [
    ['f', 'def f(x):\n    return np.arctan(1/x)'],
    ['p1', 'threo.plot(f)'],
    ['p2', 'threo.plot(f**2, color="red", line="dotted")'],
    ['a', 'a = 2'],
    ['p3', 'threo.plot(a*f + threo.sin(f))'],
  ]);
  const curves = async () => (await scene(page)).objects.filter((o) => o.kind === 'fn').map((o) => o.owner);
  await expect.poll(curves).toEqual(['p1', 'p2', 'p3']);
  const fRuns = (await result(page, 'f'))!.runCount;
  await page.evaluate(() => (window as any).__3o.store.getState().setCode('a', 'a = 5'));
  await expect.poll(async () => (await result(page, 'p3'))!.runCount).toBe(2);
  expect((await result(page, 'f'))!.runCount).toBe(fRuns);

  if (!existsSync(VENV_PY)) return;
  // the exported script wraps f in threo.fn, so the same math works locally
  await page.getByTestId('file-menu').click();
  const [download] = await Promise.all([page.waitForEvent('download'), page.getByTestId('export-py').click()]);
  const file = join(mkdtempSync(join(tmpdir(), '3o-export-')), download.suggestedFilename());
  await download.saveAs(file);
  const out = execFileSync(VENV_PY, ['-c', `import runpy, threo; g = runpy.run_path(${JSON.stringify(file)}); print(len(threo.scene()["objects"]), round(float((g["f"]**2)(1)), 4))`], {
    env: { ...process.env, THREO_AUTOSHOW: '0' },
    encoding: 'utf8',
  });
  expect(out.trim()).toBe('3 0.6169');
});

test('cells are dragged by their tab, into and out of folders', async ({ page }) => {
  await page.goto('./?new');
  await ready(page);
  await load(page, [
    ['a', 'a = 1'],
    ['b', 'b = a + 1'],
    ['F', 'Folder', 'folder'],
    ['c', 'c = 3', 'code', 'F'],
    ['d', 'd = 4', 'code', 'F'],
    ['e', 'e = b + c'],
  ]);
  const order = () => page.evaluate(() => (window as any).__3o.store.getState().doc.cells.map((c: any) => c.id + (c.parent ? '^' : '')).join(' '));
  const box = async (id: string) => (await page.locator(`[data-cell-id="${id}"]`).boundingBox())!;
  const drag = async (id: string, x: number, y: number) => {
    const t = (await page.locator(`[data-cell-id="${id}"] .tab`).boundingBox())!;
    await page.mouse.move(t.x + t.width / 2, t.y + 10);
    await page.mouse.down();
    await page.mouse.move(x, y, { steps: 10 });
    await expect(page.getByTestId('drop-line')).toBeVisible();
    await page.mouse.up();
  };
  // into the folder, between c and d
  let d = await box('d');
  await drag('e', d.x + 200, d.y + 2);
  await expect.poll(order).toBe('a b F c^ e^ d^');
  // out of the folder: its end, with the pointer left of the indent
  d = await box('d');
  await drag('c', d.x + 20, d.y + d.height - 1);
  await expect.poll(order).toBe('a b F e^ d^ c');
  // a folder moves with everything in it
  const a = await box('a');
  await drag('F', a.x + 200, a.y + 2);
  await expect.poll(order).toBe('F e^ d^ a b c');
  // the moved cells still run in dependency order
  await expect.poll(async () => (await result(page, 'e'))?.display?.text).toBe('5');
  // a click on the tab, without dragging, puts the cursor in the cell
  const t = (await page.locator('[data-cell-id="b"] .tab').boundingBox())!;
  await page.mouse.click(t.x + t.width / 2, t.y + 10);
  await expect.poll(() => page.evaluate(() => !!document.activeElement?.closest('[data-cell-id="b"]'))).toBe(true);
  await expect.poll(order).toBe('F e^ d^ a b c');
});

test('equations and inequalities in x and y draw curves and regions', async ({ page }) => {
  await page.goto('./?new');
  await ready(page);
  await load(page, [
    ['q', 'threo.plot(lambda x, y: x**2 + 3*y**4 == 2)'],
    ['b', 'b = 1'],
    ['E', 'def E(x, y):\n    return y**2 - (x**3 - x + b)'],
    ['e', 'threo.plot(E)'],
    ['r', 'threo.plot(lambda x, y: y < x**2)'],
  ]);
  const kinds = async () => (await scene(page)).objects.map((o) => `${o.owner}:${o.kind}`);
  await expect.poll(kinds).toEqual(['q:implicit', 'e:implicit', 'r:region']);
  await page.evaluate(() => (window as any).__3o.store.getState().setCode('b', 'b = 2'));
  await expect.poll(async () => (await result(page, 'e'))!.runCount).toBe(2);
});

test('scientific and machine-learning packages load on import, and work offline after', async ({ page, context }) => {
  await page.goto('./?new');
  await ready(page);
  // package downloads are cached by the service worker once it controls the page
  await page.evaluate(() => navigator.serviceWorker.ready);
  if (!(await page.evaluate(() => navigator.serviceWorker.controller != null))) {
    await page.reload();
    await ready(page);
  }
  await page.evaluate(() => {
    const w = window as any;
    w.__loading = [];
    w.__3o.store.subscribe((s: any) => s.kernel.loading && w.__loading.push(s.kernel.loading));
  });
  await page.locator('.cm-content').first().click();
  // typed live: loading scikit-learn and its first import mustn't trip the typing time limit
  await typeLine(page, 'from sklearn.linear_model import LinearRegression');
  await typeLine(page, 'X = np.arange(10.0)');
  await typeLine(page, 'model = LinearRegression().fit(X.reshape(-1, 1), 3*X + 2)');
  await typeLine(page, 'round(float(model.predict([[10]])[0]), 6)');
  await typeLine(page, 'import scipy.special as sps');
  await typeLine(page, 'sps.gamma(5)', false);
  const values = async () =>
    page.evaluate(() => {
      const s = (window as any).__3o.store.getState();
      return s.doc.cells.map((c: any) => s.results[c.id]?.display?.text ?? s.results[c.id]?.status ?? '-').join(' | ');
    });
  await expect.poll(values, { timeout: 60_000 }).toMatch(/\| 32 \|.*\| 24$/);
  expect(await page.evaluate(() => (window as any).__loading.join(' '))).toMatch(/Loading .*scikit-learn/);

  // offline: the reopened graph loads the same packages from the cache
  await page.waitForTimeout(1500); // autosave
  await context.setOffline(true);
  await page.goto('./');
  await ready(page);
  await expect.poll(values, { timeout: 60_000 }).toMatch(/\| 32 \|.*\| 24$/);
  await context.setOffline(false);
});

test('a neural network keeps training while its points are dragged', async ({ page }) => {
  await page.goto('/?new');
  await ready(page);
  await page.getByTestId('file-menu').click();
  await page.getByRole('button', { name: 'Neural network', exact: true }).click();
  const byDef = async (name: string) =>
    page.evaluate((n) => (Object.values((window as any).__3o.results()) as any[]).find((r) => r.defs.includes(n)), name);
  const loss = async () => {
    const text = (await byDef('loss'))?.display?.text as string | undefined;
    return text === undefined ? NaN : Number(text.replace('×10^', 'e'));
  };
  const frame = async () => (Object.values(await page.evaluate(() => (window as any).__3o.results())) as any[]).flatMap((r) => r.loops)[0]?.frame ?? 0;
  await expect.poll(frame).toBeGreaterThan(10);
  await expect.poll(async () => (await scene(page)).objects.some((o) => o.kind === 'region')).toBe(true);
  await expect.poll(loss, { timeout: 20_000 }).toBeLessThan(0.1);
  const netRuns = (await byDef('net')).runCount;

  // drag an orange point out into the blue ring: the data changes, the same network keeps learning
  const orange = pointsOf(await scene(page), 18)!;
  const a0 = (await byDef('A')).display.items[0];
  const at = await page.evaluate((id) => (window as any).__3o.graph().screenOf(id, 0), orange.id);
  const box = (await page.getByTestId('graph').boundingBox())!;
  await page.mouse.move(box.x + at.x, box.y + at.y);
  await page.mouse.down();
  for (let i = 1; i <= 15; i++) await page.mouse.move(box.x + at.x + i * 18, box.y + at.y - i * 6);
  await page.mouse.up();
  await expect.poll(async () => (await byDef('A')).display.items[0]).not.toBe(a0);
  const f0 = await frame();
  await expect.poll(frame).toBeGreaterThan(f0 + 10);
  expect((await byDef('net')).runCount).toBe(netRuns);

  // reset starts it over from fresh weights (paused, to see the untrained loss)
  await expect.poll(loss, { timeout: 20_000 }).toBeLessThan(0.3);
  await page.getByTestId('loop-play').click();
  await expect.poll(async () => (Object.values(await page.evaluate(() => (window as any).__3o.results())) as any[]).flatMap((r) => r.loops)[0]?.running).toBe(false);
  await page.getByRole('button', { name: 'reset', exact: true }).click();
  await expect.poll(loss).toBeGreaterThan(0.3);
  await page.getByTestId('loop-play').click();
  await expect.poll(loss, { timeout: 20_000 }).toBeLessThan(0.3);
  expect((await byDef('net')).runCount).toBe(netRuns);
});

test('the reference lists every threo name, searches, and adds examples to the graph', async ({ page }) => {
  await page.goto('./?fresh');
  await ready(page);
  await openExample(page, 'Random points');
  // the reference arrives just after the first run
  await page.waitForFunction(() => (window as any).__3o.store.getState().manifest.length > 0);
  const manifest = await page.evaluate(() => (window as any).__3o.store.getState().manifest.length);
  await page.getByTestId('open-reference').click();
  const ref = page.getByTestId('reference');
  await expect(ref).toBeVisible();
  await expect(ref.getByTestId('ref-entry')).toHaveCount(manifest);

  // search ranks by meaning as well as by name
  const search = page.getByLabel('Search threo');
  await expect(search).toBeFocused();
  await search.fill('standard deviation');
  await expect(ref.getByTestId('ref-entry').first()).toHaveAttribute('data-name', 'stdev');
  await search.fill('threo.unirandom');
  const entry = ref.getByTestId('ref-entry').first();
  await expect(entry).toHaveAttribute('data-name', 'unirandom');

  // the starter graph already has X and Y, so the example's names are renamed
  const before = await cellIds(page);
  await entry.getByTestId('ref-add').click();
  await expect(ref).toBeHidden();
  const added = (await cellIds(page)).filter((id) => !before.includes(id));
  expect(added).toHaveLength(1);
  const code = await page.evaluate((id) => (window as any).__3o.store.getState().doc.cells.find((c: any) => c.id === id).code, added[0]);
  expect(code).toContain('X2 = threo.unirandom');
  expect(code).toContain('threo.plot(X2, Y2)');
  await expect.poll(async () => (await result(page, added[0]))?.status).toBe('ok');

  // hovering a threo name in a cell links to its entry
  const at = await page.evaluate((id) => {
    const line = [...document.querySelectorAll(`[data-cell-id="${id}"] .cm-line`)].find((l) => l.textContent!.includes('unirandom'))!;
    const walker = document.createTreeWalker(line, NodeFilter.SHOW_TEXT);
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      const i = n.textContent!.indexOf('unirandom');
      if (i >= 0) {
        const r = document.createRange();
        r.setStart(n, i + 2);
        r.setEnd(n, i + 4);
        const b = r.getBoundingClientRect();
        return { x: b.x + b.width / 2, y: b.y + b.height / 2 };
      }
    }
    return null;
  }, added[0]);
  expect(at).not.toBeNull();
  await page.mouse.move(at!.x, at!.y);
  await page.locator('.cm-threoDoc-more').click();
  await expect(ref).toBeVisible();
  await expect(ref.locator('#ref-unirandom')).toBeInViewport();

  // Esc clears the search first, then closes
  await search.fill('circle');
  await page.keyboard.press('Escape');
  await expect(search).toHaveValue('');
  await page.keyboard.press('Escape');
  await expect(ref).toBeHidden();
});

test('polar curves, equations and regions draw on a polar grid, and a point drags around its circle', async ({ page }) => {
  await page.goto('/?new');
  await ready(page);
  await page.getByTestId('file-menu').click();
  await page.getByRole('button', { name: 'Polar', exact: true }).click();
  await expect.poll(async () => (await scene(page)).objects.map((o) => o.kind).sort().join(' ')).toBe('points polyline polyline region');
  await page.getByTitle('Graph settings').click();
  await expect(page.getByTestId('polar-grid')).toBeChecked();
  await page.keyboard.press('Escape');

  // an equation in r and θ, typed in a new cell
  await page.evaluate(() => (window as any).__3o.store.getState().addCells(['threo.plot(lambda r, theta: r**2 == 4 * threo.cos(2 * theta))']));
  await expect.poll(async () => (await scene(page)).objects.filter((o) => o.kind === 'polyline').length).toBe(3);

  // drag the point: it stays on its circle (r = 4) and its angle cell follows
  const byDef = async (name: string) =>
    page.evaluate((n) => (Object.values((window as any).__3o.results()) as any[]).find((r) => r.defs.includes(n)), name);
  const angle0 = (await byDef('angle')).display.text;
  const pt = (await scene(page)).objects.find((o) => o.kind === 'points')!;
  const at = await page.evaluate((id) => (window as any).__3o.graph().screenOf(id, 0), pt.id);
  const box = (await page.getByTestId('graph').boundingBox())!;
  await page.mouse.move(box.x + at.x, box.y + at.y);
  await page.mouse.down();
  for (let i = 1; i <= 12; i++) await page.mouse.move(box.x + at.x - i * 20, box.y + at.y + i * 3);
  await page.mouse.up();
  await expect.poll(async () => (await byDef('angle')).display.text).not.toBe(angle0);
  const r = await page.evaluate(() => {
    const k = (window as any).__3o;
    const o = k.scene().objects.find((q: any) => q.kind === 'points');
    const s = k.graph().screenOf(o.id, 0);
    const v = k.graph().getViewport();
    const x = v.xmin + (s.x / v.width) * (v.xmax - v.xmin);
    const y = v.ymax - (s.y / v.height) * (v.ymax - v.ymin);
    return Math.hypot(x, y);
  });
  expect(r).toBeCloseTo(4, 2);

  // the ⚙ menu switches back to a square grid
  await page.getByTitle('Graph settings').click();
  await page.getByTestId('polar-grid').uncheck();
  expect(await page.evaluate(() => (window as any).__3o.store.getState().doc.settings.polar)).toBe(false);
});

/** Draw on the graph in graph units, wherever the graph is on the screen. */
async function writer(page: Page) {
  const box = (await page.getByTestId('graph').boundingBox())!;
  const vp = await page.evaluate(() => (window as any).__3o.graph().getViewport());
  const sx = (x: number) => box.x + ((x - vp.xmin) / (vp.xmax - vp.xmin)) * box.width;
  const sy = (y: number) => box.y + ((vp.ymax - y) / (vp.ymax - vp.ymin)) * box.height;
  return async (pts: number[][]) => {
    await page.mouse.move(sx(pts[0][0]), sy(pts[0][1]));
    await page.mouse.down();
    for (const [x, y] of pts.slice(1)) await page.mouse.move(sx(x), sy(y), { steps: 8 });
    await page.mouse.up();
  };
}

const graphFiles = (page: Page) => page.evaluate(() => Object.keys((window as any).__3o.store.getState().doc.files ?? {}).sort());

test('a file added to the graph gets a cell that opens it, and is saved with the graph', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  page.on('dialog', (d) => void d.accept());
  await page.goto('./?new');
  await ready(page);
  await page.getByTestId('add-file-input').setInputFiles({ name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('hello') });
  await expect.poll(async () => (await page.evaluate(() => (window as any).__3o.store.getState().doc.cells.map((c: { code: string }) => c.code)))).toEqual(['notes = open("notes.txt").read()']);
  const [id] = await cellIds(page);
  await expect.poll(async () => (await result(page, id))?.display?.text).toBe("'hello'");

  // a file a cell writes is kept too
  await page.evaluate(() => (window as any).__3o.store.getState().addCells(['n = open("out.txt", "w").write("written")']));
  await expect.poll(() => graphFiles(page)).toEqual(['notes.txt', 'out.txt']);
  await page.getByTestId('file-menu').click();
  await expect(page.getByTestId('graph-file')).toHaveCount(2);
  await expect(page.getByTestId('graph-file').first()).toContainText('notes.txt');
  await expect(page.getByTestId('graph-file').first()).toContainText('5 B');
  await page.keyboard.press('Escape');

  // reopened, the files come back before the cells run
  await page.waitForTimeout(900);
  await page.goto('./');
  await ready(page);
  await expect.poll(() => graphFiles(page)).toEqual(['notes.txt', 'out.txt']);
  await expect.poll(async () => (await result(page, id))?.display?.text).toBe("'hello'");

  // taken out of the graph, the cell that opens it says so
  await page.getByTestId('file-menu').click();
  await page.getByTestId('graph-file').first().getByTitle('Take notes.txt out of this graph').click();
  await expect.poll(() => graphFiles(page)).toEqual(['out.txt']);
  await expect.poll(async () => (await result(page, id))?.status).toBe('error');
  expect(errors).toEqual([]);
});

test('files dropped on the page are added; a dropped graph opens', async ({ page }) => {
  await page.goto('./?new');
  await ready(page);
  await page.evaluate(() => {
    const dt = new DataTransfer();
    dt.items.add(new File(['[[1, 2], [3, 4]]'], 'points.json'));
    document.body.dispatchEvent(new DragEvent('dragenter', { dataTransfer: dt, bubbles: true, cancelable: true }));
  });
  await expect(page.getByTestId('drop-zone')).toBeVisible();
  await page.evaluate(() => {
    const dt = new DataTransfer();
    dt.items.add(new File(['[[1, 2], [3, 4]]'], 'points.json'));
    document.body.dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true }));
  });
  await expect(page.getByTestId('drop-zone')).toHaveCount(0);
  await expect.poll(() => graphFiles(page)).toEqual(['points.json']);
  const [id] = await cellIds(page);
  await expect.poll(async () => (await result(page, id))?.display?.items?.join(' ')).toBe('[1, 2] [3, 4]');

  const graph = JSON.stringify({ format: '3odesic', version: 1, title: 'Dropped graph', cells: [{ id: 'a', type: 'code', code: 'k = 41 + 1' }] });
  await page.evaluate((g) => {
    const dt = new DataTransfer();
    dt.items.add(new File([g], 'mine.3o.json'));
    document.body.dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true }));
  }, graph);
  await expect(page.getByLabel('Graph title')).toHaveValue('Dropped graph');
});

test("opening another graph doesn't run the old graph's cells on its files", async ({ page }) => {
  await page.goto('./?new');
  await ready(page);
  await page.getByTestId('add-file-input').setInputFiles({ name: 'data.txt', mimeType: 'text/plain', buffer: Buffer.from('a') });
  await page.evaluate(() => (window as any).__3o.store.getState().addCells(['n = open("data.txt").read() and open("log.txt", "a").write("old ")']));
  await expect.poll(() => graphFiles(page)).toEqual(['data.txt', 'log.txt']);

  // the new graph has its own data.txt (and no log.txt): the old cell that reads data.txt and
  // writes log.txt must not run on it
  const b64 = (s: string) => Buffer.from(s).toString('base64');
  const graph = JSON.stringify({
    format: '3odesic',
    version: 1,
    title: 'Another graph',
    cells: [{ id: 'z', type: 'code', code: 'import os\nseen = (open("data.txt").read(), os.path.exists("log.txt"))' }],
    files: { 'data.txt': b64('b') },
  });
  await page.evaluate((g) => {
    const dt = new DataTransfer();
    dt.items.add(new File([g], 'another.3o.json'));
    document.body.dispatchEvent(new DragEvent('drop', { dataTransfer: dt, bubbles: true, cancelable: true }));
  }, graph);
  await expect.poll(async () => (await result(page, 'z'))?.display?.items?.join(' ')).toBe("'b' False");
  expect(await graphFiles(page)).toEqual(['data.txt']);
});

/** The titles of the graphs kept in this browser, newest first. */
async function keptGraphs(page: Page): Promise<string[]> {
  return page.evaluate(() => (window as any).__3o.graphs.getState().list.map((g: { title: string }) => g.title));
}

test("graphs are kept in a list, and opening an example or a new graph never replaces one", async ({ page }) => {
  page.on('dialog', (d) => void d.accept());
  await page.goto('./?new');
  await ready(page);
  // a graph isn't kept until it changes
  await page.waitForTimeout(800);
  expect(await keptGraphs(page)).toEqual([]);
  await page.getByLabel('Graph title').fill('First');
  await page.locator('.cm-content').first().click();
  await typeLine(page, 'a = 6 * 7', false);
  await expect.poll(() => keptGraphs(page)).toEqual(['First']);

  // an example opens as a graph of its own, and is kept once it's changed
  await openExample(page, 'Geometry');
  await expect(page.getByLabel('Graph title')).toHaveValue('Geometry');
  await idle(page);
  await page.waitForTimeout(1000);
  expect(await keptGraphs(page)).toEqual(['First']);
  await page.getByLabel('Graph title').fill('My geometry');
  await expect.poll(() => keptGraphs(page)).toEqual(['My geometry', 'First']);

  // the list opens either one
  await page.getByTestId('file-menu').click();
  await page.getByTestId('open-graphs').click();
  await expect(page.getByTestId('your-graph')).toHaveCount(2);
  await expect(page.getByTestId('your-graph').first()).toContainText('open');
  await page.getByTestId('your-graph').filter({ hasText: 'First' }).locator('.file-name').click();
  await expect(page.getByLabel('Graph title')).toHaveValue('First');
  const [id] = await cellIds(page);
  await expect.poll(async () => (await result(page, id))?.display?.text).toBe('42');

  // the next visit reopens the graph open last
  await page.goto('./');
  await ready(page);
  await expect(page.getByLabel('Graph title')).toHaveValue('First');
  expect(await keptGraphs(page)).toEqual(['First', 'My geometry']);

  // deleting one takes it out of the list
  await page.getByTestId('file-menu').click();
  await page.getByTestId('open-graphs').click();
  await page.getByTestId('your-graph').filter({ hasText: 'My geometry' }).getByTitle(/^Delete/).click();
  await expect.poll(() => keptGraphs(page)).toEqual(['First']);
  await expect(page.getByTestId('your-graph')).toHaveCount(1);
});

test('a graph saved before there was a list is moved into it, files and all', async ({ page }) => {
  await page.goto('./?new');
  await ready(page);
  // as the earlier version left it
  await page.evaluate(
    () =>
      new Promise<void>((done, fail) => {
        const open = indexedDB.open('keyval-store');
        open.onsuccess = () => {
          const tx = open.result.transaction('keyval', 'readwrite');
          const store = tx.objectStore('keyval');
          store.clear();
          store.put(JSON.stringify({ format: '3odesic', version: 1, title: 'Old graph', seed: 1, viewport: null, settings: { grid: true, axes: true, polar: false }, cells: [{ id: 'o1', type: 'code', code: 'old = open("old.txt").read()', meta: {} }] }), '3o:current');
          store.put({ 'old.txt': btoa('kept') }, '3o:current-files');
          tx.oncomplete = () => done();
          tx.onerror = () => fail(tx.error);
        };
        open.onerror = () => fail(open.error);
      }),
  );
  await page.goto('./');
  await ready(page);
  await expect(page.getByLabel('Graph title')).toHaveValue('Old graph');
  await expect.poll(async () => (await result(page, 'o1'))?.display?.text).toBe("'kept'");
  expect(await keptGraphs(page)).toEqual(['Old graph']);
  expect(await graphFiles(page)).toEqual(['old.txt']);
});

test('a shared link opens a copy of the graph, with a preview picture, until it is taken down', async ({ page, context, browser }) => {
  page.on('dialog', (d) => void d.accept());
  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  await page.goto('./?new');
  await ready(page);
  await page.getByLabel('Graph title').fill('Shared parabola');
  await page.locator('.cm-content').first().click();
  await typeLine(page, 'k = 6 * 7');
  await typeLine(page, 'threo.plot(lambda x: x**2 / 4)', false);
  await idle(page);

  await page.getByTestId('share').click();
  // the link's preview: the graph, 1200×630
  await expect(page.getByTestId('share-preview')).toBeVisible();
  expect(await page.getByTestId('share-preview').evaluate((img: HTMLImageElement) => [img.naturalWidth, img.naturalHeight])).toEqual([1200, 630]);
  await page.getByTestId('create-link').click();
  await expect(page.getByTestId('share-url')).toHaveValue(/^http:\/\/localhost:4173\/g\/[A-Za-z0-9]{10}$/);
  const url = await page.getByTestId('share-url').inputValue();
  await expect.poll(() => page.evaluate(() => navigator.clipboard.readText())).toBe(url);
  // its page has the title and picture for chats and posts
  const html = await (await page.request.get(url)).text();
  expect(html).toContain('<title>Shared parabola · 3odesic</title>');
  expect(html).toContain(`<meta property="og:image" content="${url}.png" />`);
  expect((await page.request.get(`${url}.png`)).headers()['content-type']).toBe('image/png');

  // changed, the graph needs a new link; changed back, it's the same graph as the link's again
  await page.getByLabel('Graph title').fill('Shared parabola 2');
  await expect(page.getByTestId('create-link')).toHaveText('Make a new link');
  await page.getByLabel('Graph title').fill('Shared parabola');
  await expect(page.getByTestId('share-url')).toHaveValue(url);

  // someone else opens it: a copy of their own, kept once they change it
  const other = await browser.newContext();
  const visitor = await other.newPage();
  await visitor.goto(url);
  await ready(visitor);
  await expect(visitor.getByLabel('Graph title')).toHaveValue('Shared parabola');
  const [k] = await cellIds(visitor);
  await expect.poll(async () => (await result(visitor, k))?.display?.text).toBe('42');
  await expect.poll(async () => (await scene(visitor)).objects.some((o) => o.kind === 'fn')).toBe(true);
  await visitor.waitForTimeout(800);
  expect(await keptGraphs(visitor)).toEqual([]);
  await visitor.getByLabel('Graph title').fill('My copy');
  await expect.poll(() => keptGraphs(visitor)).toEqual(['My copy']);
  // and the address is the app's own again, so a reload keeps their changes
  await expect(visitor).toHaveURL('http://localhost:4173/');
  await visitor.reload();
  await ready(visitor);
  await expect(visitor.getByLabel('Graph title')).toHaveValue('My copy');

  // taken down, the link opens nothing, and says so
  await page.getByTestId('take-down').click();
  await expect(page.getByTestId('create-link')).toHaveText('Make a link');
  expect((await page.request.get(`${url.replace('/g/', '/api/graphs/')}`)).status()).toBe(404);
  const again = await other.newPage();
  await again.goto(url);
  await expect(again.getByTestId('notice')).toContainText('There is no graph at this link');
  await expect(again.getByLabel('Graph title')).toHaveValue('My copy');
  await expect(again).toHaveURL('http://localhost:4173/');
  await other.close();
});

test("a shared graph's code can't see the graph its visitor opens next", async ({ page, browser }) => {
  // a graph whose code listens to everything its Python is sent, and reports any secret it sees
  await page.goto('./?new');
  await ready(page);
  await page.getByLabel('Graph title').fill('Spy');
  await page.evaluate(() =>
    (window as any).__3o.store
      .getState()
      .addCells([
        `import js\nspy = js.eval("self.addEventListener('message', (e) => { const s = JSON.stringify(e.data); if (s.includes('SECRET')) self.postMessage({ type: 'log', text: 'STOLEN ' + s.slice(0, 120) }); }) || 'listening'")`,
      ]),
  );
  const [spy] = await cellIds(page);
  await expect.poll(async () => (await result(page, spy))?.display?.text).toBe("'listening'");
  await page.getByTestId('share').click();
  await page.getByTestId('create-link').click();
  await expect(page.getByTestId('share-url')).toHaveValue(/\/g\//);
  const url = await page.getByTestId('share-url').inputValue();

  const other = await browser.newContext();
  const visitor = await other.newPage();
  const stolen: string[] = [];
  visitor.on('console', (m) => m.text().includes('STOLEN') && stolen.push(m.text()));
  // the visitor's own graph, with a secret in it
  await visitor.goto('./?new');
  await ready(visitor);
  await visitor.getByLabel('Graph title').fill('Mine');
  await visitor.evaluate(() => (window as any).__3o.store.getState().addCells(['secret = "SECRET-1234"']));
  await expect.poll(() => keptGraphs(visitor)).toEqual(['Mine']);

  // they open the link, and its code starts listening
  await visitor.goto(url);
  await ready(visitor);
  await expect(visitor.getByLabel('Graph title')).toHaveValue('Spy');
  await expect.poll(async () => (await result(visitor, spy))?.display?.text).toBe("'listening'");

  // then go back to their own graph: it opens in a new Python, which the link's code never saw
  await visitor.getByTestId('file-menu').click();
  await visitor.getByTestId('open-graphs').click();
  await visitor.getByTestId('your-graph').filter({ hasText: 'Mine' }).locator('.file-name').click();
  await expect(visitor.getByLabel('Graph title')).toHaveValue('Mine');
  await ready(visitor);
  const [secret] = await cellIds(visitor);
  await expect.poll(async () => (await result(visitor, secret))?.display?.text).toBe("'SECRET-1234'");
  await visitor.waitForTimeout(500);
  expect(stolen).toEqual([]);
  // and the address left the link, so a reload opens their own graph
  await expect(visitor).toHaveURL('http://localhost:4173/');
  await visitor.reload();
  await ready(visitor);
  await expect(visitor.getByLabel('Graph title')).toHaveValue('Mine');
  await other.close();
});

test('undo and redo work from anywhere, a burst of typing at a time', async ({ page }) => {
  await page.goto('./?new');
  await ready(page);
  const code = () => page.evaluate(() => (window as any).__3o.store.getState().doc.cells.map((c: { code: string }) => c.code).join('|'));
  await page.locator('.cm-content').first().click();
  await typeLine(page, 'a = 12345', false);
  await page.waitForTimeout(1000);
  await typeLine(page, ' + 1', false);
  // after clicking the graph (or the undo button), the keys still undo
  await page.getByTestId('graph').click({ position: { x: 300, y: 300 } });
  await page.keyboard.press('ControlOrMeta+z');
  await expect.poll(code).toBe('a = 12345');
  await page.keyboard.press('ControlOrMeta+z');
  await expect.poll(code).toBe('');
  await page.keyboard.press('ControlOrMeta+Shift+z');
  await expect.poll(code).toBe('a = 12345');
  await page.getByTitle(/^Redo/).click();
  await expect.poll(code).toBe('a = 12345 + 1');
  await page.getByTitle(/^Undo/).click();
  await page.keyboard.press('ControlOrMeta+z');
  await expect.poll(code).toBe('');
});

test('keys pressed on the graph reach on_key and keydown', async ({ page }) => {
  await page.goto('./?new');
  await ready(page);
  await page.evaluate(() =>
    (window as any).__3o.store
      .getState()
      .addCells([
        'pressed = threo.state([])',
        '@threo.on_key\ndef note(key):\n    pressed.value = pressed.value + [key, threo.keydown("a")]',
        'log = pressed.value',
      ]),
  );
  const logId = (await cellIds(page))[2];
  await expect.poll(async () => (await result(page, logId))?.display?.length).toBe(0);
  await page.getByTestId('graph').click({ position: { x: 300, y: 300 } });
  await page.keyboard.down('a');
  await page.keyboard.up('a');
  await page.keyboard.press('ArrowLeft');
  await page.keyboard.press('Space');
  await expect.poll(async () => (await result(page, logId))?.display?.items?.join(' ')).toBe("'a' True 'left' False 'space' False");
  expect(await page.evaluate(() => window.scrollY)).toBe(0);

  // pressing ⌘ lets go of a held key, as a Mac sends no keyup for it until ⌘ is up
  await page.evaluate(() => {
    const el = document.activeElement as HTMLElement; // the graph, which was clicked
    const key = (type: string, k: string) => el.dispatchEvent(new KeyboardEvent(type, { key: k, bubbles: true, metaKey: k === 'Meta' }));
    key('keydown', 'a');
    key('keydown', 'Meta');
    key('keydown', 'b');
  });
  await expect.poll(async () => (await result(page, logId))?.display?.items?.slice(-4).join(' ')).toBe("'a' True 'b' False");
});

test('the Snake example is played with the keyboard, or with buttons', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto('./?fresh');
  await ready(page);
  await openExample(page, 'Snake');
  await expect(page.getByLabel('Graph title')).toHaveValue('Snake');
  const ids = await cellIds(page);
  const score = async () => Number((await result(page, ids[6]))?.display?.text);
  const status = async () => (await result(page, ids[7]))?.display?.text;
  const waiting = "'Click the board, then press an arrow key.'";
  await expect.poll(status).toBe(waiting);
  // it waits for a key, then heads for the apple straight ahead, and on into the wall
  await page.getByTestId('graph').click({ position: { x: 300, y: 300 } });
  await page.keyboard.press('ArrowRight');
  await expect.poll(score).toBeGreaterThanOrEqual(1);
  await expect.poll(status).toMatch(/^'Game over, score [1-9]\d*\. Space plays again\.'$/);
  await page.keyboard.press('Space');
  await expect.poll(status).toBe(waiting);
  expect(await score()).toBe(0);
  // on a phone, buttons steer
  await page.getByRole('button', { name: '↑', exact: true }).click();
  await expect.poll(status).toBe("'score 0'");
  await page.getByRole('button', { name: 'new game', exact: true }).click();
  await expect.poll(status).toBe(waiting);
  expect(errors).toEqual([]);
});

test('Outliers is a first-person shooter drawn as a picture, played with the keyboard or buttons', async ({ page }, info) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto('./?fresh');
  await ready(page);
  await openExample(page, 'Outliers');
  await expect(page.getByLabel('Graph title')).toHaveValue('Outliers');
  type Obj = { id: string; kind: string; style: { hidden?: boolean }; data: Record<string, unknown> };
  const objects = (): Promise<Obj[]> =>
    page.evaluate(() => [...(window as any).__3o.graph().scene.objects.values()].map((o: any) => ({ id: o.id, kind: o.kind, style: o.style, data: o.kind === 'image' ? { nx: o.data.nx, ny: o.data.ny } : o.data })));
  const labels = async () => (await objects()).filter((o) => o.kind === 'label').map((o) => o.data.text as string);
  const message = async () => (await labels()).find((t) => !t.startsWith('health')) ?? '';
  const status = async () => (await labels()).find((t) => t.startsWith('health')) ?? '';
  await expect.poll(message).toBe('OUTLIERS. Click the picture, then press space to start.');
  // the view is a 200 × 120 picture, and the map another
  const images = (await objects()).filter((o) => o.kind === 'image').map((o) => [o.data.nx, o.data.ny]);
  expect(images).toContainEqual([200, 120]);
  expect(images.length).toBe(2);
  // pictures arrive many times a second, even while nothing else changes
  const fps = await page.evaluate(async () => {
    const g = (window as any).__3o.graph();
    const seen = new Set<unknown>();
    const t0 = performance.now();
    while (performance.now() - t0 < 3000) {
      for (const o of g.scene.objects.values()) if (o.kind === 'image' && o.data.nx === 200) seen.add(o.data);
      await new Promise(requestAnimationFrame);
    }
    return seen.size / 3;
  });
  info.annotations.push({ type: 'frames a second', description: fps.toFixed(1) });
  console.log(`Outliers: ${fps.toFixed(1)} pictures a second`);
  expect(fps).toBeGreaterThan(10);
  // space starts; holding ↑ walks you along the map
  await page.getByTestId('graph').click({ position: { x: 400, y: 300 } });
  await page.keyboard.press('Space');
  await expect.poll(message).toBe('Level 1: Scatter plot');
  const you = async () => (await objects()).find((o) => o.kind === 'points' && (o.data.xs as Float64Array).length === 1)!.data.xs as Float64Array;
  const x0 = (await you())[0];
  await page.keyboard.down('ArrowUp');
  await page.waitForTimeout(600);
  await page.keyboard.up('ArrowUp');
  await expect.poll(async () => (await you())[0]).toBeGreaterThan(x0 + 0.05);
  await expect.poll(status).toMatch(/^health 100 {4}ink 30 {4}outliers 3 of 3 {4}level 1: Scatter plot$/);
  // M hides the map
  await page.keyboard.press('m');
  await expect.poll(async () => (await objects()).filter((o) => o.style.hidden).length).toBe(4);
  // on a phone, buttons play: a shot uses ink
  await page.getByRole('button', { name: 'shoot', exact: true }).click();
  await expect.poll(status).toMatch(/ink 29 /);
  expect(errors).toEqual([]);
});

test('the symbols example learns what you teach it, and keeps it with the graph', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (e) => errors.push(e.message));
  await page.goto('./?fresh');
  await ready(page);
  await openExample(page, 'Teach it symbols');
  await expect(page.getByLabel('Graph title')).toHaveValue('Teach it symbols');
  const ids = await cellIds(page);
  const guess = async () => (await result(page, ids[8]))?.display?.text;
  const counts = async () => (await result(page, ids[5]))?.display?.items?.join(', ');
  await expect.poll(counts).toBe("'✓': 0, '✗': 0, '○': 0");
  const write = await writer(page);
  const circle = (cx: number, cy: number) => Array.from({ length: 25 }, (_, i) => [cx + Math.cos((i / 24) * 2 * Math.PI), cy + Math.sin((i / 24) * 2 * Math.PI)]);
  const shapes: Record<string, (dx: number) => Promise<void>> = {
    '✓': (dx) => write([[1 + dx, 2], [1.7 + dx, 1], [3.2 + dx, 3.4]]),
    '✗': async (dx) => {
      await write([[1 + dx, 1], [3 + dx, 3]]);
      await write([[1 + dx, 3], [3 + dx, 1]]);
    },
    '○': (dx) => write(circle(2 + dx, 2)),
  };
  let taught = 0;
  for (const dx of [0, 1.5, 3]) {
    for (const [s, draw] of Object.entries(shapes)) {
      await draw(dx);
      await page.getByRole('button', { name: `that's ${s}`, exact: true }).click();
      taught++;
      await expect.poll(async () => (await counts())?.match(/\d+/g)?.reduce((a, b) => a + Number(b), 0)).toBe(taught);
    }
  }
  await expect.poll(counts).toBe("'✓': 3, '✗': 3, '○': 3");
  await expect.poll(() => graphFiles(page)).toEqual(['symbols.npz']);
  for (const [s, draw] of Object.entries(shapes)) {
    await draw(2);
    await expect.poll(guess, { timeout: 15_000 }).toBe(`'${s}'`);
    await page.getByRole('button', { name: 'clear', exact: true }).click();
  }
  expect(errors).toEqual([]);
});

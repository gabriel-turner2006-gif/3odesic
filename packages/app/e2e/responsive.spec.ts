import { devices, expect, test, type Page } from '@playwright/test';

/* eslint-disable @typescript-eslint/no-explicit-any */

/** A Playwright device, run in Chromium (the WebKit build isn't installed). */
function device(name: string) {
  const { defaultBrowserType: _, ...d } = devices[name];
  return d;
}

async function ready(page: Page) {
  await page.waitForFunction(() => (window as any).__3o?.store.getState().kernel.status === 'ready', null, { timeout: 90_000 });
}

async function box(page: Page, selector: string) {
  const b = await page.locator(selector).first().boundingBox();
  if (!b) throw new Error(`${selector} is not visible`);
  return b;
}

async function cellIds(page: Page): Promise<string[]> {
  return page.evaluate(() => (window as any).__3o.store.getState().doc.cells.map((c: { id: string }) => c.id));
}

/** Nothing sticks out sideways, so the browser never zooms the page out to fit it. */
async function fitsWidth(page: Page, width: number) {
  const m = await page.evaluate(() => ({
    w: innerWidth,
    scroll: document.documentElement.scrollWidth,
    // the right edge of every visible control in the top bar
    right: Math.max(...[...document.querySelectorAll('.topbar button, .topbar input')].map((e) => e.getBoundingClientRect().right)),
  }));
  expect(m.w).toBe(width);
  expect(m.scroll).toBeLessThanOrEqual(m.w);
  expect(m.right).toBeLessThanOrEqual(width + 0.5);
}

test.describe('phone', () => {
  test.use(device('iPhone 15'));

  test('fits the screen, with the graph above the cells and the tools in their toolbar', async ({ page }) => {
    await page.goto('./?fresh');
    await ready(page);
    await fitsWidth(page, 393);
    const graph = await box(page, '[data-testid="graph"]');
    const panel = await box(page, '[data-testid="panel"]');
    expect(graph.y + graph.height).toBeLessThanOrEqual(panel.y + 1);
    expect(graph.width).toBe(393);
    for (const id of ['add-cell', 'reroll', 'toggle-cells', 'open-reference', 'file-menu']) await expect(page.getByTestId(id)).toBeInViewport();
    await expect(page.locator('.topbar .tools')).toHaveCount(0);
  });

  test('dragging the cells toolbar resizes the graph, and the cells can be hidden', async ({ page }) => {
    await page.goto('./?fresh');
    await ready(page);
    const before = (await box(page, '[data-testid="graph"]')).height;
    const grip = await box(page, '.grabber');
    await page.mouse.move(grip.x + grip.width / 2, grip.y + 2);
    await page.mouse.down();
    await page.mouse.move(grip.x + grip.width / 2, grip.y + 82, { steps: 6 });
    await page.mouse.up();
    expect(Math.abs((await box(page, '[data-testid="graph"]')).height - (before + 80))).toBeLessThan(6);

    await page.getByTestId('toggle-cells').click();
    await expect(page.getByTestId('cells')).toBeHidden();
    await expect(page.getByTestId('cell-toolbar')).toBeInViewport();
    expect((await box(page, '[data-testid="graph"]')).height).toBeGreaterThan(450);
    await page.getByTestId('toggle-cells').click();
    await expect(page.getByTestId('cells')).toBeVisible();
  });

  test('the key bar types the Python symbols a phone keyboard hides', async ({ page }) => {
    await page.goto('./?new');
    await ready(page);
    await expect(page.getByTestId('keybar')).toHaveCount(0);
    await page.locator('.cm-content').first().tap();
    await expect(page.getByTestId('keybar')).toBeVisible();
    await page.keyboard.type('x = ');
    await page.getByRole('button', { name: 'threo.', exact: true }).tap();
    await page.keyboard.type('sqrt');
    await page.locator('.keybar .key', { hasText: /^\($/ }).tap();
    await page.keyboard.type('2');
    await expect.poll(() => page.evaluate(() => (window as any).__3o.store.getState().doc.cells[0].code)).toBe('x = threo.sqrt(2)');
    // the editor kept focus throughout, so the keyboard stayed up
    expect(await page.evaluate(() => !!document.activeElement?.closest('.cm-editor'))).toBe(true);
    await page.getByTitle('Hide the keyboard').tap();
    await expect(page.getByTestId('keybar')).toHaveCount(0);
  });

  test('a swipe on a cell tab scrolls the list; press and hold moves the cell', async ({ page }) => {
    await page.goto('./?fresh');
    await ready(page);
    const cdp = await page.context().newCDPSession(page);
    const touch = (type: 'touchStart' | 'touchMove' | 'touchEnd', x = 0, y = 0) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' ? [] : [{ x, y }] });
    const order = await cellIds(page);
    const tabs = page.getByTestId('cell-tab');

    // a quick swipe up on the first tab scrolls the cells
    const t0 = (await tabs.nth(0).boundingBox())!;
    const x = t0.x + t0.width / 2;
    await touch('touchStart', x, t0.y + 40);
    for (let i = 1; i <= 8; i++) await touch('touchMove', x, t0.y + 40 - i * 20);
    await touch('touchEnd');
    await expect.poll(() => page.getByTestId('cells').evaluate((el) => el.scrollTop)).toBeGreaterThan(40);
    expect(await cellIds(page)).toEqual(order);

    // press and hold the second cell's tab, then drag it above the first
    await page.waitForTimeout(1000); // let the swipe's momentum die down
    await page.getByTestId('cells').evaluate((el) => (el.scrollTop = 0));
    await page.waitForTimeout(100);
    const t1 = (await tabs.nth(1).boundingBox())!;
    const first = (await tabs.nth(0).boundingBox())!;
    await touch('touchStart', x, t1.y + 10);
    await page.waitForTimeout(500);
    const toY = first.y + 6;
    for (let i = 1; i <= 8; i++) await touch('touchMove', x, t1.y + 10 + ((toY - t1.y - 10) * i) / 8);
    await touch('touchEnd');
    await expect.poll(() => cellIds(page)).toEqual([order[1], order[0], ...order.slice(2)]);
  });

  test('a finger writes on the opening graph, and two fingers move it', async ({ page }) => {
    await page.goto('./?fresh');
    await ready(page);
    const cdp = await page.context().newCDPSession(page);
    const touch = (type: 'touchStart' | 'touchMove' | 'touchEnd', touchPoints: { x: number; y: number }[] = []) =>
      cdp.send('Input.dispatchTouchEvent', { type, touchPoints });
    const lettersId = (await cellIds(page))[4];
    const letters = () => page.evaluate((id) => (window as any).__3o.results()[id]?.display?.length as number | undefined, lettersId);
    const view = () => page.evaluate(() => (window as any).__3o.graph().getViewport() as { xmin: number; ymin: number });
    await expect.poll(letters).toBe(5); // the word it opens with
    await page.getByRole('button', { name: 'clear', exact: true }).tap();
    await expect.poll(letters).toBe(0);
    const g = await box(page, '[data-testid="graph"]');
    const x = g.x + g.width * 0.4;
    const y = g.y + g.height * 0.3;
    const before = await view();

    // one finger writes
    await touch('touchStart', [{ x, y }]);
    for (let i = 1; i <= 10; i++) await touch('touchMove', [{ x, y: y + i * 8 }]);
    await touch('touchEnd');
    await expect.poll(letters).toBe(1);
    expect(await view()).toEqual(before);

    // two fingers move the graph, and write nothing
    await touch('touchStart', [{ x: x - 40, y }, { x: x + 40, y }]);
    for (let i = 1; i <= 8; i++) await touch('touchMove', [{ x: x - 40 + i * 10, y }, { x: x + 40 + i * 10, y }]);
    await touch('touchEnd');
    expect((await view()).xmin).toBeLessThan(before.xmin - 0.5);
    await page.waitForTimeout(500);
    expect(await letters()).toBe(1);
  });

  test('the reference fits the screen and closes', async ({ page }) => {
    await page.goto('./?fresh');
    await ready(page);
    await page.getByTestId('open-reference').tap();
    await expect(page.getByTestId('ref-entry').first()).toBeVisible();
    await fitsWidth(page, 393);
    const close = page.getByTitle('Close (Esc)');
    await expect(close).toBeInViewport();
    expect(await page.locator('.ref-main').evaluate((el) => el.scrollWidth <= el.clientWidth)).toBe(true);
    await close.tap();
    await expect(page.getByTestId('reference')).toHaveCount(0);
  });
});

test.describe('phone in landscape', () => {
  test.use(device('iPhone 15 landscape'));

  test('cells and graph side by side, under a slimmer top bar', async ({ page }) => {
    await page.goto('./?fresh');
    await ready(page);
    const w = await page.evaluate(() => innerWidth);
    await fitsWidth(page, w);
    const panel = await box(page, '[data-testid="panel"]');
    const graph = await box(page, '[data-testid="graph"]');
    expect(panel.x + panel.width).toBeLessThan(graph.x + 1);
    expect(panel.width).toBeGreaterThanOrEqual(280);
    expect(graph.width).toBeGreaterThan(w * 0.5);
    expect((await box(page, '.topbar')).height).toBe(40);
  });
});

test.describe('tablet', () => {
  test.use(device('iPad Mini'));

  test('cells and graph side by side, the graph keeping most of the width', async ({ page }) => {
    await page.goto('./?fresh');
    await ready(page);
    await fitsWidth(page, 768);
    const panel = await box(page, '[data-testid="panel"]');
    const graph = await box(page, '[data-testid="graph"]');
    expect(Math.abs(panel.width - 768 * 0.46)).toBeLessThan(2);
    expect(graph.width).toBeGreaterThan(400);
    await expect(page.locator('.topbar .tools')).toBeVisible();
  });
});

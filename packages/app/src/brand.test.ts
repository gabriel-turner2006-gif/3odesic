import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

const root = resolve(import.meta.dirname, '../../..');
const read = (p: string) => readFileSync(resolve(root, p));

// The app's icons are copies of brand/ (public files can't point outside the app).
// Type-checked with tsconfig.node.json, since it reads files.
describe('brand assets', () => {
  it.each([
    ['packages/app/public/favicon.svg', 'brand/mark.svg'],
    ['packages/app/public/icon.svg', 'brand/icon.svg'],
    ['packages/app/public/favicon.ico', 'brand/png/favicon.ico'],
    ['packages/app/public/apple-touch-icon.png', 'brand/png/apple-touch-icon.png'],
    ['packages/app/public/icon-192.png', 'brand/png/icon-192.png'],
    ['packages/app/public/icon-512.png', 'brand/png/icon-512.png'],
    ['packages/app/public/icon-maskable-512.png', 'brand/png/icon-maskable-512.png'],
  ])('%s matches %s', (copy, source) => {
    expect(read(copy).equals(read(source))).toBe(true);
  });

  it('the manifest lists every icon', () => {
    const manifest = JSON.parse(read('packages/app/public/manifest.webmanifest').toString());
    for (const icon of manifest.icons) expect(() => read('packages/app/public/' + icon.src)).not.toThrow();
    expect(manifest.icons.some((i: { purpose: string }) => i.purpose === 'maskable')).toBe(true);
  });
});

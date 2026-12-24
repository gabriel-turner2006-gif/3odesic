// Copy the standalone renderer bundle into the threo Python package so `threo.show()` works
// offline, with no Node at runtime.
import { copyFileSync, mkdirSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const src = resolve(here, '../dist/threo-renderer.iife.js');
const dest = resolve(here, '../../threo-py/src/threo/_static/renderer.js');
mkdirSync(dirname(dest), { recursive: true });
copyFileSync(src, dest);
console.log(`copied renderer bundle -> ${dest}`);

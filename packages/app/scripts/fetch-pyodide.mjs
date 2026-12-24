// Vendors the Python runtime into public/pyodide so 3odesic runs offline:
//   * Pyodide core files come from the `pyodide` npm package;
//   * numpy (and anything it depends on) is downloaded once from the Pyodide CDN and checked
//     against the sha256 in pyodide-lock.json.
// Usage: node scripts/fetch-pyodide.mjs [--if-missing]
import { createHash } from 'node:crypto';
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const PACKAGES = ['numpy'];
const CORE = ['pyodide.mjs', 'pyodide.asm.mjs', 'pyodide.asm.wasm', 'python_stdlib.zip', 'pyodide-lock.json'];

const here = dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const pkgDir = dirname(require.resolve('pyodide/package.json'));
const { version } = JSON.parse(readFileSync(join(pkgDir, 'package.json'), 'utf8'));
const out = resolve(here, '../public/pyodide');
const stamp = join(out, '.version');

if (process.argv.includes('--if-missing') && existsSync(stamp) && readFileSync(stamp, 'utf8').trim() === version) {
  process.exit(0);
}

mkdirSync(out, { recursive: true });
for (const f of CORE) copyFileSync(join(pkgDir, f), join(out, f));

const lock = JSON.parse(readFileSync(join(pkgDir, 'pyodide-lock.json'), 'utf8'));
const wanted = new Set();
const visit = (name) => {
  const key = name.toLowerCase();
  if (wanted.has(key)) return;
  const entry = lock.packages[key];
  if (!entry) throw new Error(`package ${name} is not in pyodide-lock.json`);
  wanted.add(key);
  for (const d of entry.depends ?? []) visit(d);
};
PACKAGES.forEach(visit);

const cdn = `https://cdn.jsdelivr.net/pyodide/v${version}/full/`;
for (const key of wanted) {
  const { file_name: file, sha256 } = lock.packages[key];
  const dest = join(out, file);
  if (existsSync(dest) && hash(readFileSync(dest)) === sha256) continue;
  process.stdout.write(`downloading ${file} … `);
  const res = await fetch(cdn + file);
  if (!res.ok) throw new Error(`${res.status} fetching ${cdn + file}`);
  const buf = Buffer.from(await res.arrayBuffer());
  if (hash(buf) !== sha256) throw new Error(`checksum mismatch for ${file}`);
  writeFileSync(dest, buf);
  console.log(`${(buf.length / 1e6).toFixed(1)} MB`);
}
writeFileSync(stamp, version);
console.log(`pyodide ${version} + ${[...wanted].join(', ')} ready in public/pyodide`);

function hash(buf) {
  return createHash('sha256').update(buf).digest('hex');
}

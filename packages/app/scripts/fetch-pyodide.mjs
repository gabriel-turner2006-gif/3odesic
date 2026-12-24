// Vendors the Python runtime into public/pyodide so 3odesic runs offline:
//   * Pyodide core files come from the `pyodide` npm package;
//   * BOOT packages (numpy) load with the app and are precached by the service worker;
//   * BUNDLED packages (the scientific / machine-learning set) are served by 3odesic too, but
//     only downloaded by a browser the first time a cell imports them (then cached offline);
//   * every other package in the Pyodide distribution still works: the lockfile written here
//     points it at the official Pyodide CDN (online only, checked against its sha256).
// Packages are downloaded once from the Pyodide CDN and checked against pyodide-lock.json.
// Usage: node scripts/fetch-pyodide.mjs [--if-missing]
import { createHash } from 'node:crypto';
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

/** Loaded at startup. */
const BOOT = ['numpy'];
/** Served by 3odesic, loaded when a cell imports them. Keep README "Packages" in step. */
const BUNDLED = [
  // science
  'scipy', 'sympy', 'pandas', 'statsmodels', 'networkx', 'matplotlib', 'shapely',
  // machine learning
  'scikit-learn', 'xgboost', 'lightgbm',
  // images
  'scikit-image', 'pillow',
];
const CORE = ['pyodide.mjs', 'pyodide.asm.mjs', 'pyodide.asm.wasm', 'python_stdlib.zip'];

const here = dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);
const pkgDir = dirname(require.resolve('pyodide/package.json'));
const { version } = JSON.parse(readFileSync(join(pkgDir, 'package.json'), 'utf8'));
const out = resolve(here, '../public/pyodide');
const stamp = join(out, '.version');
const stampText = `${version} ${[...BOOT, ...BUNDLED].join(',')}`;

if (process.argv.includes('--if-missing') && existsSync(stamp) && readFileSync(stamp, 'utf8').trim() === stampText) {
  process.exit(0);
}

mkdirSync(out, { recursive: true });
for (const f of CORE) copyFileSync(join(pkgDir, f), join(out, f));

const lock = JSON.parse(readFileSync(join(pkgDir, 'pyodide-lock.json'), 'utf8'));
/** PEP 503 names, as the lockfile keys them (`lazy_loader` -> `lazy-loader`). */
const norm = (name) => name.toLowerCase().replace(/[-_.]+/g, '-');
const closure = (names) => {
  const seen = new Set();
  const visit = (name) => {
    const key = norm(name);
    if (seen.has(key)) return;
    if (!lock.packages[key]) throw new Error(`package ${name} is not in pyodide-lock.json`);
    seen.add(key);
    for (const d of lock.packages[key].depends ?? []) visit(d);
  };
  names.forEach(visit);
  return seen;
};
const boot = closure(BOOT);
const vendored = new Set([...boot, ...closure(BUNDLED)]);

const cdn = `https://cdn.jsdelivr.net/pyodide/v${version}/full/`;
let total = 0;
for (const key of vendored) {
  const { file_name: file, sha256 } = lock.packages[key];
  const dest = join(out, file);
  if (existsSync(dest) && hash(readFileSync(dest)) === sha256) {
    total += readFileSync(dest).length;
    continue;
  }
  process.stdout.write(`downloading ${file} … `);
  const res = await fetch(cdn + file);
  if (!res.ok) throw new Error(`${res.status} fetching ${cdn + file}`);
  const buf = Buffer.from(await res.arrayBuffer());
  if (hash(buf) !== sha256) throw new Error(`checksum mismatch for ${file}`);
  writeFileSync(dest, buf);
  total += buf.length;
  console.log(`${(buf.length / 1e6).toFixed(1)} MB`);
}

// Our lockfile: vendored packages load from here, the rest from the CDN (absolute URLs).
for (const [key, entry] of Object.entries(lock.packages)) {
  if (!vendored.has(key)) entry.file_name = cdn + entry.file_name;
}
writeFileSync(join(out, 'pyodide-lock.json'), JSON.stringify(lock));
// What the service worker precaches: the runtime and the boot packages. Bundled packages
// are cached the first time they are used.
const precache = [...CORE, 'pyodide-lock.json', ...[...boot].map((k) => lock.packages[k].file_name)];
writeFileSync(join(out, '.boot.json'), JSON.stringify(precache));
writeFileSync(stamp, stampText);
console.log(`pyodide ${version}: ${vendored.size} packages (${(total / 1e6).toFixed(0)} MB) in public/pyodide`);

function hash(buf) {
  return createHash('sha256').update(buf).digest('hex');
}

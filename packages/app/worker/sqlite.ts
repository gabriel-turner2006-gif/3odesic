/**
 * A D1 database in Node, on its built-in SQLite, for `vite preview`, `vite` and the tests. Node
 * before 22.13 needs `--experimental-sqlite` for it (the app's scripts pass it).
 */
import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import type { Bytes, Database, Statement } from './share.ts';

type Value = string | number | null;

export async function sqliteDatabase(): Promise<Database> {
  const { DatabaseSync } = await import('node:sqlite');
  const db = new DatabaseSync(':memory:');
  const dir = join(import.meta.dirname, 'migrations');
  for (const name of readdirSync(dir).filter((n) => n.endsWith('.sql')).sort()) db.exec(readFileSync(join(dir, name), 'utf8'));
  type Shim = Statement & { runNow(): unknown };
  const statement = (sql: string, args: Value[] = []): Shim => ({
    bind: (...values) => statement(sql, values),
    first: async <T>() => (db.prepare(sql).get(...args) as T | undefined) ?? null,
    all: async <T>() => ({ results: db.prepare(sql).all(...args) as T[] }),
    run: async () => db.prepare(sql).run(...args),
    runNow: () => db.prepare(sql).run(...args),
  });
  return {
    prepare: (sql) => statement(sql),
    // as in D1, a batch is one transaction: run without a pause, so no other request's
    // statements land in the middle of it
    batch: async (list) => {
      db.exec('BEGIN');
      try {
        const out = list.map((s) => (s as Shim).runNow());
        db.exec('COMMIT');
        return out;
      } catch (e) {
        db.exec('ROLLBACK');
        throw e;
      }
    },
  };
}

/** An R2 bucket in memory. */
export function memoryBucket() {
  const objects = new Map<string, { data: Bytes; contentType?: string }>();
  return {
    objects,
    async put(key: string, value: Bytes, options?: { httpMetadata?: { contentType?: string } }) {
      objects.set(key, { data: value.slice(), contentType: options?.httpMetadata?.contentType });
    },
    async get(key: string) {
      const o = objects.get(key);
      if (!o) return null;
      return { body: new Blob([o.data]).stream(), size: o.data.length, httpMetadata: { contentType: o.contentType } };
    },
    async delete(keys: string | string[]) {
      for (const k of Array.isArray(keys) ? keys : [keys]) objects.delete(k);
    },
  };
}

import { expect, test } from 'vitest';
import { ago } from './graphs';

test('when a graph was last open reads as a person would say it', () => {
  const now = new Date(2026, 11, 26, 15, 30).getTime();
  expect(ago(now - 20_000, now)).toBe('just now');
  expect(ago(now - 7 * 60_000, now)).toBe('7 min ago');
  expect(ago(now - 3 * 3_600_000, now)).toBe('3 h ago');
  expect(ago(new Date(2026, 11, 25, 23, 0).getTime(), now)).toBe('yesterday');
  expect(ago(new Date(2026, 11, 12).getTime(), now)).toMatch(/12/);
  expect(ago(new Date(2025, 5, 2).getTime(), now)).toMatch(/2025/);
});

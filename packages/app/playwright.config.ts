import { defineConfig, devices } from '@playwright/test';

/** End-to-end tests run against the production build (`pnpm build` first). */
export default defineConfig({
  testDir: 'e2e',
  timeout: 120_000,
  expect: { timeout: 20_000 },
  workers: 2,
  reporter: [['list']],
  use: {
    baseURL: 'http://localhost:4173/',
    ...devices['Desktop Chrome'],
    viewport: { width: 1400, height: 860 },
    acceptDownloads: true,
  },
  webServer: {
    command: 'npx vite preview --port 4173 --strictPort',
    url: 'http://localhost:4173/',
    reuseExistingServer: true,
    timeout: 60_000,
  },
});

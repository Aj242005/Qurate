import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests',
  workers: 2,
  use: {
    baseURL: 'http://127.0.0.1:5186',
    channel: process.env.PLAYWRIGHT_CHANNEL || undefined,
    reducedMotion: 'reduce',
    locale: 'en-US',
  },
  webServer: {
    command: 'pnpm exec vite --host 127.0.0.1 --port 5186 --strictPort',
    url: 'http://127.0.0.1:5186',
    env: { VITE_BASE_URL: 'http://127.0.0.1:1008' },
    reuseExistingServer: false,
  },
});

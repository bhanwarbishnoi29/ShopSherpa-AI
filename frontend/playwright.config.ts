import { defineConfig } from '@playwright/test'

/** Needs the backend on port 8000 with freshly seeded data. See docs/TESTING.md. */
export default defineConfig({
  testDir: './e2e',
  timeout: 60_000,
  workers: 1, // the stories share one database
  retries: 0,
  reporter: [['list']],
  use: {
    baseURL: process.env.E2E_URL ?? 'http://localhost:5173',
    screenshot: 'only-on-failure',
    // Set only when a browser is already installed somewhere else.
    launchOptions: { executablePath: process.env.CHROMIUM_PATH || undefined },
  },
  webServer: { command: 'npm run dev', url: 'http://localhost:5173', reuseExistingServer: true },
})

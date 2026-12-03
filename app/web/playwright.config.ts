import { defineConfig } from '@playwright/test';

const PORT = Number(process.env.WEB_PORT ?? 5173);

export default defineConfig({
  testDir: 'e2e',
  use: { baseURL: `http://localhost:${PORT}`, locale: 'uk-UA', reducedMotion: 'reduce' },
  webServer: {
    command: 'npm run dev',
    url: `http://localhost:${PORT}`,
    reuseExistingServer: true,
  },
  projects: [{ name: 'chromium', use: { browserName: 'chromium' } }],
});

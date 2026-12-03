import { test, expect } from '@playwright/test';

test('status page shows backend version', async ({ page }) => {
  await page.route('**/api/status', (route) =>
    route.fulfill({
      json: {
        version: '9.9.9-test',
        llm_mode: 'fake',
        models: [],
        db: 'ok',
        qdrant: 'error',
        fallback_active: false,
        limits_exhausted: false,
      },
    }),
  );
  await page.goto('/status');
  await expect(page.getByTestId('version')).toContainText('9.9.9-test');
});

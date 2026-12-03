import { resolve } from 'node:path';
import { test, expect } from '@playwright/test';

// Live backend only (not mocked): run with LIVE=1. Catan has game id 1 in the dev library.
test.skip(!process.env.LIVE, 'needs the live backend');

for (const [name, width, height] of [
  ['1280', 1280, 900],
  ['390', 390, 844],
] as const) {
  test(`viewer shows server page image (${name})`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.goto('/games/1?tab=rules&doc=catan&page=16');
    const img = page.getByTestId('rules-page-image');
    await expect(img).toBeVisible();
    await expect.poll(() => img.evaluate((i: HTMLImageElement) => i.complete && i.naturalWidth)).toBeGreaterThan(500);
    await img.scrollIntoViewIfNeeded();
    await page.getByTestId('rules-toolbar').scrollIntoViewIfNeeded();
    await page.screenshot({ path: resolve(process.cwd(), `../../reports/ui/viewer-server-images-${name}.png`) });
  });
}

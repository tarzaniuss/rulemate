import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));

async function mock(page: Page) {
  const card = fixture('game_card.json');
  const overview = fixture('content_overview.json');
  const langs: string[] = [];
  await page.route('**/api/games/1', (r) => r.fulfill({ json: card }));
  await page.route('**/api/games/1/content/overview*', (r) => {
    langs.push(new URL(r.request().url()).searchParams.get('lang') ?? '');
    return r.fulfill({ json: overview });
  });
  await page.route('**/api/documents/*/pdf', (r) => r.fulfill({ status: 404 }));
  return langs;
}

test('language switch: UA to EN changes UI, persists, content requests use lang=en', async ({ page }) => {
  const langs = await mock(page);
  await page.goto('/games/1?tab=start');
  await expect(page.locator('html')).toHaveAttribute('lang', 'uk');
  await expect(page.getByRole('tab', { name: 'Запитати' })).toBeVisible();
  await expect.poll(() => langs.at(-1)).toBe('uk');

  await page.getByTestId('lang-switch').getByText('EN').click();
  await expect(page.getByRole('tab', { name: 'Ask' })).toBeVisible();
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  await expect.poll(() => langs.at(-1)).toBe('en');
  await page.screenshot({ path: resolve(process.cwd(), '../../reports/ui/lang-en.png'), fullPage: true });

  await page.reload();
  await expect(page.getByRole('tab', { name: 'Ask' })).toBeVisible();
  expect(await page.evaluate(() => localStorage.getItem('rules.lang'))).toBe('en');
});

test.describe('default from browser language', () => {
  test.use({ locale: 'de-DE' });
  test('non-Ukrainian browser gets English', async ({ page }) => {
    await mock(page);
    await page.goto('/games/1?tab=start');
    await expect(page.getByRole('tab', { name: 'Ask' })).toBeVisible();
  });
});

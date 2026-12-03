import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const shot = (page: Page, name: string) =>
  page.screenshot({
    path: resolve(process.cwd(), `../../reports/ui/S4.2u-${name}-${page.viewportSize()!.width}.png`),
    fullPage: true,
  });

async function mock(page: Page, opts: { fail?: boolean } = {}) {
  const card = fixture('game_card.json');
  const overview = fixture('content_overview.json');
  let calls = 0;
  let jobPolls = 0;
  const queries: string[] = [];
  const hl: string[] = [];
  await page.route('**/api/games/1', (r) => r.fulfill({ json: card }));
  await page.route('**/api/games/1/content/overview*', (r) => {
    queries.push(new URL(r.request().url()).search);
    calls++;
    if (calls === 1) {
      return r.fulfill({ status: 202, json: { kind: 'overview', status: 'pending', lang: 'uk', job_id: 'j1' } });
    }
    const withQuote = {
      ...overview,
      lang: 'uk',
      content: {
        ...overview.content,
        paragraphs: overview.content.paragraphs.map((p: object, i: number) =>
          i === 0 ? { ...p, quote: 'Be the first player to reach 10' } : p,
        ),
      },
    };
    return r.fulfill({ json: withQuote });
  });
  await page.route('**/api/jobs/j1', (r) => {
    jobPolls++;
    const status = jobPolls < 2 ? 'running' : opts.fail ? 'failed' : 'done';
    return r.fulfill({
      json: { id: 'j1', type: 'content', status, progress: status === 'running' ? 40 : 100, game_id: 1, error: opts.fail ? 'boom' : null },
    });
  });
  await page.route('**/api/documents/*/pdf', (r) => r.fulfill({ status: 404 }));
  await page.route('**/api/documents/*/highlight*', (r) => {
    hl.push(r.request().url());
    return r.fulfill({ json: { rects: [], page: 2, page_size: [612, 792] } });
  });
  return { queries, hl };
}

async function run(page: Page) {
  const { queries, hl } = await mock(page);
  await page.goto('/games/1?tab=start');
  await expect(page.getByTestId('overview-loading')).toContainText('Готуємо огляд правил');
  await expect(page.getByTestId('overview-panel')).toBeVisible({ timeout: 10_000 });
  expect(queries[0]).toContain('lang=uk');
  await expect(page.getByTestId('overview-paragraph').first()).toBeVisible();
  await expect(page.getByTestId('overview-brief')).toContainText('3–4');
  await shot(page, 'ready');
  const src = page.getByTestId('overview-source').first();
  await expect(src).toContainText('с.');
  await src.click();
  await expect(page.getByTestId('citation-panel')).toBeVisible();
  await page.getByTestId('panel-open-page').click();
  await expect(page.getByTestId('rules-viewer')).toHaveAttribute('data-page', '2');
  await expect(page.getByTestId('rules-panel')).toBeVisible();
  await expect.poll(() => hl.some((u) => u.includes('quote=Be'))).toBe(true);
  const sw = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(sw).toBeLessThanOrEqual(page.viewportSize()!.width);
}

test('overview: 202 -> job -> content, source opens rules', async ({ page }) => {
  await run(page);
});

test('overview: failed job shows retry', async ({ page }) => {
  await mock(page, { fail: true });
  await page.goto('/games/1?tab=start');
  await expect(page.getByTestId('overview-failed')).toContainText('Не вдалося підготувати огляд', { timeout: 10_000 });
  await shot(page, 'failed');
  await page.getByTestId('overview-retry').click();
  await expect(page.getByTestId('overview-panel')).toBeVisible();
});

test.describe('mobile', () => {
  test.use({ viewport: { width: 390, height: 844 } });
  test('overview on mobile', async ({ page }) => {
    await run(page);
  });
});

test('overview: sections as cards, no contents and no folding', async ({ page }) => {
  await mock(page);
  await page.setViewportSize({ width: 1280, height: 700 });
  await page.goto('/games/1?tab=start');
  await expect(page.getByTestId('overview-paragraph').first()).toBeVisible({ timeout: 10_000 });
  await expect(page.getByTestId('overview-toc')).toHaveCount(0);
  await expect(page.getByTestId('overview-section-toggle')).toHaveCount(0);
  await page.screenshot({ path: resolve(process.cwd(), '../../reports/ui/overview-cards-1280.png') });
});

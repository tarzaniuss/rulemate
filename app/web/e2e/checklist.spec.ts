import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const shot = (page: Page, name: string) =>
  page.screenshot({
    path: resolve(process.cwd(), `../../reports/ui/S4.2u-checklist-${name}-${page.viewportSize()!.width}.png`),
    fullPage: true,
  });

async function mock(page: Page) {
  const card = fixture('game_card.json');
  const overview = fixture('content_overview.json');
  const checklist = fixture('content_checklist.json');
  const queries: string[] = [];
  const hl: string[] = [];
  let jobPolls = 0;
  await page.route('**/api/games/1', (r) => r.fulfill({ json: card }));
  await page.route('**/api/games/1/content/overview*', (r) => r.fulfill({ json: { ...overview, lang: 'uk' } }));
  await page.route('**/api/games/1/content/checklist*', (r) => {
    const search = new URL(r.request().url()).search;
    queries.push(decodeURIComponent(search));
    if (queries.length === 1) {
      return r.fulfill({ status: 202, json: { kind: 'checklist', status: 'pending', lang: 'uk', job_id: 'c1' } });
    }
    const items = checklist.content.items.map((it: object, i: number) =>
      i === 0 ? { ...it, quote: 'Assemble the island frame' } : it,
    );
    return r.fulfill({ json: { ...checklist, lang: 'uk', content: { ...checklist.content, items } } });
  });
  await page.route('**/api/jobs/c1', (r) => {
    jobPolls++;
    const status = jobPolls < 2 ? 'running' : 'done';
    return r.fulfill({ json: { id: 'c1', type: 'content', status, progress: 50, game_id: 1, error: null } });
  });
  await page.route('**/api/documents/*/pdf', (r) => r.fulfill({ status: 404 }));
  await page.route('**/api/documents/*/highlight*', (r) => {
    hl.push(r.request().url());
    return r.fulfill({ json: { rects: [], page: 3, page_size: [612, 792] } });
  });
  return { queries, hl };
}

async function run(page: Page) {
  const { queries, hl } = await mock(page);
  await page.goto('/games/1?tab=start');
  await expect(page.getByTestId('checklist-loading')).toContainText('Готуємо чекліст');
  await expect(page.getByTestId('checklist-items')).toBeVisible({ timeout: 10_000 });
  expect(queries[0]).not.toContain('players');
  await expect(page.getByTestId('checklist-disclaimer')).toContainText('Розкладка може відрізнятися');
  await expect(page.getByTestId('checklist-players')).toHaveCount(0);
  const items = page.getByTestId('checklist-item');
  const total = await items.count();
  await expect(page.getByTestId('checklist-counter')).toHaveText(`Виконано 0 з ${total}`);

  await items.first().getByRole('checkbox').check({ force: true });
  await expect(page.getByTestId('checklist-counter')).toHaveText(`Виконано 1 з ${total}`);
  await shot(page, 'ready');

  await page.reload();
  await expect(page.getByTestId('checklist-items')).toBeVisible({ timeout: 10_000 });
  await expect(items.first().getByRole('checkbox')).toBeChecked();
  await expect(page.getByTestId('checklist-counter')).toHaveText(`Виконано 1 з ${total}`);

  await expect(page.getByTestId('checklist-all-done')).toHaveCount(0);
  for (let i = 1; i < total; i++) await items.nth(i).getByRole('checkbox').check({ force: true });
  await expect(page.getByTestId('checklist-all-done')).toBeVisible();
  await shot(page, 'all-done');
  await page.getByTestId('checklist-reset').click();
  await expect(page.getByTestId('checklist-counter')).toHaveText(`Виконано 0 з ${total}`);
  await expect(page.getByTestId('checklist-all-done')).toHaveCount(0);

  const sw = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(sw).toBeLessThanOrEqual(page.viewportSize()!.width);

  await page.getByTestId('checklist-open-rules').click();
  await expect(page).toHaveURL(/tab=rules/);
  await page.goBack();
  await expect(page.getByTestId('checklist-items')).toBeVisible();
  await page.getByTestId('checklist-source').first().click();
  await expect(page.getByTestId('citation-panel')).toBeVisible();
  await page.getByTestId('panel-open-page').click();
  await expect(page.getByTestId('rules-viewer')).toHaveAttribute('data-page', '3');
  await expect(page.getByTestId('rules-panel')).toBeVisible();
  await expect.poll(() => hl.some((u) => u.includes('quote=Assemble'))).toBe(true);
}

test('checklist: 202 -> content, check persists, source opens rules', async ({ page }) => {
  await run(page);
});

test.describe('mobile', () => {
  test.use({ viewport: { width: 390, height: 844 } });
  test('checklist on mobile', async ({ page }) => {
    await run(page);
  });
});

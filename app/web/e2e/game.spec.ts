import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));

async function mock(page: Page, patch: Record<string, unknown> = {}, job: Record<string, unknown> = {}) {
  const card = { ...fixture('game_card.json'), ...patch };
  await page.route('**/api/games/1', (r) => r.fulfill({ json: card }));
  await page.route('**/api/jobs/*', (r) => r.fulfill({ json: { ...fixture('job.json'), ...job } }));
}

test('selected expansion persists after reload', async ({ page }) => {
  await mock(page);
  await page.goto('/games/1');
  await expect(page.getByTestId('game-title')).toHaveText('Catan');
  const seafarers = page.getByTestId('doc-catan-seafarers');
  await expect(page.getByTestId('docs-toggle')).toHaveText(/Доповнення: 0 з 2/);
  await expect(seafarers).toHaveAttribute('aria-pressed', 'false');
  await page.getByTestId('docs-toggle').click();
  await seafarers.click();
  await expect(page.getByTestId('docs-toggle')).toHaveText(/Доповнення: 1 з 2/);
  await expect(seafarers).toHaveAttribute('aria-pressed', 'true');
  expect(await page.evaluate(() => localStorage.getItem('rules.selected.1'))).toContain('catan-seafarers');
  await page.reload();
  await expect(page.getByTestId('doc-catan-seafarers')).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByTestId('doc-catan-cities-knights')).toHaveAttribute('aria-pressed', 'false');
  await expect(page.getByTestId('doc-catan-base')).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByTestId('tab-ask')).toBeEnabled();
  await page.screenshot({ path: resolve(process.cwd(), `../../reports/ui/S3.2-${page.viewportSize()!.width}.png`), fullPage: true });
});

test('shows progress while preparing keeps ask tab open', async ({ page }) => {
  await mock(page, { status: 'preparing', ask_ready: false, job_id: 'job-prepare-1' });
  await page.goto('/games/1');
  await expect(page.getByTestId('prep-progress')).toContainText('40%');
  await expect(page.getByTestId('tab-ask')).toBeEnabled();
});

test('shows failure explanation', async ({ page }) => {
  await mock(page, { status: 'failed', ask_ready: false, job_id: 'job-prepare-1' }, { status: 'failed', error: 'boom' });
  await page.goto('/games/1');
  await expect(page.getByTestId('prep-failed')).toBeVisible();
});

test.describe('mobile', () => {
  test.use({ viewport: { width: 390, height: 844 } });
  test('mobile layout', async ({ page }) => {
    await mock(page);
    await page.goto('/games/1');
    await expect(page.getByTestId('game-title')).toBeVisible();
    await page.screenshot({ path: resolve(process.cwd(), '../../reports/ui/S3.2-390.png'), fullPage: true });
  });
});

async function shellFlow(page: Page) {
  await mock(page);
  await page.goto('/games/1');
  if (page.viewportSize()!.width < 900) await page.getByTestId('menu-button').click();
  await expect(page.getByTestId('all-games')).toBeVisible();
  await page.screenshot({
    path: resolve(process.cwd(), `../../reports/ui/S3.2b-game-${page.viewportSize()!.width}.png`),
    fullPage: true,
  });
  await page.getByTestId('all-games').click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByTestId('search-input')).toBeVisible();
  await page.goBack();
  await expect(page.getByTestId('game-title')).toBeVisible();
  await page.getByTestId('brand').click();
  await expect(page.getByTestId('search-input')).toBeVisible();
}

test('app shell: back to all games from game page', async ({ page }) => {
  await shellFlow(page);
});

test.describe('shell mobile', () => {
  test.use({ viewport: { width: 390, height: 844 } });
  test('app shell on mobile', async ({ page }) => {
    await shellFlow(page);
  });
});

test('preparing page becomes ready by itself (polling)', async ({ page }) => {
  const base = fixture('game_card.json');
  const jobBase = fixture('job.json');
  let cardCalls = 0;
  let jobCalls = 0;
  await page.route('**/api/games/1', (r) => {
    cardCalls += 1;
    const ready = jobCalls >= 3 && cardCalls >= 3;
    return r.fulfill({
      json: ready ? base : { ...base, status: 'preparing', ask_ready: false, job_id: 'job-x' },
    });
  });
  await page.route('**/api/jobs/*', (r) => {
    jobCalls += 1;
    const json =
      jobCalls === 1
        ? { ...jobBase, status: 'queued', progress: 0, step: null }
        : jobCalls === 2
          ? { ...jobBase, status: 'running', progress: 0, step: 'ingest the-witcher-old-world (1/1)' }
          : { ...jobBase, status: 'done', progress: 100, step: 'ingest done' };
    return r.fulfill({ json });
  });
  await page.goto('/games/1');
  await expect(page.getByTestId('prep-progress')).toBeVisible();
  await expect(page.getByTestId('prep-progress')).not.toContainText('0%');
  await expect(page.getByTestId('tab-ask')).toBeEnabled();
  await expect(page.getByTestId('prep-progress')).toContainText('Обробляємо документ (1/1)');
  await expect(page.getByTestId('prep-progress')).toHaveCount(0, { timeout: 15000 });
  await expect(page.getByTestId('tab-ask')).toBeEnabled();
  await page.screenshot({ path: resolve(process.cwd(), `../../reports/ui/fix-prep-${page.viewportSize()!.width}.png`) });
});

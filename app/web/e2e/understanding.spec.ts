import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const card = JSON.parse(readFileSync(resolve(FIX, 'game_card.json'), 'utf-8'));
const shot = (page: Page, name: string) =>
  page.screenshot({ path: resolve(process.cwd(), `../../reports/ui/${name}.png`), fullPage: true });

type Und = { status: string; progress?: number } | undefined;
const item = (id: number, title: string, understanding: Und) => ({
  game_id: id, slug: `g${id}`, title, status: 'ready', documents_count: 1, pages_total: 10, is_custom: false, understanding,
});

async function mock(page: Page, und: () => Und) {
  await page.route('**/api/games/1', (r) => r.fulfill({ json: { ...card, understanding: und() } }));
  await page.route('**/api/games', (r) =>
    r.request().method() === 'GET'
      ? r.fulfill({
          json: [
            item(1, 'Catan', und()),
            item(2, 'Azul', { status: 'ready' }),
            item(3, 'Wingspan', { status: 'failed' }),
            item(4, 'Carcassonne', { status: 'missing' }),
            item(5, 'Old API game', undefined),
          ],
        })
      : r.fallback(),
  );
  await page.route('**/api/conversations*', (r) => r.fulfill({ json: [] }));
  await page.route('**/api/games/1/conversations', (r) => r.fulfill({ json: [] }));
}

test('building: badge with progress on shelf and game page, polls until ready', async ({ page }) => {
  let state: Und = { status: 'building', progress: 40 };
  await mock(page, () => state);
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto('/');
  const badges = page.getByTestId('library-card').getByTestId('understanding-badge');
  await expect(badges).toHaveCount(3); // building, failed, missing; ready and absent show nothing
  await expect(badges.first()).toContainText('Вивчаю правила… 40%');
  await expect(badges.nth(1)).toHaveAttribute('data-state', 'failed');
  await shot(page, 'understanding-shelf-1280');
  await page.setViewportSize({ width: 390, height: 844 });
  await shot(page, 'understanding-shelf-390');

  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto('/games/1');
  const note = page.getByTestId('understanding-note');
  await expect(note).toContainText('Вивчаю правила… 40%');
  await shot(page, 'understanding-game-building-1280');
  await page.evaluate(() => localStorage.setItem('mantine-color-scheme-value', 'dark'));
  await page.reload();
  await expect(note).toBeVisible();
  await shot(page, 'understanding-game-building-dark-1280');
  await page.evaluate(() => localStorage.removeItem('mantine-color-scheme-value'));
  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();
  await expect(note).toBeVisible();
  await shot(page, 'understanding-game-building-390');

  state = { status: 'ready' };
  await expect(note).toHaveCount(0, { timeout: 15_000 });
});

test('failed and missing: quiet note without a loader; ready: nothing', async ({ page }) => {
  let state: Und = { status: 'failed' };
  await mock(page, () => state);
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto('/games/1');
  const note = page.getByTestId('understanding-note');
  await expect(note).toHaveText('Відповіді без моделі гри');
  await expect(note).toHaveAttribute('data-state', 'failed');
  await shot(page, 'understanding-game-failed-1280');
  state = { status: 'missing' };
  await page.reload();
  await expect(note).toHaveAttribute('data-state', 'missing');
  await page.setViewportSize({ width: 390, height: 844 });
  await shot(page, 'understanding-game-missing-390');
  state = { status: 'ready' };
  await page.reload();
  await expect(page.getByTestId('game-title')).toBeVisible();
  await expect(note).toHaveCount(0);
  state = undefined;
  await page.reload();
  await expect(page.getByTestId('game-title')).toBeVisible();
  await expect(note).toHaveCount(0);
});

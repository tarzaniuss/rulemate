import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const card = JSON.parse(readFileSync(resolve(FIX, 'game_card.json'), 'utf-8'));
const IMG =
  "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='200' height='300'><rect width='200' height='300' fill='%23446'/></svg>";

test('game page: default tab is ask; covers, BGG facts and credit; fallback tile', async ({ page }) => {
  await page.route('**/api/games/1', (r) =>
    r.fulfill({
      json: { ...card, cover_url: IMG, cover_thumb_url: IMG, min_players: 2, max_players: 4, playing_time: 45, min_age: 8, bgg_url: 'https://boardgamegeek.com/boardgame/13' },
    }),
  );
  await page.route('**/api/games', (r) =>
    r.fulfill({
      json: [
        { game_id: 1, slug: 'catan', title: 'Catan', status: 'ready', documents_count: 3, pages_total: 40, is_custom: false, cover_thumb_url: IMG, cover_source: 'bgg' },
        { game_id: 2, slug: 'azul', title: 'Azul', status: 'ready', documents_count: 1, pages_total: 8, is_custom: false, cover_thumb_url: 'http://localhost:1/x.jpg' },
        { game_id: 3, slug: 'mine', title: 'Moя', status: 'ready', documents_count: 1, pages_total: 8, is_custom: true },
      ],
    }),
  );
  await page.route('**/api/games/1/conversations', (r) => r.fulfill({ json: [] }));
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto('/games/1');
  await expect(page.getByTestId('tab-ask')).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByTestId('ask-panel')).toBeVisible();
  await expect(page.getByTestId('game-header-cover')).toBeVisible();
  await expect(page.getByTestId('game-facts')).toHaveText('2–4 гравці45 хв8+'); // three facts, each with its icon
  await expect(page.getByTestId('header-bgg')).toHaveCount(0); // one credit on wide screens: the sidebar footer
  await expect(page.getByTestId('sidebar-bgg-credit')).toContainText('Powered by BGG');
  await expect(page.getByTestId('sidebar-bgg')).toBeVisible();
  await expect(page.getByTestId('game-cover')).toHaveCount(1); // Azul's broken link falls back
  await expect(page.getByTestId('game-tile')).toHaveCount(2);
  const front = page.getByTestId('game-cover');
  await expect(front).toHaveAttribute('loading', 'lazy');
  await expect(front).toHaveAttribute('referrerpolicy', 'no-referrer');
  await expect(front).toHaveCSS('object-fit', 'cover');
  await expect(page.getByText('Правила настільних ігор')).toHaveCount(0);
  await expect(page).toHaveTitle('Rulemate');
});

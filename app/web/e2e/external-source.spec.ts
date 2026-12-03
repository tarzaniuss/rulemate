import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));

async function ask(page: Page, sources: unknown[]) {
  const ans = fixture('ask_answer.json');
  ans.answer = 'The rules do not say how long a game lasts. According to BoardGameGeek, about 45 minutes.';
  ans.refusal = false;
  ans.citations = [];
  ans.citation_spans = [];
  ans.sources_external = sources;
  await page.route('**/api/games/1', (r) => r.fulfill({ json: fixture('game_card.json') }));
  await page.route('**/api/games/1/ask', (r) => r.fulfill({ json: ans }));
  await page.goto('/games/1?tab=ask');
  await page.getByTestId('ask-input').fill('How long is a game?');
  await page.getByTestId('ask-input').press('Enter');
  await expect(page.getByTestId('answer')).toBeVisible();
}

test('BGG source chip with link replaces the no-citation warning', async ({ page }) => {
  await ask(page, [{ kind: 'bgg', label: 'BoardGameGeek', url: 'https://boardgamegeek.com/boardgame/822', fields_used: ['playing_time'] }]);
  const chip = page.getByTestId('external-source');
  await expect(chip).toContainText('BoardGameGeek');
  await expect(page.locator('a[href="https://boardgamegeek.com/boardgame/822"]')).toHaveAttribute('target', '_blank');
  await expect(page.getByTestId('no-citation')).toHaveCount(0);
});

test('without citations and without external sources the warning stays', async ({ page }) => {
  await ask(page, []);
  await expect(page.getByTestId('external-source')).toHaveCount(0);
  await expect(page.getByTestId('no-citation')).toBeVisible();
});

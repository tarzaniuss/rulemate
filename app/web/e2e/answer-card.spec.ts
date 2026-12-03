import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const out = (n: string) => resolve(process.cwd(), `../../reports/ui/${n}.png`);

const cit = (quote: string, page: number) => ({
  document_id: 'catan-base',
  page,
  quote,
  verified: true,
  page_match: true,
  expansion_title: null,
  quote_translation: null,
  translation_checked: null,
});

async function setup(page: Page, delayMs: number) {
  const ans = fixture('ask_answer.json');
  const text = 'Steps:\n1. Shuffle the deck and discard the pile.\n2. Deal five cards to everyone, then pass them to the left until the discard pile.';
  const end1 = text.indexOf('pile.') + 5;
  ans.answer = text;
  ans.refusal = false;
  ans.citations = [cit('Shuffle.', 3), cit('Deal.', 4)];
  ans.citation_spans = [
    { start: 7, end: end1, citation_indexes: [0] },
    { start: end1 + 1, end: text.length, citation_indexes: [1] },
  ];
  ans.continues = { pages: '4', document_id: 'catan-base', page: 4, section_title: 'Setup', kind: 'other', label: 'Далі в правилах: «Setup», с. 4' };
  await page.route('**/api/games/1', (r) => r.fulfill({ json: fixture('game_card.json') }));
  await page.route('**/api/games/1/ask', async (r) => {
    await new Promise((res) => setTimeout(res, delayMs));
    await r.fulfill({ json: ans });
  });
  await page.goto('/games/1?tab=ask');
  await page.getByTestId('ask-input').fill('How do I start?');
  await page.getByTestId('ask-input').press('Enter');
}

test('thinking row advances, then answer card', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await setup(page, 3500);
  const txt = page.getByTestId('thinking-text');
  await expect(txt).toHaveText('Шукаю в правилах…');
  await expect(txt).toHaveText('Читаю знайдені сторінки…', { timeout: 3000 });
  await page.screenshot({ path: out('thinking-1280'), fullPage: true });
  await expect(page.getByTestId('answer')).toBeVisible({ timeout: 10_000 });
  await expect(page.getByTestId('ask-loading')).toHaveCount(0);
});

for (const width of [1280, 390]) {
  test(`answer card ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: width === 390 ? 800 : 900 });
    await setup(page, 0);
    const card = page.getByTestId('answer');
    await expect(card).toBeVisible();
    const cb = await card.boundingBox();
    const qb = await page.getByTestId('question').boundingBox();
    expect(cb!.width).toBeGreaterThan(qb!.width);
    // answer-card contains answer text, continues line and citations
    await expect(card.getByTestId('continues')).toBeVisible();
    await expect(card.getByTestId('quote-page-chip')).toHaveCount(2);
    await expect(card.getByTestId('copy-answer')).toBeVisible();
    // chip is never alone on a line: its top is not below the last word's line
    const lines = await page.evaluate(() => {
      const chip = document.querySelectorAll('[data-testid="cite-chip"]')[0] as HTMLElement;
      const wrap = chip.parentElement as HTMLElement;
      return wrap.getBoundingClientRect().height < 2.2 * parseFloat(getComputedStyle(wrap).fontSize) * 1.6 && wrap.style.whiteSpace === 'nowrap';
    });
    expect(lines).toBe(true);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await page.screenshot({ path: out(`answer-card-${width}`), fullPage: true });
    if (width === 390) {
      await page.emulateMedia({ colorScheme: 'dark' });
      await page.screenshot({ path: out('answer-card-dark-390'), fullPage: true });
    }
  });
}

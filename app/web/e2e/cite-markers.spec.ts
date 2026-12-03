import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const shot = (page: Page) =>
  page.screenshot({
    path: resolve(process.cwd(), `../../reports/ui/cite-markers-${page.viewportSize()!.width}.png`),
    fullPage: true,
  });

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

async function setup(page: Page) {
  const card = fixture('game_card.json');
  const ans = fixture('ask_answer.json');
  const first = 'Each player draws five cards.';
  const second = 'Then the turn passes left.';
  ans.answer = `${first} ${second} Unmarked tail.`;
  ans.refusal = false;
  ans.citations = [cit('Each player draws 5 cards.', 3), cit('Pass the turn clockwise.', 4), cit('Unattached quote.', 5)];
  ans.citation_spans = [
    { start: 0, end: first.length, citation_indexes: [0] },
    { start: first.length + 1, end: first.length + 1 + second.length, citation_indexes: [1] },
  ];
  ans.continues = { pages: '4–5', document_id: 'catan-base', page: 4, section_title: 'Setup', kind: 'other', label: 'Далі в правилах: «Setup», с. 4–5' };
  ans.auto_documents = [{ document_id: 'x', title: 'Dominion: Intrigue' }];
  await page.route('**/api/games/1', (r) => r.fulfill({ json: card }));
  await page.route('**/api/games/1/ask', (r) => r.fulfill({ json: ans }));
  await page.goto('/games/1?tab=ask');
  await page.getByTestId('ask-input').fill('How do I start?');
  await page.getByTestId('ask-input').press('Enter');
  await expect(page.getByTestId('answer')).toBeVisible();
}

for (const width of [1280, 390]) {
  test(`citation markers ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: width === 390 ? 800 : 900 });
    await setup(page);
    const chips = page.getByTestId('cite-chip');
    await expect(chips).toHaveCount(2);
    await expect(page.getByTestId('quote-page-chip')).toHaveText(['Сторінка 3 · 1 цитата', 'Сторінка 4 · 1 цитата', 'Сторінка 5 · 1 цитата']);
    await expect(page.getByTestId('auto-docs')).toHaveText('Також шукали в: Dominion: Intrigue');
    await expect(page.getByTestId('continues')).toHaveText('Далі в правилах: «Setup», с. 4–5');
    await expect(page.getByTestId('continues')).toHaveAttribute('href', /tab=rules&doc=catan-base&page=4/);
    const box = await chips.first().boundingBox();
    expect(box!.width).toBeGreaterThanOrEqual(24);
    expect(box!.height).toBeGreaterThanOrEqual(24);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    if (width === 1280) await page.screenshot({ path: resolve(process.cwd(), '../../reports/ui/quotes-collapsed-1280.png'), fullPage: true });
    else await page.screenshot({ path: resolve(process.cwd(), '../../reports/ui/quotes-collapsed-390.png'), fullPage: true });

    const spans = page.getByTestId('answer-span');
    const pages = page.getByTestId('quote-page-chip');
    // quote mark hover -> sentence highlight + its page chip + the quote in a hover card
    await chips.nth(1).hover();
    await expect(spans.nth(1)).toHaveAttribute('data-hot', 'true');
    await expect(spans.nth(0)).not.toHaveAttribute('data-hot', 'true');
    await expect(pages.nth(1)).toHaveAttribute('data-active', 'true');
    if (width === 1280) await expect(page.getByTestId('cite-tip')).toContainText('Pass the turn clockwise.');
    // page chip hover -> sentence highlight
    await page.mouse.move(0, 0);
    await pages.nth(0).hover();
    await expect(spans.nth(0)).toHaveAttribute('data-hot', 'true');
    await page.mouse.move(0, 0);

    // mark click: the side panel opens on that quote, the sentence stays marked
    await chips.nth(0).click();
    await page.mouse.move(0, 0);
    await expect(page.getByTestId('citation-panel')).toBeVisible();
    await expect(page.getByTestId('panel-title')).toContainText('с. 3');
    await expect(spans.nth(0)).toHaveAttribute('data-hot', 'true');
    await page.waitForTimeout(1000);
    await expect(spans.nth(0)).toHaveAttribute('data-hot', 'true');
    if (width === 1280) await page.screenshot({ path: resolve(process.cwd(), '../../reports/ui/quotes-active-1280.png'), fullPage: true });
    // the other mark switches the panel and the marked sentence
    await chips.nth(1).click();
    await page.mouse.move(0, 0);
    await expect(page.getByTestId('panel-title')).toContainText('с. 4');
    await expect(spans.nth(1)).toHaveAttribute('data-hot', 'true');
    await expect(spans.nth(0)).not.toHaveAttribute('data-hot', 'true');
    // a page chip without a sentence opens its page too
    await page.keyboard.press('Escape');
    await pages.nth(2).click();
    await expect(page.getByTestId('panel-title')).toContainText('с. 5');
    await page.keyboard.press('Escape');
    await page.mouse.move(0, 0);
    await shot(page);
  });
}

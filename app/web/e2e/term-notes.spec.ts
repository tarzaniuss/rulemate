import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));

// experiments/term_notes.yaml: translated game terms carry a small (i) with the original, a rules sentence and the role
async function setup(page: Page) {
  const card = fixture('game_card.json');
  const ans = fixture('ask_answer.json');
  const first = 'Злодій блокує одного гравця щоночі.';
  const second = 'Потім **кіоск** приносить гроші.';
  ans.answer = `${first} ${second}`;
  ans.refusal = false;
  ans.citations = [
    { document_id: 'catan-base', page: 6, quote: 'The thief blocks one player.', verified: true, page_match: true, expansion_title: null, quote_translation: null, translation_checked: null },
  ];
  ans.citation_spans = [{ start: 0, end: first.length, citation_indexes: [0] }];
  const k = ans.answer.indexOf('кіоск');
  ans.term_notes = [
    { original: 'Thief', translation: 'злодій', start: 0, end: 6, sentence: 'The thief blocks one player each night.', sentence_translation: 'Злодій щоночі блокує одного гравця.', document_id: 'catan-base', page: 6, chunk_id: 'c1', role: null },
    { original: 'kiosk', translation: 'кіоск', start: k, end: k + 5, sentence: null, document_id: null, page: null, chunk_id: null, role: 'Будівля, що приносить гроші.' },
  ];
  await page.route('**/api/games/1', (r) => r.fulfill({ json: card }));
  await page.route('**/api/games/1/ask', (r) => r.fulfill({ json: ans }));
  await page.goto('/games/1?tab=ask');
  await page.getByTestId('ask-input').fill('Що робить злодій?');
  await page.getByTestId('ask-input').press('Enter');
  await expect(page.getByTestId('answer')).toBeVisible();
}

for (const width of [1280, 390]) {
  test(`term notes ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: width === 390 ? 800 : 900 });
    await setup(page);
    const marks = page.getByTestId('term-note');
    await expect(marks).toHaveCount(2);
    // the answer text is unchanged: no originals in parentheses, markdown still rendered
    const answer = page.getByTestId('answer');
    await expect(answer).not.toContainText('(Thief)');
    await expect(answer.locator('strong', { hasText: 'кіоск' })).toBeVisible();
    await expect(page.getByTestId('cite-chip')).toHaveCount(1);
    // the (i) sits at the top-right corner of its word, not up in the gap between lines
    const word = await page.getByText('Злодій', { exact: false }).first().boundingBox();
    const mark = await marks.first().locator('svg').boundingBox();
    expect(mark && word && mark.y + mark.height).toBeGreaterThan((word?.y ?? 0) + 2);
    await answer.screenshot({ path: resolve(process.cwd(), `../../reports/ui/term-notes-mark-${width}.png`) });

    await marks.first().click();
    // the opened (i) is coloured and its term is highlighted in the text
    await expect(marks.first()).toHaveAttribute('data-hot', 'true');
    await expect(page.getByTestId('term-hl')).toHaveText('Злодій');
    // the theme's ink tint, not the browser's default yellow <mark>
    await expect(page.getByTestId('term-hl')).toHaveCSS('background-color', 'rgb(218, 223, 245)');
    const card = page.getByTestId('term-note-card');
    await expect(card).toContainText('Thief');
    await expect(card).toContainText('Злодій щоночі блокує одного гравця.');      // translation first
    await card.getByTestId('term-note-toggle').click();
    await expect(card).toContainText('The thief blocks one player each night.');
    await expect(card.getByRole('link')).toHaveAttribute('href', /tab=rules&doc=catan-base&page=6&quote=/);
    await page.waitForTimeout(300); // popover fade-in
    await page.screenshot({ path: resolve(process.cwd(), `../../reports/ui/term-notes-${width}.png`), fullPage: true });
    await marks.nth(1).click(); // the click outside closes the first card
    await expect(card.filter({ hasText: 'Будівля, що приносить гроші.' })).toBeVisible();
    await expect(card.filter({ hasText: 'The thief blocks' })).toHaveCount(0);
  });
}

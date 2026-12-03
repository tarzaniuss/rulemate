import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const out = (n: string) => resolve(process.cwd(), `../../reports/ui/${n}.png`);

function disputeAnswer() {
  const ans = fixture('ask_answer.json');
  const text = 'Права Юля: якщо на руці більше 7 карт, зайві треба скинути одразу.';
  ans.answer = text;
  ans.refusal = false;
  ans.mode = 'dispute';
  ans.citations = [
    { document_id: 'catan-base', page: 6, quote: 'If you ever have more than 7 cards in hand, discard cards.', verified: true,
      page_match: true, expansion_title: null, quote_translation: null, translation_checked: null },
  ];
  ans.citation_spans = [{ start: 0, end: text.length, citation_indexes: [0] }];
  ans.dispute = {
    positions: [
      { who: 'Марко', claim: 'скине зайву карту в кінці ходу', verdict: 'wrong' },
      { who: 'Юля', claim: 'скидати треба одразу', verdict: 'right' },
    ],
  };
  return ans;
}

async function mock(page: Page, ans: object) {
  const bodies: Record<string, unknown>[] = [];
  await page.route('**/api/games/1', (r) => r.fulfill({ json: fixture('game_card.json') }));
  await page.route('**/api/games/1/ask', async (r) => {
    bodies.push(r.request().postDataJSON());
    await r.fulfill({ json: ans });
  });
  return bodies;
}

for (const width of [1280, 390]) {
  test(`a dispute recognised by the server is labelled, with a verdict per side ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const bodies = await mock(page, disputeAnswer());
    await page.goto('/games/1?tab=ask');
    await expect(page.getByTestId('dispute-button')).toHaveCount(0);
    await page.getByTestId('ask-input').fill('Марко каже, що скине в кінці ходу, а Юля каже, що одразу');
    await page.getByTestId('ask-input').press('Enter');
    await expect(page.getByTestId('dispute-verdict')).toBeVisible();
    expect(bodies[0]!.dispute).toBe(false);
    await expect(page.getByTestId('dispute-label')).toBeVisible();
    await expect(page.getByTestId('question-dispute')).toBeVisible();
    const rows = page.getByTestId('dispute-position');
    await expect(rows).toHaveCount(2);
    await expect(rows.nth(0)).toContainText('Неправильно');
    await expect(rows.nth(1)).toContainText('Правильно');
    await page.screenshot({ path: out(`dispute-${width}`), fullPage: true });
  });
}

test('an ordinary answer has no dispute label', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await mock(page, fixture('ask_answer.json'));
  await page.goto('/games/1?tab=ask');
  await page.getByTestId('ask-input').fill('Скільки карт на руці?');
  await page.getByTestId('ask-input').press('Enter');
  await expect(page.getByTestId('answer')).toBeVisible();
  await expect(page.getByTestId('dispute-label')).toHaveCount(0);
  await expect(page.getByTestId('question-dispute')).toHaveCount(0);
});

test('start tab invite tells about the dispute judge and opens the assistant', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await mock(page, disputeAnswer());
  await page.route('**/api/games/1/content/**', (r) => r.fulfill({ status: 404, json: {} }));
  await page.goto('/games/1?tab=start');
  await expect(page.getByTestId('dispute-invite')).toBeVisible();
  await page.screenshot({ path: out('dispute-invite-1280'), fullPage: false });
  await page.getByTestId('dispute-invite-open').click();
  await expect(page).toHaveURL(/tab=ask/);
  await expect(page.getByTestId('ask-input')).toBeVisible();
});

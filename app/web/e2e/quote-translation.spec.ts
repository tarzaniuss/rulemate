import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const shot = (page: Page) =>
  page.screenshot({
    path: resolve(process.cwd(), `../../reports/ui/quote-translation-${page.viewportSize()!.width}.png`),
    fullPage: true,
  });

const cit = (quote: string, extra: Record<string, unknown>) => ({
  document_id: 'catan-base',
  page: 5,
  quote,
  verified: true,
  page_match: true,
  expansion_title: null,
  ...extra,
});

async function run(page: Page) {
  const card = fixture('game_card.json');
  const ans = fixture('ask_answer.json');
  ans.citations = [
    cit('Each player draws 5 cards.', { quote_translation: 'Кожен гравець бере 5 карт.', translation_checked: true }),
    cit('Original only A.', { quote_translation: null, translation_checked: null }),
    cit('Original only B.', { quote_translation: 'Відхилений переклад', translation_checked: false }),
  ];
  await page.route('**/api/games/1', (r) => r.fulfill({ json: card }));
  await page.route('**/api/games/1/ask', (r) => r.fulfill({ json: ans }));
  await page.goto('/games/1?tab=ask');
  await page.getByTestId('ask-input').fill('How do I get resources?');
  await page.getByTestId('ask-input').press('Enter');

  // the three quotes are on one page: one chip, the panel lists them under one picture
  await expect(page.getByTestId('quote-page-chip')).toHaveText(['Сторінка 5 · 3 цитати']);
  await page.getByTestId('quote-page-chip').click();
  const cards = page.getByTestId('panel-card');
  await expect(cards).toHaveCount(3);
  const first = cards.nth(0);
  await expect(first.getByTestId('panel-text')).toHaveText('Кожен гравець бере 5 карт.');
  await expect(first.getByTestId('panel-text')).toHaveAttribute('data-kind', 'translation');
  await shot(page);

  await first.getByTestId('panel-original-toggle').click();
  await expect(first.getByTestId('panel-original')).toHaveText('Each player draws 5 cards.');
  await expect(first.getByTestId('panel-original-toggle')).toHaveText('Переклад');
  await first.getByTestId('panel-original-toggle').click();
  await expect(first.getByTestId('panel-text')).toHaveText('Кожен гравець бере 5 карт.');
  await expect(first.getByTestId('panel-original-toggle')).toHaveText('Оригінал');

  // no checked translation: the original only, no toggle
  for (const i of [1, 2]) {
    await cards.nth(i).click();
    await expect(cards.nth(i)).toHaveAttribute('data-active', 'true');
    await expect(cards.nth(i).getByTestId('panel-text')).toContainText('Original only');
    await expect(cards.nth(i).getByTestId('panel-original-toggle')).toHaveCount(0);
  }
  await page.keyboard.press('Escape');
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(page.viewportSize()!.width);
}

async function runQuiz(page: Page) {
  const card = fixture('game_card.json');
  const mk = (n: number, extra: Record<string, unknown>) => ({
    question: `Питання ${n}`,
    options: ['8', '10', '12', '15'],
    correct_index: 1,
    explanation: `Пояснення ${n}`,
    document_id: 'catan-base',
    page: 2,
    quote: `Original quote ${n}.`,
    ...extra,
  });
  const questions = [
    mk(1, { quote_translation: 'Перекладена цитата 1.', translation_checked: true }),
    mk(2, { quote_translation: 'Відхилена', translation_checked: false }),
  ];
  await page.route('**/api/games/1', (r) => r.fulfill({ json: card }));
  await page.route('**/api/games/1/content/quiz*', (r) =>
    r.fulfill({ json: { kind: 'quiz', status: 'ready', lang: 'uk', content: { kind: 'quiz', questions } } }),
  );
  await page.goto('/games/1?tab=quiz');
  await page.getByTestId('quiz-begin').click();
  // the quiz shuffles its questions: check each one by its number
  for (let k = 0; k < 2; k++) {
    if (k) await page.getByTestId('quiz-next').click();
    const qText = await page.getByTestId('quiz-question').innerText();
    await page.getByTestId('quiz-option').filter({ hasText: /^10$/ }).click();
    const q = page.getByTestId('quiz-quote');
    if (qText.includes('Питання 1')) {
      await expect(q.getByTestId('quote-text')).toHaveText('Перекладена цитата 1.');
      await q.getByTestId('quote-toggle').click();
      await expect(q.getByTestId('quote-text')).toHaveText('Original quote 1.');
    } else {
      await expect(q.getByTestId('quote-text')).toHaveText('Original quote 2.');
      await expect(q.getByTestId('quote-toggle')).toHaveCount(0);
    }
  }
}

test('quote translation: ask', async ({ page }) => {
  await run(page);
});
test('quote translation: quiz', async ({ page }) => {
  await runQuiz(page);
});

test.describe('mobile', () => {
  test.use({ viewport: { width: 390, height: 844 } });
  test('quote translation on mobile', async ({ page }) => {
    await run(page);
    await runQuiz(page);
  });
});

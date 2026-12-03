import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const shot = (page: Page, name: string) =>
  page.screenshot({
    path: resolve(process.cwd(), `../../reports/ui/S4.3u-${name}-${page.viewportSize()!.width}.png`),
    fullPage: true,
  });

const questions = [1, 2, 3].map((n) => ({
  question: `Питання ${n}: скільки переможних очок потрібно для перемоги?`,
  options: ['8', '10', '12', '15'],
  correct_index: 1,
  explanation: `Пояснення ${n}`,
  document_id: 'catan-base',
  page: 2,
  quote: 'Перший гравець, який набирає 10 переможних очок, перемагає.',
}));

async function run(page: Page) {
  const card = fixture('game_card.json');
  let calls = 0;
  let polls = 0;
  await page.route('**/api/games/1', (r) => r.fulfill({ json: card }));
  await page.route('**/api/games/1/content/quiz*', (r) => {
    calls++;
    if (calls === 1) return r.fulfill({ status: 202, json: { kind: 'quiz', status: 'pending', lang: 'uk', job_id: 'jq' } });
    return r.fulfill({ json: { kind: 'quiz', status: 'ready', lang: 'uk', content: { kind: 'quiz', questions } } });
  });
  await page.route('**/api/jobs/jq', (r) => {
    polls++;
    const status = polls < 2 ? 'running' : 'done';
    return r.fulfill({ json: { id: 'jq', type: 'content', status, progress: status === 'done' ? 100 : 40, game_id: 1 } });
  });
  const hl: string[] = [];
  await page.route('**/api/documents/*/pdf', (r) => r.fulfill({ status: 404 }));
  await page.route('**/api/documents/*/highlight*', (r) => {
    hl.push(r.request().url());
    return r.fulfill({ json: { rects: [], page: 2, page_size: [612, 792] } });
  });

  await page.goto('/games/1?tab=quiz');
  await expect(page.getByTestId('quiz-loading')).toContainText('Готуємо квіз');
  await expect(page.getByTestId('quiz-start')).toContainText('Квіз з правил, 3 питання', { timeout: 10_000 });
  await shot(page, 'start');
  await page.getByTestId('quiz-begin').click();
  await expect(page.getByTestId('quiz-progress')).toContainText('питання 1 з 3');

  await page.getByTestId('quiz-option').filter({ hasText: /^10$/ }).click();
  await expect(page.getByTestId('quiz-verdict')).toHaveText('Правильно');
  await expect(page.getByTestId('quiz-quote')).toContainText('10 переможних очок');
  await shot(page, 'correct');
  await page.getByTestId('quiz-next').click();

  await page.getByTestId('quiz-option').filter({ hasText: /^8$/ }).click();
  await expect(page.getByTestId('quiz-verdict')).toHaveText('Неправильно');
  await expect(page.getByTestId('quiz-option').filter({ hasText: /^10$/ })).toHaveAttribute('data-state', 'correct');
  await shot(page, 'wrong');
  await page.getByTestId('quiz-next').click();

  await page.getByTestId('quiz-option').filter({ hasText: /^10$/ }).click();
  await page.getByTestId('quiz-next').click();

  await expect(page.getByTestId('quiz-score')).toHaveText('2 з 3');
  await expect(page.getByTestId('quiz-mistake')).toHaveCount(1);
  await shot(page, 'summary');
  expect(await page.evaluate(() => localStorage.getItem('rules.quiz.1'))).toContain('"best":2');
  const sw = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(sw).toBeLessThanOrEqual(page.viewportSize()!.width);

  await page.getByTestId('quiz-again').click();
  await expect(page.getByTestId('quiz-progress')).toContainText('питання 1 з 3');
  await page.getByTestId('quiz-option').first().click();
  await page.getByTestId('quiz-source').click();
  await expect(page.getByTestId('citation-panel')).toBeVisible();
  await page.getByTestId('panel-open-page').click();
  await expect(page.getByTestId('rules-viewer')).toHaveAttribute('data-page', '2');
  await expect(page.getByTestId('rules-panel')).toBeVisible();
  await expect.poll(() => hl.some((u) => u.includes('quote='))).toBe(true);
}

test('quiz: 202 -> start -> answers -> summary -> source opens rules', async ({ page }) => {
  await run(page);
});

test.describe('mobile', () => {
  test.use({ viewport: { width: 390, height: 844 } });
  test('quiz on mobile', async ({ page }) => {
    await run(page);
  });
});

test('quiz levels: picker sends the level, bank draws a run of 8', async ({ page }) => {
  const card = fixture('game_card.json');
  const bank = Array.from({ length: 12 }, (_, i) => ({ ...questions[0]!, question: `Ситуація ${i + 1}: що станеться?` }));
  const seen: string[] = [];
  await page.route('**/api/games/1', (r) => r.fulfill({ json: card }));
  await page.route('**/api/games/1/content/quiz*', (r) => {
    const level = JSON.parse(new URL(r.request().url()).searchParams.get('settings') || '{}').level;
    seen.push(level);
    return r.fulfill({ json: { kind: 'quiz', status: 'ready', lang: 'uk', content: { kind: 'quiz', level, questions: bank } } });
  });
  await page.goto('/games/1?tab=quiz');
  await expect(page.getByTestId('quiz-start')).toContainText('Квіз з правил, 8 питань');
  await expect(page.getByTestId('quiz-bank')).toHaveCount(0);   // the size of the bank is not shown (Vadym)
  await page.getByTestId('quiz-level').getByText('Знавець').click();
  await expect(page.getByTestId('quiz-level-hint')).toContainText('Винятки');
  await expect.poll(() => seen.includes('expert')).toBe(true);
  expect(seen[0]).toBe('basic');
  await shot(page, 'levels');
});

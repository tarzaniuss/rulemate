import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';
import { boldRanges, hasMarkdown, lineRuns, parseBlocks } from '../src/utils/answerMarkdown';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));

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

// ---- pure parser unit tests ----
test('parser: blocks, lists, headings, bold ranges, raw offsets', () => {
  const text = '# Title\nA\nB\n\n1. one\n2) two\n- x\n• y\n**Hi** there';
  expect(hasMarkdown('plain text\n\nmore')).toBe(false);
  expect(hasMarkdown(text)).toBe(true);
  const b = parseBlocks(text);
  expect(b.map((x) => x.type)).toEqual(['p', 'p', 'ol', 'ul', 'p']);
  const ol = b[2] as { type: 'ol'; startNo: number; items: { start: number; end: number }[] };
  expect(ol.items.map((i) => text.slice(i.start, i.end))).toEqual(['one', 'two']);
  expect(boldRanges('a **b** c **d', { start: 0, end: 13 }).bold).toEqual([[4, 5]]); // unpaired ** stays literal
});

test('parser: span crossing a bold boundary yields runs with offsets of the raw text', () => {
  const text = 'Ab **cd** ef';
  const runs = lineRuns(text, { start: 0, end: text.length }, [{ start: 0, end: 10 }]);
  expect(runs.map((r) => [text.slice(r.a, r.b), r.bold, r.hidden, r.span])).toEqual([
    ['Ab ', false, false, 0],
    ['**', false, true, 0],
    ['cd', true, false, 0],
    ['**', false, true, 0],
    [' ', false, false, 0],
    ['ef', false, false, null],
  ]);
});

// ---- rendering ----
async function ask(page: Page, answer: string, spans: [number, number, number[]][], nCit = 3) {
  const ans = fixture('ask_answer.json');
  ans.answer = answer;
  ans.refusal = false;
  ans.continues = null;
  ans.auto_documents = [];
  ans.citations = Array.from({ length: nCit }, (_, i) => cit(`Quote ${i + 1}.`, i + 1));
  ans.citation_spans = spans.map(([start, end, citation_indexes]) => ({ start, end, citation_indexes }));
  await page.route('**/api/games/1', (r) => r.fulfill({ json: fixture('game_card.json') }));
  await page.route('**/api/games/1/ask', (r) => r.fulfill({ json: ans }));
  await page.goto('/games/1?tab=ask');
  await page.getByTestId('ask-input').fill('Як грати?');
  await page.getByTestId('ask-input').press('Enter');
  await expect(page.getByTestId('answer')).toBeVisible();
}

test('bold, list and chips: markers stay after span ends, hover/active work', async ({ page }) => {
  const a = '**Мета.** Разом знайти ліки.\n\n**Хід.** Зробіть дії:\n1. Зробити 4 дії.\n2. Взяти 2 карти.\n- Заразити міста.';
  const at = (s: string) => a.indexOf(s);
  const s1 = 'Разом знайти ліки.';
  const s2 = 'Зробити 4 дії.';
  const s3 = 'Взяти 2 карти.';
  await ask(page, a, [
    [at(s1), at(s1) + s1.length, [0]],
    [at(s2), at(s2) + s2.length, [1]],
    [at(s3), at(s3) + s3.length, [2]],
  ]);
  const md = page.getByTestId('answer-md');
  await expect(md.locator('strong')).toHaveText(['Мета.', 'Хід.']);
  await expect(md).not.toContainText('**');
  await expect(md.locator('ol > li')).toHaveCount(2);
  await expect(md.locator('ul > li')).toHaveCount(1);
  await expect(page.getByTestId('cite-chip')).toHaveCount(3);
  await expect(md.locator('ol > li').first().getByTestId('cite-chip')).toHaveAttribute('data-index', '1');
  await page.getByTestId('cite-chip').nth(1).hover();
  await expect(page.getByTestId('answer-span').nth(1)).toHaveAttribute('data-hot', 'true');
  await expect(page.getByTestId('answer-span').nth(0)).not.toHaveAttribute('data-hot', 'true');
});

test('span crossing bold boundary and line end renders without losing text; chip once', async ({ page }) => {
  const a = 'Ab **cd** ef.\nNext line.';
  await ask(page, a, [[0, a.length, [0]]]);
  const md = page.getByTestId('answer-md');
  await expect(md).toContainText('Ab cd ef.');
  await expect(md).toContainText('Next line.');
  await expect(page.getByTestId('cite-chip')).toHaveCount(1);
  await expect(page.getByTestId('answer-span')).toHaveCount(2);
  await expect(md.locator('strong')).toHaveText('cd');
});

test('html is escaped, no elements created', async ({ page }) => {
  await ask(page, '**<b>x</b>** <script>window.__x=1</script> <img src=x onerror="window.__x=1">\n- <i>li</i>', []);
  const md = page.getByTestId('answer-md');
  await expect(md).toContainText('<script>window.__x=1</script>');
  await expect(md).toContainText('<b>x</b>');
  await expect(md.locator('script, img, i, b')).toHaveCount(0);
  expect(await page.evaluate(() => (window as unknown as { __x?: number }).__x)).toBeUndefined();
});

test('plain answers keep the old rendering (no md wrapper)', async ({ page }) => {
  await ask(page, 'Просто текст.\n\nДругий абзац.', [[0, 12, [0]]]);
  await expect(page.getByTestId('answer-md')).toHaveCount(0);
  await expect(page.getByTestId('cite-chip')).toHaveCount(1);
});

for (const width of [1280, 390]) {
  test(`overview answer screenshot ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: width === 390 ? 800 : 900 });
    const a =
      '**Мета.** Разом знайти ліки від 4 хвороб, поки вони не поширились світом.\n\n' +
      '**Підготовка.** Покладіть поле, розкладіть міста та роздайте ролі гравцям.\n\n' +
      '**Хід.** Кожен гравець у свій хід:\n1. Зробити 4 дії.\n2. Взяти 2 карти.\n3. Заразити міста.\n\n' +
      '**Кінець.** Перемога після відкриття всіх ліків, поразка — при спалахах чи нестачі карт.';
    const span = (s: string, ci: number): [number, number, number[]] => [a.indexOf(s), a.indexOf(s) + s.length, [ci]];
    await ask(page, a, [
      span('Разом знайти ліки від 4 хвороб, поки вони не поширились світом.', 0),
      span('Покладіть поле, розкладіть міста та роздайте ролі гравцям.', 1),
      span('Зробити 4 дії.', 2),
      span('Перемога після відкриття всіх ліків', 0),
    ]);
    await expect(page.getByTestId('cite-chip')).toHaveCount(4);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
    await page.screenshot({ path: resolve(process.cwd(), `../../reports/ui/answer-markdown-${width}.png`), fullPage: true });
  });
}

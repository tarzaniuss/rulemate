import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const shot = (page: Page, name: string) => page.screenshot({ path: resolve(process.cwd(), `../../reports/ui/${name}.png`) });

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

const QUOTES = ['Exact quote on the page', 'Approximate quote on the page', 'Chunk quote on the page', 'Unknown quote on the page', 'Corrected quote on the page'];

function pageSvg(w: number, h: number, n: number): string {
  const lines = Array.from({ length: 44 }, (_, i) => `<text x='70' y='${60 + i * 16}' font-size='11' font-family='Georgia,serif' fill='#222'>Page ${n} line ${i + 1}: some rules text goes here.</text>`).join('');
  return `<svg xmlns='http://www.w3.org/2000/svg' width='${w}' height='${h}' viewBox='0 0 612 792'><rect width='612' height='792' fill='#fdfcf8'/>${lines}</svg>`;
}

const R = [{ x0: 70, y0: 140, x1: 440, y1: 153 }];
const BODY: Record<string, object> = {
  [QUOTES[0]!]: { rects: R, page: 3, requested_page: 3, page_corrected: false, kind: 'exact', page_size: [612, 792] },
  [QUOTES[1]!]: { rects: R, page: 3, requested_page: 3, page_corrected: false, kind: 'approx', coverage: 0.62, page_size: [612, 792] },
  [QUOTES[2]!]: { rects: [{ x0: 60, y0: 120, x1: 550, y1: 260 }], page: 3, requested_page: 3, page_corrected: false, kind: 'chunk', page_size: [612, 792] },
  [QUOTES[3]!]: { rects: [], page: 3, requested_page: 3, page_corrected: false, kind: 'none', page_size: [612, 792] },
  [QUOTES[4]!]: { rects: R, page: 4, requested_page: 3, page_corrected: true, kind: 'exact', page_size: [612, 792] },
};

async function mock(page: Page) {
  const card = fixture('game_card.json');
  const ans = fixture('ask_answer.json');
  ans.answer = 'One. Two. Three. Four. Five.';
  ans.refusal = false;
  ans.citations = QUOTES.map((q) => cit(q, 3));
  ans.citation_spans = [0, 1, 2, 3, 4].map((i) => ({ start: i * 5, end: i * 5 + 4, citation_indexes: [i] }));
  ans.continues = null;
  ans.auto_documents = [];
  await page.route('**/api/games/1', (r) => r.fulfill({ json: card }));
  await page.route('**/api/games/1/ask', (r) => r.fulfill({ json: ans }));
  await page.route('**/api/games/1/conversations', (r) => r.fulfill({ json: [] }));
  await page.route('**/api/documents/*/highlight*', (r) => {
    const q = new URL(r.request().url()).searchParams.get('quote') ?? '';
    return r.fulfill({ json: BODY[q] });
  });
  const images: string[] = [];
  await page.route('**/api/documents/*/page-image*', (r) => {
    const u = new URL(r.request().url());
    images.push(u.search);
    const s = Number(u.searchParams.get('scale') ?? '1');
    return r.fulfill({ body: pageSvg(612 * s, 792 * s, Number(u.searchParams.get('page'))), contentType: 'image/svg+xml' });
  });
  await page.route('**/api/documents/*/pdf', (r) => r.fulfill({ status: 404, body: '' }));
  return { images };
}

test.use({ viewport: { width: 1280, height: 900 } });

test('highlight kinds: exact, approx, chunk, none, corrected page', async ({ page }) => {
  const { images } = await mock(page);
  await page.goto('/games/1?tab=ask');
  await page.getByTestId('ask-input').fill('How do highlights look?');
  await page.getByTestId('ask-input').press('Enter');
  await expect(page.getByTestId('answer')).toBeVisible();
  await page.getByTestId('cite-chip').first().click();
  const cards = page.getByTestId('panel-card');
  await expect(cards).toHaveCount(5);
  const grp = page.getByTestId('panel-group');

  const open = async (i: number) => {
    await cards.nth(i).click();
    await expect(cards.nth(i)).toHaveAttribute('data-active', 'true');
  };

  // exact: solid outline
  const exact = grp.getByTestId('panel-highlight-rect');
  await expect(exact).toHaveAttribute('data-kind', 'exact');
  await expect(exact).toHaveCSS('border-top-style', 'solid');
  await expect(grp.getByTestId('panel-kind-notes')).toHaveCount(0);

  // approx: dashed + label with coverage tooltip
  await open(1);
  const approx = grp.getByTestId('panel-highlight-rect');
  await expect(approx).toHaveAttribute('data-kind', 'approx');
  await expect(approx).toHaveCSS('border-top-style', 'dashed');
  await expect(approx).toHaveCSS('border-top-width', '2px');
  await expect(grp.getByTestId('panel-kind-approx')).toHaveText('≈ місце приблизне');
  await expect(grp.getByTestId('panel-kind-approx')).toHaveAttribute('title', /62%/);

  // chunk: thin dashed
  await open(2);
  const chunk = grp.getByTestId('panel-highlight-rect');
  await expect(chunk).toHaveCSS('border-top-style', 'dashed');
  await expect(chunk).toHaveCSS('border-top-width', '1px');
  await expect(grp.getByTestId('panel-kind-chunk')).toHaveText('ця частина сторінки');

  // none: no rects, whole page, caption, quote text still shown
  await open(3);
  await expect(grp.getByTestId('panel-highlight-rect')).toHaveCount(0);
  await expect(grp.getByTestId('panel-no-highlight')).toHaveText('Точне місце не визначено');
  await expect(cards.nth(3).getByTestId('panel-text')).toContainText('Unknown quote');
  await expect(grp.getByTestId('panel-page-image')).toBeVisible();
  const box = (await grp.getByTestId('panel-excerpt-box').boundingBox())!;
  expect(box.height / box.width).toBeGreaterThan(1.2); // whole portrait page, not the top crop

  // corrected page: asked 3, shown 4
  await open(4);
  await expect(grp.getByTestId('panel-title')).toContainText('с. 4');
  await expect(grp.getByTestId('panel-corrected')).toHaveText('сторінку уточнено');
  await expect(grp.getByTestId('panel-corrected')).toHaveAttribute('title', 'цитата знайдена на сусідній сторінці');
  await expect(grp.getByTestId('panel-highlight-rect')).toHaveCount(1);
  expect(images.some((q) => new URLSearchParams(q).get('page') === '4')).toBe(true);
  await shot(page, 'redesign-highlight-kinds-1280');

  // rules viewer opened from the corrected card lands on page 4 with the highlight
  await grp.getByTestId('panel-open-page').click();
  await expect(page.getByTestId('rules-viewer')).toHaveAttribute('data-page', '4');
  await expect(page.getByTestId('highlight-rect')).toHaveCount(1);
});

test('rules viewer: approx label and none caption', async ({ page }) => {
  await mock(page);
  const href = (q: string) => `/games/1?tab=rules&doc=catan-base&page=3&quote=${encodeURIComponent(q)}`;
  await page.goto(href(QUOTES[1]!));
  await expect(page.getByTestId('highlight-rect')).toHaveAttribute('data-kind', 'approx');
  await expect(page.getByTestId('highlight-kind-approx')).toHaveText('приблизне місце');
  await page.goto(href(QUOTES[3]!));
  await expect(page.getByTestId('rules-page-image')).toBeVisible();
  await expect(page.getByTestId('highlight-rect')).toHaveCount(0);
  await expect(page.getByTestId('highlight-failed')).toHaveText('Точне місце не визначено');
});

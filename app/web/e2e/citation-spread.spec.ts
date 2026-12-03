import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

// A two-page spread (one PDF page = two printed pages): the excerpt must be a crop of the right half, never the whole page.
const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const shot = (page: Page, name: string) => page.screenshot({ path: resolve(process.cwd(), `../../reports/ui/${name}.png`) });

const PS = [750.66, 566.41];
const QA = 'Spread quote on the left page';
const QB = 'Spread quote on the right page';
// geometry measured on the real uploaded rulebook: one block box / 14 line boxes
const A_RECTS = [{ x0: 55, y0: 60, x1: 192, y1: 173 }];
const B_RECTS = Array.from({ length: 14 }, (_, i) => ({ x0: 558, y0: 106 + 12 * i, x1: 695, y1: 115 + 12 * i }));
const BODY: Record<string, object> = {
  [QA]: { rects: A_RECTS, page: 3, requested_page: 3, page_corrected: false, kind: 'exact', page_size: PS },
  [QB]: { rects: B_RECTS, page: 2, requested_page: 2, page_corrected: false, kind: 'exact', page_size: PS },
};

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

function spreadSvg(w: number, h: number): string {
  const col = (x: number) =>
    Array.from({ length: 30 }, (_, i) => `<text x='${x}' y='${70 + i * 12}' font-size='9' fill='#222'>x ${x} line ${i + 1} of the rules text</text>`).join('');
  return `<svg xmlns='http://www.w3.org/2000/svg' width='${w}' height='${h}' viewBox='0 0 ${PS[0]} ${PS[1]}'><rect width='${PS[0]}' height='${PS[1]}' fill='#fdfcf8'/><line x1='375' y1='0' x2='375' y2='566' stroke='#bbb'/>${col(55)}${col(558)}</svg>`;
}

async function mock(page: Page) {
  const ans = fixture('ask_answer.json');
  ans.answer = 'One. Two.';
  ans.refusal = false;
  ans.citations = [cit(QA, 3), cit(QB, 2)];
  ans.citation_spans = [0, 1].map((i) => ({ start: i * 5, end: i * 5 + 4, citation_indexes: [i] }));
  ans.continues = null;
  ans.auto_documents = [];
  await page.route('**/api/games/1', (r) => r.fulfill({ json: fixture('game_card.json') }));
  await page.route('**/api/games/1/ask', (r) => r.fulfill({ json: ans }));
  await page.route('**/api/games/1/conversations', (r) => r.fulfill({ json: [] }));
  await page.route('**/api/documents/*/highlight*', (r) => {
    const q = new URL(r.request().url()).searchParams.get('quote') ?? '';
    return r.fulfill({ json: BODY[q] });
  });
  await page.route('**/api/documents/*/page-image*', (r) => {
    const s = Number(new URL(r.request().url()).searchParams.get('scale') ?? '1');
    return r.fulfill({ body: spreadSvg(PS[0]! * s, PS[1]! * s), contentType: 'image/svg+xml' });
  });
  await page.route('**/api/documents/*/pdf', (r) => r.fulfill({ status: 404, body: '' }));
}

test.use({ viewport: { width: 1280, height: 900 } });

test('spread: the excerpt is a crop of one half, not the whole page', async ({ page }) => {
  await mock(page);
  await page.goto('/games/1?tab=ask');
  await page.getByTestId('ask-input').fill('Spread?');
  await page.getByTestId('ask-input').press('Enter');
  await expect(page.getByTestId('answer')).toBeVisible();
  await page.getByTestId('cite-chip').first().click();
  await expect(page.getByTestId('panel-page-tab')).toHaveCount(2);

  for (const [i, expectHalf] of [[0, 'left'], [1, 'right']] as const) {
    if (i > 0) await page.getByTestId('panel-page-tab').nth(i).click();
    await expect(page.locator(`[data-testid="panel-card"][data-index="${i}"]`)).toHaveAttribute('data-active', 'true');
    const card = page.getByTestId('panel-group');
    await expect(card.getByTestId('panel-highlight-rect').first()).toBeVisible();
    const box = (await card.getByTestId('panel-excerpt-box').boundingBox())!;
    const img = (await card.getByTestId('panel-page-image').boundingBox())!;
    // the full page image is much taller than the visible crop (crop is under 60% of the page height)
    expect(box.height).toBeLessThan(img.height * 0.6);
    // and only one half of the width is visible
    expect(box.width).toBeLessThan(img.width * 0.55);
    // the visible window starts at the left edge of the image (left half) or at its middle (right half)
    const shiftX = (box.x - img.x) / img.width;
    if (expectHalf === 'left') expect(shiftX).toBeLessThan(0.05);
    else expect(shiftX).toBeGreaterThan(0.45);
    // every highlight box lies inside the visible window
    const rects = card.getByTestId('panel-highlight-rect');
    for (let k = 0; k < (await rects.count()); k++) {
      const rb = (await rects.nth(k).boundingBox())!;
      expect(rb.x).toBeGreaterThanOrEqual(box.x - 1);
      expect(rb.x + rb.width).toBeLessThanOrEqual(box.x + box.width + 1);
      expect(rb.y).toBeGreaterThanOrEqual(box.y - 1);
      expect(rb.y + rb.height).toBeLessThanOrEqual(box.y + box.height + 1);
    }
    await shot(page, `spread-citation-${expectHalf}-1280`);
  }
});

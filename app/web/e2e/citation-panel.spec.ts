import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const shot = (page: Page, name: string) =>
  page.screenshot({ path: resolve(process.cwd(), `../../reports/ui/${name}.png`) });

const cit = (quote: string, page: number, tr: string | null, chunk_id: string | null = null) => ({
  chunk_id,
  document_id: 'catan-base',
  page,
  quote,
  verified: true,
  page_match: true,
  expansion_title: null,
  quote_translation: tr,
  translation_checked: tr ? true : null,
});

const LOREM = [
  'Setup. Each player draws five cards from the draw pile and keeps them hidden.',
  'The starting player is chosen by the youngest player, who rolls both dice.',
  'Place the robber on the desert hex. It stays there until a seven is rolled.',
  'Each player places two settlements and two roads on the board, in turn order.',
  'The second settlement gives one resource card for every hex next to it.',
  'On your turn, roll the dice. All players collect resources from matching hexes.',
  'After the roll you may trade, build, or play one development card.',
  'A settlement gives one card, a city gives two cards of the same resource.',
  'The first player to reach ten victory points on their turn wins the game.',
  'If a seven is rolled, nobody collects resources and the robber is moved.',
  'Players with more than seven cards must discard half of their hand.',
  'The player who moved the robber steals one random card from a neighbour.',
];

function pageSvg(w: number, h: number): string {
  const lines = Array.from({ length: 44 }, (_, i) => {
    const y = 60 + i * 16;
    return `<text x='70' y='${y}' font-size='11' font-family='Georgia,serif' fill='#222'>${LOREM[i % LOREM.length]}</text>`;
  }).join('');
  return `<svg xmlns='http://www.w3.org/2000/svg' width='${w}' height='${h}' viewBox='0 0 612 792'><rect width='612' height='792' fill='#fdfcf8'/>${lines}</svg>`;
}

async function mock(page: Page) {
  const card = fixture('game_card.json');
  const ans = fixture('ask_answer.json');
  const first = 'Each player draws five cards.';
  const second = 'Then the turn passes left.';
  ans.answer = `${first} ${second} Unmarked tail.`;
  ans.refusal = false;
  ans.citations = [
    cit('Each player draws five cards from the draw pile', 3, 'Кожен гравець бере п’ять карт із колоди добору й тримає їх закритими.', 'chunk-aaa'),
    cit('The starting player is chosen by the youngest player', 4, 'Першого гравця обирає наймолодший гравець, який кидає обидва кубики.', 'chunk-bbb'),
    cit('Place the robber on the desert hex', 5, null),
    cit('Each player places two settlements', 4, 'Кожен гравець ставить два поселення.'),
  ];
  ans.citation_spans = [
    { start: 0, end: first.length, citation_indexes: [0] },
    { start: first.length + 1, end: first.length + 1 + second.length, citation_indexes: [1] },
  ];
  ans.continues = null;
  ans.auto_documents = [];
  await page.route('**/api/games/1', (r) => r.fulfill({ json: card }));
  await page.route('**/api/games/1/ask', (r) => r.fulfill({ json: ans }));
  await page.route('**/api/games/1/conversations', (r) => r.fulfill({ json: [] }));
  const hlUrls: string[] = [];
  await page.route('**/api/documents/*/highlight*', (r) => {
    hlUrls.push(r.request().url());
    const q = new URL(r.request().url()).searchParams.get('quote') ?? '';
    const row = Math.max(0, LOREM.findIndex((l) => l.startsWith(q.slice(0, 14))));
    const y = 60 + row * 16 - 10;
    return r.fulfill({
      json: {
        rects: [
          { x0: 70, y0: y, x1: 440, y1: y + 13 },
          { x0: 70, y0: y + 16, x1: 300, y1: y + 29 },
        ],
        page: 3,
        page_size: [612, 792],
      },
    });
  });
  const images: string[] = [];
  await page.route('**/api/documents/*/page-image*', (r) => {
    const u = new URL(r.request().url());
    images.push(u.search);
    const s = Number(u.searchParams.get('scale') ?? '1');
    return r.fulfill({ body: pageSvg(612 * s, 792 * s), contentType: 'image/svg+xml' });
  });
  await page.route('**/api/documents/*/pdf', (r) => r.fulfill({ status: 404, body: '' }));
  return { images, hlUrls };
}

async function ask(page: Page, q = 'How do I start?') {
  await page.getByTestId('ask-input').fill(q);
  await page.getByTestId('ask-input').press('Enter');
}

test.describe('desktop', () => {
  test.use({ viewport: { width: 1280, height: 800 } });

  test('panel: hidden until a citation is activated; cards; sync; esc; pin; resize; lightbox; open page', async ({ page }) => {
    const { images, hlUrls } = await mock(page);
    await page.goto('/games/1?tab=ask');
    await ask(page);
    await expect(page.getByTestId('answer')).toBeVisible();
    await expect(page.getByTestId('citation-panel')).toHaveCount(0);
    const chatW = (await page.getByTestId('ask-panel').boundingBox())!.width;

    // a quote mark opens the panel on the page of that quote; the page's quotes are listed under one picture
    await page.getByTestId('cite-chip').nth(1).click();
    const panel = page.getByTestId('citation-panel');
    await expect(panel).toBeVisible();
    await expect(page.getByTestId('panel-heading')).toContainText('Цитати відповіді (4)');
    await expect(page.getByTestId('panel-pages-count')).toHaveText('з 3 сторінок');
    await expect(page.getByTestId('panel-page-tab')).toHaveText(['с. 3', 'с. 4 · 2', 'с. 5']);
    await expect(page.getByTestId('panel-page-tab').nth(1)).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('panel-card')).toHaveCount(2);
    await expect(page.getByTestId('panel-card').nth(0)).toHaveAttribute('data-active', 'true');
    await expect(panel).toHaveAttribute('data-width', '500');
    await expect(page.getByTestId('panel-title')).toHaveText('Catan Rules, с. 4');
    expect((await page.getByTestId('ask-panel').boundingBox())!.width).toBeLessThan(chatW);
    // translation first; the original on demand
    const active = page.locator('[data-testid="panel-card"][data-active]');
    await expect(active.getByTestId('panel-text')).toContainText('Першого гравця');
    await active.getByTestId('panel-original-toggle').click();
    await expect(active.getByTestId('panel-original')).toContainText('The starting player');
    await active.getByTestId('panel-original-toggle').click();
    await expect(active.getByTestId('panel-text')).toContainText('Першого гравця');
    // high-res request (>= 2x) and highlight drawn once for the page
    await expect(page.getByTestId('panel-group').getByTestId('panel-highlight-rect')).toHaveCount(2);
    // chunk_id is passed to /highlight only for citations that have one
    const byQuote = (q: string) => hlUrls.filter((u) => new URL(u).searchParams.get('quote')?.startsWith(q));
    expect(byQuote('The starting player').length).toBeGreaterThan(0);
    for (const u of byQuote('The starting player')) expect(new URL(u).searchParams.get('chunk_id')).toBe('chunk-bbb');
    for (const u of byQuote('Each player draws')) expect(new URL(u).searchParams.get('chunk_id')).toBe('chunk-aaa');
    for (const u of byQuote('Place the robber')) expect(u).not.toContain('chunk_id');
    expect(images.some((q) => Number(new URLSearchParams(q).get('scale')) >= 2.4)).toBe(true);
    await shot(page, 'redesign-chat-panel-1280');

    // another quote of the same page becomes active on click
    await page.getByTestId('panel-card').nth(1).click();
    await expect(page.getByTestId('panel-card').nth(1)).toHaveAttribute('data-active', 'true');
    // a page tab switches the page and marks its sentence in the answer
    await page.getByTestId('panel-page-tab').nth(0).click();
    await expect(page.getByTestId('panel-title')).toHaveText('Catan Rules, с. 3');
    await expect(page.getByTestId('answer-span').nth(0)).toHaveAttribute('data-hot', 'true');
    await page.getByTestId('cite-chip').nth(1).click();
    await expect(page.getByTestId('panel-title')).toHaveText('Catan Rules, с. 4');

    // the page chips under the answer open the panel on that page
    await expect(page.getByTestId('quote-page-chip')).toHaveText(['Сторінка 3 · 1 цитата', 'Сторінка 4 · 2 цитати', 'Сторінка 5 · 1 цитата']);

    // lightbox: click on the page picture; Esc closes only the lightbox
    await page.getByTestId('panel-zoom').click();
    await expect(page.getByTestId('lightbox-excerpt')).toBeVisible();
    await expect(page.getByTestId('lightbox-excerpt').getByTestId('panel-highlight-rect')).toHaveCount(2);
    await page.keyboard.press('Escape');
    await expect(page.getByTestId('lightbox-excerpt')).toHaveCount(0);
    await expect(panel).toBeVisible();

    // Esc closes the panel
    await page.keyboard.press('Escape');
    await expect(panel).toHaveCount(0);

    // pinned panel survives the next question, an unpinned one closes
    await page.getByTestId('cite-chip').nth(0).click();
    await expect(panel).toBeVisible();
    await page.getByTestId('panel-pin').click();
    await expect(page.getByTestId('panel-pin')).toHaveAttribute('aria-pressed', 'true');
    await ask(page, 'Second question');
    await expect(page.getByTestId('answer')).toHaveCount(2);
    await expect(panel).toBeVisible();
    await page.getByTestId('panel-pin').click();
    await ask(page, 'Third question');
    await expect(page.getByTestId('answer')).toHaveCount(3);
    await expect(panel).toHaveCount(0);

    // resize by dragging the edge, persisted
    await page.getByTestId('cite-chip').nth(0).click();
    const handle = page.getByTestId('panel-resize');
    const hb = (await handle.boundingBox())!;
    await page.mouse.move(hb.x + 4, hb.y + 200);
    await page.mouse.down();
    await page.mouse.move(hb.x - 96, hb.y + 200, { steps: 4 });
    await page.mouse.up();
    await expect(panel).toHaveAttribute('data-width', '600');
    expect(await page.evaluate(() => localStorage.getItem('rulemate.panelWidth.v2'))).toBe('600');
    await page.reload();
    await ask(page);
    await page.getByTestId('cite-chip').nth(0).click();
    await expect(page.getByTestId('citation-panel')).toHaveAttribute('data-width', '600');

    // close with the cross
    await page.getByTestId('panel-close').click();
    await expect(page.getByTestId('citation-panel')).toHaveCount(0);

    // open the page from a card, then come back to the chat with the panel restored
    await page.getByTestId('quote-page-chip').nth(0).click();
    await page.getByTestId('panel-open-page').click();
    await expect(page.getByTestId('rules-viewer')).toHaveAttribute('data-page', '3');
    await expect(page.getByTestId('citation-panel')).toHaveCount(0);
    await page.getByTestId('back-to-chat').click();
    await expect(page.getByTestId('tab-ask')).toHaveAttribute('aria-selected', 'true');
    await expect(page.getByTestId('citation-panel')).toBeVisible();
  });

  test('panel: dark theme screenshot', async ({ page }) => {
    await mock(page);
    await page.addInitScript(() => localStorage.setItem('mantine-color-scheme-value', 'dark'));
    await page.goto('/games/1?tab=ask');
    await ask(page);
    await page.getByTestId('cite-chip').nth(1).click();
    await expect(page.getByTestId('panel-group').getByTestId('panel-highlight-rect')).toHaveCount(2);
    await shot(page, 'redesign-chat-panel-dark-1280');
  });
});

test.describe('phone', () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test('bottom sheet: list scrolls inside, handle swipe and Esc close', async ({ page }) => {
    await mock(page);
    await page.goto('/games/1?tab=ask');
    await ask(page);
    await page.getByTestId('cite-chip').nth(0).click();
    const sheet = page.getByTestId('citation-panel');
    await expect(sheet).toHaveAttribute('data-mode', 'sheet');
    await expect(page.getByTestId('panel-group').getByTestId('panel-highlight-rect')).toHaveCount(2);
    await expect(page.getByTestId('panel-handle')).toBeVisible();
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    await shot(page, 'redesign-sheet-390');

    await page.keyboard.press('Escape');
    await expect(sheet).toHaveCount(0);

    await page.getByTestId('cite-chip').nth(0).click();
    await expect(sheet).toBeVisible();
    const hb = (await page.getByTestId('panel-handle').boundingBox())!;
    await page.mouse.move(hb.x + hb.width / 2, hb.y + 6);
    await page.mouse.down();
    await page.mouse.move(hb.x + hb.width / 2, hb.y + 200, { steps: 5 });
    await page.mouse.up();
    await expect(sheet).toHaveCount(0);

    await page.getByTestId('cite-chip').nth(0).click();
    await page.getByTestId('panel-close').click();
    await expect(sheet).toHaveCount(0);
  });
});

test.describe('highlight visibility', () => {
  test.use({ viewport: { width: 1280, height: 800 } });

  test('outline contrasts with a yellow page', async ({ page }) => {
    await mock(page);
    const yellow = '#ffe94a';
    await page.route('**/api/documents/*/page-image*', (r) => {
      const s = Number(new URL(r.request().url()).searchParams.get('scale') ?? '1');
      const svg = pageSvg(612 * s, 792 * s).replace('#fdfcf8', yellow);
      return r.fulfill({ body: svg, contentType: 'image/svg+xml' });
    });
    await page.goto('/games/1?tab=ask');
    await ask(page);
    await page.getByTestId('cite-chip').nth(1).click();
    const rect = page.getByTestId('panel-group').getByTestId('panel-highlight-rect').first();
    await expect(rect).toBeVisible();
    const css = await rect.evaluate((el) => {
      const s = getComputedStyle(el);
      return { color: s.borderTopColor, width: s.borderTopWidth, style: s.borderTopStyle };
    });
    expect(css.style).toBe('solid');
    expect(css.width).toBe('2px');
    expect(css.color).not.toBe('rgb(255, 233, 74)');
    expect(css.color).toBe('rgb(232, 89, 12)');
    await expect(page.getByTestId('panel-group').getByTestId('panel-dim')).toBeVisible();
    await shot(page, 'redesign-chat-panel-1280');
  });
});

test.describe('no layout shift', () => {
  test.use({ viewport: { width: 1280, height: 800 } });

  test('cards and scroll position stay put while excerpts load slowly', async ({ page }) => {
    await mock(page);
    let n = 0;
    const delay = () => new Promise((res) => setTimeout(res, 400 + ((n++ * 379) % 800)));
    const pending = { v: 0 };
    await page.route('**/api/documents/*/highlight*', async (r) => {
      pending.v++;
      await delay();
      const q = new URL(r.request().url()).searchParams.get('quote') ?? '';
      const row = Math.max(0, LOREM.findIndex((l) => l.startsWith(q.slice(0, 14))));
      const y = 60 + row * 16 - 10;
      await r.fulfill({
        json: { rects: [{ x0: 70, y0: y, x1: 440, y1: y + 13 }], page: 3, page_size: [612, 792] },
      });
      pending.v--;
    });
    await page.route('**/api/documents/*/page-image*', async (r) => {
      pending.v++;
      await delay();
      const s = Number(new URL(r.request().url()).searchParams.get('scale') ?? '1');
      await r.fulfill({ body: pageSvg(612 * s, 792 * s), contentType: 'image/svg+xml' });
      pending.v--;
    });
    await page.goto('/games/1?tab=ask');
    await ask(page);
    await expect(page.getByTestId('answer')).toBeVisible();
    await page.waitForTimeout(1500); // a person needs a moment to click; highlight geometry is prefetched meanwhile
    await page.getByTestId('cite-chip').nth(1).click();
    await expect(page.getByTestId('panel-card')).toHaveCount(2);
    const snap = () =>
      page.evaluate(() => {
        const list = document.querySelector('[data-testid="panel-list"]')!;
        const top = list.getBoundingClientRect().top;
        return {
          scroll: list.scrollTop,
          tops: [...document.querySelectorAll('[data-testid="panel-card"]')].map((c) => c.getBoundingClientRect().top - top),
        };
      });
    const before = await snap();
    await expect(page.getByTestId('panel-page-image').first()).toBeVisible({ timeout: 10000 });
    await page.waitForTimeout(2500);
    expect(pending.v).toBe(0);
    const after = await snap();
    expect(after.scroll).toBeCloseTo(before.scroll, 0);
    after.tops.forEach((tp, i) => expect(Math.abs(tp - before.tops[i]!)).toBeLessThanOrEqual(1));
  });
});

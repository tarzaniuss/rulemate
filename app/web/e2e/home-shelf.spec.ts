import { test, expect, type Page } from '@playwright/test';
import { signIn } from './signin';

const SVG =
  "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='200' height='300'><rect width='200' height='300' fill='%23446'/></svg>";

const games = [
  { game_id: 1, slug: 'catan', title: 'Catan', status: 'ready', documents_count: 3, pages_total: 40, is_custom: false, cover_url: SVG, cover_source: 'bgg', min_players: 3, max_players: 4, playing_time: 90 },
  { game_id: 2, slug: 'mine', title: 'Моя настілка', status: 'preparing', documents_count: 1, pages_total: 12, is_custom: true, is_public: false },
  { game_id: 3, slug: 'bad', title: 'Зламана', status: 'failed', documents_count: 1, pages_total: 2, is_custom: false },
  { game_id: 4, slug: 'wing', title: 'Wingspan', status: 'ready', documents_count: 1, pages_total: 20, is_custom: false, cover_url: 'http://localhost:1/broken.jpg' },
];
const recent = [
  { id: 11, game_id: 1, game_title: 'Catan', last_question: 'Скільки карт у розбійника?', updated_at: new Date(Date.now() - 3600_000).toISOString() },
];

async function mock(page: Page, list: unknown[], conv: unknown[] | number) {
  await signIn(page); // the continue row and "My games" are for an account
  await page.route('**/api/games', (r) =>
    r.request().method() === 'GET' ? r.fulfill({ json: list }) : r.fallback(),
  );
  let header = '';
  await page.route('**/api/conversations*', (r) => {
    header = r.request().headers()['x-client-id'] ?? '';
    return typeof conv === 'number' ? r.fulfill({ status: conv, json: {} }) : r.fulfill({ json: conv });
  });
  await page.route('**/api/games/*', (r) => r.fulfill({ status: 404, json: {} }));
  return () => header;
}

test('shelf: covers, fallback tiles, continue row, add tile, bgg footer', async ({ page }) => {
  const header = await mock(page, games, recent);
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1 })).toContainText('Запитайте про правила');
  await expect(page.getByTestId('library-card')).toHaveCount(4);
  await expect(page.getByTestId('library').getByTestId('cover-img')).toHaveCount(1); // the broken one falls back
  await expect(page.getByTestId('continue-card').getByTestId('cover-img')).toHaveCount(1);
  await expect(page.getByTestId('library').getByTestId('cover-tile')).toHaveCount(3);
  await expect(page.getByTestId('shelf-common').getByTestId('library-card').first()).toContainText('3–4 гравці · 90 хв');
  await expect(page.getByTestId('card-status')).toHaveCount(2);
  await expect(page.getByTestId('shelf-mine').getByTestId('library-card')).toHaveText(/Моя настілка/);
  await expect(page.getByTestId('card-menu')).toHaveCount(1);
  await expect(page.getByTestId('add-pdf')).toBeVisible();
  await expect(page.getByTestId('bgg-footer')).toContainText('Powered by BGG');
  await expect(page.getByTestId('bgg-footer').getByRole('link')).toHaveAttribute('href', 'https://boardgamegeek.com');
  await expect(page.getByTestId('continue-card')).toHaveCount(1);
  await expect(page.getByTestId('continue-card')).toContainText('Скільки карт у розбійника?');
  expect(header()).toMatch(/[0-9a-f-]{36}/);
  await page.screenshot({ path: '../../reports/ui/home-shelf-1280.png', fullPage: true });
  await page.evaluate(() => localStorage.setItem('mantine-color-scheme-value', 'dark'));
  await page.reload();
  await expect(page.getByTestId('library-card')).toHaveCount(4);
  await page.screenshot({ path: '../../reports/ui/home-shelf-dark-1280.png', fullPage: true });
  await page.evaluate(() => localStorage.removeItem('mantine-color-scheme-value'));
  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();
  await expect(page.getByTestId('library-card')).toHaveCount(4);
  await page.screenshot({ path: '../../reports/ui/home-shelf-390.png', fullPage: true });
  await page.getByTestId('continue-card').click();
  await expect(page).toHaveURL(/\/games\/1\?conversation=11$/);
});

test('no covers: no footer; continue row hidden on failure', async ({ page }) => {
  await mock(page, games.slice(1, 3), 500);
  await page.goto('/');
  await expect(page.getByTestId('library-card')).toHaveCount(2);
  await expect(page.getByTestId('bgg-footer')).toHaveCount(0);
  await expect(page.getByTestId('continue-row')).toHaveCount(0);
  await page.getByTestId('add-pdf').click();
  await expect(page.getByTestId('drop-zone')).toBeVisible();
});

const box = (w: number, h: number, title: string, c: string) =>
  `data:image/svg+xml;utf8,${encodeURIComponent(
    `<svg xmlns='http://www.w3.org/2000/svg' width='${w}' height='${h}'><rect width='${w}' height='${h}' fill='${c}'/><rect x='6' y='6' width='${w - 12}' height='${h - 12}' fill='none' stroke='white' stroke-width='3'/><text x='${w / 2}' y='${h / 2}' font-size='${Math.round(w / 8)}' font-weight='bold' fill='white' text-anchor='middle' font-family='sans-serif'>${title}</text></svg>`,
  )}`;

test('shelf: uniform 2:3 tiles; screenshots', async ({ page }) => {
  const list = [
    { game_id: 1, slug: 'w', title: 'Wingspan', status: 'ready', documents_count: 1, pages_total: 9, is_custom: false, cover_url: box(400, 300, 'WINGSPAN', '#2d6a8f'), cover_thumb_url: box(100, 75, 'WING', '#2d6a8f'), min_players: 1, max_players: 5, playing_time: 70 },
    { game_id: 2, slug: 't', title: 'Terraforming Mars', status: 'ready', documents_count: 1, pages_total: 9, is_custom: false, cover_url: box(300, 300, 'TERRAFORMING', '#a14a2a'), cover_thumb_url: box(100, 100, 'TERRA', '#a14a2a') },
    { game_id: 3, slug: 'd', title: 'Dominion', status: 'ready', documents_count: 1, pages_total: 9, is_custom: false, cover_url: box(200, 300, 'DOMINION', '#5a3b8c'), cover_thumb_url: box(80, 120, 'DOM', '#5a3b8c') },
    { game_id: 4, slug: 's', title: 'Scythe', status: 'ready', documents_count: 1, pages_total: 9, is_custom: false, cover_url: box(420, 260, 'SCYTHE', '#3d7a4a'), cover_thumb_url: box(105, 65, 'SCYTHE', '#3d7a4a') },
  ];
  await mock(page, list, [{ id: 11, game_id: 1, game_title: 'Wingspan', last_question: 'Скільки яєць?', updated_at: new Date().toISOString() }]);
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto('/');
  await expect(page.getByTestId('library-card')).toHaveCount(4);
  const cells = page.getByTestId('library-card');
  await expect(async () => {
    const sq = await page.getByTestId('library').locator('[data-testid=cover-img], [data-testid=cover-tile]').evaluateAll((els) => els.map((e) => { const r = e.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; }));
    expect(sq.length).toBe(4);
    for (const [w, h] of sq) expect(Math.abs(h / w - 1.5)).toBeLessThan(0.02);
    expect(new Set(sq.map((x) => x[0])).size).toBe(1);
  }).toPass();
  await expect(cells.first().locator('img')).toHaveCSS('object-fit', 'cover');
  await page.screenshot({ path: '../../reports/ui/redesign-home-1280.png', fullPage: true });
  await page.evaluate(() => localStorage.setItem('mantine-color-scheme-value', 'dark'));
  await page.reload();
  await expect(page.getByTestId('library-card')).toHaveCount(4);
  await page.screenshot({ path: '../../reports/ui/redesign-home-dark-1280.png', fullPage: true });
  await page.evaluate(() => localStorage.removeItem('mantine-color-scheme-value'));
  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();
  await expect(page.getByTestId('library-card')).toHaveCount(4);
  await page.screenshot({ path: '../../reports/ui/redesign-home-390.png', fullPage: true });
});

test('shelf: the small BGG picture shows at once, the full cover replaces it when loaded', async ({ page }) => {
  const list = [{ ...games[0], cover_url: 'https://img.test/full.jpg', cover_thumb_url: 'https://img.test/thumb.png' }];
  await mock(page, list, []);
  let release: () => void = () => undefined;
  const fullHeld = new Promise<void>((r) => (release = r));
  await page.route('https://img.test/thumb.png', (r) => r.fulfill({ body: Buffer.from(decodeURIComponent(SVG.split(',')[1]!)), contentType: 'image/svg+xml' }));
  await page.route('https://img.test/full.jpg', async (r) => {
    await fullHeld;                       // the big original is slow
    return r.fulfill({ body: Buffer.from(decodeURIComponent(SVG.split(',')[1]!)), contentType: 'image/svg+xml' });
  });
  await page.goto('/');
  const card = page.getByTestId('library').getByTestId('cover-img');
  await expect(card.getByTestId('cover-preview')).toBeVisible();
  await expect(card).not.toHaveAttribute('data-loaded', 'true');
  release();
  await expect(card).toHaveAttribute('data-loaded', 'true');
  await expect(card.getByTestId('cover-preview')).toHaveCount(0);
});

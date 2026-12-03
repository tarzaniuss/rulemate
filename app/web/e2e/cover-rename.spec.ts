import { test, expect, type Route } from '@playwright/test';
import { signIn } from './signin';

const svg = (label: string, color: string) =>
  `data:image/svg+xml;utf8,${encodeURIComponent(
    `<svg xmlns='http://www.w3.org/2000/svg' width='300' height='400'><rect width='300' height='400' fill='${color}'/><text x='150' y='210' font-size='34' fill='white' text-anchor='middle' font-family='sans-serif'>${label}</text></svg>`,
  )}`;

const PAGE1 = svg('Page 1', '#5a3b8c');
const PAGE4 = svg('Page 4', '#2d6a8f');
// a 1x1 PNG: the file input only needs real image bytes
const PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
  'base64',
);

function mine(over: Record<string, unknown> = {}) {
  return {
    game_id: 2, slug: 'mine', title: 'Моя настілка', status: 'ready', documents_count: 1, pages_total: 9,
    is_custom: true, is_public: false, can_edit: true, cover_url: PAGE1, cover_thumb_url: PAGE1, cover_source: 'pdf',
    ...over,
  };
}

const card = {
  id: 2, slug: 'mine', title: 'Моя настілка', status: 'ready', is_public: false, job_id: null, ask_ready: true,
  classification_pending: false, profile: null, players: null, understanding: null,
  documents: {
    base: [{ id: 'mine-doc', title: 'Моя настілка', kind: 'standalone', role: 'base', language: 'uk', pages: 30, status: 'ready', classified_by: 'user', evidence_ok: null, evidence_quote: null, base_document_id: null, heavy: false, ocr: false }],
    expansion: [], appendix: [], compatible: [], unknown: [],
  },
};

test('library card menu: rename and change cover (PDF page or own image)', async ({ page }) => {
  await signIn(page);
  let item = mine();
  const calls: { method: string; url: string; body?: string }[] = [];
  await page.route('**/api/games', (r) => r.fulfill({ json: [
    { game_id: 1, slug: 'catan', title: 'Catan', status: 'ready', documents_count: 3, pages_total: 40, is_custom: false },
    item,
  ] }));
  await page.route('**/api/games/2', async (r: Route) => {
    const req = r.request();
    if (req.method() === 'PATCH') {
      const title = (req.postDataJSON() as { title: string }).title;
      calls.push({ method: 'PATCH', url: req.url(), body: title });
      item = { ...item, title };
      return r.fulfill({ json: { game_id: 2, title } });
    }
    return r.fulfill({ json: { ...card, title: item.title } });
  });
  await page.route('**/api/games/2/cover', async (r: Route) => {
    const req = r.request();
    calls.push({ method: req.method(), url: req.url(), body: req.postData() ?? undefined });
    item = mine({ title: item.title, cover_url: PAGE4, cover_thumb_url: PAGE4 });
    return r.fulfill({ json: { game_id: 2, cover_url: PAGE4, cover_source: 'pdf' } });
  });
  await page.route('**/api/games/2/cover/image', async (r: Route) => {
    calls.push({ method: 'POST', url: r.request().url() });
    item = mine({ title: item.title, cover_source: 'upload' });
    return r.fulfill({ json: { game_id: 2, cover_url: PAGE1, cover_source: 'upload' } });
  });
  await page.route('**/api/documents/mine-doc/page-thumb*', (r) => {
    const n = new URL(r.request().url()).searchParams.get('page');
    return r.fulfill({ contentType: 'image/svg+xml', body: Buffer.from(decodeURIComponent((n === '4' ? PAGE4 : PAGE1).split(',')[1])) });
  });

  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto('/');
  const myCard = page.getByTestId('shelf-mine').getByTestId('library-card');
  await expect(myCard).toHaveText(/Моя настілка/);
  await expect(page.getByTestId('bgg-footer')).toHaveCount(0);     // own covers are not BGG's

  // the catalogue game has no menu for a user; the own game has rename + cover
  await myCard.getByTestId('card-menu').click();
  await expect(page.getByTestId('card-rename')).toHaveText('Перейменувати');
  await expect(page.getByTestId('card-cover')).toHaveText('Змінити обкладинку');
  await expect(page.getByTestId('card-cover')).toBeVisible();
  await page.waitForTimeout(300); // menu fade-in
  await page.screenshot({ path: '../../reports/ui/card-menu-edit-1280.png' });

  // rename
  await page.getByTestId('card-rename').click();
  const input = page.getByTestId('rename-input');
  await expect(input).toHaveValue('Моя настілка');
  await input.fill('   ');
  await expect(page.getByTestId('rename-save')).toBeDisabled();
  await input.fill('x'.repeat(121));
  await expect(page.getByTestId('rename-save')).toBeDisabled();
  await input.fill('  Нова   назва ');
  await page.screenshot({ path: '../../reports/ui/rename-modal-1280.png' });
  await page.getByTestId('rename-save').click();
  await expect(myCard).toHaveText(/Нова назва/);
  expect(calls.find((c) => c.method === 'PATCH')?.body).toBe('Нова назва');

  // cover from a PDF page
  await myCard.getByTestId('card-menu').click();
  await page.getByTestId('card-cover').click();
  const pages = page.getByTestId('cover-page');
  await expect(pages).toHaveCount(12);
  await page.getByTestId('cover-more').click();
  await expect(pages).toHaveCount(30);
  await expect(page.getByTestId('cover-more')).toHaveCount(0);
  await expect(page.getByTestId('cover-save')).toBeDisabled();
  await pages.nth(3).click();
  await expect(pages.nth(3)).toHaveAttribute('aria-pressed', 'true');
  await page.screenshot({ path: '../../reports/ui/cover-modal-pdf-1280.png' });
  await page.getByTestId('cover-save').click();
  await expect(page.getByTestId('cover-modal')).toHaveCount(0);
  const put = calls.find((c) => c.method === 'PUT');
  expect(put && JSON.parse(put.body ?? '{}')).toEqual({ page: 4 });
  await expect(myCard.getByTestId('cover-img').locator('img')).toHaveAttribute('src', PAGE4);

  // own image: wrong type is refused in the browser, a PNG is sent
  await myCard.getByTestId('card-menu').click();
  await page.getByTestId('card-cover').click();
  await page.getByText('Своє зображення').click();
  await page.getByTestId('cover-file').setInputFiles({ name: 'x.gif', mimeType: 'image/gif', buffer: Buffer.from('GIF89a') });
  await expect(page.getByTestId('cover-error')).toHaveText('Підходять лише JPG, PNG або WEBP');
  await page.getByTestId('cover-file').setInputFiles({ name: 'box.png', mimeType: 'image/png', buffer: PNG });
  await expect(page.getByTestId('cover-preview')).toBeVisible();
  await expect(page.getByTestId('cover-error')).toHaveCount(0);
  await page.screenshot({ path: '../../reports/ui/cover-modal-file-1280.png' });
  await page.getByTestId('cover-save').click();
  await expect(page.getByTestId('cover-modal')).toHaveCount(0);
  expect(calls.some((c) => c.url.endsWith('/cover/image'))).toBe(true);

  // reset to the automatic cover
  await myCard.getByTestId('card-menu').click();
  await page.getByTestId('card-cover').click();
  await page.getByTestId('cover-reset').click();
  await expect(page.getByTestId('cover-modal')).toHaveCount(0);
  expect(calls.some((c) => c.method === 'DELETE')).toBe(true);

  // phone width
  await page.setViewportSize({ width: 390, height: 844 });
  await myCard.getByTestId('card-menu').click();
  await page.getByTestId('card-cover').click();
  await expect(page.getByTestId('cover-page').first()).toBeVisible();
  await page.screenshot({ path: '../../reports/ui/cover-modal-390.png' });
});

test('no edit items without can_edit', async ({ page }) => {
  await signIn(page);
  await page.route('**/api/games', (r) => r.fulfill({ json: [mine({ can_edit: false, is_custom: false })] }));
  await page.goto('/');
  await page.getByTestId('card-menu').click();
  await expect(page.getByTestId('card-remove')).toBeVisible();
  await expect(page.getByTestId('card-rename')).toHaveCount(0);
  await expect(page.getByTestId('card-cover')).toHaveCount(0);
});

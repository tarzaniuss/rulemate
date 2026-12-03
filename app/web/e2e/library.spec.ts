import { test, expect } from '@playwright/test';
import { signIn } from './signin';

const games = [
  { game_id: 1, slug: 'catan', title: 'Catan', status: 'ready', documents_count: 3, pages_total: 40, is_custom: false },
  { game_id: 2, slug: 'mine', title: 'Моя настілка', status: 'preparing', documents_count: 1, pages_total: 12, is_custom: true, is_public: false },
  { game_id: 3, slug: 'bad', title: 'Зламана', status: 'failed', documents_count: 1, pages_total: 2, is_custom: false },
];

test('library cards, upload, errors, delete', async ({ page }) => {
  await signIn(page);
  let list = [...games];
  await page.route('**/api/games', (route) => {
    if (route.request().method() === 'GET') return route.fulfill({ json: list });
    return route.fallback();
  });
  await page.route('**/api/games/upload', (route) =>
    route.fulfill({ json: { game_id: 7, job_id: 'j1' } }),
  );
  await page.route('**/api/games/2', (route) => {
    if (route.request().method() === 'DELETE') {
      list = list.filter((g) => g.game_id !== 2);
      return route.fulfill({ status: 204 });
    }
    return route.fulfill({ status: 404, json: {} });
  });
  await page.route('**/api/games/7', (route) => route.fulfill({ status: 404, json: {} }));

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  const cards = page.getByTestId('library-card');
  await expect(cards).toHaveCount(3);
  await expect(page.getByTestId('shelf-mine').getByTestId('library-card')).toHaveText(/Моя настілка/);
  await expect(page.getByTestId('card-menu')).toHaveCount(1);
  await page.screenshot({ path: '../../reports/ui/library-390.png' });
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.screenshot({ path: '../../reports/ui/library-1280.png' });

  await page.getByTestId('add-pdf').click();
  await page.getByTestId('file-input').setInputFiles({ name: 'a.txt', mimeType: 'text/plain', buffer: Buffer.from('x') });
  await expect(page.getByTestId('upload-error')).toContainText('Це не PDF');
  await expect(page.getByTestId('upload-submit')).toBeDisabled();

  await page.getByTestId('file-input').setInputFiles({
    name: 'My_game.pdf',
    mimeType: 'application/pdf',
    buffer: Buffer.from('%PDF-1.4 test'),
  });
  await expect(page.getByTestId('upload-title')).toHaveValue('My game');
  await page.screenshot({ path: '../../reports/ui/library-modal-1280.png' });
  await page.getByTestId('upload-submit').click();
  await expect(page).toHaveURL(/\/games\/7$/);

  await page.goto('/');
  await page.getByTestId('card-menu').click();
  await page.getByTestId('card-delete').click();
  await expect(page.getByText('Видалити гру і файл?')).toBeVisible();
  await page.getByTestId('confirm-delete').click();
  await expect(cards).toHaveCount(2);
});

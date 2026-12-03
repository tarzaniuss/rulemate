import { test, expect } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { signIn } from './signin';

const fx = (name: string) =>
  JSON.parse(readFileSync(resolve('..', 'backend', 'rulesapp', 'fixtures', name), 'utf8'));

test('search cat, see Catan, open game page', async ({ page }) => {
  const queries: string[] = [];
  await page.route('**/api/catalog/search*', (route) => {
    queries.push(new URL(route.request().url()).searchParams.get('q') ?? '');
    return route.fulfill({ json: fx('catalog_search.json') });
  });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await page.getByTestId('search-input').fill('c');
  await page.waitForTimeout(500);
  expect(queries).toHaveLength(0);
  await page.getByTestId('search-input').fill('cat');
  await expect(page.getByTestId('result').first()).toContainText('Catan');
  await expect(page.getByTestId('result').first()).toContainText('Відкрити');
  await expect(page.getByTestId('results')).toContainText('Підготуємо за ~2 хв');
  await expect(page.getByTestId('results')).toContainText('Не вдалося');
  await page.screenshot({ path: '../../reports/ui/home-search-390.png' });
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.screenshot({ path: '../../reports/ui/home-search-1280.png' });
  await page.getByTestId('result').first().click();
  await expect(page).toHaveURL(/\/games\/1$/);
});

test('new game triggers create and navigates', async ({ page }) => {
  await signIn(page);
  await page.route('**/api/catalog/search*', (route) =>
    route.fulfill({ json: fx('catalog_search.json') }),
  );
  let body = '';
  await page.route('**/api/games', (route) => {
    body = route.request().postData() ?? '';
    return route.fulfill({ json: fx('create_game.json') });
  });
  await page.goto('/');
  await page.getByTestId('search-input').fill('cat');
  await page.getByText('Catan Junior').click();
  await expect(page).toHaveURL(/\/games\/1$/);
  expect(body).toContain('catan-junior');
  expect(JSON.parse(body).lang).toBe('uk');
});

test('new game request carries the UI language (en)', async ({ page }) => {
  await signIn(page);
  await page.route('**/api/catalog/search*', (route) =>
    route.fulfill({ json: fx('catalog_search.json') }),
  );
  let body = '';
  await page.route('**/api/games', (route) => {
    body = route.request().postData() ?? '';
    return route.fulfill({ json: fx('create_game.json') });
  });
  await page.goto('/');
  await page.getByTestId('lang-switch').getByText('EN').click();
  await page.getByTestId('search-input').fill('cat');
  await page.getByText('Catan Junior').click();
  await expect(page).toHaveURL(/\/games\/1$/);
  expect(JSON.parse(body).lang).toBe('en');
});

test('shows error state', async ({ page }) => {
  await page.route('**/api/catalog/search*', (route) => route.fulfill({ status: 500, json: {} }));
  await page.goto('/');
  await page.getByTestId('search-input').fill('cat');
  await expect(page.getByText('Не вдалося виконати пошук')).toBeVisible();
});

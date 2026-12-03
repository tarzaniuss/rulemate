import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

// Accounts (DECISIONS 35): the guest sees the common library only; signing in shows "My games", the profile menu,
// history; the server side is mocked.
const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const out = (n: string) => resolve(process.cwd(), `../../reports/ui/${n}.png`);

const PUBLIC = { game_id: 1, slug: 'catan', title: 'Catan', status: 'ready', documents_count: 3, pages_total: 40, is_custom: false, is_public: true };
const PRIVATE = { game_id: 2, slug: 'mine', title: 'Моя настілка', status: 'ready', documents_count: 1, pages_total: 12, is_custom: true, is_public: false };
const ME = { id: 7, email: 'olia@example.com', name: 'Оля', is_admin: false };

async function mock(page: Page) {
  const st = { me: null as typeof ME | null, state: {} as Record<string, unknown>, puts: [] as string[], body: null as unknown };
  await page.route('**/api/auth/me', (r) => r.fulfill({ json: st.me }));
  await page.route('**/api/auth/register', (r) => {
    st.body = r.request().postDataJSON();
    st.me = ME;
    return r.fulfill({ json: ME });
  });
  await page.route('**/api/auth/login', (r) => {
    const b = r.request().postDataJSON() as { password: string };
    if (b.password !== 'right password') return r.fulfill({ status: 401, json: { detail: 'bad_credentials' } });
    st.me = ME;
    return r.fulfill({ json: ME });
  });
  await page.route('**/api/auth/logout', (r) => {
    st.me = null;
    return r.fulfill({ status: 204 });
  });
  await page.route('**/api/me/state', (r) => r.fulfill({ json: st.state }));
  await page.route('**/api/me/state/*', (r) => {
    st.puts.push(decodeURIComponent(r.request().url().split('/').pop()!));
    return r.fulfill({ status: 204 });
  });
  await page.route('**/api/games', (r) =>
    r.request().method() === 'GET' ? r.fulfill({ json: st.me ? [PRIVATE, PUBLIC] : [PUBLIC] }) : r.fallback(),
  );
  await page.route('**/api/conversations*', (r) => r.fulfill({ json: [] }));
  return st;
}

for (const width of [1280, 390]) {
  test(`guest: common library, adding asks to sign in; register shows My games ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const st = await mock(page);
    await page.goto('/');
    await expect(page.getByTestId('sign-in')).toBeVisible();
    await expect(page.getByTestId('shelf-mine')).toHaveCount(0);
    await expect(page.getByTestId('library-card')).toHaveCount(1);
    await page.getByTestId('add-pdf').click();
    await expect(page.getByTestId('auth-reason')).toContainText('Ваші ігри бачите лише ви');
    await page.screenshot({ path: out(`auth-login-${width}`) });
    // a wrong password says so
    await page.getByTestId('auth-email').fill('olia@example.com');
    await page.getByTestId('auth-password').fill('wrong one!');
    await page.getByTestId('auth-submit').click();
    await expect(page.getByTestId('auth-error')).toContainText('Неправильний email або пароль');
    // registration: short password is caught before sending
    await page.getByTestId('auth-switch').click();
    await page.getByTestId('auth-name').fill('Оля');
    await page.getByTestId('auth-password').fill('short');
    await page.getByTestId('auth-submit').click();
    await expect(page.getByTestId('auth-error')).toContainText('щонайменше 8');
    await page.getByTestId('auth-password').fill('right password');
    await page.getByTestId('auth-submit').click();
    await expect(page.getByTestId('auth-modal')).toHaveCount(0);
    expect(st.body).toEqual({ email: 'olia@example.com', password: 'right password', name: 'Оля' });
    // signed in: the initial in the header, "My games" with the private game, then the common library
    await expect(page.getByTestId('profile-button')).toContainText('О');
    await expect(page.getByTestId('shelf-mine').getByTestId('library-card')).toHaveCount(1);
    await expect(page.getByTestId('shelf-mine')).toContainText('Моя настілка');
    await expect(page.getByTestId('shelf-common').getByTestId('library-card')).toHaveCount(1);
    await page.screenshot({ path: out(`auth-shelves-${width}`), fullPage: true });
    // settings follow the account
    await page.getByTestId('theme-toggle').click();
    await expect.poll(() => st.puts).toContain('settings');
    // sign out: back to the guest view
    await page.getByTestId('profile-button').click();
    await expect(page.getByTestId('profile-menu')).toContainText('olia@example.com');
    await page.getByTestId('sign-out').click();
    await expect(page.getByTestId('sign-in')).toBeVisible();
    await expect(page.getByTestId('shelf-mine')).toHaveCount(0);
  });
}

test('sign-in: account settings are applied (language)', async ({ page }) => {
  const st = await mock(page);
  st.state = { settings: { lang: 'en', theme: 'dark' } };
  await page.goto('/');
  await page.getByTestId('sign-in').click();
  await page.getByTestId('auth-email').fill('olia@example.com');
  await page.getByTestId('auth-password').fill('right password');
  await page.getByTestId('auth-submit').click();
  await expect(page.getByTestId('sign-in')).toHaveCount(0);
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  await expect(page.getByTestId('theme-toggle')).toHaveAttribute('data-scheme', 'dark');
});

test('guest: game sidebar offers sign-in for history', async ({ page }) => {
  await mock(page);
  await page.route('**/api/games/1', (r) => r.fulfill({ json: fixture('game_card.json') }));
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto('/games/1?tab=ask');
  await expect(page.getByTestId('history-guest')).toBeVisible();
  await page.getByTestId('history-sign-in').click();
  await expect(page.getByTestId('auth-reason')).toContainText('розмови зберігалися');
});

for (const width of [1280, 390]) {
  test(`profile: rename and change password ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const st = await mock(page);
    st.me = ME;
    const calls: { url: string; body: unknown }[] = [];
    await page.route('**/api/me', (r) => {
      const b = r.request().postDataJSON() as { name: string };
      calls.push({ url: 'me', body: b });
      st.me = { ...ME, name: b.name };
      return r.fulfill({ json: st.me });
    });
    await page.route('**/api/me/password', (r) => {
      const b = r.request().postDataJSON() as { current: string; new: string };
      calls.push({ url: 'password', body: b });
      if (b.current !== 'right password') return r.fulfill({ status: 403, json: { detail: 'wrong_password' } });
      return r.fulfill({ json: st.me });
    });
    await page.goto('/');
    await page.getByTestId('profile-button').click();
    await page.getByTestId('profile-link').click();
    await expect(page).toHaveURL(/\/profile$/);
    await expect(page.getByTestId('profile-email')).toHaveText('olia@example.com');
    // name
    await page.getByTestId('profile-name-input').fill('Ольга');
    await page.getByTestId('profile-name-save').click();
    await expect(page.getByTestId('profile-name-msg')).toHaveText("Ім'я збережено");
    await expect(page.getByTestId('profile-button')).toContainText('О');
    // password: short, wrong current, then right
    await page.getByTestId('profile-current').fill('wrong one!');
    await page.getByTestId('profile-new').fill('short');
    await page.getByTestId('profile-password-save').click();
    await expect(page.getByTestId('profile-password-msg')).toContainText('щонайменше 8');
    await page.getByTestId('profile-new').fill('a brand new pass');
    await page.getByTestId('profile-password-save').click();
    await expect(page.getByTestId('profile-password-msg')).toHaveText('Поточний пароль неправильний');
    await page.getByTestId('profile-current').fill('right password');
    await page.getByTestId('profile-password-save').click();
    await expect(page.getByTestId('profile-password-msg')).toContainText('Пароль змінено');
    await expect(page.getByTestId('profile-current')).toHaveValue('');
    expect(calls.map((c) => c.url)).toEqual(['me', 'password', 'password']);
    await page.screenshot({ path: out(`profile-${width}`), fullPage: true });
  });
}

test('profile: a guest is asked to sign in', async ({ page }) => {
  await mock(page);
  await page.goto('/profile');
  await expect(page.getByTestId('profile-guest')).toBeVisible();
});

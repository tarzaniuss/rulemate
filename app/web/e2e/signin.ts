import type { Page } from '@playwright/test';

export const TEST_USER = { id: 7, email: 'olia@example.com', name: 'Оля', is_admin: false };

/** Mocks a signed-in account (DECISIONS 35): adding games, history lists and the "My games" shelf need one. */
export async function signIn(page: Page, user = TEST_USER) {
  await page.route('**/api/auth/me', (r) => r.fulfill({ json: user }));
  await page.route('**/api/me/state', (r) => r.fulfill({ json: {} }));
  await page.route('**/api/me/state/*', (r) => r.fulfill({ status: 204 }));
}

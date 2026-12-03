import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const out = (n: string) => resolve(process.cwd(), `../../reports/ui/${n}.png`);

for (const width of [1280, 390]) {
  test(`follow-up chips appear under the last answer and ask the question ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const asked: string[] = [];
    let fu = 0;
    await page.route('**/api/games/1', (r) => r.fulfill({ json: fixture('game_card.json') }));
    await page.route('**/api/games/1/ask', async (r) => {
      asked.push(r.request().postDataJSON().question);
      const ans = fixture('ask_answer.json');
      ans.message_id = 100 + asked.length;
      await r.fulfill({ json: ans });
    });
    await page.route('**/api/messages/*/followups', async (r) => {
      fu += 1;
      const id = Number(r.request().url().split('/').at(-2));
      await r.fulfill({ json: { message_id: id, questions: [`Що буде, якщо карти закінчаться? (${id})`, 'Чи можна обміняти карти?'] } });
    });
    await page.goto('/games/1?tab=ask');
    await expect(page.getByTestId('quick-chips')).toBeVisible();
    await page.getByTestId('quick-chip').first().click();
    await expect(page.getByTestId('followup-chip')).toHaveCount(2);
    await expect(page.getByTestId('quick-chips')).toHaveCount(0);
    await page.screenshot({ path: out(`followups-${width}`), fullPage: true });
    await page.getByTestId('followup-chip').first().click();
    await expect.poll(() => asked.length).toBe(2);
    expect(asked[1]).toBe('Що буде, якщо карти закінчаться? (101)');
    // only the newest answer carries chips
    await expect(page.getByTestId('followup-chips')).toHaveCount(1);
    await expect(page.getByTestId('followup-chip').first()).toContainText('(102)');
    expect(fu).toBe(2);
  });
}

test('a refusal gets no follow-up chips', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  let fu = 0;
  await page.route('**/api/games/1', (r) => r.fulfill({ json: fixture('game_card.json') }));
  await page.route('**/api/games/1/ask', (r) => r.fulfill({ json: { ...fixture('ask_answer.json'), refusal: true } }));
  await page.route('**/api/messages/*/followups', (r) => {
    fu += 1;
    return r.fulfill({ json: { message_id: 1, questions: ['x?'] } });
  });
  await page.goto('/games/1?tab=ask');
  await page.getByTestId('ask-input').fill('Щось дивне');
  await page.getByTestId('ask-input').press('Enter');
  await expect(page.getByTestId('turn')).toHaveCount(1);
  await page.waitForTimeout(300);
  expect(fu).toBe(0);
  await expect(page.getByTestId('followup-chips')).toHaveCount(0);
});

import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';
import { signIn } from './signin';

/** 'New conversation' lives in the sidebar on wide screens and above the chat on phones. */
async function newChat(page: import('@playwright/test').Page) {
  const side = page.getByTestId('sidebar-new-conversation');
  if (await side.isVisible()) await side.click();
  else await page.getByTestId('new-conversation').click();
}

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const shot = (page: Page, name: string) =>
  page.screenshot({
    path: resolve(process.cwd(), `../../reports/ui/S3.3-${name}-${page.viewportSize()!.width}.png`),
    fullPage: true,
  });

async function mock(page: Page) {
  await page.route('**/api/games/1', (r) => r.fulfill({ json: fixture('game_card.json') }));
  const bodies: { question: string; document_ids: string[]; conversation_id?: number | null }[] = [];
  const feedback: { url: string; body: unknown }[] = [];
  await page.route('**/api/games/1/ask', (r) => {
    const body = r.request().postDataJSON();
    bodies.push(body);
    const refuse = /harbor/i.test(body.question) && !body.document_ids.includes('catan-seafarers');
    return r.fulfill({ json: fixture(refuse ? 'ask_refusal.json' : 'ask_answer.json') });
  });
  await page.route('**/api/messages/*/feedback', (r) => {
    feedback.push({ url: r.request().url(), body: r.request().postDataJSON() });
    return r.fulfill({ json: { ok: true, message_id: 101 } });
  });
  return { bodies, feedback };
}

async function run(page: Page) {
  const { bodies, feedback } = await mock(page);
  await page.goto('/games/1?tab=ask');
  const input = page.getByTestId('ask-input');
  await input.fill('How do I get resources?');
  await input.press('Enter');
  const cit = page.getByTestId('quote-pages');
  await expect(cit).toContainText('Сторінка 5 · 1 цитата');
  await expect(page.getByTestId('timing').first()).toContainText(/⏱ 3[,.]6 (с|s)/);
  await page.getByTestId('timing').first().hover();
  await expect(page.getByRole('tooltip')).toContainText(/Пошук 0,4 с · Модель 3,1 с · токени 2\s900 → 210/);
  await page.mouse.move(0, 0);
  await shot(page, 'answer');

  await expect(page.getByTestId('thumb-up')).toHaveCount(0);       // rating removed (Vadym, 2026-11-30): not used
  await expect(page.getByTestId('copy-answer').first()).toBeVisible();
  expect(feedback.length).toBe(0);

  await input.fill('How do harbors work?');
  await input.press('Enter');
  await expect(page.getByTestId('refusal')).toContainText('У правилах гри цього не знайдено');
  await expect(page.getByTestId('fallback-banner')).toBeVisible();
  await expect(page.getByTestId('understood-as')).toBeVisible();
  await page.getByTestId('timing').last().hover();
  await expect(page.getByRole('tooltip')).toContainText(/Переписування 0,2 с/);
  expect(bodies[1].conversation_id).toBe(11);
  await shot(page, 'refusal');
  await page.getByTestId('have-it').click();
  await expect(page.getByTestId('answer')).toHaveCount(3);
  expect(bodies[2].document_ids).toContain('catan-seafarers');
  await expect(page.getByTestId('doc-catan-seafarers')).toHaveAttribute('aria-pressed', 'true');

  await newChat(page);
  await expect(page.getByTestId('turn')).toHaveCount(0);
}

test('ask: answer with citation, refusal with hint, copy button', async ({ page }) => {
  await run(page);
});

test.describe('mobile', () => {
  test.use({ viewport: { width: 390, height: 844 } });
  test('ask on mobile', async ({ page }) => {
    await run(page);
  });
});

test('ask: history survives rules round trip, back, reload; new conversation clears', async ({ page }) => {
  await signIn(page);
  const { bodies } = await mock(page);
  // the rules link reloads the page: the active conversation is reopened from the server
  await page.route('**/api/conversations/11', (r) =>
    r.fulfill({
      json: {
        id: 11,
        game_id: 1,
        title: 'T',
        messages: [
          { id: 1, role: 'user', text: 'How do I get resources?', created_at: '2026-01-01T00:00:00Z' },
          { id: 101, role: 'assistant', text: 'x', created_at: '2026-01-01T00:00:01Z', answer: fixture('ask_answer.json') },
        ],
      },
    }),
  );
  await page.goto('/games/1?tab=ask');
  const input = page.getByTestId('ask-input');
  await input.fill('How do I get resources?');
  await input.press('Enter');
  await expect(page.getByTestId('quote-page-chip').first()).toBeVisible();

  await page.getByTestId('quote-page-chip').first().click();
  await page.getByTestId('panel-open-page').click();
  await expect(page).toHaveURL(/tab=rules/);
  await page.getByTestId('tab-ask').click();
  await expect(page.getByTestId('question')).toHaveText('How do I get resources?');
  await expect(page.getByTestId('quote-page-chip').first()).toBeVisible();

  await page.getByTestId('quote-page-chip').first().click();
  await page.getByTestId('panel-open-page').click();
  await expect(page).toHaveURL(/tab=rules/);
  await page.goBack();
  await expect(page.getByTestId('question')).toHaveText('How do I get resources?');
  await expect(page.getByTestId('quote-page-chip').first()).toBeVisible();

  await page.reload();
  await expect(page.getByTestId('question')).toHaveText('How do I get resources?');
  await expect(page.getByTestId('quote-page-chip').first()).toBeVisible();

  await input.fill('Second question');
  await input.press('Enter');
  await expect(page.getByTestId('answer')).toHaveCount(2);
  expect(bodies[bodies.length - 1].conversation_id).toBe(11);

  await newChat(page);
  await expect(page.getByTestId('turn')).toHaveCount(0);
  await page.reload();
  await expect(page.getByTestId('turn')).toHaveCount(0);
  await input.fill('Third');
  await input.press('Enter');
  await expect(page.getByTestId('answer')).toHaveCount(1);
  expect(bodies[bodies.length - 1].conversation_id).toBeNull();
});

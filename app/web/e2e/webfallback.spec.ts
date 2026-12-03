import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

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
    path: resolve(process.cwd(), `../../reports/ui/webfb-${name}-${page.viewportSize()!.width}.png`),
    fullPage: true,
  });

const webAnswer = {
  answer: 'According to a forum thread, harbors let you trade 2:1.',
  lang: 'uk',
  refusal: false,
  sources: [
    { title: 'Harbors explained', url: 'https://boardgamegeek.com/thread/1', domain: 'boardgamegeek.com', kind: 'bgg', verified: true, source_type: 'forum_bgg', quote: 'Harbors trade 2:1.', quote_found: true },
    { title: 'Harbor trade rate', url: 'https://boardgames.stackexchange.com/q/2', domain: 'boardgames.stackexchange.com', kind: 'se', verified: false, source_type: 'qa_se', quote: 'Some paraphrase.', quote_found: false },
  ],
  label: 'unofficial',
  notice: 'Це неофіційна відповідь із відкритих джерел.',
  weak: true,
  cached: false,
  credits_used: 1,
  model: 'test-model',
  provider: 'x',
  fallback_used: false,
  timings: { total_s: 12.3 },
  tokens: { prompt: 100, completion: 20 },
  message_id: 201,
  conversation_id: 11,
};

async function mock(page: Page, opts: { available?: boolean; auto?: boolean; webStatus?: number; code?: string }) {
  await page.route('**/api/games/1', (r) => r.fulfill({ json: fixture('game_card.json') }));
  const calls = { web: 0, feedback: [] as string[] };
  await page.route('**/api/games/1/ask', (r) => {
    const base = fixture('ask_refusal.json');
    if (opts.available !== undefined) base.web_fallback_available = opts.available;
    if (opts.auto) base.web = webAnswer;
    return r.fulfill({ json: base });
  });
  await page.route('**/api/games/1/ask-web', (r) => {
    calls.web++;
    if (opts.webStatus && calls.web === 1) {
      return r.fulfill({ status: opts.webStatus, json: { detail: { code: opts.code, message: 'x' } } });
    }
    return r.fulfill({ json: webAnswer });
  });
  await page.route('**/api/messages/*/feedback', (r) => {
    calls.feedback.push(r.request().url());
    return r.fulfill({ json: { ok: true, message_id: 201 } });
  });
  return calls;
}

async function ask(page: Page) {
  await page.goto('/games/1?tab=ask');
  const input = page.getByTestId('ask-input');
  await input.fill('How do harbors work?');
  await input.press('Enter');
  await expect(page.getByTestId('refusal')).toBeVisible();
}

test('webfb: disabled shows nothing new', async ({ page }) => {
  await mock(page, {});
  await ask(page);
  await expect(page.getByTestId('web-search')).toHaveCount(0);
  await expect(page.getByTestId('web-answer')).toHaveCount(0);
  await page.unrouteAll({ behavior: 'ignoreErrors' });
  await mock(page, { available: false });
  await newChat(page);
  await page.getByTestId('ask-input').fill('How do harbors work?');
  await page.getByTestId('ask-input').press('Enter');
  await expect(page.getByTestId('refusal')).toBeVisible();
  await expect(page.getByTestId('web-search')).toHaveCount(0);
});

for (const vp of [{ width: 1280, height: 900 }, { width: 390, height: 844 }]) {
  test.describe(`webfb ${vp.width}`, () => {
    test.use({ viewport: vp });

    test('button -> consent -> answer with sources; remembered; reload keeps it', async ({ page }) => {
      const calls = await mock(page, { available: true });
      await ask(page);
      await expect(page.getByText('Питання буде надіслано в зовнішній пошук')).toBeVisible();
      await page.getByTestId('web-search').click();
      await expect(page.getByRole('dialog')).toContainText('Tavily');
      await page.getByTestId('web-consent-remember').check();
      await page.getByTestId('web-consent-ok').click();
      await expect(page.getByTestId('web-badge')).toHaveText('З інтернету · не з правил гри');
      await expect(page.getByText(/перевірено/i)).toHaveCount(0);
      await expect(page.getByTestId('web-source')).toHaveCount(2);
      const link = page.getByTestId('web-source').first().getByRole('link');
      await expect(link).toHaveAttribute('target', '_blank');
      await expect(link).toHaveAttribute('rel', 'noopener noreferrer');
      await expect(page.getByTestId('web-source-type')).toHaveText(['форум BGG', 'Stack Exchange']);
      await page.getByTestId('web-quote-toggle').first().click();
      await expect(page.getByTestId('web-quote-status')).toHaveText('Цитата знайдена на цій сторінці');
      await page.getByTestId('web-quote-toggle').nth(1).click();
      await expect(page.getByTestId('web-quote-status').nth(1)).toHaveText('Цитату на сторінці не знайдено');
      await expect(page.getByTestId('web-timing')).toHaveCount(0);
      await expect(page.getByTestId('timing')).toHaveCount(1);
      await expect(page.getByTestId('thumb-up')).toHaveCount(0);
      await expect(page.getByTestId('web-thumb-up')).toHaveCount(0);      // rating removed (2026-11-30)
      await expect(page.getByTestId('web-weak')).toBeVisible();
      await expect(page.getByTestId('web-notice')).toContainText('не перевірена видавцем');
      await expect(page.getByTestId('web-answer').getByTestId('quote-page-chip')).toHaveCount(0);
      await expect(page.getByTestId('web-search')).toHaveCount(0);
      await shot(page, 'answer');

      // the server returns the stored conversation: refusal + the web answer that followed it
      const refusal = fixture('ask_refusal.json');
      await page.route('**/api/conversations/11', (r) =>
        r.fulfill({
          json: {
            id: 11,
            game_id: 1,
            title: 'T',
            messages: [
              { id: 1, role: 'user', text: 'Q', created_at: '2026-01-01T00:00:00Z' },
              { id: refusal.message_id, role: 'assistant', text: 'x', created_at: '2026-01-01T00:00:01Z', answer: refusal },
              { id: 201, role: 'assistant', text: 'y', created_at: '2026-01-01T00:00:02Z', web_answer: webAnswer, web_for: refusal.message_id },
            ],
          },
        }),
      );
      await page.reload();
      await expect(page.getByTestId('web-badge')).toBeVisible();
      await expect(page.getByTestId('web-source')).toHaveCount(2);

      // second use: no modal
      await newChat(page);
      await page.getByTestId('ask-input').fill('Again?');
      await page.getByTestId('ask-input').press('Enter');
      await page.getByTestId('web-search').click();
      await expect(page.getByRole('dialog')).toHaveCount(0);
      await expect(page.getByTestId('web-badge')).toBeVisible();
      expect(calls.web).toBe(2);
    });
  });
}

test('webfb: 429 month, retry works', async ({ page }) => {
  const calls = await mock(page, { available: true, webStatus: 429, code: 'web_credits_exhausted' });
  await ask(page);
  await page.getByTestId('web-search').click();
  await page.getByTestId('web-consent-ok').click();
  await expect(page.getByTestId('web-error')).toContainText('на цей місяць');
  await page.getByTestId('web-retry').click();
  await expect(page.getByTestId('web-badge')).toBeVisible();
  expect(calls.web).toBe(2);
});

test('webfb: 429 day and 503', async ({ page }) => {
  await mock(page, { available: true, webStatus: 429, code: 'web_client_limit' });
  await ask(page);
  await page.getByTestId('web-search').click();
  await page.getByTestId('web-consent-ok').click();
  await expect(page.getByTestId('web-error')).toContainText('на сьогодні');
  await page.unrouteAll({ behavior: 'ignoreErrors' });
  await mock(page, { available: true, webStatus: 503, code: 'web_fallback_unavailable' });
  await page.route('**/api/games/1/ask-web', (r) => r.fulfill({ status: 503, json: { detail: { code: 'web_fallback_unavailable' } } }));
  await page.getByTestId('web-retry').click();
  await expect(page.getByTestId('web-error')).toContainText('тимчасово недоступний');
});

test('webfb: auto mode shows web answer without button', async ({ page }) => {
  await mock(page, { available: false, auto: true });
  await ask(page);
  await expect(page.getByTestId('web-badge')).toBeVisible();
  await expect(page.getByTestId('web-search')).toHaveCount(0);
});

for (const reason of ['off_topic', 'not_found']) {
  test(`webfb: reason ${reason} is a neutral note`, async ({ page }) => {
    await mock(page, { available: true });
    await page.route('**/api/games/1/ask-web', (r) =>
      r.fulfill({ json: { ...webAnswer, answer: '', sources: [], reason } }),
    );
    await ask(page);
    await page.getByTestId('web-search').click();
    await page.getByTestId('web-consent-ok').click();
    await expect(page.getByTestId('web-reason')).toContainText(
      reason === 'off_topic' ? 'не про цю гру' : 'не знайшов відповіді',
    );
    await expect(page.getByTestId('web-badge')).toHaveCount(0);
    await expect(page.getByTestId('web-source')).toHaveCount(0);
    if (reason === 'not_found') {
      await page.getByTestId('web-rephrase').click();
      await expect(page.getByTestId('ask-input')).toHaveValue('How do harbors work?');
    }
  });
}

test('ask: retry after network error keeps a single question', async ({ page }) => {
  await page.route('**/api/games/1', (r) => r.fulfill({ json: fixture('game_card.json') }));
  let n = 0;
  await page.route('**/api/games/1/ask', (r) => {
    n++;
    return n === 1 ? r.abort() : r.fulfill({ json: fixture('ask_refusal.json') });
  });
  await page.goto('/games/1?tab=ask');
  await page.getByTestId('ask-input').fill('How do harbors work?');
  await page.getByTestId('ask-input').press('Enter');
  await page.getByTestId('ask-retry').click();
  await expect(page.getByTestId('refusal')).toBeVisible();
  await expect(page.getByTestId('question')).toHaveCount(1);
});

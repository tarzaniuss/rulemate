import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const shot = (page: Page, name: string, full = false) =>
  page.screenshot({ path: resolve(process.cwd(), `../../reports/ui/${name}.png`), fullPage: full });

interface Conv {
  id: number;
  title: string | null;
  updated_at: string;
  message_count: number;
  last_question: string | null;
}

async function mock(page: Page) {
  const convs: Conv[] = [
    { id: 11, title: 'Як отримати ресурси', updated_at: '2026-10-18T10:00:00Z', message_count: 2, last_question: 'How do I get resources?' },
    { id: 12, title: null, updated_at: '2026-10-17T10:00:00Z', message_count: 2, last_question: 'Що таке порт?' },
  ];
  const seen = { clientIds: new Set<string>(), renamed: [] as unknown[], deleted: [] as string[], asked: [] as string[] };
  const note = (h: Record<string, string>) => {
    if (h['x-client-id']) seen.clientIds.add(h['x-client-id']);
  };
  await page.route('**/api/games/1', (r) => r.fulfill({ json: fixture('game_card.json') }));
  await page.route('**/api/games', (r) => {
    note(r.request().headers());
    return r.fulfill({
      json: [
        { game_id: 1, slug: 'catan', title: 'Catan', status: 'ready', documents_count: 3, pages_total: 40, is_custom: false },
        { game_id: 2, slug: 'azul', title: 'Azul', status: 'ready', documents_count: 1, pages_total: 8, is_custom: false },
      ],
    });
  });
  await page.route('**/api/games/1/conversations', (r) => {
    note(r.request().headers());
    return r.fulfill({ json: convs });
  });
  await page.route('**/api/conversations/*', (r) => {
    const req = r.request();
    note(req.headers());
    const id = Number(new URL(req.url()).pathname.split('/').pop());
    const c = convs.find((x) => x.id === id);
    if (!c) return r.fulfill({ status: 404, json: { detail: 'nope' } });
    if (req.method() === 'PATCH') {
      const body = req.postDataJSON() as { title: string };
      seen.renamed.push(body);
      c.title = body.title;
      return r.fulfill({ json: c });
    }
    if (req.method() === 'DELETE') {
      seen.deleted.push(String(id));
      convs.splice(convs.indexOf(c), 1);
      return r.fulfill({ status: 204, body: '' });
    }
    return r.fulfill({
      json: {
        id,
        game_id: 1,
        title: c.title,
        messages: [
          { id: id * 10, role: 'user', text: `Saved question ${id}`, created_at: '2026-10-18T10:00:00Z' },
          { id: id * 10 + 1, role: 'assistant', text: 'x', created_at: '2026-10-18T10:00:05Z', answer: fixture('ask_answer.json') },
        ],
      },
    });
  });
  await page.route('**/api/games/1/ask', (r) => {
    note(r.request().headers());
    seen.asked.push((r.request().postDataJSON() as { question: string }).question);
    return r.fulfill({ json: fixture('ask_answer.json') });
  });
  return { convs, seen };
}

test('history: list, open, rename, delete; client id sent', async ({ page }) => {
  const { seen } = await mock(page);
  await page.goto('/games/1?tab=ask');
  const items = page.getByTestId('conv-item');
  await expect(items).toHaveCount(2);
  await expect(items.first()).toContainText('Як отримати ресурси');
  await expect(items.nth(1)).toContainText('Що таке порт?'); // no title: last question

  await items.nth(1).getByTestId('conv-open').click();
  await expect(page.getByTestId('question')).toHaveText('Saved question 12');
  await expect(page.getByTestId('quote-pages')).toBeVisible();
  await expect(items.nth(1)).toHaveAttribute('data-active', 'true');

  await items.first().getByTestId('conv-menu').click();
  await page.getByTestId('conv-rename').click();
  await page.getByTestId('conv-rename-input').fill('Ресурси');
  await page.getByTestId('conv-rename-input').press('Enter');
  await expect(items.first()).toContainText('Ресурси');
  expect(seen.renamed).toEqual([{ title: 'Ресурси' }]);

  await items.nth(1).getByTestId('conv-menu').click();
  await page.getByTestId('conv-delete').click();
  await page.getByTestId('conv-delete-confirm').click();
  await expect(items).toHaveCount(1);
  await expect(page.getByTestId('turn')).toHaveCount(0); // the open conversation was deleted
  expect(seen.deleted).toEqual(['12']);

  await page.getByTestId('ask-input').fill('New one');
  await page.getByTestId('ask-input').press('Enter');
  await expect(page.getByTestId('answer')).toHaveCount(1);
  expect(seen.clientIds.size).toBe(1);
  const id = await page.evaluate(() => localStorage.getItem('rulemate.clientId'));
  expect([...seen.clientIds][0]).toBe(id);
  expect(id).toMatch(/^[0-9a-f-]{36}$/);
});

test('history endpoints failing: chat keeps working in memory', async ({ page }) => {
  await mock(page);
  await page.route('**/api/games/1/conversations', (r) => r.fulfill({ status: 500, json: {} }));
  await page.goto('/games/1?tab=ask');
  await expect(page.getByTestId('history-error')).toBeVisible();
  await page.getByTestId('ask-input').fill('Q');
  await page.getByTestId('ask-input').press('Enter');
  await expect(page.getByTestId('answer')).toHaveCount(1);
});

test('quick chips send the question and disappear', async ({ page }) => {
  const { seen } = await mock(page);
  await page.goto('/games/1?tab=ask');
  const chips = page.getByTestId('quick-chip');
  await expect(chips).toHaveText(['Як почати гру?', 'Що робити у свій хід?', 'Як виграти?', 'Скільки триває партія?']);
  await chips.nth(1).click();
  await expect(page.getByTestId('question')).toHaveText('Що робити у свій хід?');
  await expect(page.getByTestId('answer')).toHaveCount(1);
  expect(seen.asked).toEqual(['Що робити у свій хід?']);
  await expect(page.getByTestId('quick-chips')).toHaveCount(0);
});

test('tabs: no "my turn", ask first', async ({ page }) => {
  await mock(page);
  await page.goto('/games/1?tab=ask');
  await expect(page.locator('[data-testid^="tab-"]')).toHaveText(['Запитати', 'Як почати грати', 'Квіз', 'Правила']);
  await expect(page.getByTestId('right-panel-slot')).toBeAttached();
});

test.describe('desktop', () => {
  test.use({ viewport: { width: 1280, height: 800 } });

  test('sidebar collapses with one click and remembers it', async ({ page }) => {
    await mock(page);
    await page.goto('/games/1?tab=ask');
    await expect(page.getByTestId('sidebar')).toBeVisible();
    await expect(page.getByTestId('sidebar-game')).toHaveCount(2);
    await expect(page.getByTestId('game-tile').first()).toHaveText('C');
    await page.getByTestId('sidebar-toggle').click();
    await expect(page.getByTestId('sidebar')).toHaveCount(0);
    await page.reload();
    await expect(page.getByTestId('sidebar-toggle')).toBeVisible();
    await expect(page.getByTestId('sidebar')).toHaveCount(0);
    await page.getByTestId('sidebar-toggle').click();
    await expect(page.getByTestId('sidebar')).toBeVisible();
  });

  test('theme toggle switches and persists; screenshots', async ({ page }) => {
    await mock(page);
    await page.goto('/games/1?tab=ask');
    await page.getByTestId('quick-chip').first().click();
    await expect(page.getByTestId('quote-page-chip').first()).toBeVisible();
    await page.getByTestId('conv-open').first().hover();
    await shot(page, 'shell-chat-1280');
    const toggle = page.getByTestId('theme-toggle');
    await expect(toggle).toHaveAttribute('data-scheme', 'light');
    await toggle.click();
    await expect(toggle).toHaveAttribute('data-scheme', 'dark');
    await expect(page.locator('html')).toHaveAttribute('data-mantine-color-scheme', 'dark');
    await page.reload();
    await expect(page.getByTestId('theme-toggle')).toHaveAttribute('data-scheme', 'dark');
    await expect(page.getByTestId('quote-page-chip').first()).toBeVisible(); // active conversation reopened
    await shot(page, 'shell-chat-dark-1280');
    await page.getByTestId('theme-toggle').click();
    await expect(page.getByTestId('theme-toggle')).toHaveAttribute('data-scheme', 'light');
  });

  test('header shows the product name, language switch still works', async ({ page }) => {
    await mock(page);
    await page.goto('/games/1?tab=ask');
    await expect(page.getByTestId('brand')).toHaveAttribute('aria-label', 'Rulemate');
    await expect(page.getByRole('link', { name: 'Rulemate' })).toBeVisible();
    await expect(page.getByTestId('brand-name')).toHaveText('ulemate');
    await page.getByTestId('lang-switch').getByText('EN').click();
    await expect(page.getByTestId('quick-chip').first()).toHaveText('How do I start the game?');
  });
});

test.describe('phone', () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test('drawer with games and conversations, bottom tabs', async ({ page }) => {
    await mock(page);
    await page.goto('/games/1?tab=ask');
    await expect(page.getByTestId('sidebar')).toHaveCount(0);
    const bar = page.getByTestId('tabs-bar');
    const box = await bar.boundingBox();
    expect(box!.y + box!.height).toBeCloseTo(844, 0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
    await shot(page, 'shell-390');

    await page.getByTestId('menu-button').click();
    await expect(page.getByTestId('sidebar')).toBeVisible();
    await expect(page.getByTestId('conv-item')).toHaveCount(2);
    await page.waitForTimeout(500); // drawer transition
    await shot(page, 'shell-drawer-390');
    await page.getByTestId('conv-open').first().click();
    await expect(page.getByTestId('sidebar')).toHaveCount(0); // drawer closes
    await expect(page.getByTestId('question')).toHaveText('Saved question 11');
  });
});

import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));

// DECISIONS 48: overview paragraphs and checklist items carry the chat's (i) term notes with the same card
async function mock(page: Page) {
  const card = fixture('game_card.json');
  const overview = fixture('content_overview.json');
  const checklist = fixture('content_checklist.json');
  const p0 = 'Будьте першим гравцем, що набере 10 переможних очок.';
  const s = p0.indexOf('переможних очок');
  overview.content.paragraphs[0] = {
    ...overview.content.paragraphs[0],
    heading: 'Мета',
    text: p0,
    term_notes: [
      { original: 'victory points', translation: 'переможних очок', start: s, end: s + 'переможних очок'.length,
        sentence: 'The first player to reach 10 victory points wins.', sentence_translation: 'Перемагає перший гравець, який набрав 10 переможних очок.',
        document_id: 'catan-base', page: 2, chunk_id: 'c2', role: 'Очки, які рахують, хто виграв.' },
    ],
  };
  const it0 = 'Перетасуйте карти розвитку і покладіть їх долілиць.';
  const k = it0.indexOf('карти розвитку');
  checklist.content.items[0] = {
    ...checklist.content.items[0],
    text: it0,
    term_notes: [
      { original: 'development cards', translation: 'карти розвитку', start: k, end: k + 'карти розвитку'.length,
        sentence: 'Shuffle the development cards and place them face down.', sentence_translation: null,
        document_id: 'catan-base', page: 4, chunk_id: 'c4', role: null },
    ],
  };
  await page.route('**/api/games/1', (r) => r.fulfill({ json: card }));
  await page.route('**/api/games/1/content/overview*', (r) => r.fulfill({ json: { ...overview, lang: 'uk' } }));
  await page.route('**/api/games/1/content/checklist*', (r) => r.fulfill({ json: { ...checklist, lang: 'uk' } }));
  await page.route('**/api/documents/*/pdf', (r) => r.fulfill({ status: 404 }));
}

for (const width of [1280, 390]) {
  test(`start tab term notes ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: width === 390 ? 800 : 900 });
    await mock(page);
    await page.goto('/games/1?tab=start');
    const ov = page.getByTestId('overview-panel');
    await expect(ov.getByTestId('term-note')).toHaveCount(2);      // the panel holds the checklist too
    const items = page.getByTestId('checklist-item');
    await expect(items.first().getByTestId('term-note')).toHaveCount(1);

    // overview: the same card as in chat - title, «Що це», «У правилах, с. 2» with the translation, a page link
    await ov.getByTestId('term-note').first().click();
    const card = page.getByTestId('term-note-card');
    await expect(card.getByTestId('term-note-title')).toHaveText('Переможних очок');
    await expect(card.getByTestId('term-note-original')).toContainText('victory points');
    await expect(card.getByTestId('term-note-what')).toContainText('Що це');
    await expect(card).toContainText('У правилах, с. 2');
    await expect(card.getByTestId('term-note-sentence')).toContainText('Перемагає перший гравець');
    await expect(card.getByTestId('term-note-open')).toHaveAttribute('href', /tab=rules&doc=catan-base&page=2&quote=/);
    await expect(page.getByTestId('term-hl')).toHaveText('переможних очок');
    await page.waitForTimeout(300);
    await page.screenshot({ path: resolve(process.cwd(), `../../reports/ui/start-term-notes-overview-${width}.png`) });
    await page.keyboard.press('Escape');

    // checklist: clicking the (i) opens the card and does NOT tick the item
    const box = items.first().getByRole('checkbox');
    await items.first().getByTestId('term-note').scrollIntoViewIfNeeded();
    await items.first().getByTestId('term-note').click();
    await expect(box).not.toBeChecked();
    const c2 = page.getByTestId('term-note-card').filter({ hasText: 'development cards' });
    await expect(c2).toBeVisible();
    await expect(c2).toContainText('У правилах, с. 4');
    await expect(c2.getByTestId('term-note-what')).toHaveCount(0);       // no role: no «Що це»
    await expect(c2.getByTestId('term-note-toggle')).toHaveCount(0);     // no translation: no toggle
    await page.waitForTimeout(300);
    await page.screenshot({ path: resolve(process.cwd(), `../../reports/ui/start-term-notes-checklist-${width}.png`) });
  });
}

import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const shot = (page: Page) =>
  page.screenshot({
    path: resolve(process.cwd(), `../../reports/ui/redesign-start-${page.viewportSize()!.width}.png`),
    fullPage: true,
  });

async function mock(page: Page) {
  const card = fixture('game_card.json');
  const overview = fixture('content_overview.json');
  const checklist = fixture('content_checklist.json');
  const ov = {
    ...overview,
    lang: 'uk',
    content: {
      ...overview.content,
      paragraphs: overview.content.paragraphs.map((p: object) => ({ ...p, quote: 'Be the first player to reach 10', quote_translation: 'Будьте першим, хто набере 10', translation_checked: true })),
    },
  };
  const items = checklist.content.items.map((it: object) => ({ ...it, quote: 'Assemble the island frame', quote_translation: 'Зберіть рамку острова', translation_checked: true }));
  await page.route('**/api/games/1', (r) => r.fulfill({ json: card }));
  await page.route('**/api/games/1/content/overview*', (r) => r.fulfill({ json: ov }));
  await page.route('**/api/games/1/content/checklist*', (r) =>
    r.fulfill({ json: { ...checklist, lang: 'uk', content: { ...checklist.content, items } } }),
  );
  await page.route('**/api/documents/*/pdf', (r) => r.fulfill({ status: 404 }));
  await page.route('**/api/documents/*/page-image*', (r) => r.fulfill({ status: 404 }));
  await page.route('**/api/documents/*/highlight*', (r) =>
    r.fulfill({ json: { rects: [], page: 2, page_size: [612, 792] } }),
  );
}

for (const width of [1280, 390]) {
  test(`start tab: compact inline source markers ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 800 });
    await mock(page);
    await page.goto('/games/1?tab=start');
    const marks = page.getByTestId('checklist-source');
    await expect(marks.first()).toBeVisible();
    await expect(marks.first()).toHaveText(/^с\. \d+$/);
    await expect(page.getByTestId('overview-source').first()).toHaveText(/^с\. \d+$/);
    // the marker sits on the same line as the item text, and items are compact
    const item = page.getByTestId('checklist-item').first();
    const tb = (await item.locator('span').first().boundingBox())!;
    const mb = (await marks.first().boundingBox())!;
    expect(Math.abs(mb.y + mb.height / 2 - (tb.y + tb.height / 2))).toBeLessThan(tb.height);
    expect((await item.boundingBox())!.height).toBeLessThan(width === 390 ? 120 : 70);
    expect(await marks.first().evaluate((e) => getComputedStyle(e).fontSize)).toBe('12px');
    // clicking a marker does not toggle the checkbox and opens the panel; the same marker is active, again closes
    await marks.first().click();
    await expect(page.getByTestId('checklist-counter')).toContainText('Виконано 0');
    await expect(page.getByTestId('citation-panel')).toBeVisible();
    await expect(marks.first()).toHaveAttribute('data-active', 'true');
    if (width === 1280) {
      await marks.first().click();
      await expect(page.getByTestId('citation-panel')).toHaveCount(0);
      await expect(marks.first()).not.toHaveAttribute('data-active', 'true');
      await marks.first().click();
    }
    // the checked translation is shown first, as for answer quotes
    await expect(page.getByTestId('panel-text').first()).toContainText('Зберіть рамку острова');
    await page.getByTestId('panel-close').click();
    await expect(page.getByTestId('citation-panel')).toHaveCount(0);
    await page.getByTestId('overview-source').first().click();
    await expect(page.getByTestId('panel-text').first()).toContainText('Будьте першим, хто набере 10');
    await page.getByTestId('panel-close').click();
    await shot(page);
  });
}

import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const shot = (page: Page) =>
  page.screenshot({
    path: resolve(process.cwd(), `../../reports/ui/pdf-scroll-to-highlight-${page.viewportSize()!.width}.png`),
  });

function makePdf(pages: number): Buffer {
  const objs: string[] = [];
  const kids = Array.from({ length: pages }, (_, i) => `${4 + i * 2} 0 R`).join(' ');
  objs.push('<< /Type /Catalog /Pages 2 0 R >>');
  objs.push(`<< /Type /Pages /Kids [${kids}] /Count ${pages} >>`);
  objs.push('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>');
  for (let i = 0; i < pages; i++) {
    objs.push(`<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents ${5 + i * 2} 0 R /Resources << /Font << /F1 3 0 R >> >> >>`);
    const stream = `BT /F1 24 Tf 100 60 Td (Page ${i + 1} text) Tj ET`;
    objs.push(`<< /Length ${stream.length} >>\nstream\n${stream}\nendstream`);
  }
  let out = '%PDF-1.4\n';
  const offs: number[] = [];
  objs.forEach((o, i) => {
    offs.push(out.length);
    out += `${i + 1} 0 obj\n${o}\nendobj\n`;
  });
  const xref = out.length;
  out += `xref\n0 ${objs.length + 1}\n0000000000 65535 f \n`;
  for (const o of offs) out += `${String(o).padStart(10, '0')} 00000 n \n`;
  out += `trailer\n<< /Size ${objs.length + 1} /Root 1 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
  return Buffer.from(out, 'latin1');
}

async function setup(page: Page) {
  const card = fixture('game_card.json');
  card.documents.appendix = [];
  await page.route('**/api/games/1', (r) => r.fulfill({ json: card }));
  const pdf = makePdf(6);
  await page.route('**/api/documents/*/pdf', (r) => r.fulfill({ body: pdf, contentType: 'application/pdf' }));
  await page.route('**/api/documents/*/highlight*', (r) =>
    r.fulfill({ json: { rects: [{ x0: 90, y0: 700, x1: 330, y1: 730 }], page: 5, page_size: [612, 792] } }),
  );
  await page.route('**/api/games/1/ask', (r) => r.fulfill({ json: fixture('ask_answer.json') }));
}

async function check(page: Page) {
  await setup(page);
  await page.goto('/games/1?tab=ask');
  const input = page.getByTestId('ask-input');
  await input.fill('How do I get resources?');
  await input.press('Enter');
  await page.getByTestId('quote-page-chip').first().click();
  await page.getByTestId('panel-open-page').click();
  const rect = page.getByTestId('highlight-rect');
  await expect(rect).toHaveCount(1);
  const vh = page.viewportSize()!.height;
  await expect
    .poll(async () => {
      const b = await rect.boundingBox();
      if (!b) return false;
      return b.y >= 0 && b.y + b.height <= vh;
    }, { timeout: 8000 })
    .toBe(true);
  // settled in the middle, not merely at the edge
  await page.waitForTimeout(800);
  const b = (await rect.boundingBox())!;
  expect(b.y + b.height / 2).toBeGreaterThan(vh * 0.25);
  expect(b.y + b.height / 2).toBeLessThan(vh * 0.75);
  await shot(page);
}

test('rules: scrolls to the highlight near the page bottom', async ({ page }) => {
  await check(page);
});

test.describe('mobile', () => {
  test.use({ viewport: { width: 390, height: 844 } });
  test('rules: scrolls to the highlight on mobile', async ({ page }) => {
    await check(page);
  });
});

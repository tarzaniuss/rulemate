import { mkdirSync, readFileSync } from 'node:fs';
import { deflateSync } from 'node:zlib';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const shot = (page: Page, name: string) =>
  page.screenshot({
    path: resolve(process.cwd(), `../../reports/ui/S3.4-${name}-${page.viewportSize()!.width}.png`),
    fullPage: true,
  });

/** Minimal multi-page PDF (Helvetica text, 612x792 pt), built in the test. */
function makePdf(pages: number): Buffer {
  const objs: string[] = [];
  const kids = Array.from({ length: pages }, (_, i) => `${4 + i * 2} 0 R`).join(' ');
  objs.push('<< /Type /Catalog /Pages 2 0 R >>');
  objs.push(`<< /Type /Pages /Kids [${kids}] /Count ${pages} >>`);
  objs.push('<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>');
  for (let i = 0; i < pages; i++) {
    objs.push(
      `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents ${5 + i * 2} 0 R /Resources << /Font << /F1 3 0 R >> >> >>`,
    );
    const stream = `BT /F1 24 Tf 100 580 Td (Page ${i + 1} text) Tj ET`;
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

/** Solid grey PNG of the given size (stand-in for the server page image). */
function png(w: number, h: number): Buffer {
  const crcT = Array.from({ length: 256 }, (_, n) => {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    return c >>> 0;
  });
  const crc = (buf: Buffer) => {
    let c = 0xffffffff;
    for (const x of buf) c = crcT[(c ^ x) & 0xff] ^ (c >>> 8);
    return (c ^ 0xffffffff) >>> 0;
  };
  const chunk = (type: string, data: Buffer) => {
    const len = Buffer.alloc(4);
    len.writeUInt32BE(data.length);
    const td = Buffer.concat([Buffer.from(type), data]);
    const c = Buffer.alloc(4);
    c.writeUInt32BE(crc(td));
    return Buffer.concat([len, td, c]);
  };
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(w, 0);
  ihdr.writeUInt32BE(h, 4);
  ihdr[8] = 8; // 8-bit grayscale
  const raw = Buffer.alloc((w + 1) * h, 0xee);
  for (let y = 0; y < h; y++) raw[y * (w + 1)] = 0;
  return Buffer.concat([
    Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]),
    chunk('IHDR', ihdr),
    chunk('IDAT', deflateSync(raw)),
    chunk('IEND', Buffer.alloc(0)),
  ]);
}

async function mock(page: Page, opts: { rects: boolean; imageStatus?: number }) {
  const card = fixture('game_card.json');
  card.documents.appendix = [];
  card.documents.base[0] = { ...card.documents.base[0], pages: 6 };
  card.documents.unknown = [
    { ...card.documents.base[0], id: 'scan-doc', title: 'Scanned rules', role: 'unknown', kind: 'unknown', status: 'unsupported_scan' },
  ];
  await page.route('**/api/games/1', (r) => r.fulfill({ json: card }));
  const pdf = makePdf(6);
  const hlUrls: string[] = [];
  await page.route('**/api/documents/*/pdf', (r) => r.fulfill({ body: pdf, contentType: 'application/pdf' }));
  await page.route('**/api/documents/*/page-image*', (r) => {
    if (opts.imageStatus) return r.fulfill({ status: opts.imageStatus, body: 'nope' });
    const sc = Number(new URL(r.request().url()).searchParams.get('scale'));
    return r.fulfill({ body: png(Math.round(612 * sc), Math.round(792 * sc)), contentType: 'image/png' });
  });
  await page.route('**/api/documents/*/page-thumb*', (r) => r.fulfill({ body: png(153, 198), contentType: 'image/png' }));
  await page.route('**/api/documents/*/highlight*', (r) => {
    hlUrls.push(r.request().url());
    if (!opts.rects) return r.fulfill({ json: { rects: [], page: 5, page_size: [612, 792] } });
    return r.fulfill({
      json: { rects: [{ x0: 100, y0: 200, x1: 300, y1: 230 }], page: 5, page_size: [612, 792] },
    });
  });
  await page.route('**/api/games/1/ask', (r) => r.fulfill({ json: fixture('ask_answer.json') }));
  return hlUrls;
}

async function run(page: Page) {
  const hlUrls = await mock(page, { rects: true });
  await page.goto('/games/1?tab=ask');
  const input = page.getByTestId('ask-input');
  await input.fill('How do I get resources?');
  await input.press('Enter');
  await page.getByTestId('quote-page-chip').first().click();
  await page.getByTestId('panel-open-page').click();

  await expect(page.getByTestId('rules-panel')).toBeVisible();
  await expect(page.getByTestId('rules-viewer')).toHaveAttribute('data-page', '5');
  await expect(page.getByTestId('rules-page-input')).toHaveValue('5');
  await expect(page.getByTestId('rules-page-total')).toContainText('6');
  const rect = page.getByTestId('highlight-rect');
  await expect(rect).toHaveCount(1);
  await expect(page.getByTestId('rules-page-image')).toBeVisible();
  expect(hlUrls[0]).toContain('page=5');
  expect(hlUrls[0]).toContain('quote=Each');

  await expect(page.getByTestId('rules-viewer')).toHaveAttribute('data-scrolled', 'true');
  // rectangle is positioned relative to the page by its size in PDF points
  const pageBox = (await page.getByTestId('rules-page-image').boundingBox())!;
  const box = (await rect.boundingBox())!;
  expect(box.x - pageBox.x).toBeCloseTo((100 / 612) * pageBox.width, 0);
  expect(box.y - pageBox.y).toBeCloseTo((200 / 792) * pageBox.height, 0);
  await expect(page.getByTestId('rules-doc-picker')).toContainText('Catan Rules');
  await shot(page, 'highlight');
  // one drop-down list of documents (same on phone and PC): a scan can still be opened for reading
  await page.getByTestId('rules-doc-picker').click();
  await expect(page.getByTestId('rules-doc-scan-doc')).toBeEnabled();
  await expect(page.getByTestId('rules-doc-scan-doc')).toContainText('скан');
  await expect(page.getByTestId('rules-doc-menu')).toBeVisible();
  await page.waitForTimeout(300);
  await page.screenshot({ path: resolve(process.cwd(), `../../reports/ui/rules-doc-menu-${page.viewportSize()!.width}.png`) });
  await page.keyboard.press('Escape');

  await page.getByTestId('rules-next').click();
  await expect(page.getByTestId('rules-viewer')).toHaveAttribute('data-page', '6');
  await expect(rect).toHaveCount(0);
  await expect(page.getByTestId('rules-next')).toBeDisabled();
  await page.getByTestId('rules-doc-picker').click();
  await page.getByTestId('rules-doc-catan-seafarers').click();
  await expect(page.getByTestId('rules-doc-picker')).toContainText('Seafarers');
  await expect(page.getByTestId('rules-viewer')).toHaveAttribute('data-page', '1');
}

test('rules: from citation opens page with highlight', async ({ page }) => {
  await run(page);
});

test('rules: highlight not found shows message, page stays open', async ({ page }) => {
  await mock(page, { rects: false });
  await page.goto('/games/1?tab=rules&doc=catan-base&page=3&quote=missing');
  await expect(page.getByTestId('highlight-failed')).toContainText('Точне місце не визначено');
  await expect(page.getByTestId('rules-viewer')).toHaveAttribute('data-page', '3');
  await expect(page.getByTestId('highlight-rect')).toHaveCount(0);
});

test.describe('mobile', () => {
  test.use({ viewport: { width: 390, height: 844 } });
  test('rules on mobile', async ({ page }) => {
    await run(page);
    const sw = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(sw).toBeLessThanOrEqual(390);
  });
});

test('rules: zoom buttons never make the page disappear', async ({ page }) => {
  await mock(page, { rects: true });
  await page.goto('/games/1?tab=rules&doc=catan-base&page=5&quote=Each');
  const canvas = page.getByTestId('rules-page-image');
  const ok = async () => {
    await expect(canvas).toBeVisible();
    await expect(page.getByTestId('highlight-rect')).toHaveCount(1);
    await expect.poll(async () => (await canvas.boundingBox())?.width ?? 0).toBeGreaterThan(100);
    const pageBox = (await page.getByTestId('rules-page-image').boundingBox())!;
    const box = (await page.getByTestId('highlight-rect').boundingBox())!;
    expect(box.x - pageBox.x).toBeCloseTo((100 / 612) * pageBox.width, 0);
    expect(box.y - pageBox.y).toBeCloseTo((200 / 792) * pageBox.height, 0);
  };
  await expect(page.getByTestId('rules-viewer')).toHaveAttribute('data-scrolled', 'true');
  await ok();
  await page.getByRole('button', { name: 'Зменшити' }).click();
  await ok();
  for (const n of ['Збільшити', 'Збільшити', 'Зменшити']) {
    await page.getByRole('button', { name: n }).click();
    await ok();
  }
  await page.getByTestId('rules-fit').click();
  await ok();
  for (let i = 0; i < 10; i++) {
    await page.getByRole('button', { name: i % 2 ? 'Збільшити' : 'Зменшити' }).click();
  }
  await ok();
  await page.getByTestId('rules-fit').click();
  await ok();
});

test('rules: highlight is per page, clearable, not restored by reload, re-applied by a new link', async ({ page }) => {
  await mock(page, { rects: true });
  const rect = page.getByTestId('highlight-rect');
  await page.goto('/games/1?tab=rules&doc=catan-base&page=5&quote=Each');
  await expect(rect).toHaveCount(1);
  await expect(page).not.toHaveURL(/quote=/);
  // page change drops it, returning does not bring it back
  await page.getByTestId('rules-next').click();
  await expect(rect).toHaveCount(0);
  await page.getByTestId('rules-prev').click();
  await expect(page.getByTestId('rules-viewer')).toHaveAttribute('data-page', '5');
  await expect(rect).toHaveCount(0);
  // reload does not restore
  await page.reload();
  await expect(page.getByTestId('rules-viewer')).toHaveAttribute('data-page', '1');
  await expect(rect).toHaveCount(0);
  // a new link highlights again; the clear button and Esc remove it
  await page.goto('/games/1?tab=rules&doc=catan-base&page=5&quote=Each');
  await expect(rect).toHaveCount(1);
  await page.getByTestId('highlight-clear').click();
  await expect(rect).toHaveCount(0);
  await page.getByTestId('highlight-restore').click();
  await expect(rect).toHaveCount(1);
  await page.keyboard.press('Escape');
  await expect(rect).toHaveCount(0);
  // new link through the app (same one as before) highlights again
  await page.goto('/games/1?tab=ask');
  const input = page.getByTestId('ask-input');
  await input.fill('How do I get resources?');
  await input.press('Enter');
  await page.getByTestId('quote-page-chip').first().click();
  await page.getByTestId('panel-open-page').click();
  await expect(rect).toHaveCount(1);
  await rect.click();
  await expect(rect).toHaveCount(0);
});

test('rules: heavy document is shown as page images with prefetch and highlight', async ({ page }) => {
  const card = fixture('game_card.json');
  card.documents.base[0] = { ...card.documents.base[0], heavy: true, pages: 6 };
  await page.route('**/api/games/1', (r) => r.fulfill({ json: card }));
  const reqs: string[] = [];
  await page.route('**/api/documents/*/page-image*', (r) => {
    const u = r.request().url();
    reqs.push(u);
    const sc = Number(new URL(u).searchParams.get('scale'));
    return r.fulfill({ body: png(Math.round(612 * sc), Math.round(792 * sc)), contentType: 'image/png' });
  });
  let pdfRequested = false;
  await page.route('**/api/documents/*/pdf', (r) => {
    pdfRequested = true;
    return r.fulfill({ status: 404 });
  });
  await page.route('**/api/documents/*/highlight*', (r) =>
    r.fulfill({ json: { rects: [{ x0: 100, y0: 200, x1: 300, y1: 230 }], page: 3, page_size: [612, 792] } }),
  );
  await page.goto('/games/1?tab=rules&doc=catan-base&page=3&quote=Each');
  const img = page.getByTestId('rules-page-image');
  await expect(img).toBeVisible();
  await expect(page.getByTestId('rules-viewer')).toHaveAttribute('data-page', '3');
  await expect(page.getByTestId('rules-heavy-note')).toContainText('Швидкий режим');
  await expect(page.getByTestId('rules-open-original')).toHaveAttribute('href', /\/pdf$/);
  await expect(page.locator('.react-pdf__Page')).toHaveCount(0);
  await expect.poll(() => reqs.some((u) => u.includes('page=4'))).toBe(true);
  for (const n of [2, 3, 4, 5]) expect(reqs.some((u) => u.includes(`page=${n}&`))).toBe(true);
  expect(reqs.every((u) => /scale=\d(\.\d)?$/.test(u))).toBe(true);
  const rect = page.getByTestId('highlight-rect');
  await expect(rect).toHaveCount(1);
  await expect(page.getByTestId('rules-viewer')).toHaveAttribute('data-scrolled', 'true');
  const box = (await img.boundingBox())!;
  const rb = (await rect.boundingBox())!;
  expect(rb.x - box.x).toBeCloseTo((100 / 612) * box.width, 0);
  expect(rb.y - box.y).toBeCloseTo((200 / 792) * box.height, 0);
  await page.getByTestId('rules-next').click();
  await expect(page.getByTestId('rules-viewer')).toHaveAttribute('data-page', '4');
  await expect(rect).toHaveCount(0);
  await expect(img).toHaveAttribute('src', /page=4&/);
  await page.getByRole('button', { name: 'Збільшити' }).click();
  await expect(img).toBeVisible();
  expect(pdfRequested).toBe(false);
  mkdirSync(resolve(process.cwd(), '../../reports/ui'), { recursive: true });
  await page.screenshot({ path: resolve(process.cwd(), '../../reports/ui/heavy-pdf-viewer.png'), fullPage: true });
});

test('rules: falls back to client-side rendering when the page image fails', async ({ page }) => {
  await mock(page, { rects: true, imageStatus: 500 });
  await page.goto('/games/1?tab=rules&doc=catan-base&page=5&quote=Each');
  await expect(page.locator('.react-pdf__Page canvas')).toBeVisible();
  await expect(page.getByTestId('rules-page-image')).toHaveCount(0);
  await expect(page.getByTestId('highlight-rect')).toHaveCount(1);
});

test('rules: zoom keeps the middle in place, no blank page, zoomed viewer fits the screen and can be dragged', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await mock(page, { rects: false });
  await page.goto('/games/1?tab=rules&doc=catan-base&page=2');
  const viewer = page.getByTestId('rules-viewer');
  const box = page.getByTestId('rules-image-box');
  await expect(page.getByTestId('rules-page-image')).toBeVisible();
  // the page point in the middle of the visible part, as a fraction of the page
  const middle = () =>
    page.evaluate(() => {
      const b = document.querySelector('[data-testid=rules-image-box]')!.getBoundingClientRect();
      const v = document.querySelector('[data-testid=rules-viewer]')!.getBoundingClientRect();
      const x = (Math.max(b.left, v.left, 0) + Math.min(b.right, v.right, innerWidth)) / 2;
      const y = (Math.max(b.top, v.top, 0) + Math.min(b.bottom, v.bottom, innerHeight)) / 2;
      return [(x - b.left) / b.width, (y - b.top) / b.height];
    });
  await page.evaluate(() => {
    (window as unknown as { blank: boolean }).blank = false;
    new MutationObserver(() => {
      if (document.querySelector('[data-testid=rules-image-skeleton]')) (window as unknown as { blank: boolean }).blank = true;
    }).observe(document.body, { subtree: true, childList: true });
  });
  const zoomIn = async () => {
    const w0 = (await box.boundingBox())!.width;
    await page.getByRole('button', { name: 'Збільшити' }).click();
    await expect.poll(async () => (await box.boundingBox())!.width).toBeGreaterThan(w0 * 1.2);
  };
  await zoomIn(); // the first step may be held by the page edge (the top of the page cannot go below the viewer top)
  const before = await middle();
  for (let i = 0; i < 2; i++) {
    const w0 = (await box.boundingBox())!.width;
    await page.getByRole('button', { name: 'Збільшити' }).click();
    await expect.poll(async () => (await box.boundingBox())!.width).toBeGreaterThan(w0 * 1.2);
  }
  const after = await middle();
  expect(Math.abs(after[0] - before[0])).toBeLessThan(0.03);
  expect(Math.abs(after[1] - before[1])).toBeLessThan(0.03);
  expect(await page.evaluate(() => (window as unknown as { blank: boolean }).blank)).toBe(false);
  // zoomed: own scroll area, bottom (horizontal scrollbar) on screen, toolbar visible above it
  await expect(viewer).toHaveAttribute('data-zoomed', 'true');
  const vr = (await viewer.boundingBox())!;
  expect(vr.y + vr.height).toBeLessThanOrEqual(900);
  expect((await page.getByTestId('rules-toolbar').boundingBox())!.y).toBeGreaterThanOrEqual(0);
  // drag with the mouse moves the page
  const l0 = await viewer.evaluate((el) => el.scrollLeft);
  await page.mouse.move(vr.x + vr.width / 2, vr.y + vr.height / 2);
  await page.mouse.down();
  await page.mouse.move(vr.x + vr.width / 2 - 150, vr.y + vr.height / 2, { steps: 5 });
  await page.mouse.up();
  expect(await viewer.evaluate((el) => el.scrollLeft)).toBeGreaterThan(l0 + 100);
  await page.getByTestId('rules-fit').click();
  await expect(viewer).not.toHaveAttribute('data-zoomed', 'true');
});

for (const width of [1280, 390]) {
  test(`rules: page strip shows every page, marks and follows the current one, click opens it ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 860 });
    await mock(page, { rects: false });
    await page.goto('/games/1?tab=rules');
    const strip = page.getByTestId('page-strip');
    await expect(strip).toHaveAttribute('data-orientation', width >= 700 ? 'vertical' : 'horizontal');
    const thumbs = page.getByTestId('page-thumb');
    await expect(thumbs).toHaveCount(6);
    await expect(thumbs.nth(0)).toHaveAttribute('aria-current', 'page');
    await thumbs.nth(3).click();
    await expect(page.getByTestId('rules-viewer')).toHaveAttribute('data-page', '4');
    await expect(page.getByTestId('rules-page-input')).toHaveValue('4');
    await expect(thumbs.nth(3)).toHaveAttribute('aria-current', 'page');
    await expect(thumbs.nth(0)).not.toHaveAttribute('aria-current', 'page');
    await page.getByTestId('rules-next').click();
    await expect(thumbs.nth(4)).toHaveAttribute('aria-current', 'page');
    await expect(thumbs.nth(4).locator('img')).toHaveAttribute('src', /page-thumb\?page=5/);
    await page.screenshot({ path: resolve(process.cwd(), `../../reports/ui/rules-thumbs-${width}.png`) });
  });
}

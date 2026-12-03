import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect, type Page } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const shot = (page: Page, name: string) =>
  page.screenshot({ path: resolve(process.cwd(), `../../reports/ui/prep-${name}-${page.viewportSize()!.width}.png`), fullPage: true });

test('preparing panels in start/ask/quiz, then content replaces them without reload', async ({ page }) => {
  const ready = fixture('game_card.json');
  const preparing = { ...ready, status: 'preparing', ask_ready: false, job_id: 'job-prepare-1' };
  let isReady = false;
  await page.route('**/api/games/1', (r) => r.fulfill({ json: isReady ? ready : preparing }));
  await page.route('**/api/jobs/*', (r) =>
    r.fulfill({ json: { ...fixture('job.json'), status: isReady ? 'done' : 'running', step: 'embed slug (1/1)', progress: 40 } }),
  );
  await page.route('**/api/documents/*/pdf', (r) => r.fulfill({ status: 404, body: '' }));
  await page.route('**/api/games/1/content/**', (r) => r.fulfill({ status: 202, json: { kind: 'overview', status: 'pending', lang: 'uk', job_id: 'jq' } }));

  await page.goto('/games/1');
  // default tab while preparing: the rules
  await expect(page.getByTestId('rules-panel')).toBeVisible();
  await expect(page.getByTestId('prep-progress')).toContainText('40%');

  for (const k of ['start', 'quiz', 'ask'] as const) {
    await page.getByTestId(`tab-${k}`).click();
    await expect(page.getByTestId('prep-panel')).toBeVisible();
    // stages: the earlier ones ticked, the running one with its percent, the rest waiting
    await expect(page.getByTestId('prep-step')).toHaveText('Будуємо пошук по правилах · 40%');
    await expect(page.getByTestId('prep-stage').filter({ hasText: 'PDF завантажено' })).toHaveAttribute('data-state', 'done');
    await expect(page.getByTestId('prep-stage').filter({ hasText: 'Текст прочитано' })).toHaveAttribute('data-state', 'done');
    await expect(page.getByTestId('prep-stage').filter({ hasText: 'Останні штрихи' })).toHaveAttribute('data-state', 'next');
    await expect(page.getByTestId('prep-panel')).toContainText('Це займає близько хвилини');
  }
  await expect(page.getByTestId('tab-ask')).toBeEnabled();
  await shot(page, 'panel');
  await page.getByTestId('prep-open-rules').click();
  await expect(page.getByTestId('rules-panel')).toBeVisible();

  await page.getByTestId('tab-ask').click();
  await expect(page.getByTestId('prep-panel')).toBeVisible();
  isReady = true;
  await expect(page.getByTestId('ask-send')).toBeVisible({ timeout: 12_000 });
  await expect(page.getByTestId('prep-panel')).toHaveCount(0);
  await shot(page, 'ready');
});

test('failed preparation shows reason-less message and retry restarts it', async ({ page }) => {
  const ready = fixture('game_card.json');
  let retried = false;
  const failed = { ...ready, status: 'failed', ask_ready: false, job_id: null };
  await page.route('**/api/games/1', (r) =>
    r.fulfill({ json: retried ? { ...failed, status: 'preparing', job_id: 'j2' } : failed }),
  );
  await page.route('**/api/games', (r) => {
    retried = true;
    return r.fulfill({ json: { game_id: 1, job_id: 'j2' } });
  });
  await page.route('**/api/jobs/*', (r) => r.fulfill({ json: { ...fixture('job.json'), status: 'running', progress: 10 } }));
  await page.goto('/games/1?tab=start');
  await expect(page.getByTestId('prep-panel-failed')).toBeVisible();
  await shot(page, 'failed');
  await page.getByTestId('prep-retry').click();
  await expect(page.getByTestId('prep-panel')).toBeVisible();
});

test('scan chip is disabled in the list but readable in rules; pending classification refreshes the chip', async ({ page }) => {
  const card = fixture('game_card.json');
  const mk = (id: string, title: string, status: string, kind: string, role: string) => ({
    ...card.documents.base[0], id, title, status, kind, role, pages: 4,
  });
  card.documents.expansion = [];
  card.documents.unknown = [
    mk('colonies', 'Colonies', 'ready', 'unknown', 'unknown'),
    mk('ares', 'Ares Expedition', 'unsupported_scan', 'unknown', 'unknown'),
  ];
  let classified = false;
  await page.route('**/api/games/1', (r) => {
    const c = JSON.parse(JSON.stringify(card));
    if (classified) {
      c.documents.expansion = [c.documents.unknown[0]];
      c.documents.unknown = [c.documents.unknown[1]];
      c.documents.expansion[0].kind = 'expansion';
      c.documents.expansion[0].role = 'expansion';
    }
    return r.fulfill({ json: { ...c, classification_pending: !classified } });
  });
  await page.route('**/api/documents/*/pdf', (r) => r.fulfill({ status: 404, body: '' }));
  await page.goto('/games/1?tab=rules');
  await expect(page.getByTestId('doc-colonies')).toContainText('невизначене');
  const scan = page.getByTestId('doc-ares');
  await expect(scan).toBeDisabled();
  await expect(scan).toContainText('скан · не враховується в пошуку');
  await expect(page.getByTestId('scan-warning')).toContainText('їх можна читати у «Правилах»');
  await page.getByTestId('rules-doc-picker').click();
  await expect(page.getByTestId('rules-doc-ares')).toBeEnabled();
  await page.keyboard.press('Escape');
  await shot(page, 'scan');
  classified = true;
  await expect(page.getByTestId('doc-colonies')).toContainText('доповнення', { timeout: 10_000 });
});

test.describe('mobile', () => {
  test.use({ viewport: { width: 390, height: 844 } });
  test('preparing panel fits 390 px', async ({ page }) => {
    const ready = fixture('game_card.json');
    await page.route('**/api/games/1', (r) => r.fulfill({ json: { ...ready, status: 'preparing', ask_ready: false, job_id: 'j' } }));
    await page.route('**/api/jobs/*', (r) => r.fulfill({ json: { ...fixture('job.json'), status: 'running', progress: 0, step: null } }));
    await page.goto('/games/1?tab=ask');
    await expect(page.getByTestId('prep-panel')).toBeVisible();
    await shot(page, 'panel');
  });
});

test('preparing: several documents and a scan show the document counter and OCR', async ({ page }) => {
  const ready = fixture('game_card.json');
  const preparing = { ...ready, status: 'preparing', ask_ready: false, job_id: 'job-prepare-2' };
  await page.route('**/api/games/1', (r) => r.fulfill({ json: preparing }));
  await page.route('**/api/jobs/*', (r) =>
    r.fulfill({ json: { ...fixture('job.json'), status: 'running', step: 'ocr slug (2/3)', progress: 45 } }),
  );
  await page.route('**/api/documents/*/pdf', (r) => r.fulfill({ status: 404, body: '' }));
  await page.goto('/games/1?tab=start');
  await expect(page.getByTestId('prep-step')).toHaveText('Розпізнаємо скан (це довше) · документ 2 з 3 · 45%');
  await expect(page.getByTestId('prep-stage').filter({ hasText: 'PDF завантажено' })).toHaveAttribute('data-state', 'done');
  await shot(page, 'steps');
});

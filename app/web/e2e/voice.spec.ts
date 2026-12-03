import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { test, expect } from '@playwright/test';

const FIX = resolve(process.cwd(), '../backend/rulesapp/fixtures');
const fixture = (name: string) => JSON.parse(readFileSync(resolve(FIX, name), 'utf-8'));
const out = (n: string) => resolve(process.cwd(), `../../reports/ui/${n}.png`);

// Chromium's fake microphone (a beep) stands in for the user's voice; the server side is mocked.
test.use({
  permissions: ['microphone'],
  launchOptions: { args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'] },
});

for (const width of [1280, 390]) {
  test(`voice: recorded question goes into the input, answer can be read aloud ${width}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    let wav: Buffer | null = null;
    let spoken = 0;
    await page.route('**/api/voice/status', (r) => r.fulfill({ json: { asr: true, tts: ['uk', 'en'] } }));
    await page.route('**/api/games/1', (r) => r.fulfill({ json: fixture('game_card.json') }));
    await page.route('**/api/games/1/ask', (r) => r.fulfill({ json: fixture('ask_answer.json') }));
    await page.route('**/api/messages/*/followups', (r) => r.fulfill({ json: { message_id: 1, questions: [] } }));
    await page.route('**/api/games/1/transcribe**', async (r) => {
      wav = r.request().postDataBuffer();
      await r.fulfill({ json: { text: 'Скільки карт роздати на початку?', seconds: 1.2, hinted: true } });
    });
    await page.route('**/api/messages/*/speech', async (r) => {
      spoken += 1;
      await r.fulfill({ contentType: 'audio/wav', body: readFileSync(resolve(process.cwd(), 'e2e/fixtures/beep.wav')) });
    });
    await page.goto('/games/1?tab=ask');
    const mic = page.getByTestId('mic-button');
    // a short tap records nothing and says to hold the button
    await mic.click();
    await expect(page.getByTestId('mic-error')).toBeVisible();
    expect(wav).toBeNull();
    // push-to-talk: recording while the button is held, the text arrives on release
    await mic.hover();
    await page.mouse.down();
    await expect(mic).toHaveAttribute('aria-pressed', 'true');
    await page.waitForTimeout(1200);
    await page.screenshot({ path: out(`voice-recording-${width}`) });
    await page.mouse.up();
    await expect(page.getByTestId('ask-input')).toHaveValue('Скільки карт роздати на початку?');
    // a 16 kHz mono 16-bit WAV was sent
    expect(wav).not.toBeNull();
    const b = wav as unknown as Buffer;
    expect(b.subarray(0, 4).toString()).toBe('RIFF');
    expect(b.readUInt32LE(24)).toBe(16000);
    expect(b.readUInt16LE(22)).toBe(1);
    expect(b.length).toBeGreaterThan(16000);
    // never sent by itself
    await expect(page.getByTestId('turn')).toHaveCount(0);
    await page.getByTestId('ask-send').click();
    await expect(page.getByTestId('speak-button')).toBeVisible();
    await page.getByTestId('speak-button').click();
    await expect.poll(() => spoken).toBe(1);
    await page.screenshot({ path: out(`voice-answer-${width}`), fullPage: true });
  });
}

test('voice: Space held on the focused button records, release sends', async ({ page }) => {
  let sent = 0;
  await page.route('**/api/voice/status', (r) => r.fulfill({ json: { asr: true, tts: [] } }));
  await page.route('**/api/games/1', (r) => r.fulfill({ json: fixture('game_card.json') }));
  await page.route('**/api/games/1/transcribe**', (r) => (sent++, r.fulfill({ json: { text: 'Хто ходить першим?' } })));
  await page.goto('/games/1?tab=ask');
  const mic = page.getByTestId('mic-button');
  await mic.focus();
  await page.keyboard.down(' ');
  await expect(mic).toHaveAttribute('aria-pressed', 'true');
  await page.waitForTimeout(800);
  expect(sent).toBe(0);
  await page.keyboard.up(' ');
  await expect(page.getByTestId('ask-input')).toHaveValue('Хто ходить першим?');
});

test('voice controls are hidden when the server has no voice', async ({ page }) => {
  await page.route('**/api/voice/status', (r) => r.fulfill({ json: { asr: false, tts: [] } }));
  await page.route('**/api/games/1', (r) => r.fulfill({ json: fixture('game_card.json') }));
  await page.route('**/api/games/1/ask', (r) => r.fulfill({ json: fixture('ask_answer.json') }));
  await page.goto('/games/1?tab=ask');
  await page.getByTestId('ask-input').fill('Питання');
  await page.getByTestId('ask-input').press('Enter');
  await expect(page.getByTestId('turn')).toHaveCount(1);
  await expect(page.getByTestId('mic-button')).toHaveCount(0);
  await expect(page.getByTestId('speak-button')).toHaveCount(0);
});

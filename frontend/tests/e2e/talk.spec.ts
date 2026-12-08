import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { signInAsFreshUser } from './helpers';

/**
 * Chromium plays tests/fixtures/hindi_sample.wav as a fake microphone (see
 * playwright.config.ts). The fake-mode backend "hears" its scripted Hindi
 * transcript, so this checks the whole real path: getUserMedia →
 * MediaRecorder → 16 kHz WAV → upload → server-side WAV checks → transcript.
 */
test.describe('voice input with a fake microphone', () => {
  test('records, uploads and shows the Hindi transcript with its English', async ({ page }) => {
    await signInAsFreshUser(page, 'talk');
    await page.getByRole('link', { name: 'Talk' }).click();

    await page.getByLabel('Language you will speak').selectOption('hi');
    await page.getByRole('button', { name: 'Start recording' }).click();
    await expect(page.getByText(/Listening… 0:01 of 1:00/)).toBeVisible();
    await page.getByRole('button', { name: 'Stop recording' }).click();

    await expect(page.getByText(/मेरी पारिवारिक पेंशन/)).toBeVisible();
    await expect(page.getByText(/My family pension has been stopped/)).toBeVisible();
    await expect(page.getByRole('button', { name: 'Listen' })).toBeVisible();
  });

  test('the talk page has no serious accessibility violations', async ({ page }) => {
    await signInAsFreshUser(page, 'talk-axe');
    await page.goto('/talk');
    await expect(page.getByRole('button', { name: 'Start recording' })).toBeVisible();

    const results = await new AxeBuilder({ page }).analyze();
    const blocking = results.violations.filter(
      (violation) => violation.impact === 'serious' || violation.impact === 'critical',
    );

    expect(blocking).toEqual([]);
  });
});

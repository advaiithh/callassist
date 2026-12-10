import { readFileSync } from 'node:fs';
import path from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

/**
 * The whole citizen journey against the real stack with AI_MODE=fake:
 * language → consent → talk (fake microphone) → follow-up → details →
 * review → output → saved case → record the filing on the dashboard.
 * Every screen is checked with axe; set CAPTURE_SCREENS=1 to refresh the
 * screenshots in docs/screens/.
 */

type Strings = Record<string, Record<string, unknown>>;

function strings(code: string): (key: string) => string {
  const file = path.resolve(import.meta.dirname, '../../src/i18n/locales', `${code}.json`);
  const tree = JSON.parse(readFileSync(file, 'utf-8')) as Strings;
  return (key) => {
    const value = key
      .split('.')
      .reduce<unknown>((node, part) => (node as Record<string, unknown> | undefined)?.[part], tree);
    if (typeof value !== 'string') {
      throw new Error(`No string ${key} in ${code}.json`);
    }
    return value;
  };
}

const SCREENS_DIR = path.resolve(import.meta.dirname, '../../../docs/screens');

async function check(page: Page, name: string, violations: string[]): Promise<void> {
  const results = await new AxeBuilder({ page }).analyze();
  for (const violation of results.violations) {
    if (violation.impact === 'serious' || violation.impact === 'critical') {
      violations.push(`${name}: ${violation.id} (${violation.nodes.length})`);
    }
  }
  if (process.env.CAPTURE_SCREENS && test.info().project.name === 'mobile-chromium') {
    await page.screenshot({ path: path.join(SCREENS_DIR, `${name}.png`), fullPage: true });
  }
}

const LANGUAGES = [
  { code: 'hi', nativeName: 'हिन्दी', heard: /मेरी पारिवारिक पेंशन/, answer: 'कोई संख्या नहीं है' },
  { code: 'ta', nativeName: 'தமிழ்', heard: /எனது குடும்ப ஓய்வூதியம்/, answer: 'எண் எதுவும் இல்லை' },
] as const;

for (const language of LANGUAGES) {
  test(`the full journey in ${language.code}`, async ({ page }) => {
    test.slow();
    const t = strings(language.code);
    const violations: string[] = [];
    const prefix = language.code;

    // 1. Language
    await page.goto('/');
    await expect(page.getByText('Backend: ok')).toBeVisible();
    await check(page, `${prefix}-1-language`, violations);
    await page.getByRole('button', { name: new RegExp(language.nativeName) }).click();

    // 2. Consent, in the chosen language; agreeing signs in as a guest.
    await expect(page.getByRole('heading', { name: t('consent.heading') })).toBeVisible();
    await expect(page.locator('html')).toHaveAttribute('lang', language.code);
    await check(page, `${prefix}-2-consent`, violations);
    await page.getByRole('button', { name: t('consent.agree') }).click();

    // 3. Talk: the fake microphone plays a recording; the fake backend "hears" its script.
    await expect(page.getByRole('heading', { name: t('talk.heading') })).toBeVisible();
    await check(page, `${prefix}-3-talk`, violations);
    await page.getByRole('button', { name: t('talk.record') }).click();
    await page.waitForTimeout(1200);
    await page.getByRole('button', { name: t('talk.stop') }).click();
    await expect(page.getByText(language.heard)).toBeVisible();
    await expect(page.getByText(t('talk.assistant'), { exact: true })).toBeVisible();
    await check(page, `${prefix}-3-talk-follow-up`, violations);

    await page.getByLabel(t('talk.typeLabel')).fill(language.answer);
    await page.getByRole('button', { name: t('talk.send') }).click();
    await expect(page.getByRole('heading', { name: t('talk.understood') })).toBeVisible();
    await page.getByRole('button', { name: t('talk.continue') }).click();

    // 4. Details: typed, never sent to the AI.
    await expect(page.getByRole('heading', { name: t('details.heading') })).toBeVisible();
    await check(page, `${prefix}-4-details`, violations);
    await page.getByLabel(t('details.name')).fill('Ravi Kumar');
    await page.getByLabel(t('details.address')).fill('12 Station Road, Pune');
    await page.getByLabel(new RegExp(t('details.pin'))).fill('411001');
    await page.getByRole('button', { name: t('details.save') }).click();

    // 5. Review
    await expect(page.getByRole('heading', { name: t('review.heading') })).toBeVisible();
    await expect(
      page.getByRole('textbox', { name: t('review.item').replace('{{number}}', '1'), exact: true }),
    ).not.toBeEmpty();
    await check(page, `${prefix}-5-review`, violations);
    await page.getByRole('button', { name: t('review.looksRight') }).click();

    // 6. Output: the letter carries the typed details, merged on the server.
    await expect(page.getByRole('heading', { name: t('output.heading') })).toBeVisible();
    await expect(page.getByText(/Ravi Kumar/).first()).toBeVisible();
    await expect(page.getByText(t('disclaimer'))).toBeVisible();
    await check(page, `${prefix}-6-output`, violations);
    await page.getByRole('button', { name: t('output.save') }).click();
    await page.getByRole('link', { name: t('output.saved') }).click();

    // 7. Dashboard: record the filing; the deadlines and next step appear.
    await expect(page.getByRole('heading', { name: t('cases.heading') })).toBeVisible();
    await page.getByText(t('cases.record')).click();
    await page.getByRole('button', { name: t('cases.recordSubmit'), exact: true }).click();
    await expect(page.getByText(t('nextAction.record_closure'))).toBeVisible();
    await expect(page.locator('[aria-current="step"]')).toContainText(t('stage.GRIEVANCE_FILED'));
    await check(page, `${prefix}-7-cases`, violations);

    expect(violations).toEqual([]);
  });
}

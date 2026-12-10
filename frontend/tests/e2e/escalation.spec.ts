import { mkdirSync } from 'node:fs';
import path from 'node:path';

import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

/**
 * The escalation ladder end to end (AI_MODE=fake): draft a grievance, record
 * the filing, check a "forwarded to the State" closure reply, get the CPGRAMS
 * appeal written from the case's own dates, then the RTI on the grievance.
 *
 * With CAPTURE_GIF=1 the desktop run saves one frame per step for
 * `make demo-gif` (docs/escalation-demo.gif).
 */
const FRAMES = path.resolve(import.meta.dirname, '../../test-results/gif-frames');
const REGISTRATION = 'DOPPW/E/2026/0001234';

test.use({ viewport: { width: 412, height: 860 }, deviceScaleFactor: 1 });

let frame = 0;
async function snap(page: Page): Promise<void> {
  if (!process.env.CAPTURE_GIF || test.info().project.name !== 'desktop-chromium') return;
  mkdirSync(FRAMES, { recursive: true });
  frame += 1;
  await page.screenshot({ path: path.join(FRAMES, `${String(frame).padStart(2, '0')}.png`) });
}

async function draftAGrievance(page: Page): Promise<void> {
  await page.goto('/');
  await page.getByRole('button', { name: 'English', exact: true }).click();
  await page.getByRole('button', { name: 'I agree, continue' }).click();

  await page.getByLabel('Or type your problem').fill('My family pension stopped in March 2026.');
  await page.getByRole('button', { name: 'Send' }).click();
  await expect(page.getByText(/reference number/)).toBeVisible();
  await snap(page);
  await page.getByLabel('Or type your problem').fill('I have no reference number.');
  await page.getByRole('button', { name: 'Send' }).click();
  await page.getByRole('button', { name: "That's right, continue" }).click();

  await page.getByLabel('Full name').fill('Ravi Kumar');
  await page.getByLabel('Full postal address').fill('12 Station Road, Pune');
  await page.getByRole('button', { name: 'Save and make my letter' }).click();
  await page.getByRole('button', { name: 'It looks right, continue' }).click();
  await expect(page.getByRole('heading', { name: 'File it yourself' })).toBeVisible();
  await snap(page);
  await page.getByRole('button', { name: 'Save to My cases' }).click();
  await page.getByRole('link', { name: /Saved. Track it in My cases./ }).click();
}

test('a forwarded grievance climbs to an appeal and an RTI', async ({ page }) => {
  test.slow();
  await draftAGrievance(page);

  // Record the filing with its registration number.
  await expect(page.getByRole('heading', { name: 'My cases' })).toBeVisible();
  await page.getByText('Record what happened').click();
  await page.getByLabel('Registration number (optional)').fill(REGISTRATION);
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.locator('[aria-current="step"]')).toContainText('Grievance filed');
  await snap(page);

  // The closure reply only forwards the grievance: the rules advise an appeal.
  await page.getByText('Check the reply you got').click();
  await page
    .getByLabel('Text of the reply')
    .fill('The grievance has been forwarded to the State Government for necessary action.');
  await page.getByRole('button', { name: 'Check the reply' }).click();
  await expect(page.getByText('What we found: Sent elsewhere')).toBeVisible();
  await page.getByText('What we found: Sent elsewhere').scrollIntoViewIfNeeded();
  await snap(page);

  const advice = page.locator('div', { hasText: /^Next step/ }).filter({
    has: page.getByText('Appeal to the Nodal Appellate Authority'),
  });
  await advice.last().getByRole('button', { name: 'Write it for me' }).click();
  const appeal = page.getByRole('region', { name: 'CPGRAMS appeal' });
  await expect(appeal.getByText(/The Nodal Appellate Authority/).first()).toBeVisible();
  await expect(appeal.getByText(new RegExp(REGISTRATION)).first()).toBeVisible();
  await appeal.scrollIntoViewIfNeeded();
  await snap(page);
  await appeal.getByRole('button', { name: "Keep as this case's letter" }).click();
  await expect(appeal.getByRole('button', { name: '✓ Kept with this case' })).toBeVisible();

  // Record the closure (the form is still open): the ladder moves on and offers the RTI too.
  await page.getByLabel('What happened').selectOption('record_closure');
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.locator('[aria-current="step"]')).toContainText('Reply received');
  const rtiStep = page.locator('div', { hasText: /^Next step/ }).filter({
    has: page.getByText('Ask under RTI for the action taken on your grievance'),
  });
  await rtiStep.last().getByRole('button', { name: 'Write it for me' }).click();
  const rti = page.getByRole('region', { name: 'RTI application' });
  await expect(
    rti.getByText(/file notings, correspondence and action taken report/).first(),
  ).toBeVisible();
  await rti.scrollIntoViewIfNeeded();
  await snap(page);

  const results = await new AxeBuilder({ page }).analyze();
  const blocking = results.violations.filter(
    (violation) => violation.impact === 'serious' || violation.impact === 'critical',
  );
  expect(blocking).toEqual([]);
});

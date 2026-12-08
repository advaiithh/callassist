import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { signInAsFreshUser } from './helpers';

test.describe('cases against the real backend', () => {
  test('signed-out visitors are sent to sign in', async ({ page }) => {
    await page.goto('/cases');

    await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
  });

  test('create a case, see it listed, then delete it', async ({ page }) => {
    await signInAsFreshUser(page, 'crud');
    await expect(page.getByText('You have no cases yet.')).toBeVisible();

    await page.getByRole('button', { name: 'Add a sample case' }).click();
    const heading = page.getByRole('heading', { name: 'Sample RTI: road repair spending' });
    await expect(heading).toBeVisible();

    await page.reload();
    await expect(heading).toBeVisible();

    await page.getByRole('button', { name: /^Delete Sample RTI/ }).click();
    await page.getByRole('button', { name: 'Yes, delete' }).click();
    await expect(page.getByText('You have no cases yet.')).toBeVisible();
  });

  test('sign-in and cases pages have no serious accessibility violations', async ({ page }) => {
    await page.goto('/signin');
    await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
    const signIn = await new AxeBuilder({ page }).analyze();

    await signInAsFreshUser(page, 'axe');
    await page.getByRole('button', { name: 'Add a sample case' }).click();
    await expect(page.getByRole('heading', { name: /Sample RTI/ })).toBeVisible();
    const cases = await new AxeBuilder({ page }).analyze();

    const blocking = [...signIn.violations, ...cases.violations].filter(
      (violation) => violation.impact === 'serious' || violation.impact === 'critical',
    );
    expect(blocking).toEqual([]);
  });
});

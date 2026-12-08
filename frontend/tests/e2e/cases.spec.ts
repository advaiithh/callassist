import AxeBuilder from '@axe-core/playwright';
import { expect, test, type Page } from '@playwright/test';

/** Sign in with an email unique to this test run, so parallel tests never share data. */
async function signInAsFreshUser(page: Page, label: string): Promise<void> {
  const email = `${label}-${test.info().project.name}-${Date.now()}@example.org`;
  await page.goto('/signin');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel(/Password/).fill('secret12');
  await page.getByRole('button', { name: 'Sign in with email' }).click();
  await expect(page.getByRole('heading', { name: 'My cases' })).toBeVisible();
}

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

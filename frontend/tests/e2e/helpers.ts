import { expect, test, type Page } from '@playwright/test';

/** Sign in with an email unique to this test run, so parallel tests never share data. */
export async function signInAsFreshUser(page: Page, label: string): Promise<void> {
  const email = `${label}-${test.info().project.name}-${Date.now()}@example.org`;
  await page.goto('/signin');
  await page.getByLabel('Email').fill(email);
  await page.getByLabel(/Password/).fill('secret12');
  await page.getByRole('button', { name: 'Sign in with email' }).click();
  await expect(page.getByRole('heading', { name: 'My cases' })).toBeVisible();
}

import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

test.describe('home page against the real backend', () => {
  test('shows that the backend is up in fake AI mode', async ({ page }) => {
    await page.goto('/');

    await expect(page.getByRole('heading', { level: 1, name: 'CallAssist AI' })).toBeVisible();
    await expect(page.getByText('Backend: ok')).toBeVisible();
    await expect(page.getByText('AI mode: fake')).toBeVisible();
  });

  test('has no serious or critical accessibility violations', async ({ page }) => {
    await page.goto('/');
    await expect(page.getByText('Backend: ok')).toBeVisible();

    const results = await new AxeBuilder({ page }).analyze();
    const blocking = results.violations.filter(
      (violation) => violation.impact === 'serious' || violation.impact === 'critical',
    );

    expect(blocking).toEqual([]);
  });
});

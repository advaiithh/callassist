import { expect, test } from '@playwright/test';

/**
 * Installability and the offline shell, checked on the production build
 * (`vite preview`): Lighthouse 12 no longer has a PWA category, so the
 * install criteria are asserted here directly (docs/DECISIONS.md).
 */
test.describe('installable PWA with an offline shell', () => {
  test('serves a complete manifest', async ({ page, request }) => {
    await page.goto('/');
    const href = await page.locator('link[rel="manifest"]').getAttribute('href');
    expect(href).toBeTruthy();

    const manifest = (await (await request.get(href ?? '')).json()) as {
      name: string;
      short_name: string;
      start_url: string;
      display: string;
      icons: { sizes: string; purpose?: string }[];
    };

    expect(manifest.name).toBe('CallAssist AI');
    expect(manifest.short_name).toBe('CallAssist');
    expect(manifest.start_url).toBe('/');
    expect(manifest.display).toBe('standalone');
    const sizes = manifest.icons.map((icon) => icon.sizes);
    expect(sizes).toEqual(expect.arrayContaining(['192x192', '512x512']));
    expect(manifest.icons.some((icon) => icon.purpose === 'maskable')).toBe(true);
    for (const icon of ['/icons/icon-192.png', '/icons/icon-512.png']) {
      const response = await request.get(icon);
      expect(response.headers()['content-type']).toBe('image/png');
    }
  });

  test('has no inline scripts, so the hosting CSP (script-src self) holds', async ({ request }) => {
    const html = await (await request.get('/')).text();
    const scripts = [...html.matchAll(/<script\b([^>]*)>([\s\S]*?)<\/script>/g)];

    expect(scripts.length).toBeGreaterThan(0);
    for (const [, attributes = '', body = ''] of scripts) {
      expect(attributes).toContain('src=');
      expect(body.trim()).toBe('');
    }
    expect(html).not.toMatch(/\son[a-z]+=/i); // no inline event handlers either
  });

  test('opens without a connection once it has been visited', async ({ page, context }) => {
    await page.goto('/');
    await expect(page.getByRole('heading', { level: 1, name: 'CallAssist AI' })).toBeVisible();
    await page.evaluate(async () => {
      await navigator.serviceWorker.ready;
    });
    // The first visit installs the worker; reload so it controls the page.
    await page.reload();
    await expect
      .poll(() => page.evaluate(() => navigator.serviceWorker.controller !== null))
      .toBe(true);

    await context.setOffline(true);
    await page.reload();

    await expect(page.getByRole('heading', { level: 1, name: 'CallAssist AI' })).toBeVisible();
    await expect(page.getByRole('button', { name: /தமிழ்/ })).toBeVisible();
    await context.setOffline(false);
  });
});

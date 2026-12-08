import path from 'node:path';

import { defineConfig, devices } from '@playwright/test';

/**
 * End-to-end smoke tests against the real stack: Django (AI_MODE=fake) on :8000
 * and the Vite dev server on :5173, which proxies /api to Django.
 */
const isCI = Boolean(process.env.CI);
const python = process.platform === 'win32' ? '.venv\\Scripts\\python.exe' : '.venv/bin/python';

/** Chromium plays this file as the microphone, and grants mic access without a prompt. */
const fakeMicrophone = {
  permissions: ['microphone'],
  launchOptions: {
    args: [
      '--use-fake-ui-for-media-stream',
      '--use-fake-device-for-media-stream',
      `--use-file-for-fake-audio-capture=${path.resolve(import.meta.dirname, 'tests/fixtures/hindi_sample.wav')}`,
    ],
  },
};

export default defineConfig({
  testDir: 'tests/e2e',
  fullyParallel: true,
  forbidOnly: isCI,
  // Flaky tests get fixed, not retried (BUILD_PROMPT, section 2, rule 5).
  retries: 0,
  reporter: isCI ? [['github'], ['html', { open: 'never' }]] : [['list']],
  use: {
    baseURL: 'http://localhost:5173',
    trace: 'retain-on-failure',
  },
  projects: [
    { name: 'desktop-chromium', use: { ...devices['Desktop Chrome'], ...fakeMicrophone } },
    { name: 'mobile-chromium', use: { ...devices['Pixel 7'], ...fakeMicrophone } },
  ],
  webServer: [
    {
      command: `${python} manage.py runserver 127.0.0.1:8000 --noreload`,
      cwd: '../backend',
      url: 'http://127.0.0.1:8000/api/health/',
      env: { AI_MODE: 'fake', AUTH_MODE: 'fake', DATA_BACKEND: 'memory', DJANGO_DEBUG: '1' },
      reuseExistingServer: !isCI,
      timeout: 60_000,
    },
    {
      command: 'npm run dev',
      url: 'http://localhost:5173',
      // Force the offline demo sign-in, whatever the local .env says.
      env: { VITE_AUTH_MODE: 'fake' },
      reuseExistingServer: !isCI,
      timeout: 60_000,
    },
  ],
});

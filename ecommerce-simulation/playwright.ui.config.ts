import path from 'node:path';
import { defineConfig, devices } from '@playwright/test';

// Keep browsers on D: (project folder), not C:\Users\...\ms-playwright
process.env.PLAYWRIGHT_BROWSERS_PATH ??= path.join(__dirname, '.playwright-browsers');

const artifactDir = 'qa/ui-automation/artifacts';
const python = process.env.PYTHON ?? (process.platform === 'win32' ? 'python' : 'python3');
const port = Number(process.env.UI_PORT ?? 4173);
const baseURL = process.env.UI_BASE_URL ?? `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: 'qa/ui-automation/cases',
  timeout: 45_000,
  expect: { timeout: 8_000 },
  fullyParallel: false,
  retries: process.env.CI ? 1 : 0,
  workers: process.env.CI ? 2 : 1,
  reporter: [
    ['list'],
    ['html', { outputFolder: `${artifactDir}/html-report`, open: 'never' }],
    ['json', { outputFile: `${artifactDir}/run-output.json` }],
  ],
  use: {
    baseURL,
    trace: 'on-first-retry',
    screenshot: 'only-on-failure',
    video: 'off',
    actionTimeout: 12_000,
  },
  webServer: {
    command: `${python} -m http.server ${port} --bind 127.0.0.1`,
    url: baseURL,
    reuseExistingServer: !process.env.CI,
    timeout: 60_000,
  },
  projects: [
    { name: 'chromium-desktop', use: { ...devices['Desktop Chrome'] } },
  ],
});

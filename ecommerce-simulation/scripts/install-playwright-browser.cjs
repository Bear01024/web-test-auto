const path = require('path');
const { spawnSync } = require('child_process');

const root = path.join(__dirname, '..');
const browsersPath = path.join(root, '.playwright-browsers');
process.env.PLAYWRIGHT_BROWSERS_PATH = browsersPath;

console.log(`Installing Chromium to ${browsersPath}`);
const result = spawnSync('npx', ['playwright', 'install', 'chromium'], {
  cwd: root,
  env: process.env,
  stdio: 'inherit',
  shell: true,
});
process.exit(result.status ?? 1);

import { chromium } from 'playwright';
import fs from 'node:fs';
import path from 'node:path';

const BASE_URL = process.env.H3_E2E_URL || 'http://127.0.0.1:8012';
const OUT_JSON = path.resolve('..', 'reports', 'phase7_offline_e2e.json');

const result = {
  baseUrl: BASE_URL,
  externalRequestsBlocked: [],
  externalRequestsAttempted: 0,
  workflows: {},
  mobile390x844: {},
  consoleErrors: [],
  pageErrors: [],
};

const browser = await chromium.launch({ headless: true });
const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });

// Strict offline isolation: abort any non-loopback network request
await context.route('**/*', (route) => {
  const url = route.request().url();
  if (url.startsWith(BASE_URL) || url.startsWith('data:') || url.startsWith('blob:')) {
    return route.continue();
  }
  result.externalRequestsAttempted += 1;
  result.externalRequestsBlocked.push(url);
  return route.abort('internetdisconnected');
});

const page = await context.newPage();
page.on('console', (msg) => {
  if (msg.type() === 'error') result.consoleErrors.push(msg.text());
});
page.on('pageerror', (err) => result.pageErrors.push(String(err)));

try {
  // 1. Login
  await page.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' });
  await page.waitForSelector('#login-password', { timeout: 15000 });
  await page.locator('select').selectOption('coordinator');
  await page.locator('#login-password').fill(process.env.H3_STAFF_PASSWORD_COORDINATOR);
  await page.locator('button[type="submit"]').click();
  await page.waitForURL((u) => !u.pathname.includes('/login'), { timeout: 15000 });
  result.workflows.login = true;

  // 2. Model Lab live inference
  await page.goto(`${BASE_URL}/model-lab`, { waitUntil: 'networkidle' });
  await page.locator('button:has-text("Run Real Model Inference")').first().click();
  await page.waitForSelector('text=/Calibrated Risk:/', { timeout: 10000 });
  result.workflows.modelLabPrediction = true;

  // 3. Call list + Patient drawer + CSV/PDF export check
  await page.goto(`${BASE_URL}/call-list`, { waitUntil: 'networkidle' });
  await page.waitForSelector('tbody tr', { timeout: 10000 });
  await page.locator('tbody tr').first().click();
  await page.waitForTimeout(500);
  result.workflows.patientExplanation = (await page.locator('body').innerText()).includes('Observed');
  await page.keyboard.press('Escape');

  // Check mobile 390x844 overflow after CSS fix
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(400);
  result.mobile390x844 = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth,
    hasOverflow: document.documentElement.scrollWidth > window.innerWidth + 2,
  }));

  // 4. Impact Simulator
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`${BASE_URL}/impact`, { waitUntil: 'networkidle' });
  await page.waitForTimeout(500);
  result.workflows.impactSimulator = (await page.locator('body').innerText()).includes('averted');
} finally {
  await browser.close();
  fs.writeFileSync(OUT_JSON, JSON.stringify(result, null, 2), 'utf-8');
  console.log('OFFLINE_E2E_DONE', JSON.stringify(result, null, 2));
}

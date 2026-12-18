import { chromium } from 'playwright';
import AxeBuilder from '@axe-core/playwright';
import fs from 'node:fs';
import path from 'node:path';

const BASE_URL = process.env.H3_E2E_URL || 'http://127.0.0.1:8010';
const SHOT_DIR = path.resolve('..', 'reports', 'redesign_screenshots');
const OUT_JSON = path.resolve('..', 'reports', 'redesign_browser_e2e.json');

fs.mkdirSync(SHOT_DIR, { recursive: true });

const report = {
  baseUrl: BASE_URL,
  screens: {},
  axe: {},
  viewports: {},
  playground: {},
  consoleErrors: [],
  pageErrors: [],
  failedRequests: [],
};

function attachListeners(page) {
  page.on('console', (msg) => {
    if (msg.type() === 'error') report.consoleErrors.push({ url: page.url(), text: msg.text() });
  });
  page.on('pageerror', (err) => report.pageErrors.push({ url: page.url(), text: String(err) }));
  page.on('response', (res) => {
    if (res.status() >= 400) report.failedRequests.push({ url: res.url(), status: res.status() });
  });
}

async function runAxe(page, name) {
  const results = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa']).analyze();
  const severe = results.violations.filter((v) => ['critical', 'serious'].includes(v.impact));
  report.axe[name] = {
    totalViolations: results.violations.length,
    severeCount: severe.length,
    severe: severe.map((v) => ({ id: v.id, impact: v.impact, help: v.help })),
  };
}

async function shot(page, name) {
  await page.screenshot({ path: path.join(SHOT_DIR, `${name}.png`), fullPage: false });
}

const browser = await chromium.launch({ headless: true });
const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
const page = await context.newPage();
attachListeners(page);

try {
  // 1. Login
  await page.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' });
  await page.waitForSelector('#login-user', { timeout: 15000 });
  await runAxe(page, 'login');
  await shot(page, '01_login');

  await page.locator('#login-user').selectOption('coordinator');
  await page.locator('#login-password').fill(process.env.H3_STAFF_PASSWORD_COORDINATOR);
  await page.locator('button[type="submit"]').click();
  await page.waitForURL((u) => !u.pathname.includes('/login'), { timeout: 15000 });
  await page.waitForLoadState('networkidle');
  await page.waitForTimeout(700);

  // 2. Home (Guided Weekly Care Plan)
  const homeText = await page.locator('body').innerText();
  await runAxe(page, 'home');
  await shot(page, '02_home');
  report.screens.home = { ok: homeText.toLowerCase().includes('weekly care plan') && homeText.toLowerCase().includes('review priority patients') };

  // 3. Priority Patients + Tabs + Patient Care Summary Drawer
  await page.goto(`${BASE_URL}/priority-patients`, { waitUntil: 'networkidle' });
  await page.waitForTimeout(800);
  await runAxe(page, 'priority_patients');
  await shot(page, '03_priority_patients');
  const firstRow = page.locator('tbody tr').first();
  const hasRows = (await firstRow.count()) > 0;
  report.screens.priorityPatients = { ok: hasRows };

  if (hasRows) {
    await firstRow.click();
    await page.waitForTimeout(700);
    const drawerText = await page.locator('body').innerText();
    await shot(page, '04_patient_story_drawer');
    report.screens.patientStoryDrawer = {
      ok: drawerText.includes('1. What do we know') && drawerText.includes('2. Why has this patient') && drawerText.includes('4. What should the care team'),
    };
    await page.keyboard.press('Escape');
    await page.waitForTimeout(300);
  }

  // Registry tab
  await page.locator('button[role="tab"]:has-text("All Discharged Patients")').click();
  await page.waitForTimeout(700);
  await shot(page, '05_all_discharged_registry');
  report.screens.registryTab = { ok: (await page.locator('tbody tr').count()) > 0 };

  // 4. Care Journey
  await page.goto(`${BASE_URL}/care-journey`, { waitUntil: 'networkidle' });
  await page.waitForTimeout(700);
  await shot(page, '06_care_journey');
  const cjText = await page.locator('body').innerText();
  report.screens.careJourney = { ok: cjText.includes('1. Needs Review') && cjText.includes('6. Completed') };

  // 5. Team Workload
  await page.goto(`${BASE_URL}/team-workload`, { waitUntil: 'networkidle' });
  await page.waitForTimeout(700);
  await shot(page, '07_team_workload');
  const twText = await page.locator('body').innerText();
  report.screens.teamWorkload = { ok: twText.toLowerCase().includes('ward nurses') && twText.toLowerCase().includes('hospital pharmacist') };

  // 6. Insights (Impact + Fairness)
  await page.goto(`${BASE_URL}/insights`, { waitUntil: 'networkidle' });
  await page.waitForTimeout(600);
  await shot(page, '08_insights_impact');
  await page.locator('button[role="tab"]:has-text("Fairness")').click();
  await page.waitForTimeout(700);
  await runAxe(page, 'insights_fairness');
  await shot(page, '09_insights_fairness');
  const fairText = await page.locator('body').innerText();
  report.screens.insights = { ok: fairText.includes('What This Equity Check Shows') && fairText.includes('75+') };

  // 7. Model Intelligence + Live Playground
  await page.goto(`${BASE_URL}/model-intelligence`, { waitUntil: 'networkidle' });
  await page.waitForTimeout(700);
  await runAxe(page, 'model_intelligence');
  await shot(page, '10_model_intelligence');
  const predictBtn = page.locator('button:has-text("Run Real Model Inference")').first();
  await predictBtn.click();
  await page.waitForSelector('text=/Calibrated Risk:/', { timeout: 10000 });
  const r1 = (await page.locator('body').innerText()).match(/Calibrated Risk:\s*(\d+\.\d+%)/)?.[1] || null;
  const nums = page.locator('input[type="number"]');
  await nums.nth(0).fill('30');
  await nums.nth(1).fill('1');
  await nums.nth(2).fill('0');
  await predictBtn.click();
  await page.waitForTimeout(900);
  const r2 = (await page.locator('body').innerText()).match(/Calibrated Risk:\s*(\d+\.\d+%)/)?.[1] || null;
  report.playground = { risk1: r1, risk2: r2, changed: Boolean(r1 && r2 && r1 !== r2) };

  // 8. Admin Configuration & Audit History
  const adminCtx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const adminPage = await adminCtx.newPage();
  attachListeners(adminPage);
  await adminPage.goto(`${BASE_URL}/login`, { waitUntil: 'networkidle' });
  await adminPage.locator('#login-user').selectOption('admin');
  await adminPage.locator('#login-password').fill(process.env.H3_STAFF_PASSWORD_ADMIN);
  await adminPage.locator('button[type="submit"]').click();
  await adminPage.waitForURL((u) => !u.pathname.includes('/login'), { timeout: 15000 });
  await adminPage.goto(`${BASE_URL}/config`, { waitUntil: 'networkidle' });
  await adminPage.waitForTimeout(500);
  report.screens.config = { ok: (await adminPage.locator('body').innerText()).toLowerCase().includes('capacity') };
  await adminPage.goto(`${BASE_URL}/audit`, { waitUntil: 'networkidle' });
  await adminPage.waitForTimeout(500);
  report.screens.audit = { ok: (await adminPage.locator('body').innerText()).toLowerCase().includes('audit') };
  await adminCtx.close();

  // 9. Responsive Viewports
  for (const [w, h] of [[1920, 1080], [1366, 768], [768, 1024], [390, 844]]) {
    await page.setViewportSize({ width: w, height: h });
    await page.goto(`${BASE_URL}/`, { waitUntil: 'networkidle' });
    await page.waitForTimeout(400);
    report.viewports[`${w}x${h}_home`] = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
      hasOverflow: document.documentElement.scrollWidth > window.innerWidth + 2,
    }));
    await page.goto(`${BASE_URL}/priority-patients`, { waitUntil: 'networkidle' });
    await page.waitForTimeout(400);
    report.viewports[`${w}x${h}_priority`] = await page.evaluate(() => ({
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
      hasOverflow: document.documentElement.scrollWidth > window.innerWidth + 2,
    }));
  }
} finally {
  await browser.close();
  fs.writeFileSync(OUT_JSON, JSON.stringify(report, null, 2), 'utf-8');
  console.log('REDESIGN_E2E_DONE', JSON.stringify(report, null, 2));
}
